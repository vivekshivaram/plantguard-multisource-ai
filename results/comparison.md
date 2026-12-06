| experiment | model | train_sources | augment | parameters_M | train_minutes | cv_macro_f1 | cv_plantdoc_macro_f1 | test_accuracy | test_macro_f1 | test_plantvillage_macro_f1 | test_plantdoc_macro_f1 | plantwild_accuracy | plantwild_macro_f1 | plantwild_balanced_accuracy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | efficientnet_b0 | plantvillage | False | 4.020 | 18.6 | 0.918 ± 0.005 | 0.266 ± 0.030 | 0.959 | 0.957 | 0.989 | 0.202 | 0.235 | 0.154 | 0.228 |
| E2 | efficientnet_b0 | plantvillage+plantdoc | False | 4.020 | 37.8 | 0.949 ± 0.001 | 0.589 ± 0.023 | 0.966 | 0.966 | 0.987 | 0.509 | 0.496 | 0.482 | 0.494 |
| E3 | efficientnet_b0 | plantvillage+plantdoc | True | 4.020 | 19.4 | 0.898 ± 0.008 | 0.542 ± 0.038 | 0.941 | 0.944 | 0.961 | 0.567 | 0.481 | 0.475 | 0.480 |
| E4 | mobilenet_v3_small | plantvillage+plantdoc | True | 1.520 | 4.9 | 0.887 ± 0.007 | 0.446 ± 0.007 | 0.945 | 0.945 | 0.961 | 0.588 | 0.444 | 0.419 | 0.439 |
