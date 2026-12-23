# Handoff: "Découpe" cutting-phase app (Django backend), December 2026

## Continuation prompt (paste into the new session with both zips attached)
/concise
You are a senior Django backend engineer continuing a stepwise build. Attached:
`cutting_phase_app_specs.zip` (requirements, functional spec, design system, images; the binding
specification) and `cutting_phase_step10a_templates_shell.zip` (the code so far). Read
`HANDOFF.md`, `TODO.md`, `README.md` and the spec sections relevant to the next step, run the
tests, then take up the **open front-end items** the client picks and stop. Wait for
"next" before each following step.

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
Engine tests: `python -m unittest engine.tests.test_layouts engine.tests.test_plan`.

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

- Administrator rights (step C, client request; supersedes "never deleted / read-only / published is locked" above for the Admin role only): `core/records.py` (collect, delete, approve), pages `/records/<model>/<pk>/{delete,approve}/`, `{% record_actions %}`. A deletion lists what goes with it; released revisions need a ticked warning. The audit journal stays append-only; a released revision is deletable, never editable. `core_purgelock` + migration `cutting/0004` lift the database lock during a confirmed deletion only. The Admin may edit published catalogue entries, edit submitted/cancelled jobs and approve from Calculated (submission and trial recorded in their name). Accounts with history are protected: deactivate them.
- 112 Django tests pass on SQLite and PostgreSQL 16; mypy clean. Run `python manage.py migrate` (core/0003, cutting/0004).
- Step D re-run (step 20): 112 Django and 15 engine tests, mypy, migrations check, PostgreSQL 16 run, link crawl of 900 pages (no 4xx/5xx, no console error), admin delete and direct approve in Chromium.
- Step E (step 21): wheel zooms at the pointer (the page no longer scrolls while over the plan), drag/pinch pan, double-click enlarge; labels grow with √zoom (13 to 30 px) and slide along their line. `viewport.js`; checked in Chromium.
- Step F (step 22): `--plan-*` tokens recolour the on-screen SVG (exports and print stay light); each dimension is a `.dim` group, named in `drawing.DIMENSION_NAMES`, listed in a legend that highlights it.
- Step G (step 23): `cutting/explain.py` builds the result rows and formula cards from the snapshot only (display figures, nothing saved); `core/static/js/explain.js` shows them, the tooltips and the `data-paint` colouring. Tests in `cutting/tests/test_explain.py` (116 Django tests).
- Step H (step 24): 116 Django tests on SQLite and PostgreSQL 16, 15 engine tests, mypy, migrations check; flan and disc job pages, light/dark, 390 px, pinch (emulated) and plan print checked in Chromium only. No new migration.
- Deployment: `render.yaml` (Render Blueprint, paid web + PostgreSQL + disk) and WhiteNoise for static files. `build.py release` migrates and seeds at start. New settings: `DATABASE_URL`, `DJANGO_MEDIA_ROOT`, `RENDER_EXTERNAL_HOSTNAME`.
