"""Install the unpacked Windows x64 kit into a new isolated environment."""
import os
from pathlib import Path
import subprocess
import sys
import venv


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 13) or sys.maxsize <= 2**32:
        sys.exit('Requires 64-bit Windows CPython 3.13')
    if not (root / 'wheels').is_dir() or not (root / '.browsers').is_dir():
        sys.exit('Extract the complete offline ZIP first')
    env = root / '.venv'
    if env.exists():
        sys.exit('Use a fresh extraction directory')
    venv.create(env, with_pip=True)
    python = str(env / 'Scripts/python.exe')
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(root / '.browsers')
    subprocess.run([python, '-m', 'pip', '--isolated', 'install', '--no-index', '--no-cache-dir',
                    '--find-links', 'wheels', '-r', 'requirements.txt'], cwd=root, check=True)
    subprocess.run([python, 'workflow.py', 'doctor'], cwd=root, check=True)
    subprocess.run([python, '-m', 'pytest', '-q', 'test_runtime.py', 'test_catalog.py', 'test_workflow.py'],
                   cwd=root, check=True)
