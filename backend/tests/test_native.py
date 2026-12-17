import io,json,unittest,os
from unittest.mock import patch
from urllib.error import HTTPError
from agents.pulse import chat,Turn,screen,View,run,s,HTTPException

def msg(text=None,fn=None,args=None):
    m={"role":"assistant","content":text}
    if fn:m["tool_calls"]=[{"id":"abc","type":"function","function":{"name":fn,"arguments":json.dumps(args)}}]
    return io.BytesIO(json.dumps({"choices":[{"message":m}]}).encode())

@patch.dict(os.environ,{"DEEPSEEK_API_KEY":"mock","GEMINI_API_KEY":"mock","DEEPSEEK_MODEL":"deepseek-flash","DEEPSEEK_FALLBACK_MODELS":"deepseek-v4-pro","GEMINI_MODEL":"gemini-3.1-flash-lite"})
class Native(unittest.TestCase):
    def test_source(self):
        ctx=screen(View())
        self.assertEqual(ctx['unique_records_full_csv'],67141)
        self.assertEqual(ctx['source_totals']['duplicates_removed'],1987)

    @patch("agents.pulse.urlopen")
    def test_plain(self,m):
        m.return_value=msg("Respuesta libre.")
        self.assertEqual(chat(Turn(message="Hola"))["answer"],"Respuesta libre.")
        self.assertEqual(m.call_count,1)
        payload=json.loads(m.call_args.args[0].data)
        self.assertNotIn("response_format",payload)
        self.assertEqual(len(payload["tools"]),9)

    @patch("agents.pulse.urlopen")
    def test_native_call(self,m):
        m.side_effect=[msg(fn="reading",args={"first":"2026-02-06 14:00:10","offset_seconds":10}),msg("OK")]
        r=chat(Turn(message="¿Y la diferencia?",history=[dict(role="user",content="Anterior"),dict(role="assistant",content="Bien")]))
        payload=json.loads(m.call_args.args[0].data)
        self.assertEqual(payload["messages"][1]["content"],"Anterior")
        tool=payload["messages"][-1]
        self.assertEqual(tool["tool_call_id"],"abc")
        change=json.loads(tool["content"])
        self.assertEqual(change["delta"],11499)
        self.assertEqual(change["change_pct"],0.225866)
        self.assertEqual(r["tools"],["reading"])
        self.assertEqual(m.call_count,2)

    @patch("agents.pulse.urlopen")
    def test_backup(self,m):
        m.side_effect=[msg(fn="summary",args={}),HTTPError("",401,"",{},None),msg("OK")]
        r=chat(Turn(message="Consulta"))
        self.assertEqual(r["provider"],"gemini")
        self.assertIn("results_so_far",json.loads(m.call_args.args[0].data)["messages"][0]["content"])
        self.assertTrue(r["fallback"])

    @patch("agents.pulse.urlopen")
    def test_timeout(self,m):
        m.side_effect=[TimeoutError(),msg("OK")]
        self.assertEqual(chat(Turn(message="Hola"))["model"],"deepseek-v4-pro")

    @patch("agents.pulse.urlopen")
    def test_compare(self,m):
        m.side_effect=[msg(fn="compare",args={"first":"2026-02-04","second":"2026-02-05"}),msg("OK")]
        r=chat(Turn(message="Compara"))
        self.assertEqual(r["action"]["page"],"comparar")
        c=json.loads(json.loads(m.call_args.args[0].data)["messages"][-1]["content"])
        self.assertEqual(c["change_pct"],3.421)
        self.assertEqual(c["matched_records"],6413)

    def test_query(self):
        data=run("query",{"group":"hour","limit":3},View())[0]["data"]
        self.assertEqual(data["rows"][0][0],"17")
        self.assertEqual(len(data["rows"]),3)

    def test_threshold(self):
        result=run("query",{"start":"2026-02-06","min_value":5000001},View())[0]["data"]
        day=s.SERIES.loc["2026-02-06"].dropna()
        self.assertAlmostEqual(result["matched_pct"],100*(day>5000000).mean(),places=4)

    def test_navigation(self):
        self.assertEqual(run("navigate",dict(start="2026-02-05"),View())[1].end,"2026-02-05")

    def test_missing(self):
        self.assertIsNone(run("reading",dict(first="2026-02-02 03:00:00"),View())[0]["visibility"])

    def test_critical(self):
        self.assertEqual(run("incidents",{"severity":"critical"},View())[0]["data"]["total"],2)

    def test_quality(self):
        self.assertEqual(run("quality",{},View())[0]["data"]["gap_count"],17)

    def test_block(self):
        for name,args in [("exec",{}),("query",{"sql":"anything"}),("navigate",{"page":"unknown"})]:
            with self.assertRaises(ValueError):run(name,args,View())
