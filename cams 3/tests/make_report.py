"""
Build tests/CAMS_Test_Results.xlsx from tests/results.json.

Run after both test files:
    python -m pytest tests/test_services.py
    CAMS_APPEND_RESULTS=1 xvfb-run -a python -m pytest tests/test_ui.py
    python tests/make_report.py
"""
import json
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = Path(__file__).parent

# Defects found, with the tests that show each one.
DEFECTS = [
    ("D-01", "High", "services.py:602-610 (update_asset)",
     "Quantity and Image Path are swapped when an asset is edited. The SQL sets "
     "IMAGE_PATH then QUANTITY, but the values are passed as quantity then image_path.",
     "Every Edit Asset > Save writes the quantity into IMAGE_PATH and the image path into "
     "QUANTITY. The supplied cams.db already has this damage: asset 'test' IMAGE_PATH='3', "
     "asset 'test3' IMAGE_PATH='4'.",
     "AST-07, REQ-02, UI-09"),
    ("D-02", "High", "UI/inventory_view.py:253 (refresh_table)",
     "Approval Status column always shows 'Pending'. `\"STATUS\" in asset` on a sqlite3.Row "
     "checks the values, not the column names, so it is always False.",
     "Approved assets look Pending; admins see Approve Asset enabled for already-approved "
     "items and get 'Only pending assets can be approved.'",
     "UI-07"),
    ("D-03", "Medium", "UI/inventory_view.py:552-557, services.py:create_asset",
     "No quantity validation. update_README says quantity must be a whole number >= 1, "
     "but 0 and negative numbers are saved.",
     "Asset saved with QUANTITY = -1 or 0.",
     "REQ-07, UI-11"),
    ("D-04", "Medium", "services.py:update_asset",
     "Location change is not logged. update_README says a LOCATION_CHANGE audit entry with "
     "old and new location is recorded; only UPDATE_ASSET is written.",
     "No traceability of asset moves.",
     "REQ-03"),
    ("D-05", "Medium", "services.py / UI/inventory_view.py:save_asset",
     "No pre-insert duplicate check (serial, or brand + model, case-insensitive) as described "
     "in update_README / Requirement 6.",
     "Second asset with the same serial is saved silently.",
     "REQ-06, UI-12"),
    ("D-06", "Medium", "UI/inventory_view.py:591-593",
     "Duplicate Asset ID error is only printed to the console; the dialog stays open with no "
     "message. update_README says a clear user-facing message is shown.",
     "User does not know why Save did nothing.",
     "UI-10"),
    ("D-07", "Medium", "UI/inventory_view.py (preview area)",
     "Change Image / Remove Image buttons described in update_README are not in the code.",
     "Images can only be changed by typing a path in Edit Asset (which then hits D-01).",
     "UI-13"),
    ("D-08", "Low", "UI/reports_view.py:139-152, services.py:450-464",
     "Inventory report 'Filter by' list has no Funding Source, Warranty Info or Quantity, "
     "although the service supports them; the report also does not show those columns.",
     "Cannot report on assets by funding source (Requirement 1) from the UI.",
     "UI-21"),
    ("D-09", "Low", "db.py:242-248",
     "init_db() prints every asset's FUNDING_SOURCE to the console at every start-up "
     "(leftover debug code). Same for DEBUG prints in inventory_view.py approve code.",
     "Console noise only.",
     "Seen during start-up smoke test"),
    ("D-10", "Info", "Repository",
     "The code does not match update_README.docx: warranty is a single text field "
     "(not Provider / Start / End / Contact / Notes) and D-03 to D-07 are missing. The "
     "April 2026 update may not have been committed.",
     "",
     "REQ-03, REQ-06, REQ-07, UI-10..UI-13"),
]

GREEN = PatternFill("solid", fgColor="C6EFCE")
RED = PatternFill("solid", fgColor="FFC7CE")
HEAD = PatternFill("solid", fgColor="1F4E78")
WHITE = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")


def _sheet(ws, headers, rows, widths):
    ws.append(headers)
    for c in ws[1]:
        c.fill, c.font, c.alignment = HEAD, WHITE, WRAP
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def main():
    results = json.loads((HERE / "results.json").read_text())
    results.sort(key=lambda r: (r["test"].startswith("tests/test_ui"), r["id"]))

    wb = Workbook()
    summ = wb.active
    summ.title = "Summary"

    ws = wb.create_sheet("Test Results")
    rows = []
    for r in results:
        res = "PASS" if r["outcome"] == "passed" else "FAIL"
        actual = "As expected" if res == "PASS" else r["message"].replace("AssertionError: ", "")
        layer = "UI (real windows, Xvfb)" if "test_ui" in r["test"] else "Service / DB"
        rows.append([r["id"], r["area"], layer, r["steps"], r["expected"], actual, res,
                     r["test"].split("::")[-1]])
    _sheet(ws, ["Test ID", "Area", "Layer", "Steps", "Expected result", "Actual result",
                "Result", "Automated test"], rows, [9, 16, 14, 50, 50, 50, 8, 34])
    for row in ws.iter_rows(min_row=2):
        row[6].fill = GREEN if row[6].value == "PASS" else RED
        row[6].font = Font(bold=True)

    wd = wb.create_sheet("Defects")
    _sheet(wd, ["Defect", "Severity", "Where", "Problem", "Effect", "Failing tests"],
           [list(d) for d in DEFECTS], [8, 9, 30, 60, 50, 22])

    total = len(results)
    passed = sum(r["outcome"] == "passed" for r in results)
    summ.append(["CAMS Test Results"])
    summ["A1"].font = Font(bold=True, size=14)
    summ.append(["Run date", date.today().isoformat()])
    summ.append(["Python", "3.12, CustomTkinter 5.2.2, Tk 8.6 (Linux, Xvfb)"])
    summ.append(["Database", "Fresh empty database per test (supplied cams.db not modified)"])
    summ.append([])
    summ.append(["Area", "Total", "Passed", "Failed"])
    for c in summ[6]:
        c.fill, c.font = HEAD, WHITE
    areas = {}
    for r in results:
        a = areas.setdefault(r["area"], [0, 0])
        a[0] += 1
        a[1] += r["outcome"] == "passed"
    for area, (t, p) in sorted(areas.items()):
        summ.append([area, t, p, t - p])
    summ.append(["TOTAL", total, passed, total - passed])
    for c in summ[summ.max_row]:
        c.font = Font(bold=True)
    summ.append([])
    summ.append(["Defects found", len([d for d in DEFECTS if d[1] != "Info"])])
    summ.column_dimensions["A"].width = 22
    summ.column_dimensions["B"].width = 60

    out = HERE / "CAMS_Test_Results.xlsx"
    wb.save(out)
    print(f"{passed}/{total} passed -> {out}")


if __name__ == "__main__":
    main()
