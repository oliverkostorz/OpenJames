import sys, pathlib, tempfile, json, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from openjames import tools, vault, timers, paths, config, principal as pr
import openjames.tools.notify_principal as np_

names = {s["function"]["name"] for s in tools.get_tool_schemas()}
for n in "notify_principal ask_principal gen_password store_secret secret_use timer http_get web_observe web_act web_task subagent delegate date_calc".split(): assert n in names, n

tmp = pathlib.Path(tempfile.mkdtemp())
vault.DIR = tmp / "accounts"
cfg = config.Config(["telegram"], ["x"], {"telegram": ["42"]})
pr.load = lambda: cfg
paths.OUTBOX = np_.OUTBOX = tmp / "out"; np_.STATE = tmp / "state"; timers.STATE = tmp / "state"; timers.F = tmp / "state" / "timers.json"; timers.INBOX = tmp / "in"
timers.principal = pr.principal

# date_calc: exact date math
assert "2026-12-25 (Friday)" in tools.call_tool("date_calc", {"action": "add", "date": "2026-12-01", "days": 24})
assert "5 business days" in tools.call_tool("date_calc", {"action": "diff", "date": "2026-12-01", "to": "2026-12-08"})
assert "2026-12-04 (Friday)" in tools.call_tool("date_calc", {"action": "parse", "text": "first friday of december", "date": "2026-12-01"})
assert "Christmas" in tools.call_tool("date_calc", {"action": "holidays", "year": 2026, "region": "uk"})

# passwords: random, strong, stored without echo
a, b = (tools.call_tool("gen_password", {})["password"] for _ in range(2))
assert a != b and len(a) == 20 and any(c.isdigit() for c in a) and any(c.isupper() for c in a)
r = tools.call_tool("gen_password", {"store_file": "site.txt", "key": "password", "note": "site"})
assert "password" not in r and r["stored"] == "site.txt"
assert oct((vault.DIR / "site.txt").stat().st_mode)[-3:] == "600"
assert tools.call_tool("store_secret", {"action": "list"}) == {"site.txt": ["password"]}
v = tools.call_tool("secret_use", {"action": "reveal", "file": "site.txt"})["value"]
assert v in (vault.DIR / "site.txt").read_text() and "value" not in tools.call_tool("secret_use", {"action": "info", "file": "site.txt"})
try: vault.path("../x"); assert 0
except ValueError: pass

# notify: queued for the allow-listed principal only; secrets refused
r = tools.call_tool("notify_principal", {"text": "hello"}); assert r["status"] == "queued"
f = next((tmp / "out").glob("notify-*.md")); assert f.read_text().startswith("channel: telegram\nsender: 42\n")
assert tools.call_tool("notify_principal", {"text": "password: hunter2hunter2"})["status"] == "refused"

# timers: due ones become inbox tasks for the principal, recurring ones reschedule
t = tools.call_tool("timer", {"action": "set", "prompt": "ping", "in_minutes": -1, "every_minutes": 60})
assert timers.due() == 1 and "sender: 42" in next((tmp / "in").glob("timer-*.md")).read_text()
assert dt.datetime.fromisoformat(timers.load()[0]["at"]) > timers.now()
assert tools.call_tool("timer", {"action": "cancel", "id": t["id"]}) == "cancelled"
# unit_convert
assert "1 mi = 1.60934 km" in tools.call_tool("unit_convert", {"value": 1, "from": "mi", "to": "km"})
assert "212 f" in tools.call_tool("unit_convert", {"value": 100, "from": "c", "to": "f"})
assert tools.call_tool("unit_convert", {"value": 1, "from": "kg", "to": "m"}).startswith("error")
# json_query
assert tools.call_tool("json_query", {"text": '{"a":[{"id":1},{"id":2}]}', "path": "a[*].id"}) == "[1, 2]"
assert tools.call_tool("json_query", {"text": '{"a":{"x":1}}', "path": "a.keys()"}) == '["x"]'
assert tools.call_tool("json_query", {"text": '{"k":"a","v":1}\n{"k":"b","v":2}', "where": "k=b", "path": "[*].v"}) == "[2]"
assert tools.call_tool("json_query", {"file": ".env"}).startswith("ERROR")
# text_diff
_d = tools.call_tool("text_diff", {"a": "x\ny\n", "b": "x\nz\n"})
assert "+1 -1" in _d and "+z" in _d and "-y" in _d
assert tools.call_tool("text_diff", {"a": "q", "b": "q"}).startswith("identical=True")
assert tools.call_tool("text_diff", {"path_a": ".env", "b": "x"}).startswith("ERROR")
assert tools.call_tool("text_diff", {"path_a": "../x", "b": "x"}).startswith("ERROR")
# csv_query
_c = "name,qty\na,3\nb,5\nc,1"
assert tools.call_tool("csv_query", {"text": _c, "agg": "sum:qty"}).startswith("9")
assert tools.call_tool("csv_query", {"text": _c, "where": "qty>2", "sort": "-qty", "select": "name"}) == '[{"name": "b"}, {"name": "a"}]'
assert tools.call_tool("csv_query", {"file": ".env"}).startswith("ERROR")
assert tools.call_tool("csv_query", {"text": _c, "where": "zz=1"}).startswith("ERROR")
print("ok")
