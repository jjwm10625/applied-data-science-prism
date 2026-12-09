"""발송 대상 판정 CSV의 입력 검증과 날짜별 조회."""

from pathlib import Path
from io import BytesIO
import re
import zipfile

import pandas as pd


REQUIRED_COLUMNS = {
    "user_id", "reference_date", "churn_prob", "threshold", "send_flag"
}
OPTIONAL_COLUMNS = {"version", "recency_days", "tenure_days"}
PROFILE_COLUMNS = ["preferred_hour", "preferred_weekday", "preferred_feature"]
PROFILE_FILE_PATTERN = re.compile(r"personalized_notification_app_(\d{4}-\d{2}-\d{2})\.csv")
WEEKDAYS = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}


def profile_fingerprint(path: Path) -> tuple:
    """폴더 안의 CSV 추가·삭제·수정도 캐시 갱신에 반영한다."""
    if path.is_dir():
        files = sorted(
            item for item in path.iterdir()
            if item.is_file() and (
                PROFILE_FILE_PATTERN.fullmatch(item.name)
                or item.name == "batch_validation_summary.csv"
            )
        )
        return tuple((item.name, item.stat().st_mtime_ns, item.stat().st_size) for item in files)
    if path.suffix.lower() != ".zip":
        raise ValueError("개인화 CSV 폴더 또는 ZIP 파일을 지정해 주세요.")
    stat = path.stat()
    return ((path.name, stat.st_mtime_ns, stat.st_size),)


def load_profiles(path: Path) -> pd.DataFrame:
    """날짜별 앱 연동용 CSV를 폴더 또는 ZIP에서 읽는다."""
    frames = []
    summary = None

    def add_file(name, source):
        nonlocal summary
        if name == "batch_validation_summary.csv":
            if summary is not None:
                raise ValueError("개인화 검증 요약표가 중복되어 있습니다.")
            summary = pd.read_csv(source, encoding="utf-8-sig")
            return
        match = PROFILE_FILE_PATTERN.fullmatch(name)
        if not match:
            return
        frame = pd.read_csv(source, encoding="utf-8-sig", dtype="string")
        if not {"user_id", *PROFILE_COLUMNS}.issubset(frame.columns):
            raise ValueError(f"{name}의 개인화 필수 컬럼을 확인해 주세요.")
        frame = frame[["user_id", *PROFILE_COLUMNS]].copy()
        frame["user_id"] = frame["user_id"].str.strip()
        if frame["user_id"].isna().any() or frame["user_id"].eq("").any():
            raise ValueError(f"{name}에 비어 있는 사용자 ID가 있습니다.")
        frame["reference_date"] = pd.to_datetime(match[1], format="%Y-%m-%d")
        for column in PROFILE_COLUMNS:
            frame[column] = frame[column].str.strip().replace({"": pd.NA, "Unknown": pd.NA})
        hours = pd.to_numeric(frame["preferred_hour"], errors="coerce")
        invalid_hour = frame["preferred_hour"].notna() & (
            hours.isna() | ~hours.between(0, 23) | hours.mod(1).ne(0)
        )
        if invalid_hour.any():
            raise ValueError(f"{name}의 선호 시간은 0~23의 정수여야 합니다.")
        if (frame["preferred_weekday"].notna() & ~frame["preferred_weekday"].isin(WEEKDAYS)).any():
            raise ValueError(f"{name}의 요일 표기를 확인해 주세요.")
        frame["preferred_hour"] = hours.astype("Int64")
        frames.append(frame)

    if path.is_dir():
        for item in sorted(path.iterdir()):
            if item.is_file() and (
                PROFILE_FILE_PATTERN.fullmatch(item.name)
                or item.name == "batch_validation_summary.csv"
            ):
                add_file(item.name, item)
    else:
        if path.suffix.lower() != ".zip":
            raise ValueError("개인화 CSV 폴더 또는 ZIP 파일을 지정해 주세요.")
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                name = Path(member.filename).name
                if PROFILE_FILE_PATTERN.fullmatch(name) or name == "batch_validation_summary.csv":
                    add_file(name, BytesIO(archive.read(member)))
    if not frames:
        raise ValueError("날짜별 personalized_notification_app_YYYY-MM-DD.csv 파일이 없습니다.")
    profiles = pd.concat(frames, ignore_index=True)
    if profiles.empty:
        raise ValueError("개인화 CSV에 사용자 데이터가 없습니다.")
    if profiles.duplicated(["user_id", "reference_date"]).any():
        raise ValueError("개인화 데이터에 동일한 사용자·파일 기준일이 중복되어 있습니다.")

    # 앱 연동용 CSV만으로는 실제 프로필 기준일을 확정할 수 없다.
    profiles["profile_reference_date"] = pd.NaT
    summary_columns = {"reference_date", "generated_rows", "exact_date_profile", "previous_date_profile", "no_profile", "duplicate_user_id"}
    if summary is not None and summary_columns.issubset(summary.columns):
        summary["reference_date"] = pd.to_datetime(summary["reference_date"], errors="coerce")
        if summary["reference_date"].isna().any() or summary["reference_date"].duplicated().any():
            raise ValueError("개인화 검증표의 기준일이 올바르지 않거나 중복되어 있습니다.")
        counts = profiles.groupby("reference_date").size()
        for column in summary_columns - {"reference_date"}:
            summary[column] = pd.to_numeric(summary[column], errors="coerce")
        exact = summary.loc[
            summary["generated_rows"].eq(summary["reference_date"].map(counts))
            & summary["exact_date_profile"].eq(summary["generated_rows"])
            & summary["previous_date_profile"].eq(0)
            & summary["no_profile"].eq(0)
            & summary["duplicate_user_id"].eq(0), "reference_date"
        ]
        matched = profiles["reference_date"].isin(exact)
        profiles.loc[matched, "profile_reference_date"] = profiles.loc[matched, "reference_date"]
    return profiles


def load_decisions(path: Path) -> pd.DataFrame:
    """ID를 문자열로 보존하고 정답 라벨 등 화면에 불필요한 열은 읽지 않는다."""
    if path.suffix.lower() != ".csv":
        raise ValueError("발송 대상 판정 CSV 파일을 지정해 주세요.")
    header = pd.read_csv(path, encoding="utf-8-sig", nrows=0)
    missing = REQUIRED_COLUMNS - set(header.columns)
    if missing:
        raise ValueError(f"필수 컬럼이 없습니다: {', '.join(sorted(missing))}")
    data = pd.read_csv(
        path, encoding="utf-8-sig", dtype={"user_id": "string"},
        usecols=lambda column: column in REQUIRED_COLUMNS | OPTIONAL_COLUMNS,
    )
    if data.empty:
        raise ValueError("CSV에 사용자 데이터가 없습니다.")
    data["user_id"] = data["user_id"].str.strip()
    if data["user_id"].isna().any() or data["user_id"].eq("").any():
        raise ValueError("사용자 ID가 비어 있는 행이 있습니다.")
    data["reference_date"] = pd.to_datetime(
        data["reference_date"], format="%Y-%m-%d", errors="coerce"
    )
    if data["reference_date"].isna().any():
        raise ValueError("기준일은 YYYY-MM-DD 형식이어야 합니다.")
    if data.duplicated(["user_id", "reference_date"]).any():
        raise ValueError("동일한 사용자·기준일이 중복되어 있습니다. 모델 버전과 중복 행을 확인해 주세요.")
    for column in ("churn_prob", "threshold"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
        if not data[column].between(0, 1).all():
            raise ValueError(f"{column} 값은 결측 없이 0~1 범위여야 합니다.")
    data["send_flag"] = pd.to_numeric(data["send_flag"], errors="coerce")
    if not data["send_flag"].isin([0, 1]).all():
        raise ValueError("send_flag 값은 0 또는 1이어야 합니다.")
    data["send_flag"] = data["send_flag"].astype(int)
    for column in ("recency_days", "tenure_days"):
        if column in data:
            data[column] = pd.to_numeric(data[column], errors="coerce")
            invalid = data[column].notna() & (
                data[column].lt(0) | data[column].eq(float("inf"))
            )
            if invalid.any():
                raise ValueError(f"{column}에 유효하지 않은 경과일이 있습니다.")
    return data


def filter_targets(
    data: pd.DataFrame, reference_date: pd.Timestamp, query: str = ""
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """해당 날짜의 전체 사용자와 검색된 발송 대상을 반환한다."""
    day_data = data.loc[data["reference_date"].eq(reference_date)]
    targets = day_data.loc[day_data["send_flag"].eq(1)]
    if query.strip():
        targets = targets.loc[
            targets["user_id"].str.contains(query.strip(), regex=False)
        ]
    targets = targets.sort_values(
        ["churn_prob", "user_id"], ascending=[False, True], kind="stable"
    )
    return day_data, targets
