"""Opt-in checks. Fixed GitHub API paths and GitHub's own file host, no ambient credentials."""
import hashlib
import http.client
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import threading
import time
from urllib.parse import urlsplit

from . import __version__

API = "/repos/maddixmhn/arx-man"
PACKAGES = {
    "deb": ("deb", "/usr/bin/apt", "install"),
    "rpm": ("rpm", "/usr/bin/dnf", "install"),
    "archlinux": ("pkg.tar.zst", "/usr/bin/pacman", "-U"),
}


def get(host, path, accept):
    conn = http.client.HTTPSConnection(host, timeout=20)
    try:
        conn.request("GET", path, headers={"User-Agent": "ARX-Man", "Accept": accept})
        response = conn.getresponse()
        data = response.read(16 * 1024 * 1024)
        if len(data) >= 16 * 1024 * 1024:
            raise ValueError
        return response.status, response.getheader("Location"), data
    finally:
        conn.close()


def fetch(path):
    file = path.startswith("/releases/assets/")
    status, location, data = get("api.github.com", API + path,
                                 "application/octet-stream" if file else "application/vnd.github+json")
    if file and status == 302:
        # GitHub hands release files over to its own file host. One step, and only there.
        url = urlsplit(location or "")
        if url.scheme != "https" or not re.fullmatch(r"[a-z0-9-]+\.githubusercontent\.com", url.netloc):
            raise ValueError
        status, _, data = get(url.netloc, url.path + "?" + url.query, "application/octet-stream")
    if status == 404 and path == "/releases/latest":
        return b"null"
    if status != 200:
        raise OSError
    return data


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", tag):
        raise ValueError
    return tuple(map(int, tag[1:].split(".")))


def replace(root, data):
    current = root / "arx_man"
    previous = root / ".arx-previous"
    with tempfile.TemporaryDirectory(dir=root) as work:
        stage = Path(work)
        incoming = previous
        if data is not None:
            incoming = stage / "arx_man"
            total = 0
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                for member in archive:
                    path = Path(member.name)
                    total += member.size
                    if (not path.parts or path.parts[0] != "arx_man" or ".." in path.parts
                            or total > 32_000_000 or not (member.isdir() or member.isfile())):
                        raise ValueError
                    if member.isdir():
                        (stage / path).mkdir(parents=True, exist_ok=True)
                    else:
                        (stage / path).parent.mkdir(parents=True, exist_ok=True)
                        with (stage / path).open("xb") as target:
                            target.write(archive.extractfile(member).read())
        if incoming.is_symlink() or not (incoming / "__main__.py").is_file():
            raise ValueError
        old = stage / "old"
        current.rename(old)
        try:
            incoming.rename(current)
        except OSError:
            old.rename(current)
            raise
        if previous.exists():
            previous.rename(stage / "discard")
        old.rename(previous)


class Updates:
    def __init__(self, folder, root=Path(__file__).resolve().parents[1], request=fetch):
        self.root, self.request = root, request
        self.lock = threading.Lock()
        self.file = folder / "updates.json"
        self.data = None
        self.done = False
        try:
            self.state = json.loads(self.file.read_text())
        except (OSError, ValueError):
            self.state = {}
        if self.state.get("status") in ("ready", "restart"):
            self.state.pop("status")
            self.save()
        if self.state.get("offer") and version(self.state["offer"]["tag"]) <= version("v" + __version__):
            self.state.pop("offer")
            self.state["status"] = "current"
        self.kind = "unknown"
        marker = root / ".arx-install"
        if marker.is_file():
            kind = marker.read_text().strip()
            if kind == "folder" or (root == Path("/usr/share/arx-man") and kind in PACKAGES):
                self.kind = kind

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        tmp.replace(self.file)

    def check(self):
        self.data = None
        self.state.pop("offer", None)
        self.state.update(last=time.time(), status="offline")
        self.save()
        release = json.loads(self.request("/releases/latest"))
        if release is None or version(release["tag_name"]) <= version("v" + __version__):
            return "current"
        ext = PACKAGES[self.kind][0] if self.kind in PACKAGES else "tar.gz"
        name = "arx-man." + ext
        asset = next(a for a in release["assets"] if a["name"] == name)
        digest = asset["digest"]
        if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
            raise ValueError
        self.state["offer"] = dict(tag=release["tag_name"], notes=str(release.get("body") or ""),
                                   name=name, digest=digest, asset=int(asset["id"]))
        return "available"

    def act(self, action):
        if action in ("enable", "disable"):
            self.state["enabled"] = action == "enable"
            self.save()
            return
        if self.done or (not self.state.get("enabled") and action != "rollback"):
            return
        if action in ("check", "auto"):
            if action == "check" or time.time() - self.state.get("last", 0) >= 86400:
                return self.check()
            return
        if self.kind == "unknown":
            return "unknown"
        if action == "rollback" and self.kind == "folder":
            replace(self.root, None)
        elif action == "download":
            offer = self.state["offer"]
            version(offer["tag"])
            self.data = None
            raw = self.request("/releases/assets/%d" % offer["asset"])
            if "sha256:" + hashlib.sha256(raw).hexdigest() != offer["digest"]:
                return "checksum"
            self.data = raw
            return "ready"
        elif action == "install" and self.data:
            if self.kind == "folder":
                replace(self.root, self.data)
            else:
                ext, manager, flag = PACKAGES[self.kind]
                with tempfile.TemporaryDirectory() as work:
                    path = Path(work) / ("arx-man." + ext)
                    path.write_bytes(self.data)
                    result = subprocess.run(["/usr/bin/pkexec", manager, flag, "-y", str(path)]
                                            if flag == "install" else
                                            ["/usr/bin/pkexec", manager, flag, "--noconfirm", str(path)])
                    if result.returncode:
                        return "refused"
        else:
            return
        self.done = True
        self.data = None
        self.state.pop("offer", None)
        return "restart"

    def run(self, action):
        with self.lock:
            try:
                status = self.act(action)
            except PermissionError:
                status = "refused"
            except (OSError, http.client.HTTPException):
                status = "offline" if action in ("auto", "check", "download") else "failed"
            except (ValueError, KeyError, TypeError, StopIteration, tarfile.TarError, EOFError):
                status = "invalid"
            if status:
                self.state["status"] = status
                self.save()
            return dict(self.state, kind=self.kind, ready=self.data is not None,
                        rollback=self.kind == "folder" and (self.root / ".arx-previous").is_dir())
