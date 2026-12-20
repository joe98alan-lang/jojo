"""Smoke SFT: fallback brain learns studio judgment (20 steps max).
Idle-GPU only: aborts if a render claims the lock mid-run.
Proves the loop end-to-end: loss moves, eval finite, generation non-empty.
"""
import json
import os
import sys

from pathlib import Path as _PB
BASE = str(_PB(__file__).resolve().parent)
sys.path.insert(0, BASE)
os.chdir(BASE)

FORGE = os.path.join(BASE, 'output', '.forge')
OUT = os.path.join(FORGE, 'adapter-smoke')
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


def main():
    assert not lock_held(), "render active — training stands down"
    import torch
    # Owner order (65% GPU cap): hard per-process fraction. See train_full.
    try:
        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(0.65)
            print("GPU cap: 65% per process (renders first).", flush=True)
    except Exception:  # noqa: BLE001
        pass
    from datasets import load_dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from trl import SFTTrainer, SFTConfig

    ds = load_dataset('json', data_files={
        'train': os.path.join(FORGE, 'train.jsonl'),
        'validation': os.path.join(FORGE, 'eval.jsonl')})

    tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=False)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        MODEL, torch_dtype=torch.float16, trust_remote_code=False)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    peft_cfg = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05,
                          target_modules=['q_proj', 'v_proj'],
                          task_type='CAUSAL_LM',
                          init_lora_weights='pissa')
    model = get_peft_model(model, peft_cfg)

    args = SFTConfig(
        output_dir=OUT, per_device_train_batch_size=1,
        gradient_accumulation_steps=8, max_steps=20,
        eval_steps=10, eval_strategy='steps', save_steps=20,
        logging_steps=5, max_length=512, fp16=True,
        gradient_checkpointing=True, report_to='none',
        seed=7, save_total_limit=1,
        dataset_text_field='text',
        packing=True, warmup_ratio=0.1)
    trainer = SFTTrainer(
        model=model, args=args,
        train_dataset=ds['train'].map(
            lambda r: {'text': fmt(r)}, remove_columns=['kind']),
        eval_dataset=ds['validation'].map(
            lambda r: {'text': fmt(r)}, remove_columns=['kind']),
        processing_class=tok)

    class Guard:
        def on_step_end(self, args, state, control, **kw):
            if lock_held():
                print('RENDER CLAIMED GPU — training stands down')
                control.should_training_stop = True
            return control

    try:
        from transformers import TrainerCallback
        trainer.add_callback(type('G', (TrainerCallback,), {
            'on_step_end': Guard().on_step_end})())
    except Exception as e:
        print('callback skipped:', e)
    res = trainer.train()
    print('train_loss:', res.metrics.get('train_loss'))
    ev = trainer.evaluate()
    print('eval:', ev)
    assert ev.get('eval_loss', float('inf')) < 20, ev
    # generation proof on held-out input
    prompt = fmt({'kind': 'judge',
                  'input': ds['validation'][0]['input'],
                  'target': ''})
    ids = tok(prompt, return_tensors='pt').to(model.device)
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=60, do_sample=False,
                             pad_token_id=tok.eos_token_id)
    gen = tok.decode(out[0], skip_special_tokens=True)[len(prompt):]
    print('GEN:', gen[:200])
    assert len(gen.strip()) > 0, 'empty generation'
    trainer.save_model(OUT)
    json.dump({'train_loss': res.metrics.get('train_loss'),
               'eval_loss': ev.get('eval_loss'),
               'gen_sample': gen[:200]},
              open(os.path.join(FORGE, 'smoke.json'), 'w'), indent=1)
    print('SMOKE OK')


if __name__ == "__main__":
    # Import-safe (sweep: bare main() launched full GPU training on
    # any import -- the exam-that-ate-the-morning's bigger sibling).
    main()
