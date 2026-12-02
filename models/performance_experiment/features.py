"""Strict N-day features; no lifetime history or first-observed-date input."""

import numpy as np
import pandas as pd

from common import build_features, DAYS, COUNTS

HISTORY_COLUMNS = [
    "hist_churn", "last_label", "hist_n",
    "hist_act", "hist_ses", "dev_act", "dev_ses", "has_base",
]


def build_bounded_history(reference, daily, window, train_prior, smoothing=5.0):
    """Reconstruct past outcomes and baselines solely from each N-day activity grid.

    A historical reference is eligible only after activity observed inside this
    same grid. Historical CSV labels and their 28-day eligibility are not used.
    """
    if window not in (14, 21, 28) or not 0 <= train_prior <= 1 or smoothing <= 0:
        raise ValueError("Invalid bounded-history settings")
    required = ["user_id", "date", "event_count", "session_count"]
    days = daily[required].copy()
    if days.isna().any().any() or not days.event_count.gt(0).all():
        raise ValueError("Invalid daily activity")
    if not np.isfinite(days.session_count).all() or (days.session_count < 0).any():
        raise ValueError("Invalid daily sessions")
    days["user_id"] = days.user_id.astype(str)
    days["date"] = pd.to_datetime(days.date)
    if (days.duplicated(["user_id", "date"]).any()
            or not days.date.eq(days.date.dt.normalize()).all()):
        raise ValueError("Duplicate or unnormalized activity dates")
    work = reference[["user_id", "reference_date"]].copy().reset_index(drop=True)
    work["user_id"] = work.user_id.astype(str)
    work["position"] = np.arange(len(work))
    lookup = {}
    for user, group in days.groupby("user_id", sort=False):
        group = group.sort_values("date")
        lookup[user] = (group.date.to_numpy(dtype="datetime64[D]").astype(np.int64),
                        group.session_count.to_numpy(dtype=float))
    output = np.zeros((len(work), len(HISTORY_COLUMNS)), dtype=float)
    for user, group in work.groupby("user_id", sort=False):
        targets = group.reference_date.to_numpy(dtype="datetime64[D]").astype(np.int64)
        grid = targets[:, None] - window + np.arange(window)
        active = np.zeros(grid.shape, dtype=float)
        sessions = np.zeros(grid.shape, dtype=float)
        dates, values = lookup.get(user, (np.array([], dtype=np.int64), np.array([], dtype=float)))
        if len(dates):
            positions = np.searchsorted(dates, grid)
            safe = np.minimum(positions, len(dates)-1)
            matches = (positions < len(dates)) & (dates[safe] == grid)
            active[matches] = 1
            sessions[matches] = values[safe[matches]]
        pa = np.column_stack([np.zeros(len(group)), np.cumsum(active, axis=1)])
        ps = np.column_stack([np.zeros(len(group)), np.cumsum(sessions, axis=1)])
        # Reference offsets 0..N-8; every outcome day is inside the N-day grid.
        references = np.arange(window-7)
        eligible = pa[:, references] > 0
        labels = (pa[:, references+8]-pa[:, references+1]) == 0
        count = eligible.sum(axis=1)
        rate = ((labels & eligible).sum(axis=1)+smoothing*train_prior)/(count+smoothing)
        last = np.where(count > 0, labels[:, -1].astype(float), train_prior)
        # A complete seven-day baseline must start on/after the grid's left edge.
        bases = np.arange(7, window)
        base_eligible = pa[:, bases] > 0
        base_count = base_eligible.sum(axis=1)
        has_base = base_count > 0
        activity_7d = pa[:, bases]-pa[:, bases-7]
        sessions_7d = np.log1p(ps[:, bases]-ps[:, bases-7])
        hist_act = np.divide((activity_7d*base_eligible).sum(axis=1), base_count,
                             out=np.zeros(len(group)), where=has_base)
        hist_ses = np.divide((sessions_7d*base_eligible).sum(axis=1), base_count,
                             out=np.zeros(len(group)), where=has_base)
        current_act = pa[:, -1]-pa[:, -8]
        current_sessions = ps[:, -1]-ps[:, -8]
        current_ses = np.log1p(current_sessions)
        selected = reference.iloc[group.position.to_numpy()]
        for column, values_to_check in (("active_days_7d", current_act),
                                        ("session_count_7d", current_sessions)):
            if column in selected and not np.allclose(selected[column], values_to_check, rtol=0, atol=1e-10):
                raise ValueError(f"Raw N-day grid does not match current {column}")
        output[group.position.to_numpy()] = np.column_stack([
            rate, last, np.log1p(count), hist_act, hist_ses,
            np.where(has_base, current_act-hist_act, 0.0),
            np.where(has_base, current_ses-hist_ses, 0.0), has_base.astype(float)])
    return pd.DataFrame(output, index=reference.index, columns=HISTORY_COLUMNS)

CONTINUITY_COLUMNS = ["longest_active_run", "longest_inactive_run", "active_run_count"]


def build_continuity(reference, daily, window=28):
    """[t-N, t-1] 안의 활동으로만 연속 패턴 3개를 계산합니다."""
    if window not in (7, 14, 21, 28):
        raise ValueError("관찰 기간은 7·14·21·28일입니다.")
    work = reference[["user_id", "reference_date"]].copy().reset_index(drop=True)
    days = daily[["user_id", "date", "event_count"]].copy()
    if work.isna().any().any() or days.isna().any().any() or not days.event_count.gt(0).all():
        raise ValueError("기준일·활동 데이터의 필수 값 오류")
    for frame, column in [(work, "reference_date"), (days, "date")]:
        frame["user_id"] = frame.user_id.astype(str)
        frame[column] = pd.to_datetime(frame[column])
        if not frame[column].eq(frame[column].dt.normalize()).all() or frame.duplicated(["user_id", column]).any():
            raise ValueError("사용자·날짜 중복 또는 날짜 정규화 오류")
    work["position"] = np.arange(len(work))
    lookup = {key: np.sort(group.date.to_numpy(dtype="datetime64[D]").astype(np.int64))
              for key, group in days.groupby("user_id", sort=False)}
    output = np.zeros((len(work), 3), dtype=float)
    output[:, 1] = window
    counts = np.zeros(len(work), dtype=int)
    for user, group in work.groupby("user_id", sort=False):
        activity = lookup.get(user, np.array([], dtype=np.int64))
        if not len(activity):
            continue
        targets = group.reference_date.to_numpy(dtype="datetime64[D]").astype(np.int64)
        lefts = np.searchsorted(activity, targets - window, side="left")
        rights = np.searchsorted(activity, targets, side="left")
        for position, target, left, right in zip(group.position, targets, lefts, rights):
            past = activity[left:right]
            counts[position] = len(past)
            start = target - window
            if len(past):
                boundaries = np.r_[0, np.flatnonzero(np.diff(past) > 1) + 1, len(past)]
                longest_active = int(np.diff(boundaries).max())
                run_count = len(boundaries) - 1
                longest_inactive = int((np.diff(np.r_[start - 1, past, target]) - 1).max())
            else:
                longest_active, longest_inactive, run_count = 0, window, 0
            output[position] = [longest_active, longest_inactive, run_count]
    return (pd.DataFrame(output, index=reference.index, columns=CONTINUITY_COLUMNS),
            pd.Series(counts, index=reference.index, name=f"audit_active_days_{window}d"))


def feature_columns(window):
    if window not in (7, 14, 21, 28):
        raise ValueError("관찰 기간은 7·14·21·28일입니다.")
    columns = []
    for block in range(7, window + 1, 7):
        columns.extend(f"{name}_{block}b" for name in DAYS + COUNTS)
        columns.append(f"learning_ratio_{block}")
    columns.extend(["recency_윈도우밖", "recency_log"])
    if window >= 14:
        columns.extend(HISTORY_COLUMNS)
    return columns + CONTINUITY_COLUMNS


def build_experiment_features(source, reference, daily, train_prior, recency_fill, window=28):
    """N일 행동·N일 내 확정 이력·N일 내 개인 기준선·N일 연속 패턴입니다."""
    columns = feature_columns(window)
    continuity, counts = build_continuity(reference, daily, window)
    if not np.array_equal(counts.to_numpy(), reference[f"active_days_{window}d"].to_numpy()):
        raise ValueError(f"원본 {window}일 활동일 수와 계산 결과가 다릅니다.")
    blocks = [build_features(reference, window, recency_fill)]
    # 7일 안에는 7일 예측 라벨이 확정된 과거 기준일이 없습니다.
    # 개인 기준선 역시 완전한 과거 7일 창을 확보할 수 없어 사용하지 않습니다.
    if window >= 14:
        history = build_bounded_history(reference, daily, window, train_prior)
        blocks.append(history)
    blocks.append(continuity)
    features = pd.concat(blocks, axis=1)
    if (list(features.columns) != columns or not features.index.equals(reference.index)
            or not np.isfinite(features.to_numpy()).all()):
        raise ValueError("피처 목록·순서·유한값 오류")
    return features
