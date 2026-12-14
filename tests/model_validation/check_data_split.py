"""최종 모델과 동일한 시간순 분할에서 행·사용자·기준일 중복을 검사합니다."""

import argparse
from itertools import combinations
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from final_model import common


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path,
                        default=ROOT / "processed_kst" / "churn_features.csv")
    args = parser.parse_args()
    df = pd.read_csv(args.csv, usecols=["user_id", "reference_date"],
                     dtype={"user_id": "string"})
    df["reference_date"] = pd.to_datetime(df["reference_date"], errors="raise")
    if df.empty or df.isna().any().any() or df["user_id"].str.strip().eq("").any():
        raise ValueError("입력 CSV가 비어 있거나 사용자 ID·기준일이 누락되었습니다.")
    if not df["reference_date"].eq(df["reference_date"].dt.normalize()).all():
        raise ValueError("기준일은 시각이 없는 날짜여야 합니다.")

    splits = {name: df.loc[df.reference_date.between(start, end)]
              for name, (start, end) in common.SPLIT.items()}
    failures = []
    print("=== 데이터 분할 검사 ===")
    print(f"입력: {args.csv.resolve()}")
    for name, part in splits.items():
        print(f"{name}: {len(part):,}행 / {part.user_id.nunique():,}명")
        if part.empty:
            failures.append(f"{name}: 데이터 없음")
        else:
            print(f"  기간: {part.reference_date.min().date()} ~ "
                  f"{part.reference_date.max().date()}")
        duplicate_count = int(part.duplicated(["user_id", "reference_date"]).sum())
        print(f"  내부 사용자·기준일 중복: {duplicate_count:,}건")
        if duplicate_count:
            failures.append(f"{name}: 사용자·기준일 중복 {duplicate_count}건")

    for a, b in combinations(splits, 2):
        left, right = splits[a], splits[b]
        indices = len(left.index.intersection(right.index))
        users = len(set(left.user_id) & set(right.user_id))
        keys_left = set(zip(left.user_id, left.reference_date))
        keys_right = set(zip(right.user_id, right.reference_date))
        keys = len(keys_left & keys_right)
        print(f"{a} / {b}: 행 인덱스 중복 {indices:,}, "
              f"공유 사용자 {users:,}, 사용자·기준일 중복 {keys:,}")
        if indices or keys:
            failures.append(f"{a}/{b}: 중복 행 또는 사용자·기준일 존재")
        if pd.Timestamp(common.SPLIT[a][1]) >= pd.Timestamp(common.SPLIT[b][0]):
            failures.append(f"{a}/{b}: 설정된 시간 구간이 겹치거나 순서가 잘못됨")

    if failures:
        print("FAIL: " + "; ".join(failures))
        return 1
    print("PASS: 분할 내·분할 간 중복 행 없음. 공유 사용자는 참고 정보입니다.")
    print("이 검사는 피처 생성 과정의 모든 데이터 누수를 검증하지 않습니다.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
