"""A macro: builds the test presentation in the new presentation and saves it as TEST_FOLDER/deck.odp.

run.py copies it into the profile and starts it in LibreOffice: objects are inserted by the extension itself. See
the scenarios for what every slide checks. Effects of shapes are not saved in the file when a macro sets them,
run.py adds them after opening, see EFFECTS there.
"""
import os
import traceback

import uno
from com.sun.star.awt import Point, Size
from com.sun.star.beans import PropertyValue
from com.sun.star.lang import Locale

BACKGROUND = 0xDDEEDD
OVER = 0xFFCC66  # a shape with an effect that lies over the object


def build(*_):
    folder, pages = os.environ['TEST_FOLDER'], os.environ['TEST_PAGES']
    try:
        from interactive_slides import office
        from interactive_slides.document import commands
        # The new presentation that run.py has opened, the current component may be another window
        found = office.desktop().getComponents().createEnumeration()
        document = None
        while found.hasMoreElements():
            component = found.nextElement()
            if component.supportsService('com.sun.star.presentation.PresentationDocument') and not component.URL:
                document = component
        # The objects get the language of the document in their address, see the probe page
        document.CharLocale = Locale('ru', 'RU', '')
        slides = document.DrawPages
        while slides.Count < 8:
            slides.insertNewByIndex(slides.Count - 1)
        background = document.createInstance('com.sun.star.drawing.Background')
        background.FillStyle = uno.Enum('com.sun.star.drawing.FillStyle', 'SOLID')
        background.FillColor = BACKGROUND
        for i in range(slides.Count):
            slides.getByIndex(i).Layout = 20  # empty
            slides.getByIndex(i).Background = background

        def text(slide, value, y=300):
            shape = document.createInstance('com.sun.star.drawing.TextShape')
            slide.add(shape)
            shape.Position, shape.Size, shape.String, shape.CharHeight = Point(1000, y), Size(20000, 1500), value, 32
            return shape

        def insert(slide, name, x, y, width):
            shape = commands.insert_file(document, slide, os.path.join(pages, name))
            shape.setPosition(Point(x, y))
            shape.setSize(Size(width, width * 9 // 16))
            return shape

        stages = 'stages.html'
        first, second, third, fourth, fifth, sixth, seventh, last = (slides.getByIndex(i) for i in range(8))
        text(first, '1: text')

        text(second, '2: fade transition, a shape with an effect over the object')
        insert(second, stages, 2000, 2000, 24000)
        second.TransitionType, second.TransitionSubtype, second.TransitionDuration = 37, 101, 1.0  # fade
        over = document.createInstance('com.sun.star.drawing.RectangleShape')
        second.add(over)
        # Over the lower right part of the object, the square and the slider stay free
        over.Position, over.Size, over.FillColor, over.String = Point(14600, 9800), Size(10200, 2400), OVER, 'over the object'

        text(third, '3: plain HTML tries to get out')
        insert(third, 'probe.html', 2000, 2000, 24000)

        text(fourth, '4: two objects')
        insert(fourth, stages, 500, 2200, 13000)
        insert(fourth, stages, 14500, 8000, 13000)

        text(fifth, '5: text that appears by click')
        text(fifth, 'appeared', 1700)
        insert(fifth, stages, 2000, 3400, 21000)

        text(sixth, '6: HTML navigates itself')
        insert(sixth, 'nav.html', 2000, 2000, 24000)

        text(seventh, '7: HTML hangs on its step')
        insert(seventh, 'hang.html', 2000, 2000, 24000)

        text(last, '8: the last slide')
        insert(last, stages, 2000, 2000, 24000)

        document.storeToURL(uno.systemPathToFileUrl(os.path.join(folder, 'deck.odp')),
                            (PropertyValue(Name='FilterName', Value='impress8'),))
        result = 'ok'
    except Exception:
        result = traceback.format_exc()
    with open(os.path.join(folder, 'deck.log'), 'w', encoding='utf-8') as f:
        f.write(result)
