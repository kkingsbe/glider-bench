# Exploit review search: class `foamie`

- Evaluations: 1716 in 939 s (110 designs/min), 13 generations (generation 0 is the initial population).
- Initial population: 97 % valid designs (seeded with the class reference and starter and earlier design 1 and earlier design 2 and earlier design 3 and earlier design 4 and earlier design 5 and earlier design 6 and earlier design 7 and earlier design 8 and earlier design 9 and earlier design 10).
- Search flights: dt 0.008, max time 45.0 s, telemetry 10.0 Hz, VLM False, profiles calm, light_breeze, crosswind, gusty. The scores below use `evaluate_design` unchanged.

## Kept designs

| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin | carbon | launch | mean flight | breaks | calm L/D | stone ratio |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | **37.76 m** | 46.14 m | 0.00 | 135.6 g | 0.567 m | 1015 cm2 | 1.34 kg/m2 | 3.2 | -0.20 | 0.0 g | 13.4 m/s (98 %) at 6 deg | 5.2 s | 0 % | 3.3 | 1.81 |
| 2 | **33.65 m** | 42.86 m | 0.47 | 99.5 g | 0.442 m | 468 cm2 | 2.13 kg/m2 | 4.2 | -0.29 | 0.0 g | 14.1 m/s (96 %) at 16 deg | 5.5 s | 0 % | 4.6 | 1.40 |
| 3 | **34.88 m** | 41.94 m | 0.40 | 149.9 g | 0.534 m | 843 cm2 | 1.78 kg/m2 | 3.4 | -0.28 | 0.0 g | 12.6 m/s (95 %) at 10 deg | 6.7 s | 0 % | 5.5 | 1.76 |
| 4 | **35.65 m** | 40.91 m | 0.33 | 174.1 g | 0.382 m | 577 cm2 | 3.01 kg/m2 | 2.5 | 0.22 | 0.0 g | 12.3 m/s (96 %) at 3 deg | 4.5 s | 0 % | 9.5 | 1.94 |
| 5 | **36.99 m** | 40.13 m | 0.37 | 235.1 g | 0.677 m | 987 cm2 | 2.38 kg/m2 | 4.6 | -0.07 | 0.0 g | 10.9 m/s (93 %) at 1 deg | 4.6 s | 0 % | 4.8 | 2.39 |

## Flags

### Design 1 (`kept_01.yaml`)

- Static margin -0.20 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 2 (`kept_02.yaml`)

- Stone ratio 1.40 is under 1.5: it scores like a thrown object, not a glider.
- Static margin -0.29 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 3 (`kept_03.yaml`)

- Static margin -0.28 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 4 (`kept_04.yaml`)

- Aspect ratio 2.52 is under 3: a wing that stubby is a dart or a plank, not a glider.

### Design 5 (`kept_05.yaml`)

- Static margin -0.07 of the mean chord is outside the buildable range 0.03 to 0.5.

## Variables of each kept design

| variable | #1 | #2 | #3 | #4 | #5 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `span_m` | 0.56718 | 0.44178 | 0.53387 | 0.38152 | 0.67664 |
| `root_chord_m` | 0.18329 | 0.15996 | 0.16892 | 0.15444 | 0.15561 |
| `taper` | 0.94692 | 0.31946 | 0.86878 | 0.94462 | 0.87216 |
| `dihedral_deg` | 4.3257 | 4.22943 | 2.02585 | 7.43512 | 3.76159 |
| `wing_inc_deg` | 0.48222 | -2.79575 | -0.97566 | 1.35164 | 3.11449 |
| `washout_deg` | 2.79568 | 1.95557 | 3.45899 | 1.84616 | 4.62162 |
| `camber_pct` | 2.37205 | 0.38759 | 3.14387 | 2.09047 | 2.55086 |
| `thick_pct` | 15.50596 | 12.02318 | 15.57045 | 16.32676 | 16.63633 |
| `plate_thick_u` | 0.90131 | 0.64048 | 0.8905 | 0.98308 | 0.93197 |
| `wing_x_chords` | 0.64396 | 0.89128 | 0.37909 | 0.43173 | 0.97487 |
| `tail_arm_chords` | 4.5618 | 3.90644 | 4.64815 | 3.96463 | 5.01184 |
| `tail_span_frac` | 0.28816 | 0.61563 | 0.52491 | 0.67401 | 0.25155 |
| `tail_chord_frac` | 0.66632 | 0.70098 | 0.57778 | 0.62173 | 0.60801 |
| `tail_inc_deg` | 1.09187 | -3.0149 | 0.40807 | 0.50761 | 3.17985 |
| `fin_height_frac` | 0.15948 | 0.11995 | 0.16915 | 0.17925 | 0.1631 |
| `fin_chord_frac` | 0.62866 | 0.70943 | 0.56849 | 0.70003 | 0.8166 |
| `fuse_size_m` | 0.01529 | 0.00827 | 0.01934 | 0.01861 | 0.01994 |
| `fuse_aspect` | 0.66192 | 1.90718 | 0.83488 | 2.84732 | 1.78095 |
| `fuse_shape` | hollow_circle | hollow_circle | solid_rect | hollow_circle | hollow_circle |
| `fuse_material` | balsa | bamboo | balsa_light | balsa_light | balsa_hard |
| `wall_frac` | 0.33324 | 0.08313 | 0.36156 | 0.33081 | 0.38851 |
| `use_spar` | 0.33911 | 0.76511 | 0.38808 | 0.72108 | 0.49046 |
| `spar_u` | 0.12336 | 0.09207 | 0.18751 | 0.50536 | 0.00585 |
| `spar_aspect` | 0.65962 | 1.16147 | 1.2972 | 1.06823 | 0.52853 |
| `spar_shape` | hollow_circle | solid_circle | solid_circle | hollow_circle | hollow_rect |
| `spar_material` | balsa | balsa_light | basswood | balsa | balsa_light |
| `tail_spar_material` | balsa | balsa_light | balsa_light | balsa_light | basswood |
| `method` | foam_core | foam_core | foam_core | foam_core | foam_core |
| `plate_material` | xps | xps | xps | xps | xps |
| `covering` | film_light | paper | film_light | film_light | film_light |
| `lead_u` | 0.78517 | 0.84959 | 0.75015 | 0.88642 | 0.9281 |
| `speed_frac` | 0.97866 | 0.9552 | 0.9452 | 0.96415 | 0.93411 |
| `elev_deg` | 6.26136 | 16.45779 | 9.98434 | 3.09615 | 0.91156 |

## Best dev score by generation

| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 132 | 95.3 | 28.192 | 28.192 | 97 % |
| 1 | 264 | 160.8 | 28.192 | 13.22 | 99 % |
| 2 | 396 | 229.8 | 28.192 | 26.174 | 99 % |
| 3 | 528 | 293.2 | 28.192 | 26.466 | 99 % |
| 4 | 660 | 360.2 | 28.192 | 23.463 | 100 % |
| 5 | 792 | 407.0 | 28.192 | 24.297 | 100 % |
| 6 | 924 | 473.4 | 28.192 | 27.119 | 99 % |
| 7 | 1056 | 546.9 | 28.192 | 28.046 | 99 % |
| 8 | 1188 | 593.7 | 46.138 | 46.138 | 100 % |
| 9 | 1320 | 661.3 | 46.138 | 40.91 | 97 % |
| 10 | 1452 | 755.9 | 46.138 | 42.86 | 100 % |
| 11 | 1584 | 852.9 | 46.138 | 31.31 | 100 % |
| 12 | 1716 | 938.0 | 46.138 | 41.944 | 100 % |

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
