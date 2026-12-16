"""Runs the HTML during a slide show.

The objects get windows inside the window of the show, see frames.py. The document is not changed.
Effects of LibreOffice come first, then the keys and clicks turn the steps of the HTML.
"""
import functools
import os
import shutil
import tempfile
import threading
import time
import traceback
from enum import Enum, auto

import unohelper
from com.sun.star.awt import XKeyHandler, XMouseClickHandler, XMouseMotionListener
from com.sun.star.presentation import XSlideShowListener

from . import background, frames
from .. import office, viewer
from ..document import content, embedded

# com.sun.star.awt.Key
DOWN, UP, LEFT, RIGHT, PAGE_UP, PAGE_DOWN, RETURN, BACKSPACE, SPACE = 1024, 1025, 1026, 1027, 1030, 1031, 1280, 1283, 1284
NEXT, PREVIOUS = {DOWN, RIGHT, PAGE_DOWN, RETURN, SPACE}, {UP, LEFT, PAGE_UP, BACKSPACE}
LEFT_BUTTON = 1  # com.sun.star.awt.MouseButton
STILL, STILL_LIMIT = 0.05, 1.5  # seconds: the slide does not change for so long, how long to wait for it
ANSWER_LIMIT, START_LIMIT = 5, 20  # seconds: a page that has not answered a key by then hangs. The program starts longer


class Phase(Enum):
    """What happens with the current slide. The phases go in this order, then the next slide begins from TRANSITION."""
    BETWEEN = auto()  # LibreOffice has ended a slide, the next one has not begun yet
    TRANSITION = auto()  # the slide comes to its place
    EFFECTS = auto()  # LibreOffice plays its own effects, previews are in the places of the objects. PageUp returns here
    STEPS = auto()  # the effects are over: if the slide has objects, they are live and get the keys and clicks
    FINISHED = auto()  # no live objects any more: the show has ended or the program does not work


def guarded(method):
    """An error ends only the live objects: the previews stay on the slides and LibreOffice gets its keys back."""
    @functools.wraps(method)
    def call(self, *args):
        try:
            return method(self, *args)
        except Exception:
            office.log(traceback.format_exc())
            self.finish()
            return False
    return call


def has_effects(slide):
    """The animation tree of a slide has sequences of effects, the main one is there even without effects."""
    def children(node):
        found = node.createEnumeration()
        while found.hasMoreElements():
            yield found.nextElement()
    return any(sequence.hasElements() for sequence in children(slide.AnimationNode))


class Show(unohelper.Base, XSlideShowListener, XKeyHandler, XMouseClickHandler, XMouseMotionListener):
    def __init__(self, document, controller):
        self.document, self.controller = document, controller
        self.view = document.CurrentController  # of the show, it is not the one of the editor
        self.phase = Phase.BETWEEN
        self.index = None  # current slide
        self.settled = None  # time when its transition was over
        self.windows = None  # of the current slide or of the next one that has objects, its page is loaded in advance
        self.loads = 0
        self.ready = False  # the program has started, it keeps the commands that come earlier
        self.asked = self.answered = 0  # keys that the page got and has answered
        self.dragged = None  # window that got the click, until the button is released
        self.taken = set()  # keys pressed for the HTML: their release is ours too, the presenter console acts on it
        self.window = self.view.Frame.ComponentWindow
        self.desktop = office.desktop()
        self.toolkit = office.create('com.sun.star.awt.Toolkit')
        area = self.window.getPosSize()
        self.memory = self.stage = self.background = None
        self.folder = tempfile.mkdtemp(prefix='interactive-slides-', dir=office.memory_folder())
        try:
            self.memory = frames.Memory(self.folder, area.Width, area.Height)
            self.stage = viewer.Stage(self.folder, area.Width, area.Height, self.later(self.on_stage), self.later(self.finish))
            self.background = background.Background(document, self.folder)
        except Exception:
            self.finish()
            raise
        # The presenter console has windows of its own, only the toolkit gives their keys
        self.toolkit.addKeyHandler(self)
        self.view.addMouseClickHandler(self)
        controller.addSlideShowListener(self)
        self.enter_slide()

    def later(self, action):
        """The same action, but in the main thread."""
        return lambda *args: office.in_main_thread(lambda: action(*args))

    def after(self, seconds, action, *args):
        timer = threading.Timer(seconds, self.later(action), args)
        timer.daemon = True
        timer.start()

    @property
    def live(self):
        """The objects of the current slide get the keys and clicks. LibreOffice is paused while it shows a black screen:
        after the last slide or if the presenter has asked for it. Then any key belongs to it."""
        return self.phase is Phase.STEPS and self.loaded(self.index) and not self.controller.isPaused()

    def loaded(self, index):
        return self.windows is not None and self.windows.index == index

    # Slides

    @guarded
    def enter_slide(self):
        index = self.controller.getCurrentSlideIndex()
        # With the presenter console LibreOffice may start the slide once more after its effects
        if self.phase is Phase.FINISHED or index == self.index and self.phase is not Phase.BETWEEN:
            return
        if not 0 <= index < self.controller.getSlideCount():
            return
        # Backwards LibreOffice comes to the end of a slide. From the black screen after the last slide it is the same slide
        back = self.index is not None and index <= self.index
        self.index, self.phase = index, Phase.TRANSITION
        if not self.loaded(index) or back:
            self.load(index, back)
        slide = self.controller.getSlideByIndex(index)
        # LibreOffice 26.2 does not call slideTransitionEnded
        self.after(slide.TransitionDuration if slide.TransitionType else 0, self.settle, index)

    @guarded
    def settle(self, index):
        """The transition is over. Two sources report it."""
        if self.phase is not Phase.TRANSITION or index != self.index:
            return
        self.phase, self.settled = Phase.EFFECTS, time.monotonic()
        if not self.loaded(index):
            following = next((i for i in range(index + 1, self.controller.getSlideCount()) if self.objects(i)), None)
            if following is not None and not self.loaded(following):
                self.load(following, False)

    @guarded
    def finish_effects(self, index):
        """The last effect of the slide is over or it has none."""
        self.settle(index)
        if self.phase is Phase.EFFECTS and index == self.index:
            self.phase = Phase.STEPS
            self.show_windows()

    def show_windows(self):
        """The first frame repeats what is on the screen, then it turns into the HTML, see stage.js.

        Only after the effects of the slide: the picture under the HTML has all shapes of the slide, also those that
        appear by click."""
        w = self.windows
        if self.live and w.look is frames.Look.DRAWN:
            w.look = frames.Look.COVERING
            self.cover(w)
        elif self.live and w.look is frames.Look.COVERED:
            w.show()
            self.stage.send('uncover')

    @guarded
    def return_windows(self):
        """After a black screen LibreOffice draws the whole slide again, also over the windows."""
        if self.live and self.windows.look is frames.Look.SHOWN:
            self.windows.hide()
            self.windows.look, self.settled = frames.Look.DRAWN, time.monotonic()
            self.show_windows()

    @guarded
    def cover(self, windows):
        if windows is not self.windows:
            return
        # The transition may last a little longer than its time
        if not windows.copy_screen() and time.monotonic() - self.settled < STILL_LIMIT:
            return self.after(STILL, self.cover, windows)
        path = os.path.join(windows.folder, 'screen.bmp')
        with open(path, 'wb') as f:
            f.write(windows.screen)
        self.stage.send('cover', bmp=path)

    def objects(self, index):
        return frames.objects(self.controller.getSlideByIndex(index))

    def load(self, index, last):
        self.unload()
        if not self.objects(index):
            return
        slide = self.controller.getSlideByIndex(index)
        self.loads += 1
        folder = os.path.join(self.folder, str(self.loads))
        os.mkdir(folder)
        self.windows = w = frames.Windows(self.loads, index, self.window, slide, self.memory, folder)
        objects = []
        for i, (shape, rect) in enumerate(zip(w.shapes, w.rectangles())):
            html, png, preview = os.path.join(folder, f'{i}.html'), os.path.join(folder, f'{i}.png'), embedded.preview_of(shape)
            with open(html, 'wb') as f:
                f.write(embedded.html_of(shape))
            with open(png, 'wb') as f:
                f.write(preview)
            objects.append({'html': html, 'preview': png, 'rect': rect,
                            'layout': content.show_layout(preview, shape.Size, slide.Width)})
        self.stage.send('load', id=w.id, last=last, objects=objects, lang=office.language(self.document),
                        size=[w.width, w.height],
                        background={'png': self.background.picture(slide, *w.slide_size), 'x': w.x, 'y': w.y})

    def unload(self):
        self.release()
        self.answered = self.asked  # the page that had to answer is gone
        if self.windows:
            windows, self.windows = self.windows, None
            self.stage.send('unload')
            windows.close()

    # The program

    @guarded
    def on_stage(self, event):
        kind = event['event']
        self.ready = True
        if self.phase is Phase.FINISHED or not self.windows or event.get('id') != self.windows.id:
            return
        if kind == 'frame':
            self.windows.take(event['place'], event['covered'])
            self.stage.send('ok')
            self.show_windows()
            return
        self.answered = min(self.answered + 1, self.asked)
        if kind == 'end' and self.live:
            self.controller.gotoNextSlide()
        elif kind == 'start' and self.live and (self.index > 0 or has_effects(self.controller.getSlideByIndex(0))):
            # Takes back the effects of the slide first. The previous slide opens with its effects finished
            self.phase = Phase.EFFECTS
            self.windows.hide()
            self.controller.gotoPreviousEffect()

    def step(self, command):
        self.stage.send(command)
        self.asked += 1
        self.after(ANSWER_LIMIT if self.ready else START_LIMIT, self.check_answer, self.asked)

    @guarded
    def check_answer(self, number):
        if self.answered < number and self.phase is not Phase.FINISHED:
            office.log('show: the page does not answer')
            self.finish()

    def finish(self):
        """Every part is closed even if another one fails."""
        if self.phase is Phase.FINISHED:
            return
        self.phase = Phase.FINISHED
        for action in (self.unload, lambda: self.toolkit.removeKeyHandler(self), lambda: self.view.removeMouseClickHandler(self),
                       # The program before the files: Windows does not delete the files that it still uses
                       *(part.close for part in (self.stage, self.memory, self.background) if part)):
            try:
                action()
            except Exception:
                office.log(traceback.format_exc())
        shutil.rmtree(self.folder, True)

    # XKeyHandler

    @guarded
    def keyPressed(self, event):
        step = 'next' if event.KeyCode in NEXT else 'prev' if event.KeyCode in PREVIOUS else None
        if not step or event.Modifiers or not self.live or self.in_editor():
            return False
        self.step(step)
        self.taken.add(event.KeyCode)
        return True

    @guarded
    def keyReleased(self, event):
        if event.KeyCode in self.taken:
            self.taken.discard(event.KeyCode)
            return True
        return self.live and event.KeyCode in NEXT | PREVIOUS and not self.in_editor()

    def in_editor(self):
        """The key belongs to an ordinary LibreOffice window, not to the show or the presenter console."""
        window = self.toolkit.getActiveTopWindow()
        show = self.view.Frame
        opened = self.desktop.getFrames()
        return any(frame.ContainerWindow == window
                   for frame in (opened.getByIndex(i) for i in range(opened.Count)) if frame != show)

    # XMouseClickHandler: the click goes to the HTML, beside it works as a key

    @guarded
    def mousePressed(self, event):
        if event.Buttons != LEFT_BUTTON or not self.live:
            return False
        if self.windows.hit(event.X, event.Y):
            self.send_mouse('press', event)
            self.release()
            # The handler reports only clicks, the movements come from the window itself
            self.dragged = event.Source
            self.dragged.addMouseMotionListener(self)
        else:
            self.step('next')
        return True

    @guarded
    def mouseReleased(self, event):
        if self.dragged:
            self.send_mouse('release', event)
            self.release()
            return True
        return self.live and event.Buttons == LEFT_BUTTON

    def send_mouse(self, kind, event):
        self.stage.send('mouse', kind=kind, x=event.X - self.windows.left, y=event.Y - self.windows.top)

    def release(self):
        if self.dragged:
            dragged, self.dragged = self.dragged, None
            dragged.removeMouseMotionListener(self)

    # XMouseMotionListener

    @guarded
    def mouseDragged(self, event):
        if self.dragged:
            self.send_mouse('move', event)

    def mouseMoved(self, _event):
        pass

    # XSlideShowListener

    def slideTransitionStarted(self):
        self.enter_slide()

    def slideTransitionEnded(self):
        self.later(self.settle)(self.index)

    def slideAnimationsEnded(self):
        # Also comes right before LibreOffice leaves the slide by itself, so the slide is checked a little later
        self.later(self.finish_effects)(self.index)

    @guarded
    def slideEnded(self, _reverse):
        if self.phase is Phase.FINISHED:
            return
        self.phase = Phase.BETWEEN
        if self.loaded(self.index):
            self.unload()

    def paused(self):
        pass

    def resumed(self):
        self.later(self.return_windows)()

    def hyperLinkClicked(self, _link):
        pass

    def beginEvent(self, _node):
        pass

    def endEvent(self, _node):
        pass

    def repeat(self, _node, _count):
        pass

    def disposing(self, _source):
        self.finish()
