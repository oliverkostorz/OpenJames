import tempfile, pathlib
from openjames import orchestrator as o
d = pathlib.Path(tempfile.mkdtemp()); (d / "private").mkdir()
(d / "private" / "preferences.md").write_text("- Explain in plain language.\n")
o.MEMORY = d
assert "Explain in plain language." in o.build_system()
assert "Plain language by default" in o.build_system()
(d / "private" / "preferences.md").unlink()
assert "Principal preferences" not in o.build_system()
print("ok")
