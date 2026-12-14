"""28일 XGBoost·CatBoost의 Train 라벨 셔플 검사. Test는 평가하지 않습니다."""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from xgboost import XGBClassifier
from catboost import CatBoostClassifier

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from final_model import common

WINDOW = 28
MODEL_SEED = 0
SHUFFLE_SEEDS = range(5)


def make_model(name):
    if name == "xgboost":
        return XGBClassifier(
            n_estimators=300, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8, min_child_weight=20,
            tree_method="hist", n_jobs=-1, random_state=MODEL_SEED, verbosity=0,
        )
    if name == "catboost":
        return CatBoostClassifier(
            iterations=400, depth=6, learning_rate=0.05,
            random_seed=MODEL_SEED, thread_count=-1,
            verbose=0, allow_writing_files=False,
        )
    raise ValueError(f"지원하지 않는 모델: {name}")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_manifest(folder, manifest):
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path,
                        default=ROOT / "processed_kst" / "churn_features.csv")
    parser.add_argument("--out", type=Path,
                        default=ROOT / "processed_kst" / "model_validation" / "label_shuffle_28")
    args = parser.parse_args()
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        parser.error("출력 폴더가 비어 있지 않습니다. 새로운 --out 경로를 지정하세요.")

    # 기존 실험과 동일한 읽기 방식과 행 순서를 유지합니다.
    # Train 이전 행은 과거 이력 계산에 필요하며, Test 기간은 보관하지 않습니다.
    val_end = pd.Timestamp(common.SPLIT["val"][1])
    parts = []
    for chunk in pd.read_csv(args.csv, parse_dates=["reference_date"], chunksize=100_000):
        parts.append(chunk.loc[chunk["reference_date"] <= val_end].copy())
    source = pd.concat(parts, ignore_index=True)
    if source.empty:
        raise ValueError("Validation 종료일 이전 데이터가 없습니다.")
    if source[["user_id", "reference_date", common.Y]].isna().any().any():
        raise ValueError("사용자 ID·기준일·라벨에 결측값이 있습니다.")
    if source.user_id.astype(str).str.strip().eq("").any():
        raise ValueError("사용자 ID가 비어 있습니다.")
    if not source.reference_date.eq(source.reference_date.dt.normalize()).all():
        raise ValueError("기준일은 시각이 없는 날짜여야 합니다.")
    if source.duplicated(["user_id", "reference_date"]).any():
        raise ValueError("이력 계산 입력에 사용자·기준일 중복이 있습니다.")
    if not source[common.Y].isin([0, 1]).all():
        raise ValueError("라벨은 0 또는 1이어야 합니다.")

    def select_split(name):
        start, end = common.SPLIT[name]
        return source.loc[source.reference_date.between(start, end)].copy()

    train, val = select_split("train"), select_split("val")
    if train.empty or val.empty:
        raise ValueError("Train 또는 Validation이 비어 있습니다.")
    if train[common.Y].nunique() != 2 or val[common.Y].nunique() != 2:
        raise ValueError("Train과 Validation에 두 라벨이 모두 필요합니다.")
    y_train = train[common.Y].to_numpy(copy=True)
    y_val = val[common.Y].to_numpy(copy=True)
    fill_rec = train.loc[train.recency_days <= WINDOW, "recency_days"].mean()
    base_train = common.build_features(train, WINDOW, fill_rec)
    base_val = common.build_features(val, WINDOW, fill_rec)
    weights = common.user_weights(train)

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "status": "running",
        "input_csv": str(args.csv.resolve()),
        "input_sha256": sha256(args.csv),
        "common_path": str(Path(common.__file__).resolve()),
        "common_sha256": sha256(Path(common.__file__)),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {name: version(name) for name in
                     ("numpy", "pandas", "scikit-learn", "xgboost", "catboost")},
        "window": WINDOW,
        "model_seed": MODEL_SEED,
        "shuffle_seeds": list(SHUFFLE_SEEDS),
        "split": common.SPLIT,
        "rows": {"train": len(train), "val": len(val)},
        "weight": "Train user count 1/sqrt(n), normalized to mean 1",
        "models": {name: make_model(name).get_params() for name in ("xgboost", "catboost")},
        "test_evaluated": False,
    }
    save_manifest(args.out, manifest)
    print(f"Train: {len(train):,}행 / Validation: {len(val):,}행", flush=True)
    print("28일만 평가하며 Test는 사용하지 않습니다.", flush=True)

    rows = []
    cases = [("original", None)] + [("shuffled", seed) for seed in SHUFFLE_SEEDS]
    for condition, shuffle_seed in cases:
        fit_labels = y_train.copy()
        if condition == "shuffled":
            fit_labels = np.random.default_rng(shuffle_seed).permutation(y_train)

        # 학습 정답과 과거 이력에서 참조하는 Train 라벨을 일치시킵니다.
        history_source = source.copy()
        history_source.loc[train.index, common.Y] = fit_labels
        if not np.array_equal(history_source.loc[val.index, common.Y].to_numpy(), y_val):
            raise RuntimeError("Validation 정답이 변경되었습니다.")
        if not np.array_equal(np.sort(fit_labels), np.sort(y_train)):
            raise RuntimeError("셔플 후 라벨 개수가 변경되었습니다.")

        history = common.build_history(history_source, WINDOW, prior=float(fit_labels.mean()))
        x_train = pd.concat([base_train, history.loc[train.index]], axis=1)
        x_val = pd.concat([base_val, history.loc[val.index]], axis=1)
        if x_train.columns.tolist() != x_val.columns.tolist() or x_train.shape[1] != 44:
            raise ValueError("28일 Train/Validation의 동일한 44개 피처를 확인하세요.")
        if not (np.isfinite(x_train.to_numpy()).all() and np.isfinite(x_val.to_numpy()).all()):
            raise ValueError("모델 입력 피처에 결측값 또는 무한대가 있습니다.")
        if condition == "original":
            manifest["features"] = x_train.columns.tolist()
            save_manifest(args.out, manifest)

        for name in ("xgboost", "catboost"):
            print(f"시작: {name} / {condition} / shuffle_seed={shuffle_seed}", flush=True)
            started = time.perf_counter()
            model = make_model(name)
            model.fit(x_train, fit_labels, sample_weight=weights)
            probabilities = model.predict_proba(x_val)[:, 1]
            rows.append({
                "model": name, "condition": condition, "shuffle_seed": shuffle_seed,
                "model_seed": MODEL_SEED, "window": WINDOW,
                "feature_count": x_train.shape[1],
                "val_auc": roc_auc_score(y_val, probabilities),
                "val_ap": average_precision_score(y_val, probabilities),
                "seconds": time.perf_counter() - started,
            })
            pd.DataFrame(rows).to_csv(args.out / "seed_results.csv",
                                      index=False, encoding="utf-8-sig")
            print(f"완료: Val AUC={rows[-1]['val_auc']:.6f} "
                  f"/ AP={rows[-1]['val_ap']:.6f}", flush=True)

    results = pd.DataFrame(rows)
    summary = results.groupby(["model", "condition"]).agg(
        runs=("val_auc", "size"), auc_mean=("val_auc", "mean"),
        auc_std=("val_auc", "std"), auc_min=("val_auc", "min"),
        auc_max=("val_auc", "max"), ap_mean=("val_ap", "mean"),
    )
    summary.to_csv(args.out / "summary.csv", encoding="utf-8-sig")
    manifest["status"] = "complete"
    manifest["completed_fits"] = len(rows)
    save_manifest(args.out, manifest)
    print("\n=== Validation 결과 ===")
    print(summary.round(6).to_string())
    print(f"\n저장 위치: {args.out.resolve()}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n실행을 중단했습니다. 새 출력 폴더로 다시 실행하세요.", file=sys.stderr)
        raise SystemExit(130)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
