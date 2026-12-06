import sys, os, unittest, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import run
CFG = {"watchlist": ["NVDA"], "signal_expiry_hours": 72}
def item(title, grade="B", src="X", link="l1"):
    return {"title": title, "link": link, "time": run.NOW.isoformat(timespec="minutes"), "source": src, "grade": grade}
class T(unittest.TestCase):
    def test_grade_c_no_signal(self):
        self.assertEqual(run.make_signals([item("New tariffs announced", "C")], {}, CFG), [])
    def test_cluster_one_signal(self):
        s = run.make_signals([item("New tariffs on China", "A", "Fed", "a"), item("Tariffs hit chips", "B", "CNBC", "b")], {"NASDAQ 100": {"price": 100}}, CFG)
        self.assertEqual(len(s), 1); self.assertEqual(s[0]["confidence"], "wysoki"); self.assertEqual(s[0]["strength"], 7)
        self.assertEqual(s[0]["price_at_signal"], {"NASDAQ 100": 100})
    def test_ticker_rule(self):
        s = run.make_signals([item("NVDA beats estimates")], {}, CFG)
        self.assertEqual(s[0]["instruments"], ["NVDA"]); self.assertEqual(s[0]["direction"], "LONG")
    def test_parse_rss_and_no_fake_date(self):
        x = "<rss><channel><item><title>A</title><link>u</link></item></channel></rss>"
        self.assertIsNone(run.parse_feed(x)[0]["time"])
    def test_outcomes(self):
        s = run.make_signals([item("Iran missile strike")], {"WTI": {"price": 100}, "Gold": {"price": 10}}, CFG)[0]
        s["created"] = (run.NOW - dt.timedelta(days=2)).isoformat(timespec="minutes")
        h = run.update_history({}, [s], {"WTI": {"price": 105}, "Gold": {"price": 9}}, CFG)
        o = h[s["id"]]["outcomes"]
        self.assertTrue(o["WTI@1d"]["direction_ok"]); self.assertFalse(o["Gold@1d"]["direction_ok"]); self.assertNotIn("WTI@3d", o)
if __name__ == "__main__": unittest.main()
