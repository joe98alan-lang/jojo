import sys
sys.stdout.reconfigure(encoding='utf-8')
import re

with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

idx = content.find('AR_HOOKS = {')
dict_str = content[idx:]
brace_count = 0
end_idx = 0
for i, ch in enumerate(dict_str):
    if ch == '{':
        brace_count += 1
    elif ch == '}':
        brace_count -= 1
        if brace_count == 0:
            end_idx = i + 1
            break

full_dict = dict_str[:end_idx]
print('Length:', len(full_dict))
print('Contains Egyptian:', 'Egyptian' in full_dict)
keys = re.findall(r'"([A-Za-z]+)"\s*:', full_dict)
print('Keys found:', keys)

# Also check the dialect parameter
print('Checking dialect parameter...')
import content_gen
import inspect
sig = inspect.signature(content_gen.arabic_hook_factory)
print('Signature:', sig)
for param_name, param in sig.parameters.items():
    print(f'  {param_name}: default={param.default}')