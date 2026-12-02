"""Boundary and invariant checks for strict N-day inference inputs."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models"))
sys.path.insert(0, str(ROOT / "models/performance_experiment"))
from common import DAYS, COUNTS
from features import build_experiment_features, build_bounded_history, build_continuity, feature_columns


class StrictWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dates = pd.date_range("2026-01-01", "2026-06-10")
        active = dates[np.arange(len(dates)) % 17 < 5]
        cls.daily = pd.DataFrame({"user_id": "a", "date": active, "event_count": 1, "session_count": 2})
        rows = []
        for date in pd.date_range("2026-02-01", "2026-05-31"):
            previous = active[active < date]
            row = {"user_id": "a", "reference_date": date,
                   "recency_days": (date - previous[-1]).days,
                   "churn_label": int(not ((active > date) & (active <= date + pd.Timedelta(days=7))).any())}
            for window in (7, 14, 21, 28):
                count = int(((active >= date-pd.Timedelta(days=window)) & (active < date)).sum())
                for name in DAYS + COUNTS:
                    row[f"{name}_{window}d"] = count if name in DAYS else count * 2
            rows.append(row)
        cls.source = pd.DataFrame(rows)
        cls.date = pd.Timestamp("2026-05-01")
        cls.reference = cls.source[cls.source.reference_date.eq(cls.date)]

    def build(self, window, source=None, daily=None, reference=None):
        return build_experiment_features(
            self.source if source is None else source,
            self.reference if reference is None else reference,
            self.daily if daily is None else daily, 0.7, 3.0, window)

    def test_window_specific_columns_and_removed_groups(self):
        for window, count in [(7, 13), (14, 29), (21, 37), (28, 45)]:
            with self.subTest(window=window):
                frame = self.build(window)
                self.assertEqual(frame.shape, (1, count))
                self.assertEqual(list(frame.columns), feature_columns(window))
                self.assertFalse(any(name.startswith("matured_") for name in frame))
                self.assertFalse(set(frame) & {"known_churn_run_log", "last_known_nonchurn_age_log",
                    "has_known_nonchurn", "observed_span_days", "hist_label_mean", "has_hist"})

    def test_removing_all_information_outside_window_does_not_change_inputs(self):
        for window in (7, 14, 21, 28):
            with self.subTest(window=window):
                source = self.source[self.source.reference_date.between(self.date-pd.Timedelta(days=window), self.date)]
                daily = self.daily[self.daily.date.between(self.date-pd.Timedelta(days=window), self.date-pd.Timedelta(days=1))]
                np.testing.assert_allclose(self.build(window), self.build(window, source, daily), rtol=0, atol=1e-12)

    def test_older_and_immature_labels_cannot_change_inputs(self):
        for window in (7, 14, 21, 28):
            source = self.source.copy()
            mask = ((source.reference_date < self.date-pd.Timedelta(days=window)) |
                    (source.reference_date > self.date-pd.Timedelta(days=8)))
            source.loc[mask, "churn_label"] = 1-source.loc[mask, "churn_label"]
            np.testing.assert_allclose(self.build(window), self.build(window, source), rtol=0, atol=1e-12)

    def test_matured_outcome_is_rebuilt_from_raw_days_inside_window(self):
        reference = self.reference[["user_id", "reference_date"]]
        daily = pd.DataFrame({"user_id": ["a"], "date": [self.date-pd.Timedelta(days=14)], "event_count": [1], "session_count": [2]})
        before = build_bounded_history(reference, daily, 14, 0.7)
        last_day = daily.assign(date=self.date-pd.Timedelta(days=1))
        after = build_bounded_history(reference, pd.concat([daily,last_day]), 14, 0.7)
        self.assertEqual(before.last_label.iloc[0], 1)
        self.assertEqual(after.last_label.iloc[0], 0)
        self.assertAlmostEqual(before.hist_n.iloc[0], np.log1p(6))
        self.assertAlmostEqual(before.hist_churn.iloc[0], (6+5*0.7)/11)

    def test_csv_history_row_eligibility_is_not_an_input(self):
        for window in (7,14,21,28):
            np.testing.assert_allclose(self.build(window), self.build(window, source=self.source.iloc[:0]), rtol=0, atol=1e-12)

    def test_vectorized_history_matches_independent_calendar_reconstruction(self):
        for window in (14, 21, 28):
            for target in (pd.Timestamp("2026-03-01"), pd.Timestamp("2026-04-10"), self.date):
                reference = pd.DataFrame({"user_id": ["a"], "reference_date": [target]})
                start = target-pd.Timedelta(days=window)
                bounded = self.daily[self.daily.date.between(start, target-pd.Timedelta(days=1))]
                labels, acts, sessions = [], [], []
                for old in pd.date_range(start, target-pd.Timedelta(days=8)):
                    if bounded[bounded.date.lt(old)].empty:
                        continue
                    future = bounded[bounded.date.between(old+pd.Timedelta(days=1), old+pd.Timedelta(days=7))]
                    labels.append(float(future.empty))
                for old in pd.date_range(start+pd.Timedelta(days=7), target-pd.Timedelta(days=1)):
                    if bounded[bounded.date.lt(old)].empty:
                        continue
                    past = bounded[bounded.date.between(old-pd.Timedelta(days=7), old-pd.Timedelta(days=1))]
                    acts.append(float(len(past)))
                    sessions.append(float(np.log1p(past.session_count.sum())))
                current = bounded[bounded.date.ge(target-pd.Timedelta(days=7))]
                n = len(labels)
                base_act = float(np.mean(acts)) if acts else 0.0
                base_ses = float(np.mean(sessions)) if sessions else 0.0
                expected = [(sum(labels)+3.5)/(n+5), labels[-1] if labels else 0.7,
                    np.log1p(n), base_act, base_ses,
                    len(current)-base_act if acts else 0.0,
                    np.log1p(current.session_count.sum())-base_ses if acts else 0.0,
                    float(bool(acts))]
                result = build_bounded_history(reference, self.daily, window, 0.7)
                np.testing.assert_allclose(result.iloc[0], expected, rtol=0, atol=1e-12)

    def test_personal_baseline_excludes_rows_whose_seven_day_input_crosses_left_boundary(self):
        for window in (14, 21, 28):
            source = self.source.copy()
            mask = source.reference_date.eq(self.date-pd.Timedelta(days=window-6))
            source.loc[mask, ["active_days_7d", "session_count_7d"]] = [7, 1000]
            np.testing.assert_allclose(self.build(window), self.build(window, source), rtol=0, atol=1e-12)

    def test_personal_baseline_uses_only_complete_raw_seven_day_windows(self):
        reference = self.reference[["user_id", "reference_date"]]
        daily = pd.DataFrame({"user_id": ["a"], "date": [self.date-pd.Timedelta(days=14)], "event_count": [1], "session_count": [2]})
        result = build_bounded_history(reference, daily, 14, 0.7)
        self.assertAlmostEqual(result.hist_act.iloc[0], 1/7)
        self.assertAlmostEqual(result.hist_ses.iloc[0], np.log1p(2)/7)
        self.assertAlmostEqual(result.dev_act.iloc[0], -1/7)

    def test_seven_day_version_has_no_matured_label_or_personal_baseline_group(self):
        self.assertFalse(any(name.startswith(("hist_", "dev_", "has_base", "last_label")) for name in self.build(7)))

    def test_longer_cumulative_windows_are_not_used(self):
        for window in (7, 14, 21):
            reference = self.reference.copy()
            for bigger in range(window+7, 29, 7):
                reference.loc[:, [f"{name}_{bigger}d" for name in DAYS+COUNTS]] = 9999
            np.testing.assert_allclose(self.build(window), self.build(window, reference=reference), rtol=0, atol=1e-12)

    def test_first_observation_before_window_is_not_an_input(self):
        extra = pd.DataFrame({"user_id": ["a"], "date": [pd.Timestamp("1999-01-01")], "event_count": [1], "session_count": [2]})
        for window in (7, 14, 21, 28):
            np.testing.assert_allclose(self.build(window), self.build(window, daily=pd.concat([extra, self.daily])), rtol=0, atol=1e-12)

    def test_recency_beyond_window_is_only_outside_flag(self):
        reference = self.source[self.source.recency_days.gt(7)].iloc[[-1]].copy()
        altered = reference.copy()
        altered.recency_days = 10000
        np.testing.assert_allclose(self.build(7, reference=reference), self.build(7, reference=altered), rtol=0, atol=1e-12)

    def test_other_users_do_not_change_history(self):
        other = self.source.assign(user_id="b", churn_label=1)
        source = pd.concat([self.source, other], ignore_index=True)
        for window in (7, 14, 21, 28):
            np.testing.assert_allclose(self.build(window), self.build(window, source=source), rtol=0, atol=1e-12)

    def test_default_configuration_matches_strict_28_days(self):
        config = json.loads((ROOT / "models/performance_experiment/config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["feature_policy"], "strict_n_day_v1")
        self.assertEqual(config["feature_columns"], feature_columns(28))
        self.assertEqual(config["feature_count"], 45)

    def test_default_model_averages_five_seeds(self):
        import run_experiment
        config = json.loads((ROOT / "models/performance_experiment/config.json").read_text(encoding="utf-8"))
        features = self.build(28)
        def factory(name, seed, metadata):
            model = Mock()
            model.predict_proba.return_value = np.array([[1-seed/10, seed/10]], dtype=np.float32)
            return model
        with patch.object(run_experiment, "make_model", side_effect=factory):
            p = run_experiment.predict_features(features, Path("unused"), config)
        np.testing.assert_allclose(p, np.mean(np.arange(5, dtype=np.float32)/10, dtype=np.float64), rtol=0, atol=1e-12)


class ContinuityTests(unittest.TestCase):
    def test_calendar_boundaries_and_full_window_inactive_run(self):
        reference = pd.DataFrame({"user_id": ["a"], "reference_date": pd.to_datetime(["2026-01-08"])})
        daily = pd.DataFrame({"user_id": "a", "date": pd.to_datetime(["2025-12-31", "2026-01-01", "2026-01-02", "2026-01-06", "2026-01-08"]), "event_count": 1})
        result, counts = build_continuity(reference, daily, 7)
        self.assertEqual(result.iloc[0].tolist(), [2, 3, 2])
        self.assertEqual(counts.iloc[0], 3)

    def test_no_activity_in_window(self):
        reference = pd.DataFrame({"user_id": ["a"], "reference_date": pd.to_datetime(["2026-01-08"])})
        daily = pd.DataFrame(columns=["user_id", "date", "event_count"])
        result, count = build_continuity(reference, daily, 7)
        self.assertEqual(result.iloc[0].tolist(), [0, 7, 0])
        self.assertEqual(count.iloc[0], 0)

    def test_duplicate_activity_dates_are_rejected(self):
        reference = pd.DataFrame({"user_id": ["a"], "reference_date": pd.to_datetime(["2026-01-08"])})
        daily = pd.DataFrame({"user_id": ["a", "a"], "date": pd.to_datetime(["2026-01-01"]*2), "event_count": 1})
        with self.assertRaises(ValueError):
            build_continuity(reference, daily, 7)


if __name__ == "__main__":
    unittest.main()
