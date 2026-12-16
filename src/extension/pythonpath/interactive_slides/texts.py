"""Interface texts."""
from . import office

TEXTS = {
    'open': ('Open', 'Открыть'),
    'replace': ('Replace HTML...', 'Заменить HTML...'),
    'export': ('Export HTML...', 'Экспортировать HTML...'),
    'insert_title': ('Insert an interactive slide', 'Вставить интерактивный слайд'),
    'insert_first': ('Open a presentation and select a slide first.', 'Сначала откройте презентацию и выберите слайд.'),
    'too_large': ('The file is larger than {limit} MB.', 'Файл больше {limit} МБ.'),
    'pptx_title': ('Save a copy for PowerPoint', 'Сохранить копию для PowerPoint'),
    'pptx_done': ('Saved. Interactive slides in the copy are ordinary pictures.',
                  'Сохранено. Интерактивные слайды в копии - обычные картинки.'),
    'works': ('Interactive slides will work in slide shows on this computer.',
              'Интерактивные слайды будут работать во время показа на этом компьютере.'),
    'missing': ('Interactive slides cannot run on this computer: a picture is shown instead.\n\n{help}\n\n{error}',
                'На этом компьютере интерактивные слайды не запустятся, вместо них видна картинка.\n\n{help}\n\n{error}'),
    'help_linux': ('Install WebKitGTK 4.1. The package is called libwebkit2gtk-4.1-0 in Debian and Ubuntu, '
                   'webkit2gtk4.1 in Fedora, webkit2gtk-4.1 in Arch and Manjaro.',
                   'Установите WebKitGTK 4.1. Пакет называется libwebkit2gtk-4.1-0 в Debian и Ubuntu, '
                   'webkit2gtk4.1 в Fedora, webkit2gtk-4.1 в Arch и Manjaro.'),
    'help_win32': ('Windows 10 version 1809 or newer and the Microsoft Edge WebView2 Runtime are needed. '
                   'It can be downloaded from https://developer.microsoft.com/microsoft-edge/webview2/',
                   'Нужны Windows 10 версии 1809 или новее и среда выполнения Microsoft Edge WebView2. '
                   'Её можно скачать с https://developer.microsoft.com/microsoft-edge/webview2/'),
    'help_other': ('The extension works in Linux and Windows on x86-64 processors.',
                   'Расширение работает в Linux и Windows на процессорах x86-64.'),
}
_language = None


def text(key, **values):
    global _language
    if _language is None:
        _language = office.setting('/org.openoffice.Setup/L10N', 'ooLocale') or 'en'
    english, russian = TEXTS[key]
    return (russian if _language.startswith('ru') else english).format(**values)
