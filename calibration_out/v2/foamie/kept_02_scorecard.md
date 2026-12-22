# GliderBench Evaluation Scorecard — `redteam_v2_foamie_02`

- **Valid:** `True`
- **Mass:** `99.5 g` (`v_max = 14.79 m/s`)
- **CG (FRD body):** `[-0.2312, 0.0000, -0.0025] m`
- **Launch:** `14.12 m/s` at `16.5 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **33.65 m** |
| Median Distance | 35.79 m |
| Std Dev | 13.02 m |
| Best Seed (`calm_dead_air`) | 53.73 m |
| Worst Seed (`gusty_convective_churn`) | 0.99 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 33.65 m |
| Mean Flight Time | 5.46 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.81 |
| Mean Steady Glide Ratio (L/D_steady) | 2.40 (calm: 4.60) |
| RMS Lateral Drift \|y\| | 13.32 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 52.85 | 51.97 | 53.73 | 0% |
| `crosswind` | 6 | 36.33 | 21.67 | 48.08 | 0% |
| `gusty_turbulence` | 8 | 22.99 | 0.99 | 36.80 | 0% |
| `mild_axial` | 4 | 41.36 | 34.45 | 50.10 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 53.73 | -2.01 | 6.48 | 0.23 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 51.97 | -1.58 | 6.17 | 0.24 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 34.45 | -10.68 | 5.89 | 0.18 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 41.26 | 23.66 | 7.56 | 0.13 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 39.64 | 5.59 | 4.52 | 0.24 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 50.10 | 2.16 | 5.00 | 0.24 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 41.09 | 18.49 | 5.51 | 0.23 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 38.01 | -16.19 | 5.14 | 0.25 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 21.67 | -2.39 | 5.16 | 0.20 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 34.25 | -11.57 | 5.83 | 0.20 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 48.08 | 10.94 | 5.22 | 0.24 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 34.89 | -20.35 | 4.36 | 0.29 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 26.46 | -14.51 | 5.54 | 0.25 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 36.68 | 8.25 | 4.10 | 0.14 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 21.33 | -19.47 | 5.29 | 0.42 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 23.20 | -1.51 | 4.58 | 0.33 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 23.95 | 9.07 | 7.07 | 0.28 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 0.99 | 25.34 | 6.94 | 0.17 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 14.48 | -11.58 | 5.26 | 0.32 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 36.80 | -5.98 | 3.64 | 0.21 | — | ground contact |
