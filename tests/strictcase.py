"""Linux's file names on any machine: inside ``root``, a path spelled in another case than the file on disk does not
exist. On a case-sensitive filesystem nothing is patched, because that is already true there."""

import builtins
import os
from unittest import mock


class StrictCase:
    READS = ((os, "listdir"), (os, "scandir"), (os, "stat"), (os.path, "exists"), (os.path, "isfile"),
             (os.path, "isdir"), (os.path, "getsize"), (os.path, "getmtime"), (builtins, "open"))
    ANSWERS_FALSE = ("exists", "isfile", "isdir")

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.listdir = os.listdir
        self.patches = []

    def _misspelled(self, path) -> bool:
        if not isinstance(path, (str, os.PathLike)):
            return False
        path = os.path.abspath(os.fspath(path))
        if not path.startswith(self.root + os.sep):
            return False
        folder = self.root
        for part in path[len(self.root) + 1:].split(os.sep):
            try:
                names = self.listdir(folder)
            except OSError:
                return False
            if part not in names:
                return part.lower() in [n.lower() for n in names]
            folder = os.path.join(folder, part)
        return False

    def __enter__(self):
        probe = os.path.join(self.root, "CaseProbe")
        with open(probe, "w"):
            pass
        folds = os.path.exists(probe.lower().replace(self.root.lower(), self.root))
        os.remove(probe)
        for owner, name in self.READS if folds else ():
            real = getattr(owner, name)

            def strict(path=".", *args, _real=real, _name=name, **kw):
                if self._misspelled(path):
                    if _name in self.ANSWERS_FALSE:
                        return False
                    raise FileNotFoundError(2, "No such file or directory", os.fspath(path))
                return _real(path, *args, **kw)
            self.patches.append(mock.patch.object(owner, name, strict))
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()
