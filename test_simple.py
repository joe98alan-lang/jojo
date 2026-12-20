import py_compile

# Test 1: Full compile
try:
    py_compile.compile('app.py', doraise=True)
    print('Full compile OK')
except SyntaxError as e:
    print('Full compile error:', e)
    print('Line:', e.lineno)

# Test 2: Isolated test
test_code = (
    'class Studio:\n'
    '    def _settings_show(self, name):\n'
    '        pass\n'
    '\n'
    '    def _settings_build_accounts(self, f):\n'
    '    """Build the Accounts sub-page."""\n'
    '    pass\n'
    '\n'
    '    def _add_to_batch(self):\n'
    '    pass\n'
    '\n'
    'studio = Studio()\n'
    'studio._settings_build_accounts(None)\n'
    'print("Isolated test OK")\n'
)

try:
    compile(test_code, 'test.py', 'exec')
    print('Isolated test compiles OK')
except SyntaxError as e:
    print('Isolated test error:', e)