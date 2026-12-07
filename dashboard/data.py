"""발송 대상 판정 CSV의 입력 검증과 날짜별 조회."""

from pathlib import Path

import pandas as pd


REQUIRED_COLUMNS = {
    "user_id", "reference_date", "churn_prob", "threshold", "send_flag"
}
OPTIONAL_COLUMNS = {"version", "recency_days", "tenure_days"}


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
