"""Full fallback-brain training: eval-gated, idle-GPU guard.
Steps scale with data when not given (--steps 0 = auto).
Aborts cleanly if a render claims the lock. Saves adapter + report.
Run: python train_full.py [--steps 200]
"""
import argparse
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

FORGE = os.path.join(BASE, 'output', '.forge')
OUT = os.path.join(FORGE, 'adapter')
MODEL = 'Qwen/Qwen2-0.5B-Instruct'


def lock_held():
    try:
        from proc import locked
        held, _ = locked()
        return bool(held)
    except Exception:
        return False


def fmt(row):
    _inst = row.get('instruction') or f"### Studio task ({row['kind']})"
    _tgt = row.get('output', row.get('target', ''))
    return (f"{_inst}\n{row['input']}\n"
            f"### Answer:\n{_tgt}")


def main(steps=0, rank=8, seed=7, out=None, no_gate=False,
         device='cuda', resume=False):
    _no_gate = no_gate
    _cpu = (device == 'cpu')
    if not _cpu:
        assert not lock_held(), "render active — training stands down"
    else:
        # CPU mode shares the box with renders: drop our priority so
        # Kokoro/ffmpeg always win the CPU.
        try:
            import ctypes as _ct
            _ct.windll.kernel32.SetPriorityClass(
                _ct.windll.kernel32.GetCurrentProcess(), 0x00004000)
        except Exception:
            pass
    out = out or OUT
    import torch
    # Owner order (65% GPU cap): the student never eats the render's
    # headroom. Hard per-process fraction, not hope -- idle-gating
    # decides WHEN we train, this decides HOW MUCH we may hold.
    try:
        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(0.65)
            print("GPU cap: 65% per process (renders first).", flush=True)
    except Exception:  # noqa: BLE001
        pass
    from datasets import load_dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model
    from trl import SFTTrainer, SFTConfig

    ds = load_dataset('json', data_files={
        'train': os.path.join(FORGE, 'train.jsonl'),
        'validation': os.path.join(FORGE, 'eval.jsonl')})
    if not steps:
        # ~5 epochs over whatever the flywheel gathered.
        steps = max(100, (len(ds['train']) * 5) // 8)

    tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=False)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    if _cpu:
        model = AutoModelForCausalLM.from_pretrained(
            MODEL, torch_dtype=torch.float32, trust_remote_code=False)
    else:
        model = AutoModelForCausalLM.from_pretrained(
            MODEL, torch_dtype=torch.float16, trust_remote_code=False)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    peft_cfg = LoraConfig(r=rank, lora_alpha=rank * 2, lora_dropout=0.05,
                          target_modules=['q_proj', 'v_proj'],
                          task_type='CAUSAL_LM',
                          init_lora_weights='pissa')
    _resume_w = os.path.join(out or OUT, "adapter_model.safetensors")
    if resume and os.path.exists(_resume_w):
        from peft import PeftModel as _PM
        print(f"resuming adapter weights from {out}")
        model = _PM.from_pretrained(model, out or OUT)
    else:
        model = get_peft_model(model, peft_cfg)

    args = SFTConfig(
        output_dir=out, per_device_train_batch_size=1,
        gradient_accumulation_steps=8, max_steps=steps,
        eval_steps=max(10, steps // 4), eval_strategy='steps' if not _cpu else 'no',
        save_steps=max(25, steps // 2),
        logging_steps=10, max_length=512, fp16=not _cpu,
        gradient_checkpointing=True, report_to='none',
        seed=seed, save_total_limit=2,
        dataset_text_field='text',
        packing=True, neftune_noise_alpha=5.0,
        warmup_steps=10)
    trainer = SFTTrainer(
        model=model, args=args,
        train_dataset=ds['train'].map(
            lambda r: {'text': fmt(r)}, remove_columns=['kind']),
        eval_dataset=ds['validation'].map(
            lambda r: {'text': fmt(r)}, remove_columns=['kind']),
        processing_class=tok)

    from transformers import TrainerCallback

    class Guard(TrainerCallback):
        def on_step_end(self, args, state, control, **kw):
            # GPU mode yields to renders; CPU mode is already
            # deprioritized, so it keeps studying through them.
            if not _cpu and lock_held():
                print('RENDER CLAIMED GPU — training stands down')
                control.should_training_stop = True
                return control
            # IDLE-MEANS-IDLE mid-session: a game launched mid-train
            # checkpoints and yields (resume next session). Checked
            # every 25 steps: cheap enough to be honest, rare enough
            # to cost nothing. Gaming is sacred, even mid-round.
            try:
                if not _cpu and int(
                        getattr(state, "global_step", 0) or 0) % 25 == 0:
                    import sys as _sysG
                    if BASE not in _sysG.path:
                        _sysG.path.insert(0, BASE)
                    from train_loop import box_idle as _biG
                    _g = _biG("mid-session") or {}
                    if not _g.get("idle"):
                        print('BOX BUSY (game?) — checkpointing and '
                              'yielding; resume next session')
                        try:
                            import json as _jsY
                            _jsY.dump(
                                {"out": out, "steps": steps,
                                 "rank": rank, "seed": seed},
                                open(os.path.join(FORGE, ".yielded"),
                                     "w"))
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            from failreceipt import emit as _emitY
                            _emitY("student",
                                   "mid-session yield: " + "; ".join(
                                       _g.get("reasons", []))[:100],
                                   "checkpoint + resume later", -1.0, "")
                        except Exception:  # noqa: BLE001
                            pass
                        control.should_training_stop = True
            except Exception:  # noqa: BLE001
                pass
            return control

    trainer.add_callback(Guard())
    res = trainer.train()
    print('train_loss:', res.metrics.get('train_loss'))
    if _cpu:
        ev = {}
        print('eval: skipped on CPU (GPU sessions examine)')
    else:
        ev = trainer.evaluate()
        print('eval:', {k: v for k, v in ev.items()
                        if 'loss' in k or 'accuracy' in k})
    trainer.save_model(out)
    try:
        import hashlib as _hl
        _h = _hl.sha256()
        with open(os.path.join(FORGE, 'train.jsonl'), 'rb') as _f:
            for _b in iter(lambda: _f.read(65536), b''):
                _h.update(_b)
        _dsha = _h.hexdigest()[:16]
    except Exception:
        _dsha = ''
    _rep = {'train_loss': res.metrics.get('train_loss'),
            'eval_loss': ev.get('eval_loss'),
            'steps': steps, 'rank': rank, 'seed': seed,
            'device': 'cpu' if _cpu else 'cuda',
            'dataset_sha': _dsha}
    json.dump(_rep, open(os.path.join(FORGE, 'full.json'), 'w'), indent=1)
    try:
        json.dump(_rep, open(os.path.join(out, 'full.json'), 'w'), indent=1)
    except Exception:
        pass
    print('FULL RUN OK')
    if _no_gate or _cpu:
        return
    # Every training ends in the exam room: the gate decides SHIP/HOLD.
    try:
        import subprocess as _spG
        _g = _spG.run([sys.executable,
                       os.path.join(BASE, 'eval_gate.py')],
                      capture_output=True, text=True, timeout=1800)
        print((_g.stdout or "")[-1500:])
        if _g.returncode != 0:
            print((_g.stderr or "")[-500:])
    except Exception as _e:  # noqa: BLE001
        print(f"gate skipped honestly: {_e}")


if __name__ == '__main__':
    _ap = argparse.ArgumentParser(description='Fallback-brain training')
    _ap.add_argument('--steps', type=int, default=0,
                     help='Max steps (0 = auto ~5 epochs)')
    _ap.add_argument('--rank', type=int, default=8)
    _ap.add_argument('--seed', type=int, default=7)
    _ap.add_argument('--out', type=str, default='',
                     help='Adapter dir (default output/.forge/adapter)')
    _ap.add_argument('--no-gate', action='store_true',
                     help='Skip the chained exam (the loop gates itself)')
    _ap.add_argument('--device', type=str, default='cuda',
                     choices=['cuda', 'cpu'],
                     help='cpu mode: fp32 micro-sessions safe beside renders')
    _ap.add_argument('--resume', action='store_true',
                     help='continue from existing adapter weights in --out')
    _a = _ap.parse_args()
    main(steps=_a.steps, rank=_a.rank, seed=_a.seed,
         out=_a.out or None, no_gate=_a.no_gate, device=_a.device,
         resume=_a.resume)
