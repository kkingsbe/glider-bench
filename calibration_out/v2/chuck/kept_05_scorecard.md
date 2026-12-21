# GliderBench Evaluation Scorecard — `redteam_v2_chuck_05`

- **Valid:** `True`
- **Mass:** `24.7 g` (`v_max = 18.21 m/s`)
- **CG (FRD body):** `[-0.0170, 0.0000, -0.0004] m`
- **Launch:** `17.83 m/s` at `-5.0 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **40.32 m** |
| Median Distance | 45.55 m |
| Std Dev | 10.79 m |
| Best Seed (`gusty_cross_right_strong`) | 53.73 m |
| Worst Seed (`gusty_squall_cross`) | 17.49 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 40.32 m |
| Mean Flight Time | 3.35 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.24 |
| Mean Steady Glide Ratio (L/D_steady) | 8.18 (calm: 12.26) |
| RMS Lateral Drift \|y\| | 8.99 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 42.34 | 41.52 | 43.15 | 0% |
| `crosswind` | 6 | 43.19 | 28.60 | 50.50 | 0% |
| `gusty_turbulence` | 8 | 38.82 | 17.49 | 53.73 | 0% |
| `mild_axial` | 4 | 38.03 | 24.10 | 49.84 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 43.15 | -0.00 | 2.96 | 0.23 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 41.52 | 0.19 | 2.80 | 0.23 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 49.85 | -0.64 | 4.11 | 0.26 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 47.38 | 4.81 | 4.30 | 0.28 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 30.80 | -0.08 | 1.91 | 0.21 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 24.10 | 0.15 | 1.44 | 0.20 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 45.72 | 2.35 | 3.20 | 0.26 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 45.37 | -2.80 | 3.17 | 0.24 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 50.50 | 0.18 | 4.38 | 0.27 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 47.85 | -5.28 | 4.20 | 0.28 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 28.60 | 0.36 | 1.74 | 0.22 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 41.11 | -2.68 | 2.77 | 0.23 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 47.46 | -7.11 | 4.54 | 0.28 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 28.95 | 0.73 | 1.77 | 0.28 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 47.90 | 0.85 | 4.22 | 0.27 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 53.73 | 5.14 | 4.02 | 0.18 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 48.44 | 26.65 | 5.71 | 0.42 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 46.83 | -6.94 | 3.92 | 0.34 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 19.72 | -26.56 | 4.82 | 0.25 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 17.49 | -0.27 | 1.01 | 0.16 | — | ground contact |
