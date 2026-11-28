# Hilingual 모델 성능 개선 실험

팀의 전처리·기본 모델 구조를 바탕으로 수행한 **개인 실험**입니다. 팀에서 채택하거나 운영 모델로 확정한 결과가 아닙니다.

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

### 기존 제안 구성 재현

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
