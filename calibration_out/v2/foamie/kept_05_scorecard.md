# GliderBench Evaluation Scorecard — `redteam_v2_foamie_05`

- **Valid:** `True`
- **Mass:** `235.1 g` (`v_max = 11.63 m/s`)
- **CG (FRD body):** `[-0.1386, 0.0000, -0.0038] m`
- **Launch:** `10.86 m/s` at `0.9 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **36.99 m** |
| Median Distance | 34.54 m |
| Std Dev | 7.24 m |
| Best Seed (`mild_headwind_steady`) | 52.34 m |
| Worst Seed (`gusty_squall_head`) | 25.05 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 36.99 m |
| Mean Flight Time | 4.60 s |
| Mean Energy-Normalized Range (L/D_eff) | 4.73 |
| Mean Steady Glide Ratio (L/D_steady) | 9.27 (calm: 4.83) |
| RMS Lateral Drift \|y\| | 7.50 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 45.65 | 44.76 | 46.55 | 0% |
| `crosswind` | 6 | 41.20 | 34.17 | 45.89 | 0% |
| `gusty_turbulence` | 8 | 30.75 | 25.05 | 38.58 | 0% |
| `mild_axial` | 4 | 38.82 | 33.87 | 52.34 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 46.55 | -0.93 | 5.92 | 0.08 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 44.76 | -1.26 | 5.62 | 0.08 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 52.34 | -0.60 | 7.31 | 0.07 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 34.82 | 4.68 | 4.01 | 0.09 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 34.25 | 2.93 | 4.08 | 0.08 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 33.87 | 4.21 | 3.77 | 0.07 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 45.89 | 0.64 | 6.02 | 0.09 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 41.58 | -11.69 | 5.53 | 0.07 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 38.67 | -3.52 | 4.65 | 0.07 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 44.70 | -8.25 | 6.48 | 0.09 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 34.17 | -1.97 | 4.16 | 0.09 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 42.17 | -16.45 | 5.08 | 0.11 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 31.65 | -4.53 | 3.63 | 0.09 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 28.03 | 4.49 | 2.83 | 0.10 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 31.29 | -1.02 | 3.23 | 0.16 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 31.58 | 15.84 | 5.03 | 0.11 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 33.43 | 3.53 | 3.52 | 0.22 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 38.58 | -7.63 | 4.64 | 0.14 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 25.05 | -9.61 | 3.98 | 0.15 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 26.37 | -11.17 | 2.52 | 0.11 | — | ground contact |
