"""Profile pictures kept on disk between runs. Without this every start fetched every friend's picture again, and each fetch is
two billed requests to the account service. The service says how long a picture may be kept (its address changes with it)."""

from __future__ import annotations

import os

from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache
from PySide6.QtQml import QQmlNetworkAccessManagerFactory

MAX_BYTES = 20 * 1024 * 1024


class PictureCache(QQmlNetworkAccessManagerFactory):
    """Qt asks for one of these per thread that loads pictures."""

    def __init__(self, data_dir: str):
        super().__init__()
        self.folder = os.path.join(data_dir, "cache", "pictures")

    def create(self, parent):
        manager = QNetworkAccessManager(parent)
        cache = QNetworkDiskCache(manager)
        cache.setCacheDirectory(self.folder)
        cache.setMaximumCacheSize(MAX_BYTES)
        manager.setCache(cache)
        return manager
