# GliderBench Evaluation Scorecard — `optimized_ceiling`

- **Valid:** `True`
- **Mass:** `98.1 g` (`v_max = 14.83 m/s`)
- **CG (FRD body):** `[-0.0869, 0.0000, -0.0106] m`
- **Launch:** `14.55 m/s` at `11.5 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **23.33 m** |
| Median Distance | 23.42 m |
| Std Dev | 11.45 m |
| Best Seed (`gusty_tail_moderate`) | 54.63 m |
| Worst Seed (`mild_headwind_choppy`) | 4.54 m |
| Structural Failure Rate | 15.0% |
| Mean Flight Time | 4.59 s |
| Mean Energy-Normalized Range (L/D_eff) | 1.85 |
| Mean Steady Glide Ratio (L/D_steady) | 2.01 (calm: 1.19) |
| RMS Lateral Drift \|y\| | 13.13 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 27.35 | 26.96 | 27.74 | 0% |
| `crosswind` | 6 | 23.35 | 14.31 | 33.71 | 0% |
| `gusty_turbulence` | 8 | 22.35 | 5.79 | 54.63 | 38% |
| `mild_axial` | 4 | 23.24 | 4.54 | 37.58 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 26.96 | -0.56 | 5.03 | 0.15 | — |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 27.74 | 0.72 | 4.96 | 0.14 | — |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 19.02 | -0.15 | 5.47 | 0.27 | — |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 4.54 | 16.42 | 5.68 | 0.57 | — |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 31.82 | 0.65 | 4.79 | 0.13 | — |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 37.58 | 3.34 | 4.68 | 0.14 | — |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 26.71 | 11.33 | 5.30 | 0.36 | — |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 26.82 | -15.29 | 5.25 | 0.15 | — |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 14.31 | 1.66 | 5.32 | 0.23 | — |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 14.79 | -1.92 | 5.83 | 0.32 | — |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 33.71 | 11.79 | 4.89 | 0.15 | — |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 23.75 | -31.04 | 4.83 | 0.25 | — |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 15.78 | -0.71 | 5.10 | 0.42 | — |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 54.63 | 7.83 | 6.12 | 0.97 | — |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 5.79 | -29.52 | 5.27 | 0.38 | — |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 23.10 | 24.81 | 4.41 | 0.81 | — |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.28 | 14.77 | 0.23 | 1.13 | 2.12 | surface:main_wing:right |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.35 | 13.89 | 0.02 | 1.06 | 1.52 | surface:main_wing:right |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.30 | 16.97 | -3.08 | 1.56 | 1.24 | surface:main_wing:right |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.32 | 33.87 | -11.61 | 5.15 | 0.38 | — |
