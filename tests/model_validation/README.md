# 모델 검증 코드

최종 보고서 4.3.2의 **분할 중복 검사**와 **28일 Train 라벨 셔플 검사**를 실행합니다.
모델 튜닝이나 모델 선정용 코드가 아니며, `final_model/common.py`의 분할·피처 생성·학습 가중치를 사용합니다.

## 파일 구성

| 파일 | 역할 |
|---|---|
| `check_data_split.py` | 분할별 행·사용자 수, 기간, 분할 내부와 분할 간 사용자·기준일 중복 확인 |
| `check_label_shuffle.py` | 28일 XGBoost·CatBoost의 원래 라벨과 Train 라벨 셔플 결과 비교 |

`check_`로 시작하는 파일은 기본 `python -m unittest discover -s tests`에서 자동 실행되지 않습니다.
아래 명령으로 각각 실행합니다. 두 코드는 원본 CSV와 기존 모델 코드를 수정하지 않습니다.

## 준비 및 실행

먼저 프로젝트의 전처리를 완료하여 `processed_kst/churn_features.csv`를 준비합니다.
프로젝트 루트의 Windows PowerShell에서 실행하세요.

```powershell
# 필요한 패키지가 설치되어 있지 않을 때 실행
.\.venv\Scripts\python.exe -X utf8 -m pip install numpy pandas scikit-learn xgboost catboost

# 분할 중복 검사: 모델을 학습하지 않음
.\.venv\Scripts\python.exe -B -u -X utf8 .\tests\model_validation\check_data_split.py

# 라벨 셔플 검사: 원래 라벨 2회 + 셔플 10회, 총 12회 모델 학습
.\.venv\Scripts\python.exe -B -u -X utf8 .\tests\model_validation\check_label_shuffle.py
```

`.venv`는 이 문서에서 사용하는 Python 환경의 위치입니다. 가상환경 활성화는 필요하지 않으며,
다른 환경을 사용한다면 실행 파일 경로를 해당 Python으로 바꾸세요.

입력 CSV를 다른 위치에 두었다면 마지막에 경로를 지정할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -B -u -X utf8 .\tests\model_validation\check_data_split.py "D:\data\churn_features.csv"
.\.venv\Scripts\python.exe -B -u -X utf8 .\tests\model_validation\check_label_shuffle.py "D:\data\churn_features.csv" --out .\processed_kst\model_validation\label_shuffle_28_run2
```

생략한 입력 경로와 기본 출력 경로는 스크립트 위치에서 찾은 프로젝트 루트를 기준으로 합니다.
직접 지정한 상대 경로는 현재 PowerShell 위치를 기준으로 합니다.
셔플 출력 폴더가 비어 있지 않으면 중단합니다. 재실행할 때는 새로운 `--out` 경로를 지정하세요.

## 검사 방법

### 분할 중복

`final_model/common.py`의 `SPLIT`을 사용합니다. 보고서 실험 당시 구간은 다음과 같습니다.

| 분할 | 시작 | 종료 | 관측 행 | 고유 사용자 |
|---|---|---|---:|---:|
| Train | 2026-01-01 | 2026-05-24 | 330,405 | 8,412 |
| Validation | 2026-06-08 | 2026-07-08 | 49,560 | 2,826 |
| Test | 2026-07-23 | 2026-10-12 | 95,150 | 3,120 |

보고서 데이터에서 각 분할 내부 및 분할 간 사용자·기준일 중복은 모두 0건이었습니다.
공유 사용자는 Train/Validation 1,899명, Train/Test 1,320명, Validation/Test 1,373명입니다.
같은 사용자가 다른 날짜에 등장하는 시간순 평가이므로 공유 사용자 자체를 실패로 처리하지 않습니다.

중복, 빈 분할, 누락되거나 잘못된 사용자 ID·날짜 등이 발견되면 종료 코드 1로 끝납니다.
정상 종료 코드 0은 이 스크립트가 검사하는 항목의 통과를 뜻하며, 모든 데이터 누수가 없음을 뜻하지 않습니다.
행 인덱스 중복 0만으로 안전성을 판단하지 않고 사용자·기준일 쌍도 함께 확인합니다.

### Train 라벨 셔플

- 관찰 기간 28일, 입력 피처 44개: 기본 피처 34개 + 과거 이력·개인 기준선 10개
- `final_model`과 동일한 XGBoost·CatBoost 기본 설정 및 사용자별 `1/sqrt(n)` 학습 가중치
- 모델 Seed 0 고정, 셔플 Seed 0~4 반복
- Train 라벨을 행 사이에서 무작위로 재배치하므로 전체 라벨 개수는 유지
- 과거 이력에서 참조하는 Train 라벨도 변경한 뒤 이력 피처를 다시 생성
- 결측값 처리 기준과 이력 보정 사전확률은 Train에서 계산
- Validation의 평가 정답은 원래 라벨 유지, **Test는 평가하지 않음**

과거 라벨은 `common.build_history`의 기준일 이전 확정 조건을 따릅니다.
Train 이전 라벨은 그대로 유지하고, Validation 구간에서도 이전에 확정된 라벨은 이후 날짜의
이력 계산에 사용될 수 있습니다. 모든 라벨을 섞는 실험과 구분해야 합니다.

## 보고서와 대조한 기존 저장 결과

다음 값은 기존 `label_shuffle_28/seed_results.csv`를 재집계하여 확인한 값입니다.
이 표는 새 실행의 결과를 자동으로 갱신하지 않습니다.

| 모델 | 원래 라벨 Validation AUC | 셔플 Validation AUC 평균 ± 표준편차 |
|---|---:|---:|
| XGBoost | 0.800536 | 0.472925 ± 0.038483 |
| CatBoost | 0.799979 | 0.482275 ± 0.052592 |

보고서의 셔플 평균 0.4729·0.4823과 일치합니다. 표준편차는 5회 결과의 표본 표준편차(`ddof=1`)입니다.
원래 라벨은 모델별 1회이므로 요약 CSV에서 해당 표준편차가 비어 있는 것은 정상입니다.
패키지 버전·실행 환경에 따라 재실행 수치는 달라질 수 있습니다.

셔플 후 기존 예측 성능이 유지되지 않는지 확인하는 보조 실험이며,
모델 간 우열, 인과관계, 모든 형태의 누수 부재를 증명하지 않습니다.
전체 라벨을 섞어 14·21·28일 Test를 평가하는 실험은 이 폴더에 포함하지 않습니다.

## 생성 결과와 Git 관리

기본 셔플 출력: `processed_kst/model_validation/label_shuffle_28/`

| 파일 | 내용 |
|---|---|
| `seed_results.csv` | 모델·셔플 Seed별 Validation AUC/AP, 피처 수, 소요 시간 |
| `summary.csv` | 조건별 평균·표준편차·최솟값·최댓값 |
| `manifest.json` | 입력·공통 코드 해시, 패키지 버전, 분할, 피처 목록, 모델 설정, 실행 상태 |

소요 시간은 모델 생성·학습·예측·지표 계산을 포함하며 순수 학습 시간과 구분합니다.
각 학습 완료 후 `seed_results.csv`를 저장합니다. `summary.csv`는 12회 완료 후 생성하고,
`manifest.json`의 `status`가 `complete`일 때 전체 실행이 완료된 것입니다.
중단 후 자동 재개는 지원하지 않으므로 새 출력 폴더로 다시 실행하세요.

기본 결과 경로는 기존 `.gitignore`에 따라 제외됩니다. 코드 두 개와 이 README만 Git에 추가하고,
원본 데이터와 로컬 결과물을 강제로 추가하지 않습니다. 메인 README 수정 없이 이 문서로 실행 방법을 확인할 수 있습니다.
