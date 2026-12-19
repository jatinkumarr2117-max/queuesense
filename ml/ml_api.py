from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

try:
    from .predict import predict_wait, _load_model
except ImportError:
    from predict import predict_wait, _load_model


app = FastAPI(title="QueueSense ML")


@app.get("/")
def home():
    return {"message": "QueueSense ML API is running. Open /docs to test it."}


class WaitRequest(BaseModel):
    hour: int = Field(ge=0, le=23)
    weekday: int = Field(ge=0, le=6)
    queue_length: int = Field(ge=0, le=200)
    counters: int = Field(ge=1, le=20)
    priority_share: float = Field(default=0.0, ge=0, le=1, allow_inf_nan=False)
    recent_service_time: float = Field(
        default=6.0, gt=0, le=120, allow_inf_nan=False
    )


@app.get("/health")
def health():
    try:
        _load_model()
    except Exception:
        return {"status": "degraded", "model_available": False}
    return {"status": "ok", "model_available": True}


@app.post("/predict")
def predict(r: WaitRequest):
    try:
        minutes = predict_wait(
            r.hour,
            r.weekday,
            r.queue_length,
            r.counters,
            r.priority_share,
            r.recent_service_time,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Wait-time model is unavailable.",
        ) from exc

    return {
        "minutes": minutes,
        "model": "lightgbm-synthetic-experiment-v1",
        "clinical_use": False,
        "notice": (
            "Operational experiment only; not a validated patient ETA "
            "or clinical priority."
        ),
    }
