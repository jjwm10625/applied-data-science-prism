# 하이링구얼 이탈 예측 모델 (프리즘팀)

사용자의 최근 N일(7·14·21·28일) 행동 로그로 **향후 7일간 앱에 접속하지 않을 확률(이탈 확률)** 을 예측하는 모델 코드입니다.
로지스틱 회귀(baseline)와 RandomForest, XGBoost, CatBoost를 **같은 데이터 분할·피처·평가 방식**으로 비교합니다.

> 모든 모델은 **기본 설정**입니다. Optuna 튜닝을 7·14·21·28일 전 버전, 4개 모델에서 해 봤으나 Test AUC 변화가 최대 0.0008로 미미해 쓰지 않았습니다.
> 피처에는 **사용자 과거 이탈 기록 10개**가 포함되어 있고(14·21·28일 버전), 임계값은 **Youden 지수** 기준입니다.

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `common.py` | 모든 모델이 공통으로 쓰는 코드: 데이터 로드·시간순 분할, 피처 생성(과거 이탈 기록 포함), 사용자 가중치, 임계값 선정(Youden), 평가 지표, 학습·평가 반복 실행 |
| `train_logistic_regression.py` | 로지스틱 회귀 (baseline) |
| `train_random_forest.py` | RandomForest |
| `train_xgboost.py` | XGBoost |
| `train_catboost.py` | CatBoost |
| `bootstrap_ci.py` | 사용자 단위 Bootstrap 신뢰구간과 모델·기간 간 차이 검정 (`train_*.py`가 저장한 예측 확률 사용) |
| `export_notification_targets.py` | 최종 모델(XGBoost 28일)로 날짜별 이탈 확률·발송 여부를 계산해 알림 발송 대상 CSV로 저장 (선택: 선호 시간·요일·기능 연결) |

각 `train_*.py`는 **모델 설정만** 담은 짧은 파일이고, 나머지 모든 처리는 `common.py`가 맡습니다.
따라서 `train_*.py`를 실행하려면 `common.py`가 **같은 폴더**에 있어야 합니다.
`bootstrap_ci.py`는 `common.py` 없이 `train_*.py`의 결과 파일(`results_*_preds.npz`)만 읽습니다.

## 실행 방법

```bash
pip install pandas numpy scikit-learn xgboost catboost

python train_logistic_regression.py churn_features.csv results_logistic_regression.csv
python train_random_forest.py       churn_features.csv results_random_forest.csv
python train_xgboost.py             churn_features.csv results_xgboost.csv
python train_catboost.py            churn_features.csv results_catboost.csv
```

- 입력: `churn_features.csv` (전처리 완료 데이터, 553,373행 × 44열, 저장소에는 포함하지 않음)
- 출력: 결과 CSV와 같은 이름의 `_preds.npz` (Test 예측 확률)
- 모델 하나씩 독립적으로 실행할 수 있습니다.
- 신뢰구간은 `train_*.py` 4개를 모두 실행한 뒤 `python bootstrap_ci.py . bootstrap_out`으로 계산합니다.
- 실행 시간은 환경에 따라 다르며, 2코어 기준 로지스틱 회귀는 수 초, 트리 모델은 모델당 수 분입니다.

## 재현 결과 (Test ROC-AUC, 시드 평균)

`churn_features.csv`(553,373행 × 44열)로 위 스크립트를 실행했을 때의 값입니다.

| 관찰 기간 | LR | RF | XGBoost | CatBoost |
| --- | --- | --- | --- | --- |
| 7일 | 0.7576 | 0.7585 | 0.7579 | 0.7581 |
| 14일 | 0.7860 | 0.7877 | 0.7885 | 0.7885 |
| 21일 | 0.7943 | 0.7972 | 0.7984 | 0.7982 |
| 28일 | 0.7989 | 0.8013 | 0.8026 | 0.8024 |

- 최종 모델은 **28일 관찰 기간 × XGBoost** 입니다. 28일 XGBoost와 CatBoost의 Validation ROC-AUC 차이는 사용자 단위 Bootstrap 95% 구간이 0을 포함해 통계적으로 구분되지 않아, Validation 점수가 가장 높고 빠른 XGBoost를 선택했습니다.
- 한계: 같은 사용자가 Train·Validation·Test에 모두 나올 수 있어 신규 사용자 성능은 확인하지 못했습니다.

## 알림 발송 대상 추출 (`export_notification_targets.py`)

최종 모델로 날짜별 발송 대상을 뽑습니다. Train으로만 학습한 XGBoost(시드 5개)의 평균 확률을 쓰고, 임계값은 Validation의 Youden 지수(0.8205) **하나를 모든 날짜에 동일하게** 적용합니다.

```bash
pip install xgboost
python export_notification_targets.py churn_features.csv out_dir                       # 선호 정보 없이
python export_notification_targets.py churn_features.csv out_dir \
       --notif notification_features_weekday.csv                                        # 선호 시간·요일·기능 포함
```

옵션: `--start`(기본 2026-06-08, 이 날짜 이후 모든 기준일 예측), `--version`(기본 28)

| 출력 | 내용 |
| --- | --- |
| `out_dir/notification_targets_daily_all.csv` | 전체 사용자 (`send_flag` 0·1 모두), `구간`·`actual_churn` 포함 |
| `out_dir/by_date/notification_targets_YYYY-MM-DD.csv` | 날짜별 **발송 대상(`send_flag=1`)만** |

| 컬럼 | 의미 |
| --- | --- |
| `churn_prob`, `threshold`, `send_flag` | 7일 내 이탈 확률, 임계값, 확률 ≥ 임계값이면 1 (발송 대상) |
| `risk_rank`, `risk_percentile` | 그 날짜 안에서의 위험 순위(1이 가장 높음), 상위 몇 %인지 |
| `tenure_days`, `recency_days` | 파일 내 첫 기록일부터 경과일, 마지막 활동 이후 경과일 |
| `구간`, `actual_churn` | val / gap(미사용) / test / test이후(라벨 미확정), 실제 이탈 (2026-10-12까지만 확정) |
| `preferred_*` | `--notif` 사용 시: 선호 시간, 요일(0=월), 기능과 각 비율(`*_share`) |

- 이탈 확률은 위험 순위가 아니라 **임계값 이상이면 발송 대상**이라는 판정에 쓰입니다. `send_flag=0`인 사용자도 전체 파일에는 들어 있습니다.
- 위험군 비율은 날짜마다 달라집니다 (Test 구간 전체 약 72.4%).
- 이 파일에는 사용자 식별자가 들어 있으므로 저장소에 올리지 마세요.

## 입력 데이터와 라벨

- 한 행은 **사용자 × 기준일**입니다.
- `churn_label = 1`: 기준일 이후 7일간 접속·학습·유입 활동이 없음 (이탈)
- Test 이탈 비율은 약 80.9%로 클래스가 불균형합니다.

## 데이터 분할 (시간순, 경계마다 7일 purge)

| 구간 | 기간 | 행 수 | 사용자 수 |
| --- | --- | --- | --- |
| Train | 2026-01-01 ~ 05-24 | 330,405 | 8,412 |
| Validation | 2026-06-08 ~ 07-08 | 49,560 | 2,826 |
| Test | 2026-07-23 ~ 10-12 | 95,150 | 3,120 |

라벨이 이후 7일을 보기 때문에 분할 경계마다 7일을 비워 미래 정보가 섞이지 않게 했습니다.

## 피처 (`common.py`의 `build_features`)

관찰 기간 N(7·14·21·28일)마다 7일 구간(block)별 값을 만듭니다. (예: 28일 버전은 1~7일, 8~14일, 15~21일, 22~28일 구간)

| 피처 | 내용 |
| --- | --- |
| `active_days`, `learning_days` | 구간별 활동일 수, 학습일 수 |
| `diary_count`, `vocabulary_count`, `pronunciation_count`, `social_count`, `session_count` | 구간별 기능 이용 횟수 (`log1p` 변환) |
| `learning_ratio` | 구간별 학습일 / 활동일 |
| `recency_log`, `recency_윈도우밖` | 마지막 활동 이후 경과일(`log1p`), 관찰 기간 밖이면 1인 지시변수 |

### 사용자 과거 이탈 기록 피처 (`common.py`의 `build_history`, 14·21·28일 버전만)

같은 사용자의 **이미 라벨이 확정된 과거 행**에서 만든 10개 피처입니다. 7일 버전은 규칙상 쓸 수 있는 과거 기록이 없어 쓰지 않습니다.

| 묶음 | 피처 | 내용 |
| --- | --- | --- |
| 과거 이탈 | `hist_churn` | 과거 라벨 평균 (관측 수가 적으면 Train 평균 쪽으로 보정, 보정 강도 5) |
| 과거 이탈 | `hist_label_mean` | 과거 라벨 단순 평균 |
| 과거 이탈 | `last_label` | 가장 최근 확정된 과거 라벨 |
| 과거 이탈 | `hist_n`, `has_hist` | 사용한 과거 라벨 수(`log1p`), 존재 여부 |
| 개인 기준선 | `hist_act`, `hist_ses` | 과거 7일 활동일 수·세션 수(`log1p`) 평균 |
| 개인 기준선 | `dev_act`, `dev_ses` | 현재 값 − 개인 기준선 |
| 개인 기준선 | `has_base` | 기준선 존재 여부 |

**버전별 규칙: "N일 버전은 기준일 t 직전 N일 안의 정보만 쓴다."**
- 과거 라벨: 같은 사용자의 행 **t′ ∈ [t−N, t−8]** 의 라벨만 사용합니다. 행 t′의 라벨은 t′ 이후 7일의 접속 여부이고 행 t의 피처는 t−1일까지만 담으므로, t′+7 ≤ t−1이어야 확정된 값입니다.
- 개인 기준선: 같은 사용자의 행 **t′ ∈ [t−N+7, t−1]** 의 7일 활동 요약만 사용합니다.
- 보정에 쓰는 Train 평균 이탈률은 Train 구간에서만 계산합니다.
- 이 범위를 어기면 미래 정보가 섞여 점수가 부풀려집니다. (한때 범위를 1일 잘못 잡아 이를 확인하고 수정했습니다.)
- 전처리 데이터(`churn_label`, `active_days_7d`, `session_count_7d`, `user_id`, `reference_date`)만으로 계산되며, 매일 확정된 과거 라벨이 갱신된다는 가정이 필요합니다.

**제외한 컬럼**
- `event_count`: 앱 이벤트 기록 방식 변경에 민감함
- `app_usage_days`: `active_days`와 거의 동일함
- `entry_days`: 2026-08-10 이전에는 값이 없어 학습 구간(Train)에서 전부 0임

## 학습과 평가 방식

| 항목 | 내용 |
| --- | --- |
| 학습 가중치 | 사용자별 `1/√n` (n = 그 사용자의 Train 행 수). 행이 많은 사용자의 영향을 줄임 |
| 임계값 | Validation에서 **Youden 지수**(재현율 + 특이도 − 1)가 최대가 되는 점수를 선택, Test에는 그대로 적용 |
| 시드 | 트리 모델 5개(0~4), 로지스틱 회귀는 결정적이라 1개 |
| 표준화 | 로지스틱 회귀만 Train 기준으로 fit |

> **임계값 기준**: 이탈 비율(80.9%)이 높아 F1 최대 기준은 약 91%를 위험군으로 분류하고, 정밀도=재현율 지점도 약 81%를 위험군으로 분류합니다. Youden 지점은 비이탈자를 얼마나 걸러내는지도 함께 보므로 불필요한 알림을 줄이는 균형점입니다. 기준을 바꿀 때는 `common.py`의 `best_threshold` 함수만 수정하면 됩니다. 알림 발송 한도가 정해져 있으면 점수 대신 위험 점수 상위 비율로 정하는 방법도 있습니다.

## 모델 설정

| 모델 | 설정 |
| --- | --- |
| LogisticRegression | C=1.0, 표준화 후 학습 |
| RandomForest | 200그루, 최소 잎 50, max_features=sqrt, max_samples=0.5 |
| XGBoost | 300그루, 깊이 4, learning_rate 0.05, subsample·colsample_bytree 0.8, min_child_weight 20 |
| CatBoost | 400회, 깊이 6, learning_rate 0.05 |

## 결과 CSV 컬럼

한 행은 `버전 × 모델 × 시드`입니다.

| 컬럼 | 의미 |
| --- | --- |
| `버전`, `모델`, `시드` | 관찰 기간, 모델 종류, 시드 |
| `임계값` | Validation에서 정한 값 |
| `AUC`, `PR_AUC`, `Brier` | 확률 기준 지표 (임계값과 무관, Brier는 낮을수록 좋음) |
| `F1`, `Precision`, `Recall`, `Accuracy`, `BalancedAcc` | 임계값 기준 지표 (이탈을 양성으로 봄) |
| `Specificity`, `FlagRate` | 특이도(실제 비이탈자 중 위험군에서 제외한 비율), 위험군으로 분류한 비율 |
| `Prec_top20`, `Prec_top10` | 이탈 확률 상위 20%·10%를 푸시 대상으로 했을 때 실제 이탈 비율 |

> 이탈 비율이 80.9%라 "전부 이탈"로 예측해도 F1이 0.895, 정확도가 0.809입니다. 모델 평가는 **PR-AUC·AUC**를 중심으로 보고, F1·Accuracy는 보조로 참고하세요. (PR-AUC의 무작위 기준은 이탈 비율 0.809)

## 신뢰구간과 차이 검정 (`bootstrap_ci.py`)

Test 성능이 사용자 구성에 따라 얼마나 흔들리는지 **사용자 단위 Bootstrap**으로 확인합니다.

**방법**
1. Test 사용자를 같은 수만큼 복원추출합니다. 한 사용자의 모든 행(날짜)을 통째로 뽑습니다. (같은 사용자의 행은 서로 비슷해 독립이 아니므로, 행 단위로 뽑으면 구간이 실제보다 좁게 나옵니다.)
2. 뽑힌 사용자의 행으로 AUC와 PR-AUC를 계산합니다. 모델을 다시 학습하지 않고 저장된 예측 확률만 씁니다.
3. 1000번 반복해 2.5%~97.5% 구간을 95% 신뢰구간으로 씁니다.
4. **차이 검정**: 같은 표본에서 두 모델(또는 두 기간)의 지표 차이를 구하고, 차이의 95% 구간이 **0을 포함하지 않으면 유의하다**고 봅니다. 같은 사용자 구성에 두 결과가 함께 흔들려 공통 변동이 상쇄되므로, 개별 구간이 겹쳐 보여도 차이는 유의할 수 있습니다.

**출력 (`bootstrap_out/`)**

| 파일 | 내용 |
| --- | --- |
| `bootstrap_ci.csv` | 모델 × 기간별 AUC·PR-AUC 95% 구간 |
| `bootstrap_reps.csv` | 반복 횟수 200·500·1000 비교 (로지스틱 회귀, 시드 5개). 구간 끝점이 시드마다 흔들리는 정도 |
| `bootstrap_diff_versions.csv` | 기간 간 차이 (예: 28일 − 14일), 모델별 |
| `bootstrap_diff_models.csv` | 모델 간 차이 (예: CatBoost − LR), 기간별 |

**참고**
- 구간 계산에는 `train_*.py`가 저장한 **시드 평균 예측 확률**을 쓰므로, 트리 모델의 점추정값이 결과 CSV의 시드 평균 지표와 0.0002 안팎으로 다를 수 있습니다.
- 유의함은 "차이가 우연이 아니다"만 뜻하고, 차이가 크다는 뜻은 아닙니다. (예: 28일 − 21일 AUC 차이는 유의하지만 0.004)
- 반복 횟수 비교에서는 1000회가 구간 끝점이 가장 안정적이었습니다.

## 현재 결과 요약 (Test, 기본 설정, 시드 평균)

**28일 버전 (임계값은 Validation의 Youden 기준)**

| 모델 | AUC | PR-AUC | 임계값 | 위험군 비율 | 정밀도 | 재현율 | 특이도 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LogisticRegression | 0.7989 | 0.9272 | 0.822 | 71.9% | 0.908 | 0.806 | 0.654 |
| RandomForest | 0.8013 | 0.9279 | 0.815 | 73.1% | 0.908 | 0.820 | 0.647 |
| XGBoost | 0.8026 | 0.9286 | 0.819 | 72.8% | 0.908 | 0.817 | 0.650 |
| CatBoost | 0.8024 | 0.9291 | 0.820 | 72.6% | 0.909 | 0.816 | 0.653 |

**버전별 AUC**

| 버전 | LogisticRegression | RandomForest | XGBoost | CatBoost |
| --- | --- | --- | --- | --- |
| 7일 | 0.7576 | 0.7585 | 0.7579 | 0.7581 |
| 14일 | 0.7860 | 0.7877 | 0.7885 | 0.7885 |
| 21일 | 0.7943 | 0.7972 | 0.7984 | 0.7982 |
| 28일 | 0.7989 | 0.8013 | 0.8026 | 0.8024 |

- 모든 모델에서 관찰 기간이 길수록 성능이 올라갑니다.
- 트리 모델 3개의 차이는 0.001 안팎이라 의미 있는 차이가 아니고, LR은 14일 이상에서 0.003~0.004 낮습니다.
- 7일 버전은 과거 이탈 기록 피처를 쓸 수 없어 기존 피처만 사용합니다. 14·21·28일 버전은 과거 이탈 기록으로 AUC가 약 0.006~0.007 오릅니다.
- 현재 입력 정보로는 28일 AUC 약 0.80이 한계로 보입니다. (튜닝, 파생 피처, 앙상블, 시기 보정, 시간대 피처를 시도했으나 모두 효과가 없었음)

## 다음 단계

- [x] 하이퍼파라미터 튜닝 (전 버전·4개 모델에서 시도, 효과 미미해 기본 설정 유지)
- [x] 임계값 기준 확정 (Youden 지수)
- [ ] 예측 확률 보정(calibration) 확인
- [ ] 과거 이탈 기록 피처의 운영 가정 확인 (매일 확정된 과거 라벨을 갱신할 수 있는지)
