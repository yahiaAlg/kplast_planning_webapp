# Full scenario cycles on a fresh database: Technical and Simplified

Every scenario below was run in order, on a newly seeded database, through the application’s own views and forms (test client, SQLite). Steps were amended on 29/12/2026 for the update 3.4 screens. In headless Chromium, the new controls, a bundle added with + through to unblocking (S11), the role buttons on one order, S17 and S18 were clicked through; the other scenarios were not replayed. Order numbers assume this exact order of play; the year follows the run date.

## Contents

1. [Fresh database setup](#1-fresh-database-setup)
2. [Modes, roles, life cycle](#2-modes-roles-life-cycle)
3. [Seed reference figures](#3-seed-reference-figures)
4. [Main cycles](#4-main-cycles)
5. [Changes to an order](#5-changes-to-an-order)
6. [New data: entries, materials, bundles, code shift](#6-new-data)
7. [Other paths and checks](#7-other-paths-and-checks)
8. [Blocking messages](#8-blocking-messages)
9. [Test record](#9-test-record)

## 1. Fresh database setup

```bash
python3 -m venv .venv && . .venv/bin/activate
cp env.example .env          # DJANGO_DEBUG=1: SQLite
./build.sh
python manage.py seed_data   # only if no data yet; refuses otherwise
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
- **Unit:** on the quantity step, **Unité** opens on *Flans*. Choose **Boîtes** wherever a scenario counts cans.

### Buttons follow role and state

An action that the role or state doesn’t allow normally has no button. The quoted refusals for self-approval and blocked releases do appear on screen.

### Screen defects found in the browser

| Where | What happens | Workaround |
|---|---|---|
| Step 2 and **Saisir les dimensions**, type DRD | **Hauteur boîte** is hidden but required; the form comes back with no visible message | Type the height while **Type de pièce** is still *Corps 3 pièces*, then switch to *DRD*. A saved entry can also be ordered from **Entrées enregistrées** |
| Step 2, **Marges** = *Deux côtés* or *Chaque côté* | The margin boxes never appear, so margins can’t be typed | A saved entry keeps its stored margins. There is no exact workaround for a new entry |

Both come from the field-hiding script (`_shape_script.html`). Remove these notes once it is fixed.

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

## 4. Main cycles

### S1. Technical, Ø73 h101 → `CJ-2026-0001`

| #   | User     | Action                                                                 | Result                                                |
| --- | -------- | ---------------------------------------------------------------------- | ----------------------------------------------------- |
| 1   | planner  | Mode **Technique**; **Nouvel ordre**; coil _Fer Blanc Nu B 0,16x952mm_ | Step 2                                                |
| 2   | planner  | Body, Ø73, h101, length 926, rectangular, `Hw` 105.1, `BBL` 229.97     | Step 3                                                |
| 3   | planner  | Check: exact match `D04110411`; **Utiliser cette entrée**              | Step 4                                                |
| 4   | planner  | 100,000, unit **Boîtes**; **Confirmer et calculer**                    | Drawing 9 × 4, 15 cutters, residuals 6.100 / 6.120 mm |
| 5   | planner  | **Confirmer l’ordre**                                                  | _Calculated_: 36 per sheet, 2,813 sheets, 98.70 %     |
| 6   | planner  | **Soumettre**                                                          | _Submitted_                                           |
| 7   | methods  | **Approuver**                                                          | _Approved_, snapshot frozen                           |
| 8   | methods  | **Lancer**                                                             | _Released_, revision locked                           |
| 9   | operator | **Enregistrer l’exécution**: 2,813 sheets, 101,250 good, 0 rejected    | _Executed_                                            |

### S2. Simplified, same order → `CJ-2026-0002`

| #   | User                       | Action                                                                   | Result                                                                                                                             |
| --- | -------------------------- | ------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| 1   | planner                    | Switch to **Simplifié**; **Nouvel ordre**; same coil                     | Step 2                                                                                                                             |
| 2   | planner                    | Hauteur boîte 101, Longueur (feuille) 926, Dimension flan 105.1 × 229.97 | Step 3                                                                                                                             |
| 3   | planner                    | Same match; **Utiliser cette entrée**                                    | Step 4                                                                                                                             |
| 4   | planner                    | 100,000 cans; **Confirmer et calculer**                                  | _Pièces par feuille_ 36; net 96.55 %, soudure 2.15 % (overlap 0.19 %), chute 1.30 % (0.014 kg/sheet); _Vérifié sur plan technique_ |
| 5   | planner                    | **Confirmer l’ordre**                                                    | Same figures as S1                                                                                                                 |
| 6–9 | planner, methods, operator | Submit, approve, release, record                                         | _Executed_                                                                                                                         |

### S2b. Double-height flan, Ø65 h29 → `0003`, `0004`

|                         | Technique (`0003`) | Simplifié (`0004`) |
| ----------------------- | ------------------ | ------------------ |
| Flan height typed       | 65.2               | 32.6               |
| Per sheet shown         | 52                 | 104                |
| Sheets for 100,000 cans | 974                | 974                |

### S3. Disc, from a saved entry → `CJ-2026-0005`

Planner: **Entrées enregistrées** → filter **Désignation** on `END Ø65` → **Commander** → 500,000, unit **Boîtes** → **Confirmer et calculer** → **Continuer vers la confirmation** → **Confirmer l’ordre**. Steps 1–3 are skipped. Result: 156 per sheet, 3,230 sheets, 86.76 %.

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

1. Methods adds a bundle with **+** beside **Matière première**: *Fardeau*, ECCS TH435, 0.20 × 828 × 935, *Zig-zag* (depth 58), 1,000 sheets per bundle, declared **66** for END Ø99. Then, under **Matières premières**, filters **Statut** on `brouillon`, opens the bundle and clicks **Valider**. The mismatch notice appears at once.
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
2. **Chiffre PSF** `1`, **Libellé** `Acier d’essai`: refused, *Saisissez un chiffre de 3 à 9*.
3. Change the digit to `3` and click **Ajouter**: the new value is selected.
4. Click the gear: **Natures d’acier** opens in a new tab. **Archiver** the trial value.
5. The same lists are under **Référentiel → Listes de valeurs** (Methods and Administrator).

### S18. Sort and filter (**Entrées enregistrées**, seed data)

| Typed under a header | Result on the 13 saved entries |
|---|---|
| Désignation: `PIECES` | 7 rows: capitals and the missing accent don’t matter |
| Hauteur: `37.5` | DRD Ø83, shown as 37,5 |
| Click **Ø** three times | Ø52 first, then Ø99 first, then the original order |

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

## 9. Test record

| Scenarios       | Outcome                                                   |
| --------------- | --------------------------------------------------------- |
| S1, S2, S2b, S3 | Orders created; same numbers in both modes                |
| S4–S8           | Transitions and refusals as described                     |
| S9–S11, S13     | Drafts, trial, validation, unblock and shift as described |
| S12, S14–S16    | Refusals, routing, outputs and labels as described        |
| S17, S18        | Value lists, sort and filter, checked in Chromium         |

Not covered: layout variants, entry correction, former-code “keep” and estimates.
