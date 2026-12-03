# Beta 3 backlog

Collected after Beta 2 (v3.0.0-beta.2). No development is planned until user feedback arrives.

* **Windows installer size.** Investigate why the installer grew from 71.6 MB (Beta 1, built on the development PC) to 157.4 MB (Beta 2, built by CI on a `windows-latest` runner). The Linux AppImage did not change size (172.6 MB). Compare the unpacked payloads and the PySide6 versions and pruning between the two builds.
* **Runtime version check.** Verify that the packaged application reports the correct version (`3.0.0-beta.2`) when run: title area label, About/diagnostics, crash reports and the installer's registry `DisplayVersion`. Beta 2 was confirmed only from the source tree and the build's self-test.
