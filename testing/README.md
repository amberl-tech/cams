# CAMS testing

| File | Purpose |
|---|---|
| [`CAMS_Test_Report.md`](CAMS_Test_Report.md) | **The test report**: builds tested, requirements traceability, the defect log (DEF-01…27), and recommendations |
| [`TEST_RESULTS.md`](TEST_RESULTS.md) | Every test case with steps, expected and actual results for both builds, and screenshot links (generated) |
| `test_requirements.py` | 46 automated service/database test cases (unittest), tagged TC-R1-01 … TC-G-11 |
| `gui_test_driver.py` | 23 end-to-end GUI test cases (GUI-01 … GUI-23). They drive the real CAMS window and take screenshots |
| `run_all.py` | Runs both suites against both builds (`CAMS-Test/` and `cams 3/`) |
| `build_results_table.py` | Rebuilds `TEST_RESULTS.md` from `results/*.json` |
| `results/`, `screenshots/` | Raw results and evidence from the last run |

The tests never touch the `cams.db` that ships with a build. Each build is copied to a temporary folder and every run starts from a fresh database.

## Run it

**Quickest on a Mac:** double-click **`Run CAMS Tests.command`** in the repository folder in Finder. It sets everything up on the first run, runs all the tests, and opens the results.

Install the dependencies (CustomTkinter 5.2.2 is the version named in the CAMS README):

```bash
pip install customtkinter==5.2.2 pillow
```

On Windows or macOS (a desktop is available), run this from the repository root:

```bash
python testing/run_all.py
```

On Linux without a monitor, use a virtual display:

```bash
xvfb-run -a -s "-screen 0 1400x900x24" python testing/run_all.py
```

Then rebuild the results table:

```bash
python testing/build_results_table.py
```

To run only one build's service tests:

```bash
CAMS_APP_DIR="cams 3" python -m unittest testing/test_requirements.py -v
```

Screenshots are taken with `screencapture` on macOS (give Terminal *Screen Recording* permission) and ImageMagick `import` on Linux. On Windows the GUI tests still run and record results, but no screenshots are taken.
