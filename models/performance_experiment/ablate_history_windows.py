"""XGBoost에서 56일·84일 이력 피처의 필요성을 Validation만으로 비교합니다."""

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from run_experiment import (
    ROOT, Y, build_experiment_features, file_hash, load_data,
    make_model, read_configuration, user_weights,
)
from common import best_threshold, evaluate

GROUPS = {
    "56d": ["matured_rate_56d", "matured_count_log_56d"],
    "84d": ["matured_rate_84d", "matured_count_log_84d"],
}
VARIANTS = {
    "full_58": [],
    "without_56d": GROUPS["56d"],
    "without_84d": GROUPS["84d"],
    "without_56d_84d": GROUPS["56d"] + GROUPS["84d"],
}
SEEDS = list(range(5))


def frame_hash(frame):
    return hashlib.sha256(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes()).hexdigest()


def run(destination):
    metadata = read_configuration()
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("기존 결과를 덮어쓰지 않습니다. 새 --out 경로를 지정하세요.")
    common_hash = hashlib.sha256(
        (ROOT / "models/common.py").read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    if common_hash != metadata["common_sha256"]:
        raise ValueError("팀 공통 코드가 기존 실험 이후 변경됐습니다.")
    # Test 기간의 관측 행은 피처 생성과 평가에 전달하지 않습니다.
    source, daily = load_data(metadata, metadata["splits"]["val"][1])
    parts = {
        key: source[source.reference_date.between(*metadata["splits"][key])].copy()
        for key in ("train", "val")
    }
    train, val = parts["train"], parts["val"]
    prior = float(train[Y].mean())
    fill = float(train.loc[train.recency_days <= 28, "recency_days"].mean())
    if prior != metadata["train_prior"] or fill != metadata["recency_fill"]:
        raise ValueError("기존 Train 통계와 다릅니다.")
    print("동일한 Train·Validation에서 58개 피처를 생성합니다. Test는 평가하지 않습니다.", flush=True)
    full = build_experiment_features(source, pd.concat(parts.values()), daily, prior, fill)
    if list(full.columns) != metadata["feature_columns"]:
        raise ValueError("기존 피처 목록·순서와 다릅니다.")
    inputs = {key: full.loc[frame.index] for key, frame in parts.items()}
    hashes = {key: frame_hash(frame) for key, frame in inputs.items()}
    if hashes != metadata["expected_input_sha256"]:
        raise ValueError("기존 실험의 Train·Validation 입력 값과 다릅니다.")
    for key, frame in parts.items():
        print(f"{key}: {len(frame):,}행 / {frame.user_id.nunique():,}명", flush=True)
    columns = {
        name: [column for column in full.columns if column not in removed]
        for name, removed in VARIANTS.items()
    }
    destination.mkdir(parents=True)
    manifest = {
        "status": "running", "model": "xgboost", "seeds": SEEDS,
        "purpose": "Validation-only ablation of fixed 56d and 84d history features",
        "splits": {key: metadata["splits"][key] for key in parts},
        "split_rows": {key: len(frame) for key, frame in parts.items()},
        "split_users": {key: int(frame.user_id.nunique()) for key, frame in parts.items()},
        "row_sha256": {key: frame_hash(frame[["user_id", "reference_date", Y]]) for key, frame in parts.items()},
        "input_sha256": hashes, "feature_groups": GROUPS,
        "removed_columns": VARIANTS, "feature_columns": columns,
        "parameters": metadata["fixed_parameters"]["xgboost"],
        "train_prior": prior, "recency_fill": fill,
        "weighting": "Train user 1/sqrt(n), normalized mean 1; unweighted evaluation",
        "selection_metric": "Validation ROC-AUC", "test_evaluated": False,
        "python": platform.python_version(), "packages": metadata["packages"],
        "data_sha256": metadata["data_sha256"], "daily_sha256": metadata["daily_sha256"],
        "code_sha256": {"common.py": common_hash, **{
            name: file_hash(Path(__file__).with_name(name))
            for name in (Path(__file__).name, "features.py", "run_experiment.py")
        }},
        "limitations": [
            "56 and 84 days are experimental windows, not established optimal durations",
            "Other history features including all-past summaries remain in every variant",
            "No tuning, threshold search, ensemble selection or Test evaluation",
            "Seed variation is not uncertainty across users or time periods",
        ],
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    weights = user_weights(train)
    labels = val[Y].to_numpy()
    rows, summaries, baseline_auc = [], [], {}
    baseline_pooled = None
    for variant, selected in columns.items():
        predictions = []
        for seed in SEEDS:
            print(f"학습 시작: {variant}, {len(selected)}개, seed={seed}", flush=True)
            start = time.perf_counter()
            model = make_model("xgboost", seed, metadata)
            model.fit(inputs["train"][selected], train[Y], sample_weight=weights)
            probability = model.predict_proba(inputs["val"][selected])[:, 1]
            auc = float(roc_auc_score(labels, probability))
            ap = float(average_precision_score(labels, probability))
            if variant == "full_58":
                baseline_auc[seed] = auc
            rows.append({"variant": variant, "features": len(selected), "seed": seed,
                         "val_auc": auc, "val_ap": ap, "delta_auc_vs_full": auc - baseline_auc[seed],
                         "fit_predict_seconds": time.perf_counter() - start})
            predictions.append(probability.astype(np.float64))
            pd.DataFrame(rows).to_csv(destination / "seed_metrics.csv", index=False, encoding="utf-8-sig")
            print(f"완료: {variant}, seed={seed} | Val AUC={auc:.6f} | AP={ap:.6f}", flush=True)
        pooled = np.mean(predictions, axis=0)
        pooled_auc = float(roc_auc_score(labels, pooled))
        if variant == "full_58":
            baseline_pooled = pooled_auc
        group = pd.DataFrame([row for row in rows if row["variant"] == variant])
        summaries.append({
            "variant": variant, "features": len(selected), "seeds": len(SEEDS),
            "val_auc_mean": group.val_auc.mean(), "val_auc_std": group.val_auc.std(ddof=1),
            "val_ap_mean": group.val_ap.mean(), "val_ap_std": group.val_ap.std(ddof=1),
            "paired_delta_auc_mean": group.delta_auc_vs_full.mean(),
            "paired_delta_auc_std": group.delta_auc_vs_full.std(ddof=1),
            "val_auc_mean_probability": pooled_auc,
            "val_ap_mean_probability": float(average_precision_score(labels, pooled)),
            "delta_pooled_auc_vs_full": pooled_auc - baseline_pooled,
        })
        pd.DataFrame(summaries).to_csv(destination / "summary.csv", index=False, encoding="utf-8-sig")
    manifest["status"] = "complete"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(summaries).to_string(index=False), flush=True)
    print(f"저장 완료: {destination}", flush=True)


def evaluate_candidate(ablation_directory, destination, variant="without_56d"):
    """Validation과 단순성을 고려한 후보를 고정한 뒤 Test를 평가합니다."""
    metadata = read_configuration()
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("기존 결과를 덮어쓰지 않습니다. 새 --out 경로를 지정하세요.")
    ablation_directory = ablation_directory.resolve()
    record = json.loads((ablation_directory / "manifest.json").read_text(encoding="utf-8"))
    summary = pd.read_csv(ablation_directory / "summary.csv")
    if record["status"] != "complete" or record["test_evaluated"] is not False:
        raise ValueError("완료된 Validation 전용 피처 제거 결과가 필요합니다.")
    for key in ("data_sha256", "daily_sha256", "packages"):
        if record[key] != metadata[key]:
            raise ValueError(f"피처 제거 실험과 현재 설정이 다릅니다: {key}")
    common_hash = hashlib.sha256(
        (ROOT / "models/common.py").read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    if common_hash != metadata["common_sha256"] or common_hash != record["code_sha256"]["common.py"]:
        raise ValueError("팀 공통 코드가 변경됐습니다.")
    if record["code_sha256"]["features.py"] != file_hash(Path(__file__).with_name("features.py")):
        raise ValueError("피처 생성 코드가 제거 실험 이후 변경됐습니다.")
    if record["parameters"] != metadata["fixed_parameters"]["xgboost"] or record["seeds"] != SEEDS:
        raise ValueError("피처 제거 실험과 모델 설정·Seed가 다릅니다.")
    if variant not in ("without_56d", "without_56d_84d"):
        raise ValueError("평가할 후보는 56일 제외 또는 두 기간 모두 제외 구성입니다.")
    expected = summary.set_index("variant").loc[variant]
    if variant == "without_56d" and summary.loc[summary.val_auc_mean_probability.idxmax(), "variant"] != variant:
        raise ValueError("지정한 후보가 Validation 평균 확률 AUC의 최고 구성이 아닙니다.")
    removed = VARIANTS[variant]
    selected = [name for name in metadata["feature_columns"] if name not in removed]
    if selected != record["feature_columns"][variant] or len(selected) != 58 - len(removed):
        raise ValueError("피처 제거 실험의 후보 목록과 다릅니다.")
    criterion = ("Highest Validation ROC-AUC of mean probability; fixed before candidate Test evaluation"
                 if variant == "without_56d" else
                 "User-requested simpler 54-feature candidate based on Validation ablation; "
                 "not the highest Validation AUC; prior 56-feature Test already inspected; "
                 "fixed before this candidate Test evaluation")
    selection = {
        "status": "personal_candidate_pending_team_review", "variant": variant,
        "model": "xgboost", "seeds": SEEDS, "feature_columns": selected,
        "removed_columns": removed,
        "retained_84d_columns": [name for name in GROUPS["84d"] if name in selected],
        "parameters": metadata["fixed_parameters"]["xgboost"],
        "splits": metadata["splits"], "weighting": record["weighting"],
        "train_prior": metadata["train_prior"], "recency_fill": metadata["recency_fill"],
        "python": platform.python_version(), "packages": metadata["packages"],
        "data_sha256": metadata["data_sha256"], "daily_sha256": metadata["daily_sha256"],
        "common_sha256": common_hash, "features_sha256": record["code_sha256"]["features.py"],
        "script_sha256": file_hash(Path(__file__)),
        "ablation_manifest_sha256": file_hash(ablation_directory / "manifest.json"),
        "ablation_summary_sha256": file_hash(ablation_directory / "summary.csv"),
        "criterion": criterion,
        "expected_val_auc": float(expected.val_auc_mean_probability),
        "expected_val_ap": float(expected.val_ap_mean_probability),
        "operating_threshold": None, "limitations": metadata["limitations"],
    }
    destination.mkdir(parents=True)
    selection_path = destination / "selection.json"
    selection_path.write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    frozen_hash = file_hash(selection_path)
    print(f"{variant}: {len(selected)}개 후보를 고정했습니다. 새 비율·기간 탐색은 하지 않습니다.", flush=True)
    source, daily = load_data(metadata, metadata["splits"]["test"][1])
    parts = {key: source[source.reference_date.between(*dates)].copy()
             for key, dates in metadata["splits"].items()}
    full = build_experiment_features(source, pd.concat(parts.values()), daily,
                                    metadata["train_prior"], metadata["recency_fill"])
    if list(full.columns) != metadata["feature_columns"]:
        raise ValueError("기존 58개 피처 목록과 다릅니다.")
    for key in ("train", "val"):
        if frame_hash(full.loc[parts[key].index]) != metadata["expected_input_sha256"][key]:
            raise ValueError(f"원본 실험 입력과 다릅니다: {key}")
    inputs = {key: full.loc[frame.index, selected] for key, frame in parts.items()}
    weights = user_weights(parts["train"])
    models = []
    val_probabilities = []
    model_hashes = {}
    (destination / "models").mkdir()
    for seed in SEEDS:
        print(f"{len(selected)}개 후보 고정 학습: xgboost, seed={seed}", flush=True)
        model = make_model("xgboost", seed, metadata)
        model.fit(inputs["train"], parts["train"][Y], sample_weight=weights)
        val_probabilities.append(model.predict_proba(inputs["val"])[:, 1].astype(np.float64))
        model_path = destination / "models" / f"xgboost_seed{seed}.ubj"
        model.save_model(str(model_path))
        model_hashes[model_path.name] = file_hash(model_path)
        models.append(model)
    val_probability = np.mean(val_probabilities, axis=0)
    val_auc = roc_auc_score(parts["val"][Y], val_probability)
    val_ap = average_precision_score(parts["val"][Y], val_probability)
    if not (np.isclose(val_auc, selection["expected_val_auc"], atol=1e-12, rtol=0)
            and np.isclose(val_ap, selection["expected_val_ap"], atol=1e-12, rtol=0)):
        raise ValueError("피처 제거 실험의 Validation 성능이 재현되지 않았습니다. Test 평가를 중단합니다.")
    threshold = best_threshold(parts["val"][Y].to_numpy(), val_probability)
    test_probability = np.mean([model.predict_proba(inputs["test"])[:, 1].astype(np.float64)
                                for model in models], axis=0)
    results = {}
    (destination / "predictions").mkdir()
    for key, probability in (("val", val_probability), ("test", test_probability)):
        results[key] = {"rows": len(parts[key]), "users": int(parts[key].user_id.nunique()),
                        **evaluate(parts[key][Y].to_numpy(), probability, threshold)}
        prediction = parts[key][["user_id", "reference_date", Y]].copy()
        prediction["churn_probability"] = probability
        prediction.to_parquet(destination / "predictions" / f"{key}.parquet")
        print(f"{key}: AUC={results[key]['AUC']:.12f}, AP={results[key]['PR_AUC']:.12f}", flush=True)
    if file_hash(selection_path) != frozen_hash:
        raise ValueError("평가 중 고정 설정이 변경됐습니다.")
    report = {"status": "complete", "selection_sha256": frozen_hash,
              "model_sha256": model_hashes, "metrics": results,
              "validation_f1_threshold": float(threshold), "operating_threshold": None,
              "input_sha256": {key: frame_hash(frame) for key, frame in inputs.items()},
              "test_used_for_selection": False, "validation_reproduction": "PASS"}
    (destination / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"후보 평가 저장 완료: {destination}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--evaluate-candidate-from", type=Path,
                        help="완료된 Validation 제거 실험 폴더로부터 후보를 고정하고 Test 평가")
    parser.add_argument("--candidate", choices=("without_56d", "without_56d_84d"),
                        default=None, help="후보 평가 시 선택할 구성. 생략하면 without_56d")
    args = parser.parse_args()
    if args.evaluate_candidate_from is None:
        if args.candidate is not None:
            parser.error("--candidate는 --evaluate-candidate-from과 함께 사용하세요.")
        run(args.out)
    else:
        evaluate_candidate(args.evaluate_candidate_from, args.out, args.candidate or "without_56d")


if __name__ == "__main__":
    main()
