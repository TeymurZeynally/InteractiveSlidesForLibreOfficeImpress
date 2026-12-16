"""Menu commands."""
import os
import re

import uno
from com.sun.star.awt import Point, Size
from com.sun.star.task import XJobExecutor

from . import embedded
from .. import office, viewer
from ..texts import text
from .content import Content, TooLarge
from .hidden_copy import HiddenCopy

MARGIN = 0.03  # of the slide width, on every side


class Commands(office.Service, XJobExecutor):
    NAME = office.PREFIX + 'Commands'

    def __init__(self, _context):
        pass

    def trigger(self, command):
        {'insert': insert, 'pptx': save_for_powerpoint, 'check': check}[command]()


def insert():
    document = office.desktop().getCurrentComponent()
    slide = getattr(document.CurrentController, 'CurrentPage', None)
    if slide is None:
        return office.message(text('insert_first'))
    path = office.pick_file(title=text('insert_title'))
    if path:
        try:
            document.CurrentController.select(insert_file(document, slide, path))
        except TooLarge:
            return office.message(embedded.too_large_text(), 'WARNINGBOX')
        try:
            viewer.check()
        except viewer.ViewerError as e:
            office.message(embedded.missing_text(e), 'WARNINGBOX')


def insert_file(document, slide, path):
    with open(path, 'rb') as f:
        position, size = free_place(slide, design_ratio(f.read(5000)))
    content = Content.from_file(path, size, slide.Width, office.language(document))
    shape = document.createInstance('com.sun.star.drawing.OLE2Shape')
    slide.add(shape)
    shape.setPosition(position)
    shape.setSize(size)
    shape.CLSID = embedded.CLASS_ID
    embedded.fill(shape, content)
    shape.setPosition(position)
    shape.setSize(size)
    shape.Name = os.path.splitext(os.path.basename(path))[0]
    return shape


def design_ratio(html):
    """Width to height from <meta name="slide-size" content="1600x740">."""
    found = re.search(rb'<meta\s+name="slide-size"\s+content="(\d+)\s*x\s*(\d+)"', html)
    width, height = map(int, found.groups()) if found else (16, 9)
    return width / height if width and height else 16 / 9


def free_place(slide, ratio):
    """The largest rectangle of this ratio under the title, in the middle of the free space."""
    margin = round(slide.Width * MARGIN)
    top = margin
    for i in range(slide.Count):
        shape = slide.getByIndex(i)
        if shape.ShapeType == 'com.sun.star.presentation.TitleTextShape':
            bottom = shape.Position.Y + shape.Size.Height
            if bottom < slide.Height / 2:
                top = max(top, bottom)
    width, height = slide.Width - 2 * margin, slide.Height - top - margin
    fitted = min(width, round(height * ratio))
    size = Size(fitted, round(fitted / ratio))
    return Point((slide.Width - size.Width) // 2, top + (height - size.Height) // 2), size


def save_for_powerpoint():
    """PowerPoint does not know our objects, so the copy gets pictures in their places."""
    document = office.desktop().getCurrentComponent()
    title = os.path.splitext(document.getTitle())[0]
    path = office.pick_file(save=True, title=text('pptx_title'), name=title + '.pptx', extension='pptx', label='PowerPoint')
    if path:
        export_powerpoint(document, path)
        office.message(text('pptx_done'))


def export_powerpoint(document, path):
    with HiddenCopy(document) as copy:
        for i in range(copy.DrawPages.Count):
            replace_with_pictures(copy, copy.DrawPages.getByIndex(i))
        copy.storeToURL(uno.systemPathToFileUrl(path), office.properties(FilterName='Impress MS PowerPoint 2007 XML'))


def replace_with_pictures(document, slide):
    provider = office.create('com.sun.star.graphic.GraphicProvider')
    for shape in list(embedded.shapes(slide)):
        picture = document.createInstance('com.sun.star.drawing.GraphicObjectShape')
        picture.Graphic = provider.queryGraphic(office.properties(InputStream=office.stream(embedded.preview_of(shape))))
        parent = shape.getParent()
        parent.add(picture)
        picture.setPosition(shape.Position)
        picture.setSize(shape.Size)
        picture.ZOrder = shape.ZOrder
        parent.remove(shape)


def check():
    try:
        viewer.check()
        office.message(text('works'))
    except viewer.ViewerError as e:
        office.message(embedded.missing_text(e), 'WARNINGBOX')
