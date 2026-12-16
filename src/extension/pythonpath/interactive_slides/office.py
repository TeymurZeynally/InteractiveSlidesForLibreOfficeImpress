"""Small helpers around the UNO API."""
import os
import traceback

import uno
import unohelper
from com.sun.star.awt import XCallback
from com.sun.star.beans import PropertyValue
from com.sun.star.lang import XServiceInfo

PREFIX = 'io.github.teymurzeynally.InteractiveSlides.'


def log(*parts):
    """Writes to the file from INTERACTIVE_SLIDES_LOG, LibreOffice has no console of its own."""
    path = os.environ.get('INTERACTIVE_SLIDES_LOG')
    if path:
        with open(path, 'a', encoding='utf-8') as f:
            print(*parts, file=f)


class Service(unohelper.Base, XServiceInfo):
    """Base of every registered service: NAME is both the implementation and the service name."""
    NAME = ''

    def getImplementationName(self):
        return self.NAME

    def supportsService(self, name):
        return name == self.NAME

    def getSupportedServiceNames(self):
        return (self.NAME,)


def context():
    return uno.getComponentContext()


def create(name, *args):
    manager = context().ServiceManager
    if args:
        return manager.createInstanceWithArgumentsAndContext(name, args, context())
    return manager.createInstanceWithContext(name, context())


def desktop():
    return create('com.sun.star.frame.Desktop')


def stream(data):
    """XInputStream with these bytes."""
    result = create('com.sun.star.io.SequenceInputStream')
    result.initialize((uno.ByteSequence(data),))
    return result


def properties(**values):
    return tuple(PropertyValue(Name=n, Value=v) for n, v in values.items())


class _Call(unohelper.Base, XCallback):
    def __init__(self, action):
        self.action = action

    def notify(self, _data):
        try:
            self.action()
        except Exception:
            log(traceback.format_exc())
            raise


def in_main_thread(action):
    """UNO calls that touch the interface are safe only in the main thread."""
    create('com.sun.star.awt.AsyncCallback').addCallback(_Call(action), None)


def language(document):
    """Language of the document as a BCP 47 tag, for example ru or pt-BR, or '' if it is not set.
    GenericDrawingDocument.CharLocale is the default locale of the document."""
    locale = getattr(document, 'CharLocale', None)
    if locale is None:
        return ''
    if locale.Language == 'qlt':  # the whole tag is in Variant
        return locale.Variant
    return '-'.join(part for part in (locale.Language, locale.Country) if part)


def setting(path, name):
    provider = create('com.sun.star.configuration.ConfigurationProvider')
    access = provider.createInstanceWithArguments(
        'com.sun.star.configuration.ConfigurationAccess', properties(nodepath=path))
    return access.getByName(name)


def memory_folder():
    """A folder of Linux that only this user can read and that is in the memory, not on the disk. None if there is none."""
    folder = os.environ.get('XDG_RUNTIME_DIR')
    return folder if folder and os.path.isdir(folder) else None


def extension_folder():
    info = context().getByName('/singletons/com.sun.star.deployment.PackageInformationProvider')
    url = info.getPackageLocation('io.github.teymurzeynally.interactive-slides-for-libreoffice-impress')
    return uno.fileUrlToSystemPath(url)


def parent_window():
    frame = desktop().getCurrentFrame()
    return frame.ContainerWindow if frame else None


def message(text, kind='INFOBOX'):
    box = create('com.sun.star.awt.Toolkit').createMessageBox(
        parent_window(), uno.Enum('com.sun.star.awt.MessageBoxType', kind), 1, 'Interactive Slides', text)
    box.execute()
    box.dispose()


def pick_file(save=False, title='', name='', extension='html', label='HTML'):
    """Path of the chosen file or None."""
    template = uno.getConstantByName('com.sun.star.ui.dialogs.TemplateDescription.' + (
        'FILESAVE_AUTOEXTENSION' if save else 'FILEOPEN_SIMPLE'))
    picker = create('com.sun.star.ui.dialogs.FilePicker', template)
    if title:
        picker.setTitle(title)
    patterns = '*.html;*.htm' if extension == 'html' and not save else '*.' + extension
    picker.appendFilter(label, patterns)
    picker.setCurrentFilter(label)
    if name:
        picker.setDefaultName(name)
    if not picker.execute():
        return None
    path = uno.fileUrlToSystemPath(picker.getSelectedFiles()[0])
    if save and not path.lower().endswith('.' + extension):
        path += '.' + extension
    return path
