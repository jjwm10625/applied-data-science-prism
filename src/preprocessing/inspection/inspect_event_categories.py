import pandas as pd

df = pd.read_parquet(
    "processed/clean_events.parquet",
    columns=["user_id", "event_type", "event_time"]
)

print("=== 전체 이벤트 현황 ===")
print("전체 이벤트:", len(df))
print("이벤트 종류:", df["event_type"].nunique())
print("사용자 ID:", df["user_id"].nunique())

print("\n=== 이벤트별 발생 횟수 ===")
counts = df["event_type"].value_counts()

for event, count in counts.items():
    print(f"{count:>8,}  {event}")

print("\n=== 자동 수집 가능성이 있는 이벤트 ===")
keywords = [
    "session", "screen", "pageview",
    "identify", "start", "end", "background"
]

for event, count in counts.items():
    if any(k in event.lower() for k in keywords):
        print(f"{count:>8,}  {event}")

print("\n=== 이벤트 발생 시간대 ===")
times = pd.to_datetime(df["event_time"], errors="coerce")

print("최초 이벤트:", times.min())
print("마지막 이벤트:", times.max())
print("시간 파싱 실패:", times.isna().sum())

print("\n=== 시간대별 이벤트 수 ===")
print(times.dt.hour.value_counts().sort_index().to_string())

print("\n=== 요일별 이벤트 수 ===")
print(times.dt.day_name().value_counts().to_string())
