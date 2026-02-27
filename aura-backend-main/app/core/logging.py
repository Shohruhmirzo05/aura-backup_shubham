"""
Structured logging utilities with context
"""
import logging
import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any
import uuid

# Configure logging format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class ContextLogger:
    """Logger with structured context for better debugging and monitoring"""
    
    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
    
    def _format_message(
        self, 
        message: str, 
        job_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        error_category: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None
    ) -> str:
        """Format log message with structured context"""
        context = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": message
        }
        
        if job_id:
            context["job_id"] = str(job_id)
        if user_id:
            context["user_id"] = str(user_id)
        if error_category:
            context["error_category"] = error_category
        if extra:
            context.update(extra)
        
        return json.dumps(context, default=str)
    
    def info(
        self, 
        message: str, 
        job_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        **kwargs
    ):
        """Log info message with context"""
        formatted = self._format_message(message, job_id, user_id, extra=kwargs)
        self.logger.info(formatted)
    
    def warning(
        self, 
        message: str, 
        job_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        error_category: Optional[str] = None,
        **kwargs
    ):
        """Log warning message with context"""
        formatted = self._format_message(
            message, job_id, user_id, error_category, extra=kwargs
        )
        self.logger.warning(formatted)
    
    def error(
        self, 
        message: str, 
        job_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        error_category: Optional[str] = None,
        exception: Optional[Exception] = None,
        **kwargs
    ):
        """Log error message with context and exception details"""
        if exception:
            kwargs["exception_type"] = type(exception).__name__
            kwargs["exception_message"] = str(exception)
        
        formatted = self._format_message(
            message, job_id, user_id, error_category, extra=kwargs
        )
        self.logger.error(formatted)
    
    def critical(
        self, 
        message: str, 
        job_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        error_category: Optional[str] = None,
        exception: Optional[Exception] = None,
        **kwargs
    ):
        """Log critical message with context"""
        if exception:
            kwargs["exception_type"] = type(exception).__name__
            kwargs["exception_message"] = str(exception)
        
        formatted = self._format_message(
            message, job_id, user_id, error_category, extra=kwargs
        )
        self.logger.critical(formatted)


def get_logger(name: str) -> ContextLogger:
    """Get a context logger instance"""
    return ContextLogger(name)
