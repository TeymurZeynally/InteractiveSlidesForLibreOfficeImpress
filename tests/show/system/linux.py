"""Keys, mouse and copies of the screen in the private virtual KWin of linux.sh. The real session is never touched."""
import os
import socket
import struct
import subprocess
import tempfile
import time

from PIL import Image

from picture import Picture

SOFFICE, UNOPKG = 'soffice', 'unopkg'
SCREENS = int(os.environ.get('SCREENS') or 1)
SCALE = float(os.environ.get('SCALE') or 1)
SIZE = int(os.environ['WIDTH']), int(os.environ['HEIGHT'])  # of one screen, in points: a point is SCALE pixels
# Left, top, width and height of the screen of the show on the picture, in pixels. KWin puts the screens in a row,
# LibreOffice shows the slides on the last one and the presenter console on the first
SHOW = tuple(round(v * SCALE) for v in ((SCREENS - 1) * SIZE[0], 0, *SIZE))
KEYS = {'next': 109, 'prev': 104, 'end': 107, 'home': 102, 'escape': 1, 'blank': 48}  # evdev codes
LEFT_BUTTON = 272


class FakeInput:
    """A minimal Wayland client of org_kde_kwin_fake_input, KWin lets it in with KWIN_WAYLAND_NO_PERMISSION_CHECKS."""

    def __init__(self):
        if not os.environ['WAYLAND_DISPLAY'].startswith('wl-'):
            raise RuntimeError('not the private KWin of linux.sh')
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ['WAYLAND_DISPLAY']))
        self.request(1, 1, struct.pack('I', 2))  # wl_display.get_registry -> 2
        self.request(1, 0, struct.pack('I', 3))  # wl_display.sync -> 3
        buffer, found, done = b'', False, False
        while not done:
            buffer += self.socket.recv(65536)
            while len(buffer) >= 8:
                target, word = struct.unpack('II', buffer[:8])
                size = word >> 16
                if len(buffer) < size:
                    break
                body, buffer = buffer[8:size], buffer[size:]
                if target == 2 and word & 0xffff == 0:  # wl_registry.global
                    name, length = struct.unpack('II', body[:8])
                    interface, version = body[8:8 + length - 1].decode(), struct.unpack('I', body[-4:])[0]
                    if interface == 'org_kde_kwin_fake_input':
                        self.request(2, 0, struct.pack('I', name) + self.text(interface) + struct.pack('II', min(version, 4), 4))
                        found = True
                done = done or target == 3  # the callback of sync
        if not found:
            raise RuntimeError('KWin has no fake input')
        self.request(4, 0, self.text('tests') + self.text('tests'))  # authenticate
        time.sleep(0.2)

    @staticmethod
    def text(value):
        data = value.encode() + b'\0'
        return struct.pack('I', len(data)) + data + b'\0' * (-len(data) % 4)

    def request(self, target, opcode, body=b''):
        self.socket.sendall(struct.pack('II', target, (8 + len(body)) << 16 | opcode) + body)


fake = FakeInput()


def key(name):
    for state in (1, 0):
        fake.request(4, 10, struct.pack('II', KEYS[name], state))
        time.sleep(0.04)


def move(x, y):
    """`x` and `y` are pixels of the screen, KWin counts in logical pixels."""
    fake.request(4, 9, struct.pack('ii', int(x / SCALE * 256), int(y / SCALE * 256)))
    time.sleep(0.05)


def press():
    fake.request(4, 2, struct.pack('II', LEFT_BUTTON, 1))
    time.sleep(0.05)


def release():
    fake.request(4, 2, struct.pack('II', LEFT_BUTTON, 0))
    time.sleep(0.05)


def focus(window_area):
    """KWin gives the keys to the new window itself."""


def grab():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'screen.png')
        subprocess.run(['spectacle', '--background', '--nonotify', '--fullscreen', '--output', path],
                       timeout=20, stderr=subprocess.DEVNULL, check=True)
        image = Image.open(path).convert('RGBA')
        return Picture(image.width, image.height, image.tobytes('raw', 'BGRA'))


def viewers(profile):
    """Programs of the show started from this profile."""
    found = []
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            if os.readlink(f'/proc/{pid}/exe').startswith(str(profile)):
                found.append(int(pid))
        except OSError:
            pass
    return found


def kill(pids):
    for pid in pids:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
