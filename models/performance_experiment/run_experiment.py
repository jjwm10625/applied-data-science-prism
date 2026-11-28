"""전처리 결과에서 실험 58개 모델을 재현·검증·예측하는 실행 코드입니다."""

import argparse
import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from xgboost import XGBClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "models"))
from common import Y, user_weights
from features import build_experiment_features

DEFAULT_RESULTS = ROOT / "processed_kst/performance_experiment"
CONFIG_PATH = Path(__file__).with_name("config.json")


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_model(directory):
    directory = Path(directory).resolve()
    metadata = json.loads((directory / "experiment.json").read_text(encoding="utf-8"))
    for component in metadata["components"]:
        path = directory / component["model_file"]
        if file_hash(path) != component["model_sha256"]:
            raise ValueError(f"모델 파일이 변경됐습니다: {path}")
    for package, version in metadata["packages"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"검증된 패키지 버전과 다릅니다: {package}")
    return directory, metadata


def read_configuration():
    """공유할 설정만 읽습니다. 로컬 학습 모델이 없어도 재학습할 수 있습니다."""
    metadata = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    for package, version in metadata["packages"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"실험 패키지 버전과 다릅니다: {package}")
    return metadata


def make_model(name, seed, metadata):
    parameters = dict(metadata["fixed_parameters"][name])
    if name == "xgboost":
        return XGBClassifier(random_state=seed, **parameters)
    return CatBoostClassifier(random_seed=seed, **parameters)


def load_data(metadata, end_date, check_hashes=True):
    csv = ROOT / "processed_kst/churn_features.csv"
    daily_path = ROOT / "processed_kst/daily_activity.parquet"
    if check_hashes and (file_hash(csv) != metadata["data_sha256"] or file_hash(daily_path) != metadata["daily_sha256"]):
        raise ValueError("실험 실험에 사용한 전처리 데이터와 다릅니다.")
    source = pd.read_csv(csv, parse_dates=["reference_date"])
    source = source[source.reference_date <= pd.Timestamp(end_date)].copy()
    daily = pd.read_parquet(daily_path, columns=["user_id", "date", "event_count"])
    daily = daily[pd.to_datetime(daily.date) < pd.Timestamp(end_date)].copy()
    return source, daily


def predict_features(features, directory, metadata, validation_order=False):
    if list(features.columns) != metadata["feature_columns"]:
        raise ValueError("실험 피처 목록·순서가 다릅니다.")
    result = np.zeros(len(features), dtype=float)
    grouped = {"xgboost": [], "catboost": []}
    for component in metadata["components"]:
        model = make_model(component["model"], component["seed"], metadata)
        model.load_model(str(directory / component["model_file"]))
        probability = model.predict_proba(features)[:, 1]
        if validation_order:
            grouped[component["model"]].append(probability)
        else:
            # 원래 Test 평가의 자료형과 합산 순서까지 유지합니다.
            result += component["weight"] * probability
    if validation_order:
        for name, values in grouped.items():
            if values:
                result += metadata[f"{name}_weight"] * np.mean(np.asarray(values, dtype=np.float64), axis=0)
    return result


def verify(directory):
    directory, metadata = read_model(directory)
    evaluate_results(directory, metadata, compare_predictions=True)


def evaluate_results(directory, metadata, compare_predictions):
    common_hash = hashlib.sha256((ROOT / "models/common.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if common_hash != metadata["common_sha256"]:
        raise ValueError("팀 공통 코드가 실험 평가 이후 변경됐습니다.")
    source, daily = load_data(metadata, metadata["splits"]["test"][1])
    parts = {key: source[source.reference_date.between(*dates)].copy()
             for key, dates in metadata["splits"].items()}
    reference = pd.concat(parts.values())
    print("전처리 결과에서 실험 58개 피처를 재구성합니다.", flush=True)
    full = build_experiment_features(source, reference, daily, metadata["train_prior"], metadata["recency_fill"])
    for key in ["train", "val"]:
        values = pd.util.hash_pandas_object(full.loc[parts[key].index], index=True).to_numpy()
        if hashlib.sha256(values.tobytes()).hexdigest() != metadata["expected_input_sha256"][key]:
            raise ValueError(f"기존 실험 입력 값과 다릅니다: {key}")
    outputs = {}
    for key in ["val", "test"]:
        probability = predict_features(full.loc[parts[key].index], directory, metadata, validation_order=key == "val")
        expected = None
        if compare_predictions and key == "val":
            with np.load(directory / "predictions/validation.npz", allow_pickle=False) as archive:
                expected = archive["val_probability"]
                if not np.array_equal(archive["val_y"], parts[key][Y]):
                    raise ValueError("Validation 라벨 정렬 오류")
                if not np.array_equal(archive["val_user"], parts[key].user_id.astype(str).to_numpy(dtype=str)):
                    raise ValueError("Validation 사용자 정렬 오류")
        elif compare_predictions:
            expected_frame = pd.read_parquet(directory / "predictions/test.parquet")
            if not expected_frame.index.equals(parts[key].index):
                raise ValueError("Test 인덱스 정렬 오류")
            for column in ["user_id", "reference_date", Y]:
                if not np.array_equal(expected_frame[column], parts[key][column]):
                    raise ValueError(f"Test 관측 정렬 오류: {column}")
            expected = expected_frame.churn_probability.to_numpy()
        if expected is not None and not np.allclose(probability, expected, rtol=0, atol=1e-12):
            raise ValueError(f"실험 예측이 달라졌습니다: {key}")
        auc = float(roc_auc_score(parts[key][Y], probability))
        ap = float(average_precision_score(parts[key][Y], probability))
        if not np.isclose(auc, metadata["reference_metrics"][key]["AUC"], rtol=0, atol=1e-12):
            raise ValueError(f"실험 AUC 불일치: {key}")
        if not np.isclose(ap, metadata["reference_metrics"][key]["AP"], rtol=0, atol=1e-12):
            raise ValueError(f"실험 AP 불일치: {key}")
        if not compare_predictions:
            prediction_directory = directory / "predictions"
            prediction_directory.mkdir(exist_ok=True)
            if key == "val":
                with (prediction_directory / "validation.npz").open("wb") as stream:
                    np.savez_compressed(stream, val_user=parts[key].user_id.astype(str).to_numpy(dtype=str),
                        val_date=parts[key].reference_date.astype(str).to_numpy(dtype=str),
                        val_y=parts[key][Y].to_numpy(), val_probability=probability)
            else:
                prediction = parts[key][["user_id", "reference_date", Y]].copy()
                prediction["churn_probability"] = probability
                prediction.to_parquet(prediction_directory / "test.parquet")
        outputs[key] = {"rows": len(parts[key]), "AUC": auc, "AP": ap,
                        "max_probability_difference": float(np.max(np.abs(probability - expected))) if expected is not None else None}
        print(f"{key}: AUC={auc:.12f}, AP={ap:.12f}, 예측 일치 PASS", flush=True)
    report = {"status": "PASS", "predictions_unchanged": True if compare_predictions else None,
              "reference_metrics_match": True, "metrics": outputs,
              "code_sha256": {p.name: file_hash(p) for p in Path(__file__).parent.glob("*.py")}}
    metadata["verification"] = report
    previous = metadata.get("metrics", {})
    metadata["metrics"] = {key: {**previous.get(key, {}), **value} for key, value in outputs.items()}
    (directory / "experiment.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print("독립 실험 파이프라인 검증 완료", flush=True)


def train(destination):
    metadata = read_configuration()
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError("기존 모델을 덮어쓰지 않습니다. 새 출력 경로를 지정하세요.")
    source, daily = load_data(metadata, metadata["splits"]["train"][1])
    train_rows = source[source.reference_date.between(*metadata["splits"]["train"])].copy()
    prior = float(train_rows[Y].mean())
    fill = float(train_rows.loc[train_rows.recency_days <= 28, "recency_days"].mean())
    if prior != metadata["train_prior"] or fill != metadata["recency_fill"]:
        raise ValueError("원래 Train 통계와 다릅니다.")
    features = build_experiment_features(source, train_rows, daily, prior, fill)
    if list(features.columns) != metadata["feature_columns"]:
        raise ValueError("학습 피처 순서 오류")
    weights = user_weights(train_rows)
    destination.mkdir(parents=True)
    (destination / "models").mkdir()
    for component in metadata["components"]:
        name, seed = component["model"], component["seed"]
        print(f"고정 설정 재학습: {name}, seed {seed}", flush=True)
        model = make_model(name, seed, metadata)
        model.fit(features, train_rows[Y], sample_weight=weights)
        model.save_model(str(destination / component["model_file"]))
        component["model_sha256"] = file_hash(destination / component["model_file"])
    (destination / "experiment.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"재학습 완료: {destination} / 고정 평가 기준을 재현합니다.", flush=True)
    evaluate_results(destination, metadata, compare_predictions=False)


def predict_date(directory, date, output):
    directory, metadata = read_model(directory)
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("기존 예측 파일을 덮어쓰지 않습니다.")
    source, daily = load_data(metadata, date)
    reference = source[source.reference_date.eq(pd.Timestamp(date))].copy()
    if reference.empty:
        raise ValueError("전처리 데이터에 해당 기준일이 없습니다.")
    features = build_experiment_features(source, reference, daily, metadata["train_prior"], metadata["recency_fill"])
    result = reference[["user_id", "reference_date"]].copy()
    result["churn_probability"] = predict_features(features, directory, metadata)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".parquet":
        result.to_parquet(output)
    elif output.suffix.lower() == ".csv":
        result.to_csv(output, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("출력 파일은 .csv 또는 .parquet으로 지정하세요.")
    print(f"기준일 {date}, 사용자 {len(result):,}명 예측 저장: {output}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["verify", "train", "predict"])
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--date")
    args = parser.parse_args()
    if args.command == "verify":
        verify(args.model_dir)
    elif args.command == "train":
        if args.out is None:
            parser.error("train에는 --out 새 폴더가 필요합니다.")
        train(args.out)
    else:
        if args.date is None or args.out is None:
            parser.error("predict에는 --date와 --out이 필요합니다.")
        predict_date(args.model_dir, args.date, args.out)


if __name__ == "__main__":
    main()
