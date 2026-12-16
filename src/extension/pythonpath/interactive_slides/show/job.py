"""Waits for the beginning of a slide show."""
import unohelper
from com.sun.star.document import XEventListener
from com.sun.star.task import XJob

from .. import office, viewer
from ..document import embedded
from .show import Show

_watched = []  # documents with a listener


class DocumentJob(office.Service, XJob):
    """LibreOffice starts it for every window of a presentation, also for the window of a show."""
    NAME = office.PREFIX + 'DocumentJob'

    def __init__(self, _context):
        pass

    def execute(self, arguments):
        environment = next((a.Value for a in arguments if a.Name == 'Environment'), ())
        document = next((p.Value for p in environment if p.Name == 'Model'), None)
        if document and document not in _watched:
            _watched.append(document)
            document.addEventListener(DocumentListener(document))


class DocumentListener(unohelper.Base, XEventListener):
    """Only the document itself reports the beginning of a show, the presenter console learns about it in the same way."""

    def __init__(self, document):
        self.document = document
        self.show = None

    def notifyEvent(self, event):
        if event.EventName == 'OnStartPresentation':
            office.in_main_thread(self.start)
        elif event.EventName == 'OnEndPresentation':
            self.stop()

    def start(self):
        pages = self.document.DrawPages
        controller = self.document.Presentation.getController()
        if controller and viewer.program() and any(True for i in range(pages.Count) for _ in embedded.shapes(pages.getByIndex(i))):
            try:
                self.stop()
                self.show = Show(self.document, controller)
            except (viewer.ViewerError, OSError) as e:
                office.log('show:', e)  # the previews stay on the slides

    def stop(self):
        if self.show:
            self.show.finish()
            self.show = None

    def disposing(self, _source):
        self.stop()
        if self.document in _watched:
            _watched.remove(self.document)
