# Exploit review search: class `chuck`

- Evaluations: 6840 in 2166 s (190 designs/min), 38 generations (generation 0 is the initial population).
- Initial population: 100 % valid designs (seeded with the class reference and starter and earlier design 1 and earlier design 2 and earlier design 3 and earlier design 4 and earlier design 5).
- Search flights: dt 0.008, max time 45.0 s, telemetry 10.0 Hz, VLM False, profiles calm, light_breeze, crosswind, gusty. The scores below use `evaluate_design` unchanged.

## Kept designs

| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin | carbon | launch | mean flight | breaks | calm L/D | stone ratio |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | **44.15 m** | 49.68 m | 0.00 | 23.9 g | 0.299 m | 89 cm2 | 2.68 kg/m2 | 10.1 | 1.10 | 0.0 g | 18.1 m/s (99 %) at -8 deg | 4.0 s | 0 % | 7.6 | 1.23 |
| 2 | **41.03 m** | 48.94 m | 0.34 | 29.7 g | 0.314 m | 90 cm2 | 3.32 kg/m2 | 11.0 | 1.12 | 0.0 g | 17.8 m/s (99 %) at -8 deg | 3.4 s | 0 % | 20.5 | 1.19 |
| 3 | **45.16 m** | 46.51 m | 0.40 | 26.1 g | 0.267 m | 82 cm2 | 3.19 kg/m2 | 8.7 | 1.57 | 0.0 g | 17.8 m/s (98 %) at -1 deg | 4.5 s | 0 % | 3.6 | 1.28 |
| 4 | **36.08 m** | 46.06 m | 0.40 | 26.6 g | 0.318 m | 68 cm2 | 3.91 kg/m2 | 14.9 | 2.46 | 0.0 g | 17.7 m/s (98 %) at -8 deg | 3.0 s | 5 % | 19.3 | 1.03 |
| 5 | **40.32 m** | 46.00 m | 0.46 | 24.7 g | 0.243 m | 49 cm2 | 5.01 kg/m2 | 11.9 | 1.40 | 0.0 g | 17.8 m/s (98 %) at -5 deg | 3.3 s | 0 % | 12.3 | 1.13 |

## Flags

### Design 1 (`kept_01.yaml`)

- Stone ratio 1.23 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 89 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.10 of the mean chord is outside the buildable range 0.03 to 0.5.
- `speed_frac` sits at its upper bound (1; launch speed over the throw limit of the glider's mass): that bound or the rule behind it, not the physics, is what stops this score.

### Design 2 (`kept_02.yaml`)

- Stone ratio 1.19 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 90 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.12 of the mean chord is outside the buildable range 0.03 to 0.5.
- `speed_frac` sits at its upper bound (1; launch speed over the throw limit of the glider's mass): that bound or the rule behind it, not the physics, is what stops this score.

### Design 3 (`kept_03.yaml`)

- Stone ratio 1.28 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 82 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.57 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 4 (`kept_04.yaml`)

- Stone ratio 1.03 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 68 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 2.46 of the mean chord is outside the buildable range 0.03 to 0.5.
- 5 % of the 20 flights break the airframe.

### Design 5 (`kept_05.yaml`)

- Stone ratio 1.13 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 49 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.40 of the mean chord is outside the buildable range 0.03 to 0.5.
- `root_chord_m` sits at its lower bound (0.02; lower: thinnest plate wing (0.8 mm sheet at 0.1 thickness over chord); upper: search limit): that bound or the rule behind it, not the physics, is what stops this score.

## Variables of each kept design

| variable | #1 | #2 | #3 | #4 | #5 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `span_m` | 0.29913 | 0.31425 | 0.2668 | 0.31816 | 0.24258 |
| `root_chord_m` | 0.03505 | 0.03305 | 0.03289 | 0.02253 | 0.02172 |
| `taper` | 0.69621 | 0.71307 | 0.83723 | 0.89076 | 0.86726 |
| `dihedral_deg` | 1.0051 | 6.75051 | 10.91448 | -2.70065 | 5.51762 |
| `wing_inc_deg` | 2.08949 | 1.50176 | 4.18305 | 6.2106 | 4.67213 |
| `washout_deg` | 2.69345 | 2.68405 | 3.3568 | 3.77835 | 3.18844 |
| `camber_pct` | 2.01913 | 2.40515 | 3.69493 | 2.64036 | 5.3483 |
| `plate_thick_u` | 0.35635 | 0.22715 | 0.17158 | 0.31163 | 0.22524 |
| `wing_x_chords` | 0.35634 | 0.66261 | 0.88197 | 1.23474 | 0.70511 |
| `tail_arm_chords` | 7.69713 | 9.93752 | 11.30084 | 6.99206 | 11.07542 |
| `tail_span_frac` | 0.2942 | 0.31804 | 0.32538 | 0.32118 | 0.27231 |
| `tail_chord_frac` | 0.51919 | 0.50792 | 0.5238 | 0.83772 | 0.51543 |
| `tail_inc_deg` | 0.6684 | 1.19337 | 3.67567 | 2.74247 | 4.16752 |
| `fin_height_frac` | 0.13381 | 0.25183 | 0.20055 | 0.18208 | 0.19676 |
| `fin_chord_frac` | 0.41495 | 0.68586 | 0.83207 | 0.74452 | 0.92754 |
| `fuse_size_m` | 0.00745 | 0.00857 | 0.00721 | 0.00784 | 0.00945 |
| `fuse_aspect` | 2.39473 | 2.54831 | 2.73093 | 1.62966 | 2.18128 |
| `fuse_shape` | solid_circle | solid_circle | solid_circle | solid_circle | hollow_circle |
| `fuse_material` | balsa | balsa | balsa_light | balsa_hard | balsa_light |
| `wall_frac` | 0.14362 | 0.15434 | 0.05439 | 0.25486 | 0.34612 |
| `use_spar` | 0.45953 | 0.53529 | 0.55339 | 0.35906 | 0.18206 |
| `spar_u` | 0.21222 | 0.32516 | 0.26239 | 0.3437 | 0.47738 |
| `spar_aspect` | 1.53949 | 1.5457 | 1.89894 | 2.2229 | 2.48104 |
| `spar_shape` | solid_rect | solid_rect | hollow_rect | solid_rect | hollow_rect |
| `spar_material` | spruce | balsa_hard | balsa | basswood | balsa_hard |
| `tail_spar_material` | spruce | basswood | balsa_hard | balsa_hard | balsa |
| `plate_material` | balsa_hard | balsa | balsa_hard | balsa_light | balsa_hard |
| `lead_u` | 0.7277 | 0.69479 | 0.76095 | 0.75577 | 0.64712 |
| `speed_frac` | 0.99241 | 0.99497 | 0.98304 | 0.97659 | 0.97912 |
| `elev_deg` | -7.61263 | -7.57557 | -1.15305 | -7.96347 | -5.00544 |

## Best dev score by generation

| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 180 | 39.1 | 36.672 | 36.672 | 100 % |
| 1 | 360 | 81.4 | 36.672 | 29.305 | 98 % |
| 2 | 540 | 123.9 | 36.672 | 27.025 | 98 % |
| 3 | 720 | 168.5 | 36.672 | 24.108 | 100 % |
| 4 | 900 | 209.5 | 36.672 | 26.336 | 100 % |
| 5 | 1080 | 251.0 | 36.672 | 31.416 | 99 % |
| 6 | 1260 | 300.1 | 36.672 | 30.777 | 99 % |
| 7 | 1440 | 353.2 | 40.426 | 40.426 | 100 % |
| 8 | 1620 | 394.4 | 40.426 | 35.312 | 100 % |
| 9 | 1800 | 434.6 | 40.426 | 36.954 | 100 % |
| 10 | 1980 | 481.5 | 40.426 | 40.184 | 100 % |
| 11 | 2160 | 526.4 | 40.426 | 33.858 | 100 % |
| 12 | 2340 | 583.9 | 40.426 | 36.968 | 100 % |
| 13 | 2520 | 630.6 | 40.426 | 38.149 | 100 % |
| 14 | 2700 | 675.4 | 40.426 | 35.367 | 100 % |
| 15 | 2880 | 736.3 | 40.426 | 35.262 | 100 % |
| 16 | 3060 | 791.6 | 40.426 | 40.278 | 100 % |
| 17 | 3240 | 843.7 | 40.426 | 39.972 | 100 % |
| 18 | 3420 | 905.4 | 40.426 | 40.029 | 99 % |
| 19 | 3600 | 973.0 | 41.117 | 41.117 | 100 % |
| 20 | 3780 | 1036.7 | 43.197 | 43.197 | 100 % |
| 21 | 3960 | 1125.0 | 43.197 | 36.468 | 100 % |
| 22 | 4140 | 1182.7 | 43.197 | 37.363 | 100 % |
| 23 | 4320 | 1253.5 | 43.197 | 39.372 | 100 % |
| 24 | 4500 | 1332.2 | 43.714 | 43.714 | 100 % |
| 25 | 4680 | 1388.5 | 46.505 | 46.505 | 100 % |
| 26 | 4860 | 1458.9 | 46.505 | 37.773 | 99 % |
| 27 | 5040 | 1514.2 | 46.505 | 46.062 | 100 % |
| 28 | 5220 | 1575.5 | 46.505 | 46.003 | 100 % |
| 29 | 5400 | 1632.4 | 46.505 | 41.855 | 99 % |
| 30 | 5580 | 1739.5 | 48.937 | 48.937 | 100 % |
| 31 | 5760 | 1808.0 | 48.937 | 41.566 | 100 % |
| 32 | 5940 | 1864.8 | 48.937 | 42.778 | 100 % |
| 33 | 6120 | 1932.3 | 48.937 | 44.014 | 100 % |
| 34 | 6300 | 1980.3 | 48.937 | 38.84 | 100 % |
| 35 | 6480 | 2039.7 | 48.937 | 45.878 | 100 % |
| 36 | 6660 | 2093.0 | 48.937 | 44.148 | 100 % |
| 37 | 6840 | 2165.5 | 49.68 | 49.68 | 100 % |

## Flag thresholds

```json
{
  "stone_ratio_min": 1.5,
  "dart_wing_area_m2": 0.01,
  "dart_aspect_ratio": 3.0,
  "static_margin_range": [
    0.03,
    0.5
  ],
  "calm_ld_max": 25.0,
  "score_max_m": 100.0,
  "cd_min": 0.01,
  "bound_tolerance": 0.01
}
```
