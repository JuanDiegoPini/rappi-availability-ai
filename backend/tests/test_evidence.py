import unittest
from unittest.mock import patch
from agents.pulse import chat,Turn,View
from agents.evidence import prepare,validated,overview


class Evidence(unittest.TestCase):
    def test_exact(self):
        a=Turn(message="¿Cuál fue la visibilidad exacta del 6 de febrero a las 14:00:10?")
        self.assertEqual(prepare(a)[0]["reading"]["visibility"],5091065)
        b=Turn(message="¿Y diez segundos después?",history=[{"role":"user","content":a.message}])
        self.assertEqual(prepare(b)[0]["reading"]["visibility"],5102564)

    def test_pair(self):
        d="2026-02-05"
        ctx,a,_=prepare(Turn(message="Compáralo con el día anterior",view=View(start=d,end=d)))
        self.assertEqual(a.page,"comparar")
        comp=ctx["comparison"]
        self.assertEqual(comp["change_pct"],3.421)
        self.assertEqual(comp["matched_records"],6413)
        self.assertEqual(comp["individual_days"]["2026-02-04"]["records"],6451)
        self.assertEqual(comp["individual_days"][d]["records"],6413)

    def test_arguments(self):
        _,out,_=validated({"tool":"query","filters":{"date":"2026-02-06","time":"14:00:10"}},View())
        self.assertEqual(out["data"]["rows"][0][1],5091065)

    def test_rank(self):
        self.assertEqual(max(overview(),key=lambda d:overview()[d]["seconds"]),"2026-02-02")

    @patch("agents.pulse.key_for",return_value="fake")
    @patch("agents.pulse.complete",return_value={"answer":"Sin evidencia"})
    def test_evidence_correction(self,*_):
        result=chat(Turn(message="Visibilidad del 6 de febrero a las 14:00:10"))
        self.assertIn("5.091.065",result["answer"])
        d="2026-02-05"
        result=chat(Turn(message="Compáralo con el día anterior",view=View(start=d,end=d)))
        self.assertIn("3,42",result["answer"])
        self.assertEqual(result["action"]["first"],"2026-02-04")
