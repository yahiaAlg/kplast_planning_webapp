# Production order scenario cycles: Technical and Simplified

## 1. How the two workflows relate

Both modes run **the same cycle**: same steps, roles, states, numbers and PSF code. The **Simplifié | Technique** switch changes only the words and the level of detail.

- The default is *Simplifié* for Manager and Viewer, *Technique* for the other roles. Each user's choice is remembered.
- Switching on the dimensions step keeps what was typed.
- Printing follows the mode on screen. CSV and JSON exports stay technical.

## 2. Roles

| Role | Does in the cycle |
|---|---|
| Planner | Creates, calculates, submits |
| Methods | Creates and submits; validates drafts; approves, rejects, releases |
| Manager | Decides the trial of a computed layout |
| Operator | Records the execution |
| Administrator | Everything above, plus unblocking and direct approval |
| Viewer, Purchasing | Read and export orders |

## 3. Life cycle (both modes)

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Calculated: Calculer
    Calculated --> Draft: change inputs
    Calculated --> Submitted: Soumettre
    Submitted --> Draft: Rejeter (reason)
    Submitted --> Approved: Approuver
    Calculated --> Approved: Administrator, direct
    Approved --> Released: Lancer
    Released --> Executed: Enregistrer l’exécution
    Approved --> Draft: new revision
    Released --> Draft: new revision
    Executed --> Draft: new revision
    Draft --> Cancelled: Annuler (reason)
```

The guided order saves nothing until **Confirmer l’ordre**. The saved order is then already calculated.

## 4. Main cycle, side by side

Example: **100,000 cans, Ø73 h101**, coil *Fer Blanc Nu B 0,16x952mm*, code `D04110411`, reject allowance 1.25 %.

| # | Who | Action | *Technique* shows | *Simplifié* shows |
|---|---|---|---|---|
| 1 | Planner | **Matière**: pick the coil | Article list and filters | Same |
| 2 | Planner | **Dimensions**: part, diameter, sheet length, flan | Drawing terms: `SL`, `Hw`, `BBL` | Workbook terms: Hauteur boîte, Longueur (feuille), Dimension flan |
| 3 | System | **Vérification**: compare with saved entries | Code check report | Same result in plain words |
| 4 | Planner | **Quantité**, then **Confirmer et calculer** | Drawing, legend, calculation detail | Simple drawing and large figures |
| 5 | Planner | **Confirmation**, then **Confirmer l’ordre** | Code, material, pieces, sheets | Same summary |
| 6 | Planner | **Soumettre** | Status *Soumis* | Same |
| 7 | Methods | **Approuver** | Snapshot is frozen | Same |
| 8 | Methods | **Lancer** | Revision can no longer change | Same |
| 9 | Operator | **Enregistrer l’exécution**: sheets cut, good, rejected | Plan for the shop floor | Simple plan |

### Results for this example

| Figure | Both modes |
|---|---|
| Pieces per sheet | 36 (9 × 4) |
| Sheets required | 2,813 |
| Total sheet mass | 3,114.636 kg |
| Utilization | 98.70 % |

| Only in *Technique* | Only in *Simplifié* |
|---|---|
| 15 cutters; residuals 6.100 mm (width), 6.120 mm (length) | Matière nette 96.55 %, Soudure 2.15 % (of which overlap 0.19 %), Chute 1.30 % (0.014 kg per sheet) |
| Zoomable drawing with trims, pitches and construction detail | Outline, pieces, soudure bands and waste; touch a piece for its number and size |
| Data status as a technical tag | *Vérifié sur plan technique* |

## 5. The Technique cycle, screen by screen

1. Start a new order and choose the coil.
2. Type the dimensions: sheet 952 × 926 × 0.16, flan 105.1 × 229.97.
3. The check matches the saved entry `D04110411`. Choose **Utiliser cette entrée**.
4. Enter 100,000 cans. Check the drawing, the 9 × 4 grid, cutters and residuals.
5. Confirm the order, then submit, approve, release and record execution as in section 4.
6. Print the plan or summary, or export CSV.

## 6. The Simplified cycle, screen by screen

1. Switch to **Simplifié**, start a new order and choose the coil.
2. Enter Hauteur boîte 101, Longueur (feuille) 926, Dimension flan 105.1 × 229.97, soudure values 2.5 and 0.45.
3. The check finds the same entry. Choose **Utiliser cette entrée**.
4. Enter 100,000 cans. Read *Pièces par feuille 36*, *Chute*, and the results table in workbook order. Download the image if needed.
5. Confirm, submit, approve, release and record execution.
6. Print: the sheet is in simplified wording and names the mode.

**Double-height flans (Ø65 h29)** read differently:

| | *Technique* | *Simplifié* |
|---|---|---|
| Flan height | 65.2 mm (2 × 32.6) | 32.6 mm |
| Pieces per sheet | 52 | 104 |
| Sheets for 100,000 cans | 974 | 974 |

The simplified drawing labels the score line *coupé en 2 après soudure*.

## 7. Alternative cycles (both modes)

### 7.1 Start from a saved entry
Saved entries → **Commander cette entrée** → Quantité → Confirmation. Steps 1 to 3 are skipped.

### 7.2 New entry (no match)
1. At **Vérification**, correct the values or choose **Garder comme nouvelle entrée**.
2. At **Confirmation**, tick that you checked the values, retype the ones asked for, then **Enregistrer la nouvelle codification**.
3. The layout is *computed*, so the Manager or Administrator must use **Décider de l’essai** before **Soumettre**.
4. A rejected trial (reason required) leaves the order *Calculated*.
5. A draft entry must be validated by Methods or the Administrator before release.

### 7.3 Missing raw material
The application offers to add the typed values as a coil or bundle. It is saved as a draft: you can calculate, but release is blocked until it is validated.

### 7.4 Bundle with a different declared count
1. On the bundle page, give a declared count, or estimate from a code or entry. A declared count without part dimensions cannot be ordered.
2. The calculation uses the computed count. A different declared count shows a warning.
3. Release is blocked. Correct the count, correct the dimensions, add the matching entry or layout variant, or have the Administrator unblock it with a reason.

### 7.5 Rejection, revision, cancellation
- **Reject:** *Submitted* returns to *Draft* with a reason. Edit, recalculate, resubmit.
- **Revision:** from *Approved*, *Released* or *Executed*, revision *n+1* starts as *Draft*. A released revision is never edited, and shows as superseded once a later one is released.
- **Cancel:** *Draft* only, by the creator or the Administrator, with a reason, and never after a release.

### 7.6 Code changed by a shift
The order shows a notice: update the code or keep the old one. A draft or calculated order is recalculated; a submitted, approved or released one gets a new revision.

### 7.7 Administrator shortcuts
- Approve straight from *Calculated*. The skipped submission, and trial if needed, are recorded in the Administrator’s name.
- Edit the inputs of a *Submitted* or *Cancelled* order.

Anyone other than the Administrator cannot approve their own submission.

## 8. What blocks a release
- No PSF code.
- A draft entry, reference or raw material.
- An archived entry or raw material.
- A declared count that differs, unless unblocked.
