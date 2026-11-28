"""?? ?? ??? ?? ??? ????? ??? ?????."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models"))
sys.path.insert(0, str(ROOT / "models/performance_experiment"))
from features import build_history_features, build_long_history, build_continuity
from features import build_experiment_features


class ContinuityTests(unittest.TestCase):
    def daily(self, dates, user="a"):
        return pd.DataFrame({"user_id": user, "date": pd.to_datetime(dates), "event_count": 1})

    def reference(self, date, user="a"):
        return pd.DataFrame({"user_id": [user], "reference_date": pd.to_datetime([date])})

    def test_runs_and_first_observation(self):
        result, count = build_continuity(self.reference("2026-01-08"),
            self.daily(["2026-01-01", "2026-01-02", "2026-01-06"]))
        self.assertEqual(list(result.iloc[0]), [2, 3, 2, 7])
        self.assertEqual(count.iloc[0], 3)
        result, _ = build_continuity(self.reference("2026-01-31"), self.daily(["2026-01-30"]))
        self.assertEqual(list(result.iloc[0]), [1, 0, 1, 1])

    def test_current_and_future_activity_excluded(self):
        reference = self.reference("2026-02-01")
        before = self.daily(["2026-01-03", "2026-01-04", "2026-01-31"])
        after = pd.concat([before, self.daily(["2026-02-01", "2026-02-20"])], ignore_index=True)
        a, count_a = build_continuity(reference, before)
        b, count_b = build_continuity(reference, after)
        pd.testing.assert_frame_equal(a, b)
        pd.testing.assert_series_equal(count_a, count_b)
        self.assertEqual(count_a.iloc[0], 2)

    def test_other_users_and_reference_order(self):
        reference = pd.concat([self.reference("2026-01-08", "b"), self.reference("2026-01-08")])
        reference.index = [9, 2]
        daily = pd.concat([self.daily(["2026-01-01", "2026-01-02", "2026-01-06"]),
                           self.daily(["2026-01-07"], "b")], ignore_index=True)
        result, count = build_continuity(reference, daily.sample(frac=1, random_state=1))
        self.assertEqual(list(result.index), [9, 2])
        self.assertEqual(list(count), [1, 3])

    def test_no_past(self):
        result, count = build_continuity(self.reference("2025-12-31"), self.daily(["2026-01-01"]))
        self.assertTrue(np.equal(result.iloc[0], 0).all())
        self.assertEqual(count.iloc[0], 0)

class HistoryFeatureTests(unittest.TestCase):

    def setUp(self):
        dates = pd.date_range('2026-01-01', periods=45)
        self.data = pd.DataFrame({'user_id': 'user_a', 'reference_date': dates, 'churn_label': (np.arange(45) % 3 == 0).astype(int), 'active_days_7d': np.arange(45) % 8, 'session_count_7d': np.arange(45)})
        self.prior = 0.7

    def test_inclusive_calendar_boundaries(self):
        data = self.data
        t = pd.Timestamp('2026-02-10')
        row = data.index[data.reference_date.eq(t)][0]
        result = build_history_features(data, 28, self.prior).loc[row]
        labels = data[data.reference_date.between(t - pd.Timedelta(days=28), t - pd.Timedelta(days=8))]
        baseline = data[data.reference_date.between(t - pd.Timedelta(days=21), t - pd.Timedelta(days=1))]
        self.assertEqual(len(labels), 21)
        self.assertAlmostEqual(result.hist_label_mean, labels.churn_label.mean())
        self.assertAlmostEqual(result.hist_churn, (labels.churn_label.sum() + 5 * self.prior) / 26)
        self.assertEqual(result.last_label, labels.iloc[-1].churn_label)
        self.assertAlmostEqual(result.hist_n, np.log1p(21))
        self.assertAlmostEqual(result.hist_act, baseline.active_days_7d.mean())
        self.assertAlmostEqual(result.hist_ses, np.log1p(baseline.session_count_7d).mean())
        self.assertAlmostEqual(result.dev_act, data.loc[row, 'active_days_7d'] - baseline.active_days_7d.mean())

    def test_unmatured_labels_cannot_change_current_features(self):
        t = pd.Timestamp('2026-02-10')
        row = self.data.index[self.data.reference_date.eq(t)][0]
        before = build_history_features(self.data, 28, self.prior).loc[row]
        changed = self.data.copy()
        mask = changed.reference_date.ge(t - pd.Timedelta(days=7))
        changed.loc[mask, 'churn_label'] = 1 - changed.loc[mask, 'churn_label']
        after = build_history_features(changed, 28, self.prior).loc[row]
        np.testing.assert_allclose(before, after)
        changed = self.data.copy()
        boundary = changed.reference_date.eq(t - pd.Timedelta(days=8))
        changed.loc[boundary, 'churn_label'] = 1 - changed.loc[boundary, 'churn_label']
        after = build_history_features(changed, 28, self.prior).loc[row]
        self.assertNotEqual(before.last_label, after.last_label)

    def test_missing_days_are_not_counted_as_rows(self):
        data = self.data.drop(index=[15, 18, 21, 30, 33]).sample(frac=1, random_state=0)
        t = pd.Timestamp('2026-02-10')
        result = build_history_features(data, 14, self.prior)
        row = data.index[data.reference_date.eq(t)][0]
        expected = data[data.reference_date.between(t - pd.Timedelta(days=14), t - pd.Timedelta(days=8))]
        self.assertAlmostEqual(result.loc[row, 'hist_n'], np.log1p(len(expected)))
        self.assertAlmostEqual(result.loc[row, 'hist_label_mean'], expected.churn_label.mean())
        self.assertTrue(result.index.equals(data.index))

    def test_seven_days_and_no_history_fallback(self):
        result = build_history_features(self.data, 7, self.prior)
        np.testing.assert_allclose(result[['hist_churn', 'hist_label_mean', 'last_label']], self.prior)
        np.testing.assert_allclose(result.iloc[:, 3:], 0)
        result = build_history_features(self.data, 28, self.prior)
        self.assertEqual(result.iloc[0].has_hist, 0)
        self.assertEqual(result.iloc[0].has_base, 0)
        self.assertEqual(result.iloc[0].dev_act, 0)

    def test_users_are_isolated(self):
        other = self.data.assign(user_id='user_b', churn_label=1)
        both = pd.concat([self.data, other], ignore_index=True)
        combined = build_history_features(both, 28, self.prior)
        alone = build_history_features(self.data, 28, self.prior)
        np.testing.assert_allclose(combined.iloc[:len(alone)], alone)

class LongHistoryTests(unittest.TestCase):

    def history(self):
        return pd.DataFrame({'user_id': ['a'] * 100, 'reference_date': pd.date_range('2026-01-01', periods=100), 'churn_label': np.arange(100) % 2})

    def test_history_maturity_boundary(self):
        data = self.history()
        original = build_long_history(data, 0.8)
        changed = data.copy()
        changed.loc[changed.reference_date > pd.Timestamp('2026-02-10') - pd.Timedelta(days=8), 'churn_label'] = 1
        target = data.index[data.reference_date.eq('2026-02-10')][0]
        np.testing.assert_array_equal(original.loc[target], build_long_history(changed, 0.8).loc[target])
        boundary = data.index[data.reference_date.eq('2026-02-02')][0]
        changed.loc[boundary, 'churn_label'] = 1 - data.loc[boundary, 'churn_label']
        self.assertNotEqual(original.loc[target, 'matured_rate_all'], build_long_history(changed, 0.8).loc[target, 'matured_rate_all'])

    def test_history_counts_and_prior(self):
        data = self.history()
        result = build_long_history(data, 0.8)
        self.assertEqual(result.loc[0, 'matured_rate_all'], 0.8)
        self.assertEqual(result.loc[0, 'matured_count_log_all'], 0)
        target = 99
        count = 92
        self.assertAlmostEqual(result.loc[target, 'matured_count_log_all'], np.log1p(count))
        self.assertAlmostEqual(result.loc[target, 'matured_rate_all'], (data.iloc[:count].churn_label.sum() + 4) / (count + 5))

    def test_history_user_isolation_and_order(self):
        data = self.history()
        other = data.copy()
        other.user_id = 'b'
        other.churn_label = 1
        both = pd.concat([data, other], ignore_index=True).sample(frac=1, random_state=1)
        result = build_long_history(both, 0.8)
        self.assertTrue(result.index.equals(both.index))
        expected = build_long_history(data, 0.8)
        np.testing.assert_array_equal(result.loc[data.index], expected)


class DefaultConfigurationTests(unittest.TestCase):
    def test_default_features_match_54_column_configuration(self):
        import json
        from common import DAYS, COUNTS
        row = {"user_id": "a", "reference_date": pd.Timestamp("2026-04-10"),
               "churn_label": 0, "recency_days": 1}
        for window in (7, 14, 21, 28):
            for name in DAYS + COUNTS:
                row[f"{name}_{window}d"] = 0
        source = pd.DataFrame([row])
        daily = pd.DataFrame(columns=["user_id", "date", "event_count"])
        result = build_experiment_features(source, source, daily, 0.5, 2.0)
        config = json.loads((ROOT / "models/performance_experiment/config.json").read_text(encoding="utf-8"))
        self.assertEqual(result.shape, (1, 54))
        self.assertEqual(list(result.columns), config["feature_columns"])
        self.assertFalse(any("56d" in name or "84d" in name for name in result.columns))
        self.assertEqual(len(build_long_history(source, 0.5).columns), 6)

    def test_default_prediction_is_mean_of_five_xgboost_probabilities(self):
        import json
        from unittest.mock import patch, Mock
        import run_experiment
        config = json.loads((ROOT / "models/performance_experiment/config.json").read_text(encoding="utf-8"))
        features = pd.DataFrame(np.zeros((2, 54)), columns=config["feature_columns"])
        values = [np.array([0.1 + seed * 0.1, 0.8 - seed * 0.1], dtype=np.float32)
                  for seed in range(5)]
        def factory(name, seed, metadata):
            self.assertEqual(name, "xgboost")
            model = Mock()
            model.predict_proba.return_value = np.column_stack([1-values[seed], values[seed]])
            return model
        with patch.object(run_experiment, "make_model", side_effect=factory):
            result = run_experiment.predict_features(features, Path("unused"), config)
        np.testing.assert_array_equal(result, np.mean(np.asarray(values, dtype=np.float64), axis=0))
