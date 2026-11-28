# Hilingual 모델 성능 개선 실험

팀 전처리와 공통 코드를 활용한 개인 성능 개선 실험입니다. 팀의 운영 모델로 확정한 결과는 아닙니다.

## 현재 기본 구성: 54개 피처

기존 코드의 기본 입력을 58개에서 **54개**로 변경했습니다. 56일·84일 이력 비율과 관측 수 네 컬럼을 실제 피처 생성 코드에서 제거했습니다. 기본 재현 모델은 **XGBoost seed 0~4의 평균 확률**입니다.

제거한 컬럼:

- `matured_rate_56d`, `matured_count_log_56d`
- `matured_rate_84d`, `matured_count_log_84d`

| 기본 54개 XGBoost | Validation | Test |
|---|---:|---:|
| ROC-AUC | 0.810316 | 0.811080 |
| AP (Average Precision) | 0.937829 | 0.932591 |

위 결과는 Seed별 지표의 평균이 아니라 Seed 5개의 예측 확률을 평균한 뒤 평가한 값입니다. Test AUC 0.81을 넘었지만, 같은 Test를 반복 확인했으므로 독립적인 새 최종 평가로 표현하지 않습니다. 운영 임계값은 미확정이며 Validation F1 최대 임계값 0.37은 비교용 후보입니다.

## 54개 기준 네 모델 전체 비교 완료

같은 54개 피처·관측 행·시간순 분할·사용자 가중치로 네 모델과 고정 80:20 혼합을 실제 학습·평가했습니다. Logistic Regression 1회, 트리 모델 각각 seed 0~4로 총 16회 학습했습니다. 혼합에는 추가 학습이 없으며 비율을 다시 탐색하지 않았습니다.

| 구성 | 학습 모델 수 | Validation ROC-AUC | Test ROC-AUC | Validation AP | Test AP |
|---|---:|---:|---:|---:|---:|
| Logistic Regression | 1 | 0.804170 | 0.806492 | 0.934479 | 0.930896 |
| Random Forest 평균 확률 | 5 | 0.807253 | 0.809608 | 0.935934 | 0.930857 |
| XGBoost 평균 확률 | 5 | 0.810316 | 0.811080 | **0.937829** | 0.932591 |
| CatBoost 평균 확률 | 5 | 0.809935 | 0.810757 | 0.937100 | **0.932838** |
| XGBoost 80% + CatBoost 20% | 10 | **0.810359** | **0.811268** | 0.937768 | 0.932767 |

XGBoost의 Validation·Test AUC와 AP는 기본 재현 구성과 일치했습니다. 혼합의 XGBoost 대비 AUC 차이는 Validation 약 +0.000042, Test 약 +0.000188이며 통계적 유의성은 검증하지 않았습니다. 기본 재현은 XGBoost 5개로 유지하고, 모델 10개를 사용하는 혼합은 비교 후보로 구분합니다. 운영 모델 채택은 팀 검토 사항입니다.

로컬 결과: `processed_kst/four_models_54_comparison/`

- `summary.csv`: 네 모델과 혼합의 Validation·Test 성능 10행
- `seed_metrics.csv`: 모델·Seed·분할별 성능 32행
- `manifest.json`: 완료 상태, 실제 54개 컬럼, 입력·코드 식별 정보, 설정·Seed

`summary.csv`의 AUC는 각 Seed의 지표 평균이 아닌 평균 확률의 AUC입니다. `seed_auc_mean/std`는 별도 열에 기록하며, 단일 Seed 또는 서로 다른 모델을 혼합한 행의 표준편차는 비워둡니다. 모든 모델이 같은 데이터로 평가됐지만 동등한 튜닝 예산을 적용한 비교는 아닙니다.

## 코드 역할

| 파일 | 역할 |
|---|---|
| `features.py` | 기본 입력 54개 생성. 56일·84일 네 컬럼은 생성하지 않음 |
| `config.json` | 54개 컬럼 순서·분할·버전·기준 지표·기본 XGBoost 5개 설정 |
| `run_experiment.py` | 기본 54개 XGBoost의 고정 학습·검증·기준일 예측 |
| `compare_models.py` | 같은 54개 입력으로 네 모델과 고정 80:20 혼합 비교 |
| `requirements.txt` | 검증한 라이브러리 버전 |
| `tests/test_performance_experiment.py` | 과거 정보 범위·계산·기본 피처 구성 검증 |

별도 54개 실험을 추가하는 구조가 아니라 기존 파일의 기본 구성을 변경했습니다. 이전 제거 실험 코드는 Git 커밋 `4af75e6`에 남아 있습니다. 팀의 기존 모델·전처리 코드는 변경하지 않았습니다.

## 입력과 피처

필요한 입력은 기존 전처리 결과 두 파일입니다.

- `processed_kst/churn_features.csv`
- `processed_kst/daily_activity.parquet`

원본 로그부터 생성하는 방법은 팀의 루트 README와 `run.sh`를 따릅니다. 원본과 전처리 파일은 수정하지 않습니다.

| 피처 그룹 | 개수 | 내용 |
|---|---:|---|
| 기존 행동·Recency | 34 | 최근 28일의 활동·학습·기능·세션·최근성 |
| 과거 이탈 이력 | 5 | 확정된 최근 과거 라벨의 비율·평균·최근값·관측 수·존재 여부 |
| 개인 활동 기준선 | 5 | 개인별 과거 활동·세션 수준과 현재 수준의 차이 |
| 연속 활동·미접속 패턴 | 4 | 최장 활동·미활동 구간, 활동 구간 수, 관측 가능 기간 |
| 전체 과거 확정 이력 | 6 | 전체 과거 비율·관측 수, 최근 대비 변화, 이탈 라벨 연속 행 수, 최근 비이탈 이후 경과·존재 여부 |
| 합계 | 54 | |

장기 이력 전체를 제거한 것은 아닙니다. 라벨은 `reference_date <= t-8`, 활동은 `date < t`만 사용합니다. Train 평균으로 결측값과 사전 비율을 처리합니다. 최초 활동 관측일은 가입일이 아니며, 실제 운영에서도 확정 라벨을 순차 갱신할 수 있어야 합니다. 신규 사용자 성능은 별도 검증하지 않았습니다.

## 데이터와 모델 조건

| 분할 | 기준일 범위 | 관측 행 수 | 사용자 수 |
|---|---|---:|---:|
| Train | 2026-01-01 ~ 05-24 | 330,405 | 8,412 |
| Validation | 2026-06-08 ~ 07-08 | 49,560 | 2,826 |
| Test | 2026-07-23 ~ 10-12 | 95,150 | 3,120 |

같은 사용자의 반복 관측이 포함됩니다. 학습 가중치는 기존 `1/sqrt(n)`을 평균 1로 정규화하며 평가는 관측 행 기준입니다. 분할 사이 사용자 중복이 가능한 시간순 평가입니다.

기본 XGBoost는 트리 300개, 깊이 4, 학습률 0.05, min_child_weight 20, 행·컬럼 샘플링 0.8, hist 방식과 seed 0~4를 사용합니다. 이번 변경에서 튜닝은 하지 않았습니다.

## Windows PowerShell 실행

프로젝트 루트에서 실행합니다. 기존 출력 경로는 덮어쓰지 않으므로 새 학습·예측에는 없는 경로를 지정하세요.

```powershell
# 필요한 환경에서만 설치
.\.venv\Scripts\python.exe -X utf8 -m pip install -r .\models\performance_experiment\requirements.txt

# 계산 규칙 및 기본 피처 테스트
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p test_performance_experiment.py

# 저장 모델로 현재 54개 구성의 예측 재현 확인
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py verify

# 설정과 전처리 결과만으로 기본 54개 XGBoost 재학습
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py train --out .\processed_kst\performance_reproduction_54

# 네 모델과 고정 80:20 혼합을 같은 54개 입력으로 비교
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\compare_models.py --out .\processed_kst\four_models_54_comparison

# 보유한 과거 기준일에 대한 예측
.\.venv\Scripts\python.exe -B -u -X utf8 .\models\performance_experiment\run_experiment.py predict --date 2026-10-19 --out .\processed_kst\snapshot_54_20261019.parquet
```

`train`에는 기존 모델이나 제거 실험 결과가 필요하지 않습니다. 공개 설정과 전처리 파일로 5개 모델을 학습합니다. `verify`에는 로컬 저장 모델·예측이 필요합니다. 패키지 버전, 입력 해시, 피처 순서, 기준 성능이 다르면 중단합니다. `predict`는 과거 데이터 예측이며 최신 사용자 상태나 실제 알림 발송이 아닙니다.

네 모델 비교는 Logistic Regression을 Train에서 표준화해 1회 학습하고, Random Forest·XGBoost·CatBoost는 seed 0~4로 학습합니다. Logistic Regression과 Random Forest는 팀 기존 설정, 나머지는 `config.json`의 고정 설정을 사용합니다. 동일 데이터 비교이며 동등한 튜닝을 완료했다는 뜻은 아닙니다. 비교용 80:20 혼합은 기본 XGBoost 재현과 별개이고 비율을 재탐색하지 않습니다. F1 임계값은 Validation에서 선택해 Test에 적용합니다. 결과 세 파일은 `manifest.json`, `seed_metrics.csv`, `summary.csv`입니다.

현재 54개 기준 네 모델 전체 비교와 고정 혼합 평가를 완료했습니다. 위 54개 결과표와 아래 과거 58개 기록은 구분해 사용합니다.

## 변경 근거와 과거 결과

기존 58개에서 피처 그룹만 제거한 XGBoost Validation 실험(seed 0~4)을 수행했습니다.

| 구성 | 입력 수 | 평균 확률의 Validation AUC |
|---|---:|---:|
| 기존 전체 | 58 | 0.810073 |
| 56일 피처만 제외 | 56 | **0.810497** |
| 84일 피처만 제외 | 56 | 0.810153 |
| 두 기간 피처 모두 제외 | 54 | 0.810316 |

54개는 Validation 최고 구성이 아닙니다. 56개와의 작은 Validation 차이를 감수하고 피처를 줄이는 사용자 선택으로 평가했습니다. 당시 56개 Test는 이미 확인했으며, 같은 Test를 반복 확인했다는 한계를 기록합니다. 작은 차이의 통계적 유의성은 검증하지 않았고 다른 시기·모델에서 해당 피처가 불필요하다고 단정하지 않습니다.

| 과거 비교 기록 | 피처 수 | Validation AUC | Test AUC |
|---|---:|---:|---:|
| XGBoost 평균 확률 | 58 | 0.810073 | 0.810575 |
| XGBoost·CatBoost 80:20 | 58 | 0.810119 | 0.810601 |
| 56일 피처만 제외한 XGBoost | 56 | 0.810497 | 0.810598 |

## 로컬 결과와 Git 공유

현재 기본 저장 모델 경로는 `processed_kst/performance_experiment_54/`입니다. `experiment.json`, XGBoost 모델 5개, Validation·Test 예측을 보관합니다. 이전 58개 모델·결과는 `processed_kst/performance_experiment/`에 그대로 보존합니다. 현재 54개 코드로 과거 58개 저장 모델을 검증하는 것은 지원하지 않으며 이전 커밋을 사용해야 합니다.

Git에는 코드·설정·README·테스트를 공유합니다. 전처리 데이터·모델 바이너리·사용자별 예측은 기존 `.gitignore` 정책대로 로컬에 둡니다. 운영 모델 확정과 develop 병합은 팀 검토가 필요합니다.
