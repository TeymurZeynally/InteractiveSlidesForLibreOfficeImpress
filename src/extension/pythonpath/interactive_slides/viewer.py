"""Starts slide-viewer, the program that draws HTML with the web view of the system."""
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading

from . import office

_program = None


class ViewerError(Exception):
    pass


def program():
    """Path of the program for this computer, None if there is none."""
    global _program
    if _program is None:
        machine = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(platform.machine().lower(), platform.machine().lower())
        name = 'slide-viewer.exe' if sys.platform == 'win32' else 'slide-viewer'
        path = os.path.join(office.extension_folder(), 'bin', f'{sys.platform}-{machine}', name)
        _program = _executable(path) if os.path.exists(path) else ''
    return _program or None


def _executable(path):
    # LibreOffice unpacks extensions without the executable flag
    if not os.access(path, os.X_OK):
        try:
            os.chmod(path, 0o755)
        except OSError:
            path = shutil.copy(path, tempfile.mkdtemp(prefix='interactive-slides-'))
            os.chmod(path, 0o755)
    return path


def _environment():
    # LibreOffice adds its own libraries and Python, they must not reach another program
    return {k: v for k, v in os.environ.items() if k not in ('LD_LIBRARY_PATH', 'PYTHONPATH', 'PYTHONHOME')}


def _command(*args):
    if not program():
        raise ViewerError('slide-viewer: no program for this system')
    return [program(), *map(str, args)]


def _run(*args, html=b''):
    try:
        done = subprocess.run(_command(*args), env=_environment(), input=html, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ViewerError(str(e))
    if done.returncode:
        lines = done.stderr.decode(errors='replace').strip().splitlines()
        raise ViewerError(lines[-1] if lines else f'exit code {done.returncode}')
    return done.stdout


def check():
    _run('check')


def snapshot(html, width, height, zoom, language=''):
    """PNG with the first step of the HTML. The size is in CSS pixels, the picture is zoom times larger.
    The HTML gets the language of the document, see README."""
    return _run('snapshot', width, height, zoom, language, html=html)


def open_window(html, title, ratio, language=''):
    """Ordinary window with the HTML, it may live longer than LibreOffice."""
    process = subprocess.Popen(_command('open', title, ratio, language), env=_environment(),
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=process.communicate, args=(html,), daemon=True).start()


class Stage:
    """The program that draws the live slide and gives its frames. It deletes the folder at the end."""

    def __init__(self, folder, width, height, on_event, on_exit):
        self.process = subprocess.Popen(_command('show', folder, width, height), env=_environment(),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._listen, args=(on_event, on_exit), daemon=True).start()

    def _listen(self, on_event, on_exit):
        for line in self.process.stdout:
            on_event(json.loads(line))
        self.process.wait()
        on_exit()

    def send(self, command, **data):
        try:
            self.process.stdin.write(json.dumps({'command': command, **data}).encode() + b'\n')
            self.process.stdin.flush()
        except (OSError, ValueError):
            pass

    def close(self):
        """The program exits when its input ends. Windows does not delete the files that it still uses."""
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()
