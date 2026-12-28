import json, os, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from arx_man import hands, models, server
from arx_man.router import Exhausted, Refused, Router

GB = 1e9
PC = lambda ram, vram=0: {"memory": ram * GB, "gpus": [{"name": "card", "memory": vram * GB}] if vram else [], "disk": 500 * GB}


class Cloud:
    """A stand-in model service. `plan` is a list of answers: a status number, or a list of stream pieces."""
    def __init__(self):
        me = self; self.plan, self.seen = [], []
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers["content-length"]))); me.seen.append((self.headers["authorization"], b)); x = me.plan.pop(0)
                if isinstance(x, int):
                    self.send_response(x); self.send_header("content-length", "2"); self.end_headers(); self.wfile.write(b"{}"); return
                self.send_response(200); self.send_header("content-type", "text/event-stream"); self.end_headers()
                for d in x: self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n")
                self.wfile.write(b"data: [DONE]\n\n")
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=self.s.serve_forever, daemon=True).start(); self.url = f"http://127.0.0.1:{self.s.server_address[1]}/v1"
    def close(self): self.s.shutdown(); self.s.server_close()


class Picker(unittest.TestCase):
    def test_small_laptop_gets_a_small_model(self):
        r = models.suggest("everyday", PC(8)); self.assertIn(r["best"]["name"], ("qwen3.5:2b", "qwen3.5:4b", "qwen3.5:0.8b")); self.assertGreaterEqual(r["best"]["speed"], models.QUICK)
    def test_big_card_gets_the_newest(self): self.assertEqual(models.suggest("everyday", PC(64, 48))["best"]["name"], "qwen4:35b-a3b")
    def test_very_small_machine_still_gets_something(self): self.assertEqual(models.suggest("everyday", PC(3))["best"]["name"], "qwen3:0.6b")
    def test_nothing_fits(self): self.assertIsNone(models.suggest("pictures", PC(2))["best"])
    def test_a_full_disk_is_respected(self): self.assertIsNone(models.suggest("everyday", {**PC(64), "disk": 1e8})["best"])
    def test_names_are_checked(self):
        for bad in ("a b", "../x", "x;rm", "http://x/y/z/w"): self.assertRaises(ValueError, lambda: next(models.pull(bad)))


class Switching(unittest.TestCase):
    def setUp(self): self.a, self.b, self.now = Cloud(), Cloud(), [1000.0]
    def tearDown(self): self.a.close(); self.b.close()
    def router(self, first="cloud", model="m"):
        c = {"first": first, "model": model, "providers": [{"id": "a", "name": "A", "url": self.a.url, "model": "ma", "keys": ["k1", "k2"], "on": True}]}
        return Router(lambda: c, self.b.url, lambda: self.now[0])
    def test_second_key_then_this_computer(self):
        r = self.router(); self.a.plan = [429, 402]; self.b.plan = [[{"content": "hi"}]]
        name, model, x = r.open({"messages": []}); x.close(); self.assertEqual((name, model), ("This computer", "m")); self.assertEqual([k for k, _ in self.a.seen], ["Bearer k1", "Bearer k2"])
    def test_a_key_comes_back_after_its_rest(self):
        r = self.router(); self.a.plan = [429, 402]; self.b.plan = [[], []]; r.open({})[2].close(); r.open({})[2].close(); self.assertEqual(len(self.a.seen), 2)
        self.now[0] += 61; self.a.plan = [[{"content": "x"}]]; name, _, x = r.open({}); x.close(); self.assertEqual(name, "A")
    def test_a_wrong_request_is_not_sent_around(self):
        r = self.router(); self.a.plan = [400]; self.assertRaises(Refused, r.open, {}); self.assertEqual(len(self.b.seen), 0)
    def test_everything_down_says_why(self):
        r = self.router(); self.a.plan = [401, 500]; self.b.plan = [500]
        with self.assertRaises(Exhausted) as e: r.open({})
        self.assertIn("key refused", str(e.exception))
    def test_log_holds_no_text_and_no_key(self):
        r = self.router("local"); self.b.plan = [[]]; r.open({"messages": [{"role": "user", "content": "SECRET"}]})[2].close(); s = json.dumps(list(r.log)); self.assertNotIn("SECRET", s); self.assertNotIn("k1", s)


class Home(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.c = Cloud(); self.s, self.config, self.router, self.mind = server.build(self.dir.name, 0); self.router.local = self.c.url; self.config()["model"] = "m"
        self.port = self.s.server_address[1]; threading.Thread(target=self.s.serve_forever, daemon=True).start()
    def tearDown(self): self.s.shutdown(); self.s.server_close(); self.c.close(); self.dir.cleanup()
    def ask(self, path, data=None, **head):
        h = {"cookie": "arx=" + self.config()["door"], "content-type": "application/json", **{k.replace("_", "-"): v for k, v in head.items()}}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", None if data is None else json.dumps(data).encode(), h)
        try:
            with urllib.request.urlopen(r, timeout=20) as a: return a.status, a.read().decode()
        except urllib.error.HTTPError as e: return e.code, e.read().decode()
    def test_strangers_stay_out(self):
        self.assertEqual(self.ask("/api/state", cookie="")[0], 401); self.assertEqual(self.ask("/api/state", cookie="arx=wrong")[0], 401)
        self.assertEqual(self.ask("/api/say", {"text": "x"}, origin="https://evil.example")[0], 403); self.assertEqual(self.ask("/api/state", host="evil.example")[0], 403)
        self.assertEqual(self.ask("/?k=wrong")[0], 403); self.assertEqual(self.ask("/v1/models")[0], 401); self.assertEqual(self.ask("/../server.py")[0], 404)
    def test_keys_never_reach_the_screen(self):
        code, t = self.ask("/api/provider", {"id": "groq", "key": "gsk_verysecret1234", "model": "x"}); self.assertEqual(code, 200)
        for t in (t, self.ask("/api/state")[1]): self.assertNotIn("verysecret", t); self.assertIn("…1234", t)
        self.assertEqual(os.stat(os.path.join(self.dir.name, "config.json")).st_mode & 0o777, 0o600)
    def test_the_system_helper_installs_the_runner(self):
        self.assertEqual(self.ask("/api/setup", {})[0], 404 if not server.helper() else 200)
        f = os.path.join(self.dir.name, "helper"); old = models.installed
        try:
            os.environ["ARX_RUNNER"] = f; models.installed = lambda: None
            with open(f, "w") as h: h.write("#!/bin/sh\necho working\nexit 3\n")
            os.chmod(f, 0o755); self.assertTrue(json.loads(self.ask("/api/state")[1])["setup"]); rows = [json.loads(l) for l in self.ask("/api/setup", {})[1].splitlines()]; self.assertEqual(rows, [{"status": "working"}, {"error": "working"}])
            with open(f, "w") as h: h.write("#!/bin/sh\necho fine\n")
            models.installed = lambda: []; rows = [json.loads(l) for l in self.ask("/api/setup", {})[1].splitlines()]; self.assertEqual(rows[-1], {"status": "ready"}); self.assertFalse(server.setting.locked())
        finally: del os.environ["ARX_RUNNER"]; models.installed = old
    def test_provider_needs_a_safe_address(self): self.assertEqual(self.ask("/api/provider", {"id": "x", "url": "http://evil.example/v1", "key": "k", "model": "m"})[0], 400)
    def test_other_programs_use_one_address(self):
        self.c.plan = [[{"content": "hello"}]]; code, t = self.ask("/v1/chat/completions", {"model": "auto", "stream": True, "messages": []}, authorization="Bearer " + self.config()["api"]); self.assertEqual(code, 200); self.assertIn("hello", t); self.assertEqual(self.c.seen[0][1]["model"], "m")
    def call(self, name, **a): return [{"tool_calls": [{"index": 0, "id": "1", "function": {"name": name, "arguments": json.dumps(a)[:9]}}]}, {"tool_calls": [{"index": 0, "function": {"arguments": json.dumps(a)[9:]}}]}]
    def talk(self, yes):
        """Reads the live answer and presses the button when ARX Man asks."""
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/say", b'{"text":"go"}', {"cookie": "arx=" + self.config()["door"]}); rows = []
        with urllib.request.urlopen(r, timeout=20) as a:
            for l in a:
                e = json.loads(l); rows.append(e)
                if "ask" in e: self.ask("/api/allow", {"id": e["ask"], "yes": yes})
        return rows
    def test_a_command_runs_only_after_yes(self):
        f = os.path.join(self.dir.name, "made"); self.c.plan = [self.call("run_command", command=f"touch '{f}'"), [{"content": "no"}]]
        rows = self.talk(False); self.assertFalse(os.path.exists(f)); self.assertIn("said no", self.c.seen[1][1]["messages"][-1]["content"]); self.assertTrue(rows[-1]["end"])
        self.c.plan = [self.call("run_command", command=f"touch '{f}'"), [{"content": "done"}]]; self.talk(True); self.assertTrue(os.path.exists(f)); self.assertIn("exit code 0", self.c.seen[3][1]["messages"][-1]["content"])
    def test_private_places_need_a_yes(self):
        self.assertTrue(hands.needs_yes("read_file", {"path": "~/.ssh/id_ed25519"})); self.assertTrue(hands.needs_yes("read_file", {"path": "/usr/../" + os.path.expanduser("~/.config/arx-man/config.json").lstrip("/")})); self.assertTrue(hands.needs_yes("read_file", {"path": "~/x/.env.local"})); self.assertFalse(hands.needs_yes("read_file", {"path": "~/notes.txt"}))
    def test_a_broken_answer_leaves_a_clean_talk(self):
        self.c.plan = [500]; rows = self.talk(True); self.assertIn("error", rows[-1]); self.assertEqual(self.mind.talk, []); self.assertFalse(self.mind.lock.locked())
    def test_a_wrong_tool_call_is_told_to_the_model(self):
        self.c.plan = [self.call("format_disk", x="y"), [{"content": "sorry"}]]; self.talk(True); self.assertIn("not valid", self.c.seen[1][1]["messages"][-1]["content"])


if __name__ == "__main__": unittest.main()
