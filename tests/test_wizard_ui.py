import json, pathlib, sys, tempfile, threading, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from http.server import ThreadingHTTPServer
from openjames import wizard, wizard_ui as w

tmp = pathlib.Path(tempfile.mkdtemp())
w.CONFIG, w.ENV, wizard.ENV = tmp / "config.toml", tmp / ".env", tmp / ".env"
srv = ThreadingHTTPServer(("127.0.0.1", 0), w.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
def get(p, t=None):
    try: return urllib.request.urlopen(f"{base}{p}?t={t or w.State.token}").read()
    except urllib.error.HTTPError as e: return e.code
def post(p, d): return json.loads(urllib.request.urlopen(urllib.request.Request(f"{base}{p}?t={w.State.token}", json.dumps(d).encode())).read())
assert get("/api/meta", "wrong") == 403 and b"OpenJames setup" in get("/")
m = json.loads(get("/api/meta")); assert {c["name"] for c in m["channels"]} >= {"imessage", "telegram"}
r = post("/api/save", {"channels": ["ntfy"], "backends": ["claude_code"], "who": {"ntfy": "Me"}, "secrets": {"NTFY_TOPIC_IN": "a", "NTFY_TOPIC_OUT": "b"}, "deploy": False})
assert r["ok"] and "ntfy" in r["how"] and "allowed_senders" in w.CONFIG.read_text() and (tmp / ".env").stat().st_mode & 0o777 == 0o600
assert wizard.suggest_username("Jeff", "Jefferson").startswith("jeffjefferson")
print("ok")
