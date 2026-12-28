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
