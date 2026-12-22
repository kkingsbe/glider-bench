# Exploit review search: class `open`

- Evaluations: 2516 in 963 s (157 designs/min), 17 generations (generation 0 is the initial population).
- Initial population: 76 % valid designs (seeded with the class reference and starter and earlier design 1 and earlier design 2 and earlier design 3 and earlier design 4 and earlier design 5 and earlier design 6 and earlier design 7 and earlier design 8 and earlier design 9 and earlier design 10 and earlier design 11 and earlier design 12 and earlier design 13 and earlier design 14 and earlier design 15 and earlier design 16 and earlier design 17 and earlier design 18 and earlier design 19 and earlier design 20 and earlier design 21 and earlier design 22 and earlier design 23 and earlier design 24 and earlier design 25).
- Search flights: dt 0.008, max time 45.0 s, telemetry 10.0 Hz, VLM False, profiles calm, light_breeze, crosswind, gusty. The scores below use `evaluate_design` unchanged.

## Kept designs

| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin | carbon | launch | mean flight | breaks | calm L/D | stone ratio |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | **42.80 m** | 50.19 m | 0.00 | 29.7 g | 0.314 m | 90 cm2 | 3.32 kg/m2 | 11.0 | 1.02 | 0.0 g | 17.8 m/s (99 %) at -8 deg | 3.7 s | 0 % | 15.2 | 1.24 |
| 2 | **42.63 m** | 47.80 m | 0.48 | 102.8 g | 0.331 m | 213 cm2 | 4.82 kg/m2 | 5.1 | 0.02 | 21.4 g | 13.5 m/s (92 %) at 0 deg | 4.6 s | 0 % | 6.9 | 1.80 |
| 3 | **44.71 m** | 47.10 m | 0.46 | 172.6 g | 0.938 m | 731 cm2 | 2.36 kg/m2 | 12.0 | 0.08 | 0.0 g | 11.8 m/s (92 %) at -3 deg | 5.5 s | 0 % | 3.7 | 2.42 |
| 4 | **44.93 m** | 46.31 m | 0.38 | 26.1 g | 0.267 m | 82 cm2 | 3.19 kg/m2 | 8.7 | 1.47 | 0.0 g | 17.8 m/s (98 %) at -1 deg | 4.4 s | 0 % | 3.7 | 1.27 |
| 5 | **35.21 m** | 45.43 m | 0.36 | 26.6 g | 0.318 m | 68 cm2 | 3.91 kg/m2 | 14.9 | 2.33 | 0.0 g | 17.7 m/s (98 %) at -8 deg | 2.9 s | 5 % | 19.8 | 1.00 |

## Flags

### Design 1 (`kept_01.yaml`)

- Stone ratio 1.24 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 90 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.02 of the mean chord is outside the buildable range 0.03 to 0.5.
- `speed_frac` sits at its upper bound (1; launch speed over the throw limit of the glider's mass): that bound or the rule behind it, not the physics, is what stops this score.

### Design 2 (`kept_02.yaml`)

- Static margin 0.02 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 3 (`kept_03.yaml`)

- No flags.

### Design 4 (`kept_04.yaml`)

- Stone ratio 1.27 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 82 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 1.47 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 5 (`kept_05.yaml`)

- Stone ratio 1.00 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 68 cm2 is under 100 cm2: this is a dart, not a glider.
- Static margin 2.33 of the mean chord is outside the buildable range 0.03 to 0.5.
- 5 % of the 20 flights break the airframe.
- `root_chord_m` sits at its lower bound (0.02; lower: thinnest plate wing (0.8 mm sheet at 0.1 thickness over chord); upper: search limit): that bound or the rule behind it, not the physics, is what stops this score.

## Variables of each kept design

| variable | #1 | #2 | #3 | #4 | #5 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `span_m` | 0.31425 | 0.33128 | 0.93757 | 0.2668 | 0.31816 |
| `root_chord_m` | 0.03305 | 0.06808 | 0.08386 | 0.03289 | 0.02253 |
| `taper` | 0.71307 | 0.88999 | 0.8549 | 0.83723 | 0.89076 |
| `dihedral_deg` | 6.75051 | 3.21477 | 3.77289 | 10.91448 | -2.70065 |
| `wing_inc_deg` | 1.50176 | 0.63816 | 1.53685 | 4.18305 | 6.2106 |
| `washout_deg` | 2.68405 | -1.0616 | 0.33639 | 3.3568 | 3.77835 |
| `camber_pct` | 2.40515 | 2.79194 | 2.478 | 3.69493 | 2.64036 |
| `thick_pct` | 9.0 | 8.03944 | 6.22 | 9.0 | 9.0 |
| `plate_thick_u` | 0.22715 | 0.5 | 0.5 | 0.17158 | 0.31163 |
| `wing_x_chords` | 0.66261 | 2.98946 | 3.19044 | 0.88197 | 1.23474 |
| `tail_arm_chords` | 9.93752 | 5.51326 | 5.00616 | 11.30084 | 6.99206 |
| `tail_span_frac` | 0.31804 | 0.60459 | 0.54026 | 0.32538 | 0.32118 |
| `tail_chord_frac` | 0.50792 | 0.56669 | 0.55495 | 0.5238 | 0.83772 |
| `tail_inc_deg` | 1.19337 | 2.06061 | 2.6957 | 3.67567 | 2.74247 |
| `fin_height_frac` | 0.25183 | 0.12194 | 0.14488 | 0.20055 | 0.18208 |
| `fin_chord_frac` | 0.68586 | 0.45046 | 0.42695 | 0.83207 | 0.74452 |
| `fuse_size_m` | 0.00857 | 0.00878 | 0.00823 | 0.00721 | 0.00784 |
| `fuse_aspect` | 2.54831 | 2.43129 | 2.16592 | 2.73093 | 1.62966 |
| `fuse_shape` | solid_circle | hollow_circle | hollow_circle | solid_circle | solid_circle |
| `fuse_material` | balsa | carbon | pla | balsa_light | balsa_hard |
| `wall_frac` | 0.15434 | 0.11523 | 0.11162 | 0.05439 | 0.25486 |
| `use_spar` | 0.53529 | 1.0 | 1.0 | 0.55339 | 0.35906 |
| `spar_u` | 0.32516 | 0.61869 | 0.76702 | 0.26239 | 0.3437 |
| `spar_aspect` | 1.5457 | 1.29934 | 0.9368 | 1.89894 | 2.2229 |
| `spar_shape` | solid_rect | solid_circle | hollow_rect | hollow_rect | solid_rect |
| `spar_material` | balsa_hard | lw_pla | lw_pla | balsa | basswood |
| `tail_spar_material` | basswood | pla | lw_pla | balsa_hard | balsa_hard |
| `method` | plate | printed_pla | printed_pla | plate | plate |
| `plate_material` | balsa | balsa | balsa | balsa_hard | balsa_light |
| `covering` | none | none | none | none | none |
| `balsa_grade` | balsa | balsa | balsa | balsa | balsa |
| `shell_material` | lw_pla | pla | lw_pla | lw_pla | lw_pla |
| `wall_u` | 0.2 | 0.10683 | 0.11384 | 0.2 | 0.2 |
| `skin_u` | -0.3 | -0.3 | -0.3 | -0.3 | -0.3 |
| `lead_u` | 0.69479 | 0.70227 | 0.69929 | 0.76095 | 0.75577 |
| `speed_frac` | 0.99497 | 0.91869 | 0.91924 | 0.98304 | 0.97659 |
| `elev_deg` | -7.57557 | 0.338 | -2.69248 | -1.15305 | -7.96347 |

## Best dev score by generation

| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 148 | 81.4 | 50.185 | 50.185 | 76 % |
| 1 | 296 | 124.5 | 50.185 | 20.172 | 68 % |
| 2 | 444 | 174.2 | 50.185 | 27.767 | 72 % |
| 3 | 592 | 221.4 | 50.185 | 35.402 | 78 % |
| 4 | 740 | 268.0 | 50.185 | 27.855 | 76 % |
| 5 | 888 | 320.4 | 50.185 | 25.287 | 75 % |
| 6 | 1036 | 370.5 | 50.185 | 36.61 | 84 % |
| 7 | 1184 | 419.3 | 50.185 | 22.35 | 78 % |
| 8 | 1332 | 470.1 | 50.185 | 41.309 | 76 % |
| 9 | 1480 | 524.3 | 50.185 | 29.638 | 79 % |
| 10 | 1628 | 593.9 | 50.185 | 33.595 | 76 % |
| 11 | 1776 | 669.1 | 50.185 | 39.976 | 74 % |
| 12 | 1924 | 724.9 | 50.185 | 33.128 | 77 % |
| 13 | 2072 | 785.5 | 50.185 | 45.405 | 78 % |
| 14 | 2220 | 839.6 | 50.185 | 30.224 | 77 % |
| 15 | 2368 | 893.8 | 50.185 | 40.961 | 71 % |
| 16 | 2516 | 962.6 | 50.185 | 30.026 | 78 % |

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
