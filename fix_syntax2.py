with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the duplicate print and extra except blocks
old = '''                print("DEBUG: main file written", file=sys.stderr)
            except Exception as e:
                print(f"DEBUG: main file write error: {e}", file=sys.stderr)
                raise
            print("DEBUG: main file written", file=sys.stderr)

            # Write sidecar and hook_choice files'''

new = '''                print("DEBUG: main file written", file=sys.stderr)
            except Exception as e:
                print(f"DEBUG: main file write error: {e}", file=sys.stderr)
                raise

            # Write sidecar and hook_choice files'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed')