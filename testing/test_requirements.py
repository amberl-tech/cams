"""
CAMS - Requirements-based automated test suite (service / database layer)

Runs against ONE build of CAMS, selected with the environment variable
CAMS_APP_DIR (e.g. "CAMS-Test" or "cams 3").  The build is copied to a
temporary directory first so the real cams.db is never modified, and every
test starts from a brand-new database (the same state as a fresh install).

Each test is tagged with its Test Case ID (TC-...) and the requirement it
verifies.  A test PASSES when the application behaves as the requirement /
release notes say it should; a FAIL is a defect (or a missing feature).

Run:   python testing/run_all.py      (runs both builds and writes results)
or:    CAMS_APP_DIR="cams 3" python -m unittest testing/test_requirements.py -v
"""

import importlib
import inspect
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP_DIR = REPO / os.environ.get("CAMS_APP_DIR", "CAMS-Test")

# ---------------------------------------------------------------------------
# Load the build under test from an isolated temp copy
# ---------------------------------------------------------------------------
WORK = Path(tempfile.mkdtemp(prefix="cams_test_"))
shutil.copytree(APP_DIR, WORK / "app", ignore=shutil.ignore_patterns("__pycache__", "cams.db"))
os.chdir(WORK / "app")              # db.py uses a CWD-relative "cams.db"
sys.path.insert(0, str(WORK / "app"))
import db        # noqa: E402
import services  # noqa: E402


def fresh_db():
    """Delete the DB and rebuild it exactly as main.py does on first launch."""
    if db.DB_PATH.exists():
        db.DB_PATH.unlink()
    db.init_db()
    services.seed_default_admin()


def asset_columns():
    conn = sqlite3.connect(db.DB_PATH)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(Asset)")]
    conn.close()
    return cols


def accepts(func, param):
    return param in inspect.signature(func).parameters


def raw(sql, params=()):
    conn = sqlite3.connect(db.DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


class CamsTestCase(unittest.TestCase):
    def setUp(self):
        fresh_db()

    # -- helpers ------------------------------------------------------------
    def require_param(self, func, param):
        if not accepts(func, param):
            self.fail(f"NOT IMPLEMENTED: services.{func.__name__}() has no '{param}' parameter")

    def require_column(self, col):
        if col not in asset_columns():
            self.fail(f"NOT IMPLEMENTED: Asset table has no {col} column")

    def make_asset(self, asset_id="A-100", **extra):
        """Create an asset, passing only the keyword args this build supports."""
        base = dict(description="Laptop", brand="Dell", model="Latitude 5440",
                    serial="SN-001", purchase_date="2026-01-15", cost=1200.0,
                    site_name="Main", location_name="Room 101",
                    dept_name="IT", category_name="Computer",
                    acting_emp_id="admin")
        base.update(extra)
        kwargs = {k: v for k, v in base.items() if accepts(services.create_asset, k)}
        return services.create_asset(asset_id, **kwargs)

    def full_update(self, asset_id, **changes):
        """Simulate the Edit Asset dialog: resubmit every field, change some."""
        row = dict(services.get_asset(asset_id))
        args = dict(description=row.get("DESCRIPTION"), brand=row.get("BRAND"),
                    model=row.get("MODEL"), serial=row.get("SERIAL"),
                    purchase_date=row.get("PURCHASE_DATE"), cost=row.get("COST"),
                    funding_source=row.get("FUNDING_SOURCE"),
                    warranty_info=row.get("WARRANTY_INFO"),
                    site_name=row.get("SITE_NAME"), location_name=row.get("LOCATION_NAME"),
                    dept_name=row.get("DEPT_NAME"), category_name=row.get("CATEGORY_NAME"),
                    quantity=row.get("QUANTITY"), image_path=row.get("IMAGE_PATH"),
                    available=bool(row.get("AVAILABLE")), acting_emp_id="admin")
        args.update(changes)
        args = {k: v for k, v in args.items() if accepts(services.update_asset, k)}
        services.update_asset(asset_id, **args)
        return dict(services.get_asset(asset_id))


# ===========================================================================
# R1 - Funding source
# ===========================================================================
class R1_FundingSource(CamsTestCase):
    def test_TC_R1_01_funding_source_saved_on_create(self):
        """TC-R1-01 [R1] Funding source entered on Add Asset is stored."""
        self.require_param(services.create_asset, "funding_source")
        self.make_asset(funding_source="Perkins Grant")
        self.assertEqual(services.get_asset("A-100")["FUNDING_SOURCE"], "Perkins Grant")

    def test_TC_R1_02_funding_source_editable(self):
        """TC-R1-02 [R1] Funding source can be changed with Edit Asset."""
        self.require_param(services.update_asset, "funding_source")
        self.make_asset(funding_source="Perkins Grant")
        row = self.full_update("A-100", funding_source="State Budget")
        self.assertEqual(row["FUNDING_SOURCE"], "State Budget")

    def test_TC_R1_03_inventory_search_finds_funding_source(self):
        """TC-R1-03 [R1] Inventory search box finds assets by funding source."""
        self.require_column("FUNDING_SOURCE")
        self.make_asset(funding_source="Perkins Grant")
        ids = [r["ASSET_ID"] for r in services.get_assets("Perkins")]
        self.assertIn("A-100", ids, "Searching 'Perkins' on Inventory screen returns nothing")

    def test_TC_R1_04_inventory_report_shows_funding_source(self):
        """TC-R1-04 [R1] Inventory Report includes the funding source column."""
        self.require_column("FUNDING_SOURCE")
        self.make_asset(funding_source="Perkins Grant")
        row = services.get_inventory_report()[0]
        self.assertIn("FUNDING_SOURCE", row.keys(), "Report rows do not contain FUNDING_SOURCE")


# ===========================================================================
# R2 - Pictures
# ===========================================================================
class R2_Pictures(CamsTestCase):
    def test_TC_R2_01_image_saved_on_create(self):
        """TC-R2-01 [R2] Image path chosen on Add Asset is stored."""
        self.make_asset(image_path="/photos/laptop.png")
        self.assertEqual(services.get_asset("A-100")["IMAGE_PATH"], "/photos/laptop.png")

    def test_TC_R2_02_image_survives_edit(self):
        """TC-R2-02 [R2] Editing an asset (no image change) keeps its image."""
        self.make_asset(image_path="/photos/laptop.png", asset_quantity=4)
        row = self.full_update("A-100", description="Laptop (edited)")
        self.assertEqual(row["IMAGE_PATH"], "/photos/laptop.png",
                         f"IMAGE_PATH became {row['IMAGE_PATH']!r} after an edit")

    def test_TC_R2_03_image_path_validated(self):
        """TC-R2-03 [R2] A non-existent / non-image path is rejected."""
        with self.assertRaises(Exception, msg="create_asset accepted image_path='not-a-file.txt'"):
            self.make_asset(image_path="not-a-file.txt")

    def test_TC_R2_04_image_copied_into_app(self):
        """TC-R2-04 [R2] Picture is stored with CAMS, not just linked to its original location."""
        src = WORK / "pic.png"
        from PIL import Image
        Image.new("RGB", (10, 10), "red").save(src)
        self.make_asset(image_path=str(src))
        src.unlink()  # user moves/deletes the original photo
        stored = services.get_asset("A-100")["IMAGE_PATH"]
        self.assertTrue(Path(stored).exists(),
                        "Image is only a link to the original file; once the original is moved the picture is lost")


# ===========================================================================
# R3 - Location change
# ===========================================================================
class R3_LocationChange(CamsTestCase):
    def test_TC_R3_01_location_can_be_changed(self):
        """TC-R3-01 [R3] Location can be changed with Edit Asset."""
        self.make_asset()
        row = self.full_update("A-100", location_name="Room 202")
        self.assertEqual(row["LOCATION_NAME"], "Room 202")

    def test_TC_R3_02_location_change_logged(self):
        """TC-R3-02 [R3] A location change writes a LOCATION_CHANGE audit entry (old -> new)."""
        self.make_asset()
        self.full_update("A-100", location_name="Room 202")
        logs = raw("SELECT * FROM AuditLog WHERE ASSET_ID='A-100' AND ACTION='LOCATION_CHANGE'")
        self.assertTrue(logs, "No LOCATION_CHANGE entry in the audit log")
        self.assertIn("Room 101", logs[0]["DETAILS"])
        self.assertIn("Room 202", logs[0]["DETAILS"])

    def test_TC_R3_03_location_change_keeps_other_fields(self):
        """TC-R3-03 [R3] Changing only the location leaves quantity/image untouched."""
        self.make_asset(asset_quantity=5, image_path="/photos/x.png")
        before = dict(services.get_asset("A-100"))
        after = self.full_update("A-100", location_name="Room 202")
        for col in ("QUANTITY", "IMAGE_PATH", "FUNDING_SOURCE", "WARRANTY_INFO", "SERIAL"):
            if col in before:
                self.assertEqual(after[col], before[col], f"{col} changed from {before[col]!r} to {after[col]!r}")


# ===========================================================================
# R4 - No asset tag => no maintenance record
# ===========================================================================
class R4_MaintenanceRequiresTag(CamsTestCase):
    def test_TC_R4_01_maintenance_blank_tag_rejected(self):
        """TC-R4-01 [R4] Maintenance with a blank asset tag is rejected."""
        with self.assertRaises(ValueError):
            services.add_maintenance_entry("", "admin", "Replaced battery")

    def test_TC_R4_02_maintenance_unknown_tag_rejected(self):
        """TC-R4-02 [R4] Maintenance for a tag that is not in inventory is rejected."""
        with self.assertRaises(ValueError):
            services.add_maintenance_entry("NO-SUCH-TAG", "admin", "Replaced battery")

    def test_TC_R4_03_asset_without_tag_cannot_be_created(self):
        """TC-R4-03 [R4] An asset with a NULL/blank tag cannot be created (DB allows NULL PK)."""
        created = []
        for bad in (None, "", "   "):
            try:
                self.make_asset(asset_id=bad, serial=f"S{len(created)}")
                created.append(repr(bad))
            except Exception:
                pass
        self.assertFalse(created, f"Assets created with tag(s): {', '.join(created)}")

    def test_TC_R4_04_whitespace_tag_maintenance_rejected(self):
        """TC-R4-04 [R4] Maintenance cannot be logged against a whitespace-only tag."""
        try:
            self.make_asset(asset_id="   ")
        except Exception:
            self.skipTest("blank tag already rejected at creation")
        with self.assertRaises(ValueError, msg="Maintenance logged against tag '   '"):
            services.add_maintenance_entry("   ", "admin", "note")

    def test_TC_R4_05_maintenance_history_survives_asset_delete(self):
        """TC-R4-05 [R4] Deleting an asset leaves no maintenance records without a tag/asset."""
        self.make_asset()
        services.add_maintenance_entry("A-100", "admin", "Replaced battery")
        services.delete_asset("A-100", acting_emp_id="admin")
        orphans = [r for r in services.get_maintenance_log() if r["ASSET_DESCRIPTION"] is None]
        self.assertFalse(orphans, "Maintenance record now points to an asset that no longer exists")


# ===========================================================================
# R5 - Warranty
# ===========================================================================
class R5_Warranty(CamsTestCase):
    def test_TC_R5_01_warranty_saved(self):
        """TC-R5-01 [R5] Warranty information entered on Add Asset is stored."""
        self.require_param(services.create_asset, "warranty_info")
        self.make_asset(warranty_info="Dell ProSupport to 2029-01-15")
        self.assertEqual(services.get_asset("A-100")["WARRANTY_INFO"], "Dell ProSupport to 2029-01-15")

    def test_TC_R5_02_warranty_structured_fields(self):
        """TC-R5-02 [R5] Warranty has Provider / Start / End / Contact / Notes (per release notes)."""
        cols = asset_columns()
        wanted = ["WARRANTY_PROVIDER", "WARRANTY_START", "WARRANTY_END", "WARRANTY_CONTACT", "WARRANTY_NOTES"]
        missing = [c for c in wanted if c not in cols]
        self.assertFalse(missing, f"Missing warranty fields: {missing}")

    def test_TC_R5_03_warranty_editable(self):
        """TC-R5-03 [R5] Warranty info can be updated."""
        self.require_param(services.update_asset, "warranty_info")
        self.make_asset(warranty_info="1 yr")
        row = self.full_update("A-100", warranty_info="3 yr extended")
        self.assertEqual(row["WARRANTY_INFO"], "3 yr extended")

    def test_TC_R5_04_warranty_in_report(self):
        """TC-R5-04 [R5] Inventory Report shows warranty info."""
        self.require_column("WARRANTY_INFO")
        self.make_asset(warranty_info="1 yr")
        self.assertIn("WARRANTY_INFO", services.get_inventory_report()[0].keys())


# ===========================================================================
# R6 - Audit the record before adding to inventory
# ===========================================================================
class R6_AuditBeforeAdd(CamsTestCase):
    def test_TC_R6_01_new_asset_pending(self):
        """TC-R6-01 [R6] A new asset starts in 'Pending' (not yet audited) status."""
        self.require_column("STATUS")
        self.make_asset()
        self.assertEqual(services.get_asset("A-100")["STATUS"], "Pending")

    def test_TC_R6_02_admin_can_approve(self):
        """TC-R6-02 [R6] An admin can approve a pending asset, and it is logged."""
        if not hasattr(services, "update_asset_status"):
            self.fail("NOT IMPLEMENTED: no approval function in services.py")
        self.make_asset()
        services.update_asset_status("A-100", "Approved", acting_emp_id="admin")
        self.assertEqual(services.get_asset("A-100")["STATUS"], "Approved")
        self.assertTrue(raw("SELECT 1 FROM AuditLog WHERE ACTION='UPDATE_ASSET_STATUS'"))

    def test_TC_R6_03_standard_user_cannot_approve(self):
        """TC-R6-03 [R6] A standard user cannot approve an asset (enforced in service layer)."""
        if not hasattr(services, "update_asset_status"):
            self.fail("NOT IMPLEMENTED: no approval function in services.py")
        services.create_employee("jdoe", "Jane", "Doe", role="standard", password="pw")
        self.make_asset()
        with self.assertRaises(Exception, msg="Standard user 'jdoe' approved the asset"):
            services.update_asset_status("A-100", "Approved", acting_emp_id="jdoe")

    def test_TC_R6_04_pending_asset_cannot_be_checked_out(self):
        """TC-R6-04 [R6] An unaudited (Pending) asset cannot be checked out."""
        self.require_column("STATUS")
        self.make_asset()
        services.create_or_update_customer("s@x.edu", "Sam", "Lee")
        with self.assertRaises(ValueError, msg="Pending asset was checked out"):
            services.checkout_asset("A-100", "s@x.edu", "admin")

    def test_TC_R6_05_duplicate_serial_detected(self):
        """TC-R6-05 [R6] Adding a second asset with the same serial number is flagged."""
        self.make_asset("A-100", serial="SN-001")
        with self.assertRaises(Exception, msg="Duplicate serial SN-001 accepted silently"):
            self.make_asset("A-101", serial="sn-001")

    def test_TC_R6_06_duplicate_asset_id_rejected(self):
        """TC-R6-06 [R6] A duplicate Asset ID is rejected."""
        self.make_asset("A-100")
        with self.assertRaises(sqlite3.IntegrityError):
            self.make_asset("A-100", serial="SN-999")

    def test_TC_R6_07_invalid_values_rejected(self):
        """TC-R6-07 [R6] Audit catches bad data: negative cost, invalid purchase date."""
        accepted = []
        for i, (field, val) in enumerate([("cost", -50.0), ("purchase_date", "13/45/20xx")]):
            try:
                self.make_asset(f"B-{i}", serial=f"X{i}", **{field: val})
                accepted.append(f"{field}={val!r}")
            except Exception:
                pass
        self.assertFalse(accepted, "Accepted invalid data: " + ", ".join(accepted))

    def test_TC_R6_08_add_asset_is_audit_logged(self):
        """TC-R6-08 [R6] Adding an asset writes an ADD_ASSET audit entry."""
        self.make_asset()
        self.assertTrue(raw("SELECT 1 FROM AuditLog WHERE ACTION='ADD_ASSET' AND ASSET_ID='A-100'"))


# ===========================================================================
# R7 - Quantity
# ===========================================================================
class R7_Quantity(CamsTestCase):
    def setUp(self):
        super().setUp()
        services.create_or_update_customer("s@x.edu", "Sam", "Lee")

    def approve(self, aid):
        if hasattr(services, "update_asset_status"):
            services.update_asset_status(aid, "Approved")

    def test_TC_R7_01_quantity_saved(self):
        """TC-R7-01 [R7] Quantity entered on Add Asset is stored."""
        self.require_param(services.create_asset, "asset_quantity")
        self.make_asset(asset_quantity=10)
        self.assertEqual(services.get_asset("A-100")["QUANTITY"], 10)

    def test_TC_R7_02_invalid_quantity_rejected(self):
        """TC-R7-02 [R7] Quantity must be a whole number >= 1 (release notes)."""
        self.require_param(services.create_asset, "asset_quantity")
        accepted = []
        for i, q in enumerate([0, -5, 2.5, "ten"]):
            try:
                self.make_asset(f"Q-{i}", serial=f"Q{i}", asset_quantity=q)
                accepted.append(repr(q))
            except Exception:
                pass
        self.assertFalse(accepted, "Accepted quantities: " + ", ".join(accepted))

    def test_TC_R7_03_quantity_survives_edit(self):
        """TC-R7-03 [R7] Editing an asset keeps its quantity."""
        self.require_param(services.update_asset, "quantity")
        self.make_asset(asset_quantity=10, image_path="/photos/x.png")
        row = self.full_update("A-100", description="edited")
        self.assertEqual(row["QUANTITY"], 10, f"QUANTITY became {row['QUANTITY']!r} after an edit")

    def test_TC_R7_04_quantity_editable(self):
        """TC-R7-04 [R7] Quantity can be changed with Edit Asset."""
        self.require_param(services.update_asset, "quantity")
        self.make_asset(asset_quantity=10)
        row = self.full_update("A-100", quantity=12)
        self.assertEqual(row["QUANTITY"], 12, f"QUANTITY is {row['QUANTITY']!r} (IMAGE_PATH={row['IMAGE_PATH']!r})")

    def test_TC_R7_05_checkout_checkin_adjusts_quantity(self):
        """TC-R7-05 [R7] Check-out decrements and check-in increments quantity."""
        self.require_param(services.create_asset, "asset_quantity")
        self.make_asset(asset_quantity=2)
        self.approve("A-100")
        services.checkout_asset("A-100", "s@x.edu", "admin")
        self.assertEqual(services.get_asset("A-100")["QUANTITY"], 1)
        self.assertEqual(services.get_asset("A-100")["AVAILABLE"], 1)
        services.checkout_asset("A-100", "s@x.edu", "admin")
        self.assertEqual(services.get_asset("A-100")["QUANTITY"], 0)
        self.assertEqual(services.get_asset("A-100")["AVAILABLE"], 0)
        tx = services.get_active_checkouts()[0]["TRANSACTION_NO"]
        services.checkin_transaction(tx, acting_emp_id="admin")
        self.assertEqual(services.get_asset("A-100")["QUANTITY"], 1)
        self.assertEqual(services.get_asset("A-100")["AVAILABLE"], 1)

    def test_TC_R7_06_quantity_never_negative(self):
        """TC-R7-06 [R7] An item with quantity 0 cannot be checked out (no negative stock)."""
        self.require_param(services.create_asset, "asset_quantity")
        # Add Asset dialog defaults Quantity to 0 and Available to checked
        self.make_asset(asset_quantity=0, available=True)
        self.approve("A-100")
        try:
            services.checkout_asset("A-100", "s@x.edu", "admin")
        except ValueError:
            return
        self.fail(f"Checked out an item with quantity 0; QUANTITY is now {services.get_asset('A-100')['QUANTITY']}")

    def test_TC_R7_07_quantity_cannot_exceed_on_checkin(self):
        """TC-R7-07 [R7] After a full check-out/check-in cycle quantity returns to the original."""
        self.require_param(services.create_asset, "asset_quantity")
        self.make_asset(asset_quantity=3)
        self.approve("A-100")
        services.checkout_asset("A-100", "s@x.edu", "admin")
        tx = services.get_active_checkouts()[0]["TRANSACTION_NO"]
        self.full_update("A-100", description="edited while out")  # routine edit while checked out
        services.checkin_transaction(tx, acting_emp_id="admin")
        self.assertEqual(services.get_asset("A-100")["QUANTITY"], 3)


# ===========================================================================
# General / regression tests (existing functionality)
# ===========================================================================
class G_General(CamsTestCase):
    def test_TC_G_01_default_admin_login(self):
        """TC-G-01 Default admin/pswd can log in."""
        self.assertIsNotNone(services.authenticate_user("admin", "pswd"))

    def test_TC_G_02_wrong_password_rejected(self):
        """TC-G-02 Wrong password is rejected."""
        self.assertIsNone(services.authenticate_user("admin", "wrong"))

    def test_TC_G_03_password_reset_requires_authorization(self):
        """TC-G-03 'Forgot Password' should not let anyone take over the admin account."""
        ok = services.reset_password("admin", "admin@example.com", "hacked")
        self.assertFalse(ok, "Anyone can reset the admin password using the default e-mail shown in README")

    def test_TC_G_04_passwords_not_plaintext(self):
        """TC-G-04 Passwords are not stored in plain text."""
        self.assertNotEqual(raw("SELECT PASSWORD FROM User WHERE EMP_ID='admin'")[0][0], "pswd")

    def test_TC_G_05_cannot_delete_last_admin(self):
        """TC-G-05 The last admin account cannot be deleted (would lock everyone out)."""
        try:
            services.delete_employee("admin", acting_emp_id="admin")
        except Exception:
            return
        self.assertTrue(raw("SELECT 1 FROM User WHERE ROLE='admin'"), "Last admin deleted - nobody can manage users")

    def test_TC_G_06_cannot_delete_checked_out_asset(self):
        """TC-G-06 An asset that is checked out cannot be deleted."""
        self.make_asset()
        if hasattr(services, "update_asset_status"):
            services.update_asset_status("A-100", "Approved")
        services.create_or_update_customer("s@x.edu", "Sam", "Lee")
        services.checkout_asset("A-100", "s@x.edu", "admin")
        try:
            services.delete_asset("A-100", acting_emp_id="admin")
        except Exception:
            return
        self.fail("Checked-out asset deleted; its checkout vanished from Active Checkouts: "
                  f"{len(services.get_active_checkouts())} active")

    def test_TC_G_07_due_date_validated(self):
        """TC-G-07 Check-out rejects an invalid or past due date."""
        self.make_asset("A-1", serial="1"); self.make_asset("A-2", serial="2")
        for a in ("A-1", "A-2"):
            if hasattr(services, "update_asset_status"):
                services.update_asset_status(a, "Approved")
        services.create_or_update_customer("s@x.edu", "Sam", "Lee")
        accepted = []
        for a, due in (("A-1", "2001-01-01"), ("A-2", "next tuesday")):
            try:
                services.checkout_asset(a, "s@x.edu", "admin", due_date=due)
                accepted.append(due)
            except ValueError:
                pass
        self.assertFalse(accepted, f"Accepted due dates: {accepted}")

    def test_TC_G_08_report_date_filter(self):
        """TC-G-08 Inventory report date filter finds an asset whose date was typed MM-DD-YYYY."""
        self.make_asset(purchase_date="01-15-2026")  # format used in the shipped sample data
        rows = services.get_inventory_report(start_date="2026-01-01", end_date="2026-12-31")
        self.assertTrue(rows, "Asset purchased 01-15-2026 missing from a 2026 date-range report")

    def test_TC_G_09_customer_email_validated(self):
        """TC-G-09 Check-out rejects an invalid customer e-mail."""
        services.create_or_update_customer("not-an-email", "X", "Y")
        self.assertFalse(services.get_customers("not-an-email"), "Customer saved with e-mail 'not-an-email'")

    def test_TC_G_10_db_location_independent_of_cwd(self):
        """TC-G-10 Database location does not depend on the folder CAMS is launched from."""
        self.assertTrue(Path(db.DB_PATH).is_absolute(),
                        "DB_PATH is 'cams.db' relative to the current folder; launching from another "
                        "folder silently creates a new, empty database")

    def test_TC_G_11_reservation_fulfilled_on_checkout(self):
        """TC-G-11 Reservations are fulfilled/cleared when the reserved person checks out the asset."""
        self.make_asset()
        if hasattr(services, "update_asset_status"):
            services.update_asset_status("A-100", "Approved")
        services.create_reservation("A-100", "admin", "Sam Lee", "2026-02-01")
        services.create_or_update_customer("s@x.edu", "Sam", "Lee")
        services.checkout_asset("A-100", "s@x.edu", "admin")
        tx = services.get_active_checkouts()[0]["TRANSACTION_NO"]
        services.checkin_transaction(tx, acting_emp_id="admin")
        services.checkout_asset("A-100", "s@x.edu", "admin")
        self.assertFalse(services.get_active_reservations_for_asset("A-100"),
                         "Reservation stays ACTIVE forever - no code ever sets FULFILLED/CANCELLED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
