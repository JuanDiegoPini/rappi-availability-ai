"""Orden por solicitud. Nunca intercambia claves entre los dos proveedores."""
import os
import re

DEFAULTS = {
    "deepseek": ("deepseek-flash", "deepseek-v4-pro"),
    "gemini": ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite"),
}

def candidates(names, has_key):
    chain=[]
    for name in names:
        if not has_key(name):
            continue
        env=name.upper()
        primary=(os.getenv(env+"_MODEL") or DEFAULTS[name][0]).strip()
        other=os.getenv(env+"_FALLBACK_MODELS")
        models=[primary]+(other.split(",") if other is not None else list(DEFAULTS[name]))
        for model in models:
            model=model.strip()
            if model in ("deepseek-v4-flash","deepseek-v4-flash-vision-exp"):
                model="deepseek-flash"
            if not re.fullmatch(r"[A-Za-z0-9._:-]{1,90}",model) or model.startswith(("sk-","AIza")):
                continue
            if (name,model) not in chain:
                chain.append((name,model))
    return chain[:8]


