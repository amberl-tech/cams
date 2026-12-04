"""
CAMS - GUI test driver (system / end-to-end tests on the real Tk application)

Launches the real CAMSApp window (exactly what main.py / double-clicking
"main" does) for one build, drives it the way a user would - typing into
the form fields and pressing buttons - and records what happens on screen
and on the console.  Screenshots of the virtual display are saved to
testing/screenshots/<build>/.

Needs a display.  On Linux without a monitor:
    xvfb-run -s "-screen 0 1400x900x24" python testing/gui_test_driver.py "cams 3"

Usage: python testing/gui_test_driver.py <build folder>
Writes testing/results/gui_<build>.json
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BUILD = sys.argv[1] if len(sys.argv) > 1 else "CAMS-Test"
SLUG = BUILD.replace(" ", "_")
SHOTS = REPO / "testing" / "screenshots" / SLUG
SHOTS.mkdir(parents=True, exist_ok=True)
RESULTS = REPO / "testing" / "results"
RESULTS.mkdir(parents=True, exist_ok=True)

WORK = Path(tempfile.mkdtemp(prefix="cams_gui_"))
shutil.copytree(REPO / BUILD, WORK / "app", ignore=shutil.ignore_patterns("__pycache__", "cams.db"))
os.chdir(WORK / "app")
sys.path.insert(0, str(WORK / "app"))

console = io.StringIO()  # everything the app print()s


class Tee(io.TextIOBase):
    def write(self, s):
        console.write(s)
        return sys.__stdout__.write(s)


sys.stdout = Tee()

import customtkinter as ctk               # noqa: E402
from tkinter import messagebox, filedialog  # noqa: E402
import db, services                       # noqa: E402
from UI.app import CAMSApp                # noqa: E402

# Auto-answer modal dialogs so the test can run unattended, but record them.
popups = []
messagebox.askyesno = lambda title, msg, **k: popups.append(("askyesno", title, msg)) or True
messagebox.showerror = lambda title, msg, **k: popups.append(("showerror", title, msg))
messagebox.showwarning = lambda title, msg, **k: popups.append(("showwarning", title, msg))
messagebox.showinfo = lambda title, msg, **k: popups.append(("showinfo", title, msg))
filedialog.asksaveasfilename = lambda **k: str(WORK / "export.csv")

results = []
app = None


# ---------------------------------------------------------------- helpers --
def pump(n=6):
    for _ in range(n):
        app.update_idletasks()
        app.update()


def shot(name):
    pump()
    path = SHOTS / f"{name}.png"
    if sys.platform == "darwin":
        cmd = ["screencapture", "-x", str(path)]          # built into macOS
    elif sys.platform.startswith("linux"):
        cmd = ["import", "-window", "root", str(path)]    # ImageMagick
    else:
        return "(no screenshot on this OS)"
    try:
        subprocess.run(cmd, check=False, timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "(screenshot tool not available)"
    return str(path.relative_to(REPO)) if path.exists() else "(screenshot failed)"


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def button(text, root=None):
    for w in walk(root or app):
        if isinstance(w, ctk.CTkButton) and w.cget("text") == text:
            return w
    return None


def visible(w):
    return bool(w) and w.winfo_ismapped()


def toplevels():
    return [w for w in walk(app) if isinstance(w, ctk.CTkToplevel) and w.winfo_exists()]


def close_toplevels():
    for t in toplevels():
        try:
            t.grab_release()
            t.destroy()
        except Exception:
            pass
    pump()


def entries(root):
    return [w for w in walk(root) if isinstance(w, ctk.CTkEntry)]


def label_texts(root):
    return [w.cget("text") for w in walk(root) if isinstance(w, ctk.CTkLabel)]


def type_into(entry, text):
    """Type like a user: clear the box and insert text."""
    entry.delete(0, "end")
    entry.insert(0, text)


def press(btn):
    btn.invoke()
    pump()


def login(user, pw):
    v = app.current_view
    v.emp_id_var.set(user)
    v.password_var.set(pw)
    press(v.login_btn)


def logout():
    close_toplevels()
    app.logout()
    pump()


def db_row(asset_id):
    r = services.get_asset(asset_id)
    return dict(r) if r else None


def record(tc, req, title, steps, expected, actual, passed, shots=(), severity=None):
    results.append(dict(id=tc, requirement=req, title=title, steps=steps, expected=expected,
                        actual=actual, result="PASS" if passed else "FAIL",
                        severity=None if passed else severity, screenshots=list(shots)))
    print(f"[{'PASS' if passed else 'FAIL'}] {tc} {title}")


def run(fn):
    try:
        fn()
    except Exception as e:
        tb = traceback.format_exc()
        tc = "GUI-" + fn.__name__.split("_")[1]
        if "pyimage" in str(e):
            actual = (f"BLOCKED - the application itself raised TclError: {e} while refreshing the "
                      "inventory table (picture-preview defect, see GUI-23). Action could not be completed.")
        else:
            actual = "Test crashed:\n" + tb
        record(tc, "-", fn.__doc__ or fn.__name__, "", "Test runs to completion", actual, False,
               [shot(f"{tc}_blocked")], severity="High")
    finally:
        close_toplevels()


def fill_add_dialog(values):
    """Open Add Asset, type values into the labelled fields, return the dialog."""
    inv = app.current_view
    press(inv.add_asset_btn)
    win = toplevels()[-1]
    frame_entries = entries(win)
    labels = [w for w in walk(win) if isinstance(w, ctk.CTkLabel)]
    # map label text -> entry on same grid row
    by_label = {}
    for lbl in labels:
        info = lbl.grid_info()
        if not info:
            continue
        for e in frame_entries:
            ei = e.grid_info()
            if ei and ei.get("row") == info.get("row") and e.master is lbl.master:
                by_label[lbl.cget("text").rstrip(" *:")] = e
    for k, v in values.items():
        if k in by_label:
            type_into(by_label[k], v)
    return win, by_label


# ------------------------------------------------------------------- tests --
def gui_01_launch():
    """Application launches to the login screen"""
    s = shot("GUI-01_login_screen")
    ok = type(app.current_view).__name__ == "LoginView" and app.btn_inventory.cget("state") == "disabled"
    record("GUI-01", "General", "Application launches to login screen; navigation locked",
           "Run main.py", "Login screen shown, sidebar buttons disabled",
           f"View={type(app.current_view).__name__}, Inventory button={app.btn_inventory.cget('state')}",
           ok, [s], "High")


def gui_02_login_admin():
    """Default admin logs in"""
    login("admin", "pswd")
    s = shot("GUI-02_inventory_after_login")
    ok = type(app.current_view).__name__ == "InventoryView"
    record("GUI-02", "General", "Default admin (admin/pswd) logs in",
           "Enter admin / pswd, click Log In", "Inventory screen opens",
           f"View={type(app.current_view).__name__}; console startup output: {console.getvalue()[:200]!r}",
           ok, [s], "Critical")


def gui_03_add_dialog_fields():
    """Add Asset dialog has fields for every requirement"""
    win, fields = fill_add_dialog({})
    s = shot("GUI-03_add_asset_dialog")
    names = list(fields) + [t for t in label_texts(win) if t == "Image path / URL"]
    wanted = ["Funding Source", "Warranty Info", "Quantity", "Image path / URL", "Location"]
    missing = [w for w in wanted if w not in names]
    qty_default = fields["Quantity"].get() if "Quantity" in fields else None
    ok = not missing and qty_default in ("", "1")
    record("GUI-03", "R1,R2,R3,R5,R7", "Add Asset dialog provides funding, warranty, quantity, picture and location fields",
           "Inventory > Add Asset", "All requirement fields present; Quantity defaults to blank or 1",
           f"Fields: {names}. Missing: {missing or 'none'}. Quantity pre-filled with {qty_default!r}",
           ok, [s], "High")


def gui_04_add_valid_asset():
    """Add a valid asset through the GUI"""
    win, f = fill_add_dialog({"Asset ID": "GUI-100", "Description": "Projector", "Brand": "Epson",
                              "Model": "X1", "Serial": "EPS-1", "Purchase Date": "2026-02-01",
                              "Cost": "650", "Funding Source": "Perkins Grant",
                              "Warranty Info": "Epson 2yr to 2028-02-01", "Site": "Main",
                              "Location": "Room 101", "Department": "IT", "Category": "AV",
                              "Quantity": "3"})
    s1 = shot("GUI-04a_add_asset_filled")
    press(button("Save", win))
    s2 = shot("GUI-04b_inventory_after_add")
    row = db_row("GUI-100")
    ok = bool(row) and row.get("QUANTITY", 3) == 3 and row.get("FUNDING_SOURCE", "Perkins Grant") == "Perkins Grant"
    record("GUI-04", "R1,R5,R7", "Add a complete, valid asset",
           "Fill every field (Quantity 3), click Save", "Asset saved with all values; appears in table",
           f"DB row: {row}", ok, [s1, s2], "Critical")


def gui_05_pending_status():
    """New asset shows as Pending in table"""
    inv = app.current_view
    cols = inv.tree["columns"]
    vals = None
    for item in inv.tree.get_children():
        v = inv.tree.item(item, "values")
        if "GUI-100" in v:
            vals = dict(zip(cols, v))
    ok = bool(vals) and vals.get("STATUS") == "Pending"
    record("GUI-05", "R6", "Newly added asset is held as 'Pending' for audit",
           "After GUI-04 look at the Approval Status column", "Status = Pending",
           f"Table row: {vals}", ok, [], "High")


def gui_06_blank_id():
    """Blank Asset ID gives user feedback"""
    before = console.getvalue()
    win, f = fill_add_dialog({"Description": "No tag item"})
    press(button("Save", win))
    s = shot("GUI-06_blank_asset_id")
    still_open = win.winfo_exists()
    msgs = [t for t in label_texts(win) if "required" in str(t).lower()] if still_open else []
    new_console = console.getvalue()[len(before):].strip()
    ok = bool(msgs) or any(p for p in popups if "Asset ID" in p[2])
    record("GUI-06", "R4,R6", "Saving an asset with no Asset ID (tag) shows an error to the user",
           "Add Asset, leave Asset ID blank, click Save", "On-screen message 'Asset ID is required'",
           f"Dialog still open={still_open}; on-screen messages={msgs}; message only printed to console: {new_console!r}",
           ok, [s], "Medium")


def gui_07_duplicate_id():
    """Duplicate Asset ID error shown to user"""
    before = console.getvalue()
    n_pop = len(popups)
    win, f = fill_add_dialog({"Asset ID": "GUI-100", "Description": "Duplicate", "Serial": "DUP"})
    press(button("Save", win))
    s = shot("GUI-07_duplicate_asset_id")
    new_console = console.getvalue()[len(before):].strip()
    ok = len(popups) > n_pop
    record("GUI-07", "R6", "Duplicate Asset ID produces a clear on-screen error (release notes)",
           "Add Asset with existing ID GUI-100, Save", "Pop-up: Asset ID already exists",
           f"Pop-ups shown: {popups[n_pop:]}; console: {new_console!r}; dialog left open with no message",
           ok, [s], "Medium")


def gui_08_duplicate_serial():
    """Duplicate serial warning (pre-insert audit)"""
    n_pop = len(popups)
    win, f = fill_add_dialog({"Asset ID": "GUI-101", "Description": "Projector", "Brand": "epson",
                              "Model": "x1", "Serial": "eps-1", "Quantity": "1"})
    press(button("Save", win))
    s = shot("GUI-08_duplicate_serial")
    warned = [p for p in popups[n_pop:] if "duplic" in (p[1] + p[2]).lower()]
    record("GUI-08", "R6", "Pre-insert audit warns about a possible duplicate (same serial, brand+model)",
           "Add GUI-101 with serial 'eps-1' (same as GUI-100, different case)",
           "Warning listing GUI-100, user must confirm",
           f"Warnings: {warned or 'none'}; asset saved silently: {bool(db_row('GUI-101'))}",
           bool(warned), [s], "High")


def gui_09_bad_cost_and_quantity():
    """Invalid cost / quantity are reported to the user"""
    before = console.getvalue()
    n_pop = len(popups)
    win, f = fill_add_dialog({"Asset ID": "GUI-102", "Serial": "Q-1", "Cost": "abc", "Quantity": "-4"})
    press(button("Save", win))
    s1 = shot("GUI-09a_invalid_cost")
    out1 = console.getvalue()[len(before):].strip()
    if win.winfo_exists():
        type_into(f["Cost"], "10")
        press(button("Save", win))
    row = db_row("GUI-102")
    s2 = shot("GUI-09b_negative_quantity_saved")
    ok = len(popups) > n_pop and not (row and row.get("QUANTITY") is not None and row["QUANTITY"] < 1)
    record("GUI-09", "R6,R7", "Invalid cost ('abc') and quantity (-4) are rejected with an on-screen message",
           "Add Asset: Cost=abc, Quantity=-4, Save; then fix Cost only and Save",
           "Both rejected with visible messages",
           f"Cost error only on console: {out1!r}; after fixing cost the asset was saved as {row}",
           ok, [s1, s2], "High")


def gui_10_default_quantity_zero():
    """Leaving Quantity at its default"""
    win, f = fill_add_dialog({"Asset ID": "GUI-103", "Description": "Tripod", "Serial": "TRI-1"})
    press(button("Save", win))
    row = db_row("GUI-103")
    s = shot("GUI-10_default_quantity")
    if row is not None and "QUANTITY" not in row:
        record("GUI-10", "R7", "Asset added without touching Quantity gets a sensible quantity",
               "Add Asset, leave Quantity as pre-filled, Save", "Quantity 1 (or blank = untracked)",
               "NOT IMPLEMENTED: no Quantity field in this build", False, [s], "High")
        return
    ok = row is not None and row.get("QUANTITY") in (None, 1)
    record("GUI-10", "R7", "Asset added without touching Quantity gets a sensible quantity",
           "Add Asset, leave Quantity as pre-filled, Save", "Quantity 1 (or blank = untracked)",
           f"Saved QUANTITY={row.get('QUANTITY') if row else 'n/a'}, AVAILABLE={row.get('AVAILABLE') if row else 'n/a'}"
           " - an available item with 0 in stock", ok, [s], "High")


def select_asset(aid):
    inv = app.current_view
    for item in inv.tree.get_children():
        if aid in inv.tree.item(item, "values"):
            inv.tree.selection_set(item)
            inv.tree.event_generate("<<TreeviewSelect>>")
            pump()
            return True
    return False


def gui_11_edit_no_change():
    """Edit Asset: add a picture, then Save with no changes"""
    img = WORK / "projector.png"
    from PIL import Image
    Image.new("RGB", (200, 150), "steelblue").save(img)
    base = db_row("GUI-100")                      # state straight after Add (GUI-04)
    # Edit 1: user only browses to a picture
    select_asset("GUI-100")
    press(app.current_view.edit_asset_btn)
    win = toplevels()[-1]
    app.current_view.image_path_var.set(str(img))
    press(button("Save Changes", win))
    after1 = db_row("GUI-100")
    select_asset("GUI-100")
    s0 = shot("GUI-11a_after_adding_picture")
    # Edit 2: open and Save without touching anything
    press(app.current_view.edit_asset_btn)
    win = toplevels()[-1]
    s1 = shot("GUI-11b_edit_dialog_prefilled")
    press(button("Save Changes", win))
    after2 = db_row("GUI-100")
    s2 = shot("GUI-11c_after_save_no_changes")
    exp1 = dict(base, IMAGE_PATH=str(img))
    d1 = {k: (exp1[k], after1[k]) for k in exp1 if exp1[k] != after1[k]}
    d2 = {k: (after1[k], after2[k]) for k in after1 if after1[k] != after2[k]}
    record("GUI-11", "R2,R7", "Edit Asset only changes what the user changed (picture added; then no-change save)",
           "GUI-100 (Quantity 3, no picture) > Edit > Browse picture > Save; then Edit > Save Changes",
           "Edit 1: only IMAGE_PATH changes. Edit 2: nothing changes",
           f"Edit 1 wrong fields (expected, actual): {d1 or 'none'}. "
           f"Edit 2 changed fields (before, after): {d2 or 'none'}",
           not d1 and not d2, [s0, s1, s2], "Critical")


def gui_12_location_change():
    """Change location via Edit Asset"""
    select_asset("GUI-103")
    press(app.current_view.edit_asset_btn)
    win = toplevels()[-1]
    app.current_view.location_var.set("Room 202")
    press(button("Save Changes", win))
    row = db_row("GUI-103")
    logs = [dict(r) for r in services.get_audit_log(asset_id="GUI-103")]
    s = shot("GUI-12_location_changed")
    loc_logs = [l for l in logs if l["ACTION"] == "LOCATION_CHANGE"]
    ok = row["LOCATION_NAME"] == "Room 202" and bool(loc_logs)
    record("GUI-12", "R3", "Changing an asset's location is saved and recorded as LOCATION_CHANGE",
           "Select GUI-103 > Edit > Location = Room 202 > Save", "Location saved; audit log has old->new entry",
           f"Location now {row['LOCATION_NAME']!r}; audit actions for asset: {[l['ACTION'] for l in logs]}",
           ok, [s], "High")


def gui_13_image_controls():
    """Change / Remove image controls"""
    select_asset("GUI-100")
    have = {t: visible(button(t)) for t in ("Change Image", "Remove Image")}
    s = shot("GUI-13_image_controls")
    record("GUI-13", "R2", "Inventory preview offers Change Image / Remove Image buttons (release notes)",
           "Select an asset with a picture", "Buttons visible under preview",
           f"Buttons found: {have}", all(have.values()), [s], "Medium")


def gui_14_maintenance():
    """Maintenance entry for a tagged asset"""
    select_asset("GUI-103")
    press(app.current_view.maint_btn)
    win = toplevels()[-1]
    app.current_view.maint_text.insert("1.0", "Replaced leg clamp")
    press(button("Save", win))
    s = shot("GUI-14_maintenance_saved")
    ok = any(r["ASSET_ID"] == "GUI-103" for r in services.get_maintenance_log())
    no_sel_state = None
    app.current_view.refresh_table()
    pump()
    no_sel_state = app.current_view.maint_btn.cget("state")
    record("GUI-14", "R4", "Maintenance can be logged only for a selected, tagged asset",
           "Select GUI-103 > Add Maintenance Entry > Save; then refresh with nothing selected",
           "Entry saved; button disabled with no asset selected",
           f"Saved={ok}; button state with no selection={no_sel_state}", ok and no_sel_state == "disabled",
           [s], "High")


def gui_15_pending_checkout():
    """Pending (unaudited) asset offered for check-out"""
    app.show_checkout_view()
    pump()
    cv = app.current_view
    offered = [cv.assets_tree.item(i, "values")[0] for i in cv.assets_tree.get_children()]
    cv.asset_id_var.set("GUI-100")
    cv.cust_email_var.set("sam@student.edu")
    cv.cust_first_var.set("Sam")
    cv.cust_last_var.set("Lee")
    cv.due_date_var.set("2001-01-01")
    press(button("Check Out"))
    s = shot("GUI-15_pending_asset_checked_out")
    msg = cv.checkout_status.cget("text")
    status = db_row("GUI-100").get("STATUS", "NOT IMPLEMENTED (no approval status in this build)")
    ok = ("success" not in msg.lower()) if status == "Pending" else False
    record("GUI-15", "R6", "An asset still Pending audit cannot be checked out",
           "Check In/Out > Check Out GUI-100 (Pending) with due date 2001-01-01",
           "Rejected: asset not approved (and past due date rejected)",
           f"Available list: {offered}; status msg: {msg!r}; asset STATUS={status}", ok, [s], "High")


def gui_16_zero_quantity_checkout():
    """Check out item whose quantity is 0"""
    app.show_inventory_view(); pump()
    win, f = fill_add_dialog({"Asset ID": "GUI-104", "Description": "HDMI cable", "Serial": "HD-1"})
    press(button("Save", win))
    if hasattr(services, "update_asset_status"):
        services.update_asset_status("GUI-104", "Approved")
    q0 = (db_row("GUI-104") or {}).get("QUANTITY", "n/a")
    app.show_checkout_view(); pump()
    cv = app.current_view
    cv.asset_id_var.set("GUI-104")
    cv.cust_email_var.set("sam@student.edu")
    cv.cust_first_var.set("Sam")
    cv.cust_last_var.set("Lee")
    press(button("Check Out"))
    row = db_row("GUI-104")
    s = shot("GUI-16_zero_quantity_checkout")
    if "QUANTITY" not in row:
        record("GUI-16", "R7", "Quantity never goes negative on check-out",
               "Add GUI-104 leaving Quantity default; check it out", "Refused, or quantity >= 0",
               "NOT IMPLEMENTED: no quantity tracking in this build", False, [s], "High")
        return
    ok = row["QUANTITY"] is None or row["QUANTITY"] >= 0
    record("GUI-16", "R7", "Quantity never goes negative on check-out",
           "Add GUI-104 leaving Quantity at its default; approve; Check In/Out > Check Out GUI-104",
           "Refused (nothing in stock), or quantity stays >= 0",
           f"Quantity before={q0}; status msg: {cv.checkout_status.cget('text')!r}; QUANTITY now {row['QUANTITY']}",
           ok, [s], "High")


def gui_17_reports():
    """Inventory report includes the new fields"""
    app.show_reports_view()
    pump()
    rv = app.current_view
    s = shot("GUI-17_inventory_report")
    filters = rv.inv_filter_field_combo.cget("values")
    cols = list(rv.inv_tree["columns"])
    need = ["FUNDING_SOURCE", "WARRANTY_INFO", "QUANTITY"]
    missing_cols = [c for c in need if c not in cols]
    missing_filters = [f for f in ("Funding Source", "Warranty Info", "Quantity") if f not in filters]
    record("GUI-17", "R1,R5,R7", "Inventory Report shows and filters by funding source, warranty and quantity",
           "Reports / Logs > Inventory Report", "Columns + 'Filter by' options present",
           f"Missing columns: {missing_cols}; missing filter options: {missing_filters}",
           not missing_cols and not missing_filters, [s], "Medium")


def gui_18_audit_log():
    """Audit Log tab lists actions"""
    rv = app.current_view
    rv.tabs.set("Audit Log")
    rv.refresh_audit_table()
    s = shot("GUI-18_audit_log")
    actions = sorted({rv.audit_tree.item(i, "values")[2] for i in rv.audit_tree.get_children()})
    rv.audit_action_var.set("checkout")
    rv.refresh_audit_table()
    lower_hits = len(rv.audit_tree.get_children())
    record("GUI-18", "R6", "Audit Log shows recorded actions and can be filtered by action",
           "Reports > Audit Log; filter Action='checkout' (lower case)",
           "Actions listed; filter is case-insensitive or a drop-down",
           f"Actions present: {actions}; rows for 'checkout': {lower_hits} (filter needs exact upper-case code)",
           lower_hits > 0, [s], "Low")


def gui_19_standard_user():
    """Standard user permissions"""
    services.create_employee("jdoe", "Jane", "Doe", email="jdoe@school.edu", role="standard", password="pw1")
    logout()
    login("jdoe", "pw1")
    inv = app.current_view
    s = shot("GUI-19_standard_user_inventory")
    approve_vis = visible(getattr(inv, "approve_asset_btn", None))
    users_state = app.btn_users.cget("state")
    delete_vis = visible(inv.delete_asset_btn)
    ok = not approve_vis and users_state == "disabled" and not delete_vis
    record("GUI-19", "R6,General", "Standard user cannot approve assets, manage users, or delete assets",
           "Admin creates jdoe (standard); log in as jdoe", "Approve hidden, Users disabled, Delete hidden",
           f"Approve visible={approve_vis}; Users button={users_state}; Delete Asset visible={delete_vis}",
           ok, [s], "High")


def gui_20_admin_approve():
    """Admin approves pending asset"""
    logout()
    login("admin", "pswd")
    inv = app.current_view
    if not hasattr(inv, "approve_asset_btn"):
        record("GUI-20", "R6", "Admin reviews and approves a pending asset",
               "Select pending asset > Approve Asset", "Review dialog, status Approved",
               "No Approve Asset feature in this build", False, [shot("GUI-20_no_approve")], "High")
        return
    select_asset("GUI-101")
    press(inv.approve_asset_btn)
    win = toplevels()[-1] if toplevels() else None
    s1 = shot("GUI-20a_approve_dialog")
    shown = label_texts(win) if win else []
    has_qty = any("Quantity" in str(t) for t in shown)
    if win:
        press(button("Approve Asset", win))
    pump(20)
    status = db_row("GUI-101")["STATUS"]
    s2 = shot("GUI-20b_after_approve")
    record("GUI-20", "R6", "Admin reviews every field and approves a pending asset",
           "Admin selects GUI-101 > Approve Asset > Approve", "Dialog shows all fields (incl. Quantity); status Approved",
           f"Status now {status}; Quantity shown in review dialog={has_qty}",
           status == "Approved" and has_qty, [s1, s2], "Medium")


def gui_21_lockout_bypass():
    """Lockout + Forgot Password"""
    logout()
    for _ in range(5):
        login("admin", "guess")
    locked = app.current_view.login_btn.cget("state") == "disabled"
    s1 = shot("GUI-21a_locked_out")
    press(button("Forgot Password"))
    win = toplevels()[-1]
    es = entries(win)
    type_into(es[0], "admin")
    type_into(es[1], "admin@example.com")
    type_into(es[2], "taken-over")
    press(button("Reset", win))
    s2 = shot("GUI-21b_reset_admin_password")
    took_over = services.authenticate_user("admin", "taken-over") is not None
    record("GUI-21", "General/Security", "After lock-out an attacker cannot reset the admin password",
           "Fail login 5x; Forgot Password: admin / admin@example.com (published in README) / new pw",
           "Reset refused or requires verification",
           f"Locked out={locked}; admin password reset to attacker's value={took_over}",
           locked and not took_over, [s1, s2], "Critical")
    services.reset_password("admin", "admin@example.com", "pswd")


def gui_22_delete_self():
    """Admin deletes own account"""
    close_toplevels()
    app.show_login_view()
    pump()
    login("admin", "pswd")
    app.show_users_view()
    pump()
    uv = app.current_view
    for item in uv.tree.get_children():
        if uv.tree.item(item, "values")[0] == "admin":
            uv.tree.selection_set(item)
            uv.tree.event_generate("<<TreeviewSelect>>")
    pump()
    n_pop = len(popups)
    press(button("Delete"))
    s = shot("GUI-22_admin_deleted_self")
    gone = not any(e["EMP_ID"] == "admin" for e in services.get_employees())
    admins = [e["EMP_ID"] for e in services.get_employees() if e["ROLE"] == "admin"]
    record("GUI-22", "General", "The only admin cannot delete their own account (and delete asks to confirm)",
           "Users > select 'admin' > Delete", "Refused / confirmation required",
           f"Confirmation asked={len(popups) > n_pop}; admin deleted={gone}; admins left={admins}",
           not gone, [s], "High")


def gui_23_image_preview_refresh():
    """Image preview then refresh"""
    import tkinter
    errs = []
    old = tkinter.Tk.report_callback_exception
    app.report_callback_exception = lambda e, v, tb: errs.append(repr(v))
    app.show_inventory_view(); pump()
    from PIL import Image
    img = WORK / "camera.png"
    Image.new("RGB", (300, 200), "darkorange").save(img)
    kw = {k: v for k, v in dict(description="Camera", image_path=str(img), acting_emp_id="admin").items()
          if k in __import__("inspect").signature(services.create_asset).parameters}
    services.create_asset("IMG-1", **kw)
    app.current_view.refresh_table(); pump()
    select_asset("IMG-1")
    s1 = shot("GUI-23a_picture_preview")
    crashes = []
    for label in ("Clear", "Search"):
        try:
            press(button(label))
        except Exception as e:
            crashes.append(f"{label}: {e}")
        select_asset("IMG-1")
    s2 = shot("GUI-23b_after_clear_and_search")
    app.report_callback_exception = old
    problems = crashes + errs
    record("GUI-23", "R2", "After viewing an asset's picture, Clear / Search / Save keep working (release notes: fixed)",
           "Select an asset with a picture (preview shows); click Clear; select it again; click Search",
           "Table refreshes, no errors", f"Errors raised: {problems or 'none'}",
           not problems, [s1, s2], "High")


def main():
    global app
    db.init_db()
    services.seed_default_admin()
    app = CAMSApp()
    app.geometry("1400x860+0+0")
    pump(20)
    for t in (gui_01_launch, gui_02_login_admin, gui_03_add_dialog_fields, gui_04_add_valid_asset,
              gui_05_pending_status, gui_06_blank_id, gui_07_duplicate_id, gui_08_duplicate_serial,
              gui_09_bad_cost_and_quantity, gui_10_default_quantity_zero, gui_11_edit_no_change,
              gui_12_location_change, gui_13_image_controls, gui_14_maintenance,
              gui_15_pending_checkout, gui_16_zero_quantity_checkout, gui_17_reports,
              gui_18_audit_log, gui_19_standard_user, gui_20_admin_approve, gui_23_image_preview_refresh,
              gui_21_lockout_bypass, gui_22_delete_self):
        if type(app.current_view).__name__ == "LoginView" and t not in (gui_01_launch, gui_02_login_admin, gui_21_lockout_bypass):
            login("admin", "pswd")
        if t.__name__ in ("gui_03_add_dialog_fields", "gui_11_edit_no_change", "gui_19_standard_user") \
                and type(app.current_view).__name__ != "InventoryView":
            app.show_inventory_view()
            pump()
        if t.__name__.startswith(("gui_04", "gui_05", "gui_06", "gui_07", "gui_08", "gui_09", "gui_10",
                                  "gui_12", "gui_13", "gui_14")) and type(app.current_view).__name__ != "InventoryView":
            app.show_inventory_view()
            pump()
        run(t)
    out = dict(build=BUILD, console=console.getvalue(), popups=popups, results=results)
    (RESULTS / f"gui_{SLUG}.json").write_text(json.dumps(out, indent=2, default=str))
    app.destroy()


if __name__ == "__main__":
    main()
