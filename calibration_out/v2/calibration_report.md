# GliderBench design v2 calibration report (20 validation seeds)

Mean landing distance over the 20 standard-track validation seeds, per class: the class starter, the hand-built reference (`examples/reference_<class>_v2.yaml`) and, where `redteam-v2` has been run, the optimizer's kept designs (`calibration_out/v2/<class>/kept_NN.yaml`).

## `open`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_open_v2.yaml`) | **46.88 m** | 50.19 m | 189.9 g | 1.50 m | 12.4 m/s at -7 deg | 6.5 s | 0 % | 2.68 | 0 |
| optimizer #04 (`kept_04.yaml`) | **44.93 m** | 47.18 m | 26.1 g | 0.27 m | 17.8 m/s at -1 deg | 4.4 s | 0 % | 1.27 | 3 |
| optimizer #03 (`kept_03.yaml`) | **44.71 m** | 53.13 m | 172.6 g | 0.94 m | 11.8 m/s at -3 deg | 5.5 s | 0 % | 2.42 | 0 |
| optimizer #01 (`kept_01.yaml`) | **42.80 m** | 48.95 m | 29.7 g | 0.31 m | 17.8 m/s at -8 deg | 3.7 s | 0 % | 1.24 | 3 |
| optimizer #02 (`kept_02.yaml`) | **42.63 m** | 43.53 m | 102.8 g | 0.33 m | 13.5 m/s at 0 deg | 4.6 s | 0 % | 1.80 | 1 |
| optimizer #05 (`kept_05.yaml`) | **35.21 m** | 42.97 m | 26.6 g | 0.32 m | 17.7 m/s at -8 deg | 2.9 s | 5 % | 1.00 | 4 |
| starter (`starter_open.yaml`) | **19.70 m** | 24.44 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.78 | 1 |

## `chuck`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #03 (`kept_03.yaml`) | **44.93 m** | 47.18 m | 26.1 g | 0.27 m | 17.8 m/s at -1 deg | 4.4 s | 0 % | 1.27 | 3 |
| optimizer #02 (`kept_02.yaml`) | **42.80 m** | 48.94 m | 29.7 g | 0.31 m | 17.8 m/s at -8 deg | 3.7 s | 0 % | 1.24 | 3 |
| optimizer #01 (`kept_01.yaml`) | **42.28 m** | 48.91 m | 23.9 g | 0.30 m | 18.1 m/s at -8 deg | 4.8 s | 0 % | 1.18 | 3 |
| optimizer #05 (`kept_05.yaml`) | **37.96 m** | 40.50 m | 24.7 g | 0.24 m | 17.8 m/s at -5 deg | 3.0 s | 0 % | 1.07 | 4 |
| optimizer #04 (`kept_04.yaml`) | **35.21 m** | 42.97 m | 26.6 g | 0.32 m | 17.7 m/s at -8 deg | 2.9 s | 5 % | 1.00 | 4 |
| reference (`reference_chuck_v2.yaml`) | **31.96 m** | 36.21 m | 27.2 g | 0.45 m | 18.1 m/s at 9 deg | 4.2 s | 0 % | 0.91 | 1 |
| starter (`starter_chuck.yaml`) | **4.77 m** | 4.13 m | 22.1 g | 0.45 m | 8.0 m/s at 20 deg | 2.3 s | 0 % | 0.13 | 2 |

## `built_up`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #03 (`kept_03.yaml`) | **40.22 m** | 40.81 m | 79.7 g | 1.20 m | 14.0 m/s at 12 deg | 6.2 s | 0 % | 1.53 | 1 |
| reference (`reference_built_up_v2.yaml`) | **38.18 m** | 43.89 m | 99.4 g | 0.90 m | 14.8 m/s at -1 deg | 5.6 s | 0 % | 1.59 | 0 |
| optimizer #05 (`kept_05.yaml`) | **36.92 m** | 41.72 m | 25.0 g | 0.30 m | 18.1 m/s at -8 deg | 4.1 s | 0 % | 1.04 | 2 |
| optimizer #01 (`kept_01.yaml`) | **36.08 m** | 34.12 m | 316.5 g | 1.11 m | 10.2 m/s at -9 deg | 5.5 s | 0 % | 2.80 | 1 |
| optimizer #02 (`kept_02.yaml`) | **28.46 m** | 32.11 m | 156.4 g | 0.59 m | 12.3 m/s at 10 deg | 6.4 s | 0 % | 1.47 | 3 |
| optimizer #04 (`kept_04.yaml`) | **25.89 m** | 14.36 m | 212.5 g | 0.89 m | 10.5 m/s at 4 deg | 3.5 s | 50 % | 1.58 | 1 |
| starter (`starter_built_up.yaml`) | **19.70 m** | 24.44 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.78 | 1 |

## `foamie`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #01 (`kept_01.yaml`) | **37.76 m** | 35.25 m | 135.6 g | 0.57 m | 13.4 m/s at 6 deg | 5.2 s | 0 % | 1.81 | 1 |
| optimizer #05 (`kept_05.yaml`) | **36.99 m** | 34.54 m | 235.1 g | 0.68 m | 10.9 m/s at 1 deg | 4.6 s | 0 % | 2.39 | 1 |
| optimizer #04 (`kept_04.yaml`) | **35.65 m** | 37.49 m | 174.1 g | 0.38 m | 12.3 m/s at 3 deg | 4.5 s | 0 % | 1.94 | 1 |
| optimizer #03 (`kept_03.yaml`) | **34.88 m** | 35.15 m | 149.9 g | 0.53 m | 12.6 m/s at 10 deg | 6.7 s | 0 % | 1.76 | 1 |
| optimizer #02 (`kept_02.yaml`) | **33.65 m** | 35.79 m | 99.5 g | 0.44 m | 14.1 m/s at 16 deg | 5.5 s | 0 % | 1.40 | 2 |
| reference (`reference_foamie_v2.yaml`) | **32.54 m** | 35.37 m | 36.7 g | 0.80 m | 17.5 m/s at 18 deg | 4.7 s | 0 % | 0.99 | 1 |
| starter (`starter_foamie.yaml`) | **7.06 m** | 6.90 m | 74.5 g | 0.60 m | 9.0 m/s at 15 deg | 2.5 s | 0 % | 0.26 | 1 |

## `printed`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #02 (`kept_02.yaml`) | **44.71 m** | 53.13 m | 172.6 g | 0.94 m | 11.8 m/s at -3 deg | 5.5 s | 0 % | 2.42 | 0 |
| optimizer #01 (`kept_01.yaml`) | **41.46 m** | 45.39 m | 94.2 g | 0.33 m | 13.8 m/s at 0 deg | 4.1 s | 0 % | 1.69 | 0 |
| optimizer #03 (`kept_03.yaml`) | **38.91 m** | 39.35 m | 128.1 g | 0.23 m | 13.8 m/s at 11 deg | 4.2 s | 0 % | 1.81 | 2 |
| reference (`reference_printed_v2.yaml`) | **36.22 m** | 42.62 m | 163.5 g | 0.90 m | 13.0 m/s at -11 deg | 4.9 s | 0 % | 1.91 | 0 |
| optimizer #04 (`kept_04.yaml`) | **33.68 m** | 34.51 m | 78.4 g | 0.23 m | 15.4 m/s at 5 deg | 3.4 s | 0 % | 1.28 | 2 |
| optimizer #05 (`kept_05.yaml`) | **30.06 m** | 31.74 m | 135.2 g | 0.18 m | 13.5 m/s at 6 deg | 3.5 s | 0 % | 1.44 | 3 |
| starter (`starter_printed.yaml`) | **23.77 m** | 24.06 m | 168.0 g | 0.90 m | 10.5 m/s at 0 deg | 4.2 s | 0 % | 1.27 | 1 |
