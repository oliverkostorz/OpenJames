import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from openjames.model_fallback import family, is_retired, pick
from openjames.backends import openrouter
assert family("google/gemini-3.8-flash") == ("google", "gemini-flash")
assert is_retired(404) and not is_retired(500, "boom") and is_retired(400, "No endpoints found for x")
ms = [{"id": "google/gemini-2.5-flash", "created": 1}, {"id": "google/gemini-3.8-flash", "created": 5},
      {"id": "google/gemini-4-flash", "created": 9}, {"id": "google/gemini-3.9-flash:free", "created": 11},
      {"id": "google/gemini-3.9-pro", "created": 12}]
assert pick("google/gemini-2.5-flash", ms) == "google/gemini-3.8-flash"
assert pick("x/none", ms) is None
print("ok")
