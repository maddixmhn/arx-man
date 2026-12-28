"""The whole way with a real model: suggest, download, talk, ask for permission, act. Needs Ollama. Run: python3 tests/real.py MODEL"""
import json, os, sys, tempfile, threading, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from arx_man import machine, models, server

name, home = sys.argv[1], tempfile.mkdtemp(); s, config, router, mind = server.build(home, 0); threading.Thread(target=s.serve_forever, daemon=True).start(); base = f"http://127.0.0.1:{s.server_address[1]}"
def rows(path, data):
    with urllib.request.urlopen(urllib.request.Request(base + path, json.dumps(data).encode(), {"cookie": "arx=" + config()["door"]}), timeout=600) as a:
        for l in a: yield json.loads(l)
m = machine.look(); print("machine", {k: m[k] for k in ("cpu", "cores", "memory", "gpus")}); print("suggested", {n: (models.suggest(n, m)["best"] or {}).get("name") for n in models.NEEDS})
last = list(rows("/api/pull", {"name": name, "use": True}))[-1]; assert last == {"status": "ready", "name": name}, last
print("speed", models.measure(name), "words a second; estimate was", models.fit(models.SIZES[name][0] * 1e9, m)["speed"])
def talk(text):
    said, asked, did = "", [], []
    for e in rows("/api/say", {"text": text}):
        said += e.get("text", "")
        if "ask" in e: asked.append(e); next(rows("/api/allow", {"id": e["ask"], "yes": True}))
        if "did" in e: did.append(e)
        assert "error" not in e, e
    print(">", text, "\n<", said.strip()[:300], [a["args"] for a in asked]); mind.reset(); return said, asked, did
f = os.path.join(home, "hello.txt"); ok = False
for _ in range(3):  # a very small model may need a second try
    _, asked, did = talk(f"Use run_command to run exactly this: echo arx > {f}")
    if os.path.exists(f): ok = bool(asked); break
assert ok, "the command did not run after permission"
assert any("\u0600" <= c <= "\u06ff" for c in talk("سلام! در یک جمله بگو رایانه چیست.")[0]), "no Persian answer"
k = urllib.request.Request(base + "/v1/chat/completions", json.dumps({"model": "auto", "messages": [{"role": "user", "content": "Say hi"}]}).encode(), {"authorization": "Bearer " + config()["api"]}); print("other programs:", json.load(urllib.request.urlopen(k, timeout=300))["choices"][0]["message"]["content"][:80]); print("ALL GOOD")
