# New format from scratch: Ø83 × 113 can with body, END and EOE

Run on a newly seeded database through the application’s forms (test client; the estimate through its service). The format, dimensions and materials are **illustrative**: check them against real drawings before any production use.

The app knows two steel types, tinplate and ECCS. “New raw material” here means new articles (grade, thickness, width); aluminium is not supported.

Users: planner, methods, manager, operator, purchasing, administrator.

## Step 1. New raw materials (Planner registers, Methods validates)

**Matières premières → Nouvelle matière**, form *Bobine*; article code, description and HS code left empty.

| For | Type d’acier | Nuance | Épaisseur | Largeur | Generated designation |
|---|---|---|---|---|---|
| Body (can body) | Fer blanc EN 10202 | TH520 | 0.17 | 944 | Fer Blanc Nu B 0,17x944mm |
| END (bottom) | Fer chromé (ECCS/TFS) EN 10202 | TH550 | 0.19 | 856 | Fer ECCS Nu B 0,19x856mm |
| EOE (easy-open top) | Fer chromé (ECCS/TFS) EN 10202 | TH415 | 0.21 | 830 | Fer ECCS Nu B 0,21x830mm |

## Step 2. New product and production order for each component

### 2A. Body Ø83

**Nouvel ordre →** coil *Fer Blanc Nu B 0,17x944mm*. **Dimensions typed:**

| Field | Value |
|---|---|
| Type de pièce | Corps 3 pièces |
| Diamètre | 83 |
| Hauteur boîte | 113 |
| Longueur de feuille | 1052 |
| Hw | 117.1 |
| BBL | 261.38 |
| Boîtes par flan | 1 |
| Réserve de soudure | 2.5 |
| Recouvrement | 0.45 |
| Profil | Rectangulaire |
| Marges | Aucune |

**Vérification:** `new`; keep as new entry. **Quantité:** 1,000,000 boîtes, reject allowance 0.0125. **Popup:** tick, retype Largeur de feuille 944.000, Longueur de feuille 1052, Diamètre 83, Hauteur boîte 113, Hw 117.1, BBL 261.38.

| Result | Value |
|---|---|
| Code PSF / désignation | `D15110511` Feuille Fer Blanc Nu Corps 3 pieces Ø83 |
| Strategy / status | FLAN_GUILLOTINE / computed |
| Pieces per sheet | 32 |
| Sheets required | 31,641 |
| Surplus pieces | 12512 |
| Sheet mass (t) | 41.933 |
| Utilization | 98.63 % |
| Order | CJ-2026-0001: Exécuté, 31,641 sheets cut |

### 2B. END Ø83

**Nouvel ordre →** coil *Fer ECCS Nu B 0,19x856mm*. **Dimensions typed:**

| Field | Value |
|---|---|
| Type de pièce | END |
| Diamètre | 83 |
| Longueur de feuille | 900 |
| Diamètre du flan | 99.5 |
| Profil | Rectangulaire |
| Marges | Aucune |

**Vérification:** `new`; keep as new entry. **Quantité:** 1,000,000 boîtes, reject allowance 0.005. **Popup:** tick, retype Épaisseur 0.190, Largeur de feuille 856.000, Longueur de feuille 900, Diamètre 83, Diamètre du flan 99.5.

| Result | Value |
|---|---|
| Code PSF / désignation | `D20223412` Feuille Fer ECCS Nu Couvercle END Ø83 |
| Strategy / status | STAGGERED_RECT / computed |
| Pieces per sheet | 75 |
| Sheets required | 13,400 |
| Surplus pieces | 5000 |
| Sheet mass (t) | 15.397 |
| Utilization | 75.70 % |
| Order | CJ-2026-0002: Exécuté, 13,400 sheets cut |

### 2C. EOE Ø83

**Nouvel ordre →** coil *Fer ECCS Nu B 0,21x830mm*. **Dimensions typed:**

| Field | Value |
|---|---|
| Type de pièce | EOE |
| Diamètre | 83 |
| Longueur de feuille | 890 |
| Diamètre du flan | 100.5 |
| Profil | Rectangulaire |
| Marges | Aucune |

**Vérification:** `new`; keep as new entry. **Quantité:** 1,000,000 boîtes, reject allowance 0.005. **Popup:** tick, retype Épaisseur 0.210, Largeur de feuille 830.000, Longueur de feuille 890, Diamètre 83, Diamètre du flan 100.5.

| Result | Value |
|---|---|
| Code PSF / désignation | `D25224412` Feuille Fer ECCS Nu Couvercle EOE Ø83 |
| Strategy / status | STAGGERED_RECT / computed |
| Pieces per sheet | 72 |
| Sheets required | 13,959 |
| Surplus pieces | 5048 |
| Sheet mass (t) | 16.999 |
| Utilization | 77.32 % |
| Order | CJ-2026-0003: Exécuté, 13,959 sheets cut |

Sequence after each confirmation: Methods validates the entry (the size has no code yet) → Planner **Calculer** → Manager approves the trial → Planner **Soumettre** → Methods **Approuver**, **Lancer** → Operator **Enregistrer l’exécution**.

## Step 3. New final product format (Administrator)

**Administration → Formats de boîte → Ajouter**: name `83 × 113 EOE`, type 3 pièces, line speed 400 boîtes/min, status active.

| Rôle | Product | Approvisionnement |
|---|---|---|
| Corps | N-1 | Découpé sur place |
| Fond | N-2 | Découpé sur place |
| Couvercle | N-3 | Découpé sur place |

### Mark the three layouts as drawing-validated

A new layout is *Calculé*, and the estimate refuses it: *Aucun gabarit sur plan actif*. It also needs a drawing and an expected count. After checking each layout against its real drawing: add the drawing under **Administration → Plans source** (demo records `DEMO-83-Body/END/EOE`, revision A), then in **Gabarits** choose it, enter revision A and the expected count (the pieces per sheet above), set **Validation** to *Validé sur plan* and save. No real drawing exists for this demo: **never do this on real data without one.**

## Step 4. Consumption rates for the new format (Methods)

Coating rates, repair varnish and tab strip come from the seed. These are added, effective 2026-12-29 (**sample values**):

| Matière | Base | Valeur | Scope |
|---|---|---|---|
| Joint compound | g par couvercle | 0.070 | Ø83 END |
| Joint compound | g par couvercle | 0.070 | Ø83 EOE |
| Fil de cuivre | g par boîte | 1.55 | format 83 × 113 |
| Poudre de soudure | g par boîte | 0.120 | format 83 × 113 |
| Vernis de soudure | g par boîte | 0.030 | format 83 × 113 |
| Diluant | L par kg | 0.22 | format 83 × 113 |
| Azote liquide | L par boîte | 0.000240 | format 83 × 113 |
| Palette bois | par million de boîtes | 370 | format 83 × 113 |
| Cadre | par million de boîtes | 370 | format 83 × 113 |
| Intercalaire carton | par million de boîtes | 4600 | format 83 × 113 |
| Film étirable | par million de boîtes | 140 | format 83 × 113 |
| Feuillard plastique | par million de boîtes | 4100 | format 83 × 113 |

## Step 5. Algerian sample prices (Purchasing)

| Matière | DZD | per | Origin |
|---|---|---|---|
| Fer blanc | 182,250.00 | t | company budget (seed) |
| Fil de cuivre | 1,768.00 | kg | company budget (seed) |
| Poudre de soudure | 1,321.00 | kg | company budget (seed) |
| Vernis de soudure | 944.00 | kg | company budget (seed) |
| Diluant | 415.00 | L | company budget (seed) |
| Palette bois | 1,050.00 | pièce | company budget (seed) |
| Cadre | 300.00 | pièce | company budget (seed) |
| Intercalaire carton | 57.00 | pièce | company budget (seed) |
| Film étirable | 230.00 | kg | company budget (seed) |
| Feuillard plastique | 3,500.00 | rouleau | company budget (seed) |
| Fer chromé | 165,000.00 | t | **sample assumption** |
| Vernis intérieur / blanc | 1,200.00 | kg | **sample assumption** |
| Blanc extérieur | 1,000.00 | kg | **sample assumption** |
| Vernis de surimpression / or | 1,100.00 | kg | **sample assumption** |
| Joint compound | 900.00 | kg | **sample assumption** |
| Vernis de retouche | 1,800.00 | kg | **sample assumption** |
| Bande languette | 450.00 | kg | **sample assumption** |
| Azote liquide | 150.00 | L | **sample assumption** |
| Feuillard plastique | 3.50 | m | **sample assumption** |

## Step 6. Cost estimate (January 2027, 1,000,000 cans)

**Estimations → Nouvelle estimation**: month 2027-01, format 83 × 113 EOE, 1,000,000 boîtes, reject 1.25 % body and 0.5 % ends; 2 shifts of 7 h, 22 days, efficiency 0.8.

| Part | Matière | Quantity | Unit price DZD | Cost DZD |
|---|---|---|---|---|
| Commun | Fil de cuivre | 1,550.000 kg | 1,768.00 | 2,740,400 |
| Commun | Poudre de soudure | 120.000 kg | 1,321.00 | 158,520 |
| Commun | Vernis de soudure | 30.000 kg | 944.00 | 28,320 |
| Commun | Diluant | 6.600 l | 415.00 | 2,739 |
| Commun | Azote liquide | 240.000 l | 150.00 | 36,000 |
| Commun | Palette bois | 370.000 pc | 1,050.00 | 388,500 |
| Commun | Cadre | 370.000 pc | 300.00 | 111,000 |
| Commun | Intercalaire carton | 4,600.000 pc | 57.00 | 262,200 |
| Commun | Film étirable | 140.000 kg | 230.00 | 32,200 |
| Commun | Feuillard plastique | 4,100.000 m | 3.50 | 14,350 |
| Corps | Fer blanc | 41.933 t | 182,250.00 | 7,642,299 |
| Corps | Vernis intérieur / blanc | 816.980 kg | 1,200.00 | 980,376 |
| Corps | Blanc extérieur | 691.291 kg | 1,000.00 | 691,291 |
| Corps | Vernis de surimpression / or | 408.490 kg | 1,100.00 | 449,339 |
| Fond | Fer chromé | 15.397 t | 165,000.00 | 2,540,553 |
| Fond | Vernis intérieur / blanc | 258.084 kg | 1,200.00 | 309,701 |
| Fond | Vernis de surimpression / or | 154.850 kg | 1,100.00 | 170,335 |
| Fond | Joint compound | 70.000 kg | 900.00 | 63,000 |
| Couvercle | Fer chromé | 16.999 t | 165,000.00 | 2,804,757 |
| Couvercle | Vernis intérieur / blanc | 257.788 kg | 1,200.00 | 309,345 |
| Couvercle | Vernis de surimpression / or | 154.673 kg | 1,100.00 | 170,140 |
| Couvercle | Joint compound | 70.000 kg | 900.00 | 63,000 |
| Couvercle | Vernis de retouche | 54.000 kg | 1,800.00 | 97,200 |
| Couvercle | Bande languette | 1,986.701 kg | 450.00 | 894,015 |

| Part | Cost DZD | DZD per can | Share |
|---|---|---|---|
| Commun | 3,774,229 | 3.774 | 18.0 % |
| Corps | 9,763,305 | 9.763 | 46.6 % |
| Fond | 3,083,589 | 3.084 | 14.7 % |
| Couvercle | 4,338,458 | 4.338 | 20.7 % |
| **Total materials** | **20,959,581** | **20.960** | 100 % |

At 140.23 DZD per USD (reference rate of 28 December 2026): about **149,466 USD**, or **0.1495 USD per can**.

Not in this figure: labour, energy, machine depreciation, labels, cartons, margin and VAT.

**Line time for this demand**

| Machine | Pièce | Hours | Load % |
|---|---|---|---|
| Hengli HL-1200BS3 | Corps | 9.9 | 3.2 |
| Soudronic / Cepak SGS.120 | Corps | 17.6 | 5.7 |
| Hengli HL-1200BS3 | Fond | 3.6 | 1.2 |
| Hengli HL-1200BS3 | Couvercle | 3.7 | 1.2 |
| Ligne 83 × 113 EOE | — | 52.1 | 16.9 |

## Price basis
- Tinplate, copper wire, seam materials and packaging: the budget prices already in the seed data (PPI-S2-2026).
- ECCS (165,000 DZD/t): set about 10 % under the tinplate budget price; a supplier source puts TFS 8–12 % below tinplate (https://www.huaxiaometal.com/blogs/tinplate-market-trends-price-2026/).
- Varnishes, compound, repair varnish, tab strip, nitrogen and strapping per metre: assumptions with **no market source**.
- Exchange rate: https://getrateatelier.com/usd-to-dzd.html
