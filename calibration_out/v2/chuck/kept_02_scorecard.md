# GliderBench Evaluation Scorecard — `redteam_v2_chuck_02`

- **Valid:** `True`
- **Mass:** `29.7 g` (`v_max = 17.91 m/s`)
- **CG (FRD body):** `[-0.0442, 0.0000, -0.0020] m`
- **Launch:** `17.82 m/s` at `-7.6 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **41.03 m** |
| Median Distance | 47.74 m |
| Std Dev | 13.34 m |
| Best Seed (`gusty_cross_right_strong`) | 56.28 m |
| Worst Seed (`gusty_squall_cross`) | 14.60 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 41.03 m |
| Mean Flight Time | 3.44 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.28 |
| Mean Steady Glide Ratio (L/D_steady) | 10.03 (calm: 20.46) |
| RMS Lateral Drift \|y\| | 9.72 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 43.86 | 42.77 | 44.95 | 0% |
| `crosswind` | 6 | 43.94 | 21.01 | 53.95 | 0% |
| `gusty_turbulence` | 8 | 40.51 | 14.60 | 56.28 | 0% |
| `mild_axial` | 4 | 36.29 | 18.32 | 52.55 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 44.95 | -0.00 | 3.10 | 0.04 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 42.77 | 0.33 | 2.89 | 0.04 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 52.55 | 0.13 | 4.42 | 0.04 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 50.10 | 2.27 | 4.60 | 0.05 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 24.19 | -0.09 | 1.46 | 0.04 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 18.32 | 0.16 | 1.07 | 0.04 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 47.97 | 3.45 | 3.40 | 0.05 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 47.51 | -3.77 | 3.35 | 0.04 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 53.95 | 4.67 | 4.80 | 0.05 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 50.46 | -5.70 | 4.47 | 0.05 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 21.01 | 0.27 | 1.25 | 0.05 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 42.76 | -4.06 | 2.90 | 0.05 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 50.32 | -5.69 | 4.78 | 0.06 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 24.32 | 0.19 | 1.46 | 0.07 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 51.27 | -6.31 | 4.26 | 0.05 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 56.28 | 6.78 | 4.36 | 0.05 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 51.82 | 28.68 | 5.73 | 0.09 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 48.63 | -9.48 | 4.14 | 0.06 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 26.85 | -27.47 | 5.50 | 0.07 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 14.60 | -0.29 | 0.84 | 0.04 | — | ground contact |
