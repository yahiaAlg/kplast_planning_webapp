# Backend TODO (one package per step; no templates)

- [x] 1. Models, initial migrations, DB triggers
- [x] 2. Signals (profiles, audit trail, authorship, versioning, catalogue locks)
- [x] 3. Utilities
  - [x] 3a. engine: flan and disc nesting, outline, geometry validation (`python -m unittest engine.tests.test_layouts`)
  - [x] 3b. engine: area balance, quantities, comparison, PSF generate/parse
  - [x] 3c-i. services: permissions, job workflow, snapshots, preview/compare
  - [x] 3c-ii. services: period estimation (`python manage.py test estimation`)
- [x] 4. Forms
  - [x] 4a. core + refdata (`python manage.py test refdata`)
  - [x] 4b. cutting + estimation
- [x] 5. URLs (with view stubs so the project runs)
- [x] 6. Views
  - [x] 6a. auth, dashboard, company information, theme
  - [x] 6b. catalogues, PSF, register, drawings
  - [x] 6c. calculation preview/compare (JSON)
  - [x] 6d. cutting jobs and workflow
  - [x] 6e. outputs: print pages, SVG, CSV, JSON
  - [x] 6f. rates, prices, machines, estimates (with the estimate print page and CSV)
- [x] 7. Admin
- [x] 8. Import/export and seed data
  - [x] 8a. django-import-export resources, article code import (`refdata/resources.py`)
  - [x] 8b. seed data (`python manage.py seed_data`)
- [x] 9. Final settings, tests (TC cases), setup guide
  - [x] 9a. settings, remaining TC cases, French engine errors, `README.md`
  - [x] 9b. type hints (NFR-08)
    - [x] 9b-i. `engine`, `core`
    - [x] 9b-ii. `refdata`
    - [x] 9b-iii. `cutting`
    - [x] 9b-iv. `estimation`
- [x] 10. Templates (Bootstrap 5, GSAP)
  - [x] 10a. base layout, sign-in, dashboard
  - [x] 10b. reference data, PSF
  - [x] 10c. jobs and workflow
  - [x] 10d. estimation
  - [x] 10e. print pages; 403/404/500; company and audit pages

## Compatibility and administration (client request)
- [x] A. Compatibility table, rules (`refdata/compatibility.py`) and matrix page `/compatibility/`
- [x] B. Cascading lists on PSF and other forms, using `compatible_pairs()`
- [x] C. Administrator full create, edit, delete, approve on every model
- [x] D. Verify: tests, type check, browser check, package

## Interactive cutting plan (client request)
- [x] E. Mouse and touch navigation (wheel zoom at cursor, drag, pinch); labels grow with zoom
- [x] F. Drawing colours follow light/dark theme; dimension names on hover and in a legend
- [x] G. Clickable result rows with icons, formula cards, hover tooltips, area colouring
- [x] H. Final checks (SQLite, PostgreSQL, browser, print) and package

- [x] 13. Browser check (see HANDOFF.md)

## Setup
PostgreSQL 15+, then:
    pip install -r requirements.txt
    export DJANGO_DEBUG=1 DB_NAME=cutting DB_USER=cutting DB_PASSWORD=...
    python manage.py migrate
    python manage.py seed_data
    python manage.py createsuperuser

## Update 3.4: value lists, quick add, table sort and filter (client request, 29/12/2026)
Model: the client's K-PLAST screenshots (+ and gear beside selects, "Listes de valeurs", sort and
per-column filters).
- [x] Q1. Value lists: Natures d'acier, Profils, Sens de laminage (model, migration, seed)
- [x] Q2. List pages for them ("Listes de valeurs"): add, edit, archive, restore, usage count
- [x] Q3. Quick-add popup (+) and gear beside every select that holds user data
- [x] T1. Sort and per-column filter on tables inside pages (browser side)
- [x] T2. Same on paginated lists (server side, across all pages)
- [x] V. Tests, type check, browser check, package

Not concerned: fixed program lists (status, strategy, geometry, role, validation), print pages,
the compatibility matrix, label/value result tables.

## Update 3.5: smart detection while typing (client request, 30/12/2026)
Screens: wizard step 1 (raw material), step 2 (dimensions) and direct entry of dimensions.

Rules for every item
- Select or fill automatically only on a single exact match (tolerances of `engine/match.py`).
- A close value is only proposed: the user picks it. Typed values are never overwritten.
- "Not found" says what was searched and offers a create button (only to roles allowed to create).
- The server decides again on submit; without JavaScript the screens work as today.
- Decimal comma and point are both accepted; simplified mode shows Hw per can.

Raw material (step 1)
- [x] S1. Search as the four filters change (no need to press "Filtrer"; keep it as fallback):
      JSON endpoint returning the matching articles.
- [x] S2. One match: select it in "Matière première" and say so. Several: keep the choice empty,
      list only those and show the count.
- [x] S3. No match: "Aucune matière 0,15 × 926 mm", closest thickness/width pairs to pick from,
      and "Ajouter cette matière" with the typed values pre-filled (the quick-add popup, so the
      wizard is not left).

Dimensions (step 2 and direct entry)
- [x] S4. Suggestion engine (`engine/match.py`, pure, tested): rank live entries against a partial
      set of values (prefix of the typed text first, then smallest relative gap), same sheet and
      part first, at most 5.
- [x] S5. JSON endpoint for it that accepts incomplete input (`psf_check` answers 400 until the
      set is complete).
- [x] S6. Suggestion list under Hw, BBL, diameter, can height and sheet length: entry code,
      values, and what differs. Mouse, touch and keyboard (arrows, Enter, Escape).
- [x] S7. Picking a suggestion fills the empty dimension fields, including soudure reserve,
      overlap and cans per blank. A field already typed with another value is shown as a
      difference, with a button to replace it.
- [x] S8. Exact match ("Entrée trouvée"): fill the empty reserve and overlap fields from the entry
      and mark them as auto-filled.
- [x] S9. No candidate ("Nouvelle codification"): explain, and add "Créer cette entrée", which
      continues to the existing check and confirmation steps.

Verification
- [x] S10. Tests (ranking, endpoints, permissions, bundle articles, simplified mode), browser check
      at phone and desktop widths, package.
