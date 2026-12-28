# Update 3.3 TODO: guided production order (one package per step; backend first)

Spec: `cutting_phase_functional_spec.md` v3.3. Base code: `cutting_phase_can_planning.zip`
(commit `bd9d08a`). Built so far: N1-N5 (N1 as a data file; see HANDOFF.md). The spec and this
list are updated for v3.3; no 3.x code beyond N1-N5 is written yet.

## 0. Client answers (28/12/2026)
- [x] 0a. The simplified-view screenshots come from another application: an example of the idea
  only (FS §11.5)
- [x] 0b. Raw material comes as _bobine_ or _fardeau de feuilles_ (FS §6.3, §6.5). An article
  numbering rule exists and is provided later
- [x] 0c. A Planner adds raw material and saves `draft` entries
- [x] 0d. Workbook labels confirmed, plus the soudure width
- [x] 0e. Vacant places and shifting for dimension codes (FS §5.9)

- [x] Q1. Both soudure values can be specified: reserved band and weld overlap (FS §11.5)
- [x] Q2. Declared-count mismatch: release blocked, notice with corrections, Admin can unblock
  (FS §6.5)
- [x] Q3. Count without part dimensions: indication only, no order
- [x] Q4. Former codes stay valid, with a notice and an update path (FS §5.9)
- [x] Q5. Raw material is picked by designation; the numbering rule comes later (FS §6.3)
- [x] Q6. Workbook corrected: J12, K12, P13, N15, R15, S15, O21, S7 (V-42 to V-46, V-48).
  V-39 to V-41, V-47: codes and designations kept as written
- [x] Q7. Only `01`–`12` are fixed; plans keep their printed code
- [x] Q8. An unblocked plan keeps the calculated count
- [x] Q9. Workbook corrected: F14, K13, N13, S13 with their designations and descriptions, and
  Feuil1 N11
- [x] Q10 (in part). Designation = type, `Nu`, `B`/`F`, thickness x width; coil side margins
  (FS §6.3, §6.6)
- [x] Q11. The designation rule is complete; the cut-off "and if" was a mistake (FS §6.3)
- [x] Q12. Confirmed: a percentage margin is the total, split equally; bundles have no margins;
  a bundle's designation includes its length (FS §6.3, §6.6)

## Waiting on the client
No open question. The article numbering rule (0b, V-49) comes later; article codes stay
optional until then.

## Deploy now (independent of 3.1)
- [ ] D1. Deploy the current build. The live "Nouveau travail" list still shows `FP-`/`DP-` keys
  (screenshot of 28/12); this code shows the workbook code and designation.

## First: workbook names and codes (can ship on its own, FS §4.5)
- [x] N1. Store article code and designation per **product and sheet** line (code not unique)
- [x] N2. Load the 13 workbook lines, verbatim, on the live (non-empty) database; END lines on the
  `-CR` (ECCS) sheets
- [x] N3. "Nouveau travail": one list of "code — designation" that sets product and sheet together;
  no `FP-`, `DP-`, `SH-` keys in lists, job pages, title blocks, prints, CSV or JSON
- [x] N4. Plans and import take the workbook code as written, without the segment check; released
  plans keep their old code
- [x] N5. Update tests that expect generated codes or the rejection of `D04110411` / `D06110511`
  (`test_plan`, `test_import`, `test_seed`, and others asserting `D11123112`); TC-73

## Backend
- [x] 0x. Update the `raw` wording of SH-B106, SH-D65, SH-E65-CR and SH-O70 in
  `refdata/workbook_lines.json` to the corrected designations (also worth including in D1)
- [x] 1. Models and migrations (`refdata`, `core`)
  - [x] 1a. `RawMaterial` (FS §6.3) with supply form (coil, bundle) and the bundle fields (length,
    edge profile, scroll depth, sheets per bundle, declared count and its part); constraint: a
    bundle has a length. Article code optional, unique when given (several blanks allowed), format
    check in one function for the later rule. `__str__` = designation, supply form, temper if needed.
    `Sheet.raw_material`; data migration linking the 17 sheets to coil articles
  - [x] 1e. Designation generated from the fields (not typed); coil side margins on `Sheet`
    (mode, percentage, left, right; default 0) (FS §6.3, §6.6)
  - [x] 1b. `PsfEntry` (FS §5.6) with a unique fingerprint of its dimension set; holds code and
    designation; former codes with their catalogue version (FS §5.9)
  - [x] 1c. Order-to-entry link table in `cutting` (avoids altering `cutting_planrevision`, whose
    SQLite triggers are lost when the table is rebuilt); `Profile.display_mode`. Also there: Admin
    unblock (revision, reason, who, when) and dismissed code notices. Layout variants on `PsfEntry`
  - [x] 1d. Widen `DimensionCode.code` from `01`–`20` to `01`–`99` (`refdata/models.py`, migration).
    Fixed codes are `01`–`12`. Soudure needs no migration: `CuttingProduct` already has
    `reserve_band` and `overlap_info`
- [x] 2. Data loading that works on a **non-empty** database (`seed_data` refuses one)
  - [x] 2a. Coil raw materials (FS §6.4) and entries for the 13 workbook lines; margins on SH-O65
    (0.100 + 0.099) and SH-O70 (0.242 + 0.241). Done in 1a (migration `refdata/0004`): the
  articles and the margins. Entries: migration `refdata/0006`
  - [x] 2b. Register items V-39 to V-49
- [x] 3. Engine, pure Python (`engine/match.py`)
  - [x] 3a. New entries only: code and designation derivation, next free cut code
  - [x] 3b. Matching (match, close, same sheet and part, new) and tolerances (FS §5.7); steel,
    thickness and sheet size only, never the article or supply form
  - [x] 3c. Hints: swapped values, mean/bounding width, implausible flan or blank size
  - [x] 3d. Default parameters for entries without a drawing (FS §9.5)
  - [x] 3e. Dimension code places and shift, returning the old → new list (FS §5.9, TC-77 to TC-79)
  - [x] 3f. Declared against computed count (FS §6.5, TC-75)
  - [x] 3g. Overlap not larger than the band; overlap share of the area (TC-76, TC-80)
  - [x] 3h. Unit tests TC-62 to TC-67, TC-75 to TC-80, TC-82, TC-84 to TC-86
  - [x] 3i. Designation rule; sheet width from margins (three modes); coil steel and margin scrap
- [x] 4. Services and permissions
  - [x] 4a. Register raw material, Planner included; a bundle creates its sheet record (TC-60,
    TC-61, TC-74)
  - [x] 4b. Save entry: draft `Sheet` (coil only), `CuttingProduct` and computed `LayoutTemplate`,
    reusing the current calculation and job services; repeat the match inside the transaction
  - [x] 4c. Validate entry: publish a new catalogue version copying all codes plus the new one, apply
    a confirmed shift, record former codes; lock rows so two validations cannot take one place
    (TC-72, TC-78, TC-79)
  - [x] 4d. Release also requires `active` material and entry and no contradicting declared count
    (today it checks only the PSF code)
  - [x] 4e. Admin-only unblock with a reason, audit-logged and frozen in the revision (TC-81)
  - [x] 4f. Save a layout variant for a bundle article; orders on that article use it (TC-82).
    Also: order a saved entry on another article of the same size (FS §5.6; TC-75 on 952 × 926)
  - [x] 4g. Notices, derived and not stored: former code on an order or entry, declared-count
    mismatch. Update in place (draft, calculated) or new revision (TC-79)
- [x] 5. Forms, URLs and function views
  - [x] 5a. Five wizard steps with session state and Post-Redirect-Get; changes reset the
    calculation. Coil or bundle at step 1, picked by designation (TC-83); bundle size read-only,
    side margins, soudure band and overlap at step 2;
    "declared" or "estimate by codification" for a bundle
  - [x] 5b. JSON code-check endpoint for live warnings
  - [x] 5c. Server-side confirmation: tick box and retyped values (TC-71)
  - [x] 5d. Raw material and saved-entry screens (Python only)
    - [x] 5d-i. Raw material list, form (fields follow the supply form), detail, validate, archive
    - [x] 5d-ii. Saved-entry list, search (current and former codes) and detail
    - [x] 5d-iii. Validation page with the shift preview (entries and plans affected); layout
      variant validation
  - [x] 5e. Notice actions and the Admin unblock page
    - [x] 5e-i. Former-code notices on job and entry pages and lists; update, transform, keep old code
    - [x] 5e-ii. Declared-count notices on the article page; correct the count, correct the
      dimensions, add the matching entry
    - [x] 5e-iii. Admin unblock page
    - [x] 5e-iv. Correct a saved entry (new entry, old one archived; FS §5.6)
  - [x] 5f. Start by typing dimensions without choosing an article (FS §10.1): find the article,
    else offer to add it with the typed values (after 5d)
- [x] 6. Simplified output (`cutting/drawing.py`, `cutting/explain.py`)
  - [x] 6a. Simplified SVG: flan and disc, same engine geometry, with the soudure bands (the
    engine already returns them as `welding_reserved` zones) and both dimension lines
  - [x] 6b. Workbook-order table with both soudure values, per-can values for double flans (TC-68,
    TC-69); magnified overlap detail
  - [x] 6d. Catalogue version beside the code in title blocks and prints; unblock reason on prints
  - [x] 6e. Coil steel and margin scrap on the order, job summary and estimate
  - [x] 6c. Figures (pieces, net, soudure, waste %, waste kg), legend, piece tooltip, image
    download (TC-76)

## Templates (Bootstrap 5, GSAP)
- [x] 7. Wizard screens with progress bar; history picker; "add raw material" and return
  - [x] 7a. Progress bar, steps 1-3, article form with return to the wizard
  - [x] 7b. Steps 4 and 5 (drawing, results, confirmation)
  - [x] 7c. Typed-dimensions start, bundle count, history picker, links between them
  - [x] 7d. Screens with views but no template: saved entry detail, validate, correct and layout
    variant; raw material list and detail; Admin unblock page
- [x] 8. Code-check notices and new-codification popup (modal, not closable by outside click);
  former-code and count-mismatch notices on lists, order, article and entry pages
- [x] 9. `Simplifié | Technique` switch on forms, results, drawings and print pages; drawing shown
  only after "Confirmer et calculer" (TC-70)
  - [x] 9a. Switch (remembered per user), simplified results and drawing on wizard step 4 and the
    order page, piece number and size on touch, image download, catalogue version on the order page
  - [x] 9b. Dimension forms and their wording: wizard steps 2, 3 and 5, typed dimensions, live check
  - [x] 9c. Print pages use and name the mode on screen (CSV and JSON stay technical)
  - [x] 9d. Saved-entry screens (detail, correct, variant, validate) and bundle count in both modes
- [x] 10. Menu: short list for daily roles, _Référentiel_ group for Methods and Admin

## Finish
- [x] 11. Admin pages for the new models
- [ ] 12. All tests (existing and TC-60 to TC-86), mypy, SQLite and PostgreSQL, migration on a copy of
  the live database
  - [x] 12a. Client fixes: bundle "Approuver"; Admin edits the application-written records
  - [x] 12b. Tests on SQLite and PostgreSQL 16, mypy clean, list timing
  - [x] 12c. Migration rehearsal on a pre-3.3 PostgreSQL database built from the seed data
  - [ ] 12d. Same upgrade on a copy of the live database (waiting for the copy; before deploy)
- [ ] 13. Browser check: both modes, light/dark, 390 px, print; try the simplified flow with a
  non-technical user; the Admin edit pages of 12a
- [ ] 14. Align requirements and design system to 3.3; update `README.md` and `HANDOFF.md`; deploy
