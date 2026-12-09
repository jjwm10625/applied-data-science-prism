"""공통 모듈: 데이터 로드·시간순 분할, 피처 생성(과거 이탈 기록 포함), 임계값(Youden), 평가 (모든 모델 스크립트가 사용)"""
import numpy as np
import pandas as pd
from sklearn.metrics import (roc_auc_score, average_precision_score, f1_score, accuracy_score,
                             balanced_accuracy_score, precision_score, recall_score, brier_score_loss, roc_curve)

Y = "churn_label"
WINDOWS = [7, 14, 21, 28]
SEEDS = [0, 1, 2, 3, 4]
DAYS = ["active_days", "learning_days"]
COUNTS = ["diary_count", "vocabulary_count", "pronunciation_count", "social_count", "session_count"]
# 제외: event_count(기록 방식에 민감), app_usage_days(active_days와 거의 동일), entry_days(학습 구간에 값 없음)
SPLIT = {                                   # 경계마다 7일 purge
    "train": ("2026-01-01", "2026-05-24"),
    "val":   ("2026-06-08", "2026-07-08"),
    "test":  ("2026-07-23", "2026-10-12"),
}


_FULL = {}          # 전체 데이터 (과거 이탈 기록은 분할 경계를 넘는 과거 행이 필요해서 보관)
LAG, SMOOTH = 8, 5  # 라벨은 t'+7 <= t-1 이어야 확정되므로 기준일 t 기준 t-8 이전 행만 사용 / 보정 강도
HIST_COLS = ["hist_churn", "hist_label_mean", "last_label", "hist_n", "has_hist",
             "hist_act", "hist_ses", "dev_act", "dev_ses", "has_base"]


def load(csv_path):
    df = pd.read_csv(csv_path, parse_dates=["reference_date"])
    _FULL["df"] = df
    return {k: df[(df.reference_date >= a) & (df.reference_date <= b)].copy() for k, (a, b) in SPLIT.items()}


def build_history(df, N, prior):
    """사용자 과거 이탈 기록 + 개인 기준선 (10개). 'N일 버전은 기준일 t 직전 N일 안의 정보만' 규칙을 지킨다.
    - 과거 이탈 기록: 같은 사용자의 행 t' in [t-N, t-8] 의 라벨 (t'의 라벨은 t'+1..t'+7 접속 여부이므로 t'+7 <= t-1 이어야 확정)
    - 개인 기준선  : 같은 사용자의 행 t' in [t-N+7, t-1] 의 7일 활동일 수·세션 수 평균
    prior = Train 평균 이탈률 (관측 수가 적을 때 이 값 쪽으로 보정)"""
    day = (df.reference_date - df.reference_date.min()).dt.days.values
    act = df["active_days_7d"].values.astype(float)
    ses = np.log1p(df["session_count_7d"].values.astype(float))
    lab = df[Y].values.astype(float)
    out = {k: np.zeros(len(df)) for k in HIST_COLS}
    for idx in df.groupby("user_id").indices.values():
        idx = idx[np.argsort(day[idx])]
        d, L = day[idx], lab[idx]
        cl = np.r_[0.0, np.cumsum(L)]
        ca, cs = np.r_[0.0, np.cumsum(act[idx])], np.r_[0.0, np.cumsum(ses[idx])]
        # 과거 이탈 기록: t' in [t-N, t-LAG]
        hi = np.searchsorted(d, d - LAG, side="right")
        lo = np.minimum(np.searchsorted(d, d - N, side="left"), hi)
        n = (hi - lo).astype(float)
        s = np.where(n > 0, cl[hi] - cl[lo], 0.0)
        out["hist_churn"][idx] = (s + SMOOTH * prior) / (n + SMOOTH)
        out["hist_label_mean"][idx] = np.where(n > 0, s / np.maximum(n, 1), prior)
        out["last_label"][idx] = np.where(n > 0, L[np.maximum(hi - 1, 0)], prior)
        out["hist_n"][idx] = np.log1p(n)
        out["has_hist"][idx] = (n > 0).astype(int)
        # 개인 기준선: t' in [t-N+7, t-1]
        hb = np.searchsorted(d, d - 1, side="right")
        lb = np.minimum(np.searchsorted(d, d - N + 7, side="left"), hb)
        nb = (hb - lb).astype(float)
        ok = nb > 0
        ma = np.where(ok, (ca[hb] - ca[lb]) / np.maximum(nb, 1), 0.0)
        ms = np.where(ok, (cs[hb] - cs[lb]) / np.maximum(nb, 1), 0.0)
        out["hist_act"][idx], out["hist_ses"][idx] = ma, ms
        out["dev_act"][idx] = np.where(ok, act[idx] - ma, 0.0)
        out["dev_ses"][idx] = np.where(ok, ses[idx] - ms, 0.0)
        out["has_base"][idx] = ok.astype(int)
    return pd.DataFrame(out, index=df.index)


def block_value(d, col, w):
    """(w-7, w] 구간 값 = 누적(w) - 누적(w-7)"""
    cur = d[f"{col}_{w}d"]
    return cur if w == 7 else cur - d[f"{col}_{w - 7}d"]


def build_features(d, N, fill_rec):
    X = pd.DataFrame(index=d.index)
    for w in [x for x in WINDOWS if x <= N]:
        for c in DAYS + COUNTS:
            v = block_value(d, c, w)
            X[f"{c}_{w}b"] = np.log1p(v) if c in COUNTS else v
        act, lrn = block_value(d, "active_days", w), block_value(d, "learning_days", w)
        X[f"learning_ratio_{w}"] = np.where(act > 0, lrn / act.replace(0, np.nan), 0.0)
    r = d["recency_days"].where(d["recency_days"] <= N)          # N 초과 -> 결측
    X["recency_윈도우밖"] = r.isna().astype(int)
    X["recency_log"] = np.log1p(r).fillna(np.log1p(fill_rec))   # 채움값은 Train 평균
    return X


def prepare(part, N):
    """한 버전(N일)의 Train/Val/Test 피처와 학습 가중치"""
    tr, va, te = part["train"], part["val"], part["test"]
    fill = tr.loc[tr.recency_days <= N, "recency_days"].mean()
    Xtr, Xva, Xte = (build_features(d, N, fill) for d in (tr, va, te))
    if N > 7:   # 7일 버전은 규칙상 쓸 수 있는 과거 기록이 없어 기존 피처만 사용
        H = build_history(_FULL["df"], N, prior=tr[Y].mean())
        Xtr, Xva, Xte = (pd.concat([X, H.loc[d.index]], axis=1) for X, d in ((Xtr, tr), (Xva, va), (Xte, te)))
    return Xtr, Xva, Xte, user_weights(tr)


def user_weights(d, power=0.5):
    """사용자별 1/sqrt(n) 가중치 (n = 그 사용자의 행 수), 평균 1로 정규화"""
    n = d.groupby("user_id")["user_id"].transform("size")
    w = 1.0 / n ** power
    return (w * len(d) / w.sum()).values


def best_threshold(y, p):
    """Val에서 Youden 지수(재현율 + 특이도 - 1)가 최대인 임계값.
    (F1 최대 기준은 이탈 비율이 80.9%로 높아 약 91%를 위험군으로 분류해 쓰지 않음)"""
    fpr, tpr, th = roc_curve(y, p)
    return th[int(np.argmax(tpr - fpr))]


def prec_at(y, p, frac):
    k = int(len(p) * frac)
    return y[np.argsort(-p)[:k]].mean()


def evaluate(y, p, th):
    yh = (p >= th).astype(int)
    return dict(AUC=roc_auc_score(y, p), PR_AUC=average_precision_score(y, p),
                F1=f1_score(y, yh), Precision=precision_score(y, yh, zero_division=0),
                Recall=recall_score(y, yh), Accuracy=accuracy_score(y, yh),
                BalancedAcc=balanced_accuracy_score(y, yh), Brier=brier_score_loss(y, p),
                Specificity=((yh == 0) & (y == 0)).sum() / (y == 0).sum(), FlagRate=yh.mean(),
                Prec_top20=prec_at(y, p, 0.2), Prec_top10=prec_at(y, p, 0.1))


def run_model(model_name, make_model, csv_path, out_csv, seeds, scale=False, use_sample_weight=True):
    """모든 버전·시드에 대해 학습 -> Val 임계값 -> Test 평가. 결과 CSV와 예측 확률(npz) 저장"""
    import time
    from sklearn.preprocessing import StandardScaler
    part = load(csv_path)
    va, te = part["val"], part["test"]
    yv, y = va[Y].values, te[Y].values
    rows, preds = [], {}
    for N in WINDOWS:
        Xtr, Xva, Xte, sw = prepare(part, N)
        if scale:
            sc = StandardScaler().fit(Xtr)
            Xtr, Xva, Xte = sc.transform(Xtr), sc.transform(Xva), sc.transform(Xte)
        ps = []
        for s in seeds:
            t0 = time.time()
            m = make_model(s)
            m.fit(Xtr, part["train"][Y], sample_weight=sw if use_sample_weight else None)
            pv, pt = m.predict_proba(Xva)[:, 1], m.predict_proba(Xte)[:, 1]
            th = best_threshold(yv, pv)
            rows.append(dict(버전=f"{N}일", 모델=model_name, 시드=s, 임계값=round(float(th), 3), **evaluate(y, pt, th)))
            ps.append(pt)
            print(f"{N}일 {model_name} seed{s} AUC={rows[-1]['AUC']:.4f} PR-AUC={rows[-1]['PR_AUC']:.4f} "
                  f"F1={rows[-1]['F1']:.4f} ({time.time() - t0:.0f}s)", flush=True)
        preds[f"{N}"] = np.mean(ps, axis=0)
    res = pd.DataFrame(rows)
    res[res.select_dtypes("number").columns] = res.select_dtypes("number").round(4)
    res.to_csv(out_csv, index=False, encoding="utf-8-sig")
    np.savez(out_csv.replace(".csv", "_preds.npz"), y=y, user=te.user_id.values, **preds)
    print(res.groupby("버전")[["AUC", "PR_AUC", "Precision", "Recall", "Specificity", "FlagRate", "Prec_top20"]].mean().round(4).to_string())
    print(f"저장: {out_csv}")
