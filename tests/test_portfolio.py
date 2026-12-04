import tempfile
import unittest

from stockplan import database as dbm
from stockplan import loading
from stockplan import settings as st
from stockplan.portfolio import situations, split_for_replay
from stockplan.synthetic import write_dataset
from tests.test_planner import situation


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.db = dbm.connect()

    def tearDown(self):
        self.db.close()

    def test_saved_settings_come_back_the_same(self):
        chosen = st.Settings("fill_rate", 0.99, 0.9, 0.8, 0.3, 2.5)
        st.save(self.db, chosen)
        self.assertEqual(st.load(self.db), chosen)

    def test_nothing_saved_gives_the_defaults(self):
        self.assertEqual(st.load(self.db), st.Settings())

    def test_impossible_values_are_refused_by_name(self):
        for bad, words in (({"service_b": 1.0}, "class B"), ({"service_a": 0}, "class A"),
                           ({"holding_rate": 0}, "holding rate"),
                           ({"holding_rate": float("nan")}, "holding rate"),
                           ({"policy": "magic"}, "magic"),
                           ({"lost_sale_multiple": 0}, "10 times its margin"),
                           ({"lost_sale_multiple": 11}, "10 times its margin")):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, words):
                st.Settings(**bad)


class SituationsTests(unittest.TestCase):
    def test_service_follows_the_abc_class_and_holding_rate_is_passed_on(self):
        db = dbm.connect()
        with tempfile.TemporaryDirectory() as folder:
            write_dataset(folder, skus=10, days=120)
            loading.load_folder(db, folder)
        cases = situations(db, st.Settings(service_a=0.99, service_b=0.9, service_c=0.8,
                                           holding_rate=0.4))
        db.close()
        self.assertEqual({now.service for now in cases}, {0.99, 0.9, 0.8})
        self.assertEqual({now.holding_rate for now in cases}, {0.4})


class SplitTests(unittest.TestCase):
    def test_hidden_days_are_the_last_ones(self):
        (past, future), = split_for_replay([situation(list(range(40)))], 12)
        self.assertEqual(past.demand, list(range(28)))
        self.assertEqual(future, list(range(28, 40)))

    def test_items_with_too_little_history_are_left_out(self):
        long, short = situation([1] * 100), situation([1] * 39)
        self.assertEqual(len(split_for_replay([long, short], 12)), 1)
        with self.assertRaisesRegex(ValueError, "history"):
            split_for_replay([short], 12)

    def test_zero_days_refused(self):
        with self.assertRaises(ValueError):
            split_for_replay([situation([1] * 100)], 0)


if __name__ == "__main__":
    unittest.main()
