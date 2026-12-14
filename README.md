<p align="center">
  <img src="assets/images/hilingual-branding.svg" width="100%" alt="하이링구얼 브랜드 배너" />
</p>

<br>

<div align="center">

# 📊 하이링구얼 Hilingual Data

사용자 행동 분석 · 이탈 예측 · 개인화 알림

<p>
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/pandas-150458?style=flat-square&logo=pandas&logoColor=white" alt="pandas" />
  <img src="https://img.shields.io/badge/NumPy-013243?style=flat-square&logo=numpy&logoColor=white" alt="NumPy" />
  <img src="https://img.shields.io/badge/scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white" alt="scikit-learn" />
  <img src="https://img.shields.io/badge/XGBoost-189AB4?style=flat-square" alt="XGBoost" />
  <img src="https://img.shields.io/badge/CatBoost-FFCC00?style=flat-square" alt="CatBoost" />
  <img src="https://img.shields.io/badge/Amplitude-FF6B3B?style=flat-square" alt="Amplitude" />
  <img src="https://img.shields.io/badge/Parquet-242424?style=flat-square" alt="Parquet" />
</p>

데이터사이언스응용 프로젝트 · **PRISM**

[🚀 빠른 시작](#quick-start) &nbsp;·&nbsp; [🗂️ 데이터](#data) &nbsp;·&nbsp; [🔎 분석 기준](#criteria) &nbsp;·&nbsp; [🧠 모델 학습](#training)

[📈 평가 결과](#evaluation) &nbsp;·&nbsp; [🔔 개인화 알림](#notification) &nbsp;·&nbsp; [✅ 재현성](#validation) &nbsp;·&nbsp; [📂 프로젝트 구조](#structure)

</div>

<br>

---

## 📌 프로젝트 소개

하이링구얼(HiLingual)은 영어 일기로 꾸준한 학습 습관을 만드는 서비스예요.

실제 사용자 행동 데이터를 바탕으로 **향후 7일간의 이탈 가능성을 예측하고, 개인별 이용 패턴에 맞는 알림 데이터를 생성해요.**

<table>
  <tr>
    <td align="center"><h2>1,169,885</h2>정제 이벤트</td>
    <td align="center"><h2>10,850</h2>분석 대상 사용자</td>
    <td align="center"><h2>553,373</h2>관측 데이터</td>
  </tr>
</table>

```mermaid
flowchart LR
    A[Amplitude] --> B[데이터 전처리]
    B --> C[행동 피처 생성]
    C --> D[이탈 예측]
    C --> E[선호도 분석]
    D -. 외부 발송 대상 CSV .-> F[개인화 알림 데이터]
    E --> F
```

<br>

## 🛠 기술 스택

| 구분 | 기술 |
| :--- | :--- |
| Language | Python, Bash |
| Data Processing | pandas, NumPy, PyArrow |
| Machine Learning | scikit-learn, XGBoost, CatBoost |
| Data Analysis | Matplotlib, SciPy |
| Data Source | Amplitude |
| Data Storage | CSV, Parquet |
| Testing | unittest |

<br>

<a id="quick-start"></a>

## 🚀 빠른 시작

### 1. 실행 환경

Python 3.9 이상과 Bash가 필요해요. macOS, Linux, Windows WSL에서 실행할 수 있어요.

전처리 및 데이터 검증에 사용한 환경은 다음과 같아요.

| Python | NumPy | pandas | PyArrow |
| :---: | :---: | :---: | :---: |
| 3.9.6 | 2.0.2 | 2.3.3 | 21.0.0 |

### 2. 저장소 내려받기

```bash
git clone https://github.com/jjwm10625/applied-data-science-prism.git
cd applied-data-science-prism
git checkout develop
```

### 3. 파이프라인 실행하기

프로젝트 최상위 폴더에서 아래 명령어 블록을 실행해 주세요.

```bash
bash -eu <<'PIPELINE'
bash run.sh

.venv/bin/python -m pip install \
  scikit-learn xgboost catboost matplotlib scipy

mkdir -p results

for model in logistic_regression random_forest xgboost catboost; do
  .venv/bin/python "models/train_${model}.py" \
    processed_kst/churn_features.csv \
    "results/results_${model}.csv"
done

.venv/bin/python models/bootstrap_ci.py \
  results results/bootstrap_out

.venv/bin/python eda/eda_final.py \
  processed_kst/churn_features.csv results/eda_out

.venv/bin/python -m unittest discover -s tests
PIPELINE
```

전처리 → 피처 생성 → 데이터 검증 → 모델 학습 및 평가 → Bootstrap → EDA → 단위 테스트 순서로 실행하도록 구성했어요.

기본 의존성은 [requirements.txt](requirements.txt)에 정의되어 있으며, 추가 의존성은 위 명령에서 설치해요.

> 통합 실행 명령은 전체 실행 검증이 필요해요. 개인화 앱용 CSV는 별도의 발송 대상 데이터가 필요해요.

<details>
<summary><b>전처리만 실행하려면</b></summary>

<br>

```bash
bash run.sh
```

가상환경 생성, 의존성 설치, 이벤트 정제, 피처 생성 및 데이터 검증을 수행해요.

</details>

<br>

<a id="data"></a>

## 🗂️ 데이터

### 입력 데이터

원본 Amplitude 로그는 저장소에 포함되어 있어 별도로 내려받지 않아도 돼요.

```text
export_data/734177/YYYY-MM/*.json.gz
```

| 항목 | 내용 |
| :--- | :--- |
| 분석 기간 | 2025.10.08 ~ 2026.10.26 |
| 시간 기준 | KST (UTC+9) |
| 원본 파일 | 8,297개 |
| 데이터 형식 | gzip 압축 JSON Lines |
| 사용자 식별자 | `amplitude_id` |

### 전처리

- UTC 이벤트 시간을 KST로 변환해요.
- 식별자 및 이벤트 시간이 누락된 기록을 제외해요.
- UUID를 기준으로 중복 이벤트를 제거해요.
- 이상 사용자 6명과 자동 세션·위젯 카운터를 제외해요.
- 유효한 행동 이벤트 65개를 선별해요.
- 사용자별 일간 활동량과 기능 이용 횟수를 집계해요.

### 결과 데이터

| 파일 | 행 수 | 내용 |
| :--- | ---: | :--- |
| `clean_events.parquet` | 1,169,885 | 정제 이벤트 |
| `daily_activity.parquet` | 63,790 | 일간 활동 집계 |
| `churn_features.csv` | 553,373 | 이탈 피처 및 라벨 |
| `notification_features.parquet` | 553,373 | 알림 선호도 |
| `notification_features_weekday.csv` | 553,373 | 요일별 선호 시간 |

결과는 `processed_kst/`에 저장해요. 각 피처 행은 사용자 한 명의 특정 기준일 관측값을 의미해요.

<br>

<a id="criteria"></a>

## 🔎 분석 기준

### 유효한 사용자 활동

사용자 행동을 세 가지 그룹으로 나눠 분석해요.

| 행동 그룹 | 이벤트 수 | 대표 행동 |
| :--- | :---: | :--- |
| **유입 · Entry** | 2 | 위젯 클릭, 푸시 알림 클릭 |
| **앱 이용 · App usage** | 45 | 화면 조회, 피드 탐색, 소셜 반응 |
| **학습 · Learning** | 18 | 일기 작성, 단어 학습, 발음 사용 |
| **Total** | **65** | |

같은 날 여러 행동이 발생하더라도 전체 활동일은 하루로 계산해요.

자세한 이벤트 분류는 [behavior_groups.py](src/preprocessing/behavior_groups.py)에서 확인할 수 있어요.

### 이탈의 정의

기준일 다음 날부터 7일 동안 유효한 활동이 없다면 이탈로 정의해요.

```text
         Feature Window                Label Window
    ├─────────────────────┤          ├──────────────┤
   t-N                   t-1    t    t+1           t+7
         과거 행동 관측        기준일     미래 이탈 판정
```

| 항목 | 기준 |
| :--- | :--- |
| 기준일 범위 | 2025.11.05 ~ 2026.10.19 |
| 분석 대상 | 기준일 직전 28일 내 활동 사용자 |
| 관측 기간 | 7일 · 14일 · 21일 · 28일 |
| 이탈 라벨 `1` | 향후 7일간 활동 없음 |
| 유지 라벨 `0` | 향후 7일간 활동 있음 |
| 기준일 당일 | 피처 및 라벨 계산에서 제외 |

### 주요 피처

| 피처 | 의미 |
| :--- | :--- |
| `active_days` | 활동일 수 |
| `learning_days` | 학습 활동일 수 |
| `diary_count` | 일기 관련 행동 횟수 |
| `vocabulary_count` | 단어 학습 관련 행동 횟수 |
| `pronunciation_count` | 발음 관련 행동 횟수 |
| `social_count` | 소셜 기능 이용 횟수 |
| `session_count` | 유효 세션 횟수 |
| `learning_ratio` | 전체 활동일 대비 학습일 비율 |
| `recency_days` | 마지막 활동 이후 경과일 |

누적 피처는 겹치지 않는 7일 단위 블록으로 변환해요. 횟수형 피처에는 `log1p`를 적용하고, 관측 기간을 벗어난 최근 활동 경과일은 Train 데이터의 통계로 처리해요.

<br>

<a id="training"></a>

## 🧠 모델 학습

### 실험 설계

4개 모델과 4개 관측 기간을 조합해 총 **16개 실험 조건**을 비교했어요.

| 모델 | 7일 | 14일 | 21일 | 28일 |
| :--- | :---: | :---: | :---: | :---: |
| Logistic Regression | ✓ | ✓ | ✓ | ✓ |
| Random Forest | ✓ | ✓ | ✓ | ✓ |
| XGBoost | ✓ | ✓ | ✓ | ✓ |
| CatBoost | ✓ | ✓ | ✓ | ✓ |
| 입력 피처 수 | 10 | 18 | 26 | 34 |

### 데이터 분할

과거 데이터로 학습하고 미래 데이터로 평가할 수 있도록 시간 기반 분할을 적용했어요.

| 구분 | 기간 | 행 수 |
| :--- | :--- | ---: |
| Train | 2026.01.01 ~ 05.24 | 330,405 |
| Validation | 2026.06.08 ~ 07.08 | 49,560 |
| Test | 2026.07.23 ~ 10.12 | 95,150 |
| **Total** | | **475,115** |

각 분할 사이에는 14일의 공백을 두어 이전 구간의 미래 이탈 라벨 기간이 다음 구간의 기준일과 겹치지 않도록 했어요.

<details>
<summary><b>모델별 하이퍼파라미터 및 학습 설정</b></summary>

<br>

| 모델 | 주요 하이퍼파라미터 |
| :--- | :--- |
| Logistic Regression | `C=1.0`, `max_iter=3000` |
| Random Forest | `n_estimators=200`, `min_samples_leaf=50`, `max_features="sqrt"`, `max_samples=0.5` |
| XGBoost | `n_estimators=300`, `max_depth=4`, `learning_rate=0.05`, `subsample=0.8`, `colsample_bytree=0.8`, `min_child_weight=20` |
| CatBoost | `iterations=400`, `depth=6`, `learning_rate=0.05` |

- 사용자별 반복 관측 수에 따라 `1/√n` 학습 가중치를 적용해요.
- Logistic Regression은 Train 데이터 기준으로 표준화해요.
- 트리 기반 모델은 5개의 고정 Seed로 반복 학습해요.
- Validation에서 0.30~0.95 범위를 0.01 간격으로 탐색해 F1-score가 최대인 임계값을 선택해요.

</details>

<br>

<a id="evaluation"></a>

## 📈 평가 결과

### 모델 성능

28일 관측 기간의 기존 Test 평가 결과예요.

| Model | ROC-AUC ↑ | PR-AUC ↑ | F1-score ↑ |
| :--- | ---: | ---: | ---: |
| Logistic Regression | 0.7917 | 0.9229 | 0.9206 |
| Random Forest | 0.7952 | 0.9242 | 0.9208 |
| XGBoost | 0.7965 | 0.9249 | **0.9215** |
| CatBoost | **0.7966** | **0.9253** | 0.9214 |

CatBoost는 ROC-AUC와 PR-AUC에서, XGBoost는 F1-score에서 가장 높은 성능을 기록했어요.

> [기존 실험 기록](models/README.md)을 기준으로 작성했으며, 현재 코드의 재실행 결과와 대조가 필요해요. 최종 운영 모델은 확정되지 않았어요.

### 통계적 검증

동일 사용자의 반복 관측을 고려해 사용자 단위 Bootstrap을 적용했어요.

| 항목 | 설정 |
| :--- | :--- |
| 표본 추출 단위 | 사용자 |
| 반복 횟수 | 1,000회 |
| 신뢰구간 | 95% |
| 평가 지표 | ROC-AUC, PR-AUC |
| 비교 대상 | 모델 및 관측 기간별 성능 차이 |

### 결과 파일

| 경로 | 내용 |
| :--- | :--- |
| `results/results_<model>.csv` | 모델별 평가 지표 |
| `results/results_<model>_preds.npz` | Test 정답 및 예측 확률 |
| `results/bootstrap_out/` | 신뢰구간 및 성능 비교 |
| `results/eda_out/` | EDA 이미지 6개 및 요약 데이터 |

<br>

<a id="notification"></a>

## 🔔 개인화 알림

최근 28일간의 행동을 분석해 사용자별 선호 기능과 이용 시간을 찾아요.

| 개인화 요소 | 분석 기준 |
| :--- | :--- |
| **선호 기능** | 가장 많이 이용한 기능 |
| **선호 요일** | 활동량이 가장 많은 요일 |
| **선호 시간** | 활동량이 가장 많은 시간 |
| **요일별 선호 시간** | 각 요일의 활동량이 가장 많은 시간 |

```mermaid
flowchart LR
    A[외부 발송 대상 CSV] --> C[사용자별 프로필 결합]
    B[개인별 선호도] --> C
    C --> D[앱 연동용 CSV]
    C --> E[분석용 CSV]
```

### 실행 방법

실제 실행 시 `notification_features_weekday.csv` 파일을 `personalized_notification.py` 스크립트와 같은 디렉터리(`src/notification/`)에 준비해야 해요.

프로젝트 최상위 폴더에서 아래 명령어를 실행해 주세요.

```bash
cp processed_kst/notification_features_weekday.csv \
  src/notification/notification_features_weekday.csv

.venv/bin/python src/notification/personalized_notification.py
```

실행 후 `user_id`, `reference_date`, `send_flag`가 포함된 발송 대상 CSV의 절대 경로를 입력해 주세요.

### 앱 연동용 데이터

목요일 오후 6시에 일기 기능을 가장 많이 이용한 사용자의 데이터 예시예요.

```csv
user_id,preferred_hour,preferred_weekday,preferred_feature
example_user,18,Thu,diary
```

| 필드 | 의미 |
| :--- | :--- |
| `user_id` | 사용자 식별자 |
| `preferred_hour` | 선호 시간 (0~23) |
| `preferred_weekday` | 선호 요일 (Mon~Sun) |
| `preferred_feature` | 선호 기능 |

결과는 다음 경로에 저장해요.

```text
src/notification/results/
├── personalized_notification_app_YYYY-MM-DD.csv
└── personalized_notification_analysis_YYYY-MM-DD.csv
```

모델 예측 결과의 발송 대상 변환과 실제 iOS 알림 예약·수신·딥링크 처리는 별도 구현 범위예요.

<br>

<a id="validation"></a>

## ✅ 재현성 및 검증

### Random Seed

| 구분 | Seed |
| :--- | :--- |
| Random Forest | `0, 1, 2, 3, 4` |
| XGBoost | `0, 1, 2, 3, 4` |
| CatBoost | `0, 1, 2, 3, 4` |
| Bootstrap | `0` |
| Bootstrap 반복 횟수 비교 | `100~104` |
| EDA 표본 추출 | `0` |
| 피처 표본 검증 | `42` |

Logistic Regression은 기본 solver를 사용하며 별도의 `random_state`는 지정하지 않았어요.

### 데이터 누수 방지

- 피처 생성에는 기준일 이전 데이터만 사용해요.
- 표준화 및 결측 대체 통계는 Train에서 산출해요.
- 분류 임계값은 Validation에서만 선택해요.
- 데이터 분할에는 고정된 시간 구간을 사용해요.

동일 사용자와 일부 과거 관측 기간은 여러 분할에 포함될 수 있어요.

### 검증 결과

| 검증 항목 | 결과 |
| :--- | :--- |
| 피처 표본 검증 | ✅ 1,000행 · 오류 0건 |
| 전체 행동 기준 검증 | ✅ 553,373행 PASS |
| 단위 테스트 | ✅ 2개 통과 |

기존 생성 데이터를 기준으로 검증한 결과예요. 아래 명령어로 다시 확인할 수 있어요.

```bash
.venv/bin/python src/preprocessing/validate_features.py
.venv/bin/python src/preprocessing/validate_behavior_union.py
.venv/bin/python -m unittest discover -s tests
```

### 재현성 체크리스트

- [x] README documents a single command that runs the pipeline
- [x] requirements / environment file included
- [ ] seeds fixed and results reproducible

주요 무작위 연산의 Seed는 고정되어 있어요. 다만 전체 의존성 및 패키지 버전 고정, 통합 파이프라인 실행 검증이 필요해요.

<br>

<a id="structure"></a>

## 📂 프로젝트 구조

```text
.
├── README.md
├── run.sh                  # 전처리 및 검증
├── requirements.txt        # 기본 의존성
├── assets/                 # 브랜딩 이미지
├── export_data/            # Amplitude 원본 데이터
├── processed_kst/          # 전처리 결과
│
├── src/
│   ├── preprocessing/      # 이벤트 정제 및 피처 생성
│   ├── notification/       # 개인화 알림 데이터 생성
│   └── modeling/
│
├── models/
│   ├── common.py
│   ├── train_logistic_regression.py
│   ├── train_random_forest.py
│   ├── train_xgboost.py
│   ├── train_catboost.py
│   └── bootstrap_ci.py
│
├── eda/                    # 탐색적 데이터 분석
├── tests/                  # 단위 테스트
├── reports/                # 분석 및 검증 보고서
├── notebooks/
├── configs/
├── site/
└── docs/                   # 프로젝트 문서
```

<br>

## 📚 참고 자료

- [모델 학습 및 평가](models/README.md)
- [행동 그룹 매핑](reports/behavior_group_mapping.md)
- [이벤트 모델링 분류](reports/event_modeling_classification.md)
- [이벤트 최초 관측일](reports/event_introductions.md)
- [위젯 세션 검증](reports/widget_session_audit.md)
