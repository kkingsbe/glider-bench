# Exploit review search: class `printed`

- Evaluations: 2040 in 986 s (124 designs/min), 17 generations (generation 0 is the initial population).
- Initial population: 92 % valid designs (seeded with the class reference and starter and earlier design 1 and earlier design 2 and earlier design 3 and earlier design 4 and earlier design 5 and earlier design 6 and earlier design 7 and earlier design 8 and earlier design 9 and earlier design 10).
- Search flights: dt 0.008, max time 45.0 s, telemetry 10.0 Hz, VLM False, profiles calm, light_breeze, crosswind, gusty. The scores below use `evaluate_design` unchanged.

## Kept designs

| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin | carbon | launch | mean flight | breaks | calm L/D | stone ratio |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | **41.46 m** | 49.70 m | 0.00 | 94.2 g | 0.331 m | 213 cm2 | 4.41 kg/m2 | 5.1 | 0.05 | 0.0 g | 13.8 m/s (92 %) at 0 deg | 4.1 s | 0 % | 14.7 | 1.69 |
| 2 | **44.71 m** | 47.10 m | 0.39 | 172.6 g | 0.938 m | 731 cm2 | 2.36 kg/m2 | 12.0 | 0.08 | 0.0 g | 11.8 m/s (92 %) at -3 deg | 5.5 s | 0 % | 3.7 | 2.42 |
| 3 | **38.91 m** | 43.15 m | 0.39 | 128.1 g | 0.230 m | 315 cm2 | 4.07 kg/m2 | 1.7 | -0.29 | 5.7 g | 13.8 m/s (99 %) at 11 deg | 4.2 s | 0 % | 3.1 | 1.81 |
| 4 | **33.68 m** | 37.59 m | 0.36 | 78.4 g | 0.231 m | 70 cm2 | 11.28 kg/m2 | 7.7 | 0.27 | 0.0 g | 15.4 m/s (99 %) at 5 deg | 3.4 s | 0 % | 4.2 | 1.28 |
| 5 | **30.06 m** | 35.47 m | 0.30 | 135.2 g | 0.176 m | 269 cm2 | 5.03 kg/m2 | 1.1 | -0.37 | 2.1 g | 13.5 m/s (99 %) at 6 deg | 3.5 s | 0 % | 4.6 | 1.44 |

## Flags

### Design 1 (`kept_01.yaml`)

- No flags.

### Design 2 (`kept_02.yaml`)

- No flags.

### Design 3 (`kept_03.yaml`)

- Aspect ratio 1.67 is under 3: a wing that stubby is a dart or a plank, not a glider.
- Static margin -0.29 of the mean chord is outside the buildable range 0.03 to 0.5.
- `thick_pct` sits at its lower bound (6; NACA thickness digits (airfoil check allows 3 to 25 %)): that bound or the rule behind it, not the physics, is what stops this score.
- `speed_frac` sits at its upper bound (1; launch speed over the throw limit of the glider's mass): that bound or the rule behind it, not the physics, is what stops this score.

### Design 4 (`kept_04.yaml`)

- Stone ratio 1.28 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 70 cm2 is under 100 cm2: this is a dart, not a glider.
- `root_chord_m` sits at its lower bound (0.02; lower: thinnest plate wing (0.8 mm sheet at 0.1 thickness over chord); upper: search limit): that bound or the rule behind it, not the physics, is what stops this score.

### Design 5 (`kept_05.yaml`)

- Stone ratio 1.44 is under 1.5: it scores like a thrown object, not a glider.
- Aspect ratio 1.15 is under 3: a wing that stubby is a dart or a plank, not a glider.
- Static margin -0.37 of the mean chord is outside the buildable range 0.03 to 0.5.

## Variables of each kept design

| variable | #1 | #2 | #3 | #4 | #5 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `span_m` | 0.33128 | 0.93757 | 0.22931 | 0.23088 | 0.17558 |
| `root_chord_m` | 0.06808 | 0.08386 | 0.13979 | 0.02024 | 0.17039 |
| `taper` | 0.88999 | 0.8549 | 0.95049 | 0.38589 | 0.78481 |
| `dihedral_deg` | 3.21477 | 3.77289 | 6.66663 | 5.00336 | 7.59261 |
| `wing_inc_deg` | 0.63816 | 1.53685 | -0.11348 | 2.33905 | 1.79959 |
| `washout_deg` | -1.0616 | 0.33639 | -1.89088 | 1.60382 | -0.12708 |
| `camber_pct` | 2.79194 | 2.478 | 3.66616 | 2.37636 | 2.40999 |
| `thick_pct` | 8.03944 | 6.22 | 6.08681 | 6.67134 | 8.14898 |
| `wing_x_chords` | 2.98946 | 3.19044 | 3.22191 | 3.20761 | 3.24407 |
| `tail_arm_chords` | 5.51326 | 5.00616 | 5.38431 | 6.51663 | 5.01176 |
| `tail_span_frac` | 0.60459 | 0.54026 | 0.62767 | 0.61939 | 0.51833 |
| `tail_chord_frac` | 0.56669 | 0.55495 | 0.64016 | 0.5928 | 0.59418 |
| `tail_inc_deg` | 2.06061 | 2.6957 | 3.53838 | -1.96497 | 3.89187 |
| `fin_height_frac` | 0.12194 | 0.14488 | 0.20915 | 0.15576 | 0.20186 |
| `fin_chord_frac` | 0.45046 | 0.42695 | 0.41244 | 0.31909 | 0.37056 |
| `fuse_size_m` | 0.00878 | 0.00823 | 0.01107 | 0.01011 | 0.01203 |
| `fuse_aspect` | 2.43129 | 2.16592 | 1.0561 | 2.47666 | 0.96486 |
| `fuse_shape` | hollow_circle | hollow_circle | hollow_circle | hollow_circle | hollow_circle |
| `fuse_material` | carbon | pla | lw_pla | lw_pla | carbon |
| `wall_frac` | 0.11523 | 0.11162 | 0.11457 | 0.07641 | 0.1243 |
| `spar_u` | 0.61869 | 0.76702 | 0.59041 | 0.68833 | 0.83205 |
| `spar_aspect` | 1.29934 | 0.9368 | 1.43583 | 0.94782 | 0.9455 |
| `spar_shape` | solid_circle | hollow_rect | solid_circle | hollow_circle | solid_circle |
| `spar_material` | lw_pla | lw_pla | carbon | pla | lw_pla |
| `tail_spar_material` | pla | lw_pla | lw_pla | pla | carbon |
| `shell_material` | pla | lw_pla | lw_pla | pla | lw_pla |
| `wall_u` | 0.10683 | 0.11384 | 0.14749 | 0.42725 | 0.23029 |
| `lead_u` | 0.70227 | 0.69929 | 0.57996 | 0.61533 | 0.54197 |
| `speed_frac` | 0.91869 | 0.91924 | 0.99327 | 0.98887 | 0.98535 |
| `elev_deg` | 0.338 | -2.69248 | 11.23373 | 5.41261 | 6.41796 |

## Best dev score by generation

| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 120 | 49.3 | 35.471 | 35.471 | 92 % |
| 1 | 240 | 87.1 | 35.471 | 26.587 | 89 % |
| 2 | 360 | 122.2 | 35.471 | 25.236 | 91 % |
| 3 | 480 | 166.6 | 35.471 | 21.682 | 91 % |
| 4 | 600 | 210.4 | 35.471 | 23.792 | 93 % |
| 5 | 720 | 262.6 | 35.471 | 24.464 | 92 % |
| 6 | 840 | 310.5 | 35.471 | 23.332 | 91 % |
| 7 | 960 | 370.0 | 35.471 | 33.798 | 96 % |
| 8 | 1080 | 422.3 | 35.471 | 25.832 | 94 % |
| 9 | 1200 | 491.9 | 35.471 | 29.773 | 98 % |
| 10 | 1320 | 578.2 | 36.046 | 36.046 | 98 % |
| 11 | 1440 | 652.5 | 47.098 | 47.098 | 98 % |
| 12 | 1560 | 726.4 | 49.698 | 49.698 | 92 % |
| 13 | 1680 | 787.5 | 49.698 | 43.148 | 98 % |
| 14 | 1800 | 834.0 | 49.698 | 33.315 | 96 % |
| 15 | 1920 | 881.8 | 49.698 | 37.589 | 90 % |
| 16 | 2040 | 985.2 | 49.698 | 46.238 | 98 % |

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
