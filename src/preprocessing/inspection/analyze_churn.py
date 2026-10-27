import pandas as pd
import numpy as np

DATA_DIR = "processed_kst"

df = pd.read_parquet(f"{DATA_DIR}/churn_features.parquet")
daily = pd.read_parquet(f"{DATA_DIR}/daily_activity.parquet")

df["reference_date"] = pd.to_datetime(df["reference_date"])
daily["date"] = pd.to_datetime(daily["date"])

print("=== 1. 전체 이탈 비율 ===")
print(f"전체 샘플: {len(df):,}")
print(f"사용자 수: {df['user_id'].nunique():,}")
print(f"이탈 비율: {df['churn_label'].mean():.2%}")

# ------------------------------------------------------------
# 2. 기준일 생성 방식에 따른 이탈 비율
# ------------------------------------------------------------

print("\n=== 2. 샘플링 방식 비교 ===")

# 현재 방식: 매일 기준일
print(f"매일 기준일: {df['churn_label'].mean():.2%}")

# 주 1회: 동일한 요일의 기준일만 사용
weekly = df[df["reference_date"].dt.dayofweek == 0]
print(f"주 1회(월요일): {weekly['churn_label'].mean():.2%}")

# 사용자별 최초 기준일 1개
first = (
    df.sort_values("reference_date")
    .drop_duplicates("user_id", keep="first")
)
print(f"사용자별 최초 기준일: {first['churn_label'].mean():.2%}")

# 사용자별 마지막 기준일 1개
last = (
    df.sort_values("reference_date")
    .drop_duplicates("user_id", keep="last")
)
print(f"사용자별 마지막 기준일: {last['churn_label'].mean():.2%}")

# ------------------------------------------------------------
# 3. 마지막 접속 이후 경과일에 따른 이탈 비율
# ------------------------------------------------------------

print("\n=== 3. 최근 접속 경과일별 이탈 비율 ===")

df["recency_group"] = pd.cut(
    df["recency_days"],
    bins=[0, 1, 3, 7, 14, 28],
    labels=["1일", "2~3일", "4~7일", "8~14일", "15~28일"],
    include_lowest=True
)

recency_stats = df.groupby(
    "recency_group",
    observed=True
)["churn_label"].agg(["count", "mean"])

recency_stats["mean"] *= 100

print(recency_stats.round(2))

# ------------------------------------------------------------
# 4. 최근 28일 활동일 수에 따른 이탈 비율
# ------------------------------------------------------------

print("\n=== 4. 최근 28일 활동일 수별 이탈 비율 ===")

df["activity_group"] = pd.cut(
    df["active_days_28d"],
    bins=[0, 1, 3, 7, 14, 28],
    labels=["1일", "2~3일", "4~7일", "8~14일", "15~28일"]
)

activity_stats = df.groupby(
    "activity_group",
    observed=True
)["churn_label"].agg(["count", "mean"])

activity_stats["mean"] *= 100

print(activity_stats.round(2))

# ------------------------------------------------------------
# 5. 실제 사용자 활동 빈도
# ------------------------------------------------------------

print("\n=== 5. 사용자별 활동 빈도 ===")

user_stats = daily.groupby("user_id").agg(
    active_days=("date", "nunique"),
    total_events=("event_count", "sum")
)

print("사용자별 활동일 수:")
print(user_stats["active_days"].describe().round(2))

print("\n전체 기간 동안 활동일이 적은 사용자 비율:")

for days in [1, 3, 7, 14, 28]:
    ratio = (user_stats["active_days"] <= days).mean()
    print(f"{days}일 이하: {ratio:.2%}")

# ------------------------------------------------------------
# 6. 결과 요약
# ------------------------------------------------------------

print("\n=== 분석 완료 ===")
print("기존 데이터는 변경되지 않았습니다.")