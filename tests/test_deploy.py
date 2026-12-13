import pathlib, platform, plistlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from openjames import deploy

name, text = deploy.render(platform.system() == "Darwin")
assert "{{" not in text and "openjames.listener" in text and "PATH" in text
if platform.system() == "Darwin":
    d = plistlib.loads(text.encode())
    assert d["Label"] == deploy.LABEL and d["KeepAlive"] and d["RunAtLoad"] and d["EnvironmentVariables"]["PATH"].count(":") >= 3
    if "--live" in sys.argv:       # real launchd round trip with a harmless job under a test label
        import os, subprocess
        lab = "org.openjames.selftest"
        plain = text.replace(deploy.LABEL, lab).replace(sys.executable, "/bin/sleep").replace("<string>-m</string><string>openjames.listener</string>", "<string>600</string>")
        r = deploy.install_mac(plain, lab + ".plist", lab)
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{lab}"]); os.remove(r.get("target", "/nonexistent")) if r.get("target") else None
        assert r["ok"] and r["running"], r
print("ok")
