import gzip
import json
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("export_data/734177")

amplitude_to_users = defaultdict(set)
user_to_amplitudes = defaultdict(set)

for filepath in DATA_DIR.glob("*.json.gz"):
    with gzip.open(filepath, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            event = json.loads(line)

            amplitude_id = event.get("amplitude_id")
            user_id = event.get("user_id")

            if amplitude_id is None or user_id is None:
                continue

            user_id = str(user_id)

            amplitude_to_users[amplitude_id].add(user_id)
            user_to_amplitudes[user_id].add(amplitude_id)

multi_user_amplitudes = sum(
    len(users) > 1
    for users in amplitude_to_users.values()
)

multi_amplitude_users = sum(
    len(amplitudes) > 1
    for amplitudes in user_to_amplitudes.values()
)

print("=== ID 연결 관계 분석 ===")
print("user_id와 연결된 amplitude_id:", len(amplitude_to_users))
print("여러 user_id와 연결된 amplitude_id:", multi_user_amplitudes)
print("여러 amplitude_id를 가진 user_id:", multi_amplitude_users)
print("user_id와 연결되지 않은 amplitude_id:", 11537 - len(amplitude_to_users))