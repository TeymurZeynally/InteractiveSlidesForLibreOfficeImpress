"""Windows of the interactive objects inside the window of the show.

LibreOffice draws ready frames there. The viewer makes them without a window of its own
and gives them through shared memory, the other messages go through stdin and stdout.
"""
import mmap
import os
import shutil
from enum import Enum, auto

import uno
import unohelper
from com.sun.star.awt import Rectangle, Size, WindowDescriptor, XBitmap, XPaintListener
from com.sun.star.awt.WindowClass import SIMPLE

from .. import office
from ..document import embedded

HEADER = 54  # BMP, see src/viewer/src/show/frames.rs
MARGIN = 4  # LibreOffice draws the previews a little aside, the frames must cover them


def frame_size(width, height):
    return HEADER + (width * 3 + 3) // 4 * 4 * height


class Memory:
    """Two frames: LibreOffice reads one while the viewer draws the other. They are not larger than the screen of the show."""

    def __init__(self, folder, width, height):
        with open(os.path.join(folder, 'frames'), 'w+b') as file:
            size = 2 * frame_size(width, height)
            file.truncate(size)
            self.map = mmap.mmap(file.fileno(), size)

    def frame(self, place, width, height):
        size = frame_size(width, height)
        return self.map[place * size:(place + 1) * size]

    def close(self):
        self.map.close()


class Bitmap(unohelper.Base, XBitmap):
    def __init__(self, width, height, data):
        self.size, self.data = Size(width, height), uno.ByteSequence(data)

    def getSize(self):
        return self.size

    def getDIB(self):
        return self.data

    def getMaskDIB(self):
        return uno.ByteSequence(b'')


def objects(slide):
    """Interactive objects, without those that lie wholly beside the slide or have no size."""
    return [s for s in embedded.shapes(slide)
            if s.Size.Width > 0 and s.Size.Height > 0
            and -s.Size.Width < s.Position.X < slide.Width and -s.Size.Height < s.Position.Y < slide.Height]


class Look(Enum):
    """What the windows can show. They appear only with a frame that repeats the screen, so nothing jumps."""
    LOADING = auto()  # no frame has come yet
    DRAWN = auto()  # the frames have the HTML
    COVERING = auto()  # the program has to put a copy of the screen over the HTML
    COVERED = auto()  # it has done it, the windows are still hidden
    SHOWN = auto()


class Windows(unohelper.Base, XPaintListener):
    """One slide: a window for every object, all of them show parts of the same frame."""

    def __init__(self, number, index, parent, slide, memory, folder):
        self.id, self.index, self.folder = number, index, folder  # number of this loading, the slide, files for the program
        area = parent.getPosSize()
        scale = min(area.Width / slide.Width, area.Height / slide.Height)
        # The slide keeps its proportions, the rest of the screen is black
        self.slide_size = round(slide.Width * scale), round(slide.Height * scale)
        left, top = (area.Width - self.slide_size[0]) // 2, (area.Height - self.slide_size[1]) // 2
        self.shapes = objects(slide)
        # x, y, width and height on the slide, in pixels: of the whole object and of its window
        self.bounds = [[v * scale for v in (s.Position.X, s.Position.Y, s.Size.Width, s.Size.Height)] for s in self.shapes]
        self.places = [self._cut(*b) for b in self.bounds]
        self.x, self.y = (min(p[i] for p in self.places) for i in (0, 1))
        self.width, self.height = (max(p[i] + p[i + 2] for p in self.places) - start for i, start in enumerate((self.x, self.y)))
        self.left, self.top = left + self.x, top + self.y  # position in the window of the show
        self.memory, self.parent, self.picture = memory, parent, None
        self.look = Look.LOADING
        self.screen = None  # the last copy
        self.windows = [self._window(parent, Rectangle(left + x, top + y, w, h)) for x, y, w, h in self.places]
        self.graphics = [w.createGraphics() for w in self.windows]

    def _cut(self, x, y, width, height):
        a, b = max(0, round(x) - MARGIN), max(0, round(y) - MARGIN)
        right, bottom = (min(side, round(end) + MARGIN) for side, end in zip(self.slide_size, (x + width, y + height)))
        return a, b, max(1, right - a), max(1, bottom - b)

    def _window(self, parent, bounds):
        window = office.create('com.sun.star.awt.Toolkit').createWindow(WindowDescriptor(
            Type=SIMPLE, WindowServiceName='window', Parent=parent, ParentIndex=-1, Bounds=bounds))
        window.addPaintListener(self)
        return window

    def rectangles(self):
        """Places of the objects in the frame, in pixels."""
        return [[x - self.x, y - self.y, w, h] for x, y, w, h in self.bounds]

    def take(self, place, covered):
        """A new frame is ready. `covered`: it begins with the copy of the screen."""
        self.picture = self.windows[0].createDisplayBitmap(Bitmap(self.width, self.height, self.memory.frame(place, self.width, self.height)))
        if self.look is Look.LOADING:
            self.look = Look.DRAWN
        elif self.look is Look.COVERING and covered:
            self.look = Look.COVERED
        self.draw()

    def show(self):
        self.look = Look.SHOWN
        for window in self.windows:
            window.setVisible(True)
        self.draw()

    def hide(self):
        if self.look is Look.SHOWN:
            self.look = Look.COVERED
        for window in self.windows:
            window.setVisible(False)

    def copy_screen(self):
        """Copies what LibreOffice has drawn in the place of the frames. Returns False if it has changed since the last copy."""
        last, self.screen = self.screen, self.parent.createBitmap(self.left, self.top, self.width, self.height).getDIB().value
        return self.screen == last

    def draw(self):
        if self.look is Look.SHOWN:
            for graphics, (x, y, w, h) in zip(self.graphics, self.places):
                graphics.draw(self.picture, x - self.x, y - self.y, w, h, 0, 0, w, h)

    def hit(self, x, y):
        """The point of the window of the show lies on an object."""
        x, y = x - self.left + self.x, y - self.top + self.y
        return self.look is Look.SHOWN and any(a <= x < a + w and b <= y < b + h for a, b, w, h in self.places)

    def close(self):
        self.look, self.picture = Look.LOADING, None
        for window in self.windows:
            window.removePaintListener(self)
            window.dispose()
        shutil.rmtree(self.folder, True)

    # XPaintListener

    def windowPaint(self, _event):
        self.draw()

    def disposing(self, _source):
        pass
