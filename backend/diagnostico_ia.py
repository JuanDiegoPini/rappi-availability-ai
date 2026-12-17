"""Una consulta real por modelo para validar llamadas nativas. Consume cuota."""
from agents.pulse import candidates, ENDPOINTS, key_for, complete, Failure
from time import monotonic

if __name__=="__main__":
    chain=candidates(ENDPOINTS,key_for)
    if not chain:print("Faltan claves en backend/.env")
    for provider,model in chain:
        start=monotonic()
        try:
            msg=complete(provider,model,[dict(role="user",content="Llama a la función summary sin argumentos para calcular el resumen actual.")],20)
            ok=any(c["function"]["name"]=="summary" for c in msg.get("tool_calls",[]))
            print(model,"OK" if ok else "Respondió sin llamar a summary",round(monotonic()-start,1),"s",flush=True)
        except Failure as exc:
            print(model,exc,flush=True)
