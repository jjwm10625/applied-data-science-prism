# HiLingual 사용자 이탈 예측 전처리

Amplitude 이벤트를 사용자별 일간 활동과 이탈 예측용 Feature로 변환하는 프로젝트입니다. 현재 범위는 전처리, Feature·라벨 생성 및 검증 코드이며 모델 학습 성능은 확인하지 않았습니다.

## 1. Amplitude 원본 데이터 분석

입력은 `export_data/734177/*.json.gz`의 줄 단위 JSON 이벤트입니다. 현재 코드는 `amplitude_id`, `event_time`, `event_type`, `session_id`, `uuid`를 사용합니다. 전처리·Feature 생성·검증 코드는 `src/preprocessing/`, ID 연결 관계 및 사용자·이벤트 분포 탐색 코드는 그 아래 `inspection/`에 모았습니다. 원본 데이터와 개별 사용자 식별값은 포함하지 않습니다.

## 2. user_id 누락 문제와 사용자 식별

원본 `user_id` 누락 문제에 대응하여 전처리는 `amplitude_id`를 문자열로 변환해 출력의 `user_id` 컬럼에 저장합니다. 이 컬럼은 서비스의 원본 `user_id`와 의미가 다릅니다. 누락률이나 ID 매핑 정확도는 이번 작업에서 측정하지 않았습니다. 하나의 사용자가 여러 Amplitude ID를 갖는 경우 등 식별 통합의 적절성은 추가 검증이 필요합니다.

## 3. 이벤트 정제 및 일간 활동 생성

`preprocess.py`는 ID·시간이 없는 이벤트를 제외하고 UUID가 있는 이벤트의 중복을 제거합니다. UUID가 없는 이벤트는 중복 제거 대상이 아닙니다. 시간대가 없는 입력 시간은 UTC로 해석하며 KST로 변환합니다. 현재 분석 기간 설정은 KST `2025-10-08`부터 `2026-10-26`까지입니다.

일간 활동에는 이벤트 수, 유효 세션 수(`None`, `-1` 제외), 일기·단어장·발음·소셜 기능별 이벤트 수가 들어갑니다. 기능 분류는 코드의 이벤트명 목록을 기준으로 합니다.

출력은 `processed_kst/clean_events.parquet`, `processed_kst/daily_activity.parquet`입니다. 전처리를 다시 실행하면 이 두 파일은 덮어써지므로 필요한 결과는 먼저 별도 보관해야 합니다.

## 4. 7·14·21·28일 Feature

`build_churn_features.py`는 기준일 직전 7·14·21·28일의 활동량 합계 및 활동 일수, 마지막 활동 이후 경과일(`recency_days`)을 생성합니다. 활동이 없는 날은 0으로 채우고 기준일 당일은 Feature에서 제외합니다.

## 5. 기준일 및 향후 7일 이탈 라벨

현재 Feature 코드의 데이터 기간 설정은 `2025-10-26`부터 `2026-10-26`까지입니다. 과거 28일과 향후 7일을 확보하도록 기준일 후보를 `2025-11-23`부터 `2026-10-19`까지 설정합니다. 사용자 최초 활동 다음 날 이후만 허용하고, 기본적으로 최근 28일에 활동한 사용자만 포함합니다.

기준일 다음 날부터 7일간 이벤트가 없으면 `churn_label=1`, 있으면 `0`입니다. 기준일 당일은 라벨 구간에도 포함하지 않습니다. 이는 활동 부재에 따른 운영상 정의이며 영구 이탈 여부를 확정하는 것은 아닙니다.

**기준일 선정 방식은 개선 중입니다.** 사용자별 관찰 기간, 반복 샘플의 편향, 최근 활동 조건과 이탈 정의는 추가 논의가 필요합니다.

출력은 `processed_kst/churn_features.parquet`입니다. 기존 파일이 있으면 `_v2`, `_v3` 등 새 이름으로 저장합니다.

## 6. 실행 방법

Python 3.9 이상과 Parquet 처리를 위한 pyarrow가 필요합니다. 의존성 버전은 고정하지 않았으며 별도 재현 환경 검증은 필요합니다.

모든 명령은 프로젝트 최상위 `hilingual-data/`에서 실행합니다. 스크립트가 있는 하위 폴더로 이동하면 상대 데이터 경로가 달라집니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# 승인된 로컬 원본 데이터를 export_data/734177/에 배치
python src/preprocessing/preprocess.py
python src/preprocessing/build_churn_features.py
python src/preprocessing/validate_features.py
```

**실행 전 기간 설정을 확인해야 합니다.** 전처리 시작일은 `2025-10-08`, Feature 코드의 허용 시작일은 `2025-10-26`입니다. 전처리 결과에 10월 26일 이전 이벤트가 포함되면 Feature 생성의 기간 검증이 실패합니다. 실제 수집 범위를 확인하여 관련 코드의 기간 설정을 일치시키는 작업이 필요합니다. 이번 저장소 교체에서는 기존 Python 기능과 상수를 변경하지 않았습니다.

`validate_features.py`는 일간 데이터 및 Feature의 중복·결측·기간·활동 조건을 검사하고, 최대 1,000개 샘플의 Feature 및 라벨을 일간 데이터로 다시 계산합니다. 원본 이벤트 의미와 시간대 해석은 별도 검증 대상입니다. 검증 코드는 기본 `churn_features.parquet`만 읽으므로 버전이 붙은 결과를 자동 선택하지 않습니다. 샘플 불일치는 FAIL로 출력하지만 비정상 종료 코드를 보장하지 않으므로 출력도 확인해야 합니다.

## 7. 현재 진행 상황과 개선 예정 사항

- 전처리, 일간 활동 생성, 7·14·21·28일 Feature 및 향후 7일 라벨 생성 코드가 작성되어 있습니다.
- 검증 코드가 작성되어 있으며 이번 업로드 준비에서는 Python 구문 검사만 수행했습니다. 전체 데이터 처리 성공이나 검증 PASS를 확인한 것으로 해석하면 안 됩니다.
- 기간 상수 일치, 기준일 선정 정책 개선, 사용자 식별 및 이벤트 분류 검증이 필요합니다.
- 데이터 마지막 날의 수집 완전성, 신규 사용자 관찰 기간, 사용자 및 시간 기준 학습·평가 분리와 누출 방지를 검토할 예정입니다.
- 대규모 이벤트를 메모리에 누적하는 방식의 성능 개선과 의존성 버전 고정이 필요합니다.

## 8. 데이터와 인증 정보 관리

원본·처리 데이터, 압축 파일, `.env`, 인증 키, 가상환경 및 캐시는 `.gitignore`로 제외합니다. 데이터는 로컬에서만 관리하며 저장소에 커밋하지 않습니다.

## 9. 폴더 구조와 담당 범위

```text
hilingual-data/
├── src/
│   ├── preprocessing/                  # 전처리 담당 코드
│   │   ├── preprocess.py               # 이벤트 정제·KST 일간 집계
│   │   ├── build_churn_features.py      # Feature 및 이탈 라벨 생성
│   │   ├── validate_features.py         # Feature·라벨 검증
│   │   ├── inspection/                 # 데이터 탐색·전처리 결과 분석
│   │   │   ├── inspect_events.py
│   │   │   ├── inspect_users.py
│   │   │   ├── inspect_identity.py
│   │   │   ├── inspect_activity.py
│   │   │   ├── inspect_event_categories.py
│   │   │   └── analyze_churn.py
│   │   └── acquisition/                # 로컬 수집 스크립트, 업로드 제외
│   └── modeling/                       # 향후 모델 학습·예측·평가, 현재 구현 없음
├── configs/                            # 향후 설정 파일
├── notebooks/                          # 향후 탐색 노트북
├── tests/                              # 향후 자동 테스트
├── docs/                               # 작업 문서
├── reports/figures/                     # 향후 분석 보고서·시각화
├── models/                             # 향후 학습 모델 산출물
├── export_data/                        # 원본 데이터, 로컬 전용
├── export/                             # 기존 압축 데이터, 로컬 전용
├── zips/                               # 다운로드 압축 데이터, 로컬 전용
├── processed/                          # 기존 전처리 결과, 로컬 전용
├── processed_kst/                      # KST 전처리·Feature 결과, 로컬 전용
├── README.md
├── requirements.txt
└── .gitignore
```

`src/preprocessing/`에서 모델 입력 데이터까지 준비하고, 향후 `src/modeling/`에서 이를 받아 학습·예측·평가합니다. `src/modeling/`은 코드용이고 최상위 `models/`는 학습된 모델 파일 저장용입니다. 빈 폴더는 Git에 추적되지 않으므로 `.gitkeep` 파일로 폴더 구조를 유지합니다.

탐색 스크립트도 최상위 폴더에서 실행합니다. 예: `python src/preprocessing/inspection/inspect_events.py`. `inspect_event_categories.py`는 기존 `processed/clean_events.parquet`를 읽으며, `analyze_churn.py`는 `processed_kst/`를 읽습니다. `inspect_identity.py`에는 사용자 수 상수가 남아 있어 분석 결과를 해석할 때 확인이 필요합니다. 탐색 코드와 전처리 코드의 시간대 처리도 같다고 가정하면 안 됩니다.

`src/preprocessing/acquisition/download_all_amplitude.sh`는 인증 정보가 포함된 기존 로컬 파일이므로 Git 업로드에서 제외합니다. 필요할 때 최상위 폴더에서 `bash src/preprocessing/acquisition/download_all_amplitude.sh`로 실행합니다.

이번 폴더 정리에서는 스크립트 내용과 데이터 위치를 보존했습니다. 구조는 [Cookiecutter Data Science](https://cookiecutter-data-science.drivendata.org/)의 코드·데이터·모델 산출물 분리 방식을 참고해 현재 팀 역할에 맞게 단순화했습니다.
