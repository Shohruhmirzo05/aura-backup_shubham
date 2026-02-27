from typing import Generic, TypeVar, Optional, List
from pydantic import BaseModel
from enum import Enum
from fastapi import status
from fastapi.responses import JSONResponse
import uuid
import datetime

# Generic type for data
T = TypeVar('T')


def _serialize(obj):
    """Recursively convert UUIDs and datetimes to strings for JSON serialization"""
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_serialize(v) for v in obj]
    elif isinstance(obj, uuid.UUID):
        return str(obj)
    elif isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    return obj

def success_response(
    message: str = "Success", 
    data: Optional[T] = None,
    status_code: int = status.HTTP_200_OK
) -> JSONResponse:
    """Helper function to create a success response with proper HTTP status"""
    return JSONResponse(
        status_code=status_code,
        content={
            "success": True,
            "message": message,
            "data": _serialize(data)  # <-- safe serialization
        }
    )


def error_response(
    message: str = "An error occurred", 
    data: Optional[T] = None
) -> dict:
    """Helper function to create a JSON-serializable error body"""
    return {
        "success": False,
        "message": message,
        "data": _serialize(data)  # optional: safely serialize complex objects
    }


class OutputUrl(BaseModel):
    """Structure for output URL with metadata"""
    url: str
    type: str  # "image" or "video"
    index: int
    rank: Optional[int] = None  # Ranking position (1 = best)
    quality_score: Optional[int] = None  # AI quality score (0-100)
    duration: Optional[float] = None  # Duration in seconds for videos
    variant: Optional[str] = None  # "A" or "B" for reel variants


class JobStatusResponse(BaseModel):
    """Structured response for job status endpoint"""
    job_id: str
    type: str  # "photo", "video", "mux"
    status: str  # "PENDING", "PROCESSING", "COMPLETED", "FAILED"
    output_urls: List[OutputUrl]
    error_message: Optional[str] = None
    error_category: Optional[str] = None  # "USER_ERROR", "SYSTEM_ERROR", "QUALITY_ERROR", "TIMEOUT_ERROR"
    retry_count: Optional[int] = None  # Number of retry attempts
    credit_state: str  # "PENDING", "DEDUCTED", "REFUNDED"
    created_at: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "job_id": "123e4567-e89b-12d3-a456-426614174000",
                "type": "photo",
                "status": "COMPLETED",
                "output_urls": [
                    {
                        "url": "https://s3.../image1.jpg",
                        "type": "image",
                        "index": 0,
                        "rank": 1,
                        "quality_score": 92,
                        "duration": None
                    }
                ],
                "error_message": None,
                "error_category": None,
                "retry_count": 0,
                "credit_state": "DEDUCTED",
                "created_at": "2026-01-03T12:00:00Z"
            }
        }
