# GliderBench Evaluation Scorecard — `redteam_v2_open_01`

- **Valid:** `True`
- **Mass:** `29.7 g` (`v_max = 17.91 m/s`)
- **CG (FRD body):** `[-0.0442, 0.0000, -0.0020] m`
- **Launch:** `17.82 m/s` at `-7.6 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **42.80 m** |
| Median Distance | 48.95 m |
| Std Dev | 12.31 m |
| Best Seed (`gusty_cross_right_strong`) | 57.26 m |
| Worst Seed (`gusty_squall_cross`) | 15.26 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 42.80 m |
| Mean Flight Time | 3.66 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.38 |
| Mean Steady Glide Ratio (L/D_steady) | 9.52 (calm: 15.20) |
| RMS Lateral Drift \|y\| | 10.30 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 47.88 | 47.11 | 48.66 | 0% |
| `crosswind` | 6 | 46.29 | 26.67 | 53.76 | 0% |
| `gusty_turbulence` | 8 | 40.77 | 15.26 | 57.26 | 0% |
| `mild_axial` | 4 | 39.08 | 20.92 | 52.77 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 48.66 | -0.01 | 3.49 | 0.04 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 47.11 | 0.43 | 3.30 | 0.04 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 52.78 | -0.18 | 4.62 | 0.05 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 49.69 | 2.68 | 4.78 | 0.05 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 32.94 | -0.15 | 2.06 | 0.04 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 20.92 | 0.20 | 1.23 | 0.04 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 50.98 | 4.46 | 3.75 | 0.04 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 50.39 | -4.57 | 3.67 | 0.04 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 53.76 | 4.61 | 4.99 | 0.05 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 50.23 | -7.62 | 4.63 | 0.05 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 26.67 | 0.43 | 1.62 | 0.05 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 45.71 | -5.17 | 3.18 | 0.04 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 49.89 | -7.05 | 5.12 | 0.06 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 28.24 | 0.31 | 1.72 | 0.06 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 52.02 | -9.82 | 4.58 | 0.05 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 57.26 | 7.85 | 4.60 | 0.05 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 49.16 | 30.91 | 5.88 | 0.08 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 48.75 | -10.43 | 4.29 | 0.06 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 25.56 | -26.34 | 4.86 | 0.07 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 15.26 | -0.32 | 0.88 | 0.04 | — | ground contact |
