import io
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Any, Optional

from services.brain_tumor_service import predict_brain_tumor, get_inference_engine

app = FastAPI(
    title="Brain Tumor MRI AI Screening API",
    description="Adjunctive AI Screening Service for Teleradiology Web Platform. Non-diagnostic preliminary screening.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class HealthResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    status: str
    service: str
    version: str
    model_architecture: str
    device: str

class LatencyBreakdown(BaseModel):
    preprocessing: float
    inference: float
    postprocessing: float

class PredictionResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    model: str
    model_architecture: str
    model_version: str
    status: str
    result: str
    screening_probability: float
    predicted_class: str
    confidence: float
    probabilities: Dict[str, float]
    screening_threshold_used: float
    inference_time_ms: float
    latency_breakdown_ms: LatencyBreakdown
    requires_radiologist_verification: bool
    medical_disclaimer: str

@app.get("/health", response_model=HealthResponse)
async def health_check():
    try:
        engine = get_inference_engine()
        return HealthResponse(
            status="healthy",
            service="brain_tumor_mri_screening",
            version=engine.version,
            model_architecture=engine.model_name,
            device=str(engine.device)
        )
    except Exception as e:
        return HealthResponse(
            status="degraded",
            service="brain_tumor_mri_screening",
            version="1.0.0",
            model_architecture="unknown",
            device=str(e)
        )

@app.post("/api/ai/brain-tumor/predict", response_model=PredictionResponse)
async def predict_mri(file: UploadFile = File(...)):
    """
    Upload Brain MRI Image (JPEG/PNG) for automated AI screening and tumor probability.
    Returns disease probability, class breakdown, and verification flags.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")

    allowed_exts = {".jpg", ".jpeg", ".png"}
    ext = "." + file.filename.split(".")[-1].lower() if "." in file.filename else ""
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Supported formats: JPEG, PNG."
        )

    try:
        contents = await file.read()
        if len(contents) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        response = predict_brain_tumor(contents)
        return response
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Inference execution failed: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.brain_tumor_api:app", host="0.0.0.0", port=8000, reload=True)
