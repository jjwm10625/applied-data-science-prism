"""알림 발송 대상 판정 CSV 추출 (최종 모델: XGBoost, 기본 28일 버전)
실행: python export_notification_targets.py churn_features.csv out_dir [--notif notification_features_weekday.csv]
                                              [--start 2026-06-08] [--version 28]
- Train으로만 학습한 XGBoost(시드 5개)의 평균 예측 확률을 사용하고,
  임계값은 Validation에서 Youden 지수가 최대가 되는 값 하나를 모든 날짜에 동일하게 적용한다.
- --start 이후의 모든 기준일(행)에 대해 이탈 확률과 발송 여부(send_flag)를 계산한다.
출력
  out_dir/notification_targets_daily_all.csv        전체 사용자(send_flag 0/1 모두), 구간·실제 이탈 포함
  out_dir/by_date/notification_targets_YYYY-MM-DD.csv  날짜별 발송 대상(send_flag=1)만
--notif 를 주면 선호 시간·요일·기능 컬럼(preferred_*, *_share)을 (user_id, reference_date)로 붙인다. 없으면 생략.
"""
import argparse
import os
import numpy as np
import pandas as pd
from xgboost import XGBClassifier
import common
from common import Y, SPLIT, SEEDS, load, build_features, build_history, best_threshold, user_weights

LABEL_CUTOFF = pd.Timestamp(SPLIT["test"][1])           # 이 날짜까지만 라벨이 확정된 값
NOTIF_COLS = ["preferred_hour", "preferred_weekday", "preferred_feature",
              "preferred_hour_share", "preferred_weekday_share", "preferred_feature_share"]


def make_model(seed):
    return XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                         colsample_bytree=0.8, min_child_weight=20, tree_method="hist",
                         n_jobs=-1, random_state=seed, verbosity=0)


def section(d):
    """기준일이 어느 평가 구간에 속하는지"""
    out = pd.Series("gap(미사용)", index=d.index)
    for name, (a, b) in SPLIT.items():
        out[(d.reference_date >= a) & (d.reference_date <= b)] = name
    out[d.reference_date > LABEL_CUTOFF] = "test이후(라벨 미확정)"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("out_dir")
    ap.add_argument("--notif", default=None)
    ap.add_argument("--start", default=SPLIT["val"][0])
    ap.add_argument("--version", type=int, default=28)
    a = ap.parse_args()
    N = a.version

    part = load(a.csv)
    full = common._FULL["df"]
    tr, va = part["train"], part["val"]

    # 1) 학습: Train만, 시드 5개
    Xtr, Xva, _, sw = common.prepare(part, N)
    models = []
    for s in SEEDS:
        m = make_model(s)
        m.fit(Xtr, tr[Y], sample_weight=sw)
        models.append(m)
        print(f"학습 완료 seed{s}", flush=True)

    # 2) 임계값: Validation 평균 확률의 Youden
    pv = np.mean([m.predict_proba(Xva)[:, 1] for m in models], axis=0)
    th = float(best_threshold(va[Y].values, pv))
    print(f"임계값(Youden, Val): {th:.4f}")

    # 3) 예측: --start 이후 모든 행 (Validation·gap·Test·Test 이후)
    d = full[full.reference_date >= a.start].copy()
    fill = tr.loc[tr.recency_days <= N, "recency_days"].mean()
    X = build_features(d, N, fill)
    if N > 7:
        H = build_history(full, N, prior=tr[Y].mean())
        X = pd.concat([X, H.loc[d.index]], axis=1)
    X = X[Xtr.columns]
    p = np.mean([m.predict_proba(X)[:, 1] for m in models], axis=0)

    first = full.groupby("user_id").reference_date.transform("min")
    out = pd.DataFrame({
        "user_id": d.user_id.values,
        "reference_date": d.reference_date.dt.strftime("%Y-%m-%d").values,
        "churn_prob": np.round(p, 4),
        "version": f"{N}일",
        "threshold": round(th, 4),
        "send_flag": (p >= th).astype(int),
    })
    grp = out.groupby("reference_date")["churn_prob"]
    out["risk_rank"] = grp.rank(method="first", ascending=False).astype(int)
    out["risk_percentile"] = (out.risk_rank / grp.transform("size") * 100).round(1)
    out["tenure_days"] = (d.reference_date - first.loc[d.index]).dt.days.values
    out["recency_days"] = d.recency_days.values
    out["구간"] = section(d).values
    out["actual_churn"] = np.where(d.reference_date <= LABEL_CUTOFF, d[Y], np.nan)
    out = out.sort_values(["reference_date", "risk_rank"]).reset_index(drop=True)

    # 4) 알림 개인화 정보(선택)
    if a.notif:
        nf = pd.read_csv(a.notif, usecols=["user_id", "reference_date"] + NOTIF_COLS)
        nf["reference_date"] = pd.to_datetime(nf.reference_date).dt.strftime("%Y-%m-%d")
        out = out.merge(nf, on=["user_id", "reference_date"], how="left")

    os.makedirs(os.path.join(a.out_dir, "by_date"), exist_ok=True)
    out.to_csv(os.path.join(a.out_dir, "notification_targets_daily_all.csv"), index=False, encoding="utf-8-sig")
    send = out[out.send_flag == 1].drop(columns=["구간", "actual_churn"])
    for day, g in send.groupby("reference_date"):
        g.to_csv(os.path.join(a.out_dir, "by_date", f"notification_targets_{day}.csv"),
                 index=False, encoding="utf-8-sig")
    print(f"전체 {len(out):,}행, 날짜 {out.reference_date.nunique()}개, 발송 대상 {len(send):,}행 "
          f"(위험군 비율 {out.send_flag.mean():.1%}) -> {a.out_dir}")


if __name__ == "__main__":
    main()
