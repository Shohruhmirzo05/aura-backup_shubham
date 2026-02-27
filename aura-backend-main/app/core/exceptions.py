from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import HTTPException, RequestValidationError
from app.schemas.response import error_response


class RateLimitExceeded(HTTPException):
    """Exception raised when rate limit is exceeded"""
    def __init__(self, detail: str = "Rate limit exceeded"):
        super().__init__(status_code=429, detail=detail)


class InsufficientCredits(HTTPException):
    """Exception raised when user has insufficient credits"""
    def __init__(self, required: int, available: int):
        detail = (
            f"You need {required} credit{'s' if required != 1 else ''} to create this job, "
            f"but you only have {available}. Please purchase more credits to continue."
        )
        super().__init__(status_code=402, detail=detail)


class JobNotFound(HTTPException):
    """Exception raised when job is not found"""
    def __init__(self, job_id: str):
        super().__init__(
            status_code=404, 
            detail=f"Job {job_id} not found. It may have been deleted or never existed."
        )


class InvalidInput(HTTPException):
    """Exception raised for invalid user input"""
    def __init__(self, detail: str):
        super().__init__(status_code=400, detail=detail)


class ProcessingError(HTTPException):
    """Exception raised when job processing fails"""
    def __init__(self, detail: str = "An error occurred while processing your request"):
        super().__init__(status_code=500, detail=detail)


class TimeoutError(HTTPException):
    """Exception raised when job times out"""
    def __init__(self, job_type: str):
        timeout_mins = {"photo": 5, "video": 15, "mux": 2}.get(job_type, 5)
        detail = (
            f"Your {job_type} job took longer than expected ({timeout_mins} minutes). "
            f"Your credits have been refunded. Please try again."
        )
        super().__init__(status_code=408, detail=detail)


class QualityError(HTTPException):
    """Exception raised when output quality is too low"""
    def __init__(self):
        detail = (
            "The generated output didn't meet our quality standards after multiple attempts. "
            "Your credits have been refunded. Please try again with a different image or style."
        )
        super().__init__(status_code=422, detail=detail)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """
    Custom exception handler to format HTTPException in standardized response format
    """
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(
            message=exc.detail,
            data={"status_code": exc.status_code}
        )
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Custom exception handler for validation errors
    """
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=error_response(
            message="Validation error",
            data={"errors": exc.errors()}
        )
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catch-all exception handler for unexpected errors
    """
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response(
            message="An unexpected error occurred",
            data={"error": str(exc)}
        )
    )
