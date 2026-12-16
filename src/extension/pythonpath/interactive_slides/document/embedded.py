"""The embedded object: gives LibreOffice the picture, the menu commands and a place in the file. See content.py."""
import sys

import uno
import unohelper
from com.sun.star.awt import Size
from com.sun.star.datatransfer import DataFlavor
from com.sun.star.document import EventObject
from com.sun.star.embed import (VerbDescriptor, VisualRepresentation, XEmbeddedObject, XEmbedObjectFactory,
                                XEmbedPersist)
from com.sun.star.io import IOException, XInputStreamProvider
from com.sun.star.lang import XInitialization

from .. import office, viewer
from ..texts import text
from .content import LIMIT, Content, TooLarge, picture_size

CLASS_ID = '5B0E7C52-3D1B-4C57-9B2E-6E1C5A7F1D30'
READ, WRITE, TRUNCATE = 1, 4, 8  # com.sun.star.embed.ElementModes
LOADED, RUNNING = 0, 1  # com.sun.star.embed.EmbedStates
ON_CONTAINER_MENU = 2  # com.sun.star.embed.VerbAttributes
OPEN, REPLACE, EXPORT = 0, 1, 2


class EmbeddedSlide(unohelper.Base, XEmbeddedObject, XEmbedPersist, XInitialization, XInputStreamProvider):
    def __init__(self):
        self.content = Content()
        self.state = LOADED
        self.size = Size(16000, 9000)
        self.client = None
        self.listeners = []
        self.storage = self.entry = None
        self.pending = None  # storage and name given by storeAsEntry until saveCompleted

    @property
    def ratio(self):
        return self.size.Width / max(1, self.size.Height)

    # XInitialization: LibreOffice creates an empty object, then it gets its content, see fill

    def initialize(self, arguments):
        html, preview, name = arguments
        self.take(Content(html.value, preview.value, name))

    def take(self, content):
        self.content, self.state = content, RUNNING
        self.storeOwn()
        # LibreOffice asks for a new picture after this event
        for listener in list(self.listeners):
            listener.notifyEvent(EventObject(self, 'OnVisAreaChanged'))

    # XEmbedPersist

    def setPersistentEntry(self, parent, name, mode, _media, _object):
        exists = parent.hasByName(name)
        self.entry, self.storage = name, parent.openStorageElement(name, READ | WRITE)
        if mode == 0 and exists:  # com.sun.star.embed.EntryInitModes.DEFAULT_INIT
            try:
                self.content = Content.read(self.storage)
            except TooLarge as e:
                raise IOException(f'{e} is too large', self)
            self.size = picture_size(self.content.preview)
        else:
            self.state = RUNNING
            self.content.write(self.storage)

    def storeToEntry(self, parent, name, _media, _object):
        self.content.write(parent.openStorageElement(name, READ | WRITE | TRUNCATE))

    def storeAsEntry(self, parent, name, _media, _object):
        storage = parent.openStorageElement(name, READ | WRITE | TRUNCATE)
        self.content.write(storage)
        self.pending = storage, name

    def saveCompleted(self, use_new):
        if self.pending and use_new:
            self.storage, self.entry = self.pending
        self.pending = None

    def storeOwn(self):
        self.content.write(self.storage)

    def hasEntry(self):
        return self.entry is not None

    def getEntryName(self):
        return self.entry

    def isReadonly(self):
        return False

    def reload(self, _media, _object):
        pass

    # XVisualObject

    def setVisualAreaSize(self, _aspect, size):
        self.size = size

    def getVisualAreaSize(self, _aspect):
        return self.size

    def getMapUnit(self, _aspect):
        return 0  # 1/100 mm

    def getPreferredVisualRepresentation(self, _aspect):
        flavor = DataFlavor('image/png', 'png', uno.getTypeByName('[]byte'))
        return VisualRepresentation(flavor, uno.ByteSequence(self.content.preview))

    # XInputStreamProvider: the HTML for other parts of the extension, see html_of

    def createInputStream(self):
        return office.stream(self.content.html)

    # XClassifiedObject

    def getClassID(self):
        return uno.ByteSequence(bytes.fromhex(CLASS_ID.replace('-', '')))

    def getClassName(self):
        return 'Interactive slide'

    def setClassInfo(self, _id, _name):
        pass

    def getComponent(self):
        return None

    # XEmbeddedObject

    def changeState(self, state):
        self.state = min(state, RUNNING)

    def getReachableStates(self):
        return LOADED, RUNNING

    def getCurrentState(self):
        return self.state

    def getSupportedVerbs(self):
        return tuple(VerbDescriptor(i, text(key), 0, ON_CONTAINER_MENU)
                     for i, key in ((OPEN, 'open'), (REPLACE, 'replace'), (EXPORT, 'export')))

    def doVerb(self, verb):
        if verb == REPLACE:
            self.replace()
        elif verb == EXPORT:
            self.export()
        else:
            self.open()

    def setClientSite(self, client):
        self.client = client

    def getClientSite(self):
        return self.client

    def update(self):
        pass

    def setUpdateMode(self, _mode):
        pass

    def getStatus(self, _aspect):
        return 0

    def setContainerName(self, _name):
        pass

    def addStateChangeListener(self, _listener):
        pass

    def removeStateChangeListener(self, _listener):
        pass

    def addEventListener(self, listener):
        self.listeners.append(listener)

    def removeEventListener(self, listener):
        if listener in self.listeners:
            self.listeners.remove(listener)

    def addCloseListener(self, _listener):
        pass

    def removeCloseListener(self, _listener):
        pass

    def close(self, _ownership):
        self.listeners.clear()

    # Commands

    def open(self):
        try:
            viewer.open_window(self.content.html, self.content.name, self.ratio,
                               office.language(office.desktop().getCurrentComponent()))
        except (viewer.ViewerError, OSError) as e:
            office.message(missing_text(e), 'WARNINGBOX')

    def replace(self):
        path = office.pick_file(title=text('replace').rstrip('.'))
        if path:
            try:
                self.take(Content.from_file(path, *self.place()))
            except TooLarge:
                return office.message(too_large_text(), 'WARNINGBOX')
            office.desktop().getCurrentComponent().setModified(True)

    def place(self):
        """Size of the object, width of the slide and language of the document.

        The shape may have been stretched, LibreOffice does not report it. The menu works on the selected shape.
        """
        document = office.desktop().getCurrentComponent()
        selection = document.getCurrentSelection()
        for shape in shapes(selection) if selection is not None and hasattr(selection, 'Count') else ():
            return shape.Size, document.CurrentController.CurrentPage.Width, office.language(document)
        return self.size, self.size.Width, office.language(document)

    def export(self):
        path = office.pick_file(save=True, title=text('export').rstrip('.'), name=self.content.name)
        if path:
            with open(path, 'wb') as f:
                f.write(self.content.html)


def missing_text(error):
    system = sys.platform if viewer.program() else 'other'
    return text('missing', help=text('help_' + system), error=error)


def too_large_text():
    return text('too_large', limit=LIMIT // 2 ** 20)


class ObjectFactory(office.Service, XEmbedObjectFactory):
    NAME = office.PREFIX + 'ObjectFactory'

    def __init__(self, _context):
        pass

    def createInstanceUserInit(self, _id, _name, parent, entry, mode, media, object_):
        slide = EmbeddedSlide()
        slide.setPersistentEntry(parent, entry, mode, media, object_)
        return slide


def shapes(container):
    """Interactive objects of a slide, also inside groups."""
    for i in range(container.Count):
        shape = container.getByIndex(i)
        if shape.ShapeType == 'com.sun.star.drawing.GroupShape':
            yield from shapes(shape)
        elif shape.ShapeType.endswith('.OLE2Shape') and shape.CLSID.upper() == CLASS_ID:
            yield shape


# LibreOffice returns the object of a shape as a UNO proxy, so its Python attributes are out of reach

def fill(shape, content):
    shape.EmbeddedObject.initialize((uno.ByteSequence(content.html), uno.ByteSequence(content.preview), content.name))


def html_of(shape):
    stream = shape.EmbeddedObject.createInputStream()
    _, data = stream.readBytes(None, LIMIT)
    stream.closeInput()
    return data.value


def preview_of(shape):
    return shape.EmbeddedObject.getPreferredVisualRepresentation(1).Data.value
