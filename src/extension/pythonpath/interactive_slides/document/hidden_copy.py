"""A copy of the document that nobody sees."""
import os
import secrets
import shutil
import tempfile

import uno

from .. import office


class HiddenCopy:
    """For changes that must not touch the document itself: `with HiddenCopy(document) as copy`.

    LibreOffice makes a copy only through a file. The file is encrypted and its password is not kept anywhere: the
    document may have a password of its own, and after a crash the file stays on the disk.
    """

    def __init__(self, document):
        self.document = None
        self.folder = tempfile.mkdtemp(prefix='interactive-slides-')
        url = uno.systemPathToFileUrl(os.path.join(self.folder, 'copy.odp'))
        password = secrets.token_hex()
        try:
            document.storeToURL(url, office.properties(FilterName='impress8', Password=password))
            self.document = office.desktop().loadComponentFromURL(
                url, '_blank', 0, office.properties(Hidden=True, PickListEntry=False, Password=password))
            if not self.document:
                raise OSError('LibreOffice has not opened the copy of the document')
        except Exception:
            self.close()
            raise

    def close(self):
        try:
            if self.document:
                self.document.close(True)
        finally:
            shutil.rmtree(self.folder, True)

    def __enter__(self):
        return self.document

    def __exit__(self, *_):
        self.close()
