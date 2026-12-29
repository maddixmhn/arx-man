import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from arx_man import updates


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / ".arx-install").write_text("folder")
        self.main = self.root / "arx_man" / "__main__.py"
        self.main.parent.mkdir()
        self.main.write_text("old")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as archive:
            item = tarfile.TarInfo("arx_man/__main__.py")
            item.size = 3
            archive.addfile(item, io.BytesIO(b"new"))
        self.raw = buf.getvalue()
        self.asset = {"id": 7, "name": "arx-man.tar.gz", "digest": "sha256:" + hashlib.sha256(self.raw).hexdigest()}
        self.release = {"tag_name": "v99.1.0", "body": "Changes", "assets": [self.asset]}
        self.calls = []
        self.app = self.start()

    def start(self):
        return updates.Updates(self.root, self.root, self.server)

    def server(self, path):
        self.calls.append(path)
        if path == "/releases/latest":
            return json.dumps(self.release).encode()
        self.assertEqual(path, "/releases/assets/7")
        return self.raw

    def check(self):
        self.app.run("enable")
        return self.app.run("check")

    def test_consent_and_clock(self):
        for action in ("auto", "check", "download"):
            self.app.run(action)
        self.assertFalse(self.calls)
        with patch.object(updates.time, "time", return_value=100000) as clock:
            self.assertEqual(self.check()["offer"]["notes"], "Changes")
            clock.return_value += 86399
            self.start().run("auto")
            self.assertEqual(len(self.calls), 1)
            clock.return_value += 1
            self.start().run("auto")
            self.assertEqual(len(self.calls), 2)
            self.start().run("disable")
            clock.return_value += 86400
            self.start().run("auto")
            self.assertEqual(len(self.calls), 2)

    def test_versions(self):
        for tag in ("v" + updates.__version__, "v0.0.0", "v2.a.1", "v1.2", "v01.2.3", None):
            with self.subTest(tag=tag):
                self.release["tag_name"] = tag
                self.app.state.clear()
                self.assertEqual(self.check()["status"], "current" if tag in
                                 ("v" + updates.__version__, "v0.0.0") else "invalid")

    def test_network(self):
        self.app.request = unittest.mock.Mock(side_effect=OSError)
        self.assertEqual(self.check()["status"], "offline")
        self.start().run("auto")
        self.assertFalse(self.calls)

    def test_bad_digest(self):
        self.check()
        self.raw += b"x"
        self.assertEqual(self.app.run("download")["status"], "checksum")
        self.app.run("install")
        self.assertEqual(self.main.read_text(), "old")

    def test_folder_and_rollback(self):
        self.check()
        self.assertTrue(self.app.run("download")["ready"])
        self.assertEqual(self.main.read_text(), "old")
        self.assertEqual(self.app.run("install")["status"], "restart")
        self.assertEqual(self.main.read_text(), "new")
        self.start().run("disable")
        self.assertEqual(self.start().run("rollback")["status"], "restart")
        self.assertEqual(self.main.read_text(), "old")

    def test_unknown(self):
        (self.root / ".arx-install").unlink()
        self.app = self.start()
        self.check()
        self.assertEqual(self.app.run("download")["status"], "unknown")
        self.assertEqual(len(self.calls), 1)

    def test_denied(self):
        self.check()
        self.app.run("download")
        with patch.object(updates, "replace", side_effect=PermissionError):
            self.assertEqual(self.app.run("install")["status"], "refused")

    def test_system_prompt(self):
        for kind in updates.PACKAGES:
            self.app.kind = kind
            self.app.state.clear()
            self.asset["name"] = "arx-man." + updates.PACKAGES[kind][0]
            self.check()
            self.app.data = self.raw
            with patch.object(updates.subprocess, "run") as call:
                call.return_value.returncode = 126
                self.assertEqual(self.app.run("install")["status"], "refused")
                self.assertEqual(call.call_args.args[0][:2], ["/usr/bin/pkexec", updates.PACKAGES[kind][1]])

    def test_file_only_from_github(self):
        seen = []

        def server(target):
            def get(host, path, accept):
                seen.append(host)
                return (302, target, b"") if host == "api.github.com" else (200, None, b"file")
            return patch.object(updates, "get", get)

        with server("https://release-assets.githubusercontent.com/a?b=c"):
            self.assertEqual(updates.fetch("/releases/assets/7"), b"file")
        self.assertEqual(seen, ["api.github.com", "release-assets.githubusercontent.com"])
        for target in (None, "http://release-assets.githubusercontent.com/a", "https://example.com/a",
                       "https://release-assets.githubusercontent.com.example.com/a",
                       "https://x@release-assets.githubusercontent.com/a"):
            seen.clear()
            with server(target):
                self.assertRaises(ValueError, updates.fetch, "/releases/assets/7")
            self.assertEqual(seen, ["api.github.com"])

    def test_no_redirect(self):
        with patch.object(updates.http.client, "HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value.status = 302
            self.assertRaises(OSError, updates.fetch, "/releases/latest")
            conn.assert_called_once_with("api.github.com", timeout=20)
