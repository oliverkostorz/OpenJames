"""text_diff: unified diff + similarity of two texts or two repo files (draft vs draft, before/after an edit).

Pure and read-only. Files must be inside the repo, outside state/, private/, .git/, .env* and keys."""
import difflib

from openjames import paths
ROOT = paths.ROOT
_DENY = ("state", ".git", "private")
MAX_OUT = 8000

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "text_diff",
        "description": (
            "Compare two texts (`a`, `b`) or two repo-relative files (`path_a`, `path_b`): returns similarity "
            "(0-1), added/removed line counts and a unified diff (capped). Use to check what changed between "
            "drafts or notes. Not for git history."),
        "parameters": {
            "type": "object",
            "properties": {
                "a": {"type": "string"}, "b": {"type": "string"},
                "path_a": {"type": "string"}, "path_b": {"type": "string"},
                "context": {"type": "integer", "description": "context lines (default 2)"},
            },
        },
    },
}


def _load(text, path, label):
    if isinstance(text, str):
        return text, label
    if not isinstance(path, str):
        raise ValueError(f"give `{label}` or `path_{label}`")
    p = (ROOT / path).resolve()
    if not p.is_relative_to(ROOT.resolve()):
        raise ValueError("path outside the repo")
    rel = str(p.relative_to(ROOT.resolve()))
    if rel.split("/")[0] in _DENY or p.name.startswith(".env") or p.suffix in (".pem", ".key"):
        raise ValueError("path not allowed")
    if not p.is_file():
        raise ValueError(f"not a file: {rel}")
    return p.read_text(encoding="utf-8", errors="replace"), rel


def run(arguments: dict):
    try:
        a, na = _load(arguments.get("a"), arguments.get("path_a"), "a")
        b, nb = _load(arguments.get("b"), arguments.get("path_b"), "b")
    except ValueError as e:
        return f"ERROR: {e}"
    n = arguments.get("context")
    n = n if isinstance(n, int) and n >= 0 else 2
    diff = list(difflib.unified_diff(a.splitlines(), b.splitlines(), na, nb, lineterm="", n=n))
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    sim = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if len(a) + len(b) < 200000 else None
    text = "\n".join(diff)
    head = f"identical={a == b} similarity={round(sim, 3) if sim is not None else 'n/a'} +{added} -{removed}"
    return head + ("\n" + text[:MAX_OUT] + ("\n[truncated]" if len(text) > MAX_OUT else "") if text else "")
