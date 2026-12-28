"""One address for every model. When a key runs out or a service fails, the next one answers."""
import http.client, json, threading, time, urllib.error, urllib.request
from collections import deque

PRESETS = {
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"), "groq": ("Groq", "https://api.groq.com/openai/v1"), "deepseek": ("DeepSeek", "https://api.deepseek.com/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"), "mistral": ("Mistral", "https://api.mistral.ai/v1"),
    "openai": ("OpenAI", "https://api.openai.com/v1"), "anthropic": ("Anthropic", "https://api.anthropic.com/v1"), "together": ("Together", "https://api.together.xyz/v1"),
}
REST = {401: 3600, 402: 3600, 403: 3600, 404: 600, 408: 20, 429: 60}  # seconds a key rests after each answer
CALLER = {400, 413, 422}  # the request itself is wrong: another service would refuse it too


class Exhausted(Exception):
    def __init__(self, tried):
        self.tried = tried
        super().__init__("No model could answer: " + ("; ".join(f"{t['name']}: {t['why']}" for t in tried) or "nothing is set up yet"))


class Refused(Exception):
    def __init__(self, status, body):
        self.status, self.body = status, body
        super().__init__(f"HTTP {status}")


class Router:
    def __init__(self, config, local="http://127.0.0.1:11434/v1", clock=time.time):
        self.config, self.local, self.clock = config, local, clock
        self.resting, self.log, self.lock = {}, deque(maxlen=60), threading.Lock()

    def ways(self, model="auto"):
        """Every (name, address, key, model) in the order they should be tried."""
        c = self.config()
        cloud = [(p["name"], p["url"], k, p["model"], f"{p['id']}#{i}") for p in c.get("providers", []) if p.get("on", True) for i, k in enumerate(p["keys"])]
        local = [("This computer", self.local, "local", c["model"], "local")] if c.get("model") else []
        if model not in ("", "auto", "arx", None):
            pid, _, rest = model.partition("/")
            named = [(p["name"], p["url"], k, rest or p["model"], f"{p['id']}#{i}") for p in c.get("providers", []) if p["id"] == pid for i, k in enumerate(p["keys"])]
            return named or [("This computer", self.local, "local", model, "local")]
        return cloud + local if c.get("first") == "cloud" else local + cloud

    def note(self, **row):
        self.log.appendleft({"at": int(self.clock()), **row})

    def rest(self, slot, seconds):
        with self.lock:
            self.resting[slot] = self.clock() + seconds

    def open(self, body, timeout=120):
        """Returns (name, model, live answer). The caller streams it and closes it."""
        tried = []
        for name, url, key, model, slot in self.ways(body.get("model")):
            left = self.resting.get(slot, 0) - self.clock()
            if left > 0:
                tried.append({"name": name, "why": f"resting {int(left)} s"})
                continue
            r = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps({**body, "model": model}).encode(), {"content-type": "application/json", "authorization": "Bearer " + key, "user-agent": "arx-man"})
            t = time.perf_counter()
            try:
                a = urllib.request.urlopen(r, timeout=timeout)
                self.note(name=name, model=model, ok=True, ms=int((time.perf_counter() - t) * 1000), skipped=[x["name"] for x in tried])
                return name, model, a
            except urllib.error.HTTPError as e:
                if e.code in CALLER and slot != "local":
                    raise Refused(e.code, e.read(4000)) from None
                after = e.headers.get("retry-after", "")
                self.rest(slot, 5 if slot == "local" else min(int(after), 86400) if after.isdigit() else REST.get(e.code, 30))
                why = {401: "key refused", 402: "no credit", 403: "key refused", 404: "model not found", 429: "limit reached"}.get(e.code, f"error {e.code}")
            except (OSError, http.client.HTTPException) as e:
                self.rest(slot, 3 if slot == "local" else 20)
                why = "too slow" if "timed out" in str(e) else "no connection"
            tried.append({"name": name, "why": why})
            self.note(name=name, model=model, ok=False, why=why, ms=int((time.perf_counter() - t) * 1000))
        raise Exhausted(tried)
