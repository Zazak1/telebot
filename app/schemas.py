"""Pydantic models for webhook payload validation."""

from typing import List, Optional

from pydantic import BaseModel, Field


class PredictionDetail(BaseModel):
    """Individual prediction details."""

    big_small: str = Field(..., description="Big or Small prediction")
    odd_even: str = Field(..., description="Odd or Even prediction")
    big_small_cn: str = Field(..., description="大/小 in Chinese")
    odd_even_cn: str = Field(..., description="单/双 in Chinese")


class Prediction(BaseModel):
    """Single algorithm prediction."""

    issue: str = Field(..., description="期号")
    algorithm_id: str = Field(..., description="Algorithm identifier")
    algorithm_name: str = Field(..., description="Algorithm display name")
    prediction: PredictionDetail = Field(..., description="Prediction details")
    updated_at: Optional[str] = Field(None, description="ISO timestamp of update")


class WebhookPayload(BaseModel):
    """Full webhook payload from Canada-28."""

    issue: str = Field(..., description="期号")
    predictions: List[Prediction] = Field(..., description="List of predictions")


class WebhookResponse(BaseModel):
    """Response for webhook endpoint."""

    ok: bool = True
    skipped: bool = False
    message: Optional[str] = None


class HealthResponse(BaseModel):
    """Response for health check endpoint."""

    ok: bool = True
