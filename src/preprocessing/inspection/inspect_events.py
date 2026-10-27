import gzip
import json
from pathlib import Path
from collections import Counter

DATA_DIR = Path("export_data/734177")

event_counts = Counter()
total_events = 0
missing_user_id = 0

files = list(DATA_DIR.glob("*.json.gz"))

for i, filepath in enumerate(files, 1):
    with gzip.open(filepath, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            event = json.loads(line)

            total_events += 1

            event_type = event.get("event_type")
            event_counts[event_type] += 1

            if event.get("user_id") is None:
                missing_user_id += 1

    if i % 500 == 0:
        print(f"처리 완료: {i}/{len(files)}")

print("\n=== 전체 데이터 분석 ===")
print("전체 파일 수:", len(files))
print("전체 이벤트 수:", total_events)
print("이벤트 종류 수:", len(event_counts))
print("user_id 누락 이벤트:", missing_user_id)

print("\n=== 이벤트별 발생 횟수 ===")

for event_type, count in event_counts.most_common():
    print(f"{event_type}: {count}")