# GliderBench Evaluation Scorecard — `redteam_v2_foamie_03`

- **Valid:** `True`
- **Mass:** `149.9 g` (`v_max = 13.34 m/s`)
- **CG (FRD body):** `[-0.1280, 0.0000, -0.0026] m`
- **Launch:** `12.61 m/s` at `10.0 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **34.88 m** |
| Median Distance | 35.15 m |
| Std Dev | 16.06 m |
| Best Seed (`crosswind_quartering_tail`) | 57.67 m |
| Worst Seed (`gusty_squall_head`) | 0.00 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 34.88 m |
| Mean Flight Time | 6.73 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.52 |
| Mean Steady Glide Ratio (L/D_steady) | 4.39 (calm: 5.50) |
| RMS Lateral Drift \|y\| | 14.64 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 55.87 | 54.77 | 56.98 | 0% |
| `crosswind` | 6 | 42.35 | 18.94 | 57.67 | 0% |
| `gusty_turbulence` | 8 | 21.75 | 0.00 | 37.04 | 0% |
| `mild_axial` | 4 | 39.41 | 20.55 | 55.29 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 56.98 | -1.25 | 8.57 | 0.04 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 54.77 | -6.78 | 8.23 | 0.05 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 20.55 | -24.57 | 8.70 | 0.03 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 36.35 | 14.09 | 8.24 | 0.04 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 45.46 | 17.91 | 6.90 | 0.03 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 55.29 | -10.67 | 7.28 | 0.05 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 46.94 | 24.70 | 8.20 | 0.10 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 51.53 | -20.40 | 8.32 | 0.11 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 18.94 | -8.08 | 5.55 | 0.10 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 45.09 | 2.87 | 10.11 | 0.14 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 57.67 | -5.62 | 8.11 | 0.07 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 33.96 | -17.99 | 4.56 | 0.18 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 23.43 | -14.17 | 4.71 | 0.07 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 37.04 | -3.29 | 4.15 | 0.05 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 24.08 | 7.31 | 5.70 | 0.15 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 24.42 | 3.00 | 5.43 | 0.18 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 18.41 | 26.20 | 6.96 | 0.14 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 15.48 | 12.99 | 5.43 | 0.07 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | -1.03 | -16.95 | 6.49 | 0.22 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 31.14 | -11.57 | 2.99 | 0.10 | — | ground contact |
