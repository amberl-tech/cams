"""
Run the complete CAMS test campaign against both builds and save results.

    xvfb-run -a -s "-screen 0 1400x900x24" python testing/run_all.py      (Linux, no monitor)
    python testing/run_all.py                                              (Windows / macOS)

Outputs testing/results/unit_<build>.json, gui_<build>.json and screenshots.
"""
import json, os, subprocess, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDS = ["CAMS-Test", "cams 3"]
(HERE / "results").mkdir(exist_ok=True)

UNIT = r'''
import json, sys, unittest
sys.path.insert(0, sys.argv[1])
import test_requirements as t
res = unittest.TextTestRunner(verbosity=1, stream=open("/dev/null" if sys.platform != "win32" else "nul", "w")).run(
    unittest.defaultTestLoader.loadTestsFromModule(t))
out = {}
for case in unittest.defaultTestLoader.loadTestsFromModule(t):
    for test in case:
        out[test.id().split(".")[-1]] = {"result": "PASS", "doc": test.shortDescription(), "detail": ""}
for test, tb in res.failures + res.errors:
    msg = tb.strip().splitlines()[-1]
    out[test.id().split(".")[-1]].update(result="FAIL", detail=msg)
for test, why in res.skipped:
    out[test.id().split(".")[-1]].update(result="SKIP", detail=why)
print(json.dumps(out))
'''

for b in BUILDS:
    slug = b.replace(" ", "_")
    env = dict(os.environ, CAMS_APP_DIR=b)
    r = subprocess.run([sys.executable, "-c", UNIT, str(HERE)], env=env, capture_output=True, text=True)
    data = json.loads(r.stdout.strip().splitlines()[-1])
    (HERE / "results" / f"unit_{slug}.json").write_text(json.dumps(data, indent=2))
    n_fail = sum(v["result"] == "FAIL" for v in data.values())
    print(f"[unit] {b}: {len(data)} tests, {n_fail} failed")
    subprocess.run([sys.executable, str(HERE / "gui_test_driver.py"), b], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    g = json.loads((HERE / "results" / f"gui_{slug}.json").read_text())["results"]
    print(f"[gui ] {b}: {len(g)} tests, {sum(x['result'] == 'FAIL' for x in g)} failed")
