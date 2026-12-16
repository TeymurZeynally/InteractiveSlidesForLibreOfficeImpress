#!/usr/bin/env python3
"""Checks the show program without LibreOffice: frames, the copy of the screen, steps and their animation.

    tests/viewer/test.py [VIEWER]    needs a display; VIEWER is the program built by build.sh by default

Plays the part of the extension: makes the folder of the show, sends commands, answers `ok` to every frame and looks at
the pixels of the frames. The page is tests/pages/stages.html, the colour of its square tells the step.
"""
import json
import mmap
import os
import pathlib
import queue
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'pages'))
from stages import COLOURS, CORNER, SQUARE, STEP, STILL, STILL_AT, between, near  # noqa: E402

default = here.parent.parent / 'dist/programs' / ('win32-x86_64/slide-viewer.exe' if os.name == 'nt' else 'linux-x86_64/slide-viewer')
viewer = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else default).resolve()

W, H = 800, 450  # the page is not stretched
BACKGROUND, COVER = (200, 220, 240), (255, 0, 255)
ROW = (W * 3 + 3) // 4 * 4
FRAME = 54 + ROW * H

failures = []


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + (f': {detail}' if detail else ''), flush=True)
    if not ok:
        failures.append(name)


def png(path, colour):
    """A picture of one colour, the slide under the page."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = b''.join(b'\0' + bytes(colour) * W for _ in range(H))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def bmp(path, colour):
    """The copy of the screen: a BMP, like the one that the extension writes."""
    header = b'BM' + struct.pack('<IHHIIiiHHIIiiII', FRAME, 0, 0, 54, 40, W, H, 1, 24, 0, ROW * H, 0, 0, 0, 0)
    row = bytes(reversed(colour)) * W + b'\0' * (ROW - W * 3)
    path.write_bytes(header + row * H)


class Viewer:
    """The program, its folder and the pictures that every slide needs."""

    def __init__(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix='interactive-slides-viewer-test-'))
        png(self.folder / 'slide.png', BACKGROUND)
        bmp(self.folder / 'screen.bmp', COVER)
        (self.folder / 'frames').write_bytes(b'\0' * 2 * FRAME)
        with open(self.folder / 'frames', 'r+b') as file:
            self.memory = mmap.mmap(file.fileno(), 2 * FRAME)
        self.process = subprocess.Popen([str(viewer), 'show', str(self.folder), str(W), str(H)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.slides = 0
        self.events = queue.Queue()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for line in self.process.stdout:
            event = json.loads(line)
            if event['event'] == 'frame':
                # The extension copies the frame before `ok`, then the place is free again
                event['pixels'] = self.memory[event['place'] * FRAME:][:FRAME]
                self.send('ok')
            self.events.put((time.monotonic(), event))
        self.events.put((time.monotonic(), None))

    def send(self, command, **fields):
        self.process.stdin.write(json.dumps({'command': command, **fields}).encode() + b'\n')
        self.process.stdin.flush()

    def load(self, html):
        """A slide with this HTML. `html` is a path."""
        self.slides += 1
        self.send('load', id=self.slides, last=False, size=[W, H],
                  background={'png': str(self.folder / 'slide.png'), 'x': 0, 'y': 0},
                  objects=[{'html': str(html), 'rect': [0, 0, W, H], 'layout': [W, H]}])

    def wait(self, kind, seconds=10):
        """The first event of this kind. None if it has not come in time."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            try:
                _, event = self.events.get(timeout=left)
            except queue.Empty:
                break
            if event is None or event['event'] == kind:
                return event
        return None

    def frames(self, seconds):
        """Frames for this time."""
        end, result = time.monotonic() + seconds, []
        while (left := end - time.monotonic()) > 0:
            try:
                _, event = self.events.get(timeout=left)
            except queue.Empty:
                break
            if event and event['event'] == 'frame':
                result.append(event)
        return result

    def close(self):
        """Exit code of the program and the files that it has left."""
        self.process.stdin.close()
        try:
            code = self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = 'hangs'
        left = {p.name for p in self.folder.glob('*')}
        self.memory.close()
        shutil.rmtree(self.folder, True)
        if os.name == 'nt':
            left.discard('frames')  # Windows does not delete a file that somebody uses, here it is this test
        return code, left


def pixel(frame, x, y):
    at = 54 + (H - 1 - y) * ROW + x * 3
    return tuple(reversed(frame['pixels'][at:at + 3]))


def colours(frames, at=SQUARE):
    return [pixel(f, *at) for f in frames]


def main():
    show = Viewer()
    try:
        show.load(here.parent / 'pages/stages.html')  # the program keeps the commands until it is ready
        check('the program starts', show.wait('ready') is not None)
        first = show.wait('frame')
        check('the first frame comes', first is not None)
        if not first:
            return
        show.frames(0.5)
        check('the first frame shows the page', near(pixel(first, *SQUARE), COLOURS[0]), pixel(first, *SQUARE))
        check('the slide is under the page', near(pixel(first, *CORNER), BACKGROUND), pixel(first, *CORNER))

        # Entering a slide: the frames begin with the copy of the screen, then it turns into the page
        show.send('cover', bmp=str(show.folder / 'screen.bmp'))
        while (covered := show.wait('frame')) and not covered['covered']:
            pass
        check('a frame with the copy of the screen comes', covered is not None and near(pixel(covered, *SQUARE), COVER),
              covered and pixel(covered, *SQUARE))
        show.send('uncover')
        fading = show.frames(1)
        seen = colours(fading)
        check('the copy fades away gradually', len(set(seen)) >= 4, f'{len(seen)} frames, {len(set(seen))} colours')
        check('after it the page is live', bool(seen) and near(seen[-1], COLOURS[0]), seen[-1:])

        # A step plays its animation: many frames, the colour changes gradually, nothing still disappears
        show.send('next')
        check('the page answers', show.wait('stepped', 2) is not None)
        playing = show.frames(STEP + 0.5)
        seen = colours(playing)
        check('a step gives at least 15 frames a second', len(playing) >= 15 * STEP, f'{len(playing)} frames in {STEP + 0.5} s')
        check('the colour changes gradually', len(set(seen)) >= 8 and any(between(c, COLOURS[0], COLOURS[1]) for c in seen),
              f'{len(set(seen))} colours')
        still = colours(playing, STILL_AT)
        check('what does not move stays in every frame', bool(still) and all(near(c, STILL) for c in still),
              [c for c in still if not near(c, STILL)][:3])
        check('the step ends on its colour', bool(seen) and near(seen[-1], COLOURS[1]), seen[-1:])

        show.send('prev')
        back = show.frames(0.7)
        check('a step back', bool(back) and near(pixel(back[-1], *SQUARE), COLOURS[0]), back and pixel(back[-1], *SQUARE))
        show.send('prev')
        check('before the first step the page asks for the previous slide', show.wait('start', 3) is not None)

        # A page that hangs gives no answer, so the extension can stop the show. The program itself still obeys
        show.load(here.parent / 'pages/hang.html')
        show.send('next')
        check('a page that hangs does not answer', show.wait('stepped', 3) is None)
    finally:
        code, left = show.close()
        check('the program ends with the show', code == 0, f'exit code {code}')
        check('the program deletes the files of the show', not left, left)


if __name__ == '__main__':
    main()
    print('FAILED: ' + ', '.join(failures) if failures else 'PASSED')
    sys.exit(bool(failures))
