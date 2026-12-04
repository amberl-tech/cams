# CAMS – Test Report

**System under test:** CAMS – Calhoun Asset Management System (Python / CustomTkinter / SQLite)
**Test date:** 2026-12-04
**Test type:** Requirements-based functional testing (black-box GUI + white-box service/database), negative testing, regression testing, basic security testing
**Detailed per-test results:** [`TEST_RESULTS.md`](TEST_RESULTS.md) · **Screenshots:** [`screenshots/`](screenshots/) · **How to re-run:** [`README.md`](README.md)

---

## 1. Builds tested

Two different builds were found, and both were tested with the **same** test suite:

| Build | Where | What it is |
|---|---|---|
| **CAMS-Test** | `CAMS-Test/` (from the `CAMS-Test.zip` provided) | The **baseline** build. Its `db.py` / `services.py` / `inventory_view.py` / `app.py` have **no** funding source, warranty, quantity or approval code, and its `cams.db` is empty except for the default admin. |
| **cams 3** | `cams 3/` (already in the repo) | The **updated** build described in `update_README.docx`. It adds Funding Source, Warranty Info, Quantity and an admin "Approve Asset" step. |

> ⚠️ **Finding DEF-00 (configuration management):** the zip that was supplied as the "test system" is **not** the build that implements the new requirements. `main.py`, `README.txt`, `requirements.txt`, `checkout_view.py`, `login_view.py`, `reports_view.py` and `users_view.py` are identical in both builds. `db.py`, `services.py`, `UI/app.py` and `UI/inventory_view.py` differ: the zip contains the older versions. Anyone who tests only the zip will find **none** of requirements R1, R5, R6 and R7 implemented.

## 2. Test environment

| Item | Value |
|---|---|
| OS | Linux (Ubuntu 24.04) with a virtual X display (Xvfb 1400×900) |
| Python | 3.12.3 (README requires 3.10+) |
| Tk / CustomTkinter / Pillow | Tk 8.6 / CustomTkinter **5.2.2** (version named in README) / Pillow 13.0 |
| Launch method | The real `CAMSApp` window was created exactly as `main.py` creates it. The GUI driver typed into the real form fields and pressed the real buttons. |
| Data | Each run starts from a **fresh** database (the "clean start" state in the README), in a temporary copy of the build. The `cams.db` files shipped in the repo were never modified. |

## 3. Results summary

| Suite | CAMS-Test (zip build) | cams 3 (repo build) |
|---|---|---|
| Service / database test cases (46) | 10 pass / **36 fail** | 16 pass / **30 fail** |
| GUI end-to-end test cases (23) | 4 pass / **19 fail** | 5 pass / **18 fail** |

**Defects logged:** 27 unique defects (DEF-01 … DEF-27): **3 Critical, 6 High, 11 Medium, 7 Low**. Most of them affect both builds.

### Requirements traceability

| # | Requirement (customer) | Test cases | CAMS-Test (zip) | cams 3 (repo) |
|---|---|---|---|---|
| R1 | Identify a funding source | TC-R1-01…04, GUI-03/04/17 | ❌ **Not implemented** | ⚠️ **Partial**: stored and editable, but not searchable or reportable (DEF-11) |
| R2 | Customer can add pictures easily | TC-R2-01…04, GUI-11/13/23 | ⚠️ Partial: picture can be attached; preview crashes (DEF-07) | ❌ **Fails**: an edit destroys the picture link (DEF-01), preview crashes (DEF-07), no Change/Remove controls (DEF-12) |
| R3 | Location change possibility | TC-R3-01…03, GUI-12 | ⚠️ Partial: location editable; change not tracked (DEF-04); edit blocked by DEF-07 | ❌ **Fails**: location editable, but no LOCATION_CHANGE history (DEF-04), and the edit corrupts quantity/picture (DEF-01) |
| R4 | No asset tag → no maintenance record | TC-R4-01…05, GUI-06/14 | ⚠️ Partial (DEF-13) | ⚠️ **Partial**: blank and unknown tags are rejected; NULL/whitespace tags are accepted by the service layer, and deleting an asset orphans its records (DEF-13) |
| R5 | Track warranty information | TC-R5-01…04, GUI-03/17 | ❌ **Not implemented** | ⚠️ **Partial**: one free-text box only; no dates, so no expiry tracking; not in reports (DEF-10, DEF-11) |
| R6 | Audit the record before adding to inventory | TC-R6-01…08, GUI-05…09/15/19/20 | ❌ **Not implemented** | ❌ **Fails**: a Pending item can still be checked out (DEF-03); no duplicate check (DEF-05); no data validation (DEF-09, DEF-18) |
| R7 | Track the quantity of each item | TC-R7-01…07, GUI-03/09/10/16 | ❌ **Not implemented** | ❌ **Fails**: an edit corrupts quantity (DEF-01); stock goes negative (DEF-06); the input box throws errors (DEF-08) |

**Bottom line:** no requirement passes completely on either build. The repo build ("cams 3") gets furthest. However, it contains a **critical data-corruption regression (DEF-01)**: every Edit Asset save swaps Quantity and Image Path. This is a release blocker. The shipped `cams 3/cams.db` already shows the corruption: assets `test` and `test3` have `IMAGE_PATH = '3'` and `'4'`.

---

## 4. Defect log

Severity: **Critical** = data loss, security breach or release blocker · **High** = requirement not met / wrong results · **Medium** = partial or usability problem · **Low** = cosmetic or maintainability.
Line numbers refer to the `cams 3` build unless stated.

### DEF-01 · Critical · Edit Asset swaps Quantity and Image Path (cams 3 only – regression)
- **Requirement:** R2, R3, R7
- **Steps:** Add an asset with Quantity = 3. Select it > Edit Asset > browse to a picture > Save Changes.
- **Expected:** Quantity stays 3 and the picture is saved.
- **Actual:** `QUANTITY` becomes the picture's file path and `IMAGE_PATH` becomes `'3'`. The preview shows *"Could not load image"*. Saving again swaps them back; editing Quantity to 12 stores `QUANTITY = NULL, IMAGE_PATH = '12'`. **Every** edit, including a location change, corrupts the record.
- **Root cause:** `services.py:602-609`. The SQL sets `IMAGE_PATH = ?, QUANTITY = ?`, but the parameter tuple passes `quantity, image_path` in the opposite order.
- **Evidence:** TC-R2-02, TC-R3-03, TC-R7-03, TC-R7-04, GUI-11 ([screenshot](screenshots/cams_3/GUI-11a_after_adding_picture.png)); existing rows in the shipped `cams 3/cams.db`.

### DEF-02 · Critical · Supplied CAMS-Test zip does not contain the requirement features
- See DEF-00 above. R1, R5, R6 and R7 have no code in the zip build. Evidence: every "NOT IMPLEMENTED" failure in [`TEST_RESULTS.md`](TEST_RESULTS.md), and GUI-03 ([screenshot](screenshots/CAMS-Test/GUI-03_add_asset_dialog.png)).

### DEF-03 · High · Asset still "Pending" audit can be checked out (cams 3)
- **Requirement:** R6
- **Steps:** Add an asset (status Pending). Go to Check In / Out and check it out.
- **Expected:** Refused until an admin approves it.
- **Actual:** *"Checked out successfully."* The Available Assets list includes Pending items. The approval step has no effect on use.
- **Root cause:** `services.checkout_asset()` and `CheckoutView.refresh_available_assets()` only check `AVAILABLE` and ignore `STATUS`.
- **Evidence:** TC-R6-04, GUI-15 ([screenshot](screenshots/cams_3/GUI-15_pending_asset_checked_out.png)).

### DEF-04 · High · Location changes are not tracked (both builds)
- **Requirement:** R3
- **Expected (per release notes):** a `LOCATION_CHANGE` audit entry with the previous and new location.
- **Actual:** only a generic `UPDATE_ASSET` entry whose details contain the description. There is no record of where the item was before. No code anywhere writes `LOCATION_CHANGE`.
- **Evidence:** TC-R3-02, GUI-12.

### DEF-05 · High · No pre-insert duplicate audit (both builds)
- **Requirement:** R6
- **Expected (per release notes):** a warning when the serial number matches (case-insensitive) or Brand + Model match, with a choice to proceed.
- **Actual:** GUI-101 with serial `eps-1` (same as GUI-100's `EPS-1`) was saved silently. No duplicate-check code exists.
- **Evidence:** TC-R6-05, GUI-08.

### DEF-06 · High · Quantity accepts 0 and negatives, and stock goes negative (cams 3)
- **Requirement:** R7
- **Steps / actual:**
  1. The Add Asset dialog pre-fills **Quantity = 0** with **Available** ticked ([screenshot](screenshots/cams_3/GUI-03_add_asset_dialog.png)). A user who skips the field creates an "available" item with 0 in stock (GUI-10).
  2. Checking out that item succeeds and sets **QUANTITY = -1** (GUI-16, TC-R7-06).
  3. Quantity −4, 0, 2.5 and "ten" are accepted by the service layer; −4 is accepted through the GUI (TC-R7-02, GUI-09).
  4. In Edit Asset, entering 0 is silently turned into "not tracked" (`inventory_view.py:743`).
  5. `checkin_transaction()` always sets `AVAILABLE = 1`, even if an admin had marked the item unavailable (`services.py:926`).
- **Expected (per release notes):** "whole numbers ≥ 1"; you cannot check out more items than are in stock.

### DEF-07 · High · After a picture is previewed, Clear/Search/Save raise `TclError: image "pyimage2" doesn't exist` (both builds)
- **Requirement:** R2
- **Steps:** Select an asset with a picture (the thumbnail shows). Click **Clear**, or select it again and click **Search**, or save an edit.
- **Actual:** a Tk exception every time. On the zip build this **blocked** GUI-12 (location edit) and GUI-14 (maintenance) part-way through. The release notes say this was fixed ("prevent Tkinter/CustomTkinter image reference errors"), but it reproduces on both builds.
- **Root cause:** `inventory_view.py:273` and `:344` call `CTkLabel.configure(image=None)` after a `CTkImage` was shown. CustomTkinter 5.2.2 keeps the old Tk image name.
- **Evidence:** GUI-23 ([before](screenshots/cams_3/GUI-23a_picture_preview.png)), and the blocked GUI-12/14 on CAMS-Test.

### DEF-08 · Medium · Quantity box throws errors while typing (cams 3)
- **Steps:** In Add/Edit Asset, delete the "0" in Quantity to type a new number.
- **Actual:** each keystroke that leaves the box empty or non-numeric raises `TclError: expected integer but got ""` inside CustomTkinter (traceback on the console). Non-numeric input is silently saved as "no quantity".
- **Root cause:** a `ctk.IntVar` is bound to a text entry (`inventory_view.py:456`, `:644`).

### DEF-09 · Medium · Validation errors are printed to the console, not shown to the user (both builds)
- **Steps:** Save Add Asset with (a) a blank Asset ID, (b) an existing Asset ID, (c) Cost = "abc".
- **Actual:** the dialog just stays open with no message. The only feedback is `print()` to a console the user normally cannot see (`Asset ID is required.`, `Error creating asset: UNIQUE constraint failed…`, `Cost must be a number.`). The release notes claim "user-facing error handling for duplicate Asset IDs". The same applies to Add/Update/Delete Employee (`users_view.py`).
- **Evidence:** GUI-06, GUI-07, GUI-09.

### DEF-10 · Medium · Warranty is a single free-text field (cams 3)
- **Requirement:** R5
- **Expected (per release notes):** Provider, Start Date, End Date, Contact, Notes.
- **Actual:** one `WARRANTY_INFO` text column (`db.py:141`). Without an end date, nobody can find warranties that are expiring or expired, which is the point of tracking them.
- **Evidence:** TC-R5-02.

### DEF-11 · Medium · New fields missing from search and reports (cams 3)
- **Requirement:** R1, R5, R7
- Inventory search does not search Funding Source (TC-R1-03).
- The Inventory Report has no Funding Source, Warranty or Quantity columns, and the "Filter by" list lacks them, even though `get_inventory_report()` maps them (GUI-17, TC-R1-04, TC-R5-04). So the CSV export also leaves them out.

### DEF-12 · Medium · Pictures are not "easy": no Change/Remove controls, no validation, only a link (both builds)
- **Requirement:** R2
- The Change Image / Remove Image buttons promised in the release notes do not exist (GUI-13).
- Any text is accepted as an image path (for example `not-a-file.txt`) (TC-R2-03).
- Only the external path is stored. If the original photo is moved, or the app moves to another PC, every picture is lost (TC-R2-04).

### DEF-13 · Medium · Assets can exist without a tag; maintenance records can be orphaned (both builds)
- **Requirement:** R4
- `create_asset()` accepts `None`, `""` and `"   "` as the Asset ID. SQLite allows NULL in a non-INTEGER primary key (`db.py:133`). A maintenance record can then be written against the whitespace tag (TC-R4-03, TC-R4-04).
- Deleting an asset keeps its maintenance records, which now point to nothing (TC-R4-05). Foreign keys are never enabled (`PRAGMA foreign_keys` is off).
- *Passes:* a blank or unknown tag is rejected (TC-R4-01/02), and the button is disabled with no selection (GUI-14).

### DEF-14 · Medium · Approval rules only enforced by hiding a button (cams 3)
- **Requirement:** R6
- `update_asset_status()` does not check the role. A standard user can approve through the service layer (TC-R6-03).
- The approval review dialog omits **Quantity** (and the picture), so the admin cannot fully audit the record (GUI-20).
- Editing an Approved asset does not send it back for re-audit (observation).

### DEF-15 · Critical · Anyone can take over the admin account via "Forgot Password" (both builds)
- **Steps:** Fail login 5 times (locked out). Click Forgot Password, enter `admin` / `admin@example.com` (both published in README / seeded by the code) and a new password.
- **Actual:** *"Password reset successfully."* The attacker now owns the admin account. The lock-out does nothing, and the reset needs no proof of identity.
- **Evidence:** GUI-21 ([screenshot](screenshots/cams_3/GUI-21b_reset_admin_password.png)), TC-G-03.
- Related (Low, accepted for a class project per the code comment): passwords are stored in plain text (TC-G-04).

### DEF-16 · High · Admin can delete their own (only) admin account, with no confirmation (both builds)
- **Steps:** Users > select `admin` > Delete.
- **Actual:** deleted immediately, with no "Are you sure?". No admin is left, so nobody can manage users again.
- **Evidence:** GUI-22, TC-G-05.

### DEF-17 · Medium · A checked-out asset can be deleted (both builds)
- The deletion succeeds, and the open checkout silently disappears from *Active Checkouts*, because that list uses an inner JOIN on Asset (TC-G-06). The item is effectively lost.

### DEF-18 · Medium · Dates are not validated (both builds)
- Purchase Date accepts anything (`13/45/20xx`; the shipped data contains `01-01-01` and `01-15-2026`) (TC-R6-07). Assets entered as MM-DD-YYYY then **disappear** from date-range Inventory Reports, because SQLite `date()` returns NULL (TC-G-08).
- The check-out Due Date accepts past dates and text such as "next tuesday" (TC-G-07, GUI-15). The shipped DB has a checkout made 2026-04-19 that was due 2026-02-01.
- Negative cost is accepted (TC-R6-07).

### DEF-19 · Medium · Standard users can delete assets (both builds)
- **Requirement:** R6
- Approval is admin-only, but Delete Asset is visible to and usable by standard users (GUI-19). A non-admin can remove audited inventory.

### DEF-20 · Medium · Update release notes describe features that are not in the code
- `update_README.docx` lists: LOCATION_CHANGE logging, duplicate prevention, error pop-ups for duplicate IDs, Change/Remove Image buttons, structured warranty fields, quantity validation ≥ 1, and the image-reference fix. **None** of these are present (DEF-04, 05, 09, 12, 10, 06, 07).

### DEF-21 · Low · Inventory table cuts off columns and shows "None"
- The inventory table has 13 columns and no horizontal scrollbar. At the default window size (1000×600), and even at 1400 px, the **Warranty Info, Quantity and Available** columns are off-screen and unreachable ([screenshot](screenshots/cams_3/GUI-11a_after_adding_picture.png)). Empty fields display the literal text `None`.

### DEF-22 · Low · Database location depends on the current folder (both builds)
- `DB_PATH = Path("cams.db")` (`db.py:26`) is relative to the current working directory. Running `python "cams 3/main.py"` from another folder, or a shortcut with a different "Start in", silently creates a new empty database, so all inventory appears to be gone (TC-G-10).

### DEF-23 · Low · Debug output left in the product (cams 3)
- On every start, `init_db()` prints every asset's funding source (`db.py:243-248`) and "Added … column" messages. The approval flow prints `DEBUG:` lines (`inventory_view.py:794-896`). `init_db()` also runs twice, once at import (`db.py:276`) and once from `main.py`.

### DEF-24 · Low · Audit Log "Action" filter must match the code exactly
- Typing `checkout` returns 0 rows; only `CHECKOUT` works. A drop-down of the valid actions would fix it (GUI-18).

### DEF-25 · Low · Reservations are never fulfilled or cancelled (both builds)
- No code changes a reservation's status from ACTIVE. Old reservations show forever as the "Next" reservation (TC-G-11).

### DEF-26 · Low · Customer e-mail and phone are not validated (both builds)
- A customer with the e-mail `not-an-email` was saved (TC-G-09).

### DEF-27 · Low · `requirements.txt` is unpinned
- It lists `customtkinter` and `pillow` with no versions. Today `pip install -r requirements.txt` installs **CustomTkinter 6.0.0**, not the 5.2.2 the README says was tested. Pin `customtkinter==5.2.2` and `pillow>=10`.

---

## 5. What passed

- Launch, login screen, sidebar locked until login, default admin login, wrong-password rejection, lock-out after 5 failed attempts (GUI-01/02/21a, TC-G-01/02).
- cams 3 Add Asset saves all new fields correctly on **create**: Funding Source, Warranty, Quantity, Pending status (GUI-04, GUI-05, TC-R1-01/02, TC-R5-01/03, TC-R6-01/02, TC-R7-01).
- Check-out/check-in quantity arithmetic for a normal item (3 → 2 → … → 0 → unavailable → back) (TC-R7-05).
- Duplicate Asset ID is blocked by the database (TC-R6-06). ADD_ASSET, CHECKOUT, MAINTENANCE and UPDATE_ASSET are written to the audit log (TC-R6-08, GUI-18).
- Maintenance is refused for blank or unknown tags (TC-R4-01/02, GUI-14).
- Standard users cannot open Users or see Approve (GUI-19, partial). The admin approve flow changes the status and logs it (GUI-20, partial).
- **Regression note:** on the zip build, Edit Asset does *not* corrupt data (GUI-11 passes), which confirms DEF-01 was introduced by the update.

## 6. Recommended priority fixes

1. **DEF-01:** swap `quantity, image_path` in the `update_asset()` parameter tuple. This is a one-line fix. Then repair existing rows where `IMAGE_PATH` holds a number.
2. **DEF-15 / DEF-16:** require an admin to reset passwords (or a real e-mail token); block deleting the last admin; add confirmations.
3. **DEF-03 / DEF-14 / DEF-19:** only `Approved` assets can be checked out; check roles in `services.py`.
4. **DEF-06 / DEF-08:** use a `StringVar` for Quantity, validate an integer ≥ 1, default to 1, block check-out at 0.
5. **DEF-04 / DEF-05 / DEF-09 / DEF-12:** implement what the release notes promise, or correct the notes.
6. **DEF-07:** use `configure(image="")` / keep a blank `CTkImage` instead of `image=None`.
7. Confirm which build is the release candidate (DEF-00/02), and pin dependencies (DEF-27).

## 7. Test case catalogue

Every test case, with steps, expected result, actual result for both builds, and screenshots: **[TEST_RESULTS.md](TEST_RESULTS.md)**.

| Area | Test cases |
|---|---|
| R1 Funding source | TC-R1-01 create · TC-R1-02 edit · TC-R1-03 search · TC-R1-04 report · GUI-03, GUI-04, GUI-17 |
| R2 Pictures | TC-R2-01 save · TC-R2-02 survives edit · TC-R2-03 validation · TC-R2-04 stored with app · GUI-11, GUI-13, GUI-23 |
| R3 Location | TC-R3-01 change · TC-R3-02 change logged · TC-R3-03 other fields intact · GUI-12 |
| R4 Tag / maintenance | TC-R4-01 blank tag · TC-R4-02 unknown tag · TC-R4-03 untagged asset · TC-R4-04 whitespace tag · TC-R4-05 orphaned records · GUI-06, GUI-14 |
| R5 Warranty | TC-R5-01 save · TC-R5-02 structured fields · TC-R5-03 edit · TC-R5-04 report · GUI-03, GUI-17 |
| R6 Audit before add | TC-R6-01 pending · TC-R6-02 approve · TC-R6-03 role check · TC-R6-04 pending checkout · TC-R6-05 duplicate serial · TC-R6-06 duplicate ID · TC-R6-07 bad data · TC-R6-08 add logged · GUI-05…09, GUI-15, GUI-19, GUI-20 |
| R7 Quantity | TC-R7-01 save · TC-R7-02 validation · TC-R7-03 survives edit · TC-R7-04 edit · TC-R7-05 checkout/checkin · TC-R7-06 never negative · TC-R7-07 cycle with edit · GUI-03, GUI-09, GUI-10, GUI-16 |
| General / security | TC-G-01…11 · GUI-01, GUI-02, GUI-18, GUI-21, GUI-22 |
