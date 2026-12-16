#!/usr/bin/env python3
"""Installs the built extension into an empty profile and checks insertion, saving, broken documents and the copy for
PowerPoint.

    tests/document/test.py [HTML [FOLDER]]    needs a display: the preview is drawn by the web view of the system.
                                              HTML is examples/osi-tcp-ip.html by default
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
root = here.parent.parent
html = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else root / 'examples/osi-tcp-ip.html').resolve()
folder = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix='interactive-slides-test-')).resolve()
profile = folder / 'profile'
office = f'-env:UserInstallation={profile.as_uri()}'

subprocess.run(['unopkg', 'add', '-f', '-s', office, str(root / 'dist/interactive-slides-for-libreoffice-impress.oxt')], check=True, timeout=90)
scripts = profile / 'user/Scripts/python'
scripts.mkdir(parents=True, exist_ok=True)
shutil.copy(here / 'macro.py', scripts / 'macro.py')
subprocess.run(['soffice', '--headless', '--norestore', office, 'vnd.sun.star.script:macro.py$run?language=Python&location=user'],
               env={**os.environ, 'TEST_FOLDER': str(folder), 'TEST_HTML': str(html)}, timeout=90)

result = json.loads((folder / 'result.json').read_text())
print(json.dumps(result, indent=2))
expected = {'preview is drawn': True, 'html after reopening': [True], 'html inside the second copy': [True], 'pictures in pptx': 1,
            'broken: html': [True], 'broken: preview': [True], 'broken: name': ['ab.html'], 'too large: html': [True]}
wrong = {name: result.get(name) for name, value in expected.items() if result.get(name) != value}
passed = 'error' not in result and not wrong
if wrong:
    print('not as expected:', wrong)
print('PASSED' if passed else 'FAILED')
sys.exit(not passed)
