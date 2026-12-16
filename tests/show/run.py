#!/usr/bin/env python3
"""Slide shows in LibreOffice with real keys and clicks. The tests look at the screen, not only at the slide numbers.

    tests/show/run.py [--folder FOLDER] [SCENARIO...]

Linux: start it with tests/show/linux.sh, which gives it a private virtual screen. Windows: run it with Python of
LibreOffice in a session that nobody uses, the keys and clicks go to the real screen.

The extension from dist/ is installed into an empty profile. A macro builds the test presentation (deck.py), every
scenario from scenarios/ opens it anew. Copies of the screen are saved in FOLDER/shots.
"""
import argparse
import http.server
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import traceback

import uno
import unohelper
from com.sun.star.awt import XCallback

here = pathlib.Path(__file__).resolve().parent
root = here.parent.parent
sys.path[:0] = [str(here), str(here.parent / 'pages')]
from stages import COLOURS, CORNER, SQUARE, STEP, STILL, STILL_AT, between, colour, near  # noqa: E402

if os.name == 'nt':
    from system import windows as system  # noqa: E402
else:
    from system import linux as system  # noqa: E402

SLIDE_BACKGROUND = (0xDD, 0xEE, 0xDD)  # as in deck.py
OVER = (0xFF, 0xCC, 0x66)
OVER_AT = (14600 + 1000, 9800 + 400)  # a point of the shape over the object of slide 2, beside its text
# Shapes with effects by click: slide, text of the shape, effect. A macro cannot save them, see deck.py
EFFECTS = [(1, 'over the object', 'FADE_FROM_LEFT'), (4, 'appeared', 'APPEAR')]
PROBE_BLOCKED, PROBE_PASSED, PROBE_ADDRESS = (0, 160, 80), (200, 0, 0), (40, 80, 220)

started = time.time()
results = []


def say(*parts):
    print(f'{time.time() - started:7.2f}', *parts, flush=True)


def check(name, ok, detail=''):
    results.append((scenario_name, name, bool(ok)))
    say(('ok  ' if ok else 'FAIL') + f' {name}' + (f': {detail}' if detail != '' else ''))
    return ok


# --- LibreOffice ---

class Call(unohelper.Base, XCallback):
    def __init__(self, action):
        self.action, self.done, self.result, self.error = action, threading.Event(), None, None

    def notify(self, _data):
        try:
            self.result = self.action()
        except Exception as e:
            self.error = e
        self.done.set()


def in_main_thread(action, wait=True):
    """LibreOffice for Windows crashes if another process closes its windows from another thread."""
    call = Call(action)
    services.createInstance('com.sun.star.awt.AsyncCallback').addCallback(call, None)
    if not wait:
        return
    if not call.done.wait(30):
        raise TimeoutError('LibreOffice is busy')
    if call.error:
        raise call.error
    return call.result


def prepare_profile(folder):
    profile = folder / 'profile'
    office = f'-env:UserInstallation={profile.as_uri()}'
    subprocess.run([system.UNOPKG, 'add', '-f', '-s', office, str(root / 'dist/interactive-slides-for-libreoffice-impress.oxt')],
                   check=True, timeout=180)
    scripts = profile / 'user/Scripts/python'
    scripts.mkdir(parents=True, exist_ok=True)
    shutil.copy(here / 'deck.py', scripts / 'deck.py')
    # No dialogs on the first start: they would take the keys
    settings = profile / 'user/registrymodifications.xcu'
    text = settings.read_text(encoding='utf-8')
    items = ''.join(f'<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="{name}" oor:op="fuse">'
                    f'<value>false</value></prop></item>' for name in ('ShowTipOfTheDay', 'FirstRun'))
    settings.write_text(text.replace('</oor:items>', items + '</oor:items>'), encoding='utf-8')
    return profile, office


def start_office(folder, office):
    temp = folder / 'temp'
    temp.mkdir(exist_ok=True)
    pipe = f'slides{os.getpid()}'
    # The same profile also as a bootstrap variable in the environment: on Windows soffice.bin sometimes restarts on
    # the first start and the restarted one does not get -env:UserInstallation, it keeps the environment
    environment = {**os.environ, 'UserInstallation': office.split('=', 1)[1],
                   'TEST_FOLDER': str(folder), 'TEST_PAGES': str(here.parent / 'pages'),
                   'INTERACTIVE_SLIDES_LOG': str(folder / 'extension.log'),
                   'TMPDIR': str(temp), 'TEMP': str(temp), 'TMP': str(temp)}
    process = subprocess.Popen([system.SOFFICE, '--norestore', '--nologo', f'--accept=pipe,name={pipe};urp;', office],
                               env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    resolver = uno.getComponentContext().ServiceManager.createInstance('com.sun.star.bridge.UnoUrlResolver')
    for _ in range(200):
        try:
            return process, temp, resolver.resolve(f'uno:pipe,name={pipe};urp;StarOffice.ComponentContext').ServiceManager
        except Exception:
            time.sleep(0.3)
    raise TimeoutError('LibreOffice does not answer')


def build_deck(folder):
    document = desktop.loadComponentFromURL('private:factory/simpress', '_blank', 0, ())
    time.sleep(2)
    helper = services.createInstance('com.sun.star.frame.DispatchHelper')
    macro = 'vnd.sun.star.script:deck.py$build?language=Python&location=user'
    # The macro answers in deck.log: it may build longer than one call waits
    in_main_thread(lambda: helper.executeDispatch(document.CurrentController.Frame, macro, '', 0, ()), wait=False)
    log = folder / 'deck.log'
    for _ in range(600):
        if log.exists():
            break
        time.sleep(0.5)
    result = log.read_text(encoding='utf-8') if log.exists() else 'no answer from the macro'
    document.setModified(False)
    in_main_thread(lambda: document.close(True))
    if result != 'ok':
        raise RuntimeError('the test presentation is not built:\n' + result)


class Server(http.server.BaseHTTPRequestHandler):
    """Pages under test must never reach it."""
    hits = []

    def do_GET(self):
        Server.hits.append(self.path)
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        # Red as in probe.html: seen on the screen if a frame has opened it
        self.wfile.write(b'<body style="background: rgb(200, 0, 0)">')

    def log_message(self, *_):
        pass


# --- What scenarios use ---

class Box:
    """An object on the screen, in pixels."""

    def __init__(self, x, y, width, height):
        self.x, self.y, self.width, self.height = x, y, width, height

    def at(self, x, y):
        """A point of the 800x450 page of stages.html."""
        return self.x + x / 800 * self.width, self.y + y / 450 * self.height

    @property
    def area(self):
        return self.x, self.y, self.width, self.height


def point(x, y):
    """A point of the slide, in 1/100 mm, on the picture of the screens: the slide keeps its proportions in the middle
    of the screen of the show."""
    slide = document.DrawPages.getByIndex(0)
    left, top, width, height = system.SHOW
    scale = min(width / slide.Width, height / slide.Height)
    return (left + (width - slide.Width * scale) / 2 + x * scale, top + (height - slide.Height * scale) / 2 + y * scale)


def objects(index):
    """Objects of the slide on the screen of the show."""
    slide = document.DrawPages.getByIndex(index)
    found = []
    for shape in (slide.getByIndex(i) for i in range(slide.Count)):
        if shape.ShapeType == 'com.sun.star.drawing.OLE2Shape':
            (left, top), (right, bottom) = point(shape.Position.X, shape.Position.Y), point(
                shape.Position.X + shape.Size.Width, shape.Position.Y + shape.Size.Height)
            found.append(Box(left, top, right - left, bottom - top))
    return found


def wait(seconds):
    time.sleep(seconds)


def controller():
    return document.Presentation.getController()


def slide():
    """Number of the slide on the show from 0, None without a show."""
    try:
        return controller().getCurrentSlideIndex() if controller() else None
    except Exception:
        return None


def start(pause=3, only=None):
    """`only`: a custom slide show of this slide."""
    if only is not None:
        shows = document.CustomPresentations
        custom = shows.createInstance()
        custom.insertByIndex(0, document.DrawPages.getByIndex(only))
        shows.insertByName('only', custom)
        document.Presentation.CustomShow = 'only'
        document.setModified(False)
    system.focus(document.CurrentController.Frame.ContainerWindow.getPosSize())
    in_main_thread(document.Presentation.start)
    for _ in range(100):
        if controller():
            break
        time.sleep(0.1)
    wait(pause)


def end(pause=1.5):
    if controller():
        in_main_thread(document.Presentation.end)
    wait(pause)


def go(index, pause=2.5):
    in_main_thread(lambda: controller().gotoSlideIndex(index))
    wait(pause)


def key(name, pause=STEP + 0.8):
    system.key(name)
    wait(pause)


def click(x, y, pause=1.0):
    system.move(x, y)
    system.press()
    system.release()
    wait(pause)


def drag(start_point, end_point, moves=30):
    """Presses at `start_point` and holds the button at `end_point`, release() lets it go."""
    system.move(*start_point)
    system.press()
    for i in range(1, moves + 1):
        system.move(*(a + (b - a) * i / moves for a, b in zip(start_point, end_point)))


def release(pause=0.5):
    system.release()
    wait(pause)


shots = [0]


def shot(name):
    shots[0] += 1
    picture = system.grab()
    picture.save(str(folder / 'shots' / scenario_name / f'{shots[0]:02}-{name}.png'))
    return picture


def square(picture, box):
    return picture.colour(*box.at(*SQUARE))


def expect(picture, box, t, name):
    """The square of stages.html shows the moment `t`."""
    seen = square(picture, box)
    return check(name, near(seen, colour(t), 12), f'{seen}, expected {colour(t)}')


def kill_viewers():
    system.kill(system.viewers(profile))


def run_scenario(name):
    global document, scenario_name
    scenario_name = name
    shots[0] = 0
    (folder / 'shots' / name).mkdir(parents=True, exist_ok=True)
    say(f'=== {name}')
    Server.hits.clear()
    document = desktop.loadComponentFromURL((folder / 'deck.odp').as_uri(), '_blank', 0, ())
    wait(2)
    for index, text, effect in EFFECTS:
        page = document.DrawPages.getByIndex(index)
        for shape in (page.getByIndex(i) for i in range(page.Count)):
            if getattr(shape, 'String', None) == text:
                shape.Effect = uno.Enum('com.sun.star.presentation.AnimationEffect', effect)
    document.setModified(False)
    try:
        path = here / 'scenarios' / f'{name}.py'
        # A copy, so that names of one scenario do not replace the names of this file
        exec(compile(path.read_text(encoding='utf-8'), str(path), 'exec'), dict(globals()))
    except Exception:
        check('the scenario runs to the end', False, traceback.format_exc())
    finally:
        try:
            end(0)
        except Exception:
            pass
        for _ in range(20):
            if not system.viewers(profile):
                break
            wait(0.5)
        check('no program of the show is left', not system.viewers(profile))
        folders = {temp, pathlib.Path(os.environ.get('XDG_RUNTIME_DIR') or temp)}
        # On Windows the program keeps the data of WebView2 between shows
        kept = 'interactive-slides-for-libreoffice-impress'
        left = [p.name for f in folders for p in f.glob('interactive-slides-*') if p.name != kept]
        check('no temporary files are left', not left, left)
        check('the document is not modified', not document.isModified())
        check('no page has reached the network', not Server.hits, Server.hits)
        document.setModified(False)
        in_main_thread(lambda: document.close(True))
        wait(1)


def main():
    global folder, profile, temp, services, desktop
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder', default=None)
    parser.add_argument('scenarios', nargs='*')
    arguments = parser.parse_args()
    names = arguments.scenarios or sorted(p.stem for p in (here / 'scenarios').glob('*.py'))
    import tempfile
    folder = pathlib.Path(arguments.folder or tempfile.mkdtemp(prefix='slides-show-test-')).resolve()
    if folder.exists():
        shutil.rmtree(folder / 'shots', ignore_errors=True)
        for old in ('deck.odp', 'deck.log', 'extension.log'):
            (folder / old).unlink(missing_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    say('folder', folder, 'screens', system.SCREENS, 'show', system.SHOW)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 8765), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shutil.rmtree(folder / 'profile', ignore_errors=True)
    profile, office = prepare_profile(folder)
    process, temp, services = start_office(folder, office)
    desktop = services.createInstance('com.sun.star.frame.Desktop')
    try:
        build_deck(folder)
        say('the test presentation is built')
        for name in names:
            run_scenario(name)
    finally:
        try:
            in_main_thread(desktop.terminate)
            process.wait(30)
        except Exception:
            process.kill()
        server.shutdown()

    failed = [f'{s}: {n}' for s, n, ok in results if not ok]
    log = folder / 'extension.log'
    if failed and log.exists() and log.stat().st_size:
        print('\nextension.log:\n' + log.read_text(encoding='utf-8', errors='replace')[-3000:])
    print(f'\n{len(results) - len(failed)} of {len(results)} checks passed')
    print('FAILED\n  ' + '\n  '.join(failed) if failed else 'PASSED')
    sys.exit(bool(failed))


scenario_name = 'start'
if __name__ == '__main__':
    main()
