"""
Service-layer and database tests for CAMS (db.py + services.py).

First docstring line of each test: "ID | Area | Expected result".
The rest of the docstring is the test steps.
"""
import sqlite3

import pytest

import db
import services as s


def _asset(asset_id="A100", **kw):
    defaults = dict(
        description="Dell Laptop", brand="Dell", model="Latitude 5440",
        serial="SN-100", purchase_date="2025-01-15", cost=899.99,
        funding_source="Grant 2025", warranty_info="Dell ProSupport to 2028",
        site_name="Main Campus", location_name="Room 101",
        dept_name="IT", category_name="Laptop", asset_quantity=None,
        acting_emp_id="admin",
    )
    defaults.update(kw)
    return s.create_asset(asset_id, **defaults)


def _actions():
    return [r["ACTION"] for r in s.get_audit_log()]


# =============================================================== DATABASE
def test_db_schema():
    """DB-01 | Database | All 10 tables are created on a new database
    Start with an empty database file and run init_db()."""
    conn = db.get_connection()
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    for t in ["User", "Customers", "Site", "Location", "Department", "Category",
              "Asset", "Checkout", "Reservation", "Policy", "AuditLog"]:
        assert t in names


def test_db_asset_new_columns():
    """DB-02 | Database | Asset table has STATUS, FUNDING_SOURCE, WARRANTY_INFO, QUANTITY columns
    Inspect the Asset table columns."""
    conn = db.get_connection()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(Asset)")}
    conn.close()
    assert {"STATUS", "FUNDING_SOURCE", "WARRANTY_INFO", "QUANTITY"} <= cols


def test_db_init_is_rerunnable():
    """DB-03 | Database | Running init_db() again keeps existing data
    Add an asset, run init_db() a second time, check the asset is still there."""
    _asset()
    db.init_db()
    assert s.get_asset("A100") is not None


def test_db_status_check_constraint():
    """DB-04 | Database | STATUS only accepts 'Approved' or 'Pending'
    Try to write STATUS='Deleted' directly in SQL."""
    _asset()
    conn = db.get_connection()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE Asset SET STATUS='Deleted' WHERE ASSET_ID='A100'")
    conn.close()


# =============================================================== LOGIN / USERS
def test_default_admin_seeded():
    """USR-01 | Login | Default admin/pswd can log in on a new database
    Fresh database, call authenticate_user('admin', 'pswd')."""
    u = s.authenticate_user("admin", "pswd")
    assert u is not None and u["ROLE"] == "admin"


def test_seed_admin_only_once():
    """USR-02 | Login | Default admin is not duplicated on restart
    Call seed_default_admin() a second time; only one user exists."""
    s.seed_default_admin()
    assert len(s.get_employees()) == 1


def test_login_wrong_password():
    """USR-03 | Login | Wrong password or unknown user is rejected
    authenticate_user with bad password and with unknown ID."""
    assert s.authenticate_user("admin", "wrong") is None
    assert s.authenticate_user("nobody", "pswd") is None


def test_create_employee_and_login():
    """USR-04 | Users | New employee is saved, can log in, and creation is audited
    Admin creates employee E1 (standard) with password; E1 logs in."""
    s.create_employee("E1", "Jane", "Doe", "jane@calhoun.edu", "Tech", "standard", "pw1", acting_emp_id="admin")
    assert s.authenticate_user("E1", "pw1")["ROLE"] == "standard"
    assert "CREATE_EMPLOYEE" in _actions()


def test_create_duplicate_employee():
    """USR-05 | Users | Creating an employee with an existing ID is refused
    Create E1 twice."""
    s.create_employee("E1", "Jane", "Doe", password="x")
    with pytest.raises(sqlite3.IntegrityError):
        s.create_employee("E1", "John", "Roe", password="y")


def test_update_employee_keeps_password():
    """USR-06 | Users | Editing an employee changes details but not the password
    Update E1's name/role; log in with the original password."""
    s.create_employee("E1", "Jane", "Doe", password="pw1")
    s.update_employee("E1", "Janet", "Smith", "j@x.edu", "Lead", "admin", acting_emp_id="admin")
    u = s.authenticate_user("E1", "pw1")
    assert u["FIRST_NAME"] == "Janet" and u["ROLE"] == "admin"
    assert "UPDATE_EMPLOYEE" in _actions()


def test_delete_employee():
    """USR-07 | Users | Deleted employee can no longer log in
    Delete E1 then try to log in."""
    s.create_employee("E1", "Jane", "Doe", password="pw1")
    s.delete_employee("E1", acting_emp_id="admin")
    assert s.authenticate_user("E1", "pw1") is None
    assert "DELETE_EMPLOYEE" in _actions()


def test_is_user_admin():
    """USR-08 | Users | is_user_admin is True for admin, False for standard/unknown
    Check admin, standard user E1 and unknown ID."""
    s.create_employee("E1", "Jane", "Doe", role="standard", password="x")
    assert s.is_user_admin("admin") is True
    assert s.is_user_admin("E1") is False
    assert s.is_user_admin("ghost") is False


def test_reset_password_matching_email():
    """USR-09 | Login | Forgot-password resets when Emp ID + email match
    reset_password('admin','admin@example.com','new'); log in with new."""
    assert s.reset_password("admin", "admin@example.com", "new") is True
    assert s.authenticate_user("admin", "new") is not None


def test_reset_password_wrong_email():
    """USR-10 | Login | Forgot-password refuses when email does not match
    reset_password with wrong email; old password still works."""
    assert s.reset_password("admin", "bad@example.com", "new") is False
    assert s.authenticate_user("admin", "pswd") is not None


def test_change_password():
    """USR-11 | Login | Change password needs the correct current password
    Wrong current password fails; right one succeeds."""
    assert s.change_password("admin", "bad", "n1") is False
    assert s.change_password("admin", "pswd", "n1") is True
    assert s.authenticate_user("admin", "n1") is not None


# =============================================================== CUSTOMERS
def test_customer_create_and_update():
    """CUS-01 | Customers | Customer is created once and updated by email
    create_or_update_customer twice with the same email."""
    s.create_or_update_customer("c@x.edu", "Al", "Bee", "555")
    s.create_or_update_customer("c@x.edu", "Alan", "Bee", "556")
    rows = s.get_customers()
    assert len(rows) == 1 and rows[0]["FIRST_NAME"] == "Alan" and rows[0]["PHONE"] == "556"


def test_customer_search():
    """CUS-02 | Customers | Customer search matches email, name or phone
    Two customers; search by part of a name."""
    s.create_or_update_customer("a@x.edu", "Ann", "Lee")
    s.create_or_update_customer("b@x.edu", "Bob", "Ray")
    assert [r["CUST_EMAIL"] for r in s.get_customers("Ray")] == ["b@x.edu"]


# =============================================================== ASSETS
def test_create_asset_all_fields():
    """AST-01 | Inventory | New asset saves every field incl. funding source, warranty, quantity
    Create asset with all fields; read it back."""
    _asset(asset_quantity=5, image_path="/img/a.png")
    a = s.get_asset("A100")
    assert a["FUNDING_SOURCE"] == "Grant 2025"
    assert a["WARRANTY_INFO"] == "Dell ProSupport to 2028"
    assert a["QUANTITY"] == 5
    assert a["IMAGE_PATH"] == "/img/a.png"
    assert a["COST"] == 899.99 and a["AVAILABLE"] == 1


def test_new_asset_is_pending():
    """AST-02 | Approval | New asset starts with STATUS 'Pending'
    Create asset; check STATUS."""
    _asset()
    assert s.get_asset("A100")["STATUS"] == "Pending"


def test_create_asset_audited():
    """AST-03 | Audit | Adding an asset writes an ADD_ASSET audit entry
    Create asset as admin; check audit log."""
    _asset()
    log = s.get_audit_log(action="ADD_ASSET")
    assert len(log) == 1 and log[0]["ASSET_ID"] == "A100"


def test_duplicate_asset_id_rejected():
    """AST-04 | Inventory | Second asset with the same Asset ID is refused
    Create A100 twice."""
    _asset()
    with pytest.raises(sqlite3.IntegrityError):
        _asset()


def test_asset_search():
    """AST-05 | Inventory | Search finds assets by ID, brand, model, location, dept
    Two assets; search by brand and by location."""
    _asset("A1", brand="Dell", location_name="Lab A")
    _asset("A2", brand="HP", location_name="Lab B", serial="SN-2")
    assert [r["ASSET_ID"] for r in s.get_assets("HP")] == ["A2"]
    assert [r["ASSET_ID"] for r in s.get_assets("Lab A")] == ["A1"]
    assert len(s.get_assets()) == 2


def test_update_asset_fields():
    """AST-06 | Inventory | Editing an asset saves the new description, funding and warranty
    Update A100 then read it back."""
    _asset()
    s.update_asset("A100", description="New desc", funding_source="Perkins",
                   warranty_info="None", site_name="West", acting_emp_id="admin")
    a = s.get_asset("A100")
    assert (a["DESCRIPTION"], a["FUNDING_SOURCE"], a["WARRANTY_INFO"], a["SITE_NAME"]) == \
        ("New desc", "Perkins", "None", "West")
    assert "UPDATE_ASSET" in _actions()


def test_update_asset_quantity_and_image():
    """AST-07 | Inventory | Editing an asset keeps Quantity and Image Path in the right fields
    Create asset with quantity 3 and image path; update with quantity 7 and new image path."""
    _asset(asset_quantity=3, image_path="/img/old.png")
    s.update_asset("A100", description="x", quantity=7, image_path="/img/new.png")
    a = s.get_asset("A100")
    assert a["QUANTITY"] == 7, f"QUANTITY is {a['QUANTITY']!r}"
    assert a["IMAGE_PATH"] == "/img/new.png", f"IMAGE_PATH is {a['IMAGE_PATH']!r}"


def test_delete_asset():
    """AST-08 | Inventory | Deleting an asset removes it and is audited
    Delete A100."""
    _asset()
    s.delete_asset("A100", acting_emp_id="admin")
    assert s.get_asset("A100") is None
    assert "DELETE_ASSET" in _actions()


def test_delete_missing_asset():
    """AST-09 | Inventory | Deleting an asset that does not exist gives an error
    delete_asset('NOPE')."""
    with pytest.raises(ValueError):
        s.delete_asset("NOPE")


def test_approve_asset():
    """AST-10 | Approval | Admin approval changes STATUS to Approved and is audited
    update_asset_status('A100','Approved')."""
    _asset()
    s.update_asset_status("A100", "Approved", acting_emp_id="admin")
    assert s.get_asset("A100")["STATUS"] == "Approved"
    assert "UPDATE_ASSET_STATUS" in _actions()


def test_approve_invalid_status():
    """AST-11 | Approval | Invalid status or missing asset is refused
    update_asset_status with 'Done', and for a missing asset."""
    _asset()
    with pytest.raises(ValueError):
        s.update_asset_status("A100", "Done")
    with pytest.raises(ValueError):
        s.update_asset_status("NOPE", "Approved")


def test_edit_keeps_approval():
    """AST-12 | Approval | Editing an approved asset keeps it Approved
    Approve A100, then edit description."""
    _asset()
    s.update_asset_status("A100", "Approved")
    s.update_asset("A100", description="edited")
    assert s.get_asset("A100")["STATUS"] == "Approved"


# =============================================================== REQUIREMENTS DOC
def test_req_quantity_must_be_positive_whole_number():
    """REQ-07 | Quantity | Quantity below 1 is rejected (update_README: whole number >= 1)
    create_asset with quantity 0 and -2."""
    for bad in (0, -2):
        try:
            _asset(f"Q{bad}", asset_quantity=bad, serial=f"S{bad}")
        except (ValueError, sqlite3.IntegrityError):
            continue
        pytest.fail(f"Quantity {bad} was accepted and saved")


def test_req_location_change_logged():
    """REQ-03 | Location change | Changing location writes LOCATION_CHANGE audit entry with old and new location
    Create asset in Room 101; edit location to Room 202; check audit log."""
    _asset()
    s.update_asset("A100", description="Dell Laptop", location_name="Room 202", acting_emp_id="admin")
    log = s.get_audit_log(action="LOCATION_CHANGE")
    assert log, f"No LOCATION_CHANGE entry. Actions logged: {_actions()}"
    assert "Room 101" in log[0]["DETAILS"] and "Room 202" in log[0]["DETAILS"]


def test_req_duplicate_check_function():
    """REQ-06 | Pre-insert audit | Service offers a duplicate check by serial / brand+model before adding
    Look for a duplicate-check function in services.py."""
    candidates = [n for n in dir(s) if "dup" in n.lower() or "audit_before" in n.lower()
                  or "find_similar" in n.lower() or "potential" in n.lower()]
    assert candidates, "No duplicate-check function exists in services.py"


def test_req_maintenance_needs_asset_tag():
    """REQ-04 | Maintenance | No maintenance record without an existing asset tag
    add_maintenance_entry for blank asset ID and for a non-existent asset."""
    with pytest.raises(ValueError):
        s.add_maintenance_entry("", "admin", "note")
    with pytest.raises(ValueError):
        s.add_maintenance_entry("NOPE", "admin", "note")
    assert s.get_maintenance_log() == []


def test_req_warranty_tracked():
    """REQ-05 | Warranty | Warranty information is stored and shown on the asset
    Create asset with warranty text; read back."""
    _asset(warranty_info="Provider: Dell; 2025-01-15 to 2028-01-15")
    assert "Dell" in s.get_asset("A100")["WARRANTY_INFO"]


def test_req_funding_source_tracked():
    """REQ-01 | Funding source | Funding source is stored and searchable in the inventory report
    Create asset with funding 'Perkins'; report filtered by Funding Source."""
    _asset(funding_source="Perkins")
    _asset("A2", funding_source="Grant", serial="S2")
    rows = s.get_inventory_report("Perkins", "Funding Source")
    assert [r["ASSET_ID"] for r in rows] == ["A100"]


def test_req_picture_path_stored():
    """REQ-02 | Pictures | Image path can be added, changed and removed
    Create with image, change image, remove image (set to None)."""
    _asset(image_path="/img/1.png")
    s.update_asset("A100", description="x", image_path="/img/2.png", quantity=None)
    assert s.get_asset("A100")["IMAGE_PATH"] == "/img/2.png"
    s.update_asset("A100", description="x", image_path=None, quantity=None)
    assert s.get_asset("A100")["IMAGE_PATH"] is None


# =============================================================== MAINTENANCE
def test_maintenance_entry_and_filters():
    """MNT-01 | Maintenance | Maintenance note is saved and can be filtered by asset and date
    Add note to A100 and A2; filter by asset; filter by a past date range."""
    _asset()
    _asset("A2", serial="S2")
    s.add_maintenance_entry("A100", "admin", "Replaced battery")
    s.add_maintenance_entry("A2", "admin", "Cleaned")
    rows = s.get_maintenance_log(asset_id="A100")
    assert len(rows) == 1 and rows[0]["DETAILS"] == "Replaced battery"
    assert rows[0]["FIRST_NAME"] == "System"
    assert s.get_maintenance_log(start_date="2000-01-01", end_date="2000-12-31") == []
    assert len(s.get_maintenance_log()) == 2


def test_maintenance_requires_note():
    """MNT-02 | Maintenance | Empty note or missing employee is refused
    add_maintenance_entry with blank note and blank emp."""
    _asset()
    with pytest.raises(ValueError):
        s.add_maintenance_entry("A100", "admin", "")
    with pytest.raises(ValueError):
        s.add_maintenance_entry("A100", "", "note")


# =============================================================== CHECKOUT
def test_checkout_and_checkin_single():
    """CHK-01 | Checkout | Asset without quantity becomes unavailable on checkout and available on check-in
    Checkout A100 to customer; check in."""
    _asset()
    s.create_or_update_customer("c@x.edu", "Al", "Bee")
    s.checkout_asset("A100", "c@x.edu", "admin", due_date="2030-01-01", notes="lab")
    assert s.get_asset("A100")["AVAILABLE"] == 0
    active = s.get_active_checkouts()
    assert len(active) == 1 and active[0]["DUE_DATE"] == "2030-01-01T23:59:59"
    s.checkin_transaction(active[0]["TRANSACTION_NO"], acting_emp_id="admin")
    assert s.get_asset("A100")["AVAILABLE"] == 1
    assert s.get_active_checkouts() == []
    acts = _actions()
    assert "CHECKOUT" in acts and "CHECKIN" in acts


def test_checkout_unavailable():
    """CHK-02 | Checkout | Checking out an unavailable asset is refused
    Checkout A100 twice."""
    _asset()
    s.create_or_update_customer("c@x.edu", "Al", "Bee")
    s.checkout_asset("A100", "c@x.edu", "admin")
    with pytest.raises(ValueError, match="not currently available"):
        s.checkout_asset("A100", "c@x.edu", "admin")


def test_checkout_missing_asset_or_email():
    """CHK-03 | Checkout | Missing asset or blank email is refused
    checkout_asset('NOPE',...) and checkout_asset('A100','')."""
    _asset()
    with pytest.raises(ValueError):
        s.checkout_asset("NOPE", "c@x.edu", "admin")
    with pytest.raises(ValueError):
        s.checkout_asset("A100", "", "admin")


def test_checkout_quantity_tracking():
    """CHK-04 | Quantity | Quantity goes down on each checkout, asset unavailable at 0, back up on check-in
    Asset quantity 2: checkout twice, then check in one."""
    _asset(asset_quantity=2)
    s.create_or_update_customer("c@x.edu", "Al", "Bee")
    s.checkout_asset("A100", "c@x.edu", "admin")
    a = s.get_asset("A100")
    assert a["QUANTITY"] == 1 and a["AVAILABLE"] == 1
    s.checkout_asset("A100", "c@x.edu", "admin")
    a = s.get_asset("A100")
    assert a["QUANTITY"] == 0 and a["AVAILABLE"] == 0
    tx = s.get_active_checkouts()[0]["TRANSACTION_NO"]
    s.checkin_transaction(tx)
    a = s.get_asset("A100")
    assert a["QUANTITY"] == 1 and a["AVAILABLE"] == 1


def test_checkin_twice():
    """CHK-05 | Checkout | Checking in the same transaction twice, or a missing one, is refused
    Check in a transaction twice; check in transaction 999."""
    _asset()
    s.create_or_update_customer("c@x.edu", "Al", "Bee")
    s.checkout_asset("A100", "c@x.edu", "admin")
    tx = s.get_active_checkouts()[0]["TRANSACTION_NO"]
    s.checkin_transaction(tx)
    with pytest.raises(ValueError):
        s.checkin_transaction(tx)
    with pytest.raises(ValueError):
        s.checkin_transaction(999)




# =============================================================== RESERVATIONS
def test_reservations_ordering():
    """RES-01 | Reservations | Active reservations listed by target date, undated last; audited
    Create 3 reservations (no date, 2030-05-01, 2030-02-01)."""
    _asset()
    s.create_reservation("A100", "admin", "Undated")
    s.create_reservation("A100", "admin", "May", "2030-05-01")
    s.create_reservation("A100", "admin", "Feb", "2030-02-01")
    names = [r["RESERVED_FOR"] for r in s.get_active_reservations_for_asset("A100")]
    assert names == ["Feb", "May", "Undated"]
    assert _actions().count("RESERVE_ASSET") == 3


# =============================================================== REPORTS
def test_inventory_report_filters():
    """RPT-01 | Reports | Inventory report filters by text, by column and by purchase date range
    Two assets bought 2024 and 2025; filter by Brand, any field, and date range."""
    _asset("A1", brand="Dell", purchase_date="2024-03-01")
    _asset("A2", brand="HP", purchase_date="2025-06-01", serial="S2", description="HP Desktop")
    assert len(s.get_inventory_report()) == 2
    assert [r["ASSET_ID"] for r in s.get_inventory_report("HP", "Brand")] == ["A2"]
    assert [r["ASSET_ID"] for r in s.get_inventory_report("Dell")] == ["A1"]
    assert [r["ASSET_ID"] for r in s.get_inventory_report(start_date="2025-01-01")] == ["A2"]
    assert [r["ASSET_ID"] for r in s.get_inventory_report(end_date="2024-12-31")] == ["A1"]


def test_audit_log_filters():
    """RPT-02 | Reports | Audit log filters by action, asset, employee and date
    Create assets and a maintenance note; filter the audit log."""
    s.create_employee("E1", "Jane", "Doe", password="x")
    _asset("A1")
    _asset("A2", serial="S2", acting_emp_id="E1")
    assert len(s.get_audit_log(action="ADD_ASSET")) == 2
    assert [r["ASSET_ID"] for r in s.get_audit_log(emp_id="E1")] == ["A2"]
    assert len(s.get_audit_log(asset_id="A1")) == 1
    assert s.get_audit_log(start_date="2000-01-01", end_date="2000-01-02") == []
