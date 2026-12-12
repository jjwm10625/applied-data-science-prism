# Hilingual 관리자 대시보드

기준일별 이탈 위험 사용자와 향후 7일 미접속 예측 확률, 선호 기능·주요 이용 요일·시간을 확인하는 Streamlit 관리자 화면입니다.
모델·개인화 코드의 생성 결과를 조회하며, 실제 알림 발송은 별도 서버가 담당합니다.

## 설치 및 실행

명령은 **프로젝트 루트의 Windows PowerShell**에서 실행합니다. Python 3.11 환경에서 실행을 확인했습니다.
대시보드를 열기 전에 아래의 판정·개인화 결과를 준비합니다. 새로 clone한 저장소에는 생성 결과와 가상환경이 자동으로 복원되지 않습니다.

### 1. 가상환경 준비

프로젝트별 라이브러리 관리를 위해 **가상환경 사용을 권장**합니다. 필수는 아니지만 아래 명령은 `.venv` 기준입니다.
가상환경이 없을 때만 생성합니다.

```powershell
python -m venv .venv
```

### 2. 대시보드 라이브러리 설치

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pip install -r .\dashboard\requirements.txt
```

Streamlit과 pandas가 설치됩니다. `-X utf8`은 Windows에서 한글이 포함된 의존성 파일을 읽을 때 발생할 수 있는 인코딩 오류를 방지합니다.

### 3. 실행 및 접속

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\dashboard\app.py
```

`.venv` 안의 Python을 직접 지정하므로 가상환경을 별도로 활성화할 필요는 없습니다.

- **접속:** 브라우저가 열리지 않으면 터미널의 Local URL을 엽니다. 기본 주소는 `http://localhost:8501`입니다.
- **종료:** 실행 중인 터미널에서 `Ctrl+C`를 누릅니다.
- **기본 경로 사용:** 결과가 아래 위치에 있으면 환경 변수나 별도 경로 입력은 필요하지 않습니다.
- **공유:** `localhost`는 현재 PC의 주소이므로 이 주소만 전달해서 팀원이 접속할 수는 없습니다.

## 대시보드에 연결하는 데이터

| 구분 | 기본 경로 | 내용 |
| --- | --- | --- |
| 이탈 예측 모델 결과 | `processed_kst/notification_targets/notification_targets_daily_all.csv` | 사용자·기준일별 예측 확률, 임계값, 위험군 판정 |
| 개인화 코드 결과 | `src/notification/results/` | 날짜별 사용자 선호 기능·요일·시간 |

- 판정 CSV는 `send_flag=0`과 `send_flag=1`이 모두 있는 **전체일자 파일**을 사용합니다. 날짜별 위험군 전용 파일만 넣으면 전체 분석 사용자 집계를 확인할 수 없습니다.
- 개인화 폴더에서는 바로 아래의 `personalized_notification_app_YYYY-MM-DD.csv`를 읽습니다. 분석용 CSV는 읽지 않습니다.
- 학습용 `churn_features.csv`나 모델 성능 비교 CSV·NPZ는 대시보드 판정 입력이 아닙니다.
- Downloads의 이전 파일을 자동으로 대신 읽지 않습니다.

### 개인화 코드의 입력과 결과 구분

`notification_features_weekday.csv`는 **전처리 결과이자 개인화 코드의 입력**입니다.
기존 개인화 코드는 해당 코드의 README 안내대로 이 파일을 스크립트와 같은 `src/notification/` 폴더에 배치해 실행하는 방식입니다.
대시보드는 이 피처 CSV를 직접 읽지 않고, 개인화 코드가 `src/notification/results/`에 생성한 날짜별 결과를 읽습니다.
개인화 코드 버전별 실행 방법은 해당 코드의 안내를 따릅니다.

### 선택: 결과를 다른 위치에 보관한 경우

왼쪽 **데이터 연결 설정**에서 판정 CSV와 개인화 폴더 또는 ZIP 경로를 지정합니다.
상대 경로는 프로젝트 루트 기준입니다. 기본 경로를 사용한다면 이 설정은 필요 없습니다.
ZIP에는 날짜별 앱용 CSV가 있어야 하며, 압축 해제 없이 읽으므로 별도 복사·압축 해제 작업은 필요하지 않습니다.

<details>
<summary>환경 변수로 경로 지정하기</summary>

다른 위치의 결과를 자동으로 연결하고 싶은 경우에만 사용합니다. 아래 예시를 실제 경로에 맞게 바꿉니다.

```powershell
$env:HILINGUAL_DECISIONS_CSV = '다른폴더/notification_targets_daily_all.csv'
$env:HILINGUAL_PROFILES_PATH = '다른폴더/개인화결과'
.\.venv\Scripts\python.exe -m streamlit run .\dashboard\app.py
```

- 판정 경로: `HILINGUAL_DECISIONS_CSV` → 기본 CSV
- 개인화 경로: `HILINGUAL_PROFILES_PATH` → 기존 호환용 `HILINGUAL_PROFILES_ZIP` → 기본 폴더

이미 설정한 환경 변수는 기본 경로보다 우선합니다.

</details>

<details>
<summary>입력 컬럼 및 검증 규칙</summary>

| 구분 | 컬럼 |
| --- | --- |
| 판정 CSV 필수 | `user_id`, `reference_date`, `churn_prob`, `threshold`, `send_flag` |
| 판정 CSV 선택 | `recency_days`, `tenure_days`, `version` |
| 앱용 개인화 CSV | `user_id`, `preferred_hour`, `preferred_weekday`, `preferred_feature` |

사용자 ID는 문자열로 보존합니다. 판정 기준일은 `YYYY-MM-DD`, 확률·임계값은 0~1, `send_flag`는 0 또는 1이어야 합니다.
동일한 사용자·기준일 중복은 오류로 처리하고, `actual_churn` 등 실제 정답 컬럼은 화면 데이터에 불러오지 않습니다.
개인화 시간은 0~23의 정수 또는 미확인 값이며, 요일은 `Mon`~`Sun` 또는 미확인 값입니다.
개인화 결과를 날짜별 파일 대신 전체일자 CSV로 바꾸면 날짜 컬럼과 입력 로더도 함께 조정해야 합니다.

</details>

## 화면 이용 방법

1. **기준일 선택:** 데이터에 있는 날짜를 선택합니다. 처음에는 최신 날짜가 표시됩니다.
2. **지표 확인:** 해당 날짜의 분석 사용자 수, 이탈 위험 사용자 수, 위험 사용자 비율을 확인합니다.
3. **사용자 조회:** 사용자 ID 부분 검색, 예측 확률 내림차순·오름차순 정렬, 10명 단위 페이지 이동을 사용합니다.
4. **정보 보기:** 사용자 행 아래에서 이용 패턴과 연결 기준을 확인합니다. 다른 사용자를 열면 기존 상세가 접힙니다.
5. **데이터 안내:** 날짜 범위, 전체 관측 행·고유 사용자 수, 임계값, 개인화 연결·미연결 건수를 확인합니다.

검색은 위험 사용자 목록에만 적용되고 상단 지표는 해당 날짜 전체 기준을 유지합니다.
날짜·검색·정렬 조건이 바뀌면 첫 페이지로 이동하고 열려 있던 상세정보를 접습니다.

## 데이터를 읽는 기준

| 항목 | 해석 |
| --- | --- |
| 이탈 위험 사용자 | 선택한 날짜의 `send_flag=1` 사용자 |
| 위험 사용자 비율 | 이탈 위험 사용자 수 ÷ 해당 날짜의 분석 사용자 수 |
| 7일 미접속 예측 확률 | 기준일 이후 7일간 미접속할 위험의 모델 추정값. 실제 이탈 확정 여부와 구분 |
| 최근 활동 `N일 전` | 오늘이 아닌 선택한 기준일 기준 |
| 관측 행·고유 사용자 | 같은 사용자가 여러 날짜에 등장할 수 있으므로 구분 |

저장 확률이 반올림될 수 있어 화면에서 임계값을 다시 적용하지 않고 CSV의 판정 결과를 사용합니다.
임계값·사용자 수·날짜는 입력에서 읽거나 계산하며 특정 실행의 수치로 고정하지 않습니다.

### 개인화 연결과 누락 처리

- **사용자 ID + 개인화 파일명 날짜**가 모두 일치할 때 일대일 왼쪽 결합합니다.
- 다른 날짜의 개인화 파일을 대신 연결하지 않습니다.
- **개인화 없음:** 결과 행이 연결되지 않은 경우입니다. 사용자는 위험군 목록에 유지됩니다.
- **확인 불가:** 결과 행은 있지만 값이 비어 있거나 `Unknown`인 경우입니다.
- 기능과 요일은 한글로, 시간은 KST로 표시합니다. 대시보드가 실제 발송 일정을 설정하는 것은 아닙니다.

<details>
<summary>파일 기준일과 실제 프로필 기준일</summary>

앱용 CSV에는 실제 프로필 기준일·활동 비중·집계 활동 수가 없습니다.
함께 제공된 `batch_validation_summary.csv`에서 당일 프로필 사용이 확인될 때만 실제 프로필 기준일을 표시합니다.
검증표가 없거나 당일 사용을 확인할 수 없으면 파일 기준일을 표시하고 실제 프로필 기준일은 추정하지 않습니다.
개인화 생성 단계의 과거 프로필 사용 여부와 상세 근거는 분석용 CSV의 `profile_reference_date`, `status` 등에서 확인합니다.

</details>

## 결과 준비 및 갱신

전체 흐름은 **전처리 → 이탈 예측·위험군 판정 → 개인화 결과 생성 → 대시보드 조회**입니다.
전처리·모델 실행 방법은 [프로젝트 안내](../README.md), [최종 모델 안내](../final_model/README.md)를 참고합니다.

<details>
<summary>처음부터 결과를 생성할 때의 라이브러리와 판정 CSV 생성 명령</summary>

대시보드 설치 파일에는 Streamlit·pandas 의존성이 들어 있습니다.
전처리에는 루트 `requirements.txt`, 최종 판정에는 scikit-learn·XGBoost가 추가로 필요합니다.
처음 전체 환경을 준비할 때는 함께 설치할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pip install -r .\requirements.txt -r .\dashboard\requirements.txt scikit-learn xgboost
```

네 모델 비교·EDA까지 실행한다면 관련 안내에 따라 CatBoost·Matplotlib·SciPy도 준비합니다.
패키지를 추가 설치하면 버전이 바뀔 수 있으므로 재현 결과를 비교할 때는 실행 시점의 버전을 함께 기록합니다.
전처리 완료 후 다음 명령으로 대시보드 기본 위치에 판정 결과를 생성합니다.

```powershell
.\.venv\Scripts\python.exe -u -X utf8 .\final_model\export_notification_targets.py .\processed_kst\churn_features.csv .\processed_kst\notification_targets
```

이 명령은 XGBoost 28일 버전의 Seed 0~4를 학습하고, Validation 평균 확률에서 Youden 임계값을 선정합니다.
전체일자 판정 CSV와 `by_date/`의 날짜별 위험군 CSV를 생성합니다.
입력·출력 경로는 명령 인자로 지정한 값이며 모델 코드가 특정 폴더로 고정한 것은 아닙니다.
개인화 실행 방식은 담당 코드의 안내를 따르고, 생성된 날짜별 앱용 CSV를 위 기본 폴더에 연결합니다.

</details>

결과를 다시 생성한 뒤 페이지를 새로고침합니다.
CSV·ZIP의 수정 시각과 용량, 개인화 폴더의 날짜별 파일 추가·삭제·수정을 확인해 캐시를 갱신합니다.

### 갱신 후 확인

- 사용자·기준일 중복 및 개인화 연결·미연결 건수를 확인합니다.
- 화면의 날짜·사용자 수·임계값이 생성 결과와 일치하는지 확인합니다.
- 날짜 변경·검색·정렬·상세 조회가 동작하는지 확인합니다.
- 생성 CSV·ZIP·NPZ·가상환경은 문서 커밋에 포함하지 않습니다.

| 문제 | 확인할 내용 |
| --- | --- |
| `No module named streamlit` | 실행에 사용하는 동일한 `.venv`에 대시보드 라이브러리 설치 |
| 판정 CSV를 찾지 못함 | 판정 결과 생성 여부와 전체일자 CSV 경로 |
| 개인화 없음·연결 경고 | 결과 폴더, 파일명 날짜, 해당 사용자 ID |
| 이전 결과가 표시됨 | 연결 경로·환경 변수·실제 파일 갱신 여부 및 새로고침 |
