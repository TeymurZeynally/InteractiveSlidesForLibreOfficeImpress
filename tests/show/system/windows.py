"""Keys, mouse and copies of the screen in Windows. They go to the real screen of the session where the test runs."""
import ctypes
import ctypes.wintypes as types
import json
import os
import struct
import subprocess
import sys
import time

from picture import Picture

PROGRAM = os.path.dirname(sys.executable)  # Python of LibreOffice lies beside soffice.exe
SOFFICE, UNOPKG = os.path.join(PROGRAM, 'soffice.exe'), os.path.join(PROGRAM, 'unopkg.com')
KEYS = {'next': 0x22, 'prev': 0x21, 'end': 0x23, 'home': 0x24, 'escape': 0x1B, 'blank': 0x42}  # virtual key codes

user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user.SetProcessDpiAwarenessContext(-4)  # per monitor: pixels of the screen, not scaled ones
for function in (user.GetDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
    function.restype = ctypes.c_void_p
gdi.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi.SelectObject.argtypes = [ctypes.c_void_p] * 2
gdi.BitBlt.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_void_p] + [ctypes.c_int] * 2 + [types.DWORD]
gdi.GetDIBits.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_uint] * 2 + [ctypes.c_void_p] * 2 + [ctypes.c_uint]

SCREENS = user.GetSystemMetrics(80)  # SM_CMONITORS
SCALE = 1.0  # all coordinates are pixels of the screen
# The picture covers all screens, from the left top corner of them all
ORIGIN = user.GetSystemMetrics(76), user.GetSystemMetrics(77)  # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
SIZE = user.GetSystemMetrics(78), user.GetSystemMetrics(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN


def _show_screen():
    """Left, top, width and height of the screen of the show on the picture: LibreOffice shows the slides on a screen
    that is not the main one, if there is one."""
    screens = []

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', types.DWORD), ('monitor', types.RECT), ('work', types.RECT), ('flags', types.DWORD)]

    @ctypes.WINFUNCTYPE(types.BOOL, types.HMONITOR, types.HDC, ctypes.POINTER(types.RECT), types.LPARAM)
    def found(monitor, dc, rect, data):
        info = MonitorInfo(ctypes.sizeof(MonitorInfo))
        user.GetMonitorInfoW(monitor, ctypes.byref(info))
        r = info.monitor
        screens.append((info.flags & 1, (r.left - ORIGIN[0], r.top - ORIGIN[1], r.right - r.left, r.bottom - r.top)))
        return True

    user.EnumDisplayMonitors(None, None, found, 0)
    return sorted(screens)[0][1]  # MONITORINFOF_PRIMARY is 1, the other screens come first


SHOW = _show_screen()

_screen = user.GetDC(None)
_memory = gdi.CreateCompatibleDC(_screen)
_bitmap = gdi.CreateCompatibleBitmap(_screen, *SIZE)
gdi.SelectObject(_memory, _bitmap)
# A negative height gives the top row first
_header = struct.pack('<IiiHHIIiiII', 40, SIZE[0], -SIZE[1], 1, 32, 0, 0, 0, 0, 0, 0)


def grab():
    gdi.BitBlt(_memory, 0, 0, SIZE[0], SIZE[1], _screen, *ORIGIN, 0x00CC0020)  # SRCCOPY
    data = ctypes.create_string_buffer(SIZE[0] * SIZE[1] * 4)
    gdi.GetDIBits(_memory, _bitmap, 0, SIZE[1], data, ctypes.create_string_buffer(_header, 44), 0)
    return Picture(SIZE[0], SIZE[1], data.raw)


def key(name):
    code = KEYS[name]
    user.keybd_event(code, user.MapVirtualKeyW(code, 0), 0, 0)
    user.keybd_event(code, user.MapVirtualKeyW(code, 0), 2, 0)


def move(x, y):
    user.SetCursorPos(int(x + ORIGIN[0]), int(y + ORIGIN[1]))
    time.sleep(0.03)


def press():
    user.mouse_event(2, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTDOWN
    time.sleep(0.05)


def release():
    user.mouse_event(4, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTUP
    time.sleep(0.05)


def focus(window_area):
    """Windows gives the keys only to the program that the user has touched: a click on the title of its window."""
    move(window_area.X + window_area.Width / 2 - ORIGIN[0], window_area.Y + 12 - ORIGIN[1])  # move() counts from ORIGIN
    press()
    release()
    time.sleep(0.5)


def viewers(profile):
    """Programs of the show started from this profile."""
    script = ("Get-CimInstance Win32_Process -Filter \"Name='slide-viewer.exe'\" | "
              "Select-Object ProcessId, ExecutablePath | ConvertTo-Json -Compress")
    out = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, text=True).stdout.strip()
    found = json.loads(out) if out else []
    found = found if isinstance(found, list) else [found]
    return [p['ProcessId'] for p in found if (p.get('ExecutablePath') or '').lower().startswith(str(profile).lower())]


def kill(pids):
    for pid in pids:
        subprocess.run(['taskkill', '/f', '/pid', str(pid)], capture_output=True)
