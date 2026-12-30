# Handoff: "Découpe" cutting-phase app (Django backend), December 2026

## Continuation prompt (paste into the new session with this zip)
/concise
Continue update 3.3 of this Django app (can-cutting planning; no invoicing). Read `HANDOFF.md`,
`docs/TODO_v3_update.md` and `docs/cutting_phase_functional_spec.md` (v3.3, overrides the older
specs), run the tests, then wait for the answers below; steps 1-13 are done; do only what is asked and stop for "next". Follow the spec strictly. After
each step or sub-step update this file and the TODO, show done / next / waiting, and deliver a zip.

## Rules set by the client
- Follow the spec strictly; add nothing beyond it (except the requests below).
- The original brief says "invoicing app", but the spec is a can-cutting planning app: follow the spec.
- Backend steps were Python only; templates come after them.
- Function-based views only; GET/POST with Post-Redirect-Get; JsonResponse only where the spec
  needs fetch/XHR.
- Django built-in User + OneToOne Profile.
- Printable documents: dedicated URLs rendering HTML with @media print CSS. No PDF libraries.
- Company information: singleton in `core` with TVA, fiscal and legal data (done).
- Later front end: Bootstrap 5 and GSAP.
- Stepwise: show the TODO list (done / next / waiting), deliver a zip after each step, and split
  any long step into sub-steps with partial deliveries.

## Done
1. **Models** + migrations + PostgreSQL triggers (released revisions immutable, audit append-only).
   Apps `core`, `refdata`, `cutting`, `estimation`; minimal `config/`.
2. **Signals**: profile auto-creation, audit trail, `created_by`, version bump on edits to active
   reference rows, published-catalogue locks. `core/audit.log_action`, `core/context.acting_as`,
   `core.middleware.current_user_middleware`.
3a. **Engine layouts**: `engine/{numbers,types,flan,disc,registry,validation}.py`.
3b. **Engine plan**: `balance.py` (`area_balance`, `quantities`), `plan.py`, `psf.py`.

Verified: engine unit tests pass (all spec counts, utilization, TC-08/09/10 quantities, PSF codes).
Models and signals were checked with throwaway smoke tests on PostgreSQL 16 (formal tests: step 9).
3c-i. **Services**: `core/{errors,permissions}.py`, `refdata/specs.py`,
`cutting/{planning,services,api}.py`, migration `cutting/0003`, `cutting/tests/test_services.py`
(6 tests, `python manage.py test cutting`).
- `require(user, capability)`; `ServiceError(code, message, field, status).as_dict()`.
- Views call `preview(...)`, `compare_layouts(...)` and `services.*(user, job, lock_version, ...)`.
- A trial approval counts only for the snapshot it approved. A job with a released revision
  cannot be cancelled. A missing template is `E-TEMPLATE`.
- 3c-ii. **Estimation**: `estimation/{rules,services}.py`, migration `estimation/0002_machine_kind`,
  `estimation/tests/test_estimation.py` (TC-50 to TC-54). All 12 Django and 13 engine tests pass.
  - `run_estimate(user, name=, demand=[{month, can_format, cans, sources, reject}], profiles=,
    rates=, prices=, shifts=, hours_per_shift=, days_per_month=, efficiency=)`; `priced_total(e)`.
- 4a. **Forms**: `core/forms.py` (`BootstrapMixin.add_service_error`, login, theme, company),
  `refdata/forms.py` (records, dictionary, `FormatPartFormSet`, register, `CatalogueFilterForm.apply`,
  PSF generate/parse), `refdata/tests/test_forms.py`. 18 Django tests pass.
- 4b. **Forms**: `cutting/forms.py` (preview/compare with `.inputs()`, `JobCreateForm.inputs()`,
  `JobEditForm(revision=).changes()`, lock/approval/reason/trial/execution, job filter),
  `estimation/forms.py` (rate, price, machine, profile, `EstimateForm.inputs()`,
  `DemandFormSet.rows()`). 25 Django and 13 engine tests pass.
- 5. **URLs**: `*/urls.py`, `*/api_urls.py`, stub views returning 501 with their step number,
  `core/{http,phases,context_processors}.py`, `core/tests/test_urls.py`. 28 Django tests pass.
  - Only `/api/v1/{calc/preview,calc/compare,psf/generate,psf/parse}/` are JSON (POST, CSRF,
    JSON 403 when signed out); every other §12 path is a server-rendered page with PRG.
  - Uploads have no public media URL: serve drawings and the logo from the signed-in views.
- 6a. **Views**: `core/views.py` (login, logout, theme, company, logo, audit journal),
  `cutting.views.dashboard` + `cutting/dashboard.py`, `core/http.py` (`require_capability`,
  `redirect_back`, `serve_upload`). 33 Django tests pass.
  - The dashboard route is `cutting:dashboard` (`core` may not import other modules).
  - "Planned" sheets, mass and utilization = latest revision of approved, released, executed jobs.
  - Company information is Admin only; the audit journal is open to every role.
  - Templates to write later (context is in each view docstring): `core/{login,company_form,
    audit_log}.html`, `cutting/dashboard.html`, `403.html`. Global context: `phases`, `theme`.
    Until then these pages raise `TemplateDoesNotExist`; tests use `core/tests/stubs.py`.
- 6b. **Views**: `refdata/{views,views_api}.py`, `core.http.{paginate,request_data}`,
  `refdata/tests/test_views.py`. 51 Django and 13 engine tests pass.
  - Templates to write: see the `refdata/views.py` docstring (`form.html` is shared).
  - PSF endpoints accept JSON or form data; with no published version, generate returns `W-NOCODE`.
  - The PSF builder lists the codes of active templates (FR-13 "browse").
  - Refdata and PSF routes count as implemented in `test_urls.py`, except `*_csv` / `*_print`.
- 6c. **Views**: `cutting/views_api.py` (calc preview/compare, JSON or form data, all roles),
  `core.http.bad_body`, `cutting/tests/test_api.py`. 54 Django and 13 engine tests pass.
  Body keys: `product_id` (product code), `sheet_id` (internal ID), `strategy` (preview only),
  `quantity`, `reject_allowance`, `unit`. An unknown or archived record is 400 `E-INPUT`.
- 6d. **Views**: `cutting/views.py` (jobs, edit, revise, transitions, saved plans, reports),
  `cutting/tests/test_views.py`. 57 Django and 13 engine tests pass.
  - A refused POST re-renders with the §12 status (400/403/409/422); success redirects.
  - `job_detail?rev=n` reads an earlier revision. Templates: see the `cutting/views.py` docstring.
  - 6e: outputs read `PlanRevision.snapshot` only.
- 6e. **Outputs**: `cutting/{views_outputs,drawing,reports}.py`, `refdata/views_outputs.py`,
  `core/exports.py`, `cutting/tests/test_outputs.py`. 61 Django and 13 engine tests pass.
  - Every job output reads the snapshot only; every export and print page is audit-logged.
  - The snapshot now holds `comparison` (frozen at calculation); older revisions give 404 there.
  - `refdata.specs.browse_codes` serves the PSF page and CSV.
  - CSV: UTF-8 BOM, `;`, decimal comma (reuse `core.exports.csv_response` for estimates).
  - Print templates to write (contexts in both `views_outputs.py`): legend (DS §7.6), A4/A3
    landscape, `@media print`, signatures. Scale is stated as "Sans échelle".
  - Not in the SVG yet (DS §7.4–7.5): weld detail, cut-order, feed and gripper annotations,
    rolling-direction arrow, construction triangle.

- 6f. **Estimation views**: `estimation/{views,views_outputs,reports}.py`,
  `estimation/tests/test_views.py`. 67 Django and 13 engine tests pass. No stub view is left.
  - Templates must show `line.rate_version` / `line.price_version`, never `line.rate.version`
    (an edited record keeps its row, so its source and date may differ from the ones used).
  - Includes `estimate_print` and `estimate_csv`, which 6e had left as stubs.
  - Fixed 3c-ii against A-6: the unit price is the one in force on the month's **first day**,
    else the earliest later one, flagged `W-NOPRICE` with `later_price` (priced, not partial).
    The UI must word that case differently from a missing price.
  - Every print page now receives `company` (`CompanyInformation`).
  - Templates to write: see the `estimation/views*.py` docstrings.

- 7. **Admin**: `*/admin.py`, `core/admin_base.py`, `core/tests/test_admin.py`. 77 Django and 13
  engine tests pass.
  - Rights follow the role matrix (`core.permissions`), not Django model permissions; `is_staff`
    only opens the site. Groups are hidden; non-superusers cannot touch superuser accounts.
  - Reference records and accounts are never deleted (archive by status / deactivate). Only
    format parts and unpublished catalogue entries can be removed.
  - Jobs, revisions, estimates and the audit journal are read-only.
  - Uploaded files can be replaced in the admin, not cleared.

- 8a. **Import/export**: `refdata/resources.py`, route `psf/import/`, `refdata/tests/test_import.py`.
  New requirement `django-import-export`. 80 Django and 13 engine tests pass.
  - Sheet, product and register CSVs now come from resources (output unchanged). PSF list, job
    summary and estimate are computed rows and stay on `core.exports`.
  - Article code import (Admin, Methods): UTF-8 CSV `code[;sheet;product]`; nothing is stored.
  - Template to write: `refdata/psf_import.html`.

- 8b. **Seed data**: `refdata/fixtures/seed_v1_refdata.json`,
  `estimation/fixtures/seed_v1_estimation.json`, `refdata/seed_images/`, command
  `python manage.py seed_data` (empty database only), `refdata/tests/test_seed.py`.
  85 Django and 13 engine tests pass.
  - 13 sheets, 13 products, 13 drawing templates, 7 formats, 19 drawings (24 images), register
    V-01 to V-35, 66 rates, 20 prices, 8 machines; PSF catalogue v1 is loaded as published.
  - Each flan drawing record: preview = sheet layout, file = welding page. Lid pages (ND52, 65,
    70, 99) and shell drawings 65006904/06 are separate records.
  - Rates apply from 17/12/2026, prices from 15/10/2026: earlier months have no rate.
  - Seed tests reproduce the FS §19 counts and utilization, §5.5 codes and TC-50 / TC-51.

- 9a. **Final settings, acceptance tests, setup guide**: `README.md`, `config/wsgi.py`, password
  validators, HTTPS/proxy/logging settings, French engine errors (`core/errors.engine_message`),
  `cutting/tests/test_acceptance.py`. 94 Django and 15 engine tests pass.
  - Coverage: engine 95 %, other modules 94 % (NFR-08: 95 / 80). Preview p95 65 ms; 12 months x
    7 formats estimate 0.83 s (NFR-01: 300 ms / 3 s).
  - Deferred to the templates step: TC-31, TC-32, TC-33, TC-46, 403/404/500 pages, NFR-05/06.
  - NFR-08 type hints: added in step 9b.

- 9b-i. **Type hints** for `engine` and `core`; `mypy.ini` (mypy and django-stubs, clean). Strict
  Optional checking is off for `engine` (`require()` guards values at run time). No behaviour
  change. 94 Django and 15 engine tests pass. Next: 9b-ii `refdata`, then 9b-iii `cutting`,
  9b-iv `estimation`; add each app to the mypy command in `README.md`.

- 9b-ii. **Type hints** for `refdata` (mypy clean; `import_export` and `tablib` have no stubs).
  No intended behaviour change. 94 Django and 15 engine tests pass.

- 9b-iii. **Type hints** for `cutting` (mypy clean). No intended behaviour change. 94 Django and
  15 engine tests pass.

- 9b-iv. **Type hints** for `estimation`; `mypy .` is clean on the whole project (migrations and
  tests excluded). 94 Django and 15 engine tests pass. The backend steps 1-9 are complete.

- 10a. **Templates**: `core/templates/{base.html,core/login.html}`, `cutting/templates/cutting/
  dashboard.html`, `core/static/` (tokens.css, app.js, dashboard.js, vendor). 95 Django tests
  pass. Not checked in a browser.

- 10b. **Templates**: `refdata/templates/refdata/`, `core/static/js/refdata.js`; 96 Django and 15 engine
  tests pass. Not checked in a browser. The register print button comes with 10e.

- 10c. **Templates**: `cutting/templates/cutting/{job_*,plan_list,report_list}.html`,
  `core/static/js/jobs.js` (layout comparison), inline plan SVG on the job page. 97 Django tests
  pass. Not checked in a browser. 10e must add the plan, summary, comparison and trail print
  links with their templates. Zoom/pan viewport (DS §7) is not built.

- 10d. **Templates**: `estimation/templates/estimation/`, `core/static/js/estimation.js`. 98 Django
  tests pass. Not checked in a browser. 10e must add the estimate print link with its template.


- 10e. **Templates**: print pages (`core/templates/print.html`), company, journal, 403/404/500.
  99 Django and 15 engine tests pass. Step 10 is complete.

## Open front-end items
- Browser check done in headless Chromium (main pages at 1366 and 390 px, comparison, PSF parse,
  estimate entry, zoom/inspect, plan print as two A4 pages). Fixed: empty print title block
  (`block` is a reserved template name), English PSF segment names, stacked job warnings.
- TC-31 and TC-32 checked by hand in that run (`core/static/js/viewport.js`); no automated test.
- Not checked: other browsers, a real printer, A3, tablet width, NFR-05 contrast and screen reader.
- 64 px sidebar done: desktop toggle button, remembered per browser (DS §4 gives no trigger).
- A4/A3: the spec gives no aspect threshold, so the print page offers both (default A4).

## Open points for the client
- The data model has no article table, so the code import only reports accepted and rejected
  codes. Say if accepted codes must be stored, and on which record.
- Please check the seed choices the spec does not state: register item links to sheets and
  products (they drive W-SRC warnings); SH-O65/O70 nature = tinplate (V-14 open); EOE Ø65/70
  tops default to `stamped`.
- DS "price lock cell" says some content is reserved to Purchasing and Admin, but requirements §6
  lets every role view and export. Prices and costs are shown to all; only editing is restricted.
- A new catalogue version starts empty: its dimension codes and cut references are re-entered.
  Publishing an incomplete one breaks PSF codes. Copying the previous entries is not in the spec.
- Swapping the roles of two parts of a format needs delete then add.

## Engine interface (pure Python)
- Specs: `SheetSpec`, `ProductSpec`, `TemplateParams` (`engine/types.py`).
- `calculate(sheet, product, params, strategy, demand=None, reject=0, unit="blanks")`
  returns `PlanResult` (`.to_dict()` = §12 shape) or raises `EngineError(code, message, field)`.
- `compare(sheet, product, params, demand, reject, unit, template_strategy)` returns a dict.
- `psf.generate(catalogue, ...)`, `psf.for_plan(...)`, `psf.parse(...)`; the caller builds
  `psf.Catalogue` from the **published** version. Dimension None gives `W-NOCODE`.
- `params.drawing_validated` decides "drawing-validated" vs "computed" (`W-COMPUTED`). Pass it only
  with the template's own strategy.
- Validation messages are English and PSF messages French: translate by code in the UI layer.

## Decisions and assumptions
- Editing an active reference row bumps `version` in place; estimate lines keep their own price/cost.
- "Superseded" is derived (`PlanRevision.is_superseded`); released rows are never rewritten.
- `PlanRevision.template` is nullable (computed alternatives).
- Added for pricing/numbering: `FormatPart.diameter`, `UnitPrice.diameter`, `JobSequence`,
  rate basis `l_can`.
- TVA is stored but not applied (the spec has no TVA calculation).
- Straight-edge alternatives treat a scroll sheet as Ws × H; missing scroll depth = half pitch.

## Notes for the next steps
- **Views with forms**: JSON errors use `form.error_payload()`; service errors use
  `form.add_service_error(error)`. Estimate: `run_estimate(user, **header.inputs(),
  demand=formset.rows())`. Rate basis/material pairs are in `estimation/rules.py`; prices are DZD only.
- **Estimation decisions**: rate = pinned version, else the active one effective by the month's
  end, most specific first (price: see A-6 under 6f). Missing rate = no line, `W-NOPRICE` + `partial`. Price units convert
  only between t and kg (strapping per roll stays unpriced). `Machine.kind` drives the hour formula;
  the coater gets limit checks only. Line machines list format names in `limits["formats"]`, else
  `CanFormat.line_speed` applies. Stamped parts need an active drawing template.
- **Seed (step 8)**: set machine `kind`, `limits`, `speeds` (keys noted in `estimation/models.py`);
  tab strip = `per_million` in kg (10^9 / 503,347); one cover price per diameter (70 and 73).
- **Views**: §12 lists PATCH; use POST (client rule). Exports must be audit-logged.
- **Seed data**: `loaddata` is raw, so signals are skipped. Template values (trims, margins,
  clearances, scroll depths) are also in `engine/tests/test_layouts.py`.

## Environment
PostgreSQL 15+ (`nulls_distinct`), UTF-8 database. `pip install -r requirements.txt`;
`export DJANGO_DEBUG=1 DB_NAME=cutting DB_USER=cutting DB_PASSWORD=...`; `python manage.py migrate`.
Engine tests: `python -m unittest discover -s engine -t .`.

## TODO
See `TODO.md`. Next: client open points and the unchecked items listed under Open front-end items.

## Latest additions
- Boxicons 2.1.4 (`core/static/vendor/boxicons/`) replaces Bootstrap Icons; style polish at the end of `tokens.css`.
- Seeds: 36 consumption rates from K-PLAST "mise au mille" MM 02 (read from a photo; dated
  26/10/2025, superseded by Budget 2027 from 17/12/2026), chrome steel END sheets (SH-E*-CR) beside the tinplate ones (both allowed, V-36 resolved), and
  register items V-36 to V-38. Reload into an empty database (`seed_data` refuses otherwise).
- Not loaded: the Vernissage and Impression code sheets (outside the cutting phase).
- Estimates take the tinplate END sheet: with equal template versions the older record wins. There is
  no END material choice on the estimate form yet.
- `build.py` (run by `build.sh` or `build.bat`) installs, collects static files, migrates and seeds an empty database. Dev mode
  (`DJANGO_DEBUG=1`) now uses SQLite; `DB_ENGINE=postgresql` overrides. Tests pass on both.
  SQLite does not enforce the two nulls-not-distinct constraints or row locks. A later schema
  change to `core_auditlog` or `cutting_planrevision` rebuilds the table on SQLite and drops its
  triggers, so that migration must recreate them.
  `build.bat` has not been run on Windows.
- `.env` is loaded by `config/settings.py` and `build.py` (python-dotenv); template: `env.example`.
- New/edit job: product → sheet → strategy cascade (`core/static/js/cascade.js`, data from `compatibility()` in `cutting/forms.py`). Default shows templated combinations; a checkbox shows all engine-supported ones. Both units stay offered.
- Compatibility (step A): `refdata.Compatibility` stores only decisions (allowed/blocked); active layout templates make a pair compatible with no entry; pairs that cannot physically fit stay impossible. Migration `refdata/0002`; run `python manage.py migrate`. Blocked pairs are refused by job, compare, preview and PSF forms and strict calculation (`E-COMPAT`), and skipped by estimates.
- Cascading lists (step B): PSF page (sheet → product → dimension, nature, type, cut, execution), template form (product → sheet → strategy, `cascade.js`), format parts (role → product), job forms (only pairs with an active template, not blocked). Data: `compatibility.psf_data()` and each form's `compatibility()`. 105 Django tests pass; pages checked in headless Chromium.

- Administrator rights (step C, client request; supersedes "never deleted / read-only / published is locked" above for the Admin role only): `core/records.py` (collect, delete, approve), pages `/records/<model>/<pk>/{delete,approve}/`, `{% record_actions %}`. A deletion lists what goes with it; released revisions need a ticked warning. The audit journal is append-only in the application; the Django admin (Administrator) and `manage.py flush` can edit or empty it (`core/unlock.py`). A released revision is deletable, never editable. `core_purgelock` + migration `cutting/0004` lift the database lock during a confirmed deletion only. The Admin may edit published catalogue entries, edit submitted/cancelled jobs and approve from Calculated (submission and trial recorded in their name). Accounts with history are protected: deactivate them.
- 112 Django tests pass on SQLite and PostgreSQL 16; mypy clean. Run `python manage.py migrate` (core/0003, cutting/0004).
- Step D re-run (step 20): 112 Django and 15 engine tests, mypy, migrations check, PostgreSQL 16 run, link crawl of 900 pages (no 4xx/5xx, no console error), admin delete and direct approve in Chromium.
- Step E (step 21): wheel zooms at the pointer (the page no longer scrolls while over the plan), drag/pinch pan, double-click enlarge; labels grow with √zoom (13 to 30 px) and slide along their line. `viewport.js`; checked in Chromium.
- Step F (step 22): `--plan-*` tokens recolour the on-screen SVG (exports and print stay light); each dimension is a `.dim` group, named in `drawing.DIMENSION_NAMES`, listed in a legend that highlights it.
- Step G (step 23): `cutting/explain.py` builds the result rows and formula cards from the snapshot only (display figures, nothing saved); `core/static/js/explain.js` shows them, the tooltips and the `data-paint` colouring. Tests in `cutting/tests/test_explain.py` (116 Django tests).
- Step H (step 24): 116 Django tests on SQLite and PostgreSQL 16, 15 engine tests, mypy, migrations check; flan and disc job pages, light/dark, 390 px, pinch (emulated) and plan print checked in Chromium only. No new migration.
- Deployment: `render.yaml` (Render Blueprint, paid web + PostgreSQL + disk) and WhiteNoise for static files. `build.py release` migrates and seeds at start. New settings: `DATABASE_URL`, `DJANGO_MEDIA_ROOT`, `RENDER_EXTERNAL_HOSTNAME`.

## Update 3.0 (28/12/2026)
**Done: N1-N5, workbook names and codes.** 116 Django and 15 engine tests pass. No migration.
- `refdata/workbook_lines.json` (13 lines, verbatim from Feuil2) + `refdata/workbook.py`. A data
  file instead of a table for now; move into `PsfEntry` at step 1b.
- Codes repeat: look up by product + sheet, never by code. END lines are the `-CR` sheets.
- Used in: product/sheet labels, plan code and designation, PSF list, title block, result rows,
  code import; `cascade.js` preselects the workbook sheet.

**Open:** not browser-checked. `trail.json` still carries internal keys (frozen snapshot).
An END product label shows the ECCS wording even if a tinplate sheet is then chosen (its code is
generated): N3 asks for one list of lines, fix in wizard step 7. Old saved plans keep old codes.

## Update 3.1 (28/12/2026): documents only
The client answered 0a-0e. FS is now v3.1 (coil or bundle raw material §6.3/§6.5, soudure width and
simplified view §11.5, code places and shifting §5.9, BR-24/25, TC-74 to TC-79) and the TODO follows
it. No code changed; 116 Django and 15 engine tests pass. The live Render site runs an older build
(TODO D1).

## Update 3.2 (28/12/2026): documents and workbook
The client answered Q1-Q6. FS is now v3.2: two soudure values, Admin unblock of a count mismatch,
former codes with notices, raw material picked by designation (article code optional), BR-26, TC-80
to TC-83. `Processus_fabrication_updated.xlsx` corrected (J12, K12, P13, N15, R15, S15, O21, S7);
codes and designations untouched, so `workbook_lines.json` is unchanged. No code changed.

## Update 3.3 (28/12/2026): documents and workbook
FS v3.3: generated raw material designation (§6.3), coil side margins (§6.6), BR-27/28, TC-84 to
TC-86; Q7-Q9 confirmed. Workbook F14, K13, N13, S13 (with designations and descriptions) and
Feuil1 N11 corrected. `workbook_lines.json` still has the four old `raw` wordings (TODO 0x). No
code changed. The client's designation rule was cut off mid-sentence (Q11).

Q11-Q12 are answered (28/12/2026): the designation rule is complete and the FS §6.3/§6.6 defaults
are confirmed. The article numbering rule (V-49) comes later.

## Update 3.3, step 0x + 1a + 1e (28/12/2026)
127 Django tests pass on SQLite and PostgreSQL 16, 18 engine tests, no missing migration. An
upgrade of a PostgreSQL database seeded by the previous build gives the same sheets and articles
as a fresh install.
- `RawMaterial` (`refdata/models.py`), `engine/material.py` (designation, width from margins),
  `Sheet.raw_material` and margins, migrations `refdata/0003` (schema) and `0004` (17 coil
  articles, audit-logged). Seed fixture holds the same records.
- `0004` leaves a sheet unlinked, and prints its ID, if its size, thickness or nature was edited.
- Not enforced yet: a linked sheet's thickness, nature and width against its article (4a, 5d).
  `Sheet.raw_material` is not on any form; there is no article page or admin yet (5d, 11).
- mypy 2.5.0 with django-stubs 6.1.4 reports 26 errors in code this step did not write (the same
  count before and after). "mypy clean" above was with older versions, not pinned.

**To confirm with the client**
- SH-O65 and SH-O70 changed from tinplate to ECCS to match FS §6.4 and the workbook, so EOE
  material is now priced as ECCS. V-14 is still open in the register.
- SH-E65-CR changed from 0.19 to 0.20 mm (V-06, confirmed).
- SH-E52-CR and SH-E65-CR sheets keep temper TH435-CA; their articles read TH415 (workbook).

## Update 3.3, step 1d + 1b + 1c (28/12/2026): step 1 complete
136 Django tests pass on SQLite and PostgreSQL 16, 18 engine tests, no missing migration.
Upgrades from the previous build and from step 1a were rehearsed on PostgreSQL (and the former on
SQLite, triggers kept). No screen changed.
- Dimension codes `01`-`99`. `PsfEntry`, `FormerCode`, `LayoutVariant` (`refdata/0005`),
  `OrderEntry`, `CountUnblock`, `DismissedNotice` (`cutting/0005`), `Profile.display_mode`
  (`core/0004`). `engine/match.py` holds `DimensionSet` and its fingerprint; step 3 adds matching.
- An entry does not copy its dimensions: they are read from its sheet, product and template, and
  `raw_material` is the sheet's article. The fingerprint is refreshed when a sheet or product is
  saved; their forms refuse an edit that would duplicate another entry.
- The released-revision guard on `OrderEntry` and `CountUnblock` is in the models, not a trigger.
- `core/records.py` lists the new models (a test checks the coverage). This also fixes a step 1a
  gap: deleting a product declared on a bundle would have failed. An entry has no generic
  "Approve" (BR-20).

**For later steps**
- 4b: a new can diameter needs a cut reference that no published catalogue holds, but
  `CuttingProduct.cut_reference` is required. Decide where the proposed one lives.
- 4b: set `last_used_at` with `QuerySet.update()`, or the entry's version goes up at each order.
- 4: "an entry used by an approved plan is not edited" (FS §5.6) is not enforced yet.

Re-checked 28/12/2026: 136 Django tests (PostgreSQL 16, SQLite), 18 engine tests, no missing
migration, 26 mypy errors. Upgrades from the previous build and step 1a, rebuilt as schema plus
seed rows (old code not available), give the same sheets, articles and triggers as a fresh
install on PostgreSQL. Not tried on a copy of the live database (step 12).

## Update 3.3, step 2 (28/12/2026)
140 Django tests pass on PostgreSQL 16 and SQLite, 18 engine tests, no missing migration, 26 mypy
errors (unchanged). No screen changed.
- Migration `refdata/0006` loads the 13 workbook entries (`active`, origin `drawing`, linked to
  their templates) and register items V-39 to V-49 (V-49 open, the others resolved) on a database
  with data. The seed fixture holds the same records.
- A line whose sheet, product or template was edited or archived gets no entry; the migration
  prints its code and sheet. An existing register reference is left as it is.
- Upgrades from 3.0, step 1a and step 1 (schema plus seed rows) match a fresh install on
  PostgreSQL. Not tried on a copy of the live database (step 12).
- Not done, outside step 2: register items V-01 to V-38 keep their earlier wording and status, so
  V-03, V-06 and V-08 still show open although FS §18 now says confirmed.

## Update 3.3, step 3: engine (28/12/2026)
The 160 tests of `manage.py test` (38 of them engine tests) pass on PostgreSQL 16 and SQLite, no
missing migration, 26 mypy errors (unchanged, none in `engine`). No model, screen or service change.
- `match.check(typed, entries, sheets)` -> `match | close | same_part | new`, differences and hint
  codes (`H-SWAP`, `H-BOUNDING-WIDTH`, `H-FLAN-LENGTH`, `H-FLAN-HEIGHT`, `H-BLANK`);
  `match.notices(typed, known)` for temper, band and overlap. The UI words them.
- `codify.propose(typed, strategy, codes=, cuts=, reserved_codes=, reserved_cuts=, listed=)`,
  `codify.place`, `codify.cut_use`.
- `defaults.default_layout(part, diameter, profile)`; `balance.{count_check, check_soudure,
  soudure_shares}`; `material.coil_usage`.

**For step 4**
- `propose` needs every dimension code with its sheet size: 01-12 from `Sheet.dimension_code`,
  13-99 from the entries behind the published catalogue, drafts' places as `reserved_codes`.
- SH-O65 and SH-O70 have no dimension code, so a new entry on them gets a proposed place.
- `check_soudure` is not called by any form or service yet.

**To confirm with the client**
- FS §5.8 says a proposed code is never a listed one. This is applied to a proposed cut reference
  only: when every segment is already in the catalogue, the derived code can equal a listed one
  (a new can height on the Ø52 sheet gives `D02110111`).
- Entries without a drawing on a straight-edged sheet use `STAGGERED_RECT` (FS §9.5 names only the
  scroll layout).

## Update 3.3, step 4a: raw material services (28/12/2026)
168 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added.
- `refdata/services.py`: `register_material(user, confirm_duplicate=, **fields)` (Admin, Methods,
  Planner; always `draft`, Methods too), `duplicates(material)`, `validate_material(user, material)`
  (Admin, Methods). Errors are `ServiceError` (`E-DUPLICATE`, `E-DUPLICATE-CODE`, `E-INPUT`).
- A bundle is saved with its sheet (`SH-F-<pk>`), which takes the dimension code of a same-size
  sheet and is activated with the article. A coil sheet comes with the dimensioning (4b).
- A linked sheet must keep its article's steel, thickness and size (`Sheet.clean`), and an article
  with sheets cannot change them. Until the article screens (5d), this means the steel, thickness
  and size of the 17 seeded sheets cannot be changed on the sheet form.

**For later steps**
- 4d / 5a: a `draft` article may be calculated with a warning (FS §6.3); neither the warning nor
  the release check exists yet. Job forms list what they listed before.

## Update 3.3, step 4b: save entry (28/12/2026)
176 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added.
- `cutting/entries.py`: `check_code(Dimensioning)`, `save_entry(user, d, confirmed=)` (`E-MATCH`
  with `error.entry`, `E-CONFIRM`, engine errors; all or nothing) and `place_order(user, entry,
  quantity=, unit=, reject_allowance=)` (calculated job, `OrderEntry`, `last_used_at`).
- Proposed dimension codes and cut references are rows of catalogue version 0, which cannot be
  published. A plan with a proposed segment has an empty PSF code (`W-NOCODE`).
- Draft records are calculable only for a draft entry's pair. Release refuses a draft entry,
  sheet, product or template (`E-DRAFT`; part of 4d, done early).
- `revise` keeps the entry link; `update_inputs` drops it when product or sheet changes.
- New internal keys are `SH-C-n` and `N-n`; labels show the entry's code and designation.
- An existing product, coil sheet or template with the same values is reused.

**For later steps**
- 4c: set the sheet, product and template `active` with the entry; copy the version 0 rows into
  the new version, repoint `dimension_code` and `cut_reference` to it (a reused sheet may have no
  code yet) and delete the reserved rows. Deleting a draft entry leaves its reserved rows.
- 4d: still to do are `active` material and the declared count, and the draft-material warning.
- 5a: run `save_entry` and `place_order` in one `transaction.atomic()`. Retyped values (TC-71) are
  5c. A full cut range is refused (`E-NOCODE`), as a product needs a cut reference.

## Update 3.3, step 4c: validate entry (28/12/2026)
184 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added.
- `cutting/entries.py`: `preview_validation(user, entry)` -> code, `moves`, affected entries and
  plans; `validate_entry(user, entry, moves=)` (Admin, Methods; `E-SHIFT` unless `moves` is the
  previewed shift, `E-STATE` unless draft, `E-NOCODE` when a range is full).
- Places are computed again at validation, so the code can differ from the proposed one.
- A new version is published only for a new dimension code or cut. Published sheets and products
  are repointed to it with `update()` (no version bump; the moves are in the `publish` audit row).
- Drafts waiting for the same size or cut get the published code and stay drafts.
- Fixed a 4b bug: two drafts needing a shift at one place shared one reserved row. The second
  now reserves the next vacant number.

**For later steps**
- 4g: former codes are recorded in `FormerCode`; released revisions are unchanged.
- 5d: show `preview_validation`, then pass its `moves` back.
- Another draft's proposed code can be stale after a validation; it is recomputed at its own.

## Update 3.3, step 4d: release checks (28/12/2026)
189 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added; job page and plan print word the two new warnings.
- `release` also refuses a `draft` (`E-DRAFT`) or archived (`E-REF`) article or ordered entry, and
  a declared-count mismatch (`E-DECLARED`). All are read at release time, so correcting the
  declared count clears the block without recalculation.
- The count is compared when the order's product is the article's `declared_product`, both as
  N x u.
- `planning`: warnings `W-DRAFT-MATERIAL` and `W-COUNT` (`declared`, `computed`); an archived
  article is not calculable.
- Fixed a 4b gap: a reused sheet with no dimension code (bundle, SH-O65) now holds its proposed
  place.

**Not built**
- `place_order` always uses the entry's own sheet, so a saved entry cannot yet be ordered on
  another article (a bundle included). TC-75 is tested on a 952 x 930 bundle instead. Added to 4f.
- A sheet with no article releases without a material check.

**To confirm with the client**
- Should a sheet with no article block release (BR-16)? Sheets added on the sheet form have none
  until 5d or 11.

## Update 3.3, step 4e: Administrator unblock (28/12/2026)
192 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added.
- `services.release_unblocked(user, job, lock_version, reason)`: Admin only (capability
  `unblock_count`), from Approved; unblocks and releases in one transaction. It lifts the
  declared-count check only. `E-STATE` when there is no mismatch.
- `services.count_difference(revision)`: declared, computed, `sheets` and `sheets_declared`, for
  the 5e confirmation page.
- The reason and figures are in `CountUnblock` and the `unblock` audit row. The snapshot is not
  changed; a new revision needs its own unblock.

**For later steps**
- 6d: print `revision.count_unblock.reason` on the plan (TC-81 is complete only then). Until then
  an unblocked print still shows the count-mismatch warning without the reason.

## Update 3.3, step 4f: other article and layout variants (28/12/2026)
199 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added.
- `entries.place_order(..., material=, margin_mode=, margin_percent=, margin_left=,
  margin_right=)`: another article of the same steel, thickness, profile and exact sheet size. A
  coil gets a sheet record (same size code, status of the entry's sheet) unless it has one;
  validating a draft entry activates it.
- `planning.entry_of` also finds the entry from another article's sheet, so code, wording, draft
  checks and revisions follow it. Listed products keep their workbook code and designation.
- `entries.save_variant(user, entry, bundle, params, confirmed=)` (who may create jobs):
  `E-DECLARED` unless the parameters give the declared count, `E-CONFIRM` until confirmed. Saved
  as a draft template; saving again replaces it. Orders of the entry on that bundle use it.
- `entries.validate_variant(user, variant)` (Admin, Methods). Until then orders calculate with a
  warning and release is refused (`E-DRAFT`).
- A variant is computed, not from a drawing, so its plans need the trial approval.
- TC-75 (952 x 926) and TC-82 are covered in `cutting/tests/test_variant.py`.

**For later steps**
- 5: `place_order` takes the article and margins; `save_variant` is the third mismatch action
  when the dimensions are those of a saved entry (5e); variant validation goes with 5d.
- 4g: a plan calculated before the variant keeps its count; recalculate (new revision if
  approved) to use it.

## Update 3.3, step 4g: notices (28/12/2026)
206 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
screen added. Step 4 is complete.
- `cutting/notices.py`: `order_notices(user, revision)`, `entry_notices(user, entry)`,
  `material_notices(user, material)`. Derived on each call; each notice has `message` and the
  `actions` open to the user.
- Former code: `services.update_code` (draft, calculated: recalculated), `transform_code`
  (submitted, approved, released: new calculated revision), `keep_code(user, revision or entry)`.
  Recalculation also picks up other reference changes since the last one.
- A kept code hides the notice until the entry moves again.
- Count: shown to Admin, Methods, Planner; on the order (its current revision, until release) and
  on the article. `refdata.services.correct_declared_count` (Admin, Methods).
- The article warning is also cleared by a saved entry of the same part (type, diameter, can
  height) with other dimensions that gives the declared count. The order keeps its own warning.

**For later steps**
- 5e: `actions` names the buttons: `update`, `transform`, `keep`, `correct_count`,
  `correct_dimensions` (existing edit or revise), `add_entry` (`save_entry` or `save_variant`).
- An order with no saved entry for its dimensions gets no former-code notice.

**To confirm with the client**
- A released revision should stay in force until the new one is released (FS §5.9). As with any
  `revise`, the job leaves `released` meanwhile, so execution cannot be recorded on the old plan.

## Update 3.3, step 5a-i: wizard steps 1-2 (28/12/2026)
`cutting/wizard.py`, URLs `jobs/wizard/{material,dimensions,check}/`, `cutting/tests/test_wizard.py`
(stub templates). No templates yet, so these pages do not render in a running app; nothing links
to them.
- Session key `wizard`: `material`, `dimensions` (raw strings). Changing either drops every later
  key.
- 5d's "add raw material" returns to `wizard_material?material=<pk>`.

## Update 3.3, step 5a-ii: wizard steps 3-4 (28/12/2026)
217 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet, so the wizard still does not render in a running app.
- `check_step` takes POST `action=use|keep`; new URL `jobs/wizard/quantity/`. Session keys
  `choice` (entry id or `new`) and `calculation`; changing an earlier key drops the later ones.
- "Use" writes the entry's stored values into step 2. If the chosen article cannot give the
  entry's sheet, the entry's own article replaces it (`order_material` on step 3).
- Step 4 runs `entries.preview_order`: the real `save_entry` / `place_order`, rolled back. Nothing
  is saved. A new entry matched meanwhile returns to step 3.

**Found, not changed (from step 4b, FS §9.5 defaults):** a new entry on a seeded scroll sheet can
fail with "no blank fits". Seen for both DRD sheets even with the drawing's blank and only the can
height changed, and for the four ECCS END sheets with a blank 0.5 mm smaller. Cause: a new product
gets default web and margins, not the drawing template's, and the sheet's scroll depth is fixed.
Ask the client whether a new entry should borrow the drawing template's parameters.

## Update 3.3, step 5a-iii: confirm, saved entry, bundle count (28/12/2026). 5a is complete
225 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- `jobs/wizard/confirm/`: saves through `entries.confirm_order`. POST `shown` (from the page)
  refuses figures that changed (`E-CHANGED`); a new entry also needs `confirmed=1`.
- `jobs/wizard/entry/<pk>/` (POST, optional `material`): saved entry to the quantity step.
- `jobs/wizard/bundle/<pk>/` (GET): declared count (indication only) or estimate from an entry or
  code, current or former; `planning.estimate_on` handles another sheet size. Nothing is stored;
  the declared count itself is edited with the article (5d).
- Step 1 takes GET filters: `supply_form`, `nature`, `thickness`, `width`.

**For later steps**
- 5c: add the tick box, the retyped values and the closest entry to the confirm page (TC-71).
- 7: disable the confirm button on submit; two quick posts for a saved entry make two orders.
- The estimate does not require the entry's steel or thickness to be the bundle's (FS §6.5 does
  not say).

## Update 3.3, step 5b: live code check (28/12/2026)
229 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates or JavaScript yet.
- POST `/api/v1/psf/check/` (CSRF, all roles): `material` id plus the step 2 fields. Returns
  `kind`, `title`, `message`, `entry`, `differences`, `hints`, `notices`, `can_use`, `can_keep`,
  with figures already formatted. Incomplete input is 400 and names the field. Nothing is saved.
- `cutting/codecheck.py` words the check; step 3 gets the same as `report`.

**For later steps**
- 7/8: the script calls the check as fields change and ignores the 400 of an incomplete form.
- 9: the wording uses technical labels; _Simplifié_ labels are not applied.

## Update 3.3, step 5c: confirming a new entry (28/12/2026)
234 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- The confirm page of a new entry needs `checked` and one `retype_<field>` per asked value
  (`cutting.forms.NewEntryForm`), replacing `confirmed=1`. TC-71 is covered.
- Context: `typed`, `closest`, `differences`, `check_form`. The code check is repeated first.
- Asked: every dimension that differs from the closest entry, including a thickness or sheet width
  that comes from the article; with no comparable entry, the flan or blank dimensions.
- "Closest entry" is the nearest of the same steel type and part, also for a _new_ result
  (`match.closest`). FS §10.2 does not define it: confirm with the client.
- Fixed an older crash (`engine/match.py`): a `TypeError` when the cans per blank differed from a
  saved entry's, on the code check too.

**For later steps**
- 7/8: the modal cannot be closed by an outside click; _Corriger la saisie_ is the default button
  and links to step 2.

## Update 3.3, step 5d-i: raw material screens (28/12/2026)
240 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- `refdata` URLs `materials/`, `materials/new/`, `materials/<pk>/`, `.../edit/`, `.../status/`
  (POST `action`=validate|archive|restore). Contexts are in the `refdata/views.py` docstring.
- Create: all who may register, saved as `draft`; `?next=wizard` returns to step 1. Edit, archive
  and restore: Admin and Methods. A restored article is `draft` again.
- A duplicate shows `form.duplicate` and needs `confirm_duplicate`, on edit too when the steel,
  temper or size changes.
- `MaterialFilterForm` moved from `cutting/wizard.py` to `refdata/forms.py`.

**For later steps**
- 5e: add `material_notices` to the article page (not in its context yet).
- 5f: prefill the article form from typed dimensions.
- 7: link wizard step 1 to `materials/new/?next=wizard`; hide bundle fields for a coil; 10: menu.

## Update 3.3, step 5d-ii: saved-entry screens (28/12/2026)
245 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- `cutting/views_entries.py`: `entries/` and `entries/<pk>/`, all roles. Contexts are in its
  docstring. Ordering is the existing POST `jobs/wizard/entry/<pk>/`.
- `EntryFilterForm`: code (current or former) or designation, diameter, can height, raw material,
  status. Sorted by last use; archived entries only when asked.
- `entries._strategy` is now `strategy_for`.

**For later steps**
- 5e: the entry page already gets `entry_notices`; their actions have no views yet.
- 5d-iii: link `can_validate` to the validation page.

**Not built (FS §5.6)**
- "A correction creates a new entry and archives the old one", and the refusal to edit an entry
  used by an approved plan: no screen corrects or archives a saved entry. Not in any TODO step
  before this one; added to 5e.

## Update 3.3, step 5d-iii: validation page (28/12/2026). 5d is complete
248 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- `entries/<pk>/validate/` (Admin, Methods): GET shows the code, moves, entries and plans
  affected; POST sends the shown `move` values back, else `E-SHIFT` with the new preview.
- `entries/variants/<pk>/validate/` (POST), offered from the entry page.
- A validator cannot reject or correct a draft entry here (5e: correct a saved entry).

**For later steps**
- 8: link the validation page from the entry page and draft lists
  (`entries/?status=draft`).

## Update 3.3, step 5e-i: former-code notices and actions (28/12/2026)
251 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
new templates; the existing job pages do not show the notices yet.
- `notices` in the job page and job list contexts (`order_notices`, count notices included) and
  in the entry page and entry list contexts.
- POST `jobs/<pk>/code/` (`lock_version`, `action`=update|transform|keep) and
  `entries/<pk>/keep-code/`.
- `notices._code_notice` no longer asserts when no later catalogue version exists (an Admin can
  delete one): no notice is shown.
- The lists compute notices row by row (50 rows a page); not timed with many jobs.

**For later steps**
- 8: show the notices and their buttons; 12: time the lists.

## Update 3.3, step 5e-ii: declared-count notices and actions (28/12/2026)
254 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- The article page gets `material_notices` (`refdata/views.py` now imports `cutting.notices`).
- `CountNotice.entry`: the saved entry a layout variant would be added to, or None.
- Correct the count: POST `materials/<pk>/declared-count/` (`declared_count`, `next`).
- Correct the dimensions: the existing job edit or revise (nothing new). The article page has no
  order, so its template leaves this action out.
- Add the matching entry: other layout = `entries/<pk>/variant/<material_pk>/` (GET form, POST;
  `E-CONFIRM` then `confirmed`); other dimensions = the wizard with `?material=`, which saves
  the entry together with an order.

**For later steps**
- 8: notices, buttons and the variant confirmation popup.

## Update 3.3, step 5e-iii: Admin unblock page (28/12/2026)
255 tests pass on PostgreSQL 16 and SQLite, no missing migration, 26 mypy errors (unchanged). No
templates yet.
- `jobs/<pk>/unblock/` (Admin): GET shows the sheets at both counts; POST `reason`,
  `lock_version` releases. The job page context has `can_unblock`.

**For later steps**
- 6d: print the reason on the plan. 8: the link and the page template.

## Update 3.3, step 5e-iv: correct a saved entry (28/12/2026). 5e is complete
262 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). No templates yet.
- `entries/<pk>/correct/` (Admin, Methods): `entries.correct_entry` saves a new draft entry and
  archives the old one in one transaction; `E-CONFIRM` then `confirmed`. An unchanged input is
  refused. An empty technical parameter keeps the old entry's. The audit journal links both.
- An entry used by an approved plan: edits of its sheet, product or layout template that would
  change its dimensions or parameters are refused, except for the Admin (client request C).
- Unreleased orders of the old entry can no longer be released (`E-REF`): order again from the
  new one. Layout variants stay on the old entry. Code places reserved by a corrected draft
  stay reserved.
- `_template` now reuses a template only if it has the wanted parameters.

**For later steps**
- 8: the page template, its link (`can_correct`) and the confirmation popup.

## Update 3.3, step 5f: start from typed dimensions (28/12/2026). Step 5 is complete
268 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). No templates yet.
- `wizard/typed/` (`wizard.TypedForm`): steel, thickness, usable sheet width and length, part
  and dimensions. `entries.find_materials` uses the code-check tolerances; exact sizes win.
  One article: straight to the code check. Several: `candidates`, post again with `material`.
  A coil is also found through a sheet already trimmed to that size, keeping its margins.
- None: `add` links to `materials/new/` filled with the typed values (`?next=typed`), which
  returns to the check. What was typed is kept in the session.

**For later steps**
- 7: the page template and its link from the start of the wizard. The article form's action must
  keep its query string (`next`).

## Update 3.3, step 6a: simplified drawing (28/12/2026)
272 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). The technical SVG is byte-for-byte unchanged on the 13 loaded entries.
- `cutting.drawing.render_simple(snapshot, title, grey=False)`: sheet, pieces, soudure bands
  (solid: a hatch does not show at 2,5 mm), waste hatch, two sheet dimensions, one piece, both
  soudure values, pieces per sheet (`N x u`). A double flan shows `Hw / u` and the score line.
- No screen calls it yet.

**For later steps**
- 6b: magnified overlap detail. 6c: legend (the drawing does not name _Chute_ or _Soudure_),
  piece tooltip (`.blank` has `data-i`, `data-k`; a double flan is one rectangle), image download.
- 9: the switch chooses `render_simple` or `render_svg`; `#viewport` CSS to be checked with it.

**Next:** 6b (workbook-order table and magnified overlap detail).

## Update 3.3, step 6b: simplified table and overlap detail (28/12/2026)
276 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). The technical SVG is byte-for-byte unchanged on the 13 loaded entries.
- `cutting.explain.simple_table(snapshot)`: rows `{key, label, value, unit, hint}` in the order of
  the FS §11.5 table (soudure values after the flan), then sheets, total mass, _Matière utilisée_.
  Double flans are per can. Coil width and margins only when a margin is not zero.
- `render_simple` draws "Détail A" under body flans: the reserved band and the overlap, enlarged.
- New snapshots hold `references.raw_material` (coil width; also usable for 6e). Plans frozen
  earlier lack it, so their table has no _Largeur (bobine)_ row.
- No screen calls the table or the drawing yet (step 9).

## Update 3.3, step 6d: catalogue version and unblock reason on prints (28/12/2026). TC-81 complete
277 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged).
- Plan, comparison and trail prints show `tb.code_label`: the code with its catalogue version
  (trail print had no code before). The summary print and CSV already list both.
- An unblocked revision gives the Administrator's reason, name and date on the plan print, the
  summary print and the summary CSV. It is read from `CountUnblock`, not from the snapshot.
- The job page still shows the bare code (screens: step 8 or 9).

## Update 3.3, step 6e: coil steel and margin scrap (28/12/2026)
280 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). Outputs without side margins are unchanged, except that the estimate CSV has
one more (empty) column at the end.
- **New migration** `estimation/0003`: `EstimateLine.margin_scrap` (t). Run `migrate` on deploy.
- Order and job summary: `cutting.reports.coil_figures(snapshot)`, read by the job page (two
  result rows and their card), the summary print and CSV.
- Estimate: a stamped part's sheet line holds the coil steel (FS §17), so its cost includes the
  margins; detail, print and CSV give the part that is scrap. Stored estimates are not changed.

**Then:** 6c (figures, legend, piece tooltip, image download; TC-76).


## Update 3.3, step 6c: figures, legend, piece tooltip, image download (28/12/2026). Step 6 is complete
286 Django tests pass on PostgreSQL 16 and SQLite, 40 engine tests, no missing migration, 26 mypy
errors (unchanged). The technical SVG is unchanged on the 13 loaded entries. No migration.
- `cutting.explain.simple_figures(snapshot)`: rows `{key, label, value, unit}` for `count`, `net`,
  `soudure`, `overlap` (a part of soudure), `waste`, `waste_mass` (TC-76). The split is
  `engine.balance.split_shares`.
- `render_simple` ends with its legend (no `Soudure` key for discs), has a white ground, and lays
  one unseen `.piece` shape over each piece (`data-n`, `data-size`, `<title>`). A double flan
  gives two pieces, so 104 for 65 x 29.
- `jobs/<pk>/rev/<rev>/image.svg` (`cutting:simple_image`, all roles, audit `export_image`)
  downloads that drawing. SVG, not PNG: no new dependency.

**For step 9**
- `<title>` shows on mouse hover only: touching a piece needs a script that reads `data-n` and
  `data-size`.
- Show `simple_figures` beside the drawing and `simple_table` below; link the download.

**Next:** step 7 (wizard screens).

## Update 3.3, step 7a: wizard screens 1-3 (28/12/2026)
288 Django tests pass on SQLite. Not run for this step: PostgreSQL, mypy (only templates, CSS and a
test changed), browser check (the two inline scripts that hide fields have not been run).
- `cutting/templates/cutting/{_steps,wizard_material,wizard_dimensions,wizard_check}.html`,
  `refdata/templates/refdata/material_form.html`, `.wizard-steps` in `tokens.css`,
  `cutting/tests/test_wizard_templates.py`.
- Step 4 has no template yet, so "use" or "keep" at step 3 ends in an error page until 7b. No menu
  link to the wizard yet.

**Next:** 7b (quantity and confirmation screens; the non-closable popup is step 8).

## Update 3.3, step 7b: quantity and confirmation screens (28/12/2026)
290 Django and engine tests pass on SQLite. Not run: PostgreSQL, mypy (no application Python
changed). Checked in Chrome (desktop width, confirm page also at 390 px): steps 1-5 for a saved
and a new entry, up to the saved order, including the field-hiding scripts of 7a.
- `wizard_quantity.html`, `wizard_confirm.html`, `_proposal.html`; step 4 linked in `_steps.html`.
- `job_detail.html` split into `_warnings`, `_facts`, `_drawing`, `_plan_data`, shared with step 4.
- `tokens.css` `.fact`: long values no longer overlap their label.
- The new-entry confirmation is a page; the non-closable popup is step 8. Enter in a retype
  field submits "save" (still needs the box and matching values): step 8 makes "correct" the default.
- No menu link to the wizard yet.

**Next:** 7c (typed dimensions, bundle count, saved-entry picker).

## Update 3.3, step 7c: other wizard starts (28/12/2026)
293 Django and engine tests pass on SQLite. Not run: PostgreSQL, mypy (no application Python
changed). Checked in Chrome: picking from history, typed dimensions (several articles; add one
and return), bundle count through to ordering, field hiding.
- `wizard_typed.html`, `wizard_bundle.html`, `entry_list.html` (the history picker),
  `_shape_script.html` (shared with step 2); links on step 1 and, for a bundle, on step 2.
- The history orders an entry on the article chosen in its filter, else on its own.
- No template yet (the page errors): `entry_detail`, `entry_validate`, `entry_correct`,
  `entry_variant`, `material_list`, `material_detail`, `job_unblock`. These were in no TODO step;
  added as 7d. So the history has no detail link, and adding a material outside the wizard ends
  on an error page although it is saved.
- No menu link to the wizard or history yet (step 10).

**Next:** 7d.

## Update 3.3, step 7d: entry, raw material and unblock screens. Step 7 is complete (28/12/2026)
297 Django and engine tests pass on SQLite; mypy still 26 errors, identical before and after. Not
run: PostgreSQL.
- `entry_detail`, `entry_validate`, `entry_correct`, `entry_variant`, `job_unblock`,
  `_entry_facts`, `refdata/material_list`, `refdata/material_detail`; links from the history
  (detail) and the order page (Admin "Débloquer"). `material_detail` context gains `can_order`.
- Checked in Chrome: material list/detail/validate, correction (confirm, save), validation,
  a refused variant, phone width of three pages. Not in the browser: unblock, an accepted
  variant, a validation that shifts codes.

**For step 8**
- Notices and their buttons (former code, keep code, declared count) are on no page yet, so the
  variant page is reached only by its URL.
- `E-CONFIRM` (correct, variant) is a checkbox on the page: replace with the non-closable popup,
  as for the new codification.
- The live code check call as fields change (note of 5b) is not wired.

**Next:** step 8.

## Update 3.3, step 8: notices, popups, live code check. Step 8 is complete (28/12/2026)
300 Django and engine tests pass on SQLite. Not run: PostgreSQL, mypy (no application Python
changed).
- `_notices.html` (order, article, entry pages, with buttons), `_notice_lines.html` (job and
  entry lists).
- `popup.js` + `dialog.popup`: new codification (step 5), correction and variant confirmations.
  Outside click and Escape do not close; _Corriger la saisie_ has the focus; Enter in a field
  does not submit. Without JavaScript the dialog shows in the page. The checkbox of 7d for
  correct/variant is now the popup's save button.
- `codecheck.js`: live check at wizard step 2.
- Checked in Chrome: live check, the codification and correction popups, saving, the
  declared-count notice on the article. Not in the browser: the variant popup, former-code
  notices (tests only).

**Next:** 9 (`Simplifié | Technique` switch).

## Update 3.3, step 9a: the switch on results and drawings (28/12/2026)
302 tests pass on SQLite. Not run: PostgreSQL, mypy. No migration.
- `core:set_display_mode` (POST), `_mode_switch.html`, context `display_mode`.
- Wizard step 4 and the order page: `cutting/display.py`, `_simple.html`, `js/simple.js` (touch a
  piece). The simplified drawing is not in `#viewport`, so it has no zoom and stays white in dark
  mode. Image download only once the order is saved (exports are audit-logged).
- Plain warning words in simplified mode; the order page shows the code with its catalogue version.
- Checked in Chromium (dark, one DRD entry): both modes, touch, 390 px without overflow. Not
  checked: light theme, a body flan in the browser, real touch screen.

**Next:** 9b (forms), then 9c (print pages).

## Update 3.3, step 9b: simplified dimension forms (28/12/2026)
305 tests pass on SQLite. Not run: PostgreSQL, mypy. No migration.
- `DimensionsForm(simple=)`: workbook labels; the flan length is shown and typed per can (Hw / u).
  Session and `Dimensioning` always hold Hw (`display.convert`).
- Switching on step 2 and typed dimensions keeps what was typed. Code-check wording, live check,
  step 5 (typed values, differences, retype fields, N x u per sheet) follow the mode.
- Checked in Chromium (Ø65 double flan): switch, live check, new-entry popup, 390 px step 2.
- Service and engine error messages still use technical names (BBL, Hw).

**To confirm with the client**
- Double flans, unit "flans": the quantity counts double flans, while the simplified view shows
  pieces per can (78 per sheet; 10 000 "flans" give 257 sheets). Count single pieces there?

**Next:** 9c (print pages), then 9d (saved-entry screens, bundle count).

## Update 3.3, step 9c: print pages follow the mode (28/12/2026)
305 tests pass on SQLite; mypy: 26 errors (fixed the one 9b added in `display.py`). Not run:
PostgreSQL. No migration.
- `plan_print`, `summary_print`: in Simplifié, the simplified drawing (grey), figures, table and
  plain warnings; code with catalogue version, data status and unblock reason stay. The
  simplified summary keeps the quantity and the coil steel / margin scrap (FS §6.6).
- All four cutting prints name the mode. New partials `_print_*.html`, `_warning_text.html`.
- PDFs rendered in Chromium (A4; flan, double flan, DRD disc). The simplified summary takes two
  pages (warnings on the second). Text inside the simplified drawing is small on A4.
- CSV and JSON unchanged. Estimate and register prints have no mode.

**Assumption to confirm**
- The comparison and trail prints have no simplified form in the spec: they stay technical and
  print "Affichage : Technique".

**Found, not changed**
- The simplified order page shows no coil steel or margin scrap; FS §6.6 wants both on the order,
  and the §11.5 table does not list them.

**Next:** 9d (saved-entry screens, bundle count).

## Update 3.3, step 9d: saved-entry screens and bundle count (28/12/2026). Step 9 is complete
309 tests pass on SQLite; mypy 26 errors (unchanged). Not run: PostgreSQL. No migration.
- `entry_detail`, `entry_validate`: switch; workbook words in Simplifié, flan length per can.
- `entry_correct`: dimension form as wizard step 2; switching keeps what was typed.
- `entry_variant`: switch, typed values kept. Its parameters (T1, T2, web, margins) have no
  workbook word, so nothing else changes. Same for the correction's "Disposition" section.
- Bundle count: switch, workbook words; the computed result stays. Values typed but not yet
  calculated are lost on switching (GET form).
- `_switch_mode` is now `wizard.switch_mode`.
- Checked in Chromium at 390 px: detail, correction (switch, popup), variant (switch, popup),
  bundle estimate. Validation page: tests only.

**To confirm with the client**
- Raw material form and detail have no switch. Do they count as dimension forms (FS §11.5)?

**Next:** step 10 (menu).

## Update 3.3, step 10: menu (28/12/2026)
310 tests pass on SQLite; mypy 26 errors (unchanged). Not run: PostgreSQL. No migration.
- Daily menu (FS §13): Tableau de bord, Nouvel ordre (roles that create), Ordres, Matières
  premières, Entrées enregistrées, Rapports.
- Methods and Administrator also get Plans enregistrés, Besoins par période and _Référentiel_
  (reference screens, rates, prices, machines, journal; users and parameters for the Admin).
- "Nouvel ordre" opens the wizard; the old "Nouveau travail" menu link is gone.
- `base.html`, `cutting/apps.py`, context `nav_create` / `nav_reference` / `nav_purchasing`.
- Checked in Chromium (planner, admin): desktop, collapsed rail, phone; every link opens.

**To confirm with the client**
- Planners and Managers may run estimates (§3), but §13 leaves estimates out of their menu.
- Purchasing is not named in §13: given the daily menu plus Besoins par période and Prix.
- The Ordres page still has "Nouveau travail" (old free form), which §10.1 replaces with the
  guided order; pages also still say "travail" where the menu says "ordre".

**Next:** step 11 (admin pages for the new models).

## Update 3.3, step 11: admin pages (28/12/2026)
318 tests pass on SQLite and PostgreSQL 16; mypy 26 known errors (with mypy 2.5.0; 2.3.1 reports
34); no missing migration.
- Raw material: add and edit with the application form. Adding goes through `register_material`
  (draft, bundle sheet, duplicate confirmation). Status is read-only: validate and archive on the
  article page.
- Sheet: now has its article and coil side margins (`SheetAdminForm`). The application's sheet
  form still has neither.
- PSF entry: viewed; the Admin may retype code and designation. Search includes former codes.
- Former codes, layout variants, order entries, unblockings, hidden notices: viewed, deleted by
  the Admin (`core.admin_base.ViewOnlyAdmin`). Not editable, although the Admin may edit other
  records (client request C): the application writes them.
- `core/records.py`: after deleting an article, entry, former code or variant, go to its list.
- `Profile.display_mode` is not in the user admin (not a new model).
- New tests: `core/tests/test_admin_orders.py`. Admin pages opened in Chromium on seeded data.

**Found, not changed**
- "Approuver" (Administrator) on a bundle's article page sets the article `active` but leaves its
  sheet `draft` (`core.records.approve`; "Valider" does both). Fix before deploy.

**Next:** step 12.

## Update 3.3, step 12: fixes and checks (28/12/2026)
324 tests pass on SQLite and PostgreSQL 16; `mypy .` is clean again (mypy 2.5.0, django-stubs
6.1.4; the 26 errors are gone); no missing migration.

**Fixes asked by the client**
- "Approuver" on a bundle article also activates its draft sheet (`core.records.approve`).
- The Admin now edits former codes, layout variants, order entries (the entry), unblockings (the
  reason) and hidden notices (`core.admin_base.AppWrittenAdmin`, `cutting/admin_effects.py`).
  Adding stays with the application. Who and when stay read-only, as on approvals.
- "Smart notifications" (our reading): the edit page says what depends on the record; after a
  change, which former-code notices disappear or appear, and what would refuse a release.
- An order entry or unblocking of a **released** plan needs a confirmation tick. The frozen plan
  is not written; a reprint shows the new unblock reason (the old one stays in the journal).
  This goes further than TC-81 ("frozen in the revision"), at the client's request.

**Step 12**
- `PlanRevision.frozen`: the snapshot where one is required (type fix).
- TC-60 to TC-86 each have a test (new: `cutting/tests/test_names.py`, TC-73). TC-80 is tested
  in the engine only.
- Migration rehearsal on PostgreSQL, **not on the live data**: pre-3.3 schema (`core 0003`,
  `cutting 0004`, `estimation 0002`, `refdata 0002`) filled from the seed data with 13 plans,
  an estimate and two client edits, then `python build.py release`. Plans and jobs unchanged,
  244 pages open, a new order calculates, the edited sheet is skipped and listed.
- On deploy, read the log: the lines "à rattacher à la main" / "Entrées PSF non créées" list
  what was skipped. The migration changes SH-E65-CR to 0,20 mm and SH-O65/O70 to ECCS (§6.4).
- Lists, PostgreSQL, 1014 orders, 212 entries, 50 rows a page: orders 0,42 s (350 queries, a
  notice on every row), saved entries 0,19 s (174 queries). Left as is.

**Not checked:** the live database; the five admin edit pages in a browser (step 13).

**Next:** step 13.

## Step 13 (done)
- Side bar groups are dropdowns (`<details>`); the group of the current page opens.
- "À traiter" (Administrator only, `cutting/attention.py`): blocked releases, plans to approve,
  drafts, open register points.
- Browser check (Chromium, 1280 and 390 px): 135 pages and the five admin edit pages, no HTTP or
  JS errors. Fixed: sideways scroll on list pages on phones.
- Minor, left: `/admin/refdata/canformat/<id>/change/` is 84 px too wide at 1280 px.
- Client, 28/12/2026: the workbook takes priority in the seed (register V-03, 06, 08, 43-46, 48).
  It reverses the spec's V-list, TC-67 and TC-85 seed figures. END Ø52 is 13 x 14 = 182 (Ø68).
  Not applied: V-42 (END Ø65 length 82 mm fits no blank; 981.2 kept).
  Seed only: a database already loaded keeps its old figures.
- Fixed: STAGGERED_SCROLL refused a blank smaller than the scroll pitch (END 99: 114 mm), because
  the shifted rows crossed the scroll depth. All rows now move right by the difference; accepted
  layouts are unchanged. **Open:** the scroll outline is drawn from the blank's pitch, not from the
  sheet's real teeth, so any other blank on a scroll sheet needs checking on the drawing.
- Simplified drawing: zoom, pan and hover popovers (`core/static/js/simple.js`); checked in Chromium on a body plan.

## Update 3.4 (29/12/2026): value lists, quick add, sort and filter
Client request (outside the FS): + (popup) and gear (list page) beside selects; sort and
per-column filter on lists and tables. Order: Q1-Q3 first, then T1-T2 (see TODO).

Design
- `refdata.ListValue(list, code, label, base, order, archived)`. `base` says which built-in value
  the calculation follows, so the engine and database checks stay unchanged.
- Steel nature: `Sheet.nature` / `RawMaterial.nature` store the code, which is the PSF digit.
- Profile, rolling direction: the old field keeps the base (`rect`/`scroll`, `length`/`width`);
  a nullable FK holds an added value's name.

### Q1-Q3 done (29/12/2026)
334 tests pass on SQLite. Checked in Chrome (sheet, template and material forms: popups, error,
selection, field hiding). Migration `refdata/0007` (run `migrate`).
- `refdata/lists.py`, `ListValue`, pages `/lists/` (menu "Listes de valeurs").
- `core/quick.py` (registry; `refdata/quick.py`, `estimation/quick.py`), view `/quick/<key>/`,
  tag `{% quick_for %}` used by `refdata/_field.html`, `js/quick.js`. Model forms get the buttons;
  other forms set `quick = True`.
- Gear only (no +): order forms (only templated pairs are offered), estimate demand and pinned
  versions, PSF builder.
- No popup on code dimension / cut reference for Methods while a published catalogue exists
  (published versions are Administrator-only).
- Added values are archived, never deleted; they are not in the Django admin.
- The wizard's coil "Profil" list keeps the two built-in shapes.

### T1-T2 and V done (29/12/2026). Update 3.4 is complete
339 tests pass on SQLite; `mypy .` clean (11 errors left by Q1-Q3 fixed); no new migration.
Not run: PostgreSQL. No migration beyond `refdata/0007`.
- `core/static/js/tables.js` (loaded by `base.html`): sort button on each header (ascending,
  descending, off) and a filter row. Case, accents and decimal comma are ignored.
- `<table data-table>`: in-page table, handled in the browser. Headers without text or with
  `data-nosort` get no control; `data-sort` on a cell gives its sort value (estimate months).
- `<table data-table="server">`: the 16 lists and the journal. Headers carry `data-col`; the view
  passes `columns` to `core.http.paginate`; `core/tables.py` sorts and filters all pages
  (`?sort=-key&f_key=text`). Only the rows and page links are reloaded.
- **A new list column** needs `data-col` in the template and the same key in the view's columns.
- With a sort or filter active, every row is read in Python. Fine for the current sizes; the
  journal grows without limit and would be the first to need a database query.
- `data-confirm` is now handled by delegation, so it holds on reloaded rows.
- No control: compatibility matrix, print pages, result and before/after tables, the unlabelled
  action and "Administration" columns, and the "Exporter" column of Rapports.
- Checked in Chromium: sheet list (sort, filter, reload, top filter), list index, one format
  table, sheet form popup, dark mode, 390 px. Not clicked: estimate detail tables (no data).
- New tests: `core/tests/test_tables.py`.

## Update 3.5, S1-S3: smart raw material search at wizard step 1 (30/12/2026)
354 tests pass on SQLite; mypy has one error, in `core/admin.py:113`, present before this change.
Not run: PostgreSQL. No migration. S4-S10 wait for review.
- GET `/api/v1/materials/search/` (roles that create jobs), `cutting/smart.py`,
  `engine.match.{size_matches,closest_sizes}`, `core/static/js/materials.js`.
- Thickness exact, width within 1 mm, exact width first. Any filter counts as a search, so a
  single answer to thickness alone is selected.
- Proposals (3) keep the chosen form and steel type.
- `quick_add` fills its form from the query string (`?thickness=…&width=…`).
- Filter thickness and width are text boxes taking comma or point (step 1 and the article list).
- "Filtrer" is unchanged (exact width); with the script, the 1 mm search runs again after it.
- Seed data: ECCS coil 870 is 0,16 mm but named "0,19x870mm". Confirm which is right.
- Checked in Chromium (temporary test, removed): 1366 px light, 390 px dark, no script.

## Update 3.5, S4-S10: entries proposed while dimensions are typed (30/12/2026). 3.5 is complete
373 tests pass on SQLite; no migration. Not run: PostgreSQL, a real phone.
- POST `/api/v1/psf/suggest/` (roles that create jobs), `engine.match.{suggest,matching}`,
  `cutting/smart.py`, `cutting.entries.live_check`, `core/static/js/{suggest,codecheck}.js`.
- `psf/check/` also takes the direct entry (no `material`) and returns `fill` on a single exact
  match, `searched` and `can_create` on a new codification.
- Step 2 and direct entry decimals are text boxes; the views store a point (`wizard._points`).
- Choices: a value is proposed when it starts with the text or is within 10 % of it
  (`match.NEAR`); picking completes the box being typed in only when its text begins the value;
  margins "Aucune" left untouched counts as empty; an exact match never refills a box emptied
  by hand.
- Checked in Chromium (temporary test, removed): 1366 px light, 390 px dark with touch.
