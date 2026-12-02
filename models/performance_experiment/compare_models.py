"""Compare four fixed models at strict 7/14/21/28-day observation windows."""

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
    ROOT, Y, build_experiment_features, file_hash, for_window,
    load_data, make_model, read_configuration, user_weights,
)
from common import best_threshold, evaluate

MODEL_NAMES = ("logistic", "random_forest", "xgboost", "catboost")
COMPARISON_BLEND = {"xgboost": 0.8, "catboost": 0.2}
ADDITIONAL_PARAMETERS = {
    "logistic": {"C": 1.0, "max_iter": 3000},
    "random_forest": {"n_estimators": 200, "min_samples_leaf": 50,
                      "max_features": "sqrt", "max_samples": 0.5, "n_jobs": -1},
}


def create_model(name, seed, metadata):
    if name == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(
            random_state=seed, **ADDITIONAL_PARAMETERS[name]))
    if name == "random_forest":
        return RandomForestClassifier(random_state=seed, **ADDITIONAL_PARAMETERS[name])
    if name in ("xgboost", "catboost"):
        return make_model(name, seed, metadata)
    raise ValueError(f"Unsupported model: {name}")


def fit_model(model, name, features, labels, weights):
    if name == "logistic":
        model.fit(features, labels, logisticregression__sample_weight=weights)
    else:
        model.fit(features, labels, sample_weight=weights)
    return model


def frame_hash(frame):
    return hashlib.sha256(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes()).hexdigest()


def metric_row(name, seed, split, labels, probability, threshold, seconds, window, count):
    return {"model": name, "window": window, "seed": seed, "split": split,
            "features": count, "rows": len(labels), "validation_f1_threshold": float(threshold),
            "fit_seconds": seconds, **evaluate(labels, probability, threshold)}


def audit_boundaries(source, daily, parts, full, metadata):
    window = metadata["window"]
    checked = []
    for split, rows in parts.items():
        for index in rows.index[[0, len(rows)//2, len(rows)-1]]:
            reference = rows.loc[[index]]
            user = reference.user_id.iloc[0]
            date = reference.reference_date.iloc[0]
            history = source[source.user_id.eq(user)]
            activity = daily[daily.user_id.astype(str).eq(str(user))]
            bounded_history = history[history.reference_date.between(date-pd.Timedelta(days=window), date)]
            bounded_activity = activity[pd.to_datetime(activity.date).between(
                date-pd.Timedelta(days=window), date-pd.Timedelta(days=1))]
            bounded = build_experiment_features(bounded_history, reference, bounded_activity,
                metadata["train_prior"], metadata["recency_fill"], window)
            np.testing.assert_allclose(full.loc[[index]], bounded, rtol=0, atol=1e-10)
            without_csv_history = build_experiment_features(history.iloc[:0], reference, bounded_activity,
                metadata["train_prior"], metadata["recency_fill"], window)
            np.testing.assert_allclose(full.loc[[index]], without_csv_history, rtol=0, atol=1e-10)
            altered = history.copy()
            unavailable = ((altered.reference_date < date-pd.Timedelta(days=window)) |
                           (altered.reference_date > date-pd.Timedelta(days=8)))
            altered.loc[unavailable, Y] = 1-altered.loc[unavailable, Y]
            changed = build_experiment_features(altered, reference, activity,
                metadata["train_prior"], metadata["recency_fill"], window)
            np.testing.assert_allclose(full.loc[[index]], changed, rtol=0, atol=1e-10)
            checked.append({"split": split, "reference_date": str(date.date())})
    return {"status": "PASS", "checks": len(checked), "references": checked,
            "checks_per_reference": ["crop raw history to N days", "remove all historical CSV rows", "perturb unavailable labels"],
            "prior_and_fill": "Train-fitted constants held fixed", "atol": 1e-10}


def compare(destination, names, seeds, windows=(7, 14, 21, 28)):
    metadata = read_configuration()
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("기존 결과를 덮어쓰지 않습니다. 새로운 --out을 지정하세요.")
    common_hash = hashlib.sha256((ROOT / "models/common.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if common_hash != metadata["common_sha256"]:
        raise ValueError("팀 공통 코드가 변경됐습니다.")
    source, daily = load_data(metadata, metadata["splits"]["test"][1])
    parts = {key: source[source.reference_date.between(*dates)].copy()
             for key, dates in metadata["splits"].items()}
    for key, frame in parts.items():
        print(f"{key}: {len(frame):,}행 / {frame.user_id.nunique():,}명", flush=True)
    destination.mkdir(parents=True)
    manifest = {"status": "running", "feature_policy": metadata["feature_policy"],
        "windows": list(windows), "window_details": {}, "splits": metadata["splits"],
        "row_sha256": {key: frame_hash(frame[["user_id", "reference_date", Y]]) for key, frame in parts.items()},
        "data_sha256": metadata["data_sha256"], "daily_sha256": metadata["daily_sha256"],
        "common_sha256": common_hash, "script_sha256": file_hash(Path(__file__)),
        "features_sha256": file_hash(Path(__file__).with_name("features.py")),
        "python": platform.python_version(), "packages": metadata["packages"],
        "parameters": {**metadata["fixed_parameters"], **ADDITIONAL_PARAMETERS},
        "seeds": {name: [0] if name == "logistic" else list(seeds) for name in names},
        "selection_metric": "Validation ROC-AUC", "weighting": "Train user 1/sqrt(n), normalized mean 1",
        "test_policy": "Previously inspected Test; reporting only; sequential matured-label updates within N",
        "cohort_policy": "Same team-provided observation rows for every N; eligibility is not redefined",
        "ensemble": {"weights": COMPARISON_BLEND, "policy": "fixed comparison only, no search"},
        "limitations": metadata["limitations"]}
    def save_manifest():
        (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    save_manifest()
    rows, summaries = [], []
    weights = user_weights(parts["train"])
    audit_reference = pd.concat([frame.iloc[[0, len(frame)//2, len(frame)-1]] for frame in parts.values()])
    manifest["preflight_audits"] = {}
    for window in windows:
        current = for_window(metadata, window, parts["train"])
        audit_full = build_experiment_features(source, audit_reference, daily,
            current["train_prior"], current["recency_fill"], window)
        manifest["preflight_audits"][str(window)] = audit_boundaries(source, daily, parts, audit_full, current)
        save_manifest()
        print(f"학습 전 {window}일 원천 로그·CSV 행 독립성 검사 PASS", flush=True)
    for window in windows:
        current = for_window(metadata, window, parts["train"])
        print(f"이전 {window}일 피처 생성 및 경계 검증 시작", flush=True)
        full = build_experiment_features(source, pd.concat(parts.values()), daily,
            current["train_prior"], current["recency_fill"], window)
        inputs = {key: full.loc[frame.index] for key, frame in parts.items()}
        hashes = {key: frame_hash(values) for key, values in inputs.items()}
        details = {"feature_columns": list(full.columns), "feature_count": full.shape[1],
                   "recency_fill": current["recency_fill"], "input_sha256": hashes,
                   "boundary_audit": audit_boundaries(source, daily, parts, full, current)}
        manifest["window_details"][str(window)] = details
        save_manifest()
        print(f"{window}일: {full.shape[1]}개 피처 / N일 밖 정보·미확정 라벨 경계 검증 PASS", flush=True)
        averages, fit_times = {}, {}
        for name in names:
            probabilities = {key: [] for key in ("val", "test")}
            elapsed, models = 0.0, []
            for seed in manifest["seeds"][name]:
                print(f"학습 시작: {name}_{window}d_seed{seed}", flush=True)
                start = time.perf_counter()
                model = fit_model(create_model(name, seed, current), name, inputs["train"], parts["train"][Y], weights)
                seconds = time.perf_counter()-start
                elapsed += seconds
                predicted = {key: model.predict_proba(inputs[key])[:, 1] for key in probabilities}
                threshold = best_threshold(parts["val"][Y].to_numpy(), predicted["val"])
                for key, probability in predicted.items():
                    probabilities[key].append(probability.astype(np.float64))
                    rows.append(metric_row(name, seed, key, parts[key][Y].to_numpy(), probability,
                                           threshold, seconds, window, full.shape[1]))
                if name == "xgboost" and window == 28 and set(seeds) == set(range(5)):
                    (destination / "models").mkdir(exist_ok=True)
                    path = destination / "models" / f"xgboost_seed{seed}.ubj"
                    model.save_model(str(path))
                    models.append({"model": name, "seed": seed, "weight": 0.2,
                                   "model_file": f"models/{path.name}", "model_sha256": file_hash(path)})
                pd.DataFrame(rows).to_csv(destination / "seed_metrics.csv", index=False, encoding="utf-8-sig")
                print(f"완료: {name}_{window}d_seed{seed} | Val AUC={rows[-2]['AUC']:.6f} | Test AUC={rows[-1]['AUC']:.6f}", flush=True)
            means = {key: np.mean(values, axis=0) for key, values in probabilities.items()}
            averages[name], fit_times[name] = means, elapsed
            threshold = best_threshold(parts["val"][Y].to_numpy(), means["val"])
            current_rows = []
            for key, probability in means.items():
                row = metric_row(name, "mean_probability", key, parts[key][Y].to_numpy(), probability,
                                 threshold, elapsed, window, full.shape[1])
                subset = [r for r in rows if r["window"] == window and r["model"] == name and r["split"] == key]
                row.update(seed_count=len(subset), seed_auc_mean=float(np.mean([r["AUC"] for r in subset])),
                    seed_auc_std=float(np.std([r["AUC"] for r in subset], ddof=1)) if len(subset)>1 else None)
                summaries.append(row)
                current_rows.append(row)
            if models:
                current["components"] = sorted(models, key=lambda c: c["seed"])
                current["expected_input_sha256"] = {key: hashes[key] for key in ("train", "val")}
                current["reference_metrics"] = {r["split"]: {"rows":r["rows"], "AUC":r["AUC"], "AP":r["PR_AUC"]} for r in current_rows}
                current["validation_threshold_candidates"] = {"validation_f1_max":float(threshold)}
                current["metrics"] = {r["split"]:r for r in current_rows}
                current["status"] = "personal_experiment_pending_team_review"
                (destination / "predictions").mkdir(exist_ok=True)
                for key, probability in means.items():
                    prediction = parts[key][["user_id", "reference_date", Y]].copy()
                    prediction["churn_probability"] = probability
                    prediction.to_parquet(destination / "predictions" / f"{key}.parquet")
                (destination / "experiment.json").write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
            pd.DataFrame(summaries).to_csv(destination / "summary.csv", index=False, encoding="utf-8-sig")
        if {"xgboost", "catboost"}.issubset(averages):
            means = {key: sum(COMPARISON_BLEND[name]*averages[name][key] for name in COMPARISON_BLEND) for key in ("val", "test")}
            threshold = best_threshold(parts["val"][Y].to_numpy(), means["val"])
            for key, probability in means.items():
                row = metric_row("ensemble_xgb80_cat20", "fixed_blend", key, parts[key][Y].to_numpy(), probability,
                    threshold, fit_times["xgboost"]+fit_times["catboost"], window, full.shape[1])
                row.update(seed_count=len(seeds), seed_auc_mean=None, seed_auc_std=None, component_model_count=2*len(seeds))
                summaries.append(row)
            pd.DataFrame(summaries).to_csv(destination / "summary.csv", index=False, encoding="utf-8-sig")
        print(f"{window}일 전체 비교 완료", flush=True)
    manifest["status"] = "complete"
    save_manifest()
    print(pd.DataFrame(summaries)[["window", "model", "split", "features", "AUC", "PR_AUC"]].to_string(index=False), flush=True)
    print(f"저장 완료: {destination}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--models", nargs="+", choices=MODEL_NAMES, default=list(MODEL_NAMES))
    parser.add_argument("--seeds", nargs="+", type=int, choices=range(5), default=list(range(5)))
    parser.add_argument("--windows", nargs="+", type=int, choices=[7, 14, 21, 28], default=[7, 14, 21, 28])
    args = parser.parse_args()
    if any(len(set(items)) != len(items) for items in (args.models, args.seeds, args.windows)):
        parser.error("모델·Seed·관찰 기간을 중복 지정할 수 없습니다.")
    compare(args.out, args.models, args.seeds, args.windows)


if __name__ == "__main__":
    main()
