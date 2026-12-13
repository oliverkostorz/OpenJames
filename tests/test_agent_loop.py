"""Stall guard of openjames/web/agent_loop.py: a decider that repeats no-op actions is stopped."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from openjames.web.agent_loop import AgentLoop, decider_prompt
from openjames.web.guards import Guards

URL = "https://shop.example/table"


class Env:
    """One static page with a 'Show all rows' button; act() changes the page only for e2."""
    def __init__(self):
        self.url, self.acts, self.shown = URL, [], False
        self.elements = {"e1": {"name": "Rows table"}, "e2": {"name": "Show all rows"}}

    def navigate(self, url):
        return {"url": url}

    def observe(self):
        rows = "10 rows" if self.shown else "3 rows"
        return {"url": self.url, "title": "t", "page_text": rows,
                "text": f'[e1] table "Rows table" ({rows})\n[e2] button "Show all rows"'}

    def act(self, verb, target, args=None):
        self.acts.append((verb, target))
        if target == "e2":
            self.shown = True
        return {"ok": True, "result": f"{verb} {target}", "diff": "", "url": self.url}


def scripted(*actions):
    q = list(actions)
    def decide(ctx):
        decide.calls.append(ctx)
        return q.pop(0) if q else {"action": "ask", "question": "script over"}
    decide.calls = []
    return decide


def run(decider, **kw):
    tmp = tempfile.mkdtemp()
    env = Env()
    loop = AgentLoop(env, "list all rows", URL, decider, state_dir=tmp,
                     guards=Guards.for_task(URL, max_seconds=60, max_steps=25), **kw)
    return env, loop, loop.run()


scroll = {"action": "scroll", "direction": "down"}
# repeated no-op: executed once, refused after, then the model is steered to the button
d = scripted(scroll, scroll, {"action": "click", "target": "e2"}, {"action": "ask", "question": "done?"})
env, loop, out = run(d)
assert env.acts == [("scroll", None), ("click", "e2")], env.acts
assert any(s.get("vetoed") for s in loop.state.steps)
assert d.calls[1]["tried_here"] == ['scroll {"direction": "down"}'], d.calls[1]["tried_here"]
assert any("Show all rows" in u for u in d.calls[1]["untouched"])
assert not d.calls[3]["tried_here"], "page changed, so earlier no-ops no longer apply"
assert "Already tried on this exact page" in decider_prompt(d.calls[1])
assert out["kind"] == "ask"
# a model that never gives up is stopped, with the browser touched once
env, loop, out = run(scripted(*[scroll] * 10), max_vetoes=3)
assert out["status"] == "needs-input" and out["kind"] == "stalled" and out["needs"] == "principal", out
assert len(env.acts) == 1
# different actions that all do nothing hit the streak limit
env, loop, out = run(scripted(*[{"action": "hover", "target": "e1", "seconds": i} for i in range(8)]),
                     max_stall=3, max_passive=99)
assert out["kind"] == "stalled" and len(env.acts) == 3, (out["kind"], env.acts)
# passive streak is capped even if every scroll changes the page
env = Env(); orig = env.act
def moving(verb, target, args=None):
    r = orig(verb, target, args); env.shown = not env.shown; return r
env.act = moving
loop = AgentLoop(env, "g", URL, scripted(*[scroll] * 6), state_dir=tempfile.mkdtemp(), max_passive=2,
                 guards=Guards.for_task(URL, max_seconds=60, max_steps=25))
loop.run(); assert len(env.acts) == 2, env.acts
# resume remembers what failed on this page
d = scripted(scroll, {"action": "ask", "question": "q"})
env, loop, out = run(d)
again = AgentLoop.resume(out["task_id"], Env(), scripted(scroll, {"action": "ask", "question": "q2"}),
                         state_dir=loop.state_dir,
                         guards=Guards.for_task(URL, max_seconds=60, max_steps=25))
again.run(navigate=False); assert again.env.acts == []
print("ok")
