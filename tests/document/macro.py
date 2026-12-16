"""Runs inside LibreOffice as a user macro: test.py copies it into the profile. The result goes to result.json."""
import json
import os
import traceback
import zipfile

import uno


def url(path):
    return uno.systemPathToFileUrl(path)


def run(*_args):
    folder = os.environ['TEST_FOLDER']
    result = {}
    try:
        steps(folder, os.environ['TEST_HTML'], result)
    except Exception:
        result['error'] = traceback.format_exc()
    with open(os.path.join(folder, 'result.json'), 'w') as f:
        json.dump(result, f)
    office_exit()


def office_exit():
    from interactive_slides import office
    office.in_main_thread(lambda: office.desktop().terminate())


def steps(folder, html, result):
    uno.getComponentContext().ServiceManager.createInstance('io.github.teymurzeynally.InteractiveSlides.Commands')
    from interactive_slides import office
    from interactive_slides.document import commands, content, embedded
    desktop = office.desktop()
    with open(html, 'rb') as f:
        source = f.read()

    document = desktop.loadComponentFromURL('private:factory/simpress', '_blank', 0, office.properties(Hidden=True))
    slide = document.DrawPages.getByIndex(0)
    shape = commands.insert_file(document, slide, html)
    result['preview'] = len(embedded.preview_of(shape))
    result['preview is drawn'] = embedded.preview_of(shape) != content.no_preview()

    first, second = os.path.join(folder, 'first.odp'), os.path.join(folder, 'second.odp')
    save(document, first)
    document.close(True)
    document = reopen(first)
    result['html after reopening'] = [embedded.html_of(s) == source for s in objects(document)]
    document.setModified(True)
    save(document, second)
    result['html inside the second copy'] = html_inside(second, source)

    powerpoint = os.path.join(folder, 'copy.pptx')
    commands.export_powerpoint(document, powerpoint)
    with zipfile.ZipFile(powerpoint) as z:
        result['pictures in pptx'] = sum('media' in n for n in z.namelist())
    document.close(True)

    # A document from somebody else: the preview and the name are broken, the HTML stays
    broken = os.path.join(folder, 'broken.odp')
    with zipfile.ZipFile(first) as old, zipfile.ZipFile(broken, 'w') as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename.endswith('preview.png'):
                data = data[:16] + bytes(8) + data[24:]  # the size is 0x0
            elif item.filename.endswith('about.json'):
                data = b'{"version": 1, "name": "../../a\\u0000b.html"}'
            new.writestr(item, data)
    document = reopen(broken)
    result['broken: html'] = [embedded.html_of(s) == source for s in objects(document)]
    result['broken: preview'] = [content.png_size(embedded.preview_of(s)) is not None for s in objects(document)]
    save(document, second)
    document.close(True)
    with zipfile.ZipFile(second) as z:
        result['broken: name'] = [json.loads(z.read(n))['name'] for n in z.namelist() if n.endswith('about.json')]

    # HTML over the limit is not read, but the document keeps it
    limit, content.LIMIT = content.LIMIT, len(source) - 1
    document = reopen(first)
    document.setModified(True)
    save(document, second)
    document.close(True)
    content.LIMIT = limit
    result['too large: html'] = html_inside(second, source)


def save(document, path):
    from interactive_slides import office
    document.storeToURL(url(path), office.properties(FilterName='impress8'))


def reopen(path):
    from interactive_slides import office
    return office.desktop().loadComponentFromURL(url(path), '_blank', 0, office.properties(Hidden=True))


def objects(document):
    from interactive_slides.document import embedded
    return list(embedded.shapes(document.DrawPages.getByIndex(0)))


def html_inside(path, source):
    with zipfile.ZipFile(path) as z:
        return [z.read(n) == source for n in z.namelist() if n.endswith('index.html')]
