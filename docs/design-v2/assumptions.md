# Design v2 assumptions register

Every number or modelling choice in the design v2 physics that is not read from a cited source. A
value that is read from a source is not listed here: see [materials.md](materials.md) for the
materials and coverings and [plate-polar.md](plate-polar.md) for the plate polar. Each row says what
the item is, its value, where it lives in the code, what it affects and why it is there. Nothing here
has been measured by this project.

The reasons used:

- **no source**: no measurement or datasheet was found, and the value is an engineering choice.
- **rule**: a rule of the benchmark. It is set by decision, and a design is held to it whatever a real
  glider would do.
- **textbook**: a standard formula or coefficient, written in from general knowledge and not checked
  against a cited source.
- **simplification**: a modelling choice that leaves a known effect out.
- **numerical**: a value that keeps the solver well behaved. It is not a physical claim.
- **tuned**: a value chosen to give a sensible polar or flight, not derived from data.

This register was built by reading the code. Constants that only exist for design v1 are left out.
Rules that bound the design space (the 1.5 m envelope, minimum member sizes, the throw curve) are
rules of the benchmark and are documented with the schema, not here.

## 1. Materials and coverings

The sources and statuses of every material value are in [materials.md](materials.md), generated
from `src/soarsim/materials.py`. The values that file marks `[assumption]` or `[derived]` are
therefore assumptions or arithmetic on read values, and are named here.

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 1 | `foamboard` density, elastic modulus, failure stress and shear strength (`[assumption]`) | 115 kg/m3, 0.35 GPa, 3.5 MPa, 0.8 MPa | `materials.py`, `STOCK_MATERIALS["foamboard"]` | every `foamboard` surface and every `plate` of `foamboard`: mass, stiffness, strength | no source: the v1 values, awaiting a bend test. Only the mass is placed in the range of craft boards |
| 2 | `packing_tape` areal density (`[assumption]`) | 40 g/m2 per side | `materials.py`, `COVERINGS["packing_tape"]` | mass of a taped surface | no source: from the film thickness on the tesa 4280 datasheet and assumed densities of 910 kg/m3 (film) and 1000 kg/m3 (adhesive) |
| 3 | Balsa grade densities (`[derived]`) | `balsa_light` 100, `balsa` 150, `balsa_hard` 200 kg/m3 | `materials.py`, `_balsa` | mass of balsa members, strips, sheeting and plates | the midpoint of the class bounds, because the paper gives the bounds and not a class mean |
| 4 | `basswood` and `spruce` density (`[derived]`) | specific gravity 0.37 and 0.40, times 1.12 for 12% moisture | `materials.py`, `_wood` | mass of those members | arithmetic on read values |
| 5 | `pla` and `lw_pla` shear strength (`[derived]`) | tensile strength divided by sqrt(3) | `materials.py`, `STOCK_MATERIALS` | shear check of printed shells and stock | von Mises estimate: the datasheets give no shear strength |
| 6 | `tissue`, `mylar_12` and `mylar_23` areal density (`[derived]`) | 23.6, 17, 32.7 g/m2 per side | `materials.py`, `COVERINGS` | mass of covered surfaces | arithmetic on a vendor weight, or a film yield figure; the source column says what |
| 7 | One strength for tension and compression | the value in the strength basis column of `materials.md` | `materials.py` (`yield_strength_pa`); `frame.py`, `Frame.loads` | every strength check | simplification: wood is weaker in compression than in tension, and the table's basis is bending, compressive or tensile strength as listed |
| 8 | Lead density | 11,340 kg/m3 | `materials.py`, `BALLAST_DENSITY_KG_M3` | mass and volume of ballast, the ballast fit rule | textbook: no citation in the code |
| 9 | Air density and kinematic viscosity | 1.225 kg/m3 and 1.48e-5 m2/s | `materials.py`, `AIR_DENSITY_KG_M3`, `AIR_KINEMATIC_VISCOSITY_M2_S` | every force, every Reynolds number | textbook: sea level standard air, no citation in the code |

## 2. Build methods

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 10 | Profile-drag roughness factor, `balsa_rib` | 1.00 | `materials.py`, `CONSTRUCTION_PROFILES` | profile drag of every strip of that method | no source: the reference case |
| 11 | Roughness factor, `foamboard` | 1.12 | same | same | no source: a paper-faced foam sheet is assumed rougher than covered balsa |
| 12 | Roughness factor, `printed_pla` | 1.04 | same | same | no source: printed shells are assumed slightly rougher than covered balsa |
| 13 | Roughness factor, `foam_core` | 1.12 | same | same | no source: taken equal to `foamboard`, bare or skinned |
| 14 | Roughness factor, `plate` | 1.00 | same | same | no source: the plate polars are measured on real plates, so no penalty is added. Surface finish otherwise enters only through these factors, since every airfoil uses one transition setting (`n_crit` 5.5 in `airfoils.py`) |
| 15 | Printed shell flap coefficient | 0.045: `I_flap = 0.045 t_wall c t_max^2` | `frame.py`, `Layer.shell` | flap stiffness and stress of every `printed_pla` shell | textbook box approximation, kept from v1; not derived from the airfoil outline |
| 16 | Printed shell perimeter factor | 2.1: shell perimeter = 2.1 chord | `frame.py`, `Layer.shell`; `structure.py`, shell mass | shell mass and area, chord stiffness, torsion | simplification: the outline of a typical section, independent of the actual airfoil |
| 17 | Printed shell enclosed area factor | 0.68: enclosed area = 0.68 chord t_max | `frame.py`, `Layer.shell` | torsion constant and torsional shear of the shell | simplification: the area of a typical section, independent of the actual airfoil |
| 18 | Transverse shear coefficient of an open or solid section | 1.5 (rectangles, plates, strips, solid core) | `frame.py`, `Layer`; `structure.py`, `shear_coeff` | shear stress in strips, sheets, rectangular stock and the foam core | textbook value for a rectangle, applied to every layer |
| 19 | Transverse shear coefficient of a closed thin-walled section | 2.0 (shell, sheeting, D-box, hollow round stock) | `frame.py`, `Layer.cell`, `Layer.shell`; `structure.py` | shear stress in those layers | textbook-style value for a thin wall; not derived for the actual cell. Solid round stock uses 4/3 |
| 20 | Shear modulus | G = E / 2.6 for every material, wood and foam included | `frame.py`, `_shear_modulus` | torsional and shear stiffness, load sharing between layers | simplification: an isotropic Poisson ratio of 0.30. Wood and foam are not isotropic |
| 21 | Open layer torsion constant | J = b t^3 / 3 | `frame.py`, `Layer.plate` | torsional stiffness and shear of strips and sheets | textbook thin rectangle formula |
| 22 | Closed cell torsion | Bredt thin-wall formula, one wall thickness around the outline | `frame.py`, `Layer.cell`, `Layer.shell` | torsional stiffness of shells, sheeting and the D-box | textbook; assumes a single closed cell with a uniform wall |
| 23 | Solid section torsion constant | J = 4 I_flap I_chord / (I_flap + I_chord) | `frame.py`, `Layer.solid` | torsion of a foam core | exact for an ellipse, an approximation for any other outline |
| 24 | No shear-centre offset | axial force and torque act at the member line | `frame.py`, `Layer` | torsion and chordwise bending of every surface | simplification: the coupling between axial force and chord bending is dropped |
| 25 | Camber ignored in layer positions | every layer is centred on the chord line | `assembly.py`, `_layers` | flap stiffness and stress of cambered sections | simplification |
| 26 | Ribs and covering tie the layers together chordwise | chordwise bending is about the stiffness-weighted centroid | `frame.py`, `Beam.chord_axis`; `assembly.py` | chordwise bending of every surface with more than one layer | simplification: no slip between layers, and no load carried by the ribs themselves |
| 27 | Coverings add mass only | no layer, no stiffness, no strength | `assembly.py`, `structure.py` | stiffness and strength of covered surfaces | rule: only balsa sheeting is a structural skin |
| 28 | Camber adds no structural depth to a plate | only the sheet thickness counts | `assembly.py`, `_layers` | stiffness and strength of cambered plates | simplification: a thin curved sheet flattens under load |
| 29 | Plate sheet mass arc-length factor | 1 + 8/3 camber^2 | `assembly.py`, `_arc_factor` | mass of a cambered plate | textbook small-camber approximation of a circular arc |
| 30 | Two foamboard layers | twice the thickness (10 mm) and twice the mass of one, with no glue line | `assembly.py`, `_layers`; `structure.py`, mass | stiffness, strength and mass of a `foamboard` surface with `foam_layers: 2` | simplification: the two sheets are taken as perfectly bonded, and the adhesive adds no mass or stiffness |
| 31 | Embedded spar does not reduce the core | the foam core mass is not reduced by the volume of a spar in it | `structure.py` | mass of a `foam_core` with a spar | simplification: the error is small for a thin rod |
| 32 | Open and closed layers share one strain field | each layer carries stress in proportion to its modulus | `frame.py`, `Frame.loads` | stress of every layer | simplification: no bond slip between sheeting and core, or strips and spar |
| 33 | Rectangular corner stress | for non-round sections the flap and chord strains are added at the corner | `frame.py`, `Frame.loads` | bending stress of strips, sheets and rectangular stock | conservative rule: the extreme corner fibre. Round sections add the two as a vector sum |
| 34 | Failure criterion | a layer fails when `hypot(normal / strength, shear / shear_strength)` reaches 1, with one strength for tension and compression | `frame.py`, `Frame.loads` | every break | simplification. No local buckling or crippling of sheets and shells, no fatigue, no creep, no moisture |
| 35 | Section properties of airfoils for the foam core, sheeting and D-box | polygon formulas on the airfoil outline, scaled by the mean chord of a segment | `assembly.py`; `structure.py`, `section_geometry` | stiffness and mass | simplification: the mean of the two end stations stands for the segment |
| 36 | Trailing edge gap of a blunt section is not sheeted | no sheeting across the gap | `structure.py` | mass and stiffness of sheeted foam cores | simplification |
| 37 | Web of a D-box is continuous between ribs | no rib spacing effect on the web | `assembly.py`, `_dbox_layer` | stiffness and strength of the D-box | simplification: local buckling is not modelled |

## 3. Joints

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 38 | `PAD_MASS_FACTOR` | 0.10: a pad adds 10% of the mass of one gauge length of the incident section | `frame.py`; used in `assembly.py` | mass, CG and inertia at every joint | no source: no adhesive measurement. Stated as a rule in [README.md](README.md) |
| 39 | `PAD_COMPLIANCE_FACTOR` | 0.50: a pad adds spring compliance equal to half a gauge length in each mode | `frame.py`, `element_stiffness` | frame stiffness, load paths and the 1g droop check | no source. Stated as a rule |
| 40 | `PAD_STRENGTH_FACTOR` | 0.80: a bond fails at 80% of the incident section's capacity | `frame.py`, `Frame.loads` | every bond failure | no source. Stated as a rule |
| 41 | Gauge definition | the larger stock dimension (outside diameter if round), or for a spar-less beam twice the largest section thickness | `frame.py`, `Beam.gauge` | the size of the three pad factors above | no source: sets the length scale of the pad |
| 42 | Bond capacity follows the governing layer | a joint reads the stress ratio of the most stressed layer at that end of each incident segment | `frame.py`, `Frame.loads` | which bond breaks first | simplification: the bond carries what its beam end carries, with no separate adhesive area |

## 4. Ballast and trim tabs

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 43 | Pod fill fraction | 0.5 of the internal volume | `materials.py`, `BALLAST_POD_FILL_FRACTION` | the ballast fit check | rule: the member passes through the pod and the tapered ends cannot be filled |
| 44 | Ballast length along a member | 0.10 m, or the member's length if shorter | `materials.py`, `BALLAST_MEMBER_LENGTH_M` | the ballast fit check | rule |
| 45 | Solid stock offers half its section | lead let into drilled holes or a slot | `assembly.py`, `ballast_space` | the ballast fit check | rule |
| 46 | Holes for ballast do not weaken a member | no strength or stiffness loss | `assembly.py`, `structure.py` | strength of any member with lead in it | simplification |
| 47 | Trim tab effectiveness | 0.8 | `aero.py`, `TAB_EFFECTIVENESS` | lift and moment of a tabbed strip | no source: a low Reynolds number value for a plain flap |
| 48 | Trim tab drag | `1.7 cf^1.38 sin(delta)^2` | `aero.py`, `tab_increments` | profile drag of a tabbed strip | textbook correlation quoted from memory, not verified against its source |
| 49 | Tab lift and moment fade with stall | scaled by `1 - blend_stall`; the drag does not fade | `aero.py`, `_eval_flat_strips` | tab behaviour near stall | simplification |

## 5. Plate polar

The model and its measured range are in [plate-polar.md](plate-polar.md). The fit itself is read from
Balla and Vad (2022) for alpha 0 to 8 degrees, camber 0 to 8 %, Reynolds number 4e4 to 1.4e5 and 3 %
thickness. Everything outside it is below.

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 50 | Thickness drag factor | `1 + 4 (t/c - 0.03)`, floored at 0.9 | `airfoils.py`, `plate_polar` | drag of plates not 3 % thick | no source: the data are for 3 % plates with rounded edges |
| 51 | Pitching moment | thin-airfoil value times 0.6: `-pi * 0.6 * camber`, zero for a flat plate | `airfoils.py`, `plate_polar` | trim of plate gliders | no source: read roughly from a chart in Schmitz (1942) |
| 52 | Lift below zero angle | the slope of the fit at 2 degrees, continued down to the lower stall angle | `airfoils.py`, `plate_polar` | plate lift at negative angles | no source: the fit was not measured there and is not monotone |
| 53 | Drag below zero angle | `CD(0) + 0.0007 alpha^2`, times the thickness factor | same | same | no source |
| 54 | Lower stall angle | 6 degrees below the zero-lift angle; -8 degrees for a flat plate | same | same | no source: by analogy with Schmitz's flat plate |
| 55 | Values held between the measured range and stall | the values at 8 degrees (and at the lower stall angle) are held constant inside the blend ramp | same | plate behaviour from 8 to 14 degrees | tuned |
| 56 | Blend ramps | 8 to 14 degrees above, and 6 degrees below the lower stall angle, cosine weight | same | the join to the post-stall model | tuned |
| 57 | Deep-stall drag plateau | 1.32 | `airfoils.py`, `PLATE_CD_MAX`, `_viterna_corrigan` | post-stall plate drag; shared with the airfoil polars | tuned |
| 58 | Reynolds number clipping | 4e4 to 1.4e5 | `airfoils.py`, `balla_vad_plate` | plate polar outside the measured range | simplification: Schmitz found plate polars nearly independent of Reynolds number |
| 59 | Drag source | Balla and Vad's drag, about twice Schmitz's at the same lift | `plate-polar.md` | plate drag, so plate glider range | choice between two disagreeing sources; the cause of the disagreement is not known |

## 6. Aerodynamics: constants on the v2 path

None of these has a source for its number, except where the Why column names one for the method. They are listed with their values.

| # | Item | Value | Where | Affects | Why |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 60 | Stall blend angles | blend starts at 14 degrees (0.244346 rad) and is complete 8 degrees later (0.139626 rad) | `aero.py`, `_eval_flat_strips` | where the lifting-line coupling, tab and ground effect fade out | tuned |
| 61 | Airfoil polar blend into the post-stall model | cosine ramp 15 to 24 degrees, and -12 to -20 degrees | `airfoils.py`, `_build_polar` | airfoil lift and drag past stall | tuned |
| 62 | Post-stall model | Viterna-Corrigan, plateau 1.32, lift factor 0.85, drag floor 0.01 | `airfoils.py`, `_viterna_corrigan` | post-stall airfoil forces | textbook form with tuned constants |
| 63 | Polar drag floor | 0.002 | `airfoils.py`, `_build_polar` | profile drag of every airfoil | numerical |
| 64 | Transition setting | `n_crit` = 5.5 for every airfoil | `airfoils.py` | every airfoil polar | choice: one setting for all, since the per-method values never reached the polar model and were removed. No measurement was found that settles the value for a small glider outdoors. It mostly moves the trim: at 9 the Printed and Built-up references recover their distance with the tailplane 0.5 to 1 degree lower, the Open reference recovers about 80 %. `soarsim validate` reports the launch trim for this reason |
| 65 | Reynolds number floor | 1.5e4 | `aero.py`, `_eval_flat_strips`; `airfoils.py`, `_RE_GRID` | strip polars at low speed | numerical |
| 66 | Vortex core | 2 % of the chord of the strip the flow is evaluated at, for the trailing legs and the bound segment | `aero.py`, `_build_influence` | the coupled lifting-surface solve | numerical |
| 67 | Gain limit of the coupling | singular values of the lift system floored at 0.5 (the drag coupling is built from the limited solve) | `aero.py`, `_update_coupling` | near coincident wakes (a box wing, a tip fence) | numerical: caps the response at two near coincident wakes |
| 68 | Ground effect | the wake part of the induced angle, for lift and for drag, scaled by `g^2 / (1 + g^2)`, `g = 16 h / b`; lift raised by `1 + 0.14 (1 - g^2/(1+g^2))` | `aero.py`, `_eval_flat_strips` | flight within about a span of the ground | tuned: a McCormick style form, constants not fitted to data |
| 69 | Control point of the lift solve | the three-quarter-chord point of each strip, half a chord aft of its bound vortex, one chordwise panel per strip | `aero.py`, `_build_influence` | the lift slope of every surface, most at low aspect ratio | method: Weissinger, NACA TM 1120 (1947); the simulator's reduction factor was checked against a four-panel vortex lattice in `PHYSICS_VALIDATION_V2.md` |
| 70 | Two-dimensional self value | `-1 / (2 pi)` per unit section lift coefficient, added back to the diagonal of the lift influence | `aero.py`, `_build_influence` | the same | method: a straight bound vortex through the quarter chord induces `Gamma / (pi c)` at the three-quarter chord, which is what gives a section the slope 2 pi, so the section polar already holds it; a rectangular wing of aspect ratio 1.5 to 10 comes within 6 % of Helmbold's (1942) slope (`tests/test_weissinger.py`) |
| 71 | Drag angle | induced drag is the lift tilted by the downwash of the trailing legs alone, at the quarter-chord point, through a second coupling matrix | `aero.py`, `_update_coupling`, `_eval_flat_strips` | induced drag of every v2 surface | choice: the induced drag is the lift tilted by the flow at the bound vortex, which the trailing wake alone gives; the three-quarter-chord angle is the lift solve's flow condition and is larger |
| 72 | Strip width | 0.045 m target; 4 to 12 strips per panel for design v1, 8 to 12 for design v2 (`FRAME_MIN_STRIPS`) | `aero.py`, `_discretize_side`, `from_design` | resolution of every surface | numerical: with the Weissinger solve a surface of few strips is too stiff in lift. Against the vortex lattice on the five references, the reduction factor with 4 strips was +1.4 % to +4.4 % high for wings, +4.0 % to +6.1 % for tailplanes and +12.6 % to +16.6 % for fins; with 8 strips it is +1.3 % to +2.1 % for wings, +1.9 % to +2.2 % for tailplanes and +4.7 % to +7.9 % for fins (the sixth design, a kept chuck search result, is included in the ranges). Flight time did not change measurably between 4, 8 and 12 strips |
| 73 | Spanwise drag coefficient on strips | 0.012 | `aero.py`, `_eval_flat_strips` | drag from flow along the span | tuned |
| 74 | Bare member drag | skin friction 0.015 on wetted area, 0.18 on frontal area, crossflow coefficient 1.5 (rectangular) or 1.05 (round) | `aero.py`, `_discretize_boom`, `evaluate_forces_and_moments` | drag of every member without a surface | textbook-style values, none cited |
| 75 | Pod drag | skin friction `0.074 / Re^0.2`, Hoerner form factor `1 + 1.5 / f^1.5 + 7 / f^3` with fineness `f` at least 1.5, crossflow 0.45 | `aero.py`, `evaluate_forces_and_moments` | drag of every body | textbook: written from memory, none cited |
| 76 | Body Reynolds number floor | 1e4 | same | pod skin friction | numerical |
| 77 | Stability report constants | cruise CL 0.6, slopes fitted at 0, 2 and 4 degrees, 2 degrees of sideslip at 2 degrees of angle of attack, speed floor 3 m/s; launch trim searched from -10 to 12 degrees | `stability.py` | the figures `soarsim validate` reports. They do not change a flight | choice |
| 78 | Throw curve | 24 J of energy, 0.12 kg effective arm mass | `materials.py`, `THROW_ENERGY_J`, `ARM_EFFECTIVE_MASS_KG` | the launch speed limit | rule: one curve for every class |

## Not in the register

- The design v1 materials and its fixed 25 g/m2 covering. They are unsourced and frozen, and design v2
  does not read them.
- Any value in `materials.md` marked `[read]`.
- Section minimums such as the rib thickness or the printed wall limits. They are class and schema
  rules.
