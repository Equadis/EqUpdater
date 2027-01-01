"""Install every addon of the Forever list from its real latest release, into a throwaway folder, and say what came of it.

    python tools/qa/forever_addons.py [folder ...]

Needs the network, and one GitHub API request for each addon (60 an hour without an account). Exits 1 when an entry of
``equpdater/core/forever_addons.py`` does not install, or two of them bring the same folder.
"""

import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def main() -> int:
    box = tempfile.mkdtemp(prefix="equ-forever-addons-")
    os.environ.update(APPDATA=box, XDG_CONFIG_HOME=box)
    from equpdater.core import addon_releases, addons, clients
    from equpdater.core.forever_addons import INTERFACE
    clients.activate(os.path.join(box, "data"), "forever")
    game = os.path.join(box, "_forever_")
    home = os.path.join(game, "Interface", "AddOns")
    owner, needs, bad = {}, {}, 0
    try:
        os.makedirs(game)
        for entry in clients.FOREVER.release_addons:
            if len(sys.argv) > 1 and entry.folder not in sys.argv[1:]:
                continue
            start = time.time()
            try:
                record = addon_releases.install(game, entry)
            except Exception as e:                                             # noqa: BLE001
                bad += 1
                print(f"FAIL {entry.folder}: {e!r}")
                continue
            named = []
            for n in record["folders"]:
                toc = addons.read_toc_file(addons.find_toc(os.path.join(home, n), n))
                tocs = [addons.read_toc_file(os.path.join(home, n, f)) for f in os.listdir(os.path.join(home, n)) if f.endswith(".toc")]
                if any(INTERFACE.search(t.get("Interface", "")) for t in tocs):
                    named.append(n)
                    needs.setdefault(entry.folder, set()).update(
                        d.strip() for d in (toc.get("Dependencies") or toc.get("RequiredDeps") or "").split(",") if d.strip())
                if owner.setdefault(n, entry.folder) != entry.folder:
                    bad += 1
                    print(f"FAIL {entry.folder}: {n} also comes with {owner[n]}")
            print(f"ok   {entry.folder}: {entry.repo} {record['sha']} ({record['release']['published'][:10]}), {len(record['folders'])} folders, "
                  f"{len(named)} name this client, {time.time() - start:.0f} s")
        for folder, wanted in needs.items():
            if missing := {d for d in wanted - set(owner) if not d.startswith("Blizzard_")}:
                print(f"note {folder} needs {', '.join(sorted(missing))}")
    finally:
        shutil.rmtree(box, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
