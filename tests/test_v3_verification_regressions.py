"""Found by real downloads: a new custom mod read "can't check", and a quarantined download showed a raw Errno 22."""
import errno
import unittest
from unittest import mock

from equpdater import platforms
from equpdater.core import fileops


class TestQuarantinedDownloadSaysWhy(unittest.TestCase):
    def classify(self, error, evidence):
        with mock.patch.object(fileops, "defender_evidence", lambda path: evidence), \
                mock.patch.object(platforms, "WINDOWS", True):
            return fileops.classify(error, "C:/game/_mod_tmp_X.zip")

    def test_errno_22_with_a_defender_record_is_antivirus(self):
        self.assertEqual(self.classify(OSError(errno.EINVAL, "Invalid argument"), True), fileops.ANTIVIRUS)

    def test_errno_22_without_a_record_blames_nothing(self):
        for evidence in (False, None):
            self.assertEqual(self.classify(OSError(errno.EINVAL, "Invalid argument"), evidence), fileops.OTHER)

    def test_windows_own_virus_code_is_antivirus(self):
        error = OSError(errno.EINVAL, "virus")
        error.winerror = 225
        self.assertEqual(self.classify(error, None), fileops.ANTIVIRUS)


if __name__ == "__main__":
    unittest.main()
