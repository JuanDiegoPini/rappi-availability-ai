import unittest
from agents.pulse import View, screen
from agents.functions import run

class PeriodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx=screen(View())

    def test_gap(self):
        gap=self.ctx["quality_full"]["longest_gap"]
        self.assertEqual((gap["seconds"],gap["missing"]),(22270,2227))

    def test_incidents(self):
        day=self.ctx["incident_days_full"]["2026-02-02"]
        self.assertEqual((day["starts"],day["seconds"]),(17,14860))

    def test_shared(self):
        c,_=run("calendar",{"scope":"all"},View())
        self.assertEqual(c["sat_sun"],["2026-02-01","2026-02-07","2026-02-08"])
        self.assertEqual(len(c["mon_fri"]),8)
        self.assertEqual(c["common_slots_per_day"],3110)
        self.assertEqual(sum(h["slots"] for h in c["hourly"]),3110)
        self.assertEqual(c["comparison"]["change_pct"],-7.805)

    def test_no_shared(self):
        c,_=run("calendar",{"from_hour":2,"to_hour":2},View())
        self.assertIsNone(c["comparison"])

    def test_reset(self):
        _,v=run("reset",{},View(page="incidentes",severity="critical",from_hour=12))
        self.assertEqual(v,View())
