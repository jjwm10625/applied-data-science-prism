import gzip
import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

DATA_DIR = Path("export_data/734177")

users = defaultdict(lambda: {
    "count": 0,
    "first": None,
    "last": None,
    "days": set()
})

min_date = None
max_date = None

files = sorted(DATA_DIR.glob("*.json.gz"))

for i, filepath in enumerate(files, 1):
    with gzip.open(filepath, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            event = json.loads(line)

            user_id = event.get("amplitude_id")
            event_time = event.get("event_time")

            if user_id is None or not event_time:
                continue

            dt = datetime.fromisoformat(event_time)
            day = dt.date()

            user = users[user_id]
            user["count"] += 1
            user["days"].add(day)

            if user["first"] is None or dt < user["first"]:
                user["first"] = dt

            if user["last"] is None or dt > user["last"]:
                user["last"] = dt

            if min_date is None or day < min_date:
                min_date = day

            if max_date is None or day > max_date:
                max_date = day

    if i % 500 == 0:
        print(f"처리 완료: {i}/{len(files)}")

print("\n=== 전체 데이터 기간 ===")
print("최초 이벤트:", min_date)
print("마지막 이벤트:", max_date)

print("\n=== 사용자 활동 분석 ===")
print("전체 사용자 ID:", len(users))

for threshold in [1, 7, 14, 28]:
    count = sum(
        len(user["days"]) >= threshold
        for user in users.values()
    )
    print(f"{threshold}일 이상 활동한 ID: {count}")

print("\n=== 이벤트 수 분포 ===")
for threshold in [1, 10, 50, 100]:
    count = sum(
        user["count"] >= threshold
        for user in users.values()
    )
    print(f"이벤트 {threshold}개 이상인 ID: {count}")

print("\n=== 사용자별 활동 기간 ===")
for threshold in [7, 14, 28]:
    count = sum(
        (user["last"].date() - user["first"].date()).days >= threshold
        for user in users.values()
    )
    print(f"최초~마지막 활동 간격 {threshold}일 이상: {count}")