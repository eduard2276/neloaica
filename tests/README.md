# Neloaica — Test Suite

This folder contains the automated test suite for the Neloaica desktop
application. As of the latest run there are **1574 tests (3 skipped), all passing**.

The suite is layered to mirror `src/`:

| Layer          | Tests against                       | Where           |
| -------------- | ----------------------------------- | --------------- |
| `unit/`        | pure-Python helpers (no DB, no Qt)  | `tests/unit/`     |
| `database/`    | SQLite model layer (in-memory DB)   | `tests/database/` |
| `services/`    | Excel template engine + backup      | `tests/services/` |
| `ui/`          | PySide6 widgets / pages / dialogs   | `tests/ui/`       |

The runtime stack is:
* `pytest 9.x`
* `pytest-qt 4.x` (only for parts that need a `QApplication`)
* `pytest-cov 7.x` (optional, for coverage reports)
* `openpyxl 3.x`, `PySide6 6.x`

---

## 1. Folder structure

```
tests/
├── README.md                       # this file
├── conftest.py                     # shared `qapp` fixture (session-scoped)
│
├── unit/                           # Pure logic — no DB, no Qt
│   ├── test_paths.py               # src/paths.py — get_app_dir / get_bundle_dir
│   └── test_i18n.py                # tr() lookup + Romanian catalog completeness / placeholders / dead keys
│
├── database/                       # Model layer — uses an in-memory SQLite DB
│   ├── conftest.py                 # `db` fixture (singleton reset + :memory: DB)
│   ├── test_connection.py          # DatabaseConnection (singleton, FK, row factory)
│   ├── test_clients_model.py       # clients CRUD + dropdown query
│   ├── test_cars_model.py          # cars CRUD + UNIQUE VIN + ON DELETE CASCADE
│   ├── test_settings_model.py      # settings (TVA, receipt_number, fallback)
│   ├── test_labor_model.py         # labor CRUD + case-insensitive lookup
│   ├── test_parts_model.py         # parts CRUD + case-insensitive lookup
│   ├── test_defects_model.py       # defects CRUD + case-insensitive lookup
│   ├── test_employees_model.py     # employees CRUD + UNIQUE (first, last) pair
│   └── test_receipts_model.py      # receipts CRUD + JSON columns + plate/date lookup
│
├── services/                       # Service layer — DB mocked
│   ├── test_backup.py              # create / cleanup / list / restore / daily check
│   ├── updater/                    # Auto-update pipeline
│   │   ├── test_download_local_and_browser.py  # stage a local ZIP, browser fallback, TLS error detection
│   │   ├── test_manual.py          # pre-flight checks for a hand-downloaded ZIP
│   │   └── test_manual_edge_cases.py  # pre-flight vs real applier, encrypted / corrupt / unsafe ZIPs, copy failures
│   └── excel/
│       ├── test_export.py          # header fields, sections, receipt # increment
│       ├── test_section_expansion.py     # defects + client-parts row inserts
│       ├── test_disc_section_expansion.py# discovered defects row inserts
│       ├── test_layout_invariants.py     # label shifts, grand-total row, estimates
│       └── test_combinations.py    # parametrised sweep across many sizes
│
└── ui/                             # PySide6 — DB/services mocked
    ├── test_main_window.py         # title + minimum size
    ├── test_widgets.py             # NoScrollComboBox / SpinBox / DoubleSpinBox
    ├── test_utils.py               # show_warning / show_info / show_critical
    ├── test_theme.py               # ThemeManager singleton + style generators
    ├── test_car_documents.py       # vehicle documents: attach / preview / save copy / edit / delete
    ├── test_car_documents_flows.py # Add Car flow, actions column, Romania time, ElidedLabel, ro labels
    ├── test_client_documents.py    # client documents: model, dialog, Clients table button, Add Client flow
    │
    ├── pages/                      # Catalog CRUD pages
    │   ├── test_clients_page.py    # ClientDialog validation + page filtering
    │   ├── test_cars_page.py       # CarDialog (plate / VIN / km) + UNIQUE VIN
    │   ├── test_settings_page.py   # TVA filter, receipt-# filter, save validation, language save
    │   ├── test_settings_layout.py # grey read-only fields, quarter-width fields, scroll area, combo
    │   ├── test_settings_manual_update.py # "Install Update from ZIP" flow + browser-fallback guards
    │   ├── test_settings_manual_update_edge_cases.py # same flow with the real applier + Romanian
    │   └── test_duplicate_guard.py # duplicate prevention across all catalog pages
    │
    └── receipts/                   # Receipt form + sub-widgets
        ├── test_receipt_form.py             # combo refresh on tab show
        ├── test_receipt_form_full.py        # load_for_new / edit, format_price, reset
        ├── test_receipt_info_widget.py      # client→car cascade, km format, signals
        ├── test_estimates_section.py        # cost formatter, date picker, set_data
        ├── test_defects_section_widget.py   # add/remove, signal payload, set_data
        ├── test_parts_section_widget.py     # add/remove, signal payload, set_data
        ├── test_labor_section_widget.py     # cost format, signal (ids, total)
        ├── test_billable_parts_widget.py    # units * price math, total, signal
        ├── test_receipts_list.py            # default date sort + invalid dates
        ├── test_receipts_sort.py            # 6 sort modes + filter interaction
        ├── test_receipts_romanian.py        # sort / status filter keep working in Romanian
        ├── test_receipt_duplicate_guard.py  # save/generate plate+date uniqueness
        └── test_section_inline_add_duplicate.py  # ➕ buttons respect catalog dedup
```

---

## 2. How to run

```powershell
# all tests
python -m pytest tests -q

# by category
python -m pytest tests/database -q
python -m pytest tests/services -q
python -m pytest tests/ui -q
python -m pytest tests/unit -q

# a single file or class
python -m pytest tests/database/test_clients_model.py -v
python -m pytest tests/ui/pages/test_cars_page.py::TestCarDialogValidation -v

# with coverage (requires pytest-cov)
python -m pytest tests --cov=src --cov-report=term-missing
```

The Excel and PySide6 tests are slower (~50 s total) because they really
construct workbooks / widgets. Pure DB and unit tests finish in well under
a second each.

---

## 3. Shared fixtures

### `qapp` — `tests/conftest.py`

A session-scoped `QApplication`. Any test that constructs a Qt widget should
declare `qapp` as a fixture parameter. Without it, the second test that
touches PySide6 will crash because Qt requires exactly one `QApplication`
per process.

```python
def test_something(qapp):
    from src.widgets.combo_box import NoScrollComboBox
    cb = NoScrollComboBox()
    ...
```

### `db` — `tests/database/conftest.py`

A function-scoped, in-memory SQLite database that completely bypasses the
real `neloaica.db`:

```python
def _make_in_memory_db():
    DatabaseConnection._instance = None
    DatabaseConnection._connection = None
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    instance = object.__new__(DatabaseConnection)
    instance._connection = conn
    DatabaseConnection._instance = instance
    return instance
```

Use it in model tests; tables are **not** auto-created so each test
explicitly calls `create_*_table()` for the entities it needs. This keeps
the schema-creation paths tested too.

```python
@pytest.fixture(autouse=True)
def labor_table(db):
    create_labor_table()
```

### `tmp_dirs` — `tests/services/test_backup.py`

Per-test temporary directory plus monkey-patched `BACKUPS_DIR` and
`get_database_path`. Lets the backup service be exercised without ever
touching the real working tree.

---

## 4. Test conventions

* Test files are `test_*.py`; classes are `TestXxx`; methods `test_xxx`.
* Tests are grouped into classes (`TestSaveValidation`, `TestKilometers`, …)
  so failures are localized in the output.
* DB / file / message-box calls in UI tests are **always** mocked. No test
  ever opens a real modal dialog, prints to stdout, or writes to the user
  filesystem outside of `tmp_path`.
* Each test asserts one observable behaviour. Multi-assertion tests are
  reserved for related invariants (e.g. all six PIESE table column headers).
* Tests inside a feature folder use only feature-relevant mocks. For example
  `tests/ui/receipts/` never mocks the DB connection itself; it patches the
  imported model functions inside the page's module (`patch("src.pages.receipts.parts_section.get_all_parts", …)`).

---

## 5. What is covered, by source file

| Source                                            | Test file(s)                                              |
| ------------------------------------------------- | --------------------------------------------------------- |
| `src/paths.py`                                    | `unit/test_paths.py`                                      |
| `src/i18n.py`                                     | `unit/test_i18n.py`, `ui/receipts/test_receipts_romanian.py` |
| `src/database/models/car_documents.py`            | `ui/test_car_documents.py`, `ui/test_car_documents_flows.py` |
| `src/pages/car_documents.py`                      | `ui/test_car_documents.py`, `ui/test_car_documents_flows.py` |
| `src/database/models/client_documents.py`         | `ui/test_client_documents.py` |
| `src/pages/client_documents.py`, `src/pages/entity_documents.py` | `ui/test_client_documents.py`, `ui/test_car_documents*.py` |
| `src/utils.py`                                    | `ui/test_utils.py`                                        |
| `src/widgets/combo_box.py`                        | `ui/test_widgets.py`                                      |
| `src/styles/theme_manager.py`, `styles/colors.py` | `ui/test_theme.py`                                        |
| `src/database/connection.py`                      | `database/test_connection.py`                             |
| `src/database/models/clients.py`                  | `database/test_clients_model.py`                          |
| `src/database/models/cars.py`                     | `database/test_cars_model.py`                             |
| `src/database/models/settings.py`                 | `database/test_settings_model.py`                         |
| `src/database/models/labor.py`                    | `database/test_labor_model.py`                            |
| `src/database/models/parts.py`                    | `database/test_parts_model.py`                            |
| `src/database/models/defects.py`                  | `database/test_defects_model.py`                          |
| `src/database/models/employees.py`                | `database/test_employees_model.py`                        |
| `src/database/models/receipts.py`                 | `database/test_receipts_model.py`                         |
| `src/services/excel_export.py`                    | all of `services/excel/`                                  |
| `src/services/backup.py`                          | `services/test_backup.py`                                 |
| `src/pages/clients.py`                            | `ui/pages/test_clients_page.py`, `ui/pages/test_duplicate_guard.py` |
| `src/pages/cars.py`                               | `ui/pages/test_cars_page.py`, `ui/test_car_documents_flows.py` |
| `src/pages/settings.py`                           | `ui/pages/test_settings_page.py`, `ui/pages/test_settings_layout.py` |
| `src/pages/labor.py`, `parts.py`, `defects.py`, `employees.py` | `ui/pages/test_duplicate_guard.py`           |
| `src/pages/receipts/receipt_form.py`              | `ui/receipts/test_receipt_form.py`, `test_receipt_form_full.py`, `test_receipt_duplicate_guard.py` |
| `src/pages/receipts/receipt_info.py`              | `ui/receipts/test_receipt_info_widget.py`                 |
| `src/pages/receipts/estimates_section.py`         | `ui/receipts/test_estimates_section.py`                   |
| `src/pages/receipts/defects_section.py`           | `ui/receipts/test_defects_section_widget.py`, `test_section_inline_add_duplicate.py` |
| `src/pages/receipts/parts_section.py`             | `ui/receipts/test_parts_section_widget.py`, `test_section_inline_add_duplicate.py` |
| `src/pages/receipts/labor_section.py`             | `ui/receipts/test_labor_section_widget.py`, `test_section_inline_add_duplicate.py` |
| `src/pages/receipts/billable_parts_section.py`    | `ui/receipts/test_billable_parts_widget.py`, `test_section_inline_add_duplicate.py` |
| `src/pages/receipts/receipts.py`                  | `ui/receipts/test_receipts_list.py`, `test_receipts_sort.py` |
| `src/main.py`                                     | `ui/test_main_window.py`                                  |

---

## 6. Excel layout invariants

`tests/services/excel/test_layout_invariants.py` is the most subtle file in
the suite — it locks down the row positions of every static label in the
generated receipt under section expansion. The relevant geometry:

```
row_offset      = max(5, n_defects, n_parts + 2) - 5
disc_extra_rows = inserts caused by discovered defects (similar formula)
total_offset    = row_offset + disc_extra_rows

grand_total_row =
    total_parts_row + 1               if billable_parts
    43 + len(labor_ids) + total_offset elif labor_ids
    44 + total_offset                  else
```

Any change to row insertion logic in `src/services/excel_export.py` should
re-run that whole file:

```powershell
python -m pytest tests/services/excel/test_layout_invariants.py -v
```

---

## 7. Test plan: vehicle documents, language, settings

Scope: the features added on the `feat/vehicle-documents` branch. Out of scope: Excel export,
updater and the other catalog pages (already covered above). Every row names the file that holds the tests.

### 7.1 Vehicle documents

| Area | What must hold | Tests |
| ---- | -------------- | ----- |
| File validation (`validate_car_document`) | Valid image passes; wrong extension, corrupt image, oversize and missing file are refused; validating writes nothing to the DB | `test_car_documents_flows.py::TestValidateCarDocument` |
| Add Car dialog — queue | Starts empty; blank / whitespace name refused; cancelling the file chooser or the name prompt adds nothing; invalid or unreadable file shows a warning / error and adds no row | `TestAddCarDialogDocuments` |
| Add Car dialog — rows | Each row has its own 🗑️ button (tooltip *Delete*); removing a middle row keeps rows and queued documents aligned; the same file can be queued twice and removed independently | `TestAddCarDialogDocuments` |
| `CarsPage.add_car` end to end | Save attaches every queued document to the new car; Cancel creates no car and no documents; a car without documents still saves; a document that fails is reported but the car is kept; a duplicate VIN creates no documents | `TestAddCarEndToEnd` |
| `ElidedLabel` | Short text unchanged; long text ends with "…" and the tooltip keeps the full text; text expands again when the label grows; never forces a horizontal scroll | `TestElidedLabel` |
| Documents dialog — Actions column | Headers *Name / File / Added / Actions*; four buttons per row (Open, Save a copy, Edit, Delete); each button acts on its **own** row regardless of the selected row; double-click opens the clicked row; a document removed behind the dialog's back warns instead of crashing; no bottom buttons remain; empty-state message | `TestActionsColumn` |
| Romania time | UTC → Europe/Bucharest for winter, summer, both DST switches (29 Mar / 25 Oct 2026) and the midnight/year rollover; unparseable values never crash; the table shows local time while the DB keeps UTC | `TestAddedColumnShowsRomaniaTime` |
| Original flow | Attach, preview, save a copy, edit / replace, confirm delete, scoping per car, cascade delete, size / format limits | `test_car_documents.py` |

### 7.2 Interface language

| Area | What must hold | Tests |
| ---- | -------------- | ----- |
| Lookup | English default; Romanian text from the catalog; unknown key / unknown language fall back to English; switching back restores English | `unit/test_i18n.py` |
| Catalog integrity | Every `tr("literal")` in `src/` has a Romanian entry; placeholders match between languages and format cleanly; no blank translations; **no dead entries** | `unit/test_i18n.py` |
| Logic independent of language | Receipt sort (date / total / client) and the status filter work in Romanian because options are stored as English item data | `ui/receipts/test_receipts_romanian.py` |
| Translated screens | Documents dialog headers / tooltips and the Add Car *Documents* section render in Romanian | `TestDocumentsInRomanian` |
| Persistence | Language column, migration, fallback, `update_language`; choosing Romanian in Settings stores `ro` | `database/test_settings_model.py`, `ui/pages/test_settings_page.py` |

### 7.3 Settings page

| Area | What must hold | Tests |
| ---- | -------------- | ----- |
| Read-only look | TVA, receipt number and language fields are grey (`#e0e0e0`) while read-only, not grey while editing, grey again after Save / Cancel; the combo stays enabled but ignores mouse and focus when read-only | `test_settings_layout.py::TestReadOnlyAndEditingLook` |
| Geometry | Same height for all three fields; width limit is a quarter of the group (minimum 160 px), follows window resizes, identical for the three fields | `TestFieldGeometry` |
| Scrolling | Content sits in a `QScrollArea` (no horizontal scrollbar); a small window does not squeeze the fields | `TestScrolling` |
| Language combo | Shows *English* / *Română* untranslated; item data are `en` / `ro`; page labels translate | `TestLanguageCombo` |

### 7.4 Bugs this plan found

* Date sorting on the receipts list did nothing in Romanian: the code compared the stored English option with a *translated* prefix. Fixed in `src/pages/receipts/receipts.py`; covered by `test_receipts_romanian.py`.
* The quarter-width limit of the Settings fields followed the window one resize late (it read the group's width before the layout had updated it). It now reacts to the group's own resize event; covered by `TestFieldGeometry`.
* Two dead catalog entries (`Remove`, `Please select an employee to delete.`) were removed after the dead-entry test flagged them.

### 7.5 Not automated

* Visual check of the grey / white fields, the "…" elision and the emoji action buttons on a real Windows display (offscreen Qt cannot judge colours or fonts).
* Live behaviour of the native file chooser.

### 7.6 Updater: browser fallback and manual ZIP install

Scope: the TLS-failure browser fallback and the Settings → *Install Update from ZIP...* button.
The worker / dialog tests call `run()` synchronously (no real `QThread`); the Settings tests use a
real `UpdateOrchestrator` with `download_dir=tmp_path` and a mocked applier, so staging and hashing run for real.

| Area | What must hold | Tests |
| ---- | -------------- | ----- |
| File-name version | `Neloaica-v1.2.3-windows.zip`, `Neloaica-1.2.3.zip` and `(1)` suffixes parse; names without a clean `X.Y.Z` do not | `services/updater/test_manual.py` |
| Pre-flight | One error code per failure: missing file, no version in name, not newer than installed, not a ZIP, no `Neloaica.exe` (root or one wrapper folder only; case-insensitive; a directory named `Neloaica.exe` does not count) | `test_manual.py` |
| Staging a local ZIP | Copy lands in the updates folder; source untouched; progress starts at 0 and ends at the total; cancel leaves no `.part` file and a missing source is refused; SHA-256 mismatch is refused and cleans up; no published hash means no check; uppercase digests accepted | `services/updater/test_download_local_and_browser.py::TestStageLocalArchive` |
| Orchestrator | `stage_local_archive` caches `last_download` so `apply()` can follow | `TestOrchestratorStageLocalArchive` |
| TLS detection | Only certificate-verification failures raise `UpdateCertificateError`; other network errors stay plain `UpdateDownloadError` | `TestCertificateDetection` |
| Browser fallback | File appearing later is found; a half-written file is re-checked once complete; `Name (1).zip` and case differences match; unrelated ZIPs are ignored (corrupt / wrong-hash files: `test_download.py`); non-HTTPS / non-ZIP URL / malformed digest refused; cancel while waiting; missing folder; symlinks skipped | `TestBrowserFallbackExtra` |
| Worker routing | Default mode downloads; browser mode waits in the given folder; local mode stages the file (and wins over browser); certificate errors use their own signal; cancel flag reaches the orchestrator | `widgets/test_update_widgets_manual_and_browser.py` |
| Progress dialog | Local mode says *Preparing*, normal mode *Downloading*; success accepts and exposes the result; failure rejects with the message; a cancelled run leaves no error message; Cancel disables the button and requests cancel; closing while running cancels instead | same file |
| Settings button | Button and tooltip exist; chooser limited to `*.zip`; cancelling the chooser does nothing | `ui/pages/test_settings_manual_update.py::TestButtonAndChooser` |
| Rejected files | Each of the five reasons shows its own message, changes the status line, copies nothing and never calls the applier | `TestRejectedArchives` |
| Verified install | Matching published hash: confirmation with *Yes* default, applier receives the staged copy, app quits; wrong hash blocks and leaves no copy; a published hash for a *different* version is not trusted | `TestVerifiedInstall` |
| Unverified install | Warning icon with SHA-256, default button **No**; declining keeps the file staged and says where; accepting installs; the original is never modified; applier failure keeps the app open | `TestUnverifiedInstall` |
| Cancelled copy | Status *cancelled*, no error box, nothing applied | `TestCancelledPreparation` |
| Fallback guards | Missing / malformed SHA-256, `http://`, non-ZIP URL, no Downloads folder or a browser that cannot be opened: refused without opening the browser; failure message points to manual install | `TestBrowserFallbackGuards` |

Two mutations were applied by hand to confirm the tests bite (both reverted): re-checking partially written
browser files was disabled, and the unverified confirmation was changed to default to *Yes*. One test failed in each case.

#### Edge cases (`test_manual_edge_cases.py`, `test_settings_manual_update_edge_cases.py`)

The key property: **whatever the pre-flight check accepts, the real `UpdateApplier` must be able to install**, so
13 archive layouts are run through both and must agree. This found, and the tests now guard, these defects:

* A wrapper folder plus any loose file or folder next to it (e.g. macOS `__MACOSX`) passed the pre-flight check but
  was refused by the applier after the user had confirmed. The pre-flight check now mirrors the applier's rules.
* `../Neloaica.exe`, absolute and drive-letter entries were accepted up front and only refused later. They now get
  their own message (`unsafe_contents`).
* A password-protected ZIP made the applier raise a bare `RuntimeError` (unhandled in the UI). It is now refused
  up front, and the applier also converts `RuntimeError` / `NotImplementedError` into `UpdateApplyError`.
* `Neloaica-2026.12.30-v2.0.0.zip` was read as version 2026.12.30; a `v`-prefixed number now wins.
* A directory named like the staged ZIP made `shutil.move` silently move the file *into* it; it is now an error, and
  `OSError`s while storing the file are reported as `UpdateDownloadError`.

Also covered: empty / zero-byte / folders-only ZIPs, `.ZIP` extension, unicode, spaces and `{}` in names, a long
path with diacritics, permission denied and disk full while copying (no `.part` left, an earlier good copy survives),
a ~5 MB copy in 64 KB chunks, a flipped byte that only the applier can detect (app stays open), choosing the
staged copy again after declining, two versions in a row, a manifest entry without a hash (still *unverified*),
an uppercase published hash, a file changed since the manifest, downgrades, and every rejection and the
confirmation text in Romanian with no unformatted placeholders.

Known, deliberately not handled: a name like `Neloaica-v2.0.0-rc1.zip` is read as `2.0.0` because the version
scheme has no pre-release tag; extraction has no uncompressed-size limit (the source is trusted to be a release ZIP).

Not automated: a real certificate failure behind a TLS-inspecting proxy, and the real browser writing into
the Downloads folder.

---

## 8. Adding new tests

1. Pick the right folder (mirror `src/`).
2. Create `test_<thing>.py` with one or more `TestXxx` classes.
3. If you need a fresh DB, declare `db` as a fixture parameter and call the
   `create_*_table` functions you need.
4. If you need Qt, declare `qapp` as a fixture parameter (or as a class fixture).
5. Mock anything that would otherwise hit the disk, network, or a real
   modal dialog. The pattern used everywhere is:
   ```python
   with patch("src.pages.cars.add_car") as mock_add:
       ...
   ```
6. Run only your file while iterating:
   ```powershell
   python -m pytest tests/path/to/test_new.py -v
   ```
7. Before opening a PR, run the full suite once:
   ```powershell
   python -m pytest tests -q
   ```
