"""Pruebas HTTP reales sobre un puerto local temporal y el CSV de la prueba."""
import json
import socket
import threading
import time
import unittest
from datetime import datetime
from urllib.request import urlopen
from urllib.error import HTTPError
import numpy as np
import uvicorn
from main import app
from services.anomaly_service import incidents


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        cls.url = f"http://127.0.0.1:{s.getsockname()[1]}"
        cls.server = uvicorn.Server(uvicorn.Config(app, log_level="error", loop="asyncio"))
        cls.thread = threading.Thread(target=cls.server.run, kwargs={"sockets":[s]}, daemon=True)
        cls.thread.start()
        for _ in range(300):
            if cls.server.started:
                return
            time.sleep(.02)
        raise RuntimeError("El servidor de prueba no inició")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(5)

    def get(self, path, code=200):
        try:
            with urlopen(self.url + path, timeout=20) as r:
                self.assertEqual(r.status, code)
                return json.load(r)
        except HTTPError as e:
            self.assertEqual(e.code, code)
            e.close()

    def api(self, suffix="", code=200):
        return self.get("/api/v1/dashboard" + suffix, code)

    def test_health(self):
        self.assertEqual(self.get("/health")["status"], "ok")

    def test_docs(self):
        self.assertIn("/api/v1/dashboard/summary", self.get("/openapi.json")["paths"])
        with urlopen(self.url+"/docs") as r:
            self.assertEqual(r.status, 200)

    def test_meta(self):
        self.assertEqual(len(self.api("/meta")["dates"]), 11)

    def test_totals(self):
        q = self.api("/quality")
        self.assertEqual((q["records"], q["gap_count"]), (67141,17))
        self.assertEqual(sum(g["missing"] for g in q["gaps"]), q["missing"])
        self.assertEqual(q["coverage_pct"], 74.96)

    def test_summary(self):
        r = self.api("/summary")
        self.assertEqual(r["maximum"]["value"], 6198472)
        self.assertEqual(r["minimum"]["value"], 0)
        self.assertEqual(r["peak_hour"]["label"], 17)
        drop = r["largest_drop"]
        self.assertEqual((datetime.fromisoformat(drop["after"]["timestamp"]) -
                          datetime.fromisoformat(drop["before"]["timestamp"])).total_seconds(), 10)

    def test_sections(self):
        r = self.api()
        for k in ["summary","quality","anomalies","hourly","daily","heatmap","timeline"]:
            self.assertEqual(self.api("/"+k), r[k])
        for k in ["hourly","daily","heatmap","timeline"]:
            self.assertEqual(sum(row["records"] for row in r[k]), 67141)

    def test_empty_hour(self):
        r = self.api("?start=2026-02-02&end=2026-02-02&from_hour=2&to_hour=2")
        self.assertEqual(r["quality"]["missing"], 360)
        self.assertIsNone(r["summary"]["average"])
        self.assertIsNone(r["timeline"][0]["value"])
        self.assertEqual(r["anomalies"], [])

    def test_one_hour(self):
        r = self.api("?start=2026-02-06&end=2026-02-06&from_hour=16&to_hour=16&interval=10s")
        self.assertEqual(len(r["timeline"]),360)
        self.assertEqual(r["summary"]["maximum"]["value"], 6198472)

    def test_all_buckets(self):
        for interval in ["1min","5min","15min","1h","1d"]:
            rows = self.api("/timeline?interval="+interval)
            self.assertEqual(sum(r["records"] for r in rows),67141)
            self.assertEqual(sum(r["value"] is None for r in rows),17)

    def test_compare(self):
        r = self.api("/comparison?first=2026-02-05&second=2026-02-06")
        self.assertEqual(r["matched_records"],sum(h["matched_records"] for h in r["hourly"]))
        self.assertGreater(r["matched_records"],0)

    def test_no_overlap(self):
        r = self.api("/comparison?first=2026-02-01&second=2026-02-11&from_hour=19")
        self.assertIsNone(r["change_pct"])
        self.assertEqual(r["matched_records"],0)

    def test_invalid(self):
        for q in ["from_hour=24","start=wrong","interval=2","start=2026-03-05",
                  "from_hour=14&to_hour=4","start=2026-02-08&end=2026-02-07","interval=10s"]:
            self.api("?"+q,422)

    def test_events(self):
        events = self.api("/anomalies")
        self.assertEqual(len(events),self.api("/summary")["incident_count"])
        self.assertTrue(all(e["observed_seconds"] >= 180 for e in events))

    def test_gap_is_not_recovery(self):
        x = np.r_[100.,np.zeros(18),np.nan,np.zeros(4)]
        events = incidents(x,np.full_like(x,100),x==0,np.ones(len(x),dtype=bool),int)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["status"],"unknown")
        self.assertFalse(events[0]["included_in_mttr"])
