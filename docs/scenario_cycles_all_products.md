# Full scenario cycles for every product

Run on newly seeded databases through the application’s own views and forms (test client, SQLite), not clicked through in a browser.

Amended on 29/12/2026 for the update 3.4 screens. In headless Chromium, steps 1 to 5 of Parts A to D (13 products, both modes) and of E1 to E4 were replayed: figures match, except E4 (see there). Steps 6 to 9 were not replayed for these.

- **Parts A to D:** all 13 saved entries, each in Technique and Simplifié, from material to execution.
- **Part E:** a new entry for each product type.
- **Sections 5 to 8:** changes, new materials, bundles, code shift and blocking messages. These were run on a separate fresh database, so their order numbers start again at `0001`.

## 1. Fresh database setup

```bash
python3 -m venv .venv && . .venv/bin/activate
cp env.example .env          # DJANGO_DEBUG=1: SQLite
./build.sh                   # installs, migrates, loads the seed data
python manage.py createsuperuser
python manage.py runserver   # http://127.0.0.1:8000/
```

Then, as Administrator, open **Référentiel → Utilisateurs** and create `planner`, `methods`, `manager`, `operator` and `viewer`, each with the matching role.

On an existing database, run `python manage.py migrate` after installing update 3.4 (migration `refdata/0007`).

Starting state: 17 raw materials, 13 saved entries, 35 open points to validate, no orders.

## 2. Modes, roles, life cycle

**Modes.** _Technique_ and _Simplifié_ run the same steps with the same numbers and codes. Only words and level of detail change. Default: _Simplifié_ for Manager and Viewer, _Technique_ for the others. Exports (CSV, JSON) stay technical; printing follows the screen.

| Role          | In these scenarios                            |
| ------------- | --------------------------------------------- |
| Planner       | Creates, calculates, submits                  |
| Methods       | Validates drafts; approves, rejects, releases |
| Manager       | Decides trials of computed layouts            |
| Operator      | Records execution                             |
| Administrator | All of the above, direct approval, unblocking |
| Viewer        | Reads, prints, exports                        |

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Calculated: Calculer
    Calculated --> Draft: change inputs
    Calculated --> Submitted: Soumettre
    Submitted --> Draft: Rejeter
    Submitted --> Approved: Approuver
    Calculated --> Approved: Administrator, direct
    Approved --> Released: Lancer
    Released --> Executed: Enregistrer l’exécution
    Approved --> Draft: new revision
    Released --> Draft: new revision
    Executed --> Draft: new revision
    Draft --> Cancelled: Annuler
```

The guided order (**Nouvel ordre**) has five steps: Matière, Dimensions, Vérification, Quantité, Confirmation. Nothing is saved before **Confirmer l’ordre**, and the saved order is already _Calculated_.

### Screen controls (update 3.4)

- **+ beside a list** opens that record’s form in a popup. **Ajouter** saves it and selects it in the list. It shows only to roles allowed to add: the Planner gets it for raw materials (step 1 of **Nouvel ordre**); Methods and the Administrator also get it for value lists, source drawings, products and other reference records. Dimension codes and cut references are Administrator only once a catalogue is published.
- **Gear** opens the list’s own page in a new tab. Some places have a gear and no +: **Nouveau travail** and **Modifier**, estimate demand and pinned versions, and the PSF builder.
- **Sort:** click a column header to cycle ascending, descending, off.
- **Filter:** type under a header. Case, accents and decimal commas are ignored, and paginated lists search every page. There is none on the compatibility matrix, print pages, result and comparison tables, or action columns.
- **Confirmer:** **Approuver**, **Rejeter**, **Décider de l’essai**, **Enregistrer l’exécution** and **Annuler le travail** open a small form that ends with **Confirmer**. **Calculer**, **Soumettre** and **Lancer** act at once. Validating an entry ends with **Confirmer la validation**.
- **Unit:** on the quantity step, **Unité** opens on _Flans_. Choose **Boîtes** wherever a scenario counts cans.

### Buttons follow role and state

An action that the role or state doesn’t allow normally has no button. The quoted refusals for self-approval and blocked releases do appear on screen.

## 3. Seed reference figures

100,000 cans, each product’s default reject allowance. “Per sheet” is what each mode displays.

| Code      | Product       | Per sheet Tech. / Simpl. | Sheets | Used % | Simplified net / soudure / waste % |
| --------- | ------------- | ------------------------ | ------ | ------ | ---------------------------------- |
| D02110111 | Body Ø52 h73  | 72 / 72                  | 1,407  | 98.72  | 95.74 / 2.98 / 1.28                |
| D01110211 | Body Ø65 h29  | 52 / **104**             | 974    | 98.62  | 96.22 / 2.40 / 1.38                |
| D05110311 | Body Ø73 h106 | 36 / 36                  | 2,813  | 98.73  | 96.58 / 2.15 / 1.27                |
| D04110411 | Body Ø73 h101 | 36 / 36                  | 2,813  | 98.70  | 96.55 / 2.15 / 1.30                |
| D06110511 | Body Ø99 h110 | 24 / 24                  | 4,219  | 98.78  | 97.20 / 1.58 / 1.22                |
| D04110411 | DRD Ø83       | 42 / 42                  | 2,381  | 86.80  | 86.80 / — / 13.20                  |
| D06110511 | DRD Ø65       | 48 / 48                  | 2,084  | 86.41  | 86.41 / — / 13.59                  |
| D02110111 | END Ø99       | 64 / 64                  | 1,575  | 86.61  | 86.61 / — / 13.39                  |
| D02110111 | END Ø65       | 156 / 156                | 646    | 86.76  | 86.76 / — / 13.24                  |
| D02110111 | END Ø52       | 182 / 182                | 554    | 76.87  | 76.87 / — / 23.13                  |
| D02110111 | END Ø73       | 110 / 110                | 919    | 86.91  | 86.91 / — / 13.09                  |
| D08112412 | EOE Ø65       | 132 / 132                | 758    | 83.37  | 83.37 / — / 16.63                  |
| D09112432 | EOE Ø70       | 132 / 132                | 758    | 83.48  | 83.48 / — / 16.52                  |

Codes repeat across products, as in the workbook. Pick an entry by its designation.

## Part A. Corps 3 pièces (3-piece body)

### A1. Ø52 h73: `D02110111`

Saved entry: **Feuille Fer Blanc Nu Corps 3 pieces Ø52**. Product `FP-52-73`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,15x926mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.15                      |
| Largeur (mm)            | 926                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-B52                    |
| Profil                  | Rectangulaire             |
| Longueur / moyenne (mm) | 1000                      |
| Hors tout (mm)          | —                         |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,15x926mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)                   | Technique value | Simplifié value |
| ------------------- | ----------------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce                       | Corps 3 pièces  | Corps 3 pièces  |
| Diamètre            | Diamètre                            | 52.000          | 52.000          |
| Hauteur boîte       | Hauteur boîte                       | 73.000          | 73.000          |
| Longueur de feuille | Longueur (feuille)                  | 1000.000        | 1000.000        |
| Profil              | Profil                              | Rectangulaire   | Rectangulaire   |
| Marges              | Marges latérales                    | Aucune          | Aucune          |
| Hw                  | Dimension flan : Longueur           | 76.700          | 76.700          |
| BBL                 | Dimension flan : Largeur            | 165.540         | 165.540         |
| Boîtes par flan     | Boîtes par flan                     | 1               | 1               |
| Réserve de soudure  | Largeur de soudure (bande réservée) | 2.500           | 2.500           |
| Recouvrement        | Recouvrement de soudure             | 0.450           | 0.450           |

**Step 3, Vérification:** result `match` with `D02110111` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0125). **Confirmer et calculer.**

**Technique results** (strategy `FLAN_GUILLOTINE`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 72         |
| Utilization (%)                   | 98.72      |
| Grid columns (n)                  | 12         |
| Grid rows (m)                     | 6          |
| Cutters                           | 20         |
| Width residual (mm)               | 5.600      |
| Length residual (mm)              | 6.760      |
| Sheets required                   | 1407       |
| Surplus pieces                    | 1304       |
| Total sheet mass (kg)             | 1534.144   |
| Sheet area (mm²)                  | 926000.000 |
| Product area (mm²)                | 914178.096 |
| Welding band (mm²)                | 27612.000  |
| Trim (mm²)                        | 11821.904  |

**Simplifié results** (screen wording, French number format)

| Line                                | Value     |
| ----------------------------------- | --------- |
| Hauteur boîte                       | 73        |
| Épaisseur                           | 0,15      |
| Largeur (feuille)                   | 926       |
| Longueur (feuille)                  | 1 000     |
| Densité d’acier (kg/m³)             | 7 850     |
| Surface feuille (m²)                | 0,926     |
| Poids feuille (kg)                  | 1,09      |
| Dimension flan : Longueur           | 76,7      |
| Dimension flan : Largeur            | 165,54    |
| Largeur de soudure (bande réservée) | 2,5       |
| Recouvrement de soudure             | 0,45      |
| Nbre flan ou coupe / feuille        | 72        |
| Feuilles requises                   | 1 407     |
| Masse totale                        | 1 534,144 |
| Matière utilisée                    | 98,72     |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                               | Simplifié                               |
| ------------------------------------------------------------ | --------------------------------------- | --------------------------------------- |
| Code PSF                                                     | D02110111                               | D02110111                               |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 3 pieces Ø52 | Feuille Fer Blanc Nu Corps 3 pieces Ø52 |
| Matière et forme                                             | Fer Blanc Nu B 0,15x926mm — Bobine      | Fer Blanc Nu B 0,15x926mm — Bobine      |
| Quantité                                                     | 100000 boîtes                           | 100000 boîtes                           |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 72                                      | 72                                      |
| Feuilles requises                                            | 1407                                    | 1407                                    |

**Steps 6 to 9** (orders `CJ-2026-0001` Technique, `CJ-2026-0002` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 1407; flans bons 101304; rebutés 0 | Exécution enregistrée. | Exécuté    |

### A2. Ø65 h29: `D01110211`

Saved entry: **Feuille Fer Blanc Nu Corps 3 pieces Ø65**. Product `FP-65-29`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,15x854mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.15                      |
| Largeur (mm)            | 854                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-B65                    |
| Profil                  | Rectangulaire             |
| Longueur / moyenne (mm) | 827                       |
| Hors tout (mm)          | —                         |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,15x854mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)                   | Technique value | Simplifié value |
| ------------------- | ----------------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce                       | Corps 3 pièces  | Corps 3 pièces  |
| Diamètre            | Diamètre                            | 65.000          | 65.000          |
| Hauteur boîte       | Hauteur boîte                       | 29.000          | 29.000          |
| Longueur de feuille | Longueur (feuille)                  | 827.000         | 827.000         |
| Profil              | Profil                              | Rectangulaire   | Rectangulaire   |
| Marges              | Marges latérales                    | Aucune          | Aucune          |
| Hw                  | Dimension flan : Longueur           | 65.200          | 32.600          |
| BBL                 | Dimension flan : Largeur            | 205.440         | 205.440         |
| Boîtes par flan     | Boîtes par flan                     | 2               | 2               |
| Réserve de soudure  | Largeur de soudure (bande réservée) | 2.500           | 2.500           |
| Recouvrement        | Recouvrement de soudure             | 0.450           | 0.450           |

**Step 3, Vérification:** result `match` with `D01110211` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0125). **Confirmer et calculer.**

**Technique results** (strategy `FLAN_GUILLOTINE`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 52         |
| Utilization (%)                   | 98.62      |
| Grid columns (n)                  | 13         |
| Grid rows (m)                     | 4          |
| Cutters                           | 19         |
| Width residual (mm)               | 6.400      |
| Length residual (mm)              | 5.240      |
| Sheets required                   | 974        |
| Surplus pieces                    | 1296       |
| Total sheet mass (kg)             | 809.997    |
| Sheet area (mm²)                  | 706258.000 |
| Product area (mm²)                | 696523.776 |
| Welding band (mm²)                | 16952.000  |
| Trim (mm²)                        | 9734.224   |

**Simplifié results** (screen wording, French number format)

| Line                                | Value    |
| ----------------------------------- | -------- |
| Hauteur boîte                       | 29       |
| Épaisseur                           | 0,15     |
| Largeur (feuille)                   | 854      |
| Longueur (feuille)                  | 827      |
| Densité d’acier (kg/m³)             | 7 850    |
| Surface feuille (m²)                | 0,706258 |
| Poids feuille (kg)                  | 0,832    |
| Dimension flan : Longueur           | 32,6     |
| Dimension flan : Largeur            | 205,44   |
| Largeur de soudure (bande réservée) | 2,5      |
| Recouvrement de soudure             | 0,45     |
| Nbre flan ou coupe / feuille        | 104      |
| Feuilles requises                   | 974      |
| Masse totale                        | 809,997  |
| Matière utilisée                    | 98,62    |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                               | Simplifié                               |
| ------------------------------------------------------------ | --------------------------------------- | --------------------------------------- |
| Code PSF                                                     | D01110211                               | D01110211                               |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 3 pieces Ø65 | Feuille Fer Blanc Nu Corps 3 pieces Ø65 |
| Matière et forme                                             | Fer Blanc Nu B 0,15x854mm — Bobine      | Fer Blanc Nu B 0,15x854mm — Bobine      |
| Quantité                                                     | 100000 boîtes                           | 100000 boîtes                           |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 52                                      | 104                                     |
| Feuilles requises                                            | 974                                     | 974                                     |

**Steps 6 to 9** (orders `CJ-2026-0003` Technique, `CJ-2026-0004` Simplifié):

| User     | Action                  | Typed                                             | Message                | New status |
| -------- | ----------------------- | ------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                 | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                 | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                 | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 974; flans bons 50648; rebutés 0 | Exécution enregistrée. | Exécuté    |

### A3. Ø73 h106: `D05110311`

Saved entry: **Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70**. Product `FP-73-106`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,16x997mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.16                      |
| Largeur (mm)            | 997                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-B106                   |
| Profil                  | Rectangulaire             |
| Longueur / moyenne (mm) | 926                       |
| Hors tout (mm)          | —                         |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,16x997mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)                   | Technique value | Simplifié value |
| ------------------- | ----------------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce                       | Corps 3 pièces  | Corps 3 pièces  |
| Diamètre            | Diamètre                            | 73.000          | 73.000          |
| Hauteur boîte       | Hauteur boîte                       | 106.000         | 106.000         |
| Longueur de feuille | Longueur (feuille)                  | 926.000         | 926.000         |
| Profil              | Profil                              | Rectangulaire   | Rectangulaire   |
| Marges              | Marges latérales                    | Aucune          | Aucune          |
| Hw                  | Dimension flan : Longueur           | 110.100         | 110.100         |
| BBL                 | Dimension flan : Largeur            | 229.970         | 229.970         |
| Boîtes par flan     | Boîtes par flan                     | 1               | 1               |
| Réserve de soudure  | Largeur de soudure (bande réservée) | 2.500           | 2.500           |
| Recouvrement        | Recouvrement de soudure             | 0.450           | 0.450           |

**Step 3, Vérification:** result `match` with `D05110311` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0125). **Confirmer et calculer.**

**Technique results** (strategy `FLAN_GUILLOTINE`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 36         |
| Utilization (%)                   | 98.73      |
| Grid columns (n)                  | 9          |
| Grid rows (m)                     | 4          |
| Cutters                           | 15         |
| Width residual (mm)               | 6.100      |
| Length residual (mm)              | 6.120      |
| Sheets required                   | 2813       |
| Surplus pieces                    | 1268       |
| Total sheet mass (kg)             | 3261.861   |
| Sheet area (mm²)                  | 923222.000 |
| Product area (mm²)                | 911509.092 |
| Welding band (mm²)                | 19818.000  |
| Trim (mm²)                        | 11712.908  |

**Simplifié results** (screen wording, French number format)

| Line                                | Value     |
| ----------------------------------- | --------- |
| Hauteur boîte                       | 106       |
| Épaisseur                           | 0,16      |
| Largeur (feuille)                   | 997       |
| Longueur (feuille)                  | 926       |
| Densité d’acier (kg/m³)             | 7 850     |
| Surface feuille (m²)                | 0,923222  |
| Poids feuille (kg)                  | 1,16      |
| Dimension flan : Longueur           | 110,1     |
| Dimension flan : Largeur            | 229,97    |
| Largeur de soudure (bande réservée) | 2,5       |
| Recouvrement de soudure             | 0,45      |
| Nbre flan ou coupe / feuille        | 36        |
| Feuilles requises                   | 2 813     |
| Masse totale                        | 3 261,861 |
| Matière utilisée                    | 98,73     |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                    | Simplifié                                    |
| ------------------------------------------------------------ | -------------------------------------------- | -------------------------------------------- |
| Code PSF                                                     | D05110311                                    | D05110311                                    |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 |
| Matière et forme                                             | Fer Blanc Nu B 0,16x997mm — Bobine           | Fer Blanc Nu B 0,16x997mm — Bobine           |
| Quantité                                                     | 100000 boîtes                                | 100000 boîtes                                |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 36                                           | 36                                           |
| Feuilles requises                                            | 2813                                         | 2813                                         |

**Steps 6 to 9** (orders `CJ-2026-0005` Technique, `CJ-2026-0006` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 2813; flans bons 101268; rebutés 0 | Exécution enregistrée. | Exécuté    |

### A4. Ø73 h101: `D04110411`

Saved entry: **Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70**. Product `FP-73-101`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,16x952mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.16                      |
| Largeur (mm)            | 952                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-B101                   |
| Profil                  | Rectangulaire             |
| Longueur / moyenne (mm) | 926                       |
| Hors tout (mm)          | —                         |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,16x952mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)                   | Technique value | Simplifié value |
| ------------------- | ----------------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce                       | Corps 3 pièces  | Corps 3 pièces  |
| Diamètre            | Diamètre                            | 73.000          | 73.000          |
| Hauteur boîte       | Hauteur boîte                       | 101.000         | 101.000         |
| Longueur de feuille | Longueur (feuille)                  | 926.000         | 926.000         |
| Profil              | Profil                              | Rectangulaire   | Rectangulaire   |
| Marges              | Marges latérales                    | Aucune          | Aucune          |
| Hw                  | Dimension flan : Longueur           | 105.100         | 105.100         |
| BBL                 | Dimension flan : Largeur            | 229.970         | 229.970         |
| Boîtes par flan     | Boîtes par flan                     | 1               | 1               |
| Réserve de soudure  | Largeur de soudure (bande réservée) | 2.500           | 2.500           |
| Recouvrement        | Recouvrement de soudure             | 0.450           | 0.450           |

**Step 3, Vérification:** result `match` with `D04110411` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0125). **Confirmer et calculer.**

**Technique results** (strategy `FLAN_GUILLOTINE`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 36         |
| Utilization (%)                   | 98.70      |
| Grid columns (n)                  | 9          |
| Grid rows (m)                     | 4          |
| Cutters                           | 15         |
| Width residual (mm)               | 6.100      |
| Length residual (mm)              | 6.120      |
| Sheets required                   | 2813       |
| Surplus pieces                    | 1268       |
| Total sheet mass (kg)             | 3114.636   |
| Sheet area (mm²)                  | 881552.000 |
| Product area (mm²)                | 870114.492 |
| Welding band (mm²)                | 18918.000  |
| Trim (mm²)                        | 11437.508  |

**Simplifié results** (screen wording, French number format)

| Line                                | Value     |
| ----------------------------------- | --------- |
| Hauteur boîte                       | 101       |
| Épaisseur                           | 0,16      |
| Largeur (feuille)                   | 952       |
| Longueur (feuille)                  | 926       |
| Densité d’acier (kg/m³)             | 7 850     |
| Surface feuille (m²)                | 0,881552  |
| Poids feuille (kg)                  | 1,107     |
| Dimension flan : Longueur           | 105,1     |
| Dimension flan : Largeur            | 229,97    |
| Largeur de soudure (bande réservée) | 2,5       |
| Recouvrement de soudure             | 0,45      |
| Nbre flan ou coupe / feuille        | 36        |
| Feuilles requises                   | 2 813     |
| Masse totale                        | 3 114,636 |
| Matière utilisée                    | 98,7      |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                    | Simplifié                                    |
| ------------------------------------------------------------ | -------------------------------------------- | -------------------------------------------- |
| Code PSF                                                     | D04110411                                    | D04110411                                    |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 | Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70 |
| Matière et forme                                             | Fer Blanc Nu B 0,16x952mm — Bobine           | Fer Blanc Nu B 0,16x952mm — Bobine           |
| Quantité                                                     | 100000 boîtes                                | 100000 boîtes                                |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 36                                           | 36                                           |
| Feuilles requises                                            | 2813                                         | 2813                                         |

**Steps 6 to 9** (orders `CJ-2026-0007` Technique, `CJ-2026-0008` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 2813; flans bons 101268; rebutés 0 | Exécution enregistrée. | Exécuté    |

### A5. Ø99 h110: `D06110511`

Saved entry: **Feuille Fer Blanc Nu Corps 3 pièces Ø99 mm**. Product `FP-99-110`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,17x919mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.17                      |
| Largeur (mm)            | 919                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-B99                    |
| Profil                  | Rectangulaire             |
| Longueur / moyenne (mm) | 942                       |
| Hors tout (mm)          | —                         |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,17x919mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)                   | Technique value | Simplifié value |
| ------------------- | ----------------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce                       | Corps 3 pièces  | Corps 3 pièces  |
| Diamètre            | Diamètre                            | 99.000          | 99.000          |
| Hauteur boîte       | Hauteur boîte                       | 110.000         | 110.000         |
| Longueur de feuille | Longueur (feuille)                  | 942.000         | 942.000         |
| Profil              | Profil                              | Rectangulaire   | Rectangulaire   |
| Marges              | Marges latérales                    | Aucune          | Aucune          |
| Hw                  | Dimension flan : Longueur           | 114.200         | 114.200         |
| BBL                 | Dimension flan : Largeur            | 312.000         | 312.000         |
| Boîtes par flan     | Boîtes par flan                     | 1               | 1               |
| Réserve de soudure  | Largeur de soudure (bande réservée) | 2.500           | 2.500           |
| Recouvrement        | Recouvrement de soudure             | 0.450           | 0.450           |

**Step 3, Vérification:** result `match` with `D06110511` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0125). **Confirmer et calculer.**

**Technique results** (strategy `FLAN_GUILLOTINE`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 24         |
| Utilization (%)                   | 98.78      |
| Grid columns (n)                  | 8          |
| Grid rows (m)                     | 3          |
| Cutters                           | 13         |
| Width residual (mm)               | 5.400      |
| Length residual (mm)              | 6.000      |
| Sheets required                   | 4219       |
| Surplus pieces                    | 1256       |
| Total sheet mass (kg)             | 4874.101   |
| Sheet area (mm²)                  | 865698.000 |
| Product area (mm²)                | 855129.600 |
| Welding band (mm²)                | 13704.000  |
| Trim (mm²)                        | 10568.400  |

**Simplifié results** (screen wording, French number format)

| Line                                | Value     |
| ----------------------------------- | --------- |
| Hauteur boîte                       | 110       |
| Épaisseur                           | 0,17      |
| Largeur (feuille)                   | 919       |
| Longueur (feuille)                  | 942       |
| Densité d’acier (kg/m³)             | 7 850     |
| Surface feuille (m²)                | 0,865698  |
| Poids feuille (kg)                  | 1,155     |
| Dimension flan : Longueur           | 114,2     |
| Dimension flan : Largeur            | 312       |
| Largeur de soudure (bande réservée) | 2,5       |
| Recouvrement de soudure             | 0,45      |
| Nbre flan ou coupe / feuille        | 24        |
| Feuilles requises                   | 4 219     |
| Masse totale                        | 4 874,101 |
| Matière utilisée                    | 98,78     |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                  | Simplifié                                  |
| ------------------------------------------------------------ | ------------------------------------------ | ------------------------------------------ |
| Code PSF                                                     | D06110511                                  | D06110511                                  |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 3 pièces Ø99 mm | Feuille Fer Blanc Nu Corps 3 pièces Ø99 mm |
| Matière et forme                                             | Fer Blanc Nu B 0,17x919mm — Bobine         | Fer Blanc Nu B 0,17x919mm — Bobine         |
| Quantité                                                     | 100000 boîtes                              | 100000 boîtes                              |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 24                                         | 24                                         |
| Feuilles requises                                            | 4219                                       | 4219                                       |

**Steps 6 to 9** (orders `CJ-2026-0009` Technique, `CJ-2026-0010` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 4219; flans bons 101256; rebutés 0 | Exécution enregistrée. | Exécuté    |

## Part B. DRD (2-piece body)

### B1. Ø83 h37.5: `D04110411`

Saved entry: **Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83**. Product `DP-DRD-83`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,17x940mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH550                     |
| Épaisseur (mm)          | 0.17                      |
| Largeur (mm)            | 940                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-D83                    |
| Profil                  | Zig-zag                   |
| Longueur / moyenne (mm) | 909.6                     |
| Hors tout (mm)          | 985.2                     |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,17x940mm_.

**Step 2, Dimensions** (values typed). Type **Hauteur boîte** first, while **Type de pièce** is still _Corps 3 pièces_, then choose _DRD_:

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | DRD             | DRD             |
| Diamètre            | Diamètre                    | 83.000          | 83.000          |
| Hauteur boîte       | Hauteur boîte               | 37.500          | 37.500          |
| Longueur de feuille | Longueur (feuille)          | 909.600         | 909.600         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 150.000         | 150.000         |

**Step 3, Vérification:** result `match` with `D04110411` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 42         |
| Utilization (%)                   | 86.80      |
| Columns                           | 6          |
| Rows                              | 7          |
| Pitch x (mm)                      | 151.200    |
| Pitch y (mm)                      | 130.943    |
| Sheets required                   | 2381       |
| Surplus pieces                    | 2          |
| Total sheet mass (kg)             | 2716.791   |
| Sheet area (mm²)                  | 855024.000 |
| Product area (mm²)                | 742201.264 |
| Skeleton (mm²)                    | 89339.423  |
| Edge trim (mm²)                   | 23483.313  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value     |
| ---------------------------- | --------- |
| Hauteur boîte                | 37,5      |
| Épaisseur                    | 0,17      |
| Largeur (feuille)            | 940       |
| Longueur (feuille)           | 909,6     |
| Densité d’acier (kg/m³)      | 7 850     |
| Surface feuille (m²)         | 0,855024  |
| Poids feuille (kg)           | 1,141     |
| Coupe circulaire : Diamètre  | 150       |
| Nbre flan ou coupe / feuille | 42        |
| Feuilles requises            | 2 381     |
| Masse totale                 | 2 716,791 |
| Matière utilisée             | 86,8      |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D04110411                                   | D04110411                                   |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83 | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83 |
| Matière et forme                                             | Fer Blanc Nu B 0,17x940mm — Bobine          | Fer Blanc Nu B 0,17x940mm — Bobine          |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 42                                          | 42                                          |
| Feuilles requises                                            | 2381                                        | 2381                                        |

**Steps 6 to 9** (orders `CJ-2026-0011` Technique, `CJ-2026-0012` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 2381; flans bons 100002; rebutés 0 | Exécution enregistrée. | Exécuté    |

### B2. Ø65 h29: `D06110511`

Saved entry: **Feuille Fer Blanc Nu Corps 2 pieces DRD Ø65**. Product `DP-DRD-65`.

| Material and sheet      | Value                     |
| ----------------------- | ------------------------- |
| Désignation             | Fer Blanc Nu B 0,16x832mm |
| Forme                   | Bobine                    |
| Type d’acier            | Fer blanc EN 10202        |
| Nuance                  | TH580                     |
| Épaisseur (mm)          | 0.16                      |
| Largeur (mm)            | 832                       |
| Code article            | — (empty in the workbook) |
| Feuille                 | SH-D65                    |
| Profil                  | Zig-zag                   |
| Longueur / moyenne (mm) | 705.6                     |
| Hors tout (mm)          | 764.2                     |

**Step 1, Matière:** choose _Fer Blanc Nu B 0,16x832mm_.

**Step 2, Dimensions** (values typed). Type **Hauteur boîte** first, while **Type de pièce** is still _Corps 3 pièces_, then choose _DRD_:

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | DRD             | DRD             |
| Diamètre            | Diamètre                    | 65.000          | 65.000          |
| Hauteur boîte       | Hauteur boîte               | 29.000          | 29.000          |
| Longueur de feuille | Longueur (feuille)          | 705.600         | 705.600         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 116.000         | 116.000         |

**Step 3, Vérification:** result `match` with `D06110511` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 48         |
| Utilization (%)                   | 86.41      |
| Columns                           | 6          |
| Rows                              | 8          |
| Pitch x (mm)                      | 117.200    |
| Pitch y (mm)                      | 101.498    |
| Sheets required                   | 2084       |
| Surplus pieces                    | 32         |
| Total sheet mass (kg)             | 1536.630   |
| Sheet area (mm²)                  | 587059.200 |
| Product area (mm²)                | 507279.249 |
| Skeleton (mm²)                    | 63708.897  |
| Edge trim (mm²)                   | 16071.054  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value    |
| ---------------------------- | -------- |
| Hauteur boîte                | 29       |
| Épaisseur                    | 0,16     |
| Largeur (feuille)            | 832      |
| Longueur (feuille)           | 705,6    |
| Densité d’acier (kg/m³)      | 7 850    |
| Surface feuille (m²)         | 0,587059 |
| Poids feuille (kg)           | 0,737    |
| Coupe circulaire : Diamètre  | 116      |
| Nbre flan ou coupe / feuille | 48       |
| Feuilles requises            | 2 084    |
| Masse totale                 | 1 536,63 |
| Matière utilisée             | 86,41    |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D06110511                                   | D06110511                                   |
| Désignation                                                  | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø65 | Feuille Fer Blanc Nu Corps 2 pieces DRD Ø65 |
| Matière et forme                                             | Fer Blanc Nu B 0,16x832mm — Bobine          | Fer Blanc Nu B 0,16x832mm — Bobine          |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 48                                          | 48                                          |
| Feuilles requises                                            | 2084                                        | 2084                                        |

**Steps 6 to 9** (orders `CJ-2026-0013` Technique, `CJ-2026-0014` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 2084; flans bons 100032; rebutés 0 | Exécution enregistrée. | Exécuté    |

## Part C. END (ends)

### C1. Ø99: `D02110111`

Saved entry: **Feuille Fer ECCS Nu Couvercle END Ø99 (401)**. Product `DP-END-99`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,20x828mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH435                          |
| Épaisseur (mm)          | 0.2                            |
| Largeur (mm)            | 828                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-E99-CR                      |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 935                            |
| Hors tout (mm)          | 993                            |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,20x828mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | END             | END             |
| Diamètre            | Diamètre                    | 99.000          | 99.000          |
| Longueur de feuille | Longueur (feuille)          | 935.000         | 935.000         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 115.500         | 115.500         |

**Step 3, Vérification:** result `match` with `D02110111` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0075). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 64         |
| Utilization (%)                   | 86.61      |
| Columns                           | 8          |
| Rows                              | 8          |
| Pitch x (mm)                      | 116.600    |
| Pitch y (mm)                      | 100.979    |
| Sheets required                   | 1575       |
| Surplus pieces                    | 800        |
| Total sheet mass (kg)             | 1914.354   |
| Sheet area (mm²)                  | 774180.000 |
| Product area (mm²)                | 670554.102 |
| Skeleton (mm²)                    | 82988.319  |
| Edge trim (mm²)                   | 20637.579  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value     |
| ---------------------------- | --------- |
| Épaisseur                    | 0,2       |
| Largeur (feuille)            | 828       |
| Longueur (feuille)           | 935       |
| Densité d’acier (kg/m³)      | 7 850     |
| Surface feuille (m²)         | 0,77418   |
| Poids feuille (kg)           | 1,215     |
| Coupe circulaire : Diamètre  | 115,5     |
| Nbre flan ou coupe / feuille | 64        |
| Feuilles requises            | 1 575     |
| Masse totale                 | 1 914,354 |
| Matière utilisée             | 86,61     |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D02110111                                   | D02110111                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle END Ø99 (401) | Feuille Fer ECCS Nu Couvercle END Ø99 (401) |
| Matière et forme                                             | Fer ECCS Nu B 0,20x828mm — Bobine           | Fer ECCS Nu B 0,20x828mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 64                                          | 64                                          |
| Feuilles requises                                            | 1575                                        | 1575                                        |

**Steps 6 to 9** (orders `CJ-2026-0015` Technique, `CJ-2026-0016` Simplifié):

| User     | Action                  | Typed                                               | Message                | New status |
| -------- | ----------------------- | --------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                   | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                   | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                   | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 1575; flans bons 100800; rebutés 0 | Exécution enregistrée. | Exécuté    |

### C2. Ø65: `D02110111`

Saved entry: **Feuille Fer ECCS Nu Couvercle END Ø65 (211)**. Product `DP-END-65`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,19x935mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH415                          |
| Épaisseur (mm)          | 0.19                           |
| Largeur (mm)            | 935                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-E65-CR                      |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 981.2                          |
| Hors tout (mm)          | 1022                           |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,19x935mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | END             | END             |
| Diamètre            | Diamètre                    | 65.000          | 65.000          |
| Longueur de feuille | Longueur (feuille)          | 981.200         | 981.200         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 80.600          | 80.600          |

**Step 3, Vérification:** result `match` with `D02110111` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0075). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 156        |
| Utilization (%)                   | 86.76      |
| Columns                           | 12         |
| Rows                              | 13         |
| Pitch x (mm)                      | 81.600     |
| Pitch y (mm)                      | 70.668     |
| Sheets required                   | 646        |
| Surplus pieces                    | 776        |
| Total sheet mass (kg)             | 883.944    |
| Sheet area (mm²)                  | 917422.000 |
| Product area (mm²)                | 795947.757 |
| Skeleton (mm²)                    | 103623.452 |
| Edge trim (mm²)                   | 17850.791  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value    |
| ---------------------------- | -------- |
| Épaisseur                    | 0,19     |
| Largeur (feuille)            | 935      |
| Longueur (feuille)           | 981,2    |
| Densité d’acier (kg/m³)      | 7 850    |
| Surface feuille (m²)         | 0,917422 |
| Poids feuille (kg)           | 1,368    |
| Coupe circulaire : Diamètre  | 80,6     |
| Nbre flan ou coupe / feuille | 156      |
| Feuilles requises            | 646      |
| Masse totale                 | 883,944  |
| Matière utilisée             | 86,76    |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D02110111                                   | D02110111                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle END Ø65 (211) | Feuille Fer ECCS Nu Couvercle END Ø65 (211) |
| Matière et forme                                             | Fer ECCS Nu B 0,19x935mm — Bobine           | Fer ECCS Nu B 0,19x935mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 156                                         | 156                                         |
| Feuilles requises                                            | 646                                         | 646                                         |

**Steps 6 to 9** (orders `CJ-2026-0017` Technique, `CJ-2026-0018` Simplifié):

| User     | Action                  | Typed                                              | Message                | New status |
| -------- | ----------------------- | -------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                  | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                  | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                  | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 646; flans bons 100776; rebutés 0 | Exécution enregistrée. | Exécuté    |

### C3. Ø52: `D02110111`

Saved entry: **Feuille Fer ECCS Nu Couvercle END Ø52 (202)**. Product `DP-END-52`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,19x900mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH415                          |
| Épaisseur (mm)          | 0.19                           |
| Largeur (mm)            | 900                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-E52-CR                      |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 955.4                          |
| Hors tout (mm)          | 989.45                         |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,19x900mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | END             | END             |
| Diamètre            | Diamètre                    | 52.000          | 52.000          |
| Longueur de feuille | Longueur (feuille)          | 955.400         | 955.400         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 68.000          | 68.000          |

**Step 3, Vérification:** result `match` with `D02110111` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.0075). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 182        |
| Utilization (%)                   | 76.87      |
| Columns                           | 13         |
| Rows                              | 14         |
| Pitch x (mm)                      | 69.000     |
| Pitch y (mm)                      | 59.756     |
| Sheets required                   | 554        |
| Surplus pieces                    | 828        |
| Total sheet mass (kg)             | 710.495    |
| Sheet area (mm²)                  | 859860.000 |
| Product area (mm²)                | 660965.962 |
| Skeleton (mm²)                    | 89446.783  |
| Edge trim (mm²)                   | 109447.255 |

**Simplifié results** (screen wording, French number format)

| Line                         | Value   |
| ---------------------------- | ------- |
| Épaisseur                    | 0,19    |
| Largeur (feuille)            | 900     |
| Longueur (feuille)           | 955,4   |
| Densité d’acier (kg/m³)      | 7 850   |
| Surface feuille (m²)         | 0,85986 |
| Poids feuille (kg)           | 1,282   |
| Coupe circulaire : Diamètre  | 68      |
| Nbre flan ou coupe / feuille | 182     |
| Feuilles requises            | 554     |
| Masse totale                 | 710,495 |
| Matière utilisée             | 76,87   |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D02110111                                   | D02110111                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle END Ø52 (202) | Feuille Fer ECCS Nu Couvercle END Ø52 (202) |
| Matière et forme                                             | Fer ECCS Nu B 0,19x900mm — Bobine           | Fer ECCS Nu B 0,19x900mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 182                                         | 182                                         |
| Feuilles requises                                            | 554                                         | 554                                         |

**Steps 6 to 9** (orders `CJ-2026-0019` Technique, `CJ-2026-0020` Simplifié):

| User     | Action                  | Typed                                              | Message                | New status |
| -------- | ----------------------- | -------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                  | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                  | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                  | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 554; flans bons 100828; rebutés 0 | Exécution enregistrée. | Exécuté    |

### C4. Ø73: `D02110111`

Saved entry: **Feuille Fer ECCS Nu Couvercle END Ø73 (300)**. Product `DP-END-73`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,19x870mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH415                          |
| Épaisseur (mm)          | 0.16                           |
| Largeur (mm)            | 870                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-E73-CR                      |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 899                            |
| Hors tout (mm)          | 943.85                         |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,19x870mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | END             | END             |
| Diamètre            | Diamètre                    | 73.000          | 73.000          |
| Longueur de feuille | Longueur (feuille)          | 899.000         | 899.000         |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Aucune          | Aucune          |
| Diamètre du flan    | Coupe circulaire : Diamètre | 88.700          | 88.700          |

**Step 3, Vérification:** result `match` with `D02110111` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0.01). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 110        |
| Utilization (%)                   | 86.91      |
| Columns                           | 10         |
| Rows                              | 11         |
| Pitch x (mm)                      | 89.700     |
| Pitch y (mm)                      | 77.682     |
| Sheets required                   | 919        |
| Surplus pieces                    | 1090       |
| Total sheet mass (kg)             | 902.785    |
| Sheet area (mm²)                  | 782130.000 |
| Product area (mm²)                | 679719.620 |
| Skeleton (mm²)                    | 86773.397  |
| Edge trim (mm²)                   | 15636.983  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value   |
| ---------------------------- | ------- |
| Épaisseur                    | 0,16    |
| Largeur (feuille)            | 870     |
| Longueur (feuille)           | 899     |
| Densité d’acier (kg/m³)      | 7 850   |
| Surface feuille (m²)         | 0,78213 |
| Poids feuille (kg)           | 0,982   |
| Coupe circulaire : Diamètre  | 88,7    |
| Nbre flan ou coupe / feuille | 110     |
| Feuilles requises            | 919     |
| Masse totale                 | 902,785 |
| Matière utilisée             | 86,91   |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D02110111                                   | D02110111                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle END Ø73 (300) | Feuille Fer ECCS Nu Couvercle END Ø73 (300) |
| Matière et forme                                             | Fer ECCS Nu B 0,19x870mm — Bobine           | Fer ECCS Nu B 0,19x870mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 110                                         | 110                                         |
| Feuilles requises                                            | 919                                         | 919                                         |

**Steps 6 to 9** (orders `CJ-2026-0021` Technique, `CJ-2026-0022` Simplifié):

| User     | Action                  | Typed                                              | Message                | New status |
| -------- | ----------------------- | -------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                  | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                  | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                  | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 919; flans bons 101090; rebutés 0 | Exécution enregistrée. | Exécuté    |

## Part D. EOE (easy-open ends)

### D1. Ø65: `D08112412`

Saved entry: **Feuille Fer ECCS Nu Couvercle EOE Ø65 (211)**. Product `DP-EOE-65`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,18x805mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH415                          |
| Épaisseur (mm)          | 0.18                           |
| Largeur (mm)            | 805                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-O65                         |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 1039                           |
| Hors tout (mm)          | 1080.5                         |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,18x805mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | EOE             | EOE             |
| Diamètre            | Diamètre                    | 65.000          | 65.000          |
| Longueur de feuille | Longueur (feuille)          | 1039.000        | 1039.000        |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Chaque côté     | Chaque côté     |
| Marge gauche        | Marge gauche                | 0.100           | 0.100           |
| Marge droite        | Marge droite                | 0.099           | 0.099           |
| Diamètre du flan    | Coupe circulaire : Diamètre | 82.000          | 82.000          |

**Step 3, Vérification:** result `match` with `D08112412` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 132        |
| Utilization (%)                   | 83.37      |
| Columns                           | 12         |
| Rows                              | 11         |
| Pitch x (mm)                      | 83.000     |
| Pitch y (mm)                      | 71.880     |
| Sheets required                   | 758        |
| Surplus pieces                    | 56         |
| Total sheet mass (kg)             | 895.603    |
| Sheet area (mm²)                  | 836188.239 |
| Product area (mm²)                | 697094.277 |
| Skeleton (mm²)                    | 90424.192  |
| Edge trim (mm²)                   | 48669.770  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value       |
| ---------------------------- | ----------- |
| Épaisseur                    | 0,18        |
| Largeur (feuille)            | 804,801     |
| Largeur (bobine)             | 805         |
| Marges latérales             | 0,1 + 0,099 |
| Longueur (feuille)           | 1 039       |
| Densité d’acier (kg/m³)      | 7 850       |
| Surface feuille (m²)         | 0,836188    |
| Poids feuille (kg)           | 1,182       |
| Coupe circulaire : Diamètre  | 82          |
| Nbre flan ou coupe / feuille | 132         |
| Feuilles requises            | 758         |
| Masse totale                 | 895,603     |
| Matière utilisée             | 83,37       |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D08112412                                   | D08112412                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle EOE Ø65 (211) | Feuille Fer ECCS Nu Couvercle EOE Ø65 (211) |
| Matière et forme                                             | Fer ECCS Nu B 0,18x805mm — Bobine           | Fer ECCS Nu B 0,18x805mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 132                                         | 132                                         |
| Feuilles requises                                            | 758                                         | 758                                         |

**Steps 6 to 9** (orders `CJ-2026-0023` Technique, `CJ-2026-0024` Simplifié):

| User     | Action                  | Typed                                              | Message                | New status |
| -------- | ----------------------- | -------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                  | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                  | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                  | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 758; flans bons 100056; rebutés 0 | Exécution enregistrée. | Exécuté    |

### D2. Ø70: `D09112432`

Saved entry: **Feuille Fer ECCS Nu Couvercle END Ø73 (214)**. Product `DP-EOE-70`.

| Material and sheet      | Value                          |
| ----------------------- | ------------------------------ |
| Désignation             | Fer ECCS Nu B 0,19x856mm       |
| Forme                   | Bobine                         |
| Type d’acier            | Fer chromé (ECCS/TFS) EN 10202 |
| Nuance                  | TH415                          |
| Épaisseur (mm)          | 0.19                           |
| Largeur (mm)            | 856                            |
| Code article            | — (empty in the workbook)      |
| Feuille                 | SH-O70                         |
| Profil                  | Zig-zag                        |
| Longueur / moyenne (mm) | 1105                           |
| Hors tout (mm)          | 1149.125                       |

**Step 1, Matière:** choose _Fer ECCS Nu B 0,19x856mm_.

**Step 2, Dimensions** (values typed):

| Field (Technique)   | Field (Simplifié)           | Technique value | Simplifié value |
| ------------------- | --------------------------- | --------------- | --------------- |
| Type de pièce       | Type de pièce               | EOE             | EOE             |
| Diamètre            | Diamètre                    | 70.000          | 70.000          |
| Longueur de feuille | Longueur (feuille)          | 1105.000        | 1105.000        |
| Profil              | Profil                      | Zig-zag         | Zig-zag         |
| Marges              | Marges latérales            | Chaque côté     | Chaque côté     |
| Marge gauche        | Marge gauche                | 0.242           | 0.242           |
| Marge droite        | Marge droite                | 0.241           | 0.241           |
| Diamètre du flan    | Coupe circulaire : Diamètre | 87.250          | 87.250          |

**Step 3, Vérification:** result `match` with `D09112432` in both modes; **Utiliser cette entrée**.

**Step 4, Quantité:** 100 000, unit **Boîtes**, reject allowance left empty (product default: 0). **Confirmer et calculer.**

**Technique results** (strategy `STAGGERED_SCROLL`, status `drawing-validated`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 132        |
| Utilization (%)                   | 83.48      |
| Columns                           | 12         |
| Rows                              | 11         |
| Pitch x (mm)                      | 88.250     |
| Pitch y (mm)                      | 76.427     |
| Sheets required                   | 758        |
| Surplus pieces                    | 56         |
| Total sheet mass (kg)             | 1068.768   |
| Sheet area (mm²)                  | 945346.285 |
| Product area (mm²)                | 789213.824 |
| Skeleton (mm²)                    | 101081.292 |
| Edge trim (mm²)                   | 55051.169  |

**Simplifié results** (screen wording, French number format)

| Line                         | Value         |
| ---------------------------- | ------------- |
| Épaisseur                    | 0,19          |
| Largeur (feuille)            | 855,517       |
| Largeur (bobine)             | 856           |
| Marges latérales             | 0,242 + 0,241 |
| Longueur (feuille)           | 1 105         |
| Densité d’acier (kg/m³)      | 7 850         |
| Surface feuille (m²)         | 0,945346      |
| Poids feuille (kg)           | 1,41          |
| Coupe circulaire : Diamètre  | 87,25         |
| Nbre flan ou coupe / feuille | 132           |
| Feuilles requises            | 758           |
| Masse totale                 | 1 068,768     |
| Matière utilisée             | 83,48         |

**Step 5, Confirmation:**

| Summary line                                                 | Technique                                   | Simplifié                                   |
| ------------------------------------------------------------ | ------------------------------------------- | ------------------------------------------- |
| Code PSF                                                     | D09112432                                   | D09112432                                   |
| Désignation                                                  | Feuille Fer ECCS Nu Couvercle END Ø73 (214) | Feuille Fer ECCS Nu Couvercle END Ø73 (214) |
| Matière et forme                                             | Fer ECCS Nu B 0,19x856mm — Bobine           | Fer ECCS Nu B 0,19x856mm — Bobine           |
| Quantité                                                     | 100000 boîtes                               | 100000 boîtes                               |
| Pièces par feuille (Simplifié: Nbre flan ou coupe / feuille) | 132                                         | 132                                         |
| Feuilles requises                                            | 758                                         | 758                                         |

**Steps 6 to 9** (orders `CJ-2026-0025` Technique, `CJ-2026-0026` Simplifié):

| User     | Action                  | Typed                                              | Message                | New status |
| -------- | ----------------------- | -------------------------------------------------- | ---------------------- | ---------- |
| planner  | Soumettre               | —                                                  | Travail soumis.        | Soumis     |
| methods  | Approuver               | —                                                  | Plan approuvé.         | Approuvé   |
| methods  | Lancer                  | —                                                  | Plan lancé.            | Lancé      |
| operator | Enregistrer l’exécution | Feuilles coupées 758; flans bons 100056; rebutés 0 | Exécution enregistrée. | Exécuté    |

## Part E. A new entry for each product type

Each starts from a saved entry’s coil with changed dimensions, in Technique mode. The popup lists the typed values without trailing zeros. In Simplifié the same values are typed under the labels of parts A to D.

### E1. New Body entry

**Matière:** _Fer Blanc Nu B 0,16x952mm_. **Changed against `D04110411`:** can_height = 90, flan_height = 94.1.

| Field               | Typed          |
| ------------------- | -------------- |
| Type de pièce       | Corps 3 pièces |
| Diamètre            | 73.000         |
| Hauteur boîte       | 90             |
| Longueur de feuille | 926.000        |
| Profil              | Rectangulaire  |
| Marges              | Aucune         |
| Hw                  | 94.1           |
| BBL                 | 229.970        |
| Boîtes par flan     | 1              |
| Réserve de soudure  | 2.500          |
| Recouvrement        | 0.450          |

**Vérification:** result `same_part`; closest entry `D04110411`. **Garder comme nouvelle entrée.**

**Quantité:** 50 000 boîtes.

**Confirmation popup**, values shown:

| Value               | Shown                              |
| ------------------- | ---------------------------------- |
| Matière première    | Fer Blanc Nu B 0,16x952mm — Bobine |
| Type de pièce       | Corps 3 pièces                     |
| Diamètre            | 73                                 |
| Hauteur boîte       | 90                                 |
| Longueur de feuille | 926                                |
| Profil              | Rectangulaire                      |
| Marges              | Aucune                             |
| Hw                  | 94.1                               |
| BBL                 | 229.97                             |
| Boîtes par flan     | 1                                  |
| Réserve de soudure  | 2.5                                |
| Recouvrement        | 0.45                               |

Tick the box and retype: Hauteur boîte = 90, Hw = 94.1.

Order `CJ-2026-0027`, new entry `D04110311` (_Feuille Fer Blanc Nu Corps 3 pieces Ø73_), draft.

**Technique results** (strategy `FLAN_GUILLOTINE`, status `computed`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 40         |
| Utilization (%)                   | 98.19      |
| Grid columns (n)                  | 10         |
| Grid rows (m)                     | 4          |
| Cutters                           | 16         |
| Width residual (mm)               | 11.000     |
| Length residual (mm)              | 6.120      |
| Sheets required                   | 1250       |
| Surplus pieces                    | 0          |
| Total sheet mass (kg)             | 1384.037   |
| Sheet area (mm²)                  | 881552.000 |
| Product area (mm²)                | 865607.080 |
| Welding band (mm²)                | 18820.000  |
| Trim (mm²)                        | 15944.920  |

**Simplifié results** (screen wording, French number format)

| Line                                | Value     |
| ----------------------------------- | --------- |
| Hauteur boîte                       | 90        |
| Épaisseur                           | 0,16      |
| Largeur (feuille)                   | 952       |
| Longueur (feuille)                  | 926       |
| Densité d’acier (kg/m³)             | 7 850     |
| Surface feuille (m²)                | 0,881552  |
| Poids feuille (kg)                  | 1,107     |
| Dimension flan : Longueur           | 94,1      |
| Dimension flan : Largeur            | 229,97    |
| Largeur de soudure (bande réservée) | 2,5       |
| Recouvrement de soudure             | 0,45      |
| Nbre flan ou coupe / feuille        | 40        |
| Feuilles requises                   | 1 250     |
| Masse totale                        | 1 384,037 |
| Matière utilisée                    | 98,19     |

| User    | Action          | Outcome | Message                                                        | Status         |
| ------- | --------------- | ------- | -------------------------------------------------------------- | -------------- |
| planner | submit          | refused | Approbation d'essai requise.                                   | Calculé        |
| manager | trial (approve) | done    | Décision d'essai enregistrée.                                  | Calculé        |
| planner | submit          | done    | Travail soumis.                                                | Soumis         |
| methods | approve         | done    | Plan approuvé.                                                 | Approuvé       |
| methods | release         | refused | Entrée, référence ou matière à valider : lancement impossible. | Approuvé       |
| methods | validate entry  | done    | Entrée validée.                                                | code D04110311 |
| methods | release         | done    | Plan lancé.                                                    | Lancé          |

### E2. New DRD entry

**Matière:** _Fer Blanc Nu B 0,17x940mm_. **Changed against `D04110411`:** can_height = 40, blank_diameter = 155.

| Field               | Typed   |
| ------------------- | ------- |
| Type de pièce       | DRD     |
| Diamètre            | 83.000  |
| Hauteur boîte       | 40      |
| Longueur de feuille | 909.600 |
| Profil              | Zig-zag |
| Marges              | Aucune  |
| Diamètre du flan    | 155     |

**Vérification:** result `same_part`; closest entry `D04110411`. **Garder comme nouvelle entrée.**

**Quantité:** 50 000 boîtes.

**Confirmation popup**, values shown:

| Value               | Shown                              |
| ------------------- | ---------------------------------- |
| Matière première    | Fer Blanc Nu B 0,17x940mm — Bobine |
| Type de pièce       | DRD                                |
| Diamètre            | 83                                 |
| Hauteur boîte       | 40                                 |
| Longueur de feuille | 909.6                              |
| Profil              | Zig-zag                            |
| Marges              | Aucune                             |
| Diamètre du flan    | 155                                |

Tick the box and retype: Hauteur boîte = 40, Diamètre du flan = 155.

Order `CJ-2026-0028`, new entry `D07122112` (_Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83_), draft.

**Technique results** (strategy `STAGGERED_SCROLL`, status `computed`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 30         |
| Utilization (%)                   | 66.21      |
| Columns                           | 5          |
| Rows                              | 6          |
| Pitch x (mm)                      | 156.200    |
| Pitch y (mm)                      | 135.273    |
| Sheets required                   | 1667       |
| Surplus pieces                    | 10         |
| Total sheet mass (kg)             | 1902.096   |
| Sheet area (mm²)                  | 855024.000 |
| Product area (mm²)                | 566075.726 |
| Skeleton (mm²)                    | 67814.339  |
| Edge trim (mm²)                   | 221133.935 |

**Simplifié results** (screen wording, French number format)

| Line                         | Value     |
| ---------------------------- | --------- |
| Hauteur boîte                | 40        |
| Épaisseur                    | 0,17      |
| Largeur (feuille)            | 940       |
| Longueur (feuille)           | 909,6     |
| Densité d’acier (kg/m³)      | 7 850     |
| Surface feuille (m²)         | 0,855024  |
| Poids feuille (kg)           | 1,141     |
| Coupe circulaire : Diamètre  | 155       |
| Nbre flan ou coupe / feuille | 30        |
| Feuilles requises            | 1 667     |
| Masse totale                 | 1 902,096 |
| Matière utilisée             | 66,21     |

| User    | Action          | Outcome | Message                                                        | Status         |
| ------- | --------------- | ------- | -------------------------------------------------------------- | -------------- |
| planner | submit          | refused | Approbation d'essai requise.                                   | Calculé        |
| manager | trial (approve) | done    | Décision d'essai enregistrée.                                  | Calculé        |
| planner | submit          | done    | Travail soumis.                                                | Soumis         |
| methods | approve         | done    | Plan approuvé.                                                 | Approuvé       |
| methods | release         | refused | Entrée, référence ou matière à valider : lancement impossible. | Approuvé       |
| methods | validate entry  | done    | Entrée validée.                                                | code D07122112 |
| methods | release         | done    | Plan lancé.                                                    | Lancé          |

### E3. New END entry

**Matière:** _Fer ECCS Nu B 0,20x828mm_. **Changed against `D02110111`:** blank_diameter = 120.

| Field               | Typed   |
| ------------------- | ------- |
| Type de pièce       | END     |
| Diamètre            | 99.000  |
| Longueur de feuille | 935.000 |
| Profil              | Zig-zag |
| Marges              | Aucune  |
| Diamètre du flan    | 120     |

**Vérification:** result `close`; closest entry `D02110111`. **Garder comme nouvelle entrée.**

This run used 120 mm. Blanks of 114 and 112 mm were refused by the engine at the time; this is now fixed and they give 64 per sheet.

**Quantité:** 50 000 boîtes.

**Confirmation popup**, values shown:

| Value               | Shown                             |
| ------------------- | --------------------------------- |
| Matière première    | Fer ECCS Nu B 0,20x828mm — Bobine |
| Type de pièce       | END                               |
| Diamètre            | 99                                |
| Longueur de feuille | 935                               |
| Profil              | Zig-zag                           |
| Marges              | Aucune                            |
| Diamètre du flan    | 120                               |

Tick the box and retype: Diamètre du flan = 120.

Order `CJ-2026-0029`, new entry `D12223312` (_Feuille Fer ECCS Nu Couvercle END Ø99_), draft.

**Technique results** (strategy `STAGGERED_SCROLL`, status `computed`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 49         |
| Utilization (%)                   | 71.58      |
| Columns                           | 7          |
| Rows                              | 7          |
| Pitch x (mm)                      | 121.100    |
| Pitch y (mm)                      | 104.876    |
| Sheets required                   | 1021       |
| Surplus pieces                    | 29         |
| Total sheet mass (kg)             | 1240.987   |
| Sheet area (mm²)                  | 774180.000 |
| Product area (mm²)                | 554176.944 |
| Skeleton (mm²)                    | 68144.832  |
| Edge trim (mm²)                   | 151858.224 |

**Simplifié results** (screen wording, French number format)

| Line                         | Value     |
| ---------------------------- | --------- |
| Épaisseur                    | 0,2       |
| Largeur (feuille)            | 828       |
| Longueur (feuille)           | 935       |
| Densité d’acier (kg/m³)      | 7 850     |
| Surface feuille (m²)         | 0,77418   |
| Poids feuille (kg)           | 1,215     |
| Coupe circulaire : Diamètre  | 120       |
| Nbre flan ou coupe / feuille | 49        |
| Feuilles requises            | 1 021     |
| Masse totale                 | 1 240,987 |
| Matière utilisée             | 71,58     |

| User    | Action          | Outcome | Message                                                        | Status         |
| ------- | --------------- | ------- | -------------------------------------------------------------- | -------------- |
| planner | submit          | refused | Approbation d'essai requise.                                   | Calculé        |
| manager | trial (approve) | done    | Décision d'essai enregistrée.                                  | Calculé        |
| planner | submit          | done    | Travail soumis.                                                | Soumis         |
| methods | approve         | done    | Plan approuvé.                                                 | Approuvé       |
| methods | release         | refused | Entrée, référence ou matière à valider : lancement impossible. | Approuvé       |
| methods | validate entry  | done    | Entrée validée.                                                | code D12223312 |
| methods | release         | done    | Plan lancé.                                                    | Lancé          |

### E4. New EOE entry

**Matière:** _Fer ECCS Nu B 0,18x805mm_. **Changed against `D08112412`:** blank_diameter = 84.

This run chooses _Aucune_. With the margins 0.100 and 0.099 of the earlier form-level run, utilisation was 79.53 % and sheet mass 492.700 kg.

| Field               | Typed    |
| ------------------- | -------- |
| Type de pièce       | EOE      |
| Diamètre            | 65.000   |
| Longueur de feuille | 1039.000 |
| Profil              | Zig-zag  |
| Marges              | Aucune   |
| Diamètre du flan    | 84       |

**Vérification:** result `close`; closest entry `D08112412`. **Garder comme nouvelle entrée.**

**Quantité:** 50 000 boîtes.

**Confirmation popup**, values shown:

| Value               | Shown                             |
| ------------------- | --------------------------------- |
| Matière première    | Fer ECCS Nu B 0,18x805mm — Bobine |
| Type de pièce       | EOE                               |
| Diamètre            | 65                                |
| Longueur de feuille | 1039                              |
| Profil              | Zig-zag                           |
| Marges              | Aucune                            |
| Diamètre du flan    | 84                                |

Tick the box and retype: Diamètre du flan = 84.

Order `CJ-2026-0030`, new entry `D15224112` (_Feuille Fer ECCS Nu Couvercle EOE Ø65_), draft.

**Technique results** (strategy `STAGGERED_SCROLL`, status `computed`)

| Figure                            | Value      |
| --------------------------------- | ---------- |
| Pieces per sheet (flans or discs) | 120        |
| Utilization (%)                   | 79.51      |
| Columns                           | 12         |
| Rows                              | 10         |
| Pitch x (mm)                      | 85.000     |
| Pitch y (mm)                      | 73.612     |
| Sheets required                   | 417        |
| Surplus pieces                    | 40         |
| Total sheet mass (kg)             | 492.821    |
| Sheet area (mm²)                  | 836395     |
| Product area (mm²)                | 665012.333 |
| Skeleton (mm²)                    | 85832      |
| Edge trim (mm²)                   | 85551      |

**Simplifié results** (screen wording, French number format)

| Line                         | Value    |
| ---------------------------- | -------- |
| Épaisseur                    | 0,18     |
| Largeur (feuille)            | 805      |
| Longueur (feuille)           | 1 039    |
| Densité d’acier (kg/m³)      | 7 850    |
| Surface feuille (m²)         | 0,836395 |
| Poids feuille (kg)           | 1,182    |
| Coupe circulaire : Diamètre  | 84       |
| Nbre flan ou coupe / feuille | 120      |
| Feuilles requises            | 417      |
| Masse totale                 | 492,821  |
| Matière utilisée             | 79,51    |

This sheet size has no published code, so **validate first, then calculate again**. Approving before that leaves release blocked (_Code PSF absent_).

| User    | Action          | Outcome | Message                       | Status         |
| ------- | --------------- | ------- | ----------------------------- | -------------- |
| methods | validate entry  | done    | Entrée validée.               | code D15224112 |
| planner | calculate       | done    | Calcul effectué.              | Calculé        |
| planner | submit          | refused | Approbation d'essai requise.  | Calculé        |
| manager | trial (approve) | done    | Décision d'essai enregistrée. | Calculé        |
| planner | submit          | done    | Travail soumis.               | Soumis         |
| methods | approve         | done    | Plan approuvé.                | Approuvé       |
| methods | release         | done    | Plan lancé.                   | Lancé          |

## 5. Changes to an order

### S4. Rejection (order `0005`)

1. Planner submits.
2. Methods rejects without a reason: refused, _Ce champ est obligatoire_.
3. Methods rejects with a reason: back to _Draft_.
4. Planner clicks **Modifier**, sets 400,000 cans, reject allowance 0.0075, then **Calculer**: 2,584 sheets.
5. Submit, approve, release.

### S5. Revision after release (order `0005`)

1. Planner clicks **Nouvelle révision** with 450,000 cans: `rev 2`, _Draft_.
2. **Calculer**: 2,907 sheets. Submit, approve, release.
3. `rev 1` is now superseded and unchanged.
4. The order can no longer be cancelled: **Annuler le travail** is not offered.

### S6. Self-approval (`0006`, Ø99, 20,000 cans, 844 sheets)

Methods creates and submits, then tries to approve: _Vous ne pouvez pas approuver votre propre envoi_. The Administrator approves.

### S7. Direct approval (`0007`, 5,000 cans, 211 sheets)

The planner has no **Approuver** button. The Administrator clicks **Approuver → Confirmer** straight from _Calculated_; the skipped submission is recorded in their name.

### S8. Cancellation (`0008`, 1,000 cans, 43 sheets)

A calculated order has no **Annuler le travail** button. Click **Modifier** (here 1,500 cans) to return it to _Draft_, then **Annuler le travail** with a reason: _Cancelled_.

## 6. New data

#### Data used in parts 5 to 7

| Scenario            | Data typed                                                                                                                              |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| S4–S5               | END Ø65 entry: blank 80.6, coil ECCS 0.19 × 935, scroll 981.2; quantities 500 000 → 400 000 (reject 0.0075) → 450 000                   |
| S6–S8               | Body Ø99 h110 entry (all fields in A5); quantities 20 000, 5 000, 1 000 → 1 500                                                         |
| S9                  | Same as E1                                                                                                                              |
| S10, S13 coils      | Added with **+** on step 1; Bobine; Fer Blanc; TH550; width 900; thickness 0.16 (S10), 0.15 and 0.14 (S13); other material fields empty |
| S10, S13 dimensions | As A4: Ø73, h101, sheet length 926, rectangular, Hw 105.1, BBL 229.97, 1 can per flan, band 2.5, overlap 0.45                           |
| S11 bundle          | Fardeau; ECCS; TH435; 0.20 × 828 × 935; scroll depth 58; 1 000 sheets per bundle; declared 66 for END Ø99                               |

### S9. New entry, known sheet size → `CJ-2026-0009`

1. Planner: coil 0,16x952, body Ø73 **h90**, flan **94.1** × 229.97.
2. Check: same part, not identical. **Garder comme nouvelle entrée**.
3. 50,000 cans: 40 per sheet, 1,250 sheets, 98.19 %, proposed code `D04110311`, _computed_.
4. Confirmation popup: tick the box and retype the values that differ (Hauteur boîte, `Hw`). Without them it is refused.
5. Planner submits: refused, _Approbation d’essai requise_.
6. Manager rejects without a reason: refused. Manager approves the trial.
7. Submit, approve. Release is refused: _Entrée, référence ou matière à valider_.
8. Methods validates the entry, then releases.

### S10. New raw material → `CJ-2026-0010`

1. Planner opens **Nouvel ordre**, clicks **+** beside **Matière première** and adds a coil: tinplate TH550, 0.16 × 900. It is saved as **draft** and selected.
2. Orders Ø73 h101 on it, keeping it as a new entry; retypes the sheet width. 32 per sheet, 317 sheets for 10,000 cans, 92.80 %, **no code yet**.
3. Trial, submit, approve. Release: _Code PSF absent_.
4. Methods validates the entry (code `D15110311`) and the material. Release is **still refused**, because the approved snapshot was made without a code.
5. Planner starts a new revision and calculates: the code appears. The trial must be approved again.
6. Submit, approve, release: succeeds.

> **Tip:** when an order has no code, validate the entry and material first, then **Calculer** again, then run trial and submission (as in S13). This avoids the extra revision.

### S11. Bundle with a wrong declared count → `CJ-2026-0011`

1. Methods adds a bundle with **+** beside **Matière première**: _Fardeau_, ECCS TH435, 0.20 × 828 × 935, _Zig-zag_ (depth 58), 1,000 sheets per bundle, declared **66** for END Ø99. Then, under **Matières premières**, filters **Statut** on `brouillon`, opens the bundle and clicks **Valider**. The mismatch notice appears at once.
2. Planner picks the bundle in **Nouvel ordre**, types END, Ø99, disc 115.5 and clicks **Utiliser cette entrée** (the history list doesn’t offer this entry on the bundle). 100,000 cans: 64 per sheet, 1,575 sheets, 2 bundles.
3. Submit, approve. Release: _Nombre déclaré 66, calculé 64_.
4. The unblock page compares 1,575 sheets (computed) with 1,527 (declared).
5. Methods has no **Débloquer** button. The Administrator opens the order, clicks **Débloquer**, gives a reason and clicks **Lancer le plan**: _Released_.

The bundle count page shows the same case before ordering:

| Mode                      | Result                                                        |
| ------------------------- | ------------------------------------------------------------- |
| Estimation from the entry | 64 computed against 66 declared: **mismatch**, can be ordered |
| Declared count only       | 66, **unverified**, cannot be ordered                         |

In _Simplifié_ the field reads _Nbre flan ou coupe / feuille déclaré_.

### S13. Code shift → `0012` to `0014`

1. Add coil 0.15 × 900 with **+**; order Ø73 h101, 8,000 cans (`0012`, 254 sheets). Validate the entry (code `D13110311`) and material, recalculate, trial, submit, approve, release.
2. Order the same entry again, 3,000 cans, and leave it _Calculated_ (`0013`, 95 sheets).
3. Add coil **0.14** × 900 with **+** and order it (`0014`).
4. Methods validates that entry. The screen announces dimension code **13 → 14** and the code change `D13110311` → `D14110311`. Click **Confirmer la validation**.
5. Both older orders show a former-code notice:

| Order  | State      | Choices           | Effect of updating                                                                                |
| ------ | ---------- | ----------------- | ------------------------------------------------------------------------------------------------- |
| `0013` | Calculated | Update or keep    | Recalculated with `D14110311`                                                                     |
| `0012` | Released   | Transform or keep | `rev 2`, _Calculated_, with `D14110311`; trial and approval again. `rev 1` keeps its printed code |

The new 0.14 entry takes `D13110311`. Order `0014` still has no code until recalculated.

## 7. Other paths and checks

### S12. Role refusals

- Viewer: **Nouvel ordre** is not in the menu.
- Operator: the order page has no **Calculer** button.

### S14. Typed dimensions (**Saisir les dimensions**)

Start from **Saisir directement les dimensions** (step 1) or **Saisir les dimensions** (**Entrées enregistrées**).

- 0.16 × 952 × 926: the article exists, so it goes straight to the code check.
- 0.18 × 952 × 926: no article, so it offers to add one as a coil or a bundle, with the values filled in.

### S15. Outputs (order `0001`, as Viewer)

Plan print, summary print, CSV, comparison print, audit trail (print and JSON), plan drawing and simplified image all open.

### S16. Simplified new-entry popup

Same popup as S9 with workbook labels: _Longueur (feuille)_, _Marges latérales_, _Dimension flan : Longueur / Largeur_, _Largeur de soudure_, _Recouvrement de soudure_.

### S17. Value lists, + and gear

1. Methods opens **Matières premières → Nouvelle matière** and clicks **+** beside **Type d’acier**.
2. **Chiffre PSF** `1`, **Libellé** `Acier d’essai`: refused, _Saisissez un chiffre de 3 à 9_.
3. Change the digit to `3` and click **Ajouter**: the new value is selected.
4. Click the gear: **Natures d’acier** opens in a new tab. **Archiver** the trial value.
5. The same lists are under **Référentiel → Listes de valeurs** (Methods and Administrator).

### S18. Sort and filter (**Entrées enregistrées**, seed data)

| Typed under a header    | Result on the 13 saved entries                       |
| ----------------------- | ---------------------------------------------------- |
| Désignation: `PIECES`   | 7 rows: capitals and the missing accent don’t matter |
| Hauteur: `37.5`         | DRD Ø83, shown as 37,5                               |
| Click **Ø** three times | Ø52 first, then Ø99 first, then the original order   |

### Administrator’s “À traiter”

At the end of this run: 1 draft material and 35 points to validate.

## 8. Blocking messages

| Message                                         | Cause                                    | Remedy                                |
| ----------------------------------------------- | ---------------------------------------- | ------------------------------------- |
| Approbation d’essai requise                     | Computed layout                          | Manager approves the trial            |
| Entrée, référence ou matière à valider          | Draft record                             | Methods validates it                  |
| Code PSF absent                                 | Calculated before the code was published | Validate, then recalculate or revise  |
| Nombre déclaré …, calculé …                     | Declared count differs                   | Correct it, or Administrator unblocks |
| Vous ne pouvez pas approuver votre propre envoi | Submitter approving                      | Another approver, or Administrator    |
| Action impossible dans l’état actuel            | Wrong state for the action               | See the life cycle                    |
