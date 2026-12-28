"""Which model fits this computer, where to find more, and how to install one."""
import json, re, urllib.error, urllib.parse, urllib.request

OLLAMA = "http://127.0.0.1:11434"
GB = 1e9
# Download size in GB, read from the model library on 2026-12-28. "a" is the share that is active per word (mixture models).
SIZES = {
    "qwen4:35b-a3b": (36.98, .1), "qwen3.6:35b-a3b": (22.62, .1), "qwen3.6:27b": (17.77, 1), "qwen3.6:27b-coding": (17.77, 1),
    "qwen3.5:9b": (6.55, 1), "qwen3.5:4b": (3.32, 1), "qwen3.5:2b": (2.68, 1), "qwen3.5:0.8b": (1.32, 1),
    "qwen3-coder:30b": (18.56, .1), "qwen3:30b-a3b": (18.56, .1), "qwen2.5-coder:7b": (4.68, 1), "qwen2.5-coder:3b": (1.93, 1), "qwen2.5-coder:1.5b": (.99, 1),
    "qwen3-vl:8b": (6.19, 1), "qwen3-vl:4b": (3.34, 1), "qwen3-vl:2b": (1.89, 1), "qwen2.5:3b": (1.93, 1), "qwen2.5:1.5b": (.99, 1), "qwen3:0.6b": (.52, 1),
}
# Best first. The first one that fits and stays quick enough wins.
NEEDS = {
    "everyday": ["qwen4:35b-a3b", "qwen3.6:35b-a3b", "qwen3.6:27b", "qwen3.5:9b", "qwen3.5:4b", "qwen3.5:2b", "qwen3.5:0.8b", "qwen3:0.6b"],
    "code": ["qwen4:35b-a3b", "qwen3.6:27b-coding", "qwen3-coder:30b", "qwen2.5-coder:7b", "qwen2.5-coder:3b", "qwen2.5-coder:1.5b"],
    "pictures": ["qwen3-vl:8b", "qwen3-vl:4b", "qwen3-vl:2b"],
    "light": ["qwen3.5:2b", "qwen2.5:3b", "qwen2.5:1.5b", "qwen3.5:0.8b", "qwen3:0.6b"],
}
QUICK = 6  # words per second below this feel broken


def fit(size, machine, active=1.0):
    """Can it run, where, and roughly how fast. `size` in bytes. The speed is an estimate until it is measured."""
    need = size * 1.15 + 1 * GB
    card = max((g["memory"] for g in machine["gpus"]), default=0)
    if need <= card:
        place, bandwidth = "graphics", 180 * GB
    elif need <= machine["memory"] * .75:
        place, bandwidth = "memory", 28 * GB
    else:
        return {"ok": False, "place": None, "speed": 0, "need": int(need)}
    return {"ok": True, "place": place, "speed": round(min(120, bandwidth / (size * active)), 1), "need": int(need)}


def suggest(need, machine):
    if need not in NEEDS:
        raise ValueError("Unknown need")
    rows = []
    for name in NEEDS[need]:
        gb, active = SIZES[name]
        f = fit(gb * GB, machine, active)
        if f["ok"] and gb * GB * 1.1 < machine["disk"]:
            rows.append({"name": name, "size": int(gb * GB), **f})
    quick = [r for r in rows if r["speed"] >= QUICK] or rows[-1:]
    return {"best": quick[0] if quick else None, "others": quick[1:4]}


def _json(url, data=None, timeout=15, method=None):
    r = urllib.request.Request(url, None if data is None else json.dumps(data).encode(), {"content-type": "application/json", "user-agent": "arx-man"}, method=method)
    with urllib.request.urlopen(r, timeout=timeout) as a:
        body = a.read()
        return json.loads(body) if body else {}


def installed():
    try:
        return [{"name": m["name"], "size": m["size"], "changed": m["modified_at"][:10]} for m in _json(OLLAMA + "/api/tags", timeout=3)["models"]]
    except (OSError, ValueError, KeyError):
        return None  # the model runner is not there


def pull(name):
    """Yields progress. Works for library names and for hf.co/<owner>/<repo>:<file kind>."""
    if not re.fullmatch(r"[\w-][\w.-]*(/[\w-][\w.-]*){0,2}(:[\w.-]+)?", name):
        raise ValueError("This is not a model name")
    r = urllib.request.Request(OLLAMA + "/api/pull", json.dumps({"model": name}).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(r, timeout=600) as a:
        for line in a:
            m = json.loads(line)
            if m.get("error"):
                raise RuntimeError(m["error"])
            yield {"status": m.get("status", ""), "total": m.get("total", 0), "done": m.get("completed", 0)}


def remove(name):
    _json(OLLAMA + "/api/delete", {"model": name}, method="DELETE")


def search(q, machine, limit=24):
    """Models on Hugging Face in the format this computer can run. Sizes are the real file sizes."""
    args = [("filter", "gguf"), ("search", q), ("sort", "downloads"), ("direction", "-1"), ("limit", str(limit))]
    args += [("expand[]", x) for x in ("downloads", "gated", "gguf", "pipeline_tag", "likes")]
    rows = _json("https://huggingface.co/api/models?" + urllib.parse.urlencode(args))
    out = []
    for m in rows:
        words = (m.get("gguf") or {}).get("total") or 0
        guess = words * .62  # the usual four-bit file
        out.append({"id": m["id"], "downloads": m.get("downloads", 0), "likes": m.get("likes", 0), "gated": bool(m.get("gated")), "kind": m.get("pipeline_tag") or "", "params": words, "fit": fit(guess, machine) if words else None})
    return out


def files(repo, machine):
    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", repo):
        raise ValueError("This is not a repository name")
    d = _json(f"https://huggingface.co/api/models/{repo}?blobs=true")
    rows = []
    for s in d.get("siblings", []):
        m = re.search(r"[-.]((?:IQ|Q|BF|F|UD-I?Q)\d\w*)\.gguf$", s["rfilename"], re.I)
        if m and "/" not in s["rfilename"] and s.get("size"):
            rows.append({"kind": m[1], "size": s["size"], "pull": f"hf.co/{repo}:{m[1]}", "fit": fit(s["size"], machine)})
    rows.sort(key=lambda r: r["size"])
    good = [r for r in rows if r["fit"]["ok"]]
    best = next((r for r in good if r["kind"].upper() == "Q4_K_M"), good[-1] if good else None)
    return {"id": repo, "license": (d.get("cardData") or {}).get("license") or "not stated", "gated": bool(d.get("gated")), "files": rows, "best": best and best["pull"]}


def measure(name):
    d = _json(OLLAMA + "/api/generate", {"model": name, "prompt": "Count from one to thirty in words.", "stream": False, "think": False, "options": {"num_predict": 60}}, timeout=300)
    return round(d["eval_count"] / (d["eval_duration"] / 1e9), 1)
