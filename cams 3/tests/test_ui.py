"""
UI tests for CAMS: drive the real CustomTkinter windows on a virtual display
(run under xvfb-run). Fields are filled through the same Tk variables the
entry boxes are bound to, and the same button callbacks are invoked.

First docstring line of each test: "ID | Area | Expected result".
"""
import os

import pytest

if not os.environ.get("DISPLAY"):
    pytest.skip("UI tests need a display (run under xvfb-run)", allow_module_level=True)

import customtkinter as ctk  # noqa: E402
from tkinter import messagebox  # noqa: E402

import services as s  # noqa: E402
from UI.app import CAMSApp  # noqa: E402
from UI.inventory_view import InventoryView  # noqa: E402
from UI.checkout_view import CheckoutView  # noqa: E402
from UI.reports_view import ReportsView  # noqa: E402
from UI.users_view import UsersView  # noqa: E402


@pytest.fixture
def app():
    a = CAMSApp()
    a.update()
    yield a
    try:
        a.destroy()
    except Exception:
        pass


def _login(app, emp="admin", pw="pswd"):
    v = app.current_view
    v.emp_id_var.set(emp)
    v.password_var.set(pw)
    v.handle_login()
    app.update()


def _toplevels(widget):
    return [w for w in widget.winfo_children() if isinstance(w, ctk.CTkToplevel)]


def _new_toplevel(widget, before):
    widget.update()
    new = [w for w in _toplevels(widget) if w not in before]
    assert new, "dialog did not open"
    return new[-1]


def _all_text(widget):
    """Collect the text of every label/button inside a widget tree."""
    out = []
    stack = [widget]
    while stack:
        w = stack.pop()
        try:
            t = w.cget("text")
            if t:
                out.append(str(t))
        except Exception:
            pass
        stack.extend(w.winfo_children())
    return out


def _add_asset_via_dialog(view, asset_id, quantity=None, **fields):
    before = _toplevels(view)
    view.open_add_asset_window()
    win = _new_toplevel(view, before)
    view.asset_id_var.set(asset_id)
    for k, val in fields.items():
        getattr(view, f"{k}_var").set(val)
    if quantity is not None:
        view.quantity_var.set(quantity)
    view.save_asset(win)
    view.update()
    return win


def _tree_rows(tree):
    return [tree.item(i, "values") for i in tree.get_children()]


# ================================================================ LOGIN
def test_ui_login_admin(app):
    """UI-01 | Login screen | Admin login enables all menu buttons incl. Users and opens Inventory
    Enter admin / pswd, click Log In."""
    _login(app)
    assert app.current_user["EMP_ID"] == "admin"
    assert isinstance(app.current_view, InventoryView)
    for b in (app.btn_inventory, app.btn_users, app.btn_checkout, app.btn_reports, app.btn_logout):
        assert b.cget("state") == "normal"


def test_ui_login_lockout(app):
    """UI-02 | Login screen | 5 wrong passwords disable the Log In button
    Enter wrong password five times."""
    for _ in range(5):
        _login(app, "admin", "bad")
    v = app.current_view
    assert v.login_btn.cget("state") == "disabled"
    assert "Too many failed attempts" in v.status_label.cget("text")


def test_ui_standard_user_permissions(app):
    """UI-03 | Login screen | Standard user cannot open Users and has no Approve button
    Create standard user E1, log in as E1."""
    s.create_employee("E1", "Jane", "Doe", role="standard", password="pw")
    _login(app, "E1", "pw")
    assert app.btn_users.cget("state") == "disabled"
    app.show_users_view()
    assert isinstance(app.current_view, InventoryView)
    assert not app.current_view.approve_asset_btn.winfo_ismapped()


def test_ui_logout(app):
    """UI-04 | Login screen | Logout returns to login and disables menu
    Log in then click Logout."""
    _login(app)
    app.logout()
    app.update()
    assert app.current_user is None
    assert app.btn_inventory.cget("state") == "disabled"


def test_ui_change_password(app):
    """UI-05 | Change password | Change Password dialog updates the password
    Log in, open Change Password, enter pswd / new1 / new1, click Change."""
    _login(app)
    before = _toplevels(app)
    app.open_change_password_window()
    win = _new_toplevel(app, before)
    win.update()
    entries = sorted([w for w in _walk(win) if isinstance(w, ctk.CTkEntry)], key=lambda e: e.winfo_y())
    for e, val in zip(entries, ["pswd", "new1", "new1"]):
        e.delete(0, "end")
        e.insert(0, val)
    [b for b in _walk(win) if isinstance(b, ctk.CTkButton) and b.cget("text") == "Change"][0].invoke()
    assert s.authenticate_user("admin", "new1") is not None


def _walk(w):
    stack = [w]
    while stack:
        x = stack.pop()
        yield x
        stack.extend(x.winfo_children())


# ================================================================ INVENTORY
def test_ui_add_asset(app):
    """UI-06 | Inventory | Add Asset dialog saves the asset; it shows in the table as Pending
    Click Add Asset, fill ID, description, funding source, warranty, quantity 4, Save."""
    _login(app)
    v = app.current_view
    _add_asset_via_dialog(v, "UI1", quantity=4, description="Projector",
                          funding_source="Perkins", warranty_info="Epson 3yr")
    rows = _tree_rows(v.tree)
    assert len(rows) == 1
    row = rows[0]
    assert row[0] == "Pending" and row[1] == "UI1"
    assert row[9] == "Perkins" and row[10] == "Epson 3yr" and row[11] == "4"


def test_ui_table_shows_approved(app):
    """UI-07 | Approval | Inventory table shows 'Approved' for an approved asset
    Create asset, approve it, open Inventory, read the Approval Status column."""
    s.create_asset("UI2", description="Cam")
    s.update_asset_status("UI2", "Approved")
    _login(app)
    row = _tree_rows(app.current_view.tree)[0]
    assert row[0] == "Approved", f"Approval Status column shows {row[0]!r}"


def test_ui_approve_flow(app):
    """UI-08 | Approval | Admin approves a Pending asset from the Approve dialog
    Select a Pending asset, click Approve Asset, click Approve in the dialog."""
    s.create_asset("UI3", description="Mic")
    _login(app)
    v = app.current_view
    item = v.tree.get_children()[0]
    v.tree.selection_set(item)
    v.on_tree_select(None)
    assert v.approve_asset_btn.cget("state") == "normal"
    before = _toplevels(v)
    v.open_approve_asset_window()
    win = _new_toplevel(v, before)
    v.approve_asset_from_dialog(win, "UI3")
    v.update()
    assert s.get_asset("UI3")["STATUS"] == "Approved"


def test_ui_edit_keeps_quantity_and_image(app):
    """UI-09 | Inventory | Opening Edit and saving without changes keeps Quantity and Image Path
    Asset with quantity 3 and image path; Edit Asset, Save Changes."""
    s.create_asset("UI4", description="Tablet", asset_quantity=3, image_path="/img/t.png")
    _login(app)
    v = app.current_view
    v.tree.selection_set(v.tree.get_children()[0])
    v.on_tree_select(None)
    before = _toplevels(v)
    v.open_edit_asset_window()
    win = _new_toplevel(v, before)
    v.save_edited_asset(win, "UI4")
    a = s.get_asset("UI4")
    assert a["QUANTITY"] == 3, f"QUANTITY became {a['QUANTITY']!r}"
    assert a["IMAGE_PATH"] == "/img/t.png", f"IMAGE_PATH became {a['IMAGE_PATH']!r}"


def test_ui_duplicate_id_message(app, monkeypatch):
    """UI-10 | Inventory | Duplicate Asset ID shows the user an error asking for a unique ID
    Add asset UI5, then add UI5 again from the dialog."""
    shown = []
    for fn in ("showerror", "showwarning", "showinfo"):
        monkeypatch.setattr(messagebox, fn, lambda *a, **k: shown.append(a))
    s.create_asset("UI5", description="first")
    _login(app)
    v = app.current_view
    win = _add_asset_via_dialog(v, "UI5", description="second")
    texts = " ".join(_all_text(v) + (_all_text(win) if win.winfo_exists() else []))
    ok = bool(shown) or "unique" in texts.lower() or "exists" in texts.lower()
    assert ok, "No message shown to the user (error only printed to console)"


def test_ui_quantity_validation(app, monkeypatch):
    """UI-11 | Quantity | Add Asset refuses quantity 0 or negative
    Add asset with quantity -1."""
    for fn in ("showerror", "showwarning", "showinfo"):
        monkeypatch.setattr(messagebox, fn, lambda *a, **k: None)
    _login(app)
    v = app.current_view
    _add_asset_via_dialog(v, "UI6", quantity=-1, description="Bad qty")
    a = s.get_asset("UI6")
    assert a is None, f"Asset saved with QUANTITY={a['QUANTITY']}"


def test_ui_duplicate_warning(app, monkeypatch):
    """UI-12 | Pre-insert audit | Adding an asset with the same serial as an existing one warns first
    Existing asset serial SN-9; add a new asset with serial sn-9."""
    asked = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    monkeypatch.setattr(messagebox, "askokcancel", lambda *a, **k: asked.append(a) or False)
    s.create_asset("UI7", serial="SN-9")
    _login(app)
    _add_asset_via_dialog(app.current_view, "UI8", serial="sn-9")
    assert asked, "No duplicate warning; second asset saved silently"


def test_ui_image_controls(app):
    """UI-13 | Pictures | Inventory screen has Change Image and Remove Image buttons
    Log in, look for the buttons in the Inventory view."""
    _login(app)
    texts = _all_text(app.current_view)
    assert any("Change Image" in t for t in texts) and any("Remove Image" in t for t in texts), \
        "Change Image / Remove Image buttons not found"


def test_ui_delete_asset(app, monkeypatch):
    """UI-14 | Inventory | Delete Asset asks for confirmation then removes the asset
    Select asset, click Delete, answer Yes."""
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    s.create_asset("UI9")
    _login(app)
    v = app.current_view
    v.tree.selection_set(v.tree.get_children()[0])
    v.on_tree_select(None)
    v.delete_selected_asset()
    assert s.get_asset("UI9") is None
    assert _tree_rows(v.tree) == []


def test_ui_maintenance_entry(app):
    """UI-15 | Maintenance | Add Maintenance Entry dialog saves the note
    Select asset, open Add Maintenance Entry, type note, Save."""
    s.create_asset("UI10")
    _login(app)
    v = app.current_view
    v.tree.selection_set(v.tree.get_children()[0])
    v.on_tree_select(None)
    before = _toplevels(v)
    v.open_maintenance_window()
    win = _new_toplevel(v, before)
    v.maint_text.insert("1.0", "Lens cleaned")
    [b for b in _walk(win) if isinstance(b, ctk.CTkButton) and b.cget("text") == "Save"][0].invoke()
    rows = s.get_maintenance_log(asset_id="UI10")
    assert len(rows) == 1 and rows[0]["DETAILS"] == "Lens cleaned"


def test_ui_search(app):
    """UI-16 | Inventory | Search box filters the table; Clear shows all
    Two assets; search 'HP'; clear."""
    s.create_asset("S1", brand="Dell")
    s.create_asset("S2", brand="HP")
    _login(app)
    v = app.current_view
    v.search_var.set("HP")
    v.refresh_table()
    assert [r[1] for r in _tree_rows(v.tree)] == ["S2"]
    v.clear_search()
    assert len(_tree_rows(v.tree)) == 2


# ================================================================ CHECKOUT
def test_ui_checkout_and_checkin(app):
    """UI-17 | Check In / Out | Check Out form creates an active checkout; Check In returns it
    Open Check In/Out, fill asset/customer, Check Out; select row, Check In Selected."""
    s.create_asset("C1", description="Laptop")
    _login(app)
    app.show_checkout_view()
    v = app.current_view
    assert isinstance(v, CheckoutView)
    v.asset_id_var.set("C1")
    v.cust_email_var.set("stu@calhoun.edu")
    v.cust_first_var.set("Sam")
    v.cust_last_var.set("Lee")
    v.due_date_var.set("2030-01-31")
    v.do_checkout()
    assert v.checkout_status.cget("text") == "Checked out successfully."
    rows = _tree_rows(v.active_tree)
    assert len(rows) == 1 and rows[0][1] == "C1" and rows[0][4] == "Sam Lee"
    assert "C1" not in [r[0] for r in _tree_rows(v.assets_tree)]
    v.active_tree.selection_set(v.active_tree.get_children()[0])
    v.do_checkin_selected()
    assert v.checkin_status.cget("text") == "Checked in successfully."
    assert _tree_rows(v.active_tree) == []


def test_ui_checkout_required_fields(app):
    """UI-18 | Check In / Out | Check Out with missing fields shows an error
    Click Check Out with only Asset ID filled."""
    _login(app)
    app.show_checkout_view()
    v = app.current_view
    v.asset_id_var.set("C1")
    v.do_checkout()
    assert "required" in v.checkout_status.cget("text")


def test_ui_reservation(app):
    """UI-19 | Reservations | Reserve Asset on a checked-out item saves and shows the reservation
    Check out asset, select it, Reserve Asset, enter name and date, Save."""
    s.create_asset("R1")
    s.create_or_update_customer("c@x.edu", "Al", "Bee")
    s.checkout_asset("R1", "c@x.edu", "admin")
    _login(app)
    app.show_checkout_view()
    v = app.current_view
    v.active_tree.selection_set(v.active_tree.get_children()[0])
    v.on_active_select()
    before = _toplevels(v)
    v.open_reserve_window()
    win = _new_toplevel(v, before)
    entries = [w for w in _walk(win) if isinstance(w, ctk.CTkEntry)]
    vals = {0: "Nursing Dept", 1: "2030-03-01"}
    win.update()
    entries_sorted = sorted(entries, key=lambda e: e.winfo_y())
    for i, e in enumerate(entries_sorted):
        e.insert(0, vals[i])
    [b for b in _walk(win) if isinstance(b, ctk.CTkButton) and b.cget("text") == "Save"][0].invoke()
    res = s.get_active_reservations_for_asset("R1")
    assert len(res) == 1 and res[0]["RESERVED_FOR"] == "Nursing Dept"
    assert "Nursing Dept" in v.checkin_status.cget("text")


# ================================================================ REPORTS
def test_ui_reports_load(app):
    """UI-20 | Reports | Reports screen lists inventory, audit and maintenance entries
    Create asset + maintenance note; open Reports / Logs."""
    s.create_asset("P1", acting_emp_id="admin")
    s.add_maintenance_entry("P1", "admin", "Checked")
    _login(app)
    app.show_reports_view()
    v = app.current_view
    assert isinstance(v, ReportsView)
    assert v.inv_status.cget("text") == "1 asset(s) listed."
    assert len(_tree_rows(v.audit_tree)) == 2
    assert len(_tree_rows(v.maint_tree)) == 1


def test_ui_report_funding_filter(app):
    """UI-21 | Reports | Inventory report 'Filter by' offers Funding Source, Warranty Info and Quantity
    Open Reports / Logs; read the Filter by list."""
    _login(app)
    app.show_reports_view()
    opts = app.current_view.inv_filter_field_combo.cget("values")
    missing = [o for o in ("Funding Source", "Warranty Info", "Quantity") if o not in opts]
    assert not missing, f"Missing from Filter by list: {missing}"


# ================================================================ USERS
def test_ui_users_add_update_delete(app):
    """UI-22 | Users | Admin adds, edits and deletes a user from the Users screen
    Open Users, fill form, Add User; select, change title, Update; select, Delete."""
    _login(app)
    app.show_users_view()
    v = app.current_view
    assert isinstance(v, UsersView)
    v.emp_id_var.set("E9")
    v.first_name_var.set("Pat")
    v.last_name_var.set("Kim")
    v.password_var.set("pw9")
    v.add_employee()
    assert s.authenticate_user("E9", "pw9") is not None
    item = [i for i in v.tree.get_children() if v.tree.item(i, "values")[0] == "E9"][0]
    v.tree.selection_set(item)
    v.on_tree_select(None)
    v.title_var.set("Tech")
    v.update_selected()
    assert [e for e in s.get_employees() if e["EMP_ID"] == "E9"][0]["TITLE"] == "Tech"
    item = [i for i in v.tree.get_children() if v.tree.item(i, "values")[0] == "E9"][0]
    v.tree.selection_set(item)
    v.on_tree_select(None)
    v.delete_selected()
    assert s.authenticate_user("E9", "pw9") is None
