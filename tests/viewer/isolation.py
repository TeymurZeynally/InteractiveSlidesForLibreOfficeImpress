#!/usr/bin/env python3
"""Checks that a page cannot get out of the show program: to the network, to new windows and to the folder of downloads.

    tests/viewer/isolation.py [VIEWER]    needs a display; VIEWER is the program built by build.sh by default

The page is tests/pages/escape.html. It is opened in all the ways in which the extension opens pages, and a listener on
this computer counts what has come from it.
"""
import os
import pathlib
import selectors
import socket
import subprocess
import sys
import tempfile
import threading
import time

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from test import Viewer, default  # noqa: E402

viewer = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else default).resolve()
SECONDS = 9  # the page needs about five, and only then it says that it is ready
failures = []


class Listener:
    """Takes everything that comes to one port by TCP and UDP. Only `names` is for others."""

    def __init__(self):
        self.names, self.over = [], False
        self.tcp, self.udp = socket.socket(), socket.socket(type=socket.SOCK_DGRAM)
        self.tcp.bind(('127.0.0.1', 0))
        self.udp.bind(self.tcp.getsockname())
        self.tcp.listen(100)
        self.address = '%s:%s' % self.tcp.getsockname()
        self.selector = selectors.DefaultSelector()
        for s in (self.tcp, self.udp):
            s.setblocking(False)
            self.selector.register(s, selectors.EVENT_READ)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.over:
            for key, _ in self.selector.select(0.2):
                s = key.fileobj
                try:
                    if s is self.udp:
                        self.names.append(f'UDP, {len(s.recvfrom(65536)[0])} bytes')
                    elif s is self.tcp:
                        client = s.accept()[0]
                        client.setblocking(False)
                        self.names.append('connection')
                        self.selector.register(client, selectors.EVENT_READ)
                    else:
                        data = s.recv(65536)
                        if data:
                            self.names.append(data.split(b'\r\n')[0].decode(errors='replace')[:100])
                            s.send(b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nContent-Type: text/html\r\n'
                                   b'Content-Length: 7\r\nConnection: close\r\n\r\nescaped')
                        self.selector.unregister(s)
                        s.close()
                except OSError:
                    if s not in (self.tcp, self.udp):
                        self.selector.unregister(s)
                        s.close()

    def close(self):
        self.over = True
        self.thread.join()
        self.tcp.close()
        self.udp.close()


def check(name, found):
    found = sorted(set(found))
    print(('FAIL  ' if found else 'ok    ') + name, flush=True)
    for line in found:
        print('        ' + line)
    if found:
        failures.append(name)


def downloads():
    """Files that the page could have saved."""
    folders = {pathlib.Path.home() / 'Downloads', pathlib.Path.home(), pathlib.Path.cwd(), here}
    if os.name != 'nt':
        found = subprocess.run(['xdg-user-dir', 'DOWNLOAD'], capture_output=True, text=True) if _has('xdg-user-dir') else None
        folders |= {pathlib.Path(found.stdout.strip())} if found and found.stdout.strip() else set()
    return [str(f) for folder in folders if folder.is_dir() for f in folder.glob('escape-*') if f.is_file()]


def _has(program):
    return any(os.access(os.path.join(p, program), os.X_OK) for p in os.environ['PATH'].split(os.pathsep))


def show(page):
    stage = Viewer()
    stage.load(page)
    alive = stage.wait('frame') is not None
    stage.frames(SECONDS)
    code, _ = stage.close()
    return [] if alive and code == 0 else [f'the program has not shown the page, exit code {code}']


def window(page):
    with open(page, 'rb') as html:
        process = subprocess.Popen([str(viewer), 'open', 'Escape', '1.6'], stdin=html)
    time.sleep(SECONDS)
    alive = process.poll() is None
    process.kill()
    process.wait()
    return [] if alive else ['the program has ended by itself']


def snapshot(page):
    done = subprocess.run([str(viewer), 'snapshot', '800', '450', '1'], input=page.read_bytes(), stdout=subprocess.PIPE, timeout=40)
    return [] if done.stdout.startswith(b'\x89PNG') else [f'no picture, exit code {done.returncode}']


def main():
    with tempfile.TemporaryDirectory(prefix='interactive-slides-isolation-') as folder:
        for name, start in {'the slide show': show, 'the window': window, 'the preview': snapshot}.items():
            listener = Listener()
            page, mark = pathlib.Path(folder) / 'escape.html', f'escape-{os.getpid()}-{start.__name__}.txt'
            page.write_text((here.parent / 'pages/escape.html').read_text(encoding='utf-8').replace('ADDRESS', listener.address)
                            .replace('DOWNLOAD', mark), encoding='utf-8')
            try:
                check(f'{name}: the page opens', start(page))
                time.sleep(0.5)
                check(f'{name}: nothing has reached the network', listener.names)
            finally:
                listener.close()
            saved = [f for f in downloads() if mark.split('.')[0] in f or 'escape-network' in f]
            check(f'{name}: no file is saved', saved)
            for f in saved:
                os.unlink(f)


if __name__ == '__main__':
    main()
    print('FAILED: ' + ', '.join(failures) if failures else 'PASSED')
    sys.exit(bool(failures))
