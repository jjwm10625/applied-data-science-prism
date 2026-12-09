# Hilingual 관리자 대시보드

선택한 기준일의 이탈 위험 사용자와 7일 미접속 예측 확률, 개인화 이용 패턴을 확인하는 Streamlit 화면입니다.
프로젝트에서 생성한 이탈 예측·개인화 결과를 읽어 운영자용 조회 화면을 제공합니다.

## 전체 프로젝트에서의 실행 흐름

최종 `main`에서는 다음 흐름으로 결과를 생성하고 연결합니다.

1. **전처리**: 원본 행동 로그에서 `processed_kst/churn_features.csv`와
   `processed_kst/notification_features_weekday.csv` 등 모델·개인화 입력 데이터를 생성합니다.
2. **이탈 예측**: 확정 모델로 사용자·기준일별 예측 확률과 위험군 판정 결과를 생성합니다.
3. **개인화 정보 추출**: 판정 대상에 대해 선호 기능·요일·시간 정보를 생성합니다.
4. **결과 활용**: 대시보드는 두 결과를 사용자 ID와 기준일로 연결해 표시하고,
   알람 서버는 팀에서 확정한 입력 형식에 맞춰 결과를 활용합니다.

대시보드를 실행하기 전에 이탈 예측과 개인화 결과 생성이 완료되어 있어야 합니다.
대시보드는 모델 학습이나 개인화 추출을 자체 실행하지 않고 생성된 파일을 읽습니다.
알림 발송은 알람 서버가 담당합니다.

`run.sh`는 전처리까지 실행합니다. 최신 팀 코드의 `final_model/export_notification_targets.py`는
사용자·기준일별 판정 CSV를 생성하며, `src/notification/personalized_notification.py`는
한 날짜의 판정 CSV를 입력받아 개인화 결과를 생성합니다.
현재 전체 단계를 자동으로 실행하는 단일 명령은 없으므로 아래 순서대로 실행합니다.
모델 성능 비교 CSV와 NPZ는 대시보드 입력인 판정 CSV와 구분합니다.

### 팀 코드와 연결할 때의 실행 순서

최신 팀 코드와 대시보드가 같은 작업 공간에 있어야 합니다.
`final_model/`이 아직 없다면 이 README의 모델 명령은 실행할 수 없습니다.
Windows에서는 프로젝트 루트에서 기존 전처리 스크립트를 다음 순서로 실행할 수 있습니다.

```powershell
$steps = 'preprocess', 'build_churn_features', 'build_notification_features', 'add_weekday_hours', 'validate_features', 'validate_behavior_union'
foreach ($step in $steps) {
    .\.venv\Scripts\python.exe -u -X utf8 ".\src\preprocessing\$step.py"
    if ($LASTEXITCODE -ne 0) { throw "전처리 실패: $step" }
}
```

기존 전처리 결과는 같은 이름으로 갱신됩니다. 실행 환경에 전처리 의존성, scikit-learn,
XGBoost가 준비되어 있어야 하며, 원본 데이터는 수정하지 않습니다.
판정 CSV는 다음 명령으로 대시보드 기본 위치에 생성합니다.
출력 폴더는 모델 코드의 고정값이 아니라 이 대시보드에서 사용하는 연결 위치입니다.

```powershell
.\.venv\Scripts\python.exe -u -X utf8 .\final_model\export_notification_targets.py .\processed_kst\churn_features.csv .\processed_kst\notification_targets
```

이 명령은 모델을 학습하고 Validation에서 임계값을 선정한 뒤 전체일자 판정 CSV와
날짜별 대상 CSV를 생성합니다. 기존 평가 결과 파일을 읽기만 하는 명령은 아닙니다.

개인화 코드는 날짜별 `processed_kst/notification_targets/by_date/notification_targets_YYYY-MM-DD.csv`를
입력받고 `src/notification/results/`에 앱용·분석용 CSV를 저장합니다.
현재 팀 코드에는 다음 실행 조건이 있으므로 전체 재실행 전에 연결을 확인해야 합니다.

- 한 번에 한 날짜를 처리하며 전체일자 판정 CSV는 입력할 수 없습니다.
- 개인화 입력 `notification_features_weekday.csv`는 스크립트와 같은 폴더에서 찾습니다.
  전처리 출력은 `processed_kst/`이므로 해당 경로 연결은 별도 정리가 필요합니다.
  대시보드는 이를 해결하기 위해 CSV를 자동 복사하거나 팀 코드를 수정하지 않습니다.
- 대시보드는 생성된 날짜만 연결합니다. 개인화 결과를 만들지 않은 날짜의 위험군은
  목록에 남고 `개인화 없음`으로 표시됩니다.

이 입력 연결과 날짜별 생성이 완료된 뒤 Streamlit을 실행해 검증합니다.
알람 서버의 실행·발송은 대시보드 실행에 포함하지 않습니다.

## 실행

프로젝트 루트의 Windows PowerShell에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\dashboard\app.py
```

의존성을 처음 준비하는 환경에서는 아래 명령을 먼저 실행합니다.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pip install -r .\dashboard\requirements.txt
```

종료는 터미널에서 `Ctrl+C`입니다. Streamlit과 pandas를 사용합니다.

## 데이터 연결

전체 실행에서 생성한 결과를 다음 입력 규격에 맞춰 연결합니다.
아래 경로는 현재 대시보드가 지원하는 프로젝트 내부 기본 위치이며,
최종 출력 위치가 달라지면 환경 변수 또는 화면 설정에서 지정할 수 있습니다.

| 결과 | 대시보드 기본 입력 위치 |
| --- | --- |
| 사용자·기준일별 예측 및 판정 | `processed_kst/notification_targets/notification_targets_daily_all.csv` |
| 날짜별 개인화 결과 CSV 폴더 | `src/notification/results/` |

판정 CSV 경로는 다음 우선순위로 결정합니다.

1. 환경 변수 `HILINGUAL_DECISIONS_CSV`
2. 프로젝트의 `processed_kst/notification_targets/notification_targets_daily_all.csv`

왼쪽 **데이터 연결 설정**에서도 절대 경로나 프로젝트 루트 기준 상대 경로를 지정할 수 있습니다.
CSV를 복사하지 않고 기존 위치에서 읽습니다. 수정 시각 또는 용량이 달라지면 캐시를 갱신합니다.
최종 코드가 생성하는 결과 경로와 이 설정을 맞춥니다. 컬럼 구조가 바뀌면 로더도 확인해야 합니다.
생성 결과가 없을 때 Downloads의 이전 결과를 자동으로 대신 읽지 않습니다.
기존에 전달받은 파일을 확인하려면 화면 설정 또는 환경 변수에 그 경로를 명시합니다.

개인화 결과는 **CSV 폴더 또는 ZIP**에서 읽습니다. 폴더를 지정하면 ZIP을 만들 필요가 없고,
ZIP을 지정하면 압축 해제 없이 읽습니다. 경로 우선순위는 다음과 같습니다.

1. 환경 변수 `HILINGUAL_PROFILES_PATH`
2. 기존 ZIP 설정과의 호환용 환경 변수 `HILINGUAL_PROFILES_ZIP`
3. 프로젝트의 `src/notification/results/`

왼쪽 데이터 연결 설정에서도 개인화 폴더 또는 ZIP 경로를 변경할 수 있습니다.
날짜별 파일명은 `personalized_notification_app_YYYY-MM-DD.csv`이며,
`user_id`, `preferred_hour`, `preferred_weekday`, `preferred_feature` 컬럼을 사용합니다.
폴더의 바로 아래에 있는 앱용 파일만 읽으며 분석용 CSV는 읽지 않습니다.
폴더 내 날짜별 파일의 추가·삭제·수정도 새로고침 시 캐시에 반영됩니다.

전체 파이프라인을 실행할 때는 다운로드 폴더에 의존하지 않도록 프로젝트의 생성 결과 경로를 지정합니다.
원본 데이터와 생성된 CSV·ZIP은 기존 `.gitignore` 정책에 따라 관리하며,
저장소에는 코드와 실행 방법을 기록합니다.

```powershell
$env:HILINGUAL_DECISIONS_CSV = 'processed_kst/notification_targets/notification_targets_daily_all.csv'
$env:HILINGUAL_PROFILES_PATH = 'src/notification/results'
.\.venv\Scripts\python.exe -m streamlit run .\dashboard\app.py
```

필수 컬럼은 `user_id`, `reference_date`, `churn_prob`, `threshold`, `send_flag`입니다.
`recency_days`, `tenure_days`, `version`은 제공되는 경우에 읽습니다.
사용자 ID는 문자열로 보존하며 동일한 `(user_id, reference_date)` 중복은 오류로 표시합니다.
`actual_churn` 등 실제 정답 컬럼은 화면 데이터에 불러오지 않습니다.

개인화 결과를 전체일자 CSV로 통일하는 경우에는 `reference_date` 컬럼이 필요하며,
현재 날짜별 입력 로더도 그 형식에 맞춰 변경해야 합니다. 출력 형식은 관련 담당자와 함께 확정합니다.

## 화면 동작

- 기준일은 CSV에 존재하는 날짜에서 선택하며 최신 날짜를 처음 표시합니다.
- 분석 사용자 수와 발송 대상 수는 선택한 날짜의 고유 사용자 기준입니다.
- 발송 대상은 `send_flag=1`로 결정합니다. 저장된 확률과 임계값으로 다시 판정하지 않습니다.
- 사용자 목록은 예측 확률 내림차순이 기본이며 오름차순, ID 부분 검색과 10명 단위 페이지 이동을 지원합니다.
- 상단은 분석 사용자 수·이탈 위험 사용자 수·위험 사용자 비율을 표시합니다.
- 사용자 행의 정보 보기 버튼을 누르면 이용 패턴 상세 영역을 열 수 있습니다.
- 기준일이나 데이터 파일이 변경되면 상세 화면과 검색 조건을 초기화합니다.
- 최근 활동은 CSV의 `recency_days`를 그대로 `N일 전`으로 표시합니다.

## 개인화 연결과 표시 기준

- 먼저 판정 CSV에서 선택한 기준일의 `send_flag=1` 사용자를 고릅니다.
- 개인화 CSV의 파일명에서 날짜를 읽어 같은 날짜의 결과만 고릅니다.
- 사용자 ID와 날짜를 함께 키로 사용해 왼쪽 결합합니다. 다른 날짜의 프로필은 대신 연결하지 않습니다.
- `validate="one_to_one"`으로 결합 관계를 검사하고 중복된 사용자·날짜는 오류로 처리합니다.
- 결합하지 못한 사용자를 삭제하지 않으며 `개인화 없음`으로 표시합니다.
- 시간은 KST 시간 단위로, 요일과 기능은 한글로 표시합니다. 시간·요일·기능의 `Unknown`과 빈 값은 `확인 불가`로 표시합니다.
- 앱 연동용 CSV에는 실제 프로필 기준일이 없습니다. 검증 요약표가 당일 사용을 확인하는 날짜만
  프로필 기준일로 표시하고, 나머지는 파일 기준일로 표시합니다.
- 목록은 선호 기능·요일·시간을 요약하고, 행 아래 상세는 프로필 날짜와 판정 기준을 함께 보여줍니다.
- 활동 비중·집계 활동 수는 앱 연동용 파일에 없으므로 추후 분석용 CSV가 필요합니다.
- 데이터 안내 메뉴에서 날짜, 사용자 수, 임계값과 개인화 연결 건수를 확인할 수 있습니다.
- 일괄 발송·대상 체크박스·CSV 내보내기·모델 성능 화면은 포함하지 않습니다.

## 결과 갱신 시 검증

결과를 재생성하거나 모델·개인화 코드를 갱신하면 다음 항목을 확인합니다.

- 판정 CSV에 필수 컬럼이 있고 확률·임계값은 0~1, `send_flag`는 0 또는 1인지 확인합니다.
- 두 결과에 동일한 사용자·기준일이 중복되지 않는지 확인합니다.
- 위험군의 날짜·ID와 개인화 결과의 날짜·ID를 비교해 연결 누락과 추가 사용자를 확인합니다.
- 개인화 누락은 위험군 행을 삭제하지 않고 화면에 `개인화 없음`으로 표시합니다.
- `batch_validation_summary.csv`를 포함한다면 실제 날짜별 파일과 함께 갱신합니다.
  검증표에서 실제 프로필 기준일을 확인할 수 없으면 파일 기준일로 표시합니다.
- 화면의 기준일 변경·검색·상세 열기 및 데이터 안내가 생성된 결과와 일치하는지 확인합니다.
- 사용자 수, 날짜 범위, 임계값은 읽어 온 데이터에서 계산하며 특정 실행의 수치를 고정하지 않습니다.
