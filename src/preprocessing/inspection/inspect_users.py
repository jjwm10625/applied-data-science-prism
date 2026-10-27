import gzip
import json
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("export_data/734177")

stats = defaultdict(int)
amplitude_users = set()
identified_users = set()
anonymous_users = set()

for filepath in DATA_DIR.glob("*.json.gz"):
    with gzip.open(filepath, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            event = json.loads(line)

            user_id = event.get("user_id")
            amplitude_id = event.get("amplitude_id")

            if amplitude_id is not None:
                amplitude_users.add(amplitude_id)

            if user_id is not None:
                stats["identified_events"] += 1
                identified_users.add(str(user_id))
            else:
                stats["anonymous_events"] += 1

                if amplitude_id is not None:
                    anonymous_users.add(amplitude_id)

            if amplitude_id is None:
                stats["missing_amplitude_id"] += 1

print("\n=== 사용자 식별 분석 ===")
print("고유 amplitude_id:", len(amplitude_users))
print("고유 user_id:", len(identified_users))
print("익명 이벤트:", stats["anonymous_events"])
print("식별 이벤트:", stats["identified_events"])
print("amplitude_id 누락:", stats["missing_amplitude_id"])
print("익명 이벤트에 등장한 amplitude_id:", len(anonymous_users))