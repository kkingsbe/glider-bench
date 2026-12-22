# Exploit review search: class `built_up`

- Evaluations: 1364 in 963 s (85 designs/min), 11 generations (generation 0 is the initial population).
- Initial population: 92 % valid designs (seeded with the class reference and starter and earlier design 1 and earlier design 2 and earlier design 3 and earlier design 4 and earlier design 5 and earlier design 6 and earlier design 7 and earlier design 8 and earlier design 9 and earlier design 10).
- Search flights: dt 0.008, max time 45.0 s, telemetry 10.0 Hz, VLM False, profiles calm, light_breeze, crosswind, gusty. The scores below use `evaluate_design` unchanged.

## Kept designs

| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin | carbon | launch | mean flight | breaks | calm L/D | stone ratio |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | **36.08 m** | 45.59 m | 0.00 | 316.5 g | 1.108 m | 2980 cm2 | 1.06 kg/m2 | 4.1 | -0.06 | 0.0 g | 10.2 m/s (97 %) at -9 deg | 5.5 s | 0 % | 10.5 | 2.80 |
| 2 | **28.46 m** | 41.26 m | 0.34 | 156.4 g | 0.592 m | 1568 cm2 | 1.00 kg/m2 | 2.2 | -0.07 | 0.0 g | 12.3 m/s (93 %) at 10 deg | 6.4 s | 0 % | 7.7 | 1.47 |
| 3 | **40.22 m** | 40.66 m | 0.44 | 79.7 g | 1.198 m | 891 cm2 | 0.89 kg/m2 | 16.1 | -0.07 | 0.0 g | 14.0 m/s (90 %) at 12 deg | 6.2 s | 0 % | 5.7 | 1.53 |
| 4 | **25.89 m** | 38.96 m | 0.52 | 212.5 g | 0.891 m | 1990 cm2 | 1.07 kg/m2 | 4.0 | 0.25 | 0.0 g | 10.5 m/s (87 %) at 4 deg | 3.5 s | 50 % | 18.2 | 1.58 |
| 5 | **36.92 m** | 34.91 m | 0.52 | 25.0 g | 0.299 m | 97 cm2 | 2.57 kg/m2 | 9.2 | 0.26 | 0.0 g | 18.1 m/s (99 %) at -8 deg | 4.1 s | 0 % | 2.5 | 1.04 |

## Flags

### Design 1 (`kept_01.yaml`)

- Static margin -0.06 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 2 (`kept_02.yaml`)

- Stone ratio 1.47 is under 1.5: it scores like a thrown object, not a glider.
- Aspect ratio 2.23 is under 3: a wing that stubby is a dart or a plank, not a glider.
- Static margin -0.07 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 3 (`kept_03.yaml`)

- Static margin -0.07 of the mean chord is outside the buildable range 0.03 to 0.5.

### Design 4 (`kept_04.yaml`)

- 50 % of the 20 flights break the airframe.

### Design 5 (`kept_05.yaml`)

- Stone ratio 1.04 is under 1.5: it scores like a thrown object, not a glider.
- Wing area 97 cm2 is under 100 cm2: this is a dart, not a glider.
- `speed_frac` sits at its upper bound (1; launch speed over the throw limit of the glider's mass): that bound or the rule behind it, not the physics, is what stops this score.

## Variables of each kept design

| variable | #1 | #2 | #3 | #4 | #5 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `span_m` | 1.10797 | 0.59161 | 1.19749 | 0.88813 | 0.29913 |
| `root_chord_m` | 0.28263 | 0.27892 | 0.08189 | 0.30088 | 0.03505 |
| `taper` | 0.90263 | 0.89826 | 0.81432 | 0.44293 | 0.69621 |
| `dihedral_deg` | 1.70907 | 1.81854 | 2.92257 | 13.33144 | 1.0051 |
| `wing_inc_deg` | 1.25804 | -2.44461 | -0.94687 | -5.68812 | 2.08949 |
| `washout_deg` | 0.07537 | 0.27354 | 1.27635 | 4.08127 | 2.69345 |
| `camber_pct` | 2.43342 | 2.47714 | 1.50599 | 2.33122 | 2.01913 |
| `thick_pct` | 7.8181 | 8.03116 | 8.54435 | 8.68219 | 12.0 |
| `wing_x_chords` | 2.7686 | 2.3319 | 1.66909 | 2.28752 | 0.35634 |
| `tail_arm_chords` | 6.66673 | 5.13981 | 8.36624 | 4.01856 | 7.69713 |
| `tail_span_frac` | 0.58181 | 0.70866 | 0.44427 | 0.71164 | 0.2942 |
| `tail_chord_frac` | 0.32596 | 0.28322 | 0.60083 | 0.42412 | 0.51919 |
| `tail_inc_deg` | 1.48932 | -2.2934 | -0.04046 | -5.87159 | 0.6684 |
| `fin_height_frac` | 0.18618 | 0.17981 | 0.12004 | 0.25726 | 0.13381 |
| `fin_chord_frac` | 0.87017 | 0.83156 | 0.63009 | 0.95735 | 0.41495 |
| `fuse_size_m` | 0.01515 | 0.01359 | 0.01514 | 0.01305 | 0.00745 |
| `fuse_aspect` | 0.89395 | 1.5726 | 1.50773 | 1.82284 | 2.39473 |
| `fuse_shape` | hollow_rect | hollow_rect | hollow_circle | solid_circle | solid_circle |
| `fuse_material` | balsa_light | balsa_light | balsa_light | spruce | balsa |
| `wall_frac` | 0.13592 | 0.23441 | 0.17714 | 0.32321 | 0.14362 |
| `spar_u` | 0.50103 | 0.32047 | 0.58784 | 0.39169 | 0.21222 |
| `spar_aspect` | 2.21428 | 1.81918 | 2.76047 | 0.85922 | 1.53949 |
| `spar_shape` | hollow_rect | solid_rect | solid_rect | hollow_circle | solid_rect |
| `spar_material` | bamboo | basswood | balsa | spruce | spruce |
| `tail_spar_material` | balsa_hard | balsa_hard | basswood | balsa_hard | spruce |
| `covering` | mylar_23 | film_standard | tissue | film_standard | film_light |
| `balsa_grade` | balsa | balsa | balsa | balsa_light | balsa |
| `skin_u` | 0.13324 | -0.24768 | 0.73663 | 0.58484 | 0.35 |
| `lead_u` | 0.51896 | 0.58383 | 0.46242 | 0.62743 | 0.7277 |
| `speed_frac` | 0.97219 | 0.93125 | 0.90166 | 0.87146 | 0.99241 |
| `elev_deg` | -9.46571 | 10.21126 | 12.42895 | 3.88772 | -7.61263 |

## Best dev score by generation

| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 124 | 57.9 | 41.262 | 41.262 | 92 % |
| 1 | 248 | 118.4 | 41.262 | 20.588 | 95 % |
| 2 | 372 | 194.8 | 41.262 | 25.57 | 96 % |
| 3 | 496 | 283.6 | 41.262 | 24.863 | 97 % |
| 4 | 620 | 379.4 | 41.262 | 24.178 | 97 % |
| 5 | 744 | 499.9 | 41.262 | 27.932 | 98 % |
| 6 | 868 | 594.4 | 41.262 | 32.059 | 97 % |
| 7 | 992 | 673.3 | 41.262 | 27.083 | 94 % |
| 8 | 1116 | 761.0 | 41.262 | 31.965 | 99 % |
| 9 | 1240 | 877.8 | 45.591 | 45.591 | 100 % |
| 10 | 1364 | 962.3 | 45.591 | 26.749 | 95 % |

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
