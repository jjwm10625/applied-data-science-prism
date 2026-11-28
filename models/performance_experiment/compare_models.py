"""동일한 58개 피처로 네 모델과 고정 80:20 앙상블을 비교합니다."""

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from run_experiment import (
    ROOT, Y, build_experiment_features, file_hash, load_data,
    make_model, read_configuration, user_weights,
)
from common import best_threshold, evaluate

MODEL_NAMES = ("logistic", "random_forest", "xgboost", "catboost")
ADDITIONAL_PARAMETERS = {
    "logistic": {"C": 1.0, "max_iter": 3000},
    "random_forest": {
        "n_estimators": 200, "min_samples_leaf": 50,
        "max_features": "sqrt", "max_samples": 0.5, "n_jobs": -1,
    },
}


def create_model(name, seed, metadata):
    if name == "logistic":
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(random_state=seed, **ADDITIONAL_PARAMETERS[name]),
        )
    if name == "random_forest":
        return RandomForestClassifier(random_state=seed, **ADDITIONAL_PARAMETERS[name])
    if name in ("xgboost", "catboost"):
        return make_model(name, seed, metadata)
    raise ValueError(f"지원하지 않는 모델: {name}")


def fit_model(model, name, features, labels, weights):
    if name == "logistic":
        # 표준화는 Train에서만 학습하고 가중치는 분류기에 전달합니다.
        model.fit(features, labels, logisticregression__sample_weight=weights)
    else:
        model.fit(features, labels, sample_weight=weights)
    return model


def metric_row(name, seed, split, labels, probability, threshold, seconds):
    return {
        "model": name, "seed": seed, "split": split,
        "features": 58, "rows": len(labels),
        "validation_f1_threshold": float(threshold),
        "fit_seconds": seconds, **evaluate(labels, probability, threshold),
    }


def compare(destination, names, seeds):
    metadata = read_configuration()
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("기존 결과를 덮어쓰지 않습니다. 새로운 --out을 지정하세요.")
    common_hash = hashlib.sha256(
        (ROOT / "models/common.py").read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    if common_hash != metadata["common_sha256"]:
        raise ValueError("팀 공통 코드가 기존 실험 이후 변경되었습니다.")
    print("전처리 데이터를 확인하고 동일한 58개 피처를 생성합니다.", flush=True)
    source, daily = load_data(metadata, metadata["splits"]["test"][1])
    parts = {
        key: source[source.reference_date.between(*dates)].copy()
        for key, dates in metadata["splits"].items()
    }
    train = parts["train"]
    prior = float(train[Y].mean())
    fill = float(train.loc[train.recency_days <= 28, "recency_days"].mean())
    if prior != metadata["train_prior"] or fill != metadata["recency_fill"]:
        raise ValueError("Train 통계가 기존 실험과 다릅니다.")
    full = build_experiment_features(source, pd.concat(parts.values()), daily, prior, fill)
    if list(full.columns) != metadata["feature_columns"]:
        raise ValueError("피처 목록 또는 순서가 다릅니다.")
    inputs = {key: full.loc[frame.index] for key, frame in parts.items()}
    hashes = {}
    for key, values in inputs.items():
        hashes[key] = hashlib.sha256(
            pd.util.hash_pandas_object(values, index=True).to_numpy().tobytes()
        ).hexdigest()
        if key in ("train", "val") and hashes[key] != metadata["expected_input_sha256"][key]:
            raise ValueError(f"기존 실험 입력과 다릅니다: {key}")
        print(f"{key}: {len(parts[key]):,}행 / {parts[key].user_id.nunique():,}명", flush=True)
    weights = user_weights(train)
    destination.mkdir(parents=True)
    manifest = {
        "status": "running", "purpose": "four_model_and_fixed_ensemble_comparison_58_features",
        "selection_metric": "Validation ROC-AUC", "feature_columns": list(full.columns),
        "splits": metadata["splits"], "input_sha256": hashes,
        "data_sha256": metadata["data_sha256"], "daily_sha256": metadata["daily_sha256"],
        "common_sha256": common_hash,
        "script_sha256": file_hash(Path(__file__)),
        "features_sha256": file_hash(Path(__file__).with_name("features.py")),
        "python": platform.python_version(), "packages": metadata["packages"],
        "parameters": {**metadata["fixed_parameters"], **ADDITIONAL_PARAMETERS},
        "seeds": {name: [0] if name == "logistic" else seeds for name in names},
        "weighting": "Train user 1/sqrt(n), normalized mean 1; unweighted evaluation",
        "test_policy": "Report only; no Test-based model/threshold selection",
        "limitations": metadata["limitations"],
        "ensemble": {
            "included": {"xgboost", "catboost"}.issubset(names),
            "weights": {name: metadata[f"{name}_weight"] for name in ("xgboost", "catboost")},
            "matches_reference_seeds": set(seeds) == set(range(5)),
            "policy": "Fixed configuration; no weight search or Test-based selection",
        },
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    rows, summaries = [], []
    ensemble_inputs, fit_times = {}, {}
    for name in names:
        probabilities = {key: [] for key in ("val", "test")}
        elapsed = 0.0
        for seed in manifest["seeds"][name]:
            print(f"학습 시작: {name}, seed={seed}", flush=True)
            start = time.perf_counter()
            model = fit_model(create_model(name, seed, metadata), name, inputs["train"], train[Y], weights)
            seconds = time.perf_counter() - start
            elapsed += seconds
            predicted = {key: model.predict_proba(inputs[key])[:, 1] for key in probabilities}
            threshold = best_threshold(parts["val"][Y].to_numpy(), predicted["val"])
            for key, probability in predicted.items():
                probabilities[key].append(probability)
                rows.append(metric_row(name, seed, key, parts[key][Y].to_numpy(), probability, threshold, seconds))
            # Seed마다 저장하여 중단하더라도 완료된 지표는 남깁니다.
            pd.DataFrame(rows).to_csv(destination / "seed_metrics.csv", index=False, encoding="utf-8-sig")
            print(f"완료: {name}, seed={seed} | Val AUC={rows[-2]['AUC']:.6f} | Test AUC={rows[-1]['AUC']:.6f}", flush=True)
        if name in ("xgboost", "catboost"):
            ensemble_inputs[name] = probabilities
            fit_times[name] = elapsed
        means = {key: np.mean(values, axis=0, dtype=np.float64) for key, values in probabilities.items()}
        threshold = best_threshold(parts["val"][Y].to_numpy(), means["val"])
        for key, probability in means.items():
            row = metric_row(name, "mean_probability", key, parts[key][Y].to_numpy(), probability, threshold, elapsed)
            subset = [r for r in rows if r["model"] == name and r["split"] == key]
            row.update(seed_count=len(subset), seed_auc_mean=float(np.mean([r["AUC"] for r in subset])),
                       seed_auc_std=float(np.std([r["AUC"] for r in subset], ddof=1)) if len(subset) > 1 else None)
            summaries.append(row)
        pd.DataFrame(summaries).to_csv(destination / "summary.csv", index=False, encoding="utf-8-sig")
    if manifest["ensemble"]["included"]:
        ensemble_name = "ensemble_xgb80_cat20"
        means = {}
        for key in ("val", "test"):
            if key == "test" and manifest["ensemble"]["matches_reference_seeds"]:
                # 기존 Test의 자료형·가중치·합산 순서를 유지합니다.
                probability = np.zeros(len(parts[key]), dtype=float)
                for component in metadata["components"]:
                    position = seeds.index(component["seed"])
                    probability += component["weight"] * ensemble_inputs[component["model"]][key][position]
                means[key] = probability
            else:
                means[key] = sum(
                    metadata[f"{name}_weight"] * np.mean(ensemble_inputs[name][key], axis=0, dtype=np.float64)
                    for name in ("xgboost", "catboost")
                )
        threshold = best_threshold(parts["val"][Y].to_numpy(), means["val"])
        for key in ("val", "test"):
            row = metric_row(ensemble_name, "fixed_blend", key, parts[key][Y].to_numpy(),
                             means[key], threshold, sum(fit_times.values()))
            # 서로 다른 알고리즘의 Seed 지표를 섞어 표준편차를 만들지 않습니다.
            row.update(seed_count=len(seeds), seed_auc_mean=None, seed_auc_std=None,
                       component_model_count=2 * len(seeds))
            summaries.append(row)
        pd.DataFrame(summaries).to_csv(destination / "summary.csv", index=False, encoding="utf-8-sig")
        label = "기존 5개 Seed 구성" if manifest["ensemble"]["matches_reference_seeds"] else "일부 Seed 구성: 기존 0.81 재현 평가와 구분"
        print(f"고정 80:20 앙상블 완료 ({label})", flush=True)
    else:
        print("XGBoost·CatBoost가 모두 선택되지 않아 앙상블은 생략합니다.", flush=True)
    manifest["status"] = "complete"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(summaries)[["model", "split", "AUC", "PR_AUC", "seed_count"]].to_string(index=False), flush=True)
    print(f"저장 완료: {destination}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--models", nargs="+", choices=MODEL_NAMES, default=list(MODEL_NAMES))
    parser.add_argument("--seeds", nargs="+", type=int, choices=range(5), default=list(range(5)))
    args = parser.parse_args()
    if len(set(args.models)) != len(args.models) or len(set(args.seeds)) != len(args.seeds):
        parser.error("모델 또는 Seed를 중복 지정할 수 없습니다.")
    compare(args.out, args.models, args.seeds)


if __name__ == "__main__":
    main()
