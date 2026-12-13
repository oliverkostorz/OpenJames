"""Fallback to the next model of the same family when an OpenRouter model is retired.

is_retired(status, message) recognises "model gone" errors; successor(model) returns the lowest
version above the retired one from the same vendor/family (gemini-3.8-flash -> family gemini-flash),
remembered in state/model_overrides.json so later calls use it directly (resolve). Never raises.
"""
import json, re, time
import httpx
from . import paths

MODELS_URL = "https://openrouter.ai/api/v1/models"
OVERRIDES = paths.STATE / "model_overrides.json"
_cache = {"t": 0.0, "data": []}


def is_retired(status, message=""):
    m = (message or "").lower()
    return status == 404 or any(s in m for s in ("no endpoints found", "not a valid model", "model not found", "has been retired", "no longer available"))


def family(model):
    vendor, _, name = model.partition("/")
    toks = [t for t in name.split(":")[0].split("-") if not re.match(r"^\d", t) and t != "preview"]
    return vendor, "-".join(toks)


def version(model):
    m = re.search(r"\d+(?:\.\d+)*", model.partition("/")[2])
    return tuple(int(x) for x in m.group(0).split(".")) if m else ()


def pick(model, models):
    fam, v, best = family(model), version(model), None
    for m in models:
        mid = m.get("id", "")
        if mid == model or ":" in mid or family(mid) != fam or version(mid) <= v: continue
        if best is None or (version(mid), m.get("created") or 0) < (version(best["id"]), best.get("created") or 0): best = m
    return best["id"] if best else None


def _load():
    try: return json.loads(OVERRIDES.read_text())
    except Exception: return {}


def resolve(model):
    ov, seen = _load(), set()
    while model in ov and model not in seen:
        seen.add(model); model = ov[model]
    return model


def successor(model):
    try:
        if time.time() - _cache["t"] > 600:
            r = httpx.get(MODELS_URL, timeout=30); r.raise_for_status()
            _cache.update(t=time.time(), data=r.json().get("data", []))
        new = pick(model, _cache["data"])
        if new:
            ov = _load(); ov[model] = new
            OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
            OVERRIDES.write_text(json.dumps(ov, indent=1, sort_keys=True) + "\n")
        return new
    except Exception:
        return None
