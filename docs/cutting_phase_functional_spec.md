# Metallic Packaging — Primary Cutting Phase Application

## Functional Specification Mini Book

> **Document:** `cutting_phase_functional_spec.md` — Version 3.3, 28/12/2026 (replaces 3.2)
> **Scope:** Phase 1 — **DÉCOUPE** (body flans and circular blanks), plus a read-only **estimation module** for materials, machine time and cost over a period
> **Companions:** `cutting_phase_requirements.md`, `cutting_phase_design_system.md` (both still 2.2; where they differ, this document applies)
> **Precedence applied:** (1) technical drawings for geometry and dimensions, including when they conflict with any other source; (2) the process workbook for the article codes and designations of the products it lists (§4.5), and the PSF workbook for the code structure; (3) process workbook and manufacturing standards for operational data; (4) previous specifications for architecture only.
> **Data status tags:** **[V]** verified on a source drawing or workbook · **[D]** derived by calculation from verified values · **[A]** assumption or unresolved, needs validation (Section 18) · **[S]** secondary: carried over from specification v1.5, whose original document is not in the archive · **[W]** read from `Processus_fabrication_updated.xlsx` (sheet _Feuil2_, corrected 28/12/2026).
> **Images:** drawing screenshots are in the `images/` folder beside this file.

---

## What changes in 3.3

| Change | Where |
| --- | --- |
| Raw material designation is generated: steel type, supply letter `B`/`F`, thickness × width | §6.3, §6.4 |
| Coil side margins (default 0) give the sheet width; their steel is reported | §6.6 (new) |
| Confirmed: only codes `01`–`12` are fixed; an unblocked plan keeps the calculated count | §5.9, §6.5 |
| Workbook corrected for V-03, V-06, V-08 and the thickness of V-46, designations included | §6.4, §18 |
| Confirmed: the designation rule is complete, with the sheet length for a bundle; a percentage margin is the total; bundles have no margins | §6.3, §6.6 |

## What changes in 3.2

| Change | Where |
| --- | --- |
| Soudure: the reserved band and the weld overlap can both be specified | §11.5, §9.5 |
| A declared-count mismatch notifies, offers corrections, and can be unblocked by the Administrator | §6.5 |
| A declared count without part dimensions stays an indication (confirmed) | §6.5 |
| Shifted codes: former codes stay valid, with a notice and an update path; only `01`–`12` are fixed | §5.9 |
| Raw material is picked by designation; its article code is optional until the rule is given | §6.3 |
| Workbook corrected for V-42 to V-45, V-48 and the description of V-46 | §4.5, §18 |

## What changes in 3.1

Client answers of 28/12/2026 to the open points of 3.0.

| Change | Where |
| --- | --- |
| Raw material is its own record with two supply forms: _Bobine_ (coil) and _Fardeau de feuilles_ (bundle of sheets) | §6.3, §10.1 |
| A bundle's pieces per sheet are declared, or estimated through the codification | §6.5 (new) |
| A company numbering rule for raw material articles exists and follows in a later update | §6.3, V-49 |
| Planners add raw material and save `draft` entries (confirmed) | §3 |
| Simplified labels confirmed; the soudure width is added, and the view follows the client's example | §11.5 |
| Dimension codes run to 99, with vacant places and shifting | §5.9 (new), §5.2 |

## What changes in 3.0

| Change | Where |
| --- | --- |
| Raw material is defined first and registered as a catalogue article; cutting starts from it | §6.3, §6.4 |
| A guided, step-by-step production order replaces the free job form | §10.1, §10.2 |
| Each confirmed dimensioning is saved under its PSF code and can be picked again | §5.6 |
| Typed dimensions are checked against saved entries, with a warning and confirmation for new ones | §5.7, §5.8 |
| Two display modes: _Simplifié_ and _Technique_ | §11.5 |
| New roles rights, defaults, rules, register items and tests | §3, §9.5, §12, §14, §18, §19.2 |

Geometry, calculation formulas and estimation are unchanged. Existing section numbers are kept.

---

## Table of Contents

1. Industrial context · 2. Business objectives and scope · 3. Actors and responsibilities · 4. Cutting-product structure · 5. PSF codification · 6. Steel sheet catalogue · 7. Body flan cutting · 8. Circular blank cutting · 9. Cutting calculations · 10. Cutting job workflow · 11. Geometric visualization · 12. Validation and approval · 13. Reports and outputs · 14. Business rules · 15. Consumption rates and prices · 16. Machine specifications · 17. Period estimation · 18. Validation register · 19. Acceptance dataset · 20. Future extension

---

## 1. Industrial Context

### 1.1 From sheet to can part

A metal can is made from thin steel sheets. The first operation, _découpe_, divides a sheet into the parts that later operations form into a can.

| Part | French | Flat shape | What it becomes |
| --- | --- | --- | --- |
| Body flan | _Flan / corps_ | Rectangle | Rolled and welded into the cylinder of a 3-piece can |
| End | _Fond / couvercle_ (END) | Disc | Plain end seamed on the body |
| Easy-open end shell | _Coupelle_ EOE | Disc | Basic end later converted into an easy-open end |
| DRD blank | _Flan DRD_ | Disc | Drawn and redrawn into a one-piece can body |

A rectangle can fill a rectangle almost completely, so body flans lose about 1–2 % of a sheet. Discs cannot: they are **staggered** in rows (_quinconce_, zig-zag) and the sheet itself is sheared with a matching **zig-zag (scroll) edge**, so that about 86–87 % of the steel becomes blanks.

### 1.2 The three kinds of source document

| Kind | Examples | Answers | Use in the application |
| --- | --- | --- | --- |
| Sheet layout / nesting drawing | 202, 211, 300, 401, 837, 628, 65006905, 65006907, page "sheet" of each Soudronic TS | Where each blank sits on the sheet | Geometry, counts, margins |
| Product / forming drawing | 65006904, 65006906, TS pages welding → seaming → EOE | What the formed part must measure | Traceability only; welding page gives Ds, Hw, thickness |
| Manufacturing standard | `fiche norme de fabrication boites.docx` | Sheet, cut size, elements, weights, rejects | Operational defaults; loses to a drawing on conflict |

### 1.3 Cutting workflow on the shop floor

```mermaid
flowchart LR
    S["Sheet of a given PSF dimension"] --> Q{"Blank shape"}
    Q -->|Rectangle| F1["1st cut: n strips"] --> F2["2nd cut: m flans per strip"] --> OUT["Body flans"]
    Q -->|Disc| P["Punching in staggered rows"] --> OUT2["Discs + skeleton"]
```

Scroll-edged sheets are the **input** of disc punching; their outline is part of the sheet geometry. Planning the coil shearing itself is out of scope. **[A]** The plant may coat and print a sheet between shearing and cutting; those operations are not modelled.

---

## 2. Business Objectives and Scope

### 2.1 Objectives

1. Turn a required quantity of blanks into a cutting plan: sheet, layout, pieces per sheet, sheets to issue.
2. Show the plan as a dimensioned technical drawing the operator can check against the machine.
3. Quantify utilization and every lost area, and compare feasible layouts.
4. Generate and validate PSF codes from one versioned catalogue.
5. Trace every number to a drawing, workbook or formula.
6. Let a planner build a production order step by step, starting from the raw material at hand and reusing saved dimensionings.
7. Show the same results in plain terms to a non-technical decision maker.

### 2.2 In scope (first release)

Cutting jobs; 3-piece and 2-piece can formats with their bodies and covers; consumption rates, machine specifications and period estimates of materials, hours and cost; sheet and cutting-product catalogues; calculation engine; flan and disc workspaces; layout comparison; PSF browser and generator; saved plans with versions and approval; reports and exports; reference data with source traceability and the validation register.

Also in scope from 3.0: raw material articles (coils and bundles of sheets), saved PSF entries, the guided production order and the two display modes.

### 2.3 Out of scope

Planning or executing downstream operations (their consumption is only **estimated**), coil shearing optimisation, stock (a raw material article records **what** material exists, not how much is on hand), purchase orders, detailed scheduling and quality inspection.

---

## 3. Actors and Responsibilities

| Role | Responsibility |
| --- | --- |
| Administrator | Users, roles, global settings |
| Methods Engineer (_Bureau des Méthodes_) | Owns sheets, cutting products, layouts, codification; resolves register items; approves plans |
| Cutting Planner | Creates jobs, calculates, compares, submits |
| Purchasing / Costing Officer | Maintains unit prices; runs and exports period estimates |
| Cutting Operator | Reads and prints released plans; records sheets actually cut and rejects |
| Production Manager | Reads everything; approves a non-validated (computed) layout for trial |
| Viewer | Read only |

| Capability | Admin | Methods | Planner | Operator | Manager | Viewer |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Edit reference data and codes | ✔ | ✔ | — | — | — | — |
| Create and calculate jobs | ✔ | ✔ | ✔ | — | — | — |
| Approve and release plans | ✔ | ✔ | — | — | — | — |
| Approve trial of computed layout | ✔ | — | — | — | ✔ | — |
| Record execution | ✔ | — | — | ✔ | — | — |
| View and export | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Register a raw material article | ✔ | ✔ | ✔ ¹ | — | — | — |
| Save a new PSF entry | ✔ | ✔ | ✔ ¹ | — | — | — |
| Validate a raw material or PSF entry, assign new codes | ✔ | ✔ | — | — | — | — |
| Unblock a declared-count mismatch (§6.5) | ✔ | — | — | — | — | — |

¹ Saved as `draft` (shown as _À valider_) until a Methods Engineer or Administrator validates it (confirmed by the client, 28/12/2026).

The Purchasing / Costing Officer can view and export everything and edit only unit prices. Administrator, Methods Engineer, Planner and Manager can run estimates.

---

## 4. Cutting-Product Structure

A **cutting product** is one blank geometry. It is linked to a cutting reference (Section 5.4), a sheet (Section 6) and a validated **layout template** taken from a drawing. A can format only groups its parts; the application does not plan assembly.

Each product record holds: diameter, can height (bodies), blank dimensions, web or trim minima, welding parameters, allowed orientation, supported execution strategies, validated pieces per sheet, and source drawing with revision.

### 4.1 Body flan products

| Internal key | Can (Ø × h) | Ref | Hw (mm) | BBL (mm) | Ds inside (mm) | Drawing (rev) | Flans/sheet | Cans/sheet |
| --- | --- | :---: | ---: | ---: | ---: | --- | ---: | ---: |
| FP-52-73 | 52 × 73 | 01 | 76.7 | 165.54 | 52.4 | TS-00.02.369 (000) | 72 | 72 |
| FP-65-29 | 65 × 29 | 02 | 65.2 (2 × 32.6) | 205.44 | 65.1 | TS-00.02.364 (001) | 52 | 104 |
| FP-73-101 | 73/70 × 101 | 03 | 105.1 | 229.97 | 72.9 | TS-00.02.368 (002) | 36 | 36 |
| FP-73-106 | 73/70 × 106 | 03 | 110.1 | 229.97 | 72.9 | TS-00.02.367 (002) | 36 | 36 |
| FP-99-110 | 99 × 110 | 04 | 114.2 | 312.00 | 99.0 | TS-00.02.370 (000) | 24 | 24 |

All **[V]**. `Hw` = welding height (flan width across the grain); `BBL` = body blank length (becomes the circumference, parallel to rolling). Grade TH550, EN 10202.

### 4.2 Disc products

| Internal key | Type | Ref | Blank Ø (mm) | Web (mm) | Thickness (mm) | Material stated | Drawing | Discs/sheet |
| --- | --- | :---: | ---: | ---: | --- | --- | --- | ---: |
| DP-END-52 | END | 30 | 67.10 | 1.0 | 0.19 | tinplate | 202 | 210 |
| DP-END-65 | END | 31 | 80.60 | 1.0 | 0.20 | tinplate | 211 | 156 |
| DP-END-73 | END | 32 | 88.70 | 1.0 | 0.19–0.20 | tinplate T4 | 300 | 110 |
| DP-END-99 | END | 33 | 115.50 | 1.1 | 0.19–0.20 | tinplate T4 | 401 | 64 |
| DP-DRD-65 | DRD | 20 | 116.00 | 1.2 | 0.17 | DR8 | 628 (P25083JL628) | 48 |
| DP-DRD-83 | DRD | 21 | 150.00 | 1.2 | 0.17 | tinplate DR8 | 837 (P25085JL837) | 42 |
| DP-EOE-65 | EOE | 41 | 82.00 | 1.0 | 0.18 | T-4/T-5 CA | 65006905 | 132 |
| DP-EOE-70 | EOE | 42 | 87.25 | 1.0 | 0.18 | T-4/T-5 CA **[A]** V-14 | 65006907 | 132 |

All **[V]** except where tagged. Refs 40, 43, 44, 45 (EOE 52, 73, 83, 99) exist in the codification but have **no cutting drawing**: they can be catalogued, not released. Identifying the 65006905/07 "shells" as EOE refs 41/42 is **[A]**.

END covers may be tinplate (nature 1, as drawings 202, 211, 300 and 401 state) or ECCS/TFS (nature 2, as the process workbook states). Both are accepted, one sheet record per material (V-36). The nature of an order comes from the raw material selected.

### 4.3 Can formats: bodies, bottoms and tops

A **3-piece can** has a welded body, a bottom and a top. A **2-piece DRD can** is drawn from one disc, so its bottom is part of the body and it takes **one cover only** (the top).

| Format | Type | Capacity | Body | Bottom | Top (cover) | Line speed (cans/min) |
| --- | :---: | --- | --- | --- | --- | ---: |
| 52 × 73 (4 Oz) | 3P | ≈150 ml | FP-52-73 | DP-END-52 | EOE Ø52 (ref 40), bought **[A]** | 600 |
| 65 × 29 (65 g) | 3P | ≈70 ml | FP-65-29 | DP-END-65 | EOE Ø65, DP-EOE-65 | 750 |
| 73/70 × 101 (½H) | 3P | ≈420 ml | FP-73-101 | DP-END-73 | EOE Ø70, DP-EOE-70 | 600 |
| 73/70 × 106 | 3P | ≈435 ml | FP-73-106 | DP-END-73 | EOE Ø70, DP-EOE-70 | 600 |
| 99 × 110 (4/4) | 3P | ≈835 ml | FP-99-110 | DP-END-99 | EOE Ø99 (ref 45), bought **[A]** | 450 |
| DRD 65 × 28.5 | 2P | — | DP-DRD-65 | integral | lid Ø65, type **[A]** | **[A]** |
| DRD 83 × 37.0 | 2P | — | DP-DRD-83 | integral | lid Ø83, type **[A]** | **[A]** |

Every top and bottom has a **source** setting, `stamped` (needs a sheet and a cutting plan) or `bought` (counted in pieces), which an estimate can override. EOE Ø52 and Ø99 have no cutting drawing, so only `bought` is available. DRD can heights come from the budget workbook.

![Top cover interface ND52 EOE (Soudronic technical sheet)](images/lid_nd52.jpg)

*Top cover interface ND52 EOE (Soudronic technical sheet)*

![Top cover interface ND65 EOE (Soudronic technical sheet)](images/lid_nd65.jpg)

*Top cover interface ND65 EOE (Soudronic technical sheet)*

![Top cover interface ND70 EOE (Soudronic technical sheet)](images/lid_nd70.jpg)

*Top cover interface ND70 EOE (Soudronic technical sheet)*

![Top cover interface ND99 EOE (Soudronic technical sheet)](images/lid_nd99.jpg)

*Top cover interface ND99 EOE (Soudronic technical sheet)*

![65006904: Ø65 EOE shell product drawing](images/shell_eoe65.jpg)

*65006904: Ø65 EOE shell product drawing*

![65006906: Ø70 EOE shell product drawing](images/shell_eoe70.jpg)

*65006906: Ø70 EOE shell product drawing*

### 4.4 Future formats and part types

A part has a **role** (body, bottom, top, tab stock), a **flat geometry** (rectangle, disc, other) and a **process** (shear, punch, draw). A new diameter or height with rectangle or disc geometry is added as data: product, sheet, layout template, rates and drawing. A new geometry (for example oval, rectangular-can or conical parts) needs a new nesting strategy in the engine. New formats start as `draft` until a drawing validates them.

### 4.5 Designations and article codes (authoritative) **[W]**

The process workbook sets the name and code of every product (client instruction, 28/12/2026). Both are used **exactly as written**, including wording that looks inconsistent. Every screen, drop-down, title block, print and export shows the article code **and** the designation. The keys `FP-…`, `DP-…` and `SH-…` used in this document are internal references for data and tests and are **never shown**.

| Article | Designation | Height (mm) | Column | Internal key |
| --- | --- | ---: | :---: | --- |
| `D02110111` | Feuille Fer Blanc Nu Corps 3 pieces Ø52 | 73 | D | FP-52-73 |
| `D01110211` | Feuille Fer Blanc Nu Corps 3 pieces Ø65 | 29 | E | FP-65-29 |
| `D05110311` | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 | 106 | F | FP-73-106 |
| `D04110411` | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 | 101 | G | FP-73-101 |
| `D06110511` | Feuille Fer Blanc Nu Corps 3 pièces Ø99 mm | 110 | H | FP-99-110 |
| `D04110411` | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83 | 37 | J | DP-DRD-83 |
| `D06110511` | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø65 | 28.5 | K | DP-DRD-65 |
| `D02110111` | Feuille Fer ECCS Nu Couvercle END Ø99 (401) | — | M | DP-END-99 |
| `D02110111` | Feuille Fer ECCS Nu Couvercle END Ø65 (211) | — | N | DP-END-65 |
| `D02110111` | Feuille Fer ECCS Nu Couvercle END Ø52 (202) | — | O | DP-END-52 |
| `D02110111` | Feuille Fer ECCS Nu Couvercle END Ø73 (300) | — | P | DP-END-73 |
| `D08112412` | Feuille Fer ECCS Nu Couvercle EOE Ø65 (211) | — | R | DP-EOE-65 |
| `D09112432` | Feuille Fer ECCS Nu Couvercle END Ø73 (214) | — | S | DP-EOE-70 |

- A code is **not unique**: `D02110111` names five products, `D04110411` and `D06110511` two each. A product is identified by code and designation together, which are unique across the thirteen lines.
- The two Ø73 bodies share a designation; their height and code tell them apart.
- END lines are ECCS sheets. Tinplate END sheets (V-36) have no workbook line: an order on one is a new entry (§5.8).

---

## 5. PSF Codification

### 5.1 Code structure (nine characters)

| #   | Segment                | Length | Meaning                                                                             |
| --- | ---------------------- | :----: | ----------------------------------------------------------------------------------- |
| 1   | **Family** (_Famille_) |   1    | `D` Cutting (_Découpe_); only value in this release |
| 2   | **Dimension**          |   2    | Sheet size code `01`–`99` (thickness × width × length); places, Section 5.9         |
| 3   | **Nature**             |   1    | `1` Tinplate EN 10202, `2` ECCS / TFS EN 10202                                      |
| 4   | **Reference & Cut**    | 1 + 2  | Reference type (`1` Flan, `2` Disc) followed by a two-digit cut code (Section 5.4)  |
| 5   | **Phase**              |   1    | Cutting phase, value `1`                                           |
| 6   | **Execution**          |   1    | `1` Straight cut, `2` Staggered zig-zag                                              |

### 5.2 Dimension codes and verified use

The label reads _thickness × first × second_. For body sheets it is `SW × SL`; for scroll sheets it is `H × Ws` (height × mean width, Section 8.2), rounded to the millimetre. **[D]**

| Code | Label (mm) | Product on this sheet | Drawing value |
| :---: | --- | --- | --- |
| 01 | 0.15×854×827 | FP-65-29 | 854 × 827 |
| 02 | 0.15×926×1000 | FP-52-73 | 926 × 1000 |
| 03 | 0.16×832×706 | DP-DRD-65 | 832 × 705.6, **t 0.17** (V-08) |
| 04 | 0.16×952×926 | FP-73-101 | 952 × 926 |
| 05 | 0.16×997×926 | FP-73-106 | **996** × 926 (V-03) |
| 06 | 0.17×919×942 | FP-99-110 | 919 × 942 |
| 07 | 0.17×940×910 | DP-DRD-83 | 940 × 909.6 |
| 08 | 0.19×870×899 | DP-END-73 | 870 × 899 |
| 09 | 0.19×870×899 | duplicate of 08 (V-09) | — |
| 10 | 0.19×900×956 | DP-END-52 | 900 × 955.4 |
| 11 | 0.19×935×982 | DP-END-65 | 935 × 981.2, **t 0.20** (V-06) |
| 12 | 0.20×828×935 | DP-END-99 | 828 × 935 |
| 13–99 | vacant | allocated as in §5.9 | — |

### 5.3 Nature, phase, execution

**Nature:** `1` Tinplate EN 10202 (_Fer blanc_), `2` ECCS / TFS EN 10202 (_Fer chromé_). **Reference type:** `1` Flan, `2` Disc. **Phase:** `1` Découpe. **Execution:** `1` _Coupe droite_, `2` _Coupe quinconce zig-zag_.

### 5.4 Cutting references

| Reference type            | Range | Defined codes                                                                                  | Free codes |
| ------------------------- | :---: | ---------------------------------------------------------------------------------------------- | :--------: |
| Flan (`1`) — _Coupe Flan_ | 01–10 | `01` 3 pièces Ø52 mm, `02` 3 pièces Ø65 mm, `03` 3 pièces Ø73 mm, `04` 3 pièces Ø99 mm         |   05–10    |
| Disc (`2`) — _DRD_ blanks | 20–29 | `20` DRD Ø65 mm, `21` DRD Ø83 mm                                                               |   22–29    |
| Disc (`2`) — _END_        | 30–39 | `30` END 52 mm, `31` END 65 mm, `32` END 73 mm, `33` END 99 mm                                 |   34–39    |
| Disc (`2`) — _EOE_        | 40–49 | `40` EOE 52 mm, `41` EOE 65 mm, `42` EOE 70 mm, `43` EOE 73 mm, `44` EOE 83 mm, `45` EOE 99 mm |   46–49    |

A cut code outside the range of its reference type is rejected. Unassigned codes cannot be used until the Methods Engineer defines them in a new catalogue version.

### 5.5 Generation and import

The products of §4.5 keep their workbook code and designation. These codes are **stored, not generated**, and are accepted without the segment check, on screen and on import.

The rules of §5.1 to §5.4 apply to **new** entries only: the system derives the code from dimension, nature, reference type, cutting reference and execution, and builds the designation on the workbook pattern, for example _Feuille Fer Blanc Nu Corps 3 pieces Ø73_ (bodies), _… Corps 2 pieces DRD Ø83_, _Feuille Fer ECCS Nu Couvercle END Ø65_ or _… EOE Ø65_. An imported code that is neither listed in §4.5 nor valid by segment is rejected and listed.

### 5.6 Saved PSF entries (history)

A **PSF entry** is one confirmed dimensioning, kept so it is never typed twice.

| Field | Content |
| --- | --- |
| Article code | Listed products: as in §4.5. New entries: derived (§5.1); empty or _proposé_ while a segment has no code |
| Designation | Listed products: as in §4.5. New entries: §5.5 pattern |
| Raw material | Article of §6.3 used first; a later order may use another article of the same steel type and thickness that gives the same sheet size |
| Part | Type (body, END, EOE, DRD), can diameter, can height (bodies and DRD) |
| Dimensions | Sheet length; flan `Hw`, `BBL` and cans per blank, or blank diameter |
| Layout | Strategy and technical parameters (§9.5), pieces per sheet |
| Origin | `drawing` (seeded from a drawing template) or `manual` |
| Status | `draft` (_À valider_), `active`, `archived` |
| History | Created by and on, validated by and on, last used, number of orders, former codes (§5.9) |

A code **does not contain** the can height or the flan dimensions, and workbook codes repeat (§4.5). Several entries may therefore share one code; an entry is identified by its full set of dimensions, and the list always shows code, designation and height.

The list is searchable by code (current or former), designation, diameter, height and raw material, sorted by last use. Selecting an entry fills every field and goes directly to the quantity step. The thirteen products of §4.5 are loaded as `active` entries with their workbook code and designation.

An entry used by an approved plan is not edited. A correction creates a new entry and archives the old one.

### 5.7 Code check on typed dimensions

A user may type the dimensions instead of picking an entry: steel type, thickness, sheet width and length, part type, can diameter and height, and flan dimensions or blank diameter. The server finds the raw material, derives the code and compares the **full dimension set** with the saved entries, without waiting for the user to ask.

In the comparison, _same material_ means same steel type, thickness and sheet size (after any coil side margins, §6.6). The article, its supply form (coil or bundle) and the margins do not matter. A temper, soudure band or weld overlap that differs from the entry's is shown as a notice and does not change the result (both lie inside `BBL`, BR-05).

Derivation: family `D`; dimension code from thickness × width × length (§5.2); nature from the raw material; reference type from the part shape; cut reference from part type and can diameter (§5.4); phase `1`; execution from the strategy. Can diameter 70 and 73 bodies both use cut `03`.

The first row that applies wins.

| Result | Condition | What the screen does |
| --- | --- | --- |
| **Match** | Same material and part, and every dimension within tolerance | Selects the entry, replaces typed values with the stored ones and says which changed |
| **Close** | Exactly one dimension differs from an entry | Warns: probable typing error; offers _Utiliser cette entrée_ |
| **Same sheet and part, different dimensions** | Same material, sheet size, part type and can diameter as an entry, none matching | Warns: probable typing error or new variant; shows the differences field by field |
| **New** | None of the above | States that the codification matches no existing one: either a mistake or a new PSF entry |

Tolerances **[A]**: thickness exact; sheet width and length ± 1 mm; flan dimensions and blank diameter ± 0.05 mm.

The warning is never only a colour: it names the field, the typed value and the known value. Specific hints are added when they apply:

| Hint | Test **[A]** unless tagged |
| --- | --- |
| Flan length and width swapped | Swapping the two typed values gives a match |
| Mean width and bounding width confused | Typed scroll sheet length is within 1 mm of `B` of a known sheet, not of `Ws` |
| Flan length implausible for the diameter | \|`BBL` − π × can diameter\| > 3 mm (the five drawings give 0.6 to 2.2 mm) **[D]** |
| Flan height implausible for the can height | `Hw / u − h` outside 3 to 5 mm (the five drawings give 3.6 to 4.2 mm) **[D]** |
| END or EOE blank implausible for the diameter | `D − can diameter` outside 14 to 19 mm (the drawings give 15.1 to 17.25 mm) **[D]** |

Hints warn and never block. Geometry validation (§12) still blocks.

### 5.8 New codification

For a **new** result, or a close or same-sheet result that the user keeps as new:

1. The application shows the proposed code segment by segment. A proposed code is never one listed in §4.5. A missing dimension code is proposed by §5.9, a missing cut reference as the next free one in its range; both are marked _proposé_.
2. After calculation it shows the drawing of the new dimensioning (§11.5), labelled _Calculé, non vérifié sur plan_.
3. On confirming the order, a popup (§10.2) asks whether this is really new and not a typo or a gap in technical data.
4. The entry is saved as `draft` and the proposed codes are reserved for it.
5. Validation by the Methods Engineer publishes a new catalogue version: a copy of the current one plus the new codes and any shift of §5.9. Published versions are never edited.

When no place is vacant in a range, the entry is saved without a code: it can be calculated but not released.

### 5.9 Dimension code places and shifting

The client asked for vacant places and a shifting mechanism, so that codes can be pushed apart to insert a new one (28/12/2026). The client confirmed that only `01`–`12` are fixed and that plans keep their printed code; the place rules below are the proposed reading. **[A]**

**Range.** The segment keeps two digits and runs from `01` to `99`. Catalogue v1 uses `01`–`12` (`09` duplicates `08`, V-09).

**Order.** Codes from `13` upward are kept in order of thickness, then first, then second dimension (the label of §5.2).

**Fixed codes** never move: `01`–`12` (PSF workbook, which also covers every code of §4.5). Every other code may move.

**Place given to a new dimension**

| Where it sorts among the codes from `13` upward | Place |
| --- | --- |
| There is none yet | `15` |
| After all of them | highest + 5, which leaves four vacant places |
| Between two with vacant places between them | the middle vacant place, rounded down (between `15` and `20`: `17`) |
| Between two with no vacant place | **shift** |
| Before all of them | middle vacant place from `13` to the lowest; if none, **shift** |

**Shift.** The codes from the later neighbour upward each move up one place, until a vacant place absorbs the last one. The new dimension takes the place freed. Without a vacant place above, the earlier codes move down the same way, never below `13`. If highest + 5 passes `99`, the middle vacant place above the highest code is used.

Example: `15` = A, `16` = B, `17` = C, `20` = D. Inserting X between A and B gives `15` = A, `16` = X, `17` = B, `18` = C, `20` = D.

**When codes move.** A `draft` entry only carries a proposed place; places proposed to other drafts count as occupied. A shift happens only at validation: the Methods Engineer sees every old and new code and every entry and plan affected, then confirms, and a new catalogue version is published.

**Former codes stay valid.** An approved, released or executed plan is never rewritten: it keeps its printed code with its catalogue version. Each moved entry keeps its former codes with their versions, and search finds them marked _ancien code_. A place left by one entry may be taken by another, so a code is read with its catalogue version; a search for a reused code lists both.

**Notice and update.** An order or entry still carrying a former code shows _Code modifié : ancien → nouveau (catalogue vN). L'ancien code reste valable._ and recommends the update:

| Order state | Offered |
| --- | --- |
| Draft, calculated | _Mettre à jour_: the new code replaces the old one |
| Submitted, approved, released | _Transformer_: a new revision with the new code, through the normal approval; a released revision stays in force until the new one is released |
| Executed, cancelled, superseded | Information only |

_Garder l'ancien code_ hides the notice and is recorded; the former code stays visible on the order.

Cut references (§5.4) keep their ranges and take the next free code; they do not shift.

---

## 6. Steel Sheet Catalogue

### 6.1 Sheet record

Internal ID, raw material article (§6.3), coil side margins (§6.6), PSF dimension code (optional until assigned), nature, grade/temper, thickness, edge profile (`rectangular` or `scroll`), width, length; for scroll sheets height `H`, mean width `Ws`, bounding width `B` and scroll depth `d`; rolling direction; area; mass; linked products; source drawing and revision; status `draft`, `active`, `archived`. Two records are never merged because their sizes match.

Area = `SW × SL` or `Ws × H`. Mass = area × thickness × 7,850 kg/m³ (process workbook).

### 6.2 Initial records

| ID | PSF | Profile | Dimensions (mm) | t (mm) | Area (m²) | Mass (kg) |
| --- | :---: | --- | --- | ---: | ---: | ---: |
| SH-B52 | 02 | rect | 926 × 1000 | 0.15 | 0.926000 | 1.090 |
| SH-B65 | 01 | rect | 854 × 827 | 0.15 | 0.706258 | 0.832 |
| SH-B101 | 04 | rect | 952 × 926 | 0.16 | 0.881552 | 1.107 |
| SH-B106 | 05 | rect | 996 × 926 | 0.16 | 0.922296 | 1.158 |
| SH-B99 | 06 | rect | 919 × 942 | 0.17 | 0.865698 | 1.155 |
| SH-E52 | 10 | scroll | H 900, Ws 955.4, B 989.45 | 0.19 | 0.859860 | 1.282 |
| SH-E65 | 11 | scroll | H 935, Ws 981.2, B 1022 | 0.20 | 0.917422 | 1.440 |
| SH-E73 | 08 | scroll | H 870, Ws 899, B 943.85 | 0.19 | 0.782130 | 1.167 |
| SH-E99 | 12 | scroll | H 828, Ws 935, B 993 | 0.20 | 0.774180 | 1.215 |
| SH-D65 | 03 | scroll | H 832, Ws 705.6, B 764.2 | 0.17 | 0.587059 | 0.783 |
| SH-D83 | 07 | scroll | H 940, Ws 909.6, B 985.2 | 0.17 | 0.855024 | 1.141 |
| SH-O65 | — | scroll | H 804.801, Ws 997, B 1038.5 | 0.18 | 0.802387 | 1.134 |
| SH-O70 | — | scroll | H 855.517, Ws 1060, B 1104.125 | 0.18 | 0.906848 | 1.281 |

Dimensions **[V]**; area and mass **[D]**. Where a drawing gives a thickness range, the PSF value inside the range is used.

`SH-O65` and `SH-O70` come from coils of 805 and 856 mm, so their side margins total 0.199 and 0.483 mm.

Chromium-steel END sheets `SH-E52-CR`, `SH-E65-CR`, `SH-E73-CR` and `SH-E99-CR` duplicate the dimensions of the four tinplate END sheets with nature 2 (V-36).

### 6.3 Raw material articles

The raw material is what the plant has or buys. It is its own record, with its own list, form, detail page, status and audit trail, like sheets and products. It is registered **before** any cutting order, in one of two supply forms:

| | _Bobine_ (coil) | _Fardeau de feuilles_ (bundle of sheets) |
| --- | --- | --- |
| Arrives as | A coil of a given steel, thickness and width | Sheets already cut to size |
| Sheet size | Width from the article less the side margins (§6.6); length given at dimensioning | Width and length both on the article |
| Pieces per sheet | From the layout | Declared, or estimated (§6.5) |
| Sheet record (§6.1) | Article + length + edge profile | Created with the article |

| Field | Rule |
| --- | --- |
| Article code | Optional; unique when given. The designation identifies the article (V-49) |
| Supply form | _Bobine_ or _Fardeau de feuilles_, required |
| Designation | Generated from the fields, not typed (rule below) |
| Description | Full purchase wording, for example _EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,15×926_ **[W]** |
| Steel type | Tinplate (nature 1) or ECCS/TFS (nature 2) |
| Temper / grade | For example TH415, TH435, TH550, TH580 |
| Thickness (mm) | Required |
| Width (mm) | Required. Coil or bundle sheet width; gives `SW` (body sheets) or `H` (scroll sheets), for a coil after side margins |
| Sheet length (mm) | Bundle only, required. `SL`, or `Ws` for scroll sheets |
| Edge profile | Bundle only: `rectangular` or `scroll` (with scroll depth `d`) |
| Sheets per bundle | Bundle only, optional. When given, sheets required are also shown as bundles, rounded up **[A]** |
| Declared pieces per sheet | Bundle only, optional, with the part it refers to (§6.5) |
| HS code | Proposed from the steel type: tinplate `7210121000`, ECCS `7210501000` **[W]** |
| Density | 7,850 kg/m³ |
| Status | `draft` (_À valider_), `active`, `archived` |

**Designation rule** (client, 28/12/2026): `type Nu form thickness x width mm`.

| Part | Value |
| --- | --- |
| Type | _Fer Blanc_ (tinplate) or _Fer ECCS_ (ECCS/TFS) |
| `Nu` | Fixed: bare steel **[W]** |
| Form | `B` coil (_bobine_), `F` bundle (_fardeau_) |
| Thickness | mm, at least two decimals, decimal comma |
| Width | mm, decimals only when needed |

A coil reads _Fer Blanc Nu B 0,15x926mm_. A bundle adds its sheet length, _Fer Blanc Nu F 0,15x926x1000mm_, so that two lengths are told apart. The rule is complete (confirmed by the client, 28/12/2026).

Lists and drop-downs show a raw material by its **designation**, never by its article code alone. Supply form is shown beside it, and temper when two articles share a designation.

A `draft` article can be used at once for calculation, with a warning; release needs `active`. A second article with the same supply form, steel type, temper, thickness, width (and length for a bundle) is allowed only after the user has seen the existing one and confirmed.

### 6.4 Initial raw material articles **[W]**

| Designation | Temper | Used for | Sheet length (mm) |
| --- | --- | --- | ---: |
| Fer Blanc Nu B 0,15x926mm | TH550 | Body Ø52 | 1000 |
| Fer Blanc Nu B 0,15x854mm | TH550 | Body Ø65 | 827 |
| Fer Blanc Nu B 0,16x996mm | TH550 | Body Ø73/70 h106 | 926 |
| Fer Blanc Nu B 0,16x952mm | TH550 | Body Ø73/70 h101 | 926 |
| Fer Blanc Nu B 0,17x919mm | TH550 | Body Ø99 | 942 |
| Fer Blanc Nu B 0,17x940mm | TH550 | DRD Ø83 | 909.6 |
| Fer Blanc Nu B 0,17x832mm | TH580 (V-37) | DRD Ø65 | 705.6 |
| Fer ECCS Nu B 0,20x828mm | TH435 | END Ø99 | 935 |
| Fer ECCS Nu B 0,20x935mm | TH415 | END Ø65 | 981.2 (V-42) |
| Fer ECCS Nu B 0,19x900mm | TH415 | END Ø52 | 955.4 |
| Fer ECCS Nu B 0,19x870mm | TH415 | END Ø73 | 899 (V-44) |
| Fer ECCS Nu B 0,18x805mm | TH415 | EOE Ø65 | 997 (V-45) |
| Fer ECCS Nu B 0,18x856mm | TH415 | EOE Ø70 | 1060 (V-45) |

These designations follow the rule of §6.3 and match the corrected workbook.

Tinplate END articles for the sheets of §6.2 are also loaded (V-36). All initial articles are coils (_B_ = _bobine_ in the workbook), so the sheet length column belongs to the sheet record, not to the article. No bundle is loaded at start.

### 6.5 Pieces per sheet on a bundle

The count is given in the workbook's unit (_Nbre flan ou coupe / feuille_, `N × u`), in one of two modes:

| Mode | The user gives | The application |
| --- | --- | --- |
| _Nombre déclaré_ | The count and the part it is for | Stores it and compares it with the computed count |
| _Estimation par codification_ | A PSF code or saved entry, or else the part dimensions | Computes the count on this sheet size |

A code does not contain the part dimensions (§5.6), so the estimate uses the saved entry behind it; when several entries share the code, the user picks one by designation and height.

- The calculation always uses the computed layout count (BR-12).
- A declared count equal to it is shown as confirmed.
- A different declared count is shown beside it with a warning and blocks release.
- With a declared count and no part dimensions, the sheets required are shown as an indication labelled _Déclaré, non vérifié_: no drawing, no saved entry, no order.

**Resolving a mismatch.** A notice on the order and on the article, shown to Planners and Methods until resolved, gives both counts and three actions:

1. _Corriger le nombre déclaré_, by a user allowed to edit the article.
2. _Corriger les dimensions_ of the order.
3. _Ajouter l'entrée correspondante_: an entry whose dimensions and technical parameters give the declared count. The application checks that they do before clearing the warning, and saves it through §5.8. When the dimensions are unchanged and only the layout differs (trims, margins), it is a **layout variant** of the existing entry, attached to that bundle article: same code, its own parameters, used by orders on that article.

**Unblocking.** Only the Administrator can release despite the mismatch. A reason is required, written to the audit log and printed on the plan. The confirmation shows the sheets required at both counts; the plan keeps the calculated count (confirmed by the client, 28/12/2026). The unblocking covers that revision only. **[A]**

### 6.6 Coil side margins

The strip cut from each side of a coil before it becomes sheets. It is set on the sheet (with its length), not on the article, so one coil can be trimmed differently. It defaults to **0**.

| Mode | The user gives | Sheet width (coil width `W`) |
| --- | --- | --- |
| None (default) | Nothing | `W` |
| Percentage | `p` % of `W` in total, split equally between the sides | `W × (1 − p/100)` |
| Both sides | One value `m`, cut on each side | `W − 2m` |
| Each side | Left `mL` and right `mR` | `W − mL − mR` |

Margins are not negative and must leave a positive width. Values are held to 0.001 mm. Bundles have none: their sheets arrive at size. The percentage split and this bundle rule are confirmed by the client (28/12/2026).

**Steel used.** Coil steel = sheets × `W` × sheet length × `t` × 7,850 kg/m³, with `Ws` as the length of a scroll sheet. Margin scrap = coil steel − sheets × sheet mass. Both appear on the order, the job summary and the estimate, outside the sheet area balance of §9.2. With no margins the figures are unchanged.

---

## 7. Body Flan Cutting

### 7.1 Geometry taken from the drawings

- The sheet is cut into `n` strips of width `Hw` across the sheet width `SW`, then each strip into `m` flans of length `BBL` along the sheet length `SL`. Cutters = `(n+1) + (m+1)`.
- **Rolling direction is parallel to `SL` and to `BBL`.** Flans are **never rotated** to gain pieces.
- Shear cuts have **no web** between adjacent flans.
- `T1` and `T2` are **minimum trims per side** across width and along length. Surplus goes to the opposite side.
- Printer register points are annotations outside the cutting calculation.

| Product | n × m | T1 / T2 min | Width residual | Length residual | Cutters |
| --- | :---: | :---: | ---: | ---: | :---: |
| FP-52-73 | 12 × 6 | 2.5 / 3 | 5.60 | 6.76 | 20 |
| FP-65-29 | 13 × 4 | 3 / 2.5 | 6.40 | 5.24 | 19 |
| FP-73-101 | 9 × 4 | 2.5 / 3 | 6.10 | 6.12 | 15 |
| FP-73-106 | 9 × 4 | 2.5 / 3 | 5.10 | 6.12 | 15 |
| FP-99-110 | 8 × 3 | 2.5 / 3 | 5.40 | 6.00 | 13 |

Residual = total of both sides. All five counts are reproduced by `n = ⌊(SW − 2·T1)/Hw⌋` and `m = ⌊(SL − 2·T2)/BBL⌋`. **[D]**

### 7.1.1 Body drawings

#### 52 × 73

![TS-00.02.369: sheet layout, 52 × 73](images/sheet_52x73.jpg)

*TS-00.02.369: sheet layout, 52 × 73*

![TS-00.02.369: welding dimensions, 52 × 73](images/weld_52x73.jpg)

*TS-00.02.369: welding dimensions, 52 × 73*

#### 65 × 29

![TS-00.02.364: sheet layout, 65 × 29](images/sheet_65x29.jpg)

*TS-00.02.364: sheet layout, 65 × 29*

![TS-00.02.364: welding dimensions, 65 × 29](images/weld_65x29.jpg)

*TS-00.02.364: welding dimensions, 65 × 29*

#### 73/70 × 101

![TS-00.02.368: sheet layout, 73/70 × 101](images/sheet_73x101.jpg)

*TS-00.02.368: sheet layout, 73/70 × 101*

![TS-00.02.368: welding dimensions, 73/70 × 101](images/weld_73x101.jpg)

*TS-00.02.368: welding dimensions, 73/70 × 101*

#### 73/70 × 106

![TS-00.02.367: sheet layout, 73/70 × 106](images/sheet_73x106.jpg)

*TS-00.02.367: sheet layout, 73/70 × 106*

![TS-00.02.367: welding dimensions, 73/70 × 106](images/weld_73x106.jpg)

*TS-00.02.367: welding dimensions, 73/70 × 106*

#### 99 × 110

![TS-00.02.370: sheet layout, 99 × 110](images/sheet_99x110.jpg)

*TS-00.02.370: sheet layout, 99 × 110*

![TS-00.02.370: welding dimensions, 99 × 110](images/weld_99x110.jpg)

*TS-00.02.370: welding dimensions, 99 × 110*

### 7.2 Welding-reserved zone

Three distinct notions; they must not be confused.

| Notion | Value | Meaning | Effect |
| --- | --- | --- | --- |
| **Welding-reserved zone** (_stenciling_) | **2.5 ± 0.5 mm** at **each end of BBL**, over the full `Hw` **[V]** | Strip kept free of lacquer and print so the edges can be welded | Drawn and hatched on every flan; **inside** `BBL`; its area is reported |
| **Weld overlap** | ≈ **0.45 mm** **[D]** | Two ends lapped in the weld: `O = BBL − π·(Ds + t)` gives 0.445–0.451 on all five drawings | Information line inside the zone; configurable; **never added** to `BBL` |
| **Weld tail** `Wt` | max 0.2 mm **[V]** | Permitted step of the weld ends on the **welded cylinder**, a quality tolerance like cocked body `Cb` | None on the flat flan |

The overlap formula assumes the circumference is measured at mid-thickness; no source states the overlap, so it stays unconfirmed (V-19). The former 10 mm "soldering overlap" is withdrawn.

### 7.3 Double-height flans (65 × 29)

The sheet yields 52 flans of 65.2 × 205.44 mm, each carrying a **scoring line** at mid-height (remaining depth 0.05 mm, −0.01) that is parted after welding into two 32.6 mm bodies. The drawing shows the score, not a cut. The catalogue stores `cans_per_blank = 2`; quantities can be entered in cans or blanks.

---

## 8. Circular Blank Cutting

### 8.1 Staggered pattern

For blank diameter `D` and web `g`:

$$p_x = D + g, \qquad p_y = \tfrac{\sqrt3}{2}\,p_x$$

Three neighbouring centres form an equilateral triangle (60°). Row `i = 0 … R−1`, blank `k = 0 … C−1`:

$$y_i = m_t + \tfrac D2 + i\,p_y, \qquad x_{ik} = m_s + \tfrac D2 + k\,p_x + \begin{cases}p_x/2 & i \text{ even}\\0 & i \text{ odd}\end{cases}$$

`m_t` = top margin, `m_s` = side margin, origin = top-left of the bounding rectangle. The first (top) row is shifted right on every drawing.

### 8.2 Scroll-edged sheet

Both vertical edges are zig-zag, and the right edge is the left edge translated by `Ws`, so consecutive sheets interlock. Hence **area = Ws × H** (65006905 states 802,386.597 mm² = 997 × 804.801).

- Scroll depth `d` ≈ `p_x/2`; bounding width `B = Ws + d`.
- Sloped segments are at 60°, vertical extent `d/√3`; vertical flats measure `p_y − d/√3`, centred on row centres.
- The left edge is at `x = d` beside right-shifted rows and `x = 0` beside left-shifted rows. End flats run to the sheet edge.

This rule reproduces the edge dimensions of drawings 202, 211, 300, 401, 837 and 628 **[D]**. The bottom corners of 65006905/07 differ (V-15).

### 8.3 Validated layouts

| Product | Blanks/row × rows | p_x | p_y | m_s | m_t | Surplus below a bottom margin of m_t | d |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DP-END-52 | 14 × 15 | 68.1 | 58.976 | 1.5 | 1.5 | 4.231 | 34.05 |
| DP-END-65 | 12 × 13 | 81.6 | 70.668 | 1.5 | 1.5 | 3.388 | 40.8 |
| DP-END-73 | 10 × 11 | 89.7 | 77.682 | 1.5 | 1.5 | 1.475 | 44.85 |
| DP-END-99 | 8 × 8 | 116.6 | 100.979 | 1.5 ¹ | 1.5 | 2.650 | 58.0 |
| DP-DRD-65 | 6 × 8 | 117.2 | 101.498 | 1.8 | 2.0 | 1.513 | 58.6 |
| DP-DRD-83 | 6 × 7 | 151.2 | 130.943 | 1.8 | 1.5 | 1.342 | 75.6 |
| DP-EOE-65 | 12 × 11 | 83.0 | 71.880 | 1.0 | 2.0 | 0.000 | 41.5 |
| DP-EOE-70 | 12 × 11 | 88.25 | 76.427 | 1.0 | 2.0 | 0.000 | 44.125 |

¹ Left-shifted rows end 1.8 mm from the right edge.

Drawing annotations preserved on the workspace: exterior-coated face up, feed or punching direction, gripper positions, gauge side and datums.

### 8.3.1 Nesting drawings

![Drawing 202: END Ø52, 210 per sheet](images/nest_end52.jpg)

*Drawing 202: END Ø52, 210 per sheet*

![Drawing 211: END Ø65, 156 per sheet](images/nest_end65.jpg)

*Drawing 211: END Ø65, 156 per sheet*

![Drawing 300: END Ø73, 110 per sheet](images/nest_end73.jpg)

*Drawing 300: END Ø73, 110 per sheet*

![Drawing 401: END Ø99, 64 per sheet](images/nest_end99.jpg)

*Drawing 401: END Ø99, 64 per sheet*

![Drawing 628: DRD Ø65, 48 per sheet (scan mirrored back to readable)](images/nest_drd65.jpg)

*Drawing 628: DRD Ø65, 48 per sheet (scan mirrored back to readable)*

![Drawing 837: DRD Ø83, 42 per sheet](images/nest_drd83.jpg)

*Drawing 837: DRD Ø83, 42 per sheet*

![Drawing 65006905: EOE shell Ø65, 132 per sheet](images/nest_eoe65.jpg)

*Drawing 65006905: EOE shell Ø65, 132 per sheet*

![Drawing 65006907: EOE shell Ø70, 132 per sheet](images/nest_eoe70.jpg)

*Drawing 65006907: EOE shell Ø70, 132 per sheet*

### 8.4 Layout strategies

| Strategy | Execution code | Sheet edge | Status |
| --- | :---: | --- | --- |
| `STAGGERED_SCROLL` | 2 | scroll | Drawing-validated for the products above |
| `STAGGERED_RECT` | 2 | straight | Computed alternative, both orientations |
| `STRAIGHT_GRID` | 1 | straight | Computed alternative (square pitch `D + g`) |

No disc drawing uses a straight layout. Computed alternatives are labelled **Computed — not validated on a drawing** and are released only after approval.

---

## 9. Cutting Calculations

The server engine is the only source of numbers and geometry. It uses decimal arithmetic, millimetres, 0.001 mm storage precision, and rounds percentages to two decimals.

### 9.1 Quantities

With demand `Q` (cans or blanks), reject allowance `τ`, pieces per sheet `N`, pieces per blank `u` (2 for 65 × 29):

$$n_{sheets} = \left\lceil \frac{Q\,(1+\tau)}{N\,u} \right\rceil, \qquad \text{surplus} = n_{sheets} N u - Q, \qquad M = n_{sheets}\, m_{sheet}$$

With `Q` in blanks, `u = 1`. Default `τ` from the manufacturing standard: body 1.25 %; end Ø73 1 %; ends Ø52, 65, 99 0.75 %; DRD and EOE: none given, entered by the user (default 0).

### 9.2 Area balance

Every sheet area must close exactly (tolerance 0.001 mm²).

| Geometry | Categories |
| --- | --- |
| Flan | `product = N·BBL·Hw` (of which welding-reserved `= N·2·2.5·Hw`) + `trim = SW·SL − product` |
| Disc | `product = N·πD²/4` + `skeleton = min(loss, N·(A_cell − πD²/4))` + `edge trim = loss − skeleton` |

`loss = A_sheet − product`; `A_cell = (√3/2)·p_x²` for staggered, `p_x²` for straight. **Utilization** = product / A_sheet. The welding-reserved area stays in the product and is **not waste**.

### 9.3 Feasibility and comparison

A layout is feasible when every blank is inside the usable sheet outline, no two cutting contours are closer than `g`, minimum margins are respected and, for flans, the grain orientation is correct. Alternatives are compared on pieces per sheet, utilization, residual area, sheets required and mass. A layout is called **best among evaluated** only with the list of strategies evaluated; the word _optimal_ is not used.

### 9.4 Packing density reference

| Layout      | Maximum packing density (web $s=0$, infinite sheet) |
| ----------- | :-------------------------------------------------: |
| Square grid |              $\pi/4 \approx 78.5\,\%$               |
| Hexagonal   |         $\pi/(2\sqrt{3}) \approx 90.7\,\%$          |

### 9.5 Default parameters for entries without a drawing

A new entry has no drawing, so the engine uses these defaults. They are visible and editable in _Technique_ mode. **[A]**

| Parameter | Default |
| --- | --- |
| Flan minimum trims `T1` / `T2` | 2.5 / 3 mm |
| Welding-reserved band | 2.5 mm at each end of `BBL` |
| Weld overlap (information) | 0.45 mm, derived (§7.2), unconfirmed (V-19) |
| Cans per blank `u` | 1 |
| Disc web and edge clearance | END and EOE 1.0 mm (Ø99: 1.1); DRD 1.2 mm |
| Disc side and top margins | 1.5 / 1.5 mm |
| Scroll depth `d` | `p_x / 2` |
| Disc strategy | `STAGGERED_SCROLL` |

---

## 10. Cutting Job Workflow

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Calculated: calculate
    Calculated --> Draft: change inputs
    Calculated --> Submitted: submit
    Submitted --> Draft: reject with reason
    Submitted --> Approved: approve
    Approved --> Released: release to shop floor
    Released --> Executed: record actual sheets
    Released --> Superseded: new revision released
    Draft --> Cancelled
```

A cutting job is shown to users as a **production order** (_Ordre de production — découpe_). The diagram above gives its states.

### 10.1 Guided production order

One step per screen, with a progress bar. Going back keeps what was typed; changing the material or a dimension cancels the calculation.

```mermaid
flowchart TD
    A{"Start from"} -->|Saved entry| H["Pick from history"] --> Q
    A -->|New order| M["1. Raw material, coil or bundle: select, or add if missing"] --> D["2. Dimensions"]
    A -->|Type dimensions| D
    D --> C{"3. Code check"}
    C -->|Match| Q["4. Quantity, then confirm calculation"]
    C -->|Warning| F["Correct, use existing, or keep as new"]
    F --> D
    F --> Q
    Q --> V["Drawing and results"]
    V --> O["5. Confirm order"]
    O -->|New entry| P["Popup: really new?"] --> S["Save entry and order"]
    O -->|Saved entry| S
```

| Step | User does | Application does |
| --- | --- | --- |
| 1. _Matière première_ | Selects a coil or bundle article by its designation, or _Ajouter une matière_ | Filters by supply form, steel type, thickness, width; adding returns to this step with the new article selected |
| 2. _Dimensions_ | Chooses part type and can diameter, then sheet length and side margins (coil only) and flan or blank dimensions, with the soudure band and weld overlap for body flans | Shows only the fields for that shape, in the current display mode; a bundle's sheet size is filled and read-only |
| 3. _Codification_ | Reads the result; resolves a warning | §5.7; selects a matching entry automatically |
| 4. _Calcul_ | Enters quantity, unit and reject allowance; _Confirmer et calculer_ | Calculates; **only now** shows drawing and results |
| 5. _Confirmation_ | _Confirmer l'ordre_ | Saves the order, and the entry if it is new |

When typed dimensions match no registered raw material (step 3 reached without step 1), the application offers to add the article with the typed values filled in (width = typed sheet width, no margins); the user chooses coil or bundle.

### 10.2 Confirmation

For a saved entry, confirmation is a short summary: code, material and supply form, pieces per sheet, sheets required (and bundles).

For a new entry, a popup cannot be dismissed by clicking outside it and shows:

- the proposed code and designation, and every typed value;
- the closest saved entry, with differences highlighted;
- a box to tick: _J'ai vérifié ces valeurs sur la fiche technique ou le plan_;
- a field to type again each value that differs from the closest entry, or the flan or blank dimensions when there is none;
- _Corriger la saisie_ (default) and _Enregistrer la nouvelle codification_.

The server repeats the code check on confirmation. If another user saved a matching entry meanwhile, that entry is proposed instead.

### 10.3 After the order

Save, submit, approve, release, then record execution, as in the state diagram. A new entry has a computed layout, so it also needs the Manager's trial approval before submission (§12). Release needs an `active` raw material, an `active` entry, a PSF code and no contradicting declared count, unless the Administrator unblocked it (§6.5). Attaching a source drawing whose count matches makes the layout drawing-validated.

Approval freezes a **snapshot** of inputs, reference versions, engine version, geometry and results. Later reference changes never alter it; recalculation creates a new revision.

---

## 11. Geometric Visualization

Two first-class workspaces, configuration panel on one side and drawing on the other. The renderer draws only the geometry returned by the engine.

### 11.1 Common requirements

SVG in millimetre coordinates; true proportions at every zoom; zoom, pan, fit-to-sheet; dimension lines and labels in mm; sheet origin and axes; legend; title block (article code with its catalogue version, designation, sheet, drawing reference, revision, scale, status); click a blank to see index, row, column, centre or corner coordinates and size; black-and-white readability (patterns, not colour alone).

### 11.2 Flan workspace

Sheet outline with `SW`, `SL`; numbered strips `1…n` and rows `1…m`; cutting lines in sequence; each flan with `Hw` × `BBL`; rolling-direction arrow; welding-reserved bands at both `BBL` ends with their own hatch and a magnified detail showing the 2.5 mm zone and overlap; trim minima and residuals dimensioned; scoring line (dash-dot) on double flans; register points.

### 11.3 Disc workspace

Zig-zag sheet outline and bounding rectangle with `H`, `Ws`, `B`; blanks with centre marks; `Ø`, `p_x`, `p_y`, row offset, web, margins and scroll-edge dimensions; 60° construction detail; skeleton and edge-trim hatches, visibly different; optional hexagonal-cell overlay; straight versus zig-zag shown side by side with their figures.

### 11.4 Permanent answers on screen

Material sheet, product, execution, pattern, pieces per sheet, sheets required, utilized area, reserved area, lost area, data status.

### 11.5 Display modes

Every dimension form, result and drawing has a switch: **_Simplifié_ | _Technique_**. It changes words and level of detail only; numbers, geometry and code are the same. The labels below are confirmed by the client (28/12/2026). The choice is remembered per user. Default: _Simplifié_ for Manager and Viewer, _Technique_ for the others **[A]**.

**_Technique_** is the workspace of §11.1 to §11.4, matching the technical drawings.

**_Simplifié_** uses the terms of the process workbook **[W]**:

| Simplified label | Technical value |
| --- | --- |
| Hauteur boîte | can height |
| Épaisseur | `t` |
| Largeur (feuille) | `SW`; scroll sheet: `H` |
| Largeur (bobine), Marges latérales | §6.6; shown only when a margin is not zero |
| Longueur (feuille) | `SL`; scroll sheet: `Ws` (help text: _longueur moyenne, sans les dents_) |
| Densité d'acier (kg/m³) | 7,850 |
| Surface feuille (m²) | area (§6.1) |
| Poids feuille (kg) | mass |
| Dimension flan : Longueur | `Hw / u` |
| Dimension flan : Largeur | `BBL` |
| Largeur de soudure (bande réservée) | Welding-reserved band at each end of `BBL`, default 2.5 mm **[V]**; body flans only |
| Recouvrement de soudure | Weld overlap, default 0.45 mm **[D]**, unconfirmed (V-19); body flans only |
| Coupe circulaire : Diamètre | blank diameter |
| Nbre flan ou coupe / feuille | `N × u` |

- The user can specify both soudure values, in either mode. Neither changes `BBL`, the count or the code. The overlap cannot exceed the band.
- The flan _Longueur_ is the shorter side. This follows the workbook and must not be "corrected" in the interface.
- For 65 × 29, simplified mode shows 32.6 mm and 104; technical mode shows 65.2 mm (2 × 32.6) and 52. The simplified drawing labels the score line _coupé en 2 après soudure_.
- The simplified drawing shows the sheet outline, the pieces, the soudure bands, the waste (_Chute_), the two sheet dimensions, the dimensions of one piece, both soudure values and the count. The overlap is too thin to draw at sheet scale and is shown in a magnified detail. The drawing hides trims, pitches, margins, cut order and construction lines.
- The view follows the client's example (screenshots of another application, a guide to the idea and not to its figures): order parameters on one side; the drawing; beside it large figures; below it a legend (_Matière nette_, _Soudure_, _Chute_); a button to download the image. Touching a piece shows its number and size.
- The figures are pieces per sheet, _Matière nette_ %, _Soudure_ % (body flans), _Chute_ % (skeleton and edge trim together for discs) and waste per sheet in kg. _Matière nette_ + _Soudure_ is the utilization of §9.2; with _Chute_ the three make 100 %. Under _Soudure_, _dont recouvrement_ % (`N` × overlap × `Hw` / sheet area) is given as a part of it.
- Below, one table in the workbook's row order (both soudure values after the flan), then sheets required, total mass and utilization (_Matière utilisée_).
- Warnings and data status stay visible, in plain words: _Vérifié sur plan technique_, _Calculé, non vérifié sur plan_, _À valider par le bureau des méthodes_.
- Printing uses the mode on screen and names it. CSV and JSON exports stay technical.

---

## 12. Validation and Approval

| Level | Check | Failure |
| --- | --- | --- |
| Input | Active references, compatible nature and thickness, `Q > 0`, side margins leaving a positive sheet width | Blocking |
| Geometry | Containment, no overlap, web, margins, grain, area closure | Blocking |
| Template | Count equals the drawing count | Blocking for a drawing-validated layout |
| Code | New entry: segments valid and dimension matches sheet. Listed product (§4.5): workbook code | Blocking for release if no code |
| Source | Open register item touching the job | Warning shown on plan and print |
| Code check | Typed dimensions match no saved entry | Warning; popup confirmation to save |
| Raw material | `draft` article or entry | Warning on calculation; blocks release |
| Declared count | Bundle's declared pieces per sheet differs from the layout | Warning; blocks release unless the Administrator unblocks |
| Former code | Order or entry carries a code moved by a shift | Notice with update offer; never blocking |
| Layout origin | Computed layout | Manager trial approval |

**[A]** A plan without a code may be calculated and saved but not released. The two EOE products now carry their workbook codes, so V-13 no longer blocks them.

---

## 13. Reports and Outputs

| Output | Content | Format |
| --- | --- | --- |
| Cutting plan sheet | Drawing, title block, dimensions, quantities, warnings | PDF (A4/A3), SVG |
| Job summary | Sheets, mass, surplus, utilization, area balance | PDF, CSV |
| Comparison report | Strategies evaluated side by side | PDF |
| Calculation trail | Inputs, formulas, intermediate values, versions | PDF, JSON |
| Period estimate | Materials, hours, load, cost, unpriced lines | PDF, CSV |
| Catalogues and PSF list | Sheets, products, codes, status | CSV |
| Validation register | Open and resolved discrepancies | PDF, CSV |
| Dashboard | Jobs by status, planned sheets and mass, average utilization, open register items | Screen |

Application screens: dashboard; job list; guided production order; raw material articles; saved PSF entries; flan workspace; disc workspace; sheet catalogue; product catalogue; PSF browser and generator; saved plans; settings and reference data; period estimator; rates, prices and machines; calculation and validation reports. French is the default language; all labels are translatable.

For Planners, Operators, Managers and Viewers the menu shows only dashboard, new order (Planner), orders, raw materials, saved entries and reports. The reference and settings screens are grouped under _Référentiel_ for Methods and Administrator. **[A]**

---

## 14. Business Rules

| ID | Rule |
| --- | --- |
| BR-01 | A technical drawing prevails over any other source; the other value is kept in the register. |
| BR-02 | No source conflict is corrected silently. |
| BR-03 | Codification is read from one versioned catalogue, never hard-coded per module. |
| BR-04 | Body flans keep `BBL` parallel to the rolling direction. |
| BR-05 | The welding-reserved zone lies inside `BBL` and is not waste. |
| BR-06 | Sheets required are always rounded up. |
| BR-07 | Scroll sheet area is `Ws × H`; the bounding rectangle is never used for consumption. |
| BR-08 | Released plans are immutable; changes create a revision. |
| BR-09 | Referenced master data are archived, not deleted. |
| BR-10 | Every change, approval, release and export is written to the audit log. |
| BR-11 | The frontend computes no engineering value. |
| BR-12 | Pieces per sheet always come from a validated layout, never from a budget divisor. |
| BR-13 | Rates, prices and machine profiles are versioned with source and effective date; each estimate stores the versions used. |
| BR-14 | A missing price or rate leaves the cost blank and labels the total **partial**; nothing is invented. |
| BR-15 | Reject allowance is applied to sheets and covers; assembly consumables use budget rates per good can. |
| BR-16 | A production order starts from a registered raw material article (coil or bundle), directly or through a saved entry. |
| BR-17 | Each confirmed new dimensioning is saved as one PSF entry; identical dimension sets are never saved twice. A bundle's layout variant (§6.5) belongs to its entry and is not a second one. |
| BR-18 | Entries are matched on the full dimension set, never on the PSF code alone. |
| BR-19 | A new entry is saved only after explicit popup confirmation. |
| BR-20 | Proposed codes become catalogue codes only through validation and a new catalogue version. |
| BR-21 | Drawings and results appear only after the user confirms the calculation. |
| BR-22 | Display mode never changes a value, a code or a warning. |
| BR-23 | Listed products show the workbook article code and designation exactly as written; internal keys are never shown. |
| BR-24 | A bundle article fixes the sheet size; an order cannot change it. |
| BR-25 | Codes `01`–`12` never move; other codes move only through a new catalogue version confirmed by the Methods Engineer. A former code stays valid with its catalogue version; approved revisions are never rewritten. |
| BR-26 | A declared count that differs from the layout blocks release until corrected, or unblocked by the Administrator with a reason. |
| BR-27 | A coil sheet's width is the coil width less its side margins (default 0); margin steel is consumption, reported apart from the sheet area balance. |
| BR-28 | A raw material designation is generated from its steel type, supply form and dimensions. |

---

## 15. Consumption Rates and Prices

Source unless tagged: budget workbook, _Budget 2027_ versions (05/12 and 17/12/2026). Rates are editable reference data.

### 15.1 Sheet coatings and compound

| Applies to | Internal / white varnish | External white | Overprint / gold varnish |
| --- | ---: | ---: | ---: |
| Body sheets (g/m²) | 26 | 22 | 13 |
| End and EOE sheets (g/m²) | 25 | — | 15 |
| DRD sheets (g/m²) | 25 | — | — |

| Joint compound (g per cover) | Ø52 | Ø65 | Ø70 | Ø73 | Ø99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| END (bottom) | 0.042 | 0.054 | — | 0.058 | 0.083 |
| EOE (top, made in plant) | — | 0.054 | 0.058 | — | — |

EOE made in plant also uses 0.054 g of repair varnish per lid and tab strip 0.28 × 49.5 mm at 1 t per 503,347 lids (unit **[A]**). Covers bought finished carry no compound or coating demand.

### 15.2 Assembly consumables per good can (3-piece only)

| Consumable | 73/70 (101, 106) | 65 × 29 | 52 × 73 | 99 × 110 |
| --- | ---: | ---: | ---: | ---: |
| Copper wire Ø1.38 mm (g) | 1.353 | 0.408 | 0.970 | 1.396 |
| Seam powder (g) | 0.106 | 0.032 | 0.076 | 0.110 |
| Seam varnish (g) | 0.027 | 0.009 | 0.027 | 0.027 |
| Thinner (L per kg of seam varnish) | 0.25 | 0.20 | 0.20 | 0.20 |
| Liquid nitrogen (L) **[S]** | 0.000236 | 0.000081 | 0.000195 | 0.000284 |

### 15.3 Packaging per 1,000,000 cans

| Item | 73/70 | 65 × 29 | 52 × 73 | 99 × 110 |
| --- | ---: | ---: | ---: | ---: |
| Wooden pallets (frames: same) | 290 | 75 | 107 | 583 |
| Cardboard layer pads | 3,770 | 2,853 | 1,925 | 6,944 |
| Stretch film (kg) | 109.3 | 27 | 38 | 226 |
| Plastic strapping (m) | 3,248 | 841 | 1,198 | 5,980 |

Top covers carry a 1 % allowance. Welding consumables do not apply to DRD cans; their packaging rates are not given.

### 15.4 Unit prices (DZD; _Budget selon PPI-S2-2026_, 15/10/2026)

| Item | Price | Item | Price |
| --- | ---: | --- | ---: |
| Tinplate, per t | 182,250 | Wooden pallet | 1,050 |
| Copper wire, per kg | 1,768 | Frame | 300 |
| Seam powder, per kg | 1,321 | Layer pad | 57 |
| Seam varnish, per kg | 944 | Stretch film, per kg | 230 |
| Thinner, per unit (kg or L, V-31) | 415 | Strapping, per roll (length not given) | 3,500 |

| Bought cover (per piece) | Ø52 | Ø65 | Ø70/73 | Ø99 |
| --- | ---: | ---: | ---: | ---: |
| Top EOE | 4.20 | 4.50 | 4.55 | 8.50 |
| Bottom END | 2.30 | 3.00 | 3.30 | 5.30 |

No price is given for coatings, compound, nitrogen, ink, TFS, tab strip, energy, labour or machine hours.

---

## 16. Machine Specifications

| Machine | Operation | Limits | Speed | Status |
| --- | --- | --- | --- | :---: |
| Hengli HL-1200BS3 | Coil to sheets, straight or scroll die | Sheet 500–1,200 × 500–1,200 mm; 0.125–0.525 mm; coil ≤ 12 t | ≤ 70 cuts/min; ≤ 56 m/min | [S] |
| Koenig & Bauer MetalStar 4 | Coating and printing | 510×710 to 1,000×1,200 mm; 0.12–0.40 mm | ≤ 8,500 sheets/h | [S] |
| Soudronic / Cepak SGS.120 | Body flan slitting | Width 650–1,150, length 450–1,100 mm; 0.14–0.40 mm; blank height 45–550 mm; 2–20 strips | 5–30 sheets/min; ≤ 150 strokes/min | [S] |
| Can line 73 and 52 | Welding to seaming | — | 600 cans/min | [V] |
| Can line 65 | Welding to seaming | — | 750 cans/min | [V] |
| Can line 99 | Welding to seaming | — | 450 cans/min | [V] |
| EOE shell press | Punching, 6-out zig-zag (65, 70) | — | not given | [V] / [A] |
| END and DRD presses | Punching, drawing | — | not given | [A] |

Line calendar from the budget: 7 h per shift, 2 shifts, 22 days per month, efficiency 80 % (V-30). Each machine holds selectable **rate profiles**, so a measured speed can replace a catalogue maximum.

All sheets of Section 6.2 fit the Hengli and MetalStar ranges, and all body sheets fit the SGS.120. The 65 × 29 format fits because it is slit as a 65.2 mm double blank in 13 strips.

---

## 17. Period Estimation: Materials, Hours and Cost

**Inputs:** months, demand per format and month, cover source (`stamped` / `bought`), and the versions of rates, prices and machine profiles.

**Calculation:**

1. Explode each demand into body, bottom and top.
2. Sheets per part = Section 9.1; mass = sheets × sheet mass, plus coil margin scrap (§6.6).
3. Coatings = g/m² × sheets × sheet area; compound = g × good cans (the budget gives it per can, as for welding consumables).
4. Consumables and packaging = Section 15 rates × good cans.
5. Cost = Σ quantity × unit price valid for the month. Results are **gross requirements** (no stock netting).
6. Hours and load:

$$h_{line}=\frac{Q}{60\,v\,\eta},\quad h_{slit}=\frac{n}{60\,\min(30,\,150/m)},\quad h_{shear}=\frac{n}{60\,\min(70,\,56000/L_{feed})},\quad load=\frac{h}{shifts\times7\times days}$$

`v` cans/min, `η` efficiency, `n` sheets, `m` flans per strip (strokes per sheet, **[A]**), `L_feed` sheet length fed per cut (`SL`, or `Ws` for scroll sheets).

### 17.1 Worked example: one month, 8,000,000 cans 73/70 × 101

Tops bought, bottoms stamped, body τ = 1.25 %, cover allowance 1 %.

| Line | Quantity | Cost (DZD) |
| --- | ---: | ---: |
| Body sheets: 225,000 | 249.127 t | 45,403,322 |
| Bottom sheets: 73,455 | 85.689 t | 15,616,766 |
| Top covers EOE Ø70 | 8,080,000 pc | 36,764,000 |
| Copper wire | 10,824 kg | 19,136,832 |
| Seam powder | 848 kg | 1,120,208 |
| Seam varnish / thinner | 216 kg / 54 L | 203,904 / 22,410 |
| Pallets / frames | 2,320 / 2,320 | 2,436,000 / 696,000 |
| Layer pads | 30,160 | 1,719,120 |
| Stretch film | 874.4 kg | 201,112 |
| **Priced subtotal (partial)** | | **123,319,674** |
| Strapping | 25,984 m | unpriced |
| Body coatings 26 / 22 / 13 g/m² | 5,157 / 4,364 / 2,579 kg | unpriced |
| Bottom coatings 25 / 15 g/m²; compound | 1,436 / 862 kg; 464 kg | unpriced |

| Resource | Hours | Note |
| --- | ---: | --- |
| Can line, 600/min at 80 % | 277.8 | 90 % of 308 h (2 shifts) |
| SGS.120, catalogue maximum | 125.0 | 750 h at the catalogue minimum |
| Hengli, body sheets / bottom sheets | 62.0 / 19.7 | catalogue speeds |

The budget workbook gives 257.68 t of body steel for the same month: it uses 222,222 sheets (no rejects) at 1.1596 kg each.

---

## 18. Validation Register

"Applied" is the value used until the Methods Office decides. The workbook was corrected on 28/12/2026 for V-42 to V-45, V-48 and the description of V-46, then for V-03, V-06, V-08 and the thickness of V-46 (_Feuil2_ F14, K13, N13, S13 with their designations and descriptions, and _Feuil1_ N11). The PSF workbook labels of codes 03, 05 and 11 are unchanged.

| ID | Source and location | Original | Conflicting | Impact | Applied / decision needed |
| --- | --- | --- | --- | --- | --- |
| V-01 | Standard, 73 h101, CORPS _Coupe_ | Hw 104.7 | TS-00.02.368 r002 p.1, p.7: 105.1 | Flan size, trim | Drawing. Revise standard |
| V-02 | Standard, 73 h106, _Coupe_ | 109.7 | TS-00.02.367 r002: 110.1 | Flan size, trim | Drawing. Revise standard |
| V-03 | Standard 73 h106; process Feuil2 F14; PSF code 05 | SW 997 | TS-00.02.367 p.7: 996 | Area, mass, code label | 996, confirmed. Workbook corrected 28/12/2026 |
| V-04 | Standard Ø52, FOND | 932×977, 208 (8×26) | Drawing 202: 900×955.4, 210 | Sheets, mass | Drawing. Retire old layout? |
| V-05 | Standard Ø99, FOND | 885×837, 56 (4×14) | Drawing 401: 828×935, 64 | Sheets, mass | Drawing. Retire old layout? |
| V-06 | Standard Ø65 FOND; PSF code 11 | t 0.19 | Drawing 211: 0.2 | Mass, code | 0.20, confirmed. Workbook corrected 28/12/2026 |
| V-07 | Drawings 300, 401 | 0.19–0.2 range | PSF 08: 0.19; 12: 0.20 | Mass | PSF value in range. Fix nominal |
| V-08 | PSF code 03 | t 0.16 | Drawing 628: 0.17 DR8 | Mass, code label | 0.17. Process workbook corrected 28/12/2026; PSF label of code 03 still 0.16 |
| V-09 | PSF D-Découpe B23, B24 | 08 = 0.19×870×899 | 09 identical | Ambiguous code | 08 used. Define 09 |
| V-10 | Process Feuil2 G10 | `D04110411` (ref 04 = Ø99) | Sheet and name are Ø73/70 h101 | Wrong product code | Client instruction 28/12/2026: workbook code used as written |
| V-11 | Process Feuil2 H10 | `D06110511` (ref 05 unassigned) | Name is Ø99 (ref 04) | Invalid code | Client instruction 28/12/2026: workbook code used as written |
| V-12 | Process Feuil2 F11, G11 | "Ø73/1/70" | Drawings: 73/70 | Designation text | Client instruction 28/12/2026: workbook designation used as written |
| V-13 | PSF dimensions; 65006905/07 | No 0.18 mm entry | 804.801×997 and 855.517×1060 | No PSF code | Client instruction 28/12/2026: workbook codes used; no dimension code is needed for release |
| V-14 | 65006907 material box | "STELL" | 65006906: T-4/T-5 CA | Nature unknown | Confirm tinplate or TFS, also for Ø65 |
| V-15 | 65006905 / 07 bottom corners | 71 / 74 | Periodic profile 66.96 / 71.101 | Corner outline, not count | Periodic profile. Obtain die drawing |
| V-16 | Drawing 401 | Scroll depth 58.0, margin 1.8 | Half pitch 58.3, margin 1.5 elsewhere | Outline | Drawing values kept. Confirm die |
| V-17 | TS-00.02.367/368 p.7, SL | 926 mm | Inch shown 39.2126 / 37.4803 (should be 36.457) | None in mm | mm. Ask supplier to correct |
| V-18 | Standard Ø52 title | Ø 52.6 | TS-00.02.369: Ds 52.4 | Overlap derivation | Drawing |
| V-19 | All sources | Weld overlap not stated | Derived ≈ 0.45 | Information only | Confirm with welding settings |
| V-20 | Drawing 628 | Handwritten: replaces Ø113, 12/03/2026; scan mirrored | — | Currency of drawing | Confirm still in force; rescan |
| V-21 | Uploaded archive | "modifie" and "modifiée" PDFs | Byte-identical | None | Keep one copy |
| V-22 | Budget 2027, 65 g sheets | Q / 130 | Drawing: 104 cans per sheet | **Sheets 20 % short** | Drawing. Correct the budget |
| V-23 | Budget 2027, 4 Oz sheets | Q / 60 | Drawing: 72 per sheet | Sheets 20 % over | Drawing. Correct the budget |
| V-24 | Budget sheet masses | 65 g 1.038 kg; 73 1.1596 kg | Drawings: 0.832; 1.107 (h101) | Tonnage | Computed from drawing |
| V-25 | Budget cover and DRD masses | END65 1.368; DRD65 0.737; EOE70 1.353 kg | Drawing thickness: 1.440; 0.783; 1.281 | Tonnage | Computed from drawing; confirm t |
| V-26 | Compound, EOE 65/70 | Budget 0.054 / 0.058 g | v1.5: 0.083 g | Compound demand | Budget |
| V-27 | Packaging rates | Budget 99: 6,944 pads, 226 kg film, 5,980 m | v1.5: 6,993, 207, 6,527 | Cost | Budget |
| V-28 | 4 Oz seam varnish; 99 copper | 0.027 g; 1.396 g | v1.5: 0.021; 1.389 | Small | Budget |
| V-29 | Strapping price | 3,500 per roll, 102 rolls for differing metres | Roll length absent | Cannot price | Give metres per roll |
| V-30 | Line efficiency | Header 85 % | Formula 80 % | Hours and load | 80 % (formula) |
| V-31 | Thinner | Quantity in L | Price table says kg | Cost | Confirm unit |
| V-32 | Nitrogen | Absent from budget | v1.5 rates | Completeness | Confirm still consumed |
| V-33 | DRD covers, EOE Ø52/Ø99 | Cover type and supply not stated | — | Cover demand | Confirm |
| V-34 | TS-00.02.367 p.7, title block | Mass 1.14 kg | 996 × 926 × 0.16 at 7,850 kg/m³ = 1.158 kg | About 1.6 % on tonnage | Computed. Confirm nominal thickness |
| V-35 | 65006905 / 07, derived outline | Web 1.0 mm | Smallest blank-to-edge clearance on the rebuilt periodic profile is 0.75 mm | Die edge quality | Confirm against the die drawing (with V-15) |
| V-36 | Drawings 202–401; Feuil2 M5–P7 | END in tinplate | Workbook: ECCS/TFS | PSF nature, price | Resolved 23/12/2026: both allowed, one sheet per material |
| V-37 | Feuil2 J7, K7 | DRD temper DR8 (drawings 628, 837) | DRD65 TH580; DRD83 TH550 | Purchased grade | Drawing values kept. Confirm |
| V-38 | Rates MM 02 and Budget 2027 | MM 02 packaging rates | Budget 2027 | Demand | Budget 2027 from 17/12/2026 |
| V-39 | Feuil2 J10, K10 | DRD sheets coded `D04110411`, `D06110511` | Body codes | Wrong codes | Client instruction 28/12/2026: workbook code used as written |
| V-40 | Feuil2 M10–P10 | All four END sheets coded `D02110111` | That is the Ø52 body | Wrong codes | Client instruction 28/12/2026: workbook code used as written |
| V-41 | Feuil2 R10, S10 | `D08112412`, `D09112432` | Flan type, unassigned cut 24, phase 3 | Invalid codes | Client instruction 28/12/2026: workbook code used as written |
| V-42 | Feuil2 N15 | Length 82 mm | 981.2 mm | Sheet mass 0.114 instead of 1.368 kg | 981.2. Workbook corrected 28/12/2026 |
| V-43 | Feuil2 O21 | Blank Ø68 | Drawing 202: 67.10 | At Ø68 only 182 pieces fit, not 210 | 67.10. Workbook corrected 28/12/2026 |
| V-44 | Feuil2 P13 | t 0.16 | P7 and dimension code 08: 0.19 | Mass 0.982 instead of 1.167 kg | 0.19. Workbook corrected 28/12/2026 |
| V-45 | Feuil2 R15, S15 | Length 1039, 1105 (bounding width `B`) | `Ws` 997, 1060 | Area and mass about 4 % high | `Ws` (BR-07). Workbook corrected 28/12/2026 |
| V-46 | Feuil2 S6, S7, S11, S13 | 0.19×856, named _END Ø73 (214)_ | S7 says ×870; values are EOE Ø70, drawing 65006907 at 0.18 | Material and name | Client instruction 28/12/2026: workbook designation as written; dimensions from drawing 65006907. S7, S6 and S13 corrected to 0.18 × 856 on 28/12/2026 |
| V-47 | Feuil2 R11 | EOE Ø65 cites drawing 211 | 211 is END Ø65; EOE is 65006905 | Traceability | Client instruction 28/12/2026: workbook designation as written; drawing reference 65006905 |
| V-48 | Feuil2 J12, K12 | DRD heights 37.5, 29 | §4.3: 37.0, 28.5 | Entry identity | §4.3 values. Workbook corrected 28/12/2026 |
| V-49 | Feuil2 row 5 | Raw material article codes empty | Client 28/12/2026: a company rule exists | Codes not checked | Designation rule of §6.3 (complete); code optional |

Open questions: Are the Soudronic and supplier layouts all in production? Is a straight disc layout used on any press? Which layouts exist for EOE refs 40, 43, 44, 45?

---

## 19. Acceptance Dataset

The engine must reproduce these values. Counts are exact; utilization ± 0.01 point.

| Product | Pieces/sheet | Utilization % | Alternative: staggered rect | Alternative: straight |
| --- | ---: | ---: | ---: | ---: |
| FP-52-73 | 72 | 98.72 | — | — |
| FP-65-29 | 52 (104 cans) | 98.62 | — | — |
| FP-73-101 | 36 | 98.70 | — | — |
| FP-73-106 | 36 | 98.83 | — | — |
| FP-99-110 | 24 | 98.78 | — | — |
| DP-END-52 | 210 | 86.36 | 203 | 182 |
| DP-END-65 | 156 | 86.76 | 150 | 132 |
| DP-END-73 | 110 | 86.91 | 105 | 90 |
| DP-END-99 | 64 | 86.61 | 60 | 56 |
| DP-DRD-65 | 48 | 86.41 | 44 | 42 |
| DP-DRD-83 | 42 | 86.80 | 39 | 36 |
| DP-EOE-65 | 132 | 86.88 ³ | 127 | 108 |
| DP-EOE-70 | 132 | 87.03 ³ | 127 | 108 |

³ Drawings print 86.87 % and 87.02 % (truncated). Alternatives **[D]** use a rectangle `Ws × H` and the same web and margins.

**Example.** 1,000,000 bodies 73/70 h101, τ = 1.25 %: `⌈1,012,500 / 36⌉ = 28,125` sheets, 31.14 t, surplus 12,500 blanks.

---

### 19.1 Estimation test

The inputs of Section 17.1 with the stated rate and price versions must return 225,000 body sheets, 73,455 bottom sheets, 10,824 kg of copper and a priced subtotal of 123,319,674 DZD (± 1 DZD per line), labelled partial.

### 19.2 Guided production order tests

| ID | Given | Expected |
| --- | --- | --- |
| TC-60 | Add a tinplate TH550 coil, 0.15 × 926 | _Fer Blanc Nu B 0,15x926mm_ generated; HS `7210121000` proposed; saved `draft`; selected in step 1 |
| TC-61 | Add an article with an existing article code | Refused |
| TC-62 | Tinplate 0.16, 952 × 926, body Ø73, h 101, flan 105.1 / 229.97 | Entry selected automatically; `D04110411`; 36 pieces |
| TC-63 | Same, flan width 299.97 | Warning naming the field; plausibility hint; not saved without popup |
| TC-64 | Same, the two flan values swapped | Swap hint |
| TC-65 | Same sheet, h 90, flan 94.1 / 229.97 | _Same sheet and part, different dimensions_; 40 pieces; after popup a new entry with proposed code `D04110311` |
| TC-66 | A sheet size with no dimension code, no code yet from `13` upward | Code `15` proposed; `draft`; release refused |
| TC-67 | END Ø52 on 900 × 955.4 with Ø68 | _Close_ warning against 67.10; calculation gives 182, not 210 |
| TC-68 | 65 × 29 in both modes | Simplified 32.6 / 104; technical 65.2 / 52 |
| TC-69 | Switch mode on a result | No value or code changes |
| TC-70 | Dimensions typed but calculation not confirmed | No drawing or result shown |
| TC-71 | Planner confirms a new entry without ticking the box or retyping | Refused |
| TC-72 | Validate a `draft` entry with a proposed code | New catalogue version holds all former codes plus the new one |
| TC-73 | Drop-downs, title block, print and CSV for the thirteen products | Code and designation match §4.5 character for character; no `FP-`, `DP-` or `SH-` key |
| TC-74 | Add a bundle without a sheet length, then with one | Refused; then saved with its sheet record, and step 2 shows the size read-only |
| TC-75 | Bundle 952 × 926 declared 32, entry 73/70 h101 | Both counts shown; calculation uses 36; release refused; notice offers the three actions |
| TC-76 | 73/70 h101 in simplified mode | Band 2,5 and overlap 0,45; _Matière nette_ 96,55 %, _Soudure_ 2,15 % (_dont recouvrement_ 0,19 %), _Chute_ 1,30 %; technical utilization 98,70 % |
| TC-77 | Codes `15` and `20` used; new dimension sorting between them | `17` proposed; nothing moves |
| TC-78 | `15`, `16`, `17` used; new dimension between `15` and `16` is validated | Preview shows `16`→`17` and `17`→`18`; new one takes `16`; `01`–`12` unchanged; a former code is found by search |
| TC-79 | As TC-78, with a released plan on `16` | The entry moves to `17`; the plan still prints `16` with its catalogue version; a notice offers a new revision with `17` |
| TC-80 | Change the band or the overlap on 73/70 h101; then an overlap larger than the band | Count, `BBL` and code unchanged; then refused |
| TC-81 | Unblock the TC-75 order | Administrator with a reason: released, reason printed and audited. No reason, or another role: refused |
| TC-82 | On TC-75, add the matching entry with `T1` = 3.5 mm | 8 × 4 = 32; layout variant with the same code; warning cleared; coil orders still give 36 |
| TC-83 | Save an article without a code, then pick it | Saved; the list shows its designation |
| TC-84 | Generate the designations of the thirteen workbook materials | Each matches row 6 of _Feuil2_ |
| TC-85 | Coil 962 × 0.16, 5 mm each side, sheet length 926 | Sheet 952 × 926; per sheet: coil steel 1.119 kg, sheet 1.107 kg, margin scrap 0.012 kg |
| TC-86 | Coil 962: 1 %; then 4 and 6 mm; then margins of 962 in total | 952.38; then 952; then refused |

---

## 20. Future Extension Strategy

The application is delivered **phase by phase**. Release 1 (Cutting) is itself built in usable increments I0–I6; see `cutting_phase_requirements.md`, Section 15. A later phase is added as a new module without changing released cutting data.

Phases such as _Vernissage_ (PSF `V`), _Impression_ (PSF `I`) and forming can be added as separate modules. They reuse materials, sheets, dimensions and codification, and consume a released cutting plan through a stable read-only interface (plan ID, revision, sheet, blanks, quantities). This release defines **no** calculation, screen or rule for them.
