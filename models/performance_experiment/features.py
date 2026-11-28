"""?? 58? ??: ? ?? ?? ??? ?? ?? ?? ??? ?????."""

import numpy as np
import pandas as pd

from common import build_features

HISTORY_COLUMNS = [
    "hist_churn", "hist_label_mean", "last_label", "hist_n", "has_hist",
    "hist_act", "hist_ses", "dev_act", "dev_ses", "has_base",
]

def prefix_sum(values):
    return np.r_[0.0, np.cumsum(values, dtype=float)]

def build_history_features(data, window, train_prior, smoothing=5.0):
    """날짜로 구간을 검색하며, 없는 날짜를 다른 행으로 대체하지 않습니다.

    라벨 구간: [t-window, t-8]
    기준선 행 구간: [t-window+7, t-1]
    과거 행이 없을 때의 채움값은 문서 정의를 따릅니다.
    """
    if window not in [7, 14, 21, 28]:
        raise ValueError("지원 관찰 기간은 7·14·21·28일입니다.")
    if not 0 <= train_prior <= 1 or smoothing <= 0:
        raise ValueError("Train 사전 이탈률과 완화 계수를 확인하세요.")
    required = ["user_id", "reference_date", "churn_label", "active_days_7d", "session_count_7d"]
    if data[required].isna().any().any():
        raise ValueError("필수 입력 컬럼에 결측값이 있습니다.")
    if not data["churn_label"].isin([0, 1]).all():
        raise ValueError("이탈 라벨은 0 또는 1이어야 합니다.")
    if (data[["active_days_7d", "session_count_7d"]] < 0).any().any():
        raise ValueError("활동량은 음수일 수 없습니다.")
    dates = pd.to_datetime(data["reference_date"])
    if not dates.eq(dates.dt.normalize()).all():
        raise ValueError("기준일은 자정으로 정규화된 날짜여야 합니다.")
    # 원본 인덱스·행 순서를 유지하기 위한 위치 번호입니다.
    work = data[required].copy().reset_index(drop=True)
    work["reference_date"] = dates.to_numpy()
    work["position"] = np.arange(len(work))
    if work.duplicated(["user_id", "reference_date"]).any():
        raise ValueError("사용자·기준일 중복이 있습니다.")
    output = np.zeros((len(work), len(HISTORY_COLUMNS)), dtype=float)
    for _, group in work.groupby("user_id", sort=False):
        group = group.sort_values("reference_date", kind="stable")
        positions = group["position"].to_numpy()
        day = group["reference_date"].to_numpy(dtype="datetime64[D]").astype(np.int64)
        labels = group["churn_label"].to_numpy(dtype=float)
        act = group["active_days_7d"].to_numpy(dtype=float)
        sessions = np.log1p(group["session_count_7d"].to_numpy(dtype=float))

        left = np.searchsorted(day, day - window, side="left")
        right = np.searchsorted(day, day - 8, side="right")
        # 7일 버전은 두 경계가 역전되므로 빈 구간으로 처리합니다.
        right = np.maximum(right, left)
        count = right - left
        label_sum = prefix_sum(labels)[right] - prefix_sum(labels)[left]
        has_hist = count > 0
        mean = np.full(len(group), train_prior, dtype=float)
        np.divide(label_sum, count, out=mean, where=has_hist)
        last = np.full(len(group), train_prior, dtype=float)
        last[has_hist] = labels[right[has_hist] - 1]

        base_left = np.searchsorted(day, day - window + 7, side="left")
        base_right = np.searchsorted(day, day - 1, side="right")
        base_right = np.maximum(base_right, base_left)
        base_count = base_right - base_left
        has_base = base_count > 0
        hist_act = np.zeros(len(group))
        hist_ses = np.zeros(len(group))
        np.divide(prefix_sum(act)[base_right] - prefix_sum(act)[base_left],
                  base_count, out=hist_act, where=has_base)
        np.divide(prefix_sum(sessions)[base_right] - prefix_sum(sessions)[base_left],
                  base_count, out=hist_ses, where=has_base)
        output[positions] = np.column_stack([
            (label_sum + smoothing * train_prior) / (count + smoothing),
            mean, last, np.log1p(count), has_hist.astype(float),
            hist_act, hist_ses,
            np.where(has_base, act - hist_act, 0.0),
            np.where(has_base, sessions - hist_ses, 0.0),
            has_base.astype(float),
        ])
    if not np.isfinite(output).all():
        raise ValueError("이력 피처에 결측 또는 무한대가 있습니다.")
    return pd.DataFrame(output, index=data.index, columns=HISTORY_COLUMNS)

LONG_COLUMNS = [
    "matured_rate_56d", "matured_count_log_56d",
    "matured_rate_84d", "matured_count_log_84d",
    "matured_rate_all", "matured_count_log_all",
    "matured_recent_minus_all", "known_churn_run_log",
    "last_known_nonchurn_age_log", "has_known_nonchurn",
]

def build_long_history(data, train_prior, smoothing=5.0):
    """라벨은 reference_date <= t-8만 사용하며 누락 날짜를 보간하지 않습니다."""
    if not 0 <= train_prior <= 1 or smoothing <= 0:
        raise ValueError("Train 사전 비율과 완화 계수를 확인하세요.")
    required = ["user_id", "reference_date", "churn_label"]
    if data[required].isna().any().any() or not data.churn_label.isin([0, 1]).all():
        raise ValueError("필수 이력 입력 오류")
    work = data[required].copy().reset_index(drop=True)
    work["reference_date"] = pd.to_datetime(work.reference_date)
    if (not work.reference_date.eq(work.reference_date.dt.normalize()).all()
            or work.duplicated(["user_id", "reference_date"]).any()):
        raise ValueError("사용자·기준일 중복 또는 날짜 정규화 오류")
    work["position"] = np.arange(len(work))
    output = np.zeros((len(work), len(LONG_COLUMNS)))
    for _, frame in work.groupby("user_id", sort=False):
        frame = frame.sort_values("reference_date", kind="stable")
        day = frame.reference_date.to_numpy(dtype="datetime64[D]").astype(np.int64)
        labels = frame.churn_label.to_numpy(dtype=float)
        prefix = np.r_[0., np.cumsum(labels)]
        right = np.searchsorted(day, day - 8, side="right")
        values = []
        for lookback in [56, 84]:
            left = np.searchsorted(day, day - lookback, side="left")
            count = right - left
            values.extend([(prefix[right] - prefix[left] + smoothing * train_prior) / (count + smoothing),
                           np.log1p(count)])
        all_rate = (prefix[right] + smoothing * train_prior) / (right + smoothing)
        left_28 = np.searchsorted(day, day - 28, side="left")
        recent_rate = (prefix[right] - prefix[left_28] + smoothing * train_prior) / (right - left_28 + smoothing)
        # 달력 일수가 아니라 실제로 존재하는 확정 라벨 행의 연속 수입니다.
        last_zero = np.maximum.accumulate(np.where(labels == 0, np.arange(len(labels)), -1))
        safe = np.maximum(right - 1, 0)
        zero_position = np.where(right > 0, last_zero[safe], -1)
        has_zero = zero_position >= 0
        run = np.where(right > 0, right - zero_position - 1, 0)
        zero_age = np.where(has_zero, day - day[np.maximum(zero_position, 0)], 0)
        values.extend([all_rate, np.log1p(right), recent_rate - all_rate,
                       np.log1p(run), np.log1p(zero_age), has_zero.astype(float)])
        output[frame.position.to_numpy()] = np.column_stack(values)
    if not np.isfinite(output).all():
        raise ValueError("장기 이력 피처에 유한하지 않은 값이 있습니다.")
    return pd.DataFrame(output, columns=LONG_COLUMNS, index=data.index)


CONTINUITY_COLUMNS = ["longest_active_run", "longest_inactive_run", "active_run_count", "observed_span_days"]


def build_continuity(reference, daily):
    """최근 28일 연속 패턴 4개만 계산하며 당일·미래 활동은 제외합니다."""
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
    output = np.zeros((len(work), 4), dtype=float)
    counts = np.zeros(len(work), dtype=int)
    for user, group in work.groupby("user_id", sort=False):
        activity = lookup.get(user, np.array([], dtype=np.int64))
        if not len(activity):
            continue
        targets = group.reference_date.to_numpy(dtype="datetime64[D]").astype(np.int64)
        lefts = np.searchsorted(activity, targets - 28, side="left")
        rights = np.searchsorted(activity, targets, side="left")
        for position, target, left, right in zip(group.position, targets, lefts, rights):
            past = activity[left:right]
            counts[position] = len(past)
            start = max(target - 28, activity[0])
            span = max(0, target - start)
            if not span:
                continue
            if len(past):
                boundaries = np.r_[0, np.flatnonzero(np.diff(past) > 1) + 1, len(past)]
                longest_active = int(np.diff(boundaries).max())
                run_count = len(boundaries) - 1
                longest_inactive = int((np.diff(np.r_[start - 1, past, target]) - 1).max())
            else:
                longest_active, longest_inactive, run_count = 0, span, 0
            output[position] = [longest_active, longest_inactive, run_count, span]
    return (pd.DataFrame(output, index=reference.index, columns=CONTINUITY_COLUMNS),
            pd.Series(counts, index=reference.index, name="audit_active_days_28d"))


def build_experiment_features(source, reference, daily, train_prior, recency_fill):
    """전처리 결과에서 실험 입력 34+10+4+10개를 같은 순서로 만듭니다."""
    history = build_history_features(source, 28, train_prior)
    long_history = build_long_history(source, train_prior)
    continuity, counts = build_continuity(reference, daily)
    if not np.array_equal(counts.to_numpy(), reference.active_days_28d.to_numpy()):
        raise ValueError("원본 28일 활동일 수와 계산 결과가 다릅니다.")
    features = pd.concat([build_features(reference, 28, recency_fill), history.loc[reference.index],
                          continuity, long_history.loc[reference.index]], axis=1)
    if (features.shape[1] != 58 or len(set(features.columns)) != 58
            or not features.index.equals(reference.index) or not np.isfinite(features.to_numpy()).all()):
        raise ValueError("실험 피처 수·순서·유한값 오류")
    return features
