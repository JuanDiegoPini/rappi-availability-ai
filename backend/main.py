from agents.pulse import router as chat_router
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from controllers.dashboard_controller import router

app = FastAPI(title="Rappi Pulse | Visibilidad", version="1.0.0",
              description="Visibilidad agregada por hora de Bogotá. Los valores ausentes no son ceros.")
origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in origins.split(",")],
                   allow_methods=["GET","POST"], allow_headers=["*"])
app.include_router(router)
app.include_router(chat_router)


@app.get("/health")
def health():
    return {"status":"ok"}
