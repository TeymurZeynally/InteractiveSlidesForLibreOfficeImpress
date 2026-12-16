"""What an embedded object keeps inside the document.

Storage inside .odp:
    Object N/index.html    the HTML as it was inserted
    Object N/preview.png   picture of the first step
    Object N/about.json    format version and the original file name

A document may come from somebody else, so nothing here is taken on trust.
"""
import json
import os
import struct

import uno
from com.sun.star.awt import Size

from .. import office, viewer

MEDIA_TYPE = 'application/vnd.interactive-slide'
READ, WRITE, TRUNCATE = 1, 4, 8  # com.sun.star.embed.ElementModes
# The preview looks like the live page on a screen of this width, with more pixels for larger screens
SCREEN_WIDTH, PREVIEW_ZOOM = 1920, 1.5
LIMIT = 100 * 2 ** 20  # bytes of the HTML, pages with pictures and sound inside are much smaller
PREVIEW_LIMIT, PREVIEW_SIDE = 50 * 2 ** 20, 20000  # bytes and pixels
NAME = 'slide.html'


class TooLarge(Exception):
    pass


class Content:
    def __init__(self, html=b'', preview=b'', name=NAME):
        self.html, self.name = html, clean_name(name)
        self.preview = preview if png_size(preview) else no_preview()

    @classmethod
    def from_file(cls, path, size, slide_width, language):
        """`size`: of the object on the slide."""
        if os.path.getsize(path) > LIMIT:
            raise TooLarge
        with open(path, 'rb') as f:
            html = f.read()
        try:
            preview = viewer.snapshot(html, *layout(size, slide_width), PREVIEW_ZOOM, language)
        except viewer.ViewerError:
            preview = b''
        return cls(html, preview, os.path.basename(path))

    @classmethod
    def read(cls, storage):
        """Without the HTML there is no object: LibreOffice shows its own picture of it."""
        html = _read(storage, 'index.html', LIMIT)
        return cls(html, _read_if_any(storage, 'preview.png', PREVIEW_LIMIT), _name(_read_if_any(storage, 'about.json', 10000)))

    def write(self, storage):
        _write(storage, 'index.html', self.html)
        _write(storage, 'preview.png', self.preview)
        _write(storage, 'about.json', json.dumps({'version': 1, 'name': self.name}, ensure_ascii=False).encode())
        storage.setPropertyValue('MediaType', MEDIA_TYPE)
        storage.commit()


def layout(size, slide_width):
    """Size of the HTML in CSS pixels, it does not depend on the screen."""
    scale = SCREEN_WIDTH / slide_width
    return max(1, round(size.Width * scale)), max(1, round(size.Height * scale))


def show_layout(png, size, slide_width):
    """The same layout as in the preview, if the proportions of the object have not been changed since then."""
    width, height = png_size(png)
    if png != no_preview() and abs(width * size.Height / (height * size.Width) - 1) < 0.02:
        return width / PREVIEW_ZOOM, height / PREVIEW_ZOOM
    return layout(size, slide_width)


def no_preview():
    with open(os.path.join(office.extension_folder(), 'no-preview.png'), 'rb') as f:
        return f.read()


def png_size(png):
    """Width and height in pixels, None if this is not a picture that can be shown."""
    if len(png) < 33 or not png.startswith(b'\x89PNG\r\n\x1a\n') or png[12:16] != b'IHDR':
        return None
    width, height = struct.unpack('>II', png[16:24])
    return (width, height) if 0 < width <= PREVIEW_SIDE and 0 < height <= PREVIEW_SIDE else None


def picture_size(png):
    """LibreOffice does not tell a loaded object its size, only the preview keeps the proportions."""
    width, height = png_size(png)
    return Size(16000, max(1, round(16000 * height / width)))


def clean_name(name):
    """The name of the file without folders: it is the title of the window and the name for the export."""
    name = name.replace('\\', '/').rsplit('/', 1)[-1] if isinstance(name, str) else ''
    return ''.join(c for c in name if c.isprintable()).strip()[:200] or NAME


def _name(about):
    try:
        return json.loads(about)['name']
    except (ValueError, KeyError, TypeError, RecursionError):
        return NAME


def _read(storage, name, limit):
    stream = storage.openStreamElement(name, READ).getInputStream()
    try:
        _, data = stream.readBytes(None, limit + 1)
    finally:
        stream.closeInput()
    if len(data) > limit:
        raise TooLarge(name)
    return data.value


def _read_if_any(storage, name, limit):
    try:
        return _read(storage, name, limit) if storage.hasByName(name) else b''
    except TooLarge:
        return b''


def _write(storage, name, data):
    stream = storage.openStreamElement(name, READ | WRITE | TRUNCATE).getOutputStream()
    stream.writeBytes(uno.ByteSequence(data))
    stream.closeOutput()
