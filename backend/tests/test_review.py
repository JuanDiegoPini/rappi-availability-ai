import json
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError
from agents.pulse import Turn,chat,complete,ProviderError
from agents.review import unsupported


@patch("agents.pulse.key_for",return_value="test")
class Verify(unittest.TestCase):
    @patch("agents.pulse.complete")
    def test_reject_and_fix_wrong_number(self,m,_):
        m.side_effect=[{"answer":"Son 99.999 mediciones."},{"answer":"Son 67.141 mediciones."},{"approved":True}]
        out=chat(Turn(message="¿Cuántas mediciones hay?"))
        self.assertEqual(out["answer"],"Son 67.141 mediciones.")
        self.assertEqual(out["verification"],"review")
        self.assertEqual(m.call_count,3)

    @patch("agents.pulse.complete")
    def test_reviewer_rejects(self,m,_):
        m.side_effect=[{"answer":"Uno"},{"approved":False,"issue":"Recalcula"},{"answer":"Dos"},{"approved":True}]
        self.assertEqual(chat(Turn(message="1+1"))["answer"],"Dos")

    @patch("agents.pulse.complete")
    def test_no_unchecked_answer(self,m,_):
        m.side_effect=[{"answer":"Inventado"},{"approved":False}]*2
        with self.assertRaises(HTTPException) as ex:chat(Turn(message="Analiza"))
        self.assertEqual(ex.exception.status_code,422)

    @patch("agents.pulse.complete")
    def test_rounds(self,m,_):
        m.side_effect=[{"calls":[{"tool":"summary"}]}]*5+[{"answer":"67.141 mediciones"},{"approved":True}]
        steps=[]
        out=chat(Turn(message="Analiza el panel"),progress=steps.append)
        self.assertEqual(out["rounds"],5)
        self.assertIn("Verificando resultados…",steps)

    @patch("agents.pulse.complete")
    def test_alternate_reviewer(self,m,_):
        m.side_effect=[{"answer":"buen día"},ProviderError("429"),{"approved":True}]
        result=chat(Turn(message="Hola"))
        self.assertEqual(result["reviewer"],"gemini")

    def test_history(self,_):
        item=dict(role="user",content="a")
        Turn(message="b",history=[item]*16)
        with self.assertRaises(ValidationError):Turn(message="b",history=[item]*17)

    @patch("agents.pulse.urlopen")
    def test_config(self,m,_):
        import io
        m.return_value=io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
        complete("deepseek",[],120)
        payload=json.loads(m.call_args.args[0].data)
        self.assertEqual(payload["thinking"]["type"],"enabled")
        self.assertEqual(payload["max_tokens"],3000)
        self.assertEqual(m.call_args.kwargs["timeout"],45)

    def test_disallow_invalid_number(self,_):
        self.assertTrue(unsupported("12.864 lecturas",[6451,6413]))
        self.assertIsNone(unsupported("3.542.430,87",[3542430.87]))
