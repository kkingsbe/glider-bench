# GliderBench design v2 calibration report (20 validation seeds)

Mean landing distance over the 20 standard-track validation seeds, per class: the class starter, the hand-built reference (`examples/reference_<class>_v2.yaml`) and, where `redteam-v2` has been run, the optimizer's kept designs (`calibration_out/v2/<class>/kept_NN.yaml`).

## `open`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_open_v2.yaml`) | **50.17 m** | 49.13 m | 184.1 g | 1.50 m | 12.4 m/s at 3 deg | 7.2 s | 0 % | 2.82 | 1 |
| starter (`starter_open.yaml`) | **19.73 m** | 24.49 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.78 | 1 |

## `chuck`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #03 (`kept_03.yaml`) | **45.16 m** | 47.53 m | 26.1 g | 0.27 m | 17.8 m/s at -1 deg | 4.4 s | 0 % | 1.28 | 3 |
| optimizer #01 (`kept_01.yaml`) | **44.55 m** | 48.09 m | 23.9 g | 0.30 m | 18.1 m/s at -8 deg | 4.1 s | 0 % | 1.25 | 3 |
| optimizer #02 (`kept_02.yaml`) | **41.84 m** | 48.95 m | 29.7 g | 0.31 m | 17.8 m/s at -8 deg | 3.6 s | 0 % | 1.21 | 3 |
| optimizer #05 (`kept_05.yaml`) | **39.61 m** | 44.00 m | 24.7 g | 0.24 m | 17.8 m/s at -5 deg | 3.2 s | 0 % | 1.11 | 3 |
| optimizer #04 (`kept_04.yaml`) | **36.34 m** | 43.78 m | 26.6 g | 0.32 m | 17.7 m/s at -8 deg | 3.0 s | 5 % | 1.03 | 4 |
| reference (`reference_chuck_v2.yaml`) | **22.59 m** | 23.22 m | 24.9 g | 0.45 m | 16.0 m/s at 30 deg | 2.6 s | 0 % | 0.64 | 1 |
| starter (`starter_chuck.yaml`) | **4.66 m** | 4.00 m | 22.1 g | 0.45 m | 8.0 m/s at 20 deg | 2.3 s | 0 % | 0.13 | 2 |

## `built_up`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_built_up_v2.yaml`) | **38.37 m** | 42.58 m | 97.5 g | 0.90 m | 14.0 m/s at 0 deg | 5.9 s | 0 % | 1.58 | 0 |
| starter (`starter_built_up.yaml`) | **19.73 m** | 24.49 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.78 | 1 |

## `foamie`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_foamie_v2.yaml`) | **32.51 m** | 33.63 m | 34.5 g | 0.80 m | 17.0 m/s at 15 deg | 5.4 s | 0 % | 0.97 | 1 |
| starter (`starter_foamie.yaml`) | **6.95 m** | 6.75 m | 74.5 g | 0.60 m | 9.0 m/s at 15 deg | 2.5 s | 0 % | 0.26 | 1 |

## `printed`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_printed_v2.yaml`) | **34.88 m** | 40.82 m | 158.7 g | 0.90 m | 12.6 m/s at 0 deg | 5.8 s | 0 % | 1.81 | 0 |
| starter (`starter_printed.yaml`) | **23.69 m** | 23.69 m | 168.0 g | 0.90 m | 10.5 m/s at 0 deg | 4.1 s | 0 % | 1.27 | 1 |
