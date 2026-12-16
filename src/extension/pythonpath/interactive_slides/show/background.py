"""Pictures of the slides for the page of the viewer."""
import os

import uno

from .. import office
from ..document import embedded
from ..document.hidden_copy import HiddenCopy


class Background:
    """Pictures of the slides without the interactive objects. The objects are removed from a hidden copy of the document."""

    def __init__(self, document, folder):
        self.folder, self.pictures = folder, {}
        self.copy = HiddenCopy(document)
        pages = self.copy.document.DrawPages
        for i in range(pages.Count):
            for shape in list(embedded.shapes(pages.getByIndex(i))):
                shape.Parent.remove(shape)

    def picture(self, slide, width, height):
        """Path of a PNG. The slide belongs to the original document."""
        key = slide.Number, width, height
        if key not in self.pictures:
            path = os.path.join(self.folder, 'slide-' + '-'.join(map(str, key)) + '.png')
            export = office.create('com.sun.star.drawing.GraphicExportFilter')
            export.setSourceDocument(self.copy.document.DrawPages.getByIndex(slide.Number - 1))
            size = uno.Any('[]com.sun.star.beans.PropertyValue', office.properties(PixelWidth=width, PixelHeight=height))
            export.filter(office.properties(URL=uno.systemPathToFileUrl(path), MediaType='image/png', FilterData=size))
            self.pictures[key] = path
        return self.pictures[key]

    def close(self):
        self.copy.close()
