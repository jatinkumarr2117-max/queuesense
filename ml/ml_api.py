from fastapi import FastAPI
from pydantic import BaseModel, Field
try:
    from .predict import predict_wait
except ImportError:
    from predict import predict_wait

app = FastAPI(title="QueueSense ML")
@app.get("/")
def home():
    return {"message": "QueueSense ML API is running. Open /docs to test it."}

class WaitRequest(BaseModel):
    hour: int = Field(ge=0, le=23)
    weekday: int = Field(ge=0, le=6)
    queue_length: int = Field(ge=0, le=200)
    counters: int = Field(ge=1, le=20)
    priority_share: float = Field(default=0.0, ge=0, le=1)
    recent_service_time: float = Field(default=6.0, gt=0, le=120)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/predict")
def predict(r: WaitRequest):
    minutes = predict_wait(r.hour, r.weekday, r.queue_length, r.counters,
                           r.priority_share, r.recent_service_time)
    return {"minutes": minutes, "model": "lightgbm-v1"}
