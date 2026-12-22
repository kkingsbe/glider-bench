# GliderBench Evaluation Scorecard — `redteam_v2_open_04`

- **Valid:** `True`
- **Mass:** `26.1 g` (`v_max = 18.12 m/s`)
- **CG (FRD body):** `[-0.0383, 0.0000, -0.0019] m`
- **Launch:** `17.82 m/s` at `-1.2 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **44.93 m** |
| Median Distance | 47.18 m |
| Std Dev | 9.38 m |
| Best Seed (`crosswind_right_mild`) | 52.19 m |
| Worst Seed (`gusty_squall_head`) | 7.46 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 44.93 m |
| Mean Flight Time | 4.41 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.50 |
| Mean Steady Glide Ratio (L/D_steady) | 3.96 (calm: 3.74) |
| RMS Lateral Drift \|y\| | 14.27 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 50.59 | 50.48 | 50.70 | 0% |
| `crosswind` | 6 | 48.88 | 44.48 | 52.19 | 0% |
| `gusty_turbulence` | 8 | 39.84 | 7.46 | 50.35 | 0% |
| `mild_axial` | 4 | 46.33 | 43.19 | 48.65 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 50.70 | -0.04 | 4.15 | 0.07 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 50.48 | 0.96 | 4.04 | 0.07 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 47.41 | -0.04 | 4.83 | 0.08 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 43.18 | 4.94 | 4.95 | 0.09 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 48.65 | 0.24 | 3.52 | 0.06 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 46.07 | 1.74 | 3.14 | 0.06 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 52.19 | 8.39 | 4.34 | 0.08 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 51.34 | -8.15 | 4.23 | 0.07 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 46.96 | 7.50 | 5.18 | 0.08 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 44.48 | -12.82 | 4.80 | 0.09 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 49.53 | 4.37 | 3.54 | 0.06 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 48.81 | -13.00 | 3.80 | 0.07 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 41.45 | -4.68 | 5.33 | 0.09 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 44.94 | 1.68 | 3.14 | 0.08 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 46.28 | -18.02 | 4.94 | 0.08 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 50.35 | 6.24 | 4.47 | 0.06 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 36.64 | 43.23 | 6.18 | 0.13 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 49.09 | 9.62 | 5.07 | 0.11 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 7.46 | -33.47 | 5.81 | 0.09 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 42.50 | -5.24 | 2.70 | 0.04 | — | ground contact |
