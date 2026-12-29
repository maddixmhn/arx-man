"""The local web server. It listens on this computer only and answers only to whoever holds the key."""
import argparse, hmac, json, os, re, secrets, shutil, subprocess, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import __version__, machine, models
from .mind import Mind
from .router import PRESETS, Exhausted, Refused, Router

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


class Config:
    """Settings and keys in one file that only this user can read."""

    def __init__(self, folder):
        self.file = Path(folder) / "config.json"
        self.file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.data = json.loads(self.file.read_text())
        except FileNotFoundError:
            self.data = {}
        for k, v in {"door": secrets.token_urlsafe(24), "api": "arx-" + secrets.token_urlsafe(24), "model": "", "first": "local", "providers": []}.items():
            self.data.setdefault(k, v)
        self.save()

    def __call__(self):
        return self.data

    def save(self):
        new = self.file.with_suffix(".new")
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.data, f, indent=1)
        new.replace(self.file)

    def public(self):
        """What the screen may know. A key never leaves this file; only its last four letters do."""
        d = self.data
        return {"model": d["model"], "first": d["first"], "providers": [{**p, "keys": ["…" + k[-4:] for k in p["keys"]]} for p in d["providers"]]}


setting = threading.Lock()


def helper():
    """A system such as ARX OS puts an installer for the model runner here. It must belong to root, so no other program can swap it."""
    p = Path(os.environ.get("ARX_RUNNER") or "/usr/libexec/arx-runner")
    try:
        s = p.stat()
    except OSError:
        return None
    if os.environ.get("ARX_RUNNER"):
        return [str(p)]
    return ["pkexec", str(p)] if s.st_uid == 0 and not s.st_mode & 0o022 and shutil.which("pkexec") else None


def make(config, router, mind, port):
    from .updates import Updates
    updates = Updates(config.file.parent)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def send(self, body, status=200, kind="application/json", **head):
            b = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if kind == "application/json" else body).encode()
            self.send_response(status)
            for k, v in {"content-type": kind, "content-length": str(len(b)), "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "x-frame-options": "DENY",
                         "content-security-policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'", **{k.replace("_", "-"): v for k, v in head.items()}}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

        def stream(self, rows, kind="application/x-ndjson"):
            self.send_response(200); self.send_header("content-type", kind); self.send_header("cache-control", "no-store"); self.send_header("connection", "close"); self.end_headers(); self.close_connection = True
            try:
                for r in rows:
                    self.wfile.write(r if isinstance(r, bytes) else (json.dumps(r, ensure_ascii=False) + "\n").encode()); self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                getattr(rows, "close", lambda: None)()

        def body(self):
            n = int(self.headers.get("content-length") or 0)
            if n > 30_000_000:
                raise ValueError("Too large")
            d = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(d, dict):
                raise ValueError("An object is expected")
            return d

        def at_home(self):
            """Stops other web pages: a foreign name for this address, or a request sent from another site."""
            origin = self.headers.get("origin")
            return self.headers.get("host") in hosts and (not origin or urllib.parse.urlsplit(origin).netloc in hosts)

        def known(self):
            m = re.search(r"(?:^|;\s*)arx=([\w-]+)", self.headers.get("cookie") or "")
            return bool(m) and hmac.compare_digest(m[1], config()["door"])

        def do_GET(self):
            self.go("GET")

        def do_POST(self):
            self.go("POST")

        def go(self, method):
            url = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(url.query))
            try:
                if self.headers.get("host") not in hosts:
                    return self.send({"error": "Unknown address"}, 403)
                if url.path.startswith("/v1/"):
                    return self.v1(method, url.path)
                if not self.at_home():
                    return self.send({"error": "Other sites may not use ARX Man"}, 403)
                if method == "GET" and url.path == "/" and "k" in q:
                    if not hmac.compare_digest(q["k"].encode(), config()["door"].encode()):
                        return self.send("This key is not right. Start ARX Man again.", 403, "text/plain; charset=utf-8")
                    return self.send(b"", 303, "text/plain", location="/", set_cookie=f"arx={config()['door']}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
                if not self.known():
                    return self.send("Open ARX Man from its icon, or run: arx-man", 401, "text/plain; charset=utf-8")
                if url.path.startswith("/api/"):
                    f = getattr(self, f"{method.lower()}_{url.path[5:]}", None)
                    return f(q if method == "GET" else self.body()) if f else self.send({"error": "Not found"}, 404)
                f = (WEB / (url.path.strip("/") or "index.html")).resolve()
                if method != "GET" or WEB.resolve() not in f.parents or not f.is_file():
                    return self.send({"error": "Not found"}, 404)
                self.send(f.read_bytes(), kind=TYPES.get(f.suffix, "application/octet-stream"))
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (ValueError, KeyError, TypeError) as e:
                self.send({"error": str(e) or "Not valid"}, 400)
            except OSError as e:
                self.send({"error": f"No answer: {getattr(e, 'reason', e)}"}, 502)

        # one address for every other program on this computer
        def v1(self, method, path):
            key = (self.headers.get("authorization") or "").removeprefix("Bearer ")
            if not hmac.compare_digest(key.encode(), config()["api"].encode()):
                return self.send({"error": {"message": "Use the key shown in ARX Man, under Keys"}}, 401)
            if method == "GET" and path == "/v1/models":
                names = ["auto", *(m["name"] for m in models.installed() or []), *(f"{p['id']}/{p['model']}" for p in config()["providers"])]
                return self.send({"object": "list", "data": [{"id": n, "object": "model", "owned_by": "arx-man"} for n in names]})
            if method != "POST" or path != "/v1/chat/completions":
                return self.send({"error": {"message": "Not found"}}, 404)
            try:
                name, model, a = router.open(self.body())
            except Refused as e:
                return self.send(e.body, e.status)
            except Exhausted as e:
                return self.send({"error": {"message": str(e)}}, 503)
            with a:
                kind = a.headers.get("content-type", "application/json")
                if "event-stream" in kind:
                    return self.stream(iter(lambda: a.read1(8192), b""), kind)
                self.send(a.read(), kind=kind, x_arx_answered_by=name.encode("ascii", "replace").decode())

        def get_state(self, q):
            m = models.installed()
            self.send({"version": __version__, "machine": machine.look(), "settings": config.public(), "installed": m, "runner": m is not None, "setup": m is None and bool(helper()), "log": list(router.log), "presets": {k: v[0] for k, v in PRESETS.items()}, "talk": [{"role": t["role"], "content": t["content"]} for t in mind.talk if t["role"] in ("user", "assistant") and t["content"]]})

        def get_suggest(self, q):
            self.send(models.suggest(q.get("need", "everyday"), machine.look()))

        def get_search(self, q):
            self.send(models.search(q.get("q", "")[:100], machine.look()))

        def get_files(self, q):
            self.send(models.files(q["repo"], machine.look()))

        def get_apikey(self, q):
            self.send({"key": config()["api"], "url": f"http://127.0.0.1:{port}/v1"})

        def post_update(self, d):
            self.send(updates.run(d["action"]))

        def post_setup(self, d):
            """Installs the model runner with the helper a system ships. The system asks for the password, not ARX Man."""
            h = helper()
            if not h:
                return self.send({"error": "This system has no installer for it"}, 404)
            if not setting.acquire(blocking=False):
                return self.send({"error": "It is already being installed"}, 409)

            def rows():
                try:
                    last = ""
                    with subprocess.Popen(h, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
                        for line in p.stdout:
                            last = line.strip() or last; yield {"status": last[-200:]}
                    if p.returncode:
                        yield {"error": last[-200:] or "It was not installed"}; return
                    for _ in range(60):
                        if models.installed() is not None:
                            yield {"status": "ready"}; return
                        time.sleep(1)
                    yield {"error": "It is installed but does not answer"}
                except OSError as e:
                    yield {"error": str(e)}
                finally:
                    setting.release()
            self.stream(rows())

        def post_pull(self, d):
            def rows():
                try:
                    yield from models.pull(d["name"])
                    if not config()["model"] or d.get("use"):
                        config()["model"] = d["name"]; config.save()
                    yield {"status": "ready", "name": d["name"]}
                except Exception as e:
                    yield {"error": str(e)}
            self.stream(rows())

        def post_remove(self, d):
            models.remove(d["name"])
            if config()["model"] == d["name"]:
                config()["model"] = ""; config.save()
            self.send({"ok": True})

        def post_measure(self, d):
            self.send({"speed": models.measure(d["name"])})

        def post_use(self, d):
            if d.get("model"):
                config()["model"] = str(d["model"])
            if d.get("first") in ("local", "cloud"):
                config()["first"] = d["first"]
            config.save(); self.send(config.public())

        def post_provider(self, d):
            """Add a service or one more key for it. Order is the order in which they are tried."""
            id = re.sub(r"[^a-z0-9-]", "", str(d["id"]).lower())
            if not id:
                raise ValueError("Give the service a name")
            l = config()["providers"]; p = next((x for x in l if x["id"] == id), None)
            if d.get("remove"):
                config()["providers"] = [x for x in l if x["id"] != id]
            elif d.get("up"):
                i = l.index(p); l.insert(max(0, i - 1), l.pop(i))
            else:
                name, url = PRESETS.get(id, (str(d.get("name") or id), str(d.get("url") or "")))
                if not re.match(r"https://[\w.-]+|http://(localhost|127\.0\.0\.1|10\.|192\.168\.)", url):
                    raise ValueError("The address must start with https://")
                key, model = str(d.get("key") or "").strip(), str(d.get("model") or "").strip()
                if not p:
                    if not (key and model):
                        raise ValueError("A key and a model name are needed")
                    p = {"id": id, "name": name, "url": url, "model": model, "keys": [], "on": True}; l.append(p)
                if key and key not in p["keys"]:
                    p["keys"].append(key)
                if model:
                    p["model"] = model
                if "on" in d:
                    p["on"] = bool(d["on"])
                router.resting.clear()
            config.save(); self.send(config.public())

        def post_say(self, d):
            text = str(d["text"]).strip()
            if not text:
                raise ValueError("Say something")
            self.stream(mind.say(text))

        def post_allow(self, d):
            self.send({"ok": mind.allow(d["id"], d.get("yes") is True)})

        def post_reset(self, d):
            mind.reset(); self.send({"ok": True})

    return Handler


def build(folder, port):
    config = Config(folder); router = Router(config); mind = Mind(router, machine.look)
    server = ThreadingHTTPServer(("127.0.0.1", port), None); server.daemon_threads = True
    server.RequestHandlerClass = make(config, router, mind, server.server_address[1])
    return server, config, router, mind


def main():
    p = argparse.ArgumentParser(prog="arx-man", description="The assistant that lives on your own computer.")
    p.add_argument("--port", type=int, default=4170); p.add_argument("--no-window", action="store_true", help="do not open the browser")
    p.add_argument("--folder", default=os.environ.get("ARX_MAN_HOME") or os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "arx-man")); p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args()
    try:
        server, config, *_ = build(a.folder, a.port)
    except OSError:  # it already runs: just show the window
        url = f"http://127.0.0.1:{a.port}/?k={Config(a.folder)()['door']}"
        print(url); return a.no_window or webbrowser.open(url)
    threading.Thread(target=machine.look, daemon=True).start()  # the slow facts are ready when the window opens
    url = f"http://127.0.0.1:{a.port}/?k={config()['door']}"; print(url, flush=True)
    if not a.no_window:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
