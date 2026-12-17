import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from fastapi import HTTPException
from pydantic import ValidationError
from agents.pulse import Turn, chat, execute, View, Query, encode, s


def reply(body):
    return io.BytesIO(encode({"choices":[{"message":{"content":encode(body)}}]}).encode())


@patch.dict(os.environ,DEEPSEEK_API_KEY="local-test",GEMINI_API_KEY="local-test")
class AgentTest(unittest.TestCase):
    def test_raw_value(self):
        d="2026-02-06"
        result,_=execute(Query(tool="query",time_start="16:01:10",time_end="16:01:10",group="reading"),View(start=d,end=d))
        self.assertEqual(result["rows"],[["2026-02-06T16:01:10-05:00",6198472]])

    def test_stats(self):
        for metric in ("sum","median","max","min","std","percentile","mean","count"):
            r,_=execute(Query(tool="query",metric=metric,group="hour",limit=24),View())
            self.assertEqual(sum(x[2] for x in r["rows"]),67141)
        self.assertEqual(execute(Query(tool="query",group="hour"),View())[0]["rows"][0][0],"17")

    def test_gaps(self):
        self.assertEqual(execute(Query(tool="query",field="gap_seconds",min_value=1),View())[0]["matched"],17)

    def test_no_readings(self):
        r,_=execute(Query(tool="query"),View(from_hour=2,to_hour=2))
        self.assertEqual(r["matched"],0)

    def test_navigation(self):
        _,v=execute(Query(tool="navigate",filters={"page":"incidentes","severity":"critical"}),View())
        self.assertEqual(execute(Query(tool="incidents"),v)[0]["total"],2)
        self.assertEqual(execute(Query(tool="compare"),v)[0],s.compare(v.first,v.second,0,23))

    def test_unsafe(self):
        with self.assertRaises(ValidationError):
            Query(tool="exec",command="print()")
        with self.assertRaises(ValidationError):
            execute(Query(tool="navigate",filters={"url":"x"}),View())

    @patch("agents.pulse.urlopen")
    def test_fallback(self,m):
        m.side_effect=[HTTPError("",429,"",{},None),reply({"answer":"ok"}),reply({"approved":True})]
        res=chat(Turn(message="Hola"))
        self.assertTrue(res["fallback"])
        self.assertEqual(res["provider"],"gemini")
        self.assertEqual(m.call_count,3)

    @patch("agents.pulse.urlopen")
    def test_memory_and_evidence(self,m):
        m.side_effect=[reply({"calls":[{"tool":"query","group":"reading","limit":1},{"tool":"navigate","filters":{"page":"calidad"}}]}),reply({"answer":"ok"}),reply({"approved":True})]
        turn=Turn(message="¿Y el mayor?",history=[{"role":"user","content":"contexto previo"},{"role":"assistant","content":"respuesta previa"}])
        result=chat(turn)
        sent=json.loads(m.call_args_list[1].args[0].data)["messages"]
        self.assertIn("6198472",sent[-1]["content"])
        self.assertEqual(sent[1]["content"],"contexto previo")
        self.assertEqual(result["action"]["page"],"calidad")
        self.assertEqual(result["provider"],"deepseek")

    @patch("agents.pulse.urlopen")
    def test_both_fail(self,m):
        m.side_effect=TimeoutError()
        with self.assertRaises(HTTPException) as ex:
            chat(Turn(message="Hola"))
        self.assertEqual(ex.exception.status_code,502)

    @patch.dict(os.environ,DEEPSEEK_API_KEY="",GEMINI_API_KEY="")
    def test_no_key(self):
        with self.assertRaises(HTTPException) as ex:
            chat(Turn(message="Hola"))
        self.assertEqual(ex.exception.status_code,503)
