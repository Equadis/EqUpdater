"""Every Python method a signal is connected to must be a declared @Slot.

Connecting a plain method makes PySide rewrite that one object's QMetaObject at run time. QML caches what it knows about a
type by the metaobject's address, so once such an object is freed and the address is used again, a later window can read
every property of a bridge as "undefined" (seen on Linux CI with ChatBridge and ServerBridge)."""
import os
import unittest
from unittest import mock

from tests.test_v3_qt import HAVE_QT, Base


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestBridgeSlots(Base):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ)            # start() sets EQU3_*: later tests must not see them
        env.start()
        self.addCleanup(env.stop)

    def test_no_object_the_interface_reads_had_its_metaobject_rewritten(self):
        from PySide6.QtCore import QObject
        for name, obj in self.start().items():
            if isinstance(obj, QObject):
                made, live = type(obj).staticMetaObject, obj.metaObject()
                added = [bytes(live.method(i).name()).decode() for i in range(live.methodOffset(), live.methodCount())]
                self.assertEqual((live.methodCount(), live.methodOffset()), (made.methodCount(), made.methodOffset()),
                                 f"{name}: {added}")


if __name__ == "__main__":
    unittest.main()
