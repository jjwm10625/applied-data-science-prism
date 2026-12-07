from pathlib import Path
import pandas as pd

# ============================================================
# 1. 기본 설정
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "results"
INACTIVITY_DAYS = 28
UNKNOWN_FEATURE_LABEL = "Unknown"

# 아래 이름 중 하나가 프로그램과 같은 폴더에 있으면 자동으로 사용한다.
FEATURE_FILE_CANDIDATES = [
    "notification_features_weekday.csv",
    "notification_features_weekday (3)(1).csv",
]

TARGET_REQUIRED_COLUMNS = ["user_id", "reference_date", "send_flag"]
FEATURE_REQUIRED_COLUMNS = [
    "user_id",
    "reference_date",
    "preferred_hour",
    "preferred_weekday",
    "preferred_feature",
]

# 개발용 파일에 개인화 데이터와 함께 보존할 추가 정보
ANALYSIS_EXTRA_COLUMNS = [
    "hour_activity_count",
    "weekday_activity_count",
    "feature_activity_count",
    "event_count_28d",
    "preferred_hour_share",
    "preferred_weekday_share",
    "preferred_feature_share",
]

WEEKDAY_NAMES = {
    0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu",
    4: "Fri", 5: "Sat", 6: "Sun",
}


# ============================================================
# 2. 공통 함수
# ============================================================

def clean_path(value):
    """콘솔에 입력하거나 드래그한 경로의 따옴표를 제거한다."""
    return value.strip().strip('"').strip("'")


def find_feature_file():
    for filename in FEATURE_FILE_CANDIDATES:
        path = BASE_DIR / filename
        if path.exists():
            return path

    raise FileNotFoundError(
        "개인화 정보 CSV를 찾을 수 없습니다.\n"
        "personalized_notification_auto.py와 같은 폴더에 다음 파일 중 하나를 넣어 주세요.\n"
        + "\n".join(FEATURE_FILE_CANDIDATES)
    )


def normalize_weekday(value):
    if pd.isna(value):
        return "Unknown"

    text = str(value).strip()
    if text in WEEKDAY_NAMES.values():
        return text

    try:
        weekday_number = int(float(text))
        return WEEKDAY_NAMES.get(weekday_number, "Unknown")
    except (ValueError, TypeError):
        return text if text else "Unknown"


def normalize_feature(value):
    if pd.isna(value) or str(value).strip() == "":
        return UNKNOWN_FEATURE_LABEL
    return str(value).strip()


def get_profile_period_start(user_history, selected_date):
    """선택된 기준일까지의 기록에서 28일 초과 공백 이후 시작일을 찾는다."""
    dates = (
        user_history.loc[
            user_history["reference_date"] <= selected_date,
            "reference_date",
        ]
        .dropna()
        .drop_duplicates()
        .sort_values()
        .tolist()
    )

    if not dates:
        return None

    period_start = dates[0]
    for previous_date, current_date in zip(dates, dates[1:]):
        if (current_date - previous_date).days > INACTIVITY_DAYS:
            period_start = current_date
    return period_start


# ============================================================
# 3. 입력 파일 검증
# ============================================================

def load_target_file():
    print("\n발송 대상 판정 CSV 경로를 입력하세요.")
    print("예: notification_targets_2026-10-19.csv")
    target_input = clean_path(input("파일 경로: "))

    if not target_input:
        raise ValueError("발송 대상 CSV 경로를 입력해 주세요.")

    target_path = Path(target_input)
    if not target_path.is_absolute():
        target_path = BASE_DIR / target_path
    if not target_path.exists():
        raise FileNotFoundError(f"발송 대상 CSV를 찾을 수 없습니다: {target_path}")

    target_df = pd.read_csv(target_path, dtype={"user_id": str})
    missing = [c for c in TARGET_REQUIRED_COLUMNS if c not in target_df.columns]
    if missing:
        raise ValueError("발송 대상 CSV에 필수 컬럼이 없습니다: " + ", ".join(missing))

    target_df["user_id"] = target_df["user_id"].astype(str).str.strip()
    target_df["reference_date"] = pd.to_datetime(
        target_df["reference_date"], errors="coerce"
    ).dt.normalize()
    if target_df["reference_date"].isna().any():
        raise ValueError("발송 대상 CSV에 날짜 형식이 잘못되었거나 비어 있는 행이 있습니다.")
    if (target_df["user_id"] == "").any() or target_df["user_id"].isna().any():
        raise ValueError("발송 대상 CSV에 비어 있는 user_id가 있습니다.")

    dates = target_df["reference_date"].drop_duplicates()
    if len(dates) != 1:
        raise ValueError(
            "하나의 날짜만 포함된 CSV를 입력해야 합니다. "
            f"현재 파일에는 {len(dates)}개의 기준 날짜가 있습니다."
        )
    target_date = dates.iloc[0]

    flags = pd.to_numeric(target_df["send_flag"], errors="coerce")
    if flags.isna().any() or not flags.isin([0, 1]).all():
        raise ValueError("send_flag에는 0 또는 1만 입력되어야 합니다.")

    excluded_count = int((flags == 0).sum())
    target_df = target_df.loc[flags == 1].copy()
    if target_df.empty:
        raise ValueError("입력한 날짜에 send_flag=1인 발송 대상자가 없습니다.")

    if target_df["user_id"].duplicated().any():
        duplicate_ids = target_df.loc[
            target_df["user_id"].duplicated(keep=False), "user_id"
        ].unique()
        preview = ", ".join(duplicate_ids[:10])
        raise ValueError(
            "발송 대상 CSV에 중복 user_id가 있습니다. 중복을 확인해 주세요. "
            f"예: {preview}"
        )

    return target_path, target_df, target_date, excluded_count


def load_feature_data(feature_path, user_ids, target_date):
    print("\n개인화 정보 CSV를 불러오는 중...")
    data = pd.read_csv(feature_path, dtype={"user_id": str})

    missing = [c for c in FEATURE_REQUIRED_COLUMNS if c not in data.columns]
    if missing:
        raise ValueError("개인화 정보 CSV에 필수 컬럼이 없습니다: " + ", ".join(missing))

    data["user_id"] = data["user_id"].astype(str).str.strip()
    data["reference_date"] = pd.to_datetime(
        data["reference_date"], errors="coerce"
    ).dt.normalize()
    data = data.dropna(subset=["reference_date"])

    # 사용자-기준일 조합은 하나여야 개인화 프로필 선택이 모호하지 않다.
    relevant = data[
        data["user_id"].isin(user_ids)
        & (data["reference_date"] <= target_date)
    ].copy()

    duplicated = relevant.duplicated(["user_id", "reference_date"], keep=False)
    if duplicated.any():
        raise ValueError(
            "개인화 정보 CSV에 동일한 user_id-reference_date 조합이 중복되어 있습니다. "
            "원본 데이터를 확인해 주세요."
        )

    return {
        user_id: group.sort_values("reference_date").copy()
        for user_id, group in relevant.groupby("user_id", sort=False)
    }


# ============================================================
# 4. 사용자별 개인화 프로필 추출
# ============================================================

def make_user_result(user_id, user_history, target_date):
    if user_history is None or user_history.empty:
        result = {
            "user_id": user_id,
            "profile_reference_date": None,
            "profile_period_start": None,
            "preferred_hour": None,
            "preferred_weekday": UNKNOWN_FEATURE_LABEL,
            "preferred_feature": UNKNOWN_FEATURE_LABEL,
            "status": "입력 날짜 이전 기록 없음",
        }
        for column in ANALYSIS_EXTRA_COLUMNS:
            result[column] = None
        return result

    latest_row = user_history.iloc[-1]
    selected_date = latest_row["reference_date"]
    period_start = get_profile_period_start(user_history, selected_date)

    status = (
        "정확한 기준일 사용"
        if selected_date == target_date
        else "이전의 가장 최근 기준일 사용"
    )

    hour_value = latest_row["preferred_hour"]
    if pd.isna(hour_value) or str(hour_value).strip() == "":
        hour_value = UNKNOWN_FEATURE_LABEL

    result = {
        "user_id": user_id,
        "profile_reference_date": selected_date.strftime("%Y-%m-%d"),
        "profile_period_start": (
            period_start.strftime("%Y-%m-%d") if period_start is not None else None
        ),
        "preferred_hour": hour_value,
        "preferred_weekday": normalize_weekday(latest_row["preferred_weekday"]),
        "preferred_feature": normalize_feature(latest_row["preferred_feature"]),
        "status": status,
    }

    for column in ANALYSIS_EXTRA_COLUMNS:
        result[column] = latest_row[column] if column in user_history.columns else None

    return result


# ============================================================
# 5. 프로그램 실행
# ============================================================

def main():
    print("=" * 65)
    print("개인화 알림 자동 생성 프로그램")
    print("=" * 65)

    target_path, target_df, target_date, excluded_count = load_target_file()
    feature_path = find_feature_file()

    user_ids = target_df["user_id"].tolist()
    user_history_map = load_feature_data(feature_path, set(user_ids), target_date)

    profile_rows = [
        make_user_result(user_id, user_history_map.get(user_id), target_date)
        for user_id in user_ids
    ]
    profile_df = pd.DataFrame(profile_rows)

    # 개발용: 발송 판정 원본 컬럼을 보존하고 개인화 정보를 오른쪽에 결합한다.
    analysis_df = target_df.reset_index(drop=True).merge(
        profile_df,
        on="user_id",
        how="left",
        validate="one_to_one",
    )

    # 앱용: 기존 앱 연동 규격의 네 컬럼만 출력한다.
    app_df = profile_df[
        ["user_id", "preferred_hour", "preferred_weekday", "preferred_feature"]
    ].copy()

    date_text = target_date.strftime("%Y-%m-%d")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    app_file = OUTPUT_DIR / f"personalized_notification_app_{date_text}.csv"
    analysis_file = OUTPUT_DIR / f"personalized_notification_analysis_{date_text}.csv"

    app_df.to_csv(app_file, index=False, encoding="utf-8-sig")
    analysis_df.to_csv(analysis_file, index=False, encoding="utf-8-sig")

    no_history_count = int((profile_df["status"] == "입력 날짜 이전 기록 없음").sum())
    exact_count = int((profile_df["status"] == "정확한 기준일 사용").sum())
    previous_count = int((profile_df["status"] == "이전의 가장 최근 기준일 사용").sum())

    print("\n" + "=" * 65)
    print("개인화 알림 CSV 생성 완료")
    print("=" * 65)
    print(f"입력 발송 대상 파일: {target_path.name}")
    print(f"개인화 정보 파일: {feature_path.name}")
    print(f"기준 날짜: {date_text}")
    print(f"발송 대상자 수 (send_flag=1): {len(target_df):,}명")
    print(f"발송 제외 행 (send_flag=0): {excluded_count:,}명")
    print(f"정확한 기준일 프로필: {exact_count:,}명")
    print(f"이전 기준일 프로필: {previous_count:,}명")
    print(f"개인화 기록 없음: {no_history_count:,}명")
    print("\n[생성 파일]")
    print(f"앱용 CSV: {app_file}")
    print(f"개발용 CSV: {analysis_file}")
    print("\n※ 동일 날짜로 다시 실행하면 기존 결과 파일을 덮어씁니다.")


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as error:
        print(f"\n파일 오류: {error}")
    except ValueError as error:
        print(f"\n입력 또는 데이터 오류: {error}")
    except Exception as error:
        print(f"\n예상하지 못한 오류가 발생했습니다: {error}")
