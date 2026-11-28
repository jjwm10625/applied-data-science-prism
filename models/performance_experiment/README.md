# Hilingual 모델 성능 개선 실험

팀의 전처리·기본 모델 구조를 바탕으로 수행한 **개인 실험**입니다. 팀에서 채택하거나 운영 모델로 확정한 결과가 아닙니다.

## 현재 정리한 단순화 제안: 54개 XGBoost

56일·84일 관련 비율·관측 수 4개 피처를 제외한 **54개 XGBoost, seed 0~4 평균 확률**을 단순화 제안으로 정리했습니다. 기존 58개 피처·80:20 앙상블의 설정과 저장 결과는 보존합니다. 장기 이력 전체를 제거한 구성은 아니며, 전체 과거 이탈 비율 등 나머지 이력 정보는 유지합니다.

| 구성 | 피처 수 | 학습 모델 수 | Validation ROC-AUC | Test ROC-AUC | Test AP |
|---|---:|---:|---:|---:|---:|
| 기존 XGBoost 평균 확률 | 58 | 5 | 0.810073 | 0.810575 | 0.932279 |
| 기존 XGBoost·CatBoost 80:20 | 58 | 10 | 0.810119 | 0.810601 | 0.932425 |
| 56일 피처만 제외한 XGBoost | 56 | 5 | **0.810497** | 0.810598 | 0.932354 |
| 두 기간 피처를 제외한 XGBoost | **54** | 5 | 0.810316 | **0.811080** | **0.932591** |

54개는 Validation 최고 점수 구성이 아닙니다. 제거 실험의 Validation 성능 차이가 작아 피처 수를 줄이는 후보로 사용자가 추가 평가를 요청했고, 해당 후보·설정을 고정한 후 Test를 평가했습니다. 요청 당시 56개 후보의 Test는 이미 확인한 상태였으며, 기존 Test를 여러 차례 확인했습니다. 따라서 새로운 독립 최종 평가나 통계적으로 유의한 개선으로 표현하지 않습니다. Test 결과를 이용한 추가 피처·기간·Seed 탐색은 수행하지 않았습니다. 팀 채택 및 운영 임계값은 미확정입니다.

대표 실행 파일과 전체 재현 순서는 아래의 **56일·84일 피처 제거 검증 → 54개 후보 고정 평가**입니다. 필요한 입력은 기존 전처리 결과 두 파일뿐이며, 저장 모델이 없어도 재학습할 수 있습니다. 제거 실험 결과 폴더가 없는 새 환경에서는 먼저 Validation 제거 실험을 실행해야 합니다. 기존 `config.json`, `compare_models.py`, `run_experiment.py`는 58개 구성용으로 유지합니다.

## 실험 내용과 결과

담당자 문서를 참고해 구현한 과거 이력·개인 기준선 피처에 연속 패턴과 장기 확정 이탈 이력을 추가했습니다. 담당자 원본 코드를 그대로 전달받은 것은 아닙니다.

| 구성 | 입력 수 | XGBoost seed 0 Validation AUC |
|---|---:|---:|
| 기존 행동·이력·연속 패턴 | 48 | 0.801649 |
| 장기 확정 이력 추가 | 58 | 0.809899 |

58개 구성에서 XGBoost·CatBoost 각각 seed 0~4를 학습하고, Validation AUC로 평균 예측의 혼합 비율을 선택했습니다. 선택한 비율은 XGBoost 80% + CatBoost 20%입니다.

| 제안 구성 | Validation | Test |
|---|---:|---:|
| ROC-AUC | 0.810119 | 0.810601 |
| Average Precision | 0.937433 | 0.932425 |

모델·피처·가중치를 Validation에서 고정한 후 기존 팀 Test 95,150행을 평가했습니다. 이전에도 확인했던 Test이므로 독립적인 최종 검증으로 표현하지 않습니다. 두 표는 seed 하나의 지표와 실제 혼합 확률의 지표로 계산 방식이 다릅니다.

### 동일한 58개 피처로 네 모델 및 앙상블 재학습 비교

`compare_models.py`를 실제 전처리 데이터에서 실행했습니다. Logistic Regression은 1회, Random Forest·XGBoost·CatBoost는 각각 seed 0~4로 학습했습니다. 동일한 관측 행·피처·사용자 가중치를 적용했고, 각 모델의 고정 설정을 사용했습니다. 네 모델에 동등한 튜닝을 수행했다는 의미는 아닙니다.

| 구성 | 학습 모델 수 | Validation ROC-AUC | Test ROC-AUC | Validation AP | Test AP |
|---|---:|---:|---:|---:|---:|
| Logistic Regression | 1 | 0.804303 | 0.807001 | 0.934468 | 0.931002 |
| Random Forest 평균 확률 | 5 | 0.806485 | 0.809280 | 0.935249 | 0.930576 |
| XGBoost 평균 확률 | 5 | 0.810073 | 0.810575 | 0.937447 | 0.932279 |
| CatBoost 평균 확률 | 5 | 0.809518 | 0.809467 | 0.936824 | 0.932484 |
| XGBoost 80% + CatBoost 20% | 10 | **0.810119** | **0.810601** | 0.937433 | 0.932425 |

위 값은 각 Seed 지표의 산술평균이 아니라, Seed별 예측 확률을 평균한 뒤 평가한 결과입니다. 앙상블은 기존 혼합 비율을 고정해 평가했으며, 기존 Validation·Test AUC와 AP가 재현되었습니다. Test 점수를 보고 혼합 비율이나 Seed를 다시 선택하지 않았습니다.

확인된 사실:

- XGBoost 평균 확률만으로도 기존 팀 Test ROC-AUC 0.81을 넘었습니다.
- 앙상블의 XGBoost 대비 AUC 차이는 Validation 약 +0.000046, Test 약 +0.000027입니다.
- 이 작은 차이의 통계적 유의성을 검증한 것은 아닙니다.

팀 검토 후보는 Validation AUC가 가장 높은 고정 앙상블과, 구성 모델 수가 절반인 XGBoost 평균 확률입니다. 실제 추론 시간은 비교하지 않았으며, Test가 높은 개별 Seed를 골라 채택하지 않습니다. 모델 채택 및 알림 발송 임계값은 아직 확정하지 않았습니다.

이번 비교의 F1용 임계값은 각 구성의 Validation에서만 정했습니다. Logistic Regression·Random Forest는 0.44, XGBoost는 0.36, CatBoost는 0.38, 앙상블은 0.43이며, 운영 임계값이 아닙니다.

로컬 결과 위치: `processed_kst/four_models_58_with_ensemble/`

- `summary.csv`: 네 모델·앙상블의 Validation/Test 비교
- `seed_metrics.csv`: 개별 Seed의 평가 결과
- `manifest.json`: 데이터·코드 식별 정보, 피처·설정·분할·Seed 및 완료 상태

결과 CSV·JSON은 기존 Git 제외 정책에 따라 로컬에 보존하고, 위 집계 성능표는 공유 가능한 README에 기록합니다.

## 코드와 로컬 결과

```text
models/performance_experiment/
    features.py          # 58개 피처 구성
    run_experiment.py    # 고정 학습·검증·예측
    compare_models.py    # 네 모델과 고정 80:20 앙상블 비교
    ablate_history_windows.py  # 기간 피처 제거 검증·54개/56개 후보 고정 평가
    config.json          # 공유 가능한 실험 설정·버전·참고 지표
    requirements.txt     # 검증한 라이브러리 버전
    README.md            # 실험 설명
tests/test_performance_experiment.py

processed_kst/performance_experiment/   # Git 제외, 로컬 보존
    experiment.json      # 설정·성능·비교·검증 기록 통합
    models/              # 학습 모델 10개, 약 4.6MB
    predictions/         # Validation·Test 예측 파일
```

GitHub 공유 대상은 코드·설정·README·테스트입니다. 사용자별 예측과 모델 바이너리는 기존 Git ignore 규칙에 따라 로컬에 둡니다. `config.json`만으로 고정 설정을 읽으므로 저장 모델 없이도 재학습할 수 있습니다. 팀의 기존 전처리 코드와 `models/common.py`는 변경하지 않았습니다.

## 입력과 피처

팀의 기존 전처리 과정으로 생성한 다음 파일이 필요합니다.

- `processed_kst/churn_features.csv`
- `processed_kst/daily_activity.parquet`

원본 로그부터 재생성하는 방법은 기존 루트 README와 `run.sh`를 따릅니다. 이 실험 코드는 원본 데이터나 전처리 파일을 수정하지 않습니다.

피처 구성은 기존 행동·Recency 34개 + 문서 기반 이력·개인 기준선 10개 + 연속 패턴 4개 + 장기 확정 이력 10개입니다. 전체 컬럼 순서는 `config.json`에 있습니다.

장기 이력은 56일·84일·관측 가능한 전체 과거의 확정 라벨 비율과 표본 수, 최근 대비 변화, 연속 이탈 라벨 행 수, 최근 확정 비이탈 라벨 이후 경과와 존재 여부입니다. 과거 라벨은 reference_date ≤ t-8, 활동은 date < t만 사용합니다. 실제 운영에서도 성숙한 라벨을 순차 갱신할 수 있어야 합니다. 최초 관측일은 가입일이 아닙니다.

## 평가 조건

| 분할 | 기준일 범위 | 관측 행 수 |
|---|---|---:|
| Train | 2026-01-01~05-24 | 330,405 |
| Validation | 2026-06-08~07-08 | 49,560 |
| Test | 2026-07-23~10-12 | 95,150 |

학습 가중치는 기존 사용자별 1/sqrt(n)을 평균 1로 정규화합니다. 동일 사용자의 반복 관측이 포함되며 지표는 관측 행 기준입니다. 신규 사용자 성능을 따로 검증한 결과는 아닙니다.

XGBoost는 트리 300개·깊이 4·학습률 0.05, CatBoost는 트리 400개·깊이 6·학습률 0.05를 사용합니다. 전체 설정은 `config.json`에 있습니다. 발송 정책은 미확정이며, 임계값 0.43(F1 최대)·0.72(Precision/Recall 차이 최소)는 Validation 평가용 후보입니다.

## Windows PowerShell 실행

### 네 모델과 고정 앙상블의 동일 피처 비교

`compare_models.py`는 Logistic Regression, Random Forest, XGBoost, CatBoost에 같은 58개 피처·분할·사용자 가중치를 적용합니다. Logistic Regression은 팀 기존 설정(C=1, 최대 반복 3000)과 Train 기준 표준화를, Random Forest는 팀 기존 설정(트리 200개, 최소 잎 50, sqrt 피처 샘플링, 행 샘플링 0.5)을 사용합니다. XGBoost·CatBoost 설정은 기존 `config.json`을 사용합니다. 따라서 동일 데이터에서 고정 설정을 비교하며, 모델마다 동등한 튜닝을 완료했다는 뜻은 아닙니다.

Logistic Regression은 기존 방식대로 seed 0 한 번, 나머지는 기본 seed 0~4로 학습합니다. `summary.csv`의 AUC는 Seed별 확률을 평균한 뒤 계산한 값이며, `seed_auc_mean/std`는 개별 Seed 지표의 평균·표본 표준편차입니다. 단일 Seed의 표준편차는 비워둡니다. F1용 임계값은 Validation에서만 선택해 Test에 적용합니다. Test는 함께 보고하되 선택 기준으로 사용하지 않습니다.

XGBoost와 CatBoost가 모두 선택되면 `summary.csv`에 `ensemble_xgb80_cat20`의 Validation·Test 행도 추가합니다. 각 알고리즘의 Seed 평균 확률을 기존 80:20 비율로 결합하며 혼합 비율을 다시 탐색하지 않습니다. 기본 seed 0~4 실행이 기존 0.81 구성에 대응합니다. 일부 Seed만 실행한 경우에는 해당 Seed로 만든 별도 비교이며, `manifest.json`의 `matches_reference_seeds`에 이를 기록합니다. 서로 다른 알고리즘의 지표를 섞어 계산하지 않도록 앙상블 행의 Seed AUC 평균·표준편차는 비워둡니다. `component_model_count`는 실제 결합한 모델 수입니다. 앙상블의 학습 시간은 이미 학습한 두 모델 종류의 시간 합이며 추가 학습이 아닙니다.

```powershell
# 먼저 seed 0으로 네 모델 비교
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\compare_models.py --seeds 0 --out .\processed_kst\four_models_58_seed0

# 트리 모델은 seed 0~4, Logistic Regression은 한 번
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\compare_models.py --out .\processed_kst\four_models_58_comparison
```

새 출력 폴더에 `manifest.json`, `seed_metrics.csv`, `summary.csv` 세 파일만 생성합니다. 모델 바이너리·개인별 예측은 추가 저장하지 않습니다. 완료된 Seed의 지표는 중간 저장하지만 자동 재개는 지원하지 않습니다. 기존 결과 폴더는 덮어쓰지 않습니다. 기존 80:20 앙상블의 결과와 구성을 변경하지 않습니다.

### 56일·84일 피처 제거 검증

`ablate_history_windows.py`는 XGBoost의 기존 설정과 seed 0~4를 유지하고, 전체 58개 / 56일 관련 2개 제거(56개) / 84일 관련 2개 제거(56개) / 두 기간 관련 4개 제거(54개)를 비교합니다. 모든 구성에서 같은 Train·Validation 관측 행, 결측값 처리, 사용자 가중치를 유지합니다. 전체 구성도 새로 학습하며 기존 0.81 모델·예측은 변경하지 않습니다. 입력 해시가 기존 실험과 같은지도 확인합니다.

```powershell
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\ablate_history_windows.py --out .\processed_kst\history_window_ablation_v1
```

Test는 평가하지 않으며 모델·임계값 튜닝도 하지 않습니다. 56일·84일은 실험 기간으로, 각각이 최적 기간이라고 검증한 결과는 아닙니다. 두 기간의 피처를 제거해도 전체 과거 이탈 비율 등 다른 장기 이력은 남습니다. 따라서 이 실험은 장기 이력 전체의 필요성이나 최적 기간을 검증하는 것이 아니라 해당 4개 피처의 추가 기여도를 확인합니다.

결과는 새 폴더의 `seed_metrics.csv`, `summary.csv`, `manifest.json`에 저장합니다. 요약에는 개별 Seed 지표의 평균·표본 표준편차, 같은 Seed의 전체 구성 대비 AUC 차이, Seed 평균 확률의 성능을 구분해 기록합니다. Seed 간 변동은 사용자·시기 변화에 대한 통계적 불확실성을 나타내지 않습니다. 기존 결과 폴더는 덮어쓰지 않으며 중간 저장은 지원하지만 자동 재개는 지원하지 않습니다.

실행 결과 (`processed_kst/history_window_ablation_v1/`):

| 구성 | 피처 수 | Seed AUC 평균 ± 표본 표준편차 | 평균 확률의 Validation AUC | 전체 대비 차이 | 평균 확률의 Validation AP |
|---|---:|---:|---:|---:|---:|
| 전체 | 58 | 0.809859 ± 0.000068 | 0.810073 | 0 | 0.937447 |
| 56일 관련 2개 제외 | 56 | 0.810346 ± 0.000253 | **0.810497** | +0.000423 | 0.937785 |
| 84일 관련 2개 제외 | 56 | 0.809989 ± 0.000231 | 0.810153 | +0.000080 | 0.937541 |
| 두 기간의 4개 제외 | 54 | 0.810148 ± 0.000355 | 0.810316 | +0.000243 | **0.937829** |

56일 관련 두 피처를 제외한 구성은 같은 Seed 비교에서도 5개 모두 AUC가 증가했습니다. 고정 설정의 이번 Validation에서 해당 피처의 추가 이득은 확인되지 않았고, 기간별 정보 중복 또는 샘플링 변화 등이 원인일 수 있습니다. 다만 원인을 분리한 실험이나 통계적 유의성 검증은 수행하지 않았으며, 다른 기간·모델에서 불필요하다고 단정하지 않습니다. 56일 제외 구성을 후속 검토 후보로 기록하되 기존 58개 설정·저장 모델·0.81 결과는 유지합니다. 이번 실험의 Test 성능은 계산하지 않았습니다. 20회 학습을 완료했고, 전체 58개 기준의 평균 예측 Validation AUC·AP는 기존 네 모델 비교와 일치했습니다.

### 54개·56개 XGBoost 후보 고정 평가

Validation 제거 실험에서 평균 예측 AUC가 가장 높았던 `without_56d`를 별도 후보로 평가할 수 있습니다. 56일 관련 두 피처만 제외하고 84일 관련 피처는 유지합니다. 후보·피처·설정·Seed를 `selection.json`에 먼저 고정한 뒤, 같은 XGBoost 설정과 seed 0~4로 재학습합니다. 제거 실험의 Validation AUC·AP 재현을 확인한 후 Test 확률과 성능을 계산하며 Test로 구성을 다시 선택하지 않습니다.

단순성을 고려한 54개 구성은 `--candidate without_56d_84d`로 명시합니다. 이 후보는 Validation 최고 점수 구성이 아니며, 56개 Test를 확인한 뒤 사용자가 요청한 추가 실험이라는 사실도 선택 기록에 남깁니다. 아래 명령은 앞 단계의 Validation 제거 실험 폴더가 필요합니다. 실행 예시의 출력 경로가 이미 있으면 새 경로를 사용해야 합니다.

```powershell
# 54개 단순화 후보: 56일·84일 피처 모두 제외
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\ablate_history_windows.py --evaluate-candidate-from .\processed_kst\history_window_ablation_v1 --candidate without_56d_84d --out .\processed_kst\history_window_candidate_54_v1

# 56개 비교 후보: 56일 피처만 제외, 84일 피처 유지
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\ablate_history_windows.py --evaluate-candidate-from .\processed_kst\history_window_ablation_v1 --out .\processed_kst\history_window_candidate_56_v1
```

출력은 선택 기록 `selection.json`, 평가·모델 해시 `metrics.json`, XGBoost 모델 5개와 Validation·Test 예측 Parquet 두 파일입니다. 기존 58개 `config.json`과 모델·앙상블 결과는 변경하지 않습니다. 이 후보의 성능은 기존 58개 앙상블의 성능과 구분해야 하며, 운영 모델 채택·임계값은 미확정입니다.

실행 결과 (`processed_kst/history_window_candidate_54_v1/`, `processed_kst/history_window_candidate_56_v1/`):

| 구성 | Validation AUC | Test AUC | Validation AP | Test AP |
|---|---:|---:|---:|---:|
| 56개 XGBoost 평균 확률 | 0.810497 | 0.810598 | 0.937785 | 0.932354 |
| 54개 XGBoost 평균 확률 | 0.810316 | 0.811080 | 0.937829 | 0.932591 |

각 후보의 피처 제거 실험 Validation AUC·AP가 재현된 후 Test를 평가했습니다. 두 구성 모두 기존 팀 Test AUC 0.81을 넘었습니다. 54개는 입력 피처 수를 줄이는 제안이며, 56개는 Validation AUC가 가장 높은 비교 후보입니다. 과거부터 반복 확인한 동일 Test이므로 독립적인 새 검증으로 표현하지 않습니다. 구성 간 작은 성능 차이의 통계적 유의성은 검증하지 않았고, 어느 구성을 팀 모델로 사용할지는 미확정입니다.

### 기존 58개 제안 구성 재현 명령

프로젝트 루트에서 실행합니다. 아래는 재현 명령이며 이름 정리 과정에서 새 학습은 실행하지 않았습니다.

```powershell
# 필요한 환경에서만 의존성 설치
.\.venv\Scripts\python.exe -X utf8 -m pip install -r .\models\performance_experiment\requirements.txt

# 테스트 및 로컬 저장 모델의 예측 재현 확인
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p test_performance_experiment.py
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py verify

# 저장 모델 없이 설정과 전처리 결과로 재학습·평가
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py train --out .\processed_kst\performance_reproduction

# 재학습한 결과 검증
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py verify --model-dir .\processed_kst\performance_reproduction
```

기존 출력 경로가 있으면 덮어쓰지 않습니다. 재학습은 설정을 고정한 재현이며 튜닝이나 Test 기준 재선택을 수행하지 않습니다. 재현용 데이터 해시·버전·기준 지표가 다르면 중단합니다.

보유 데이터의 특정 기준일 예측이 필요한 경우:

```powershell
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py predict --date 2026-10-19 --out .\processed_kst\snapshot_20261019.parquet
```

이는 과거 기준일 예측이며 최신 사용자 상태나 실제 알림 발송을 뜻하지 않습니다. 커밋·Push·팀 공통 코드 병합은 별도 검토 후 진행합니다.
