"""
Retry utilities for handling transient failures with exponential backoff
"""
import asyncio
import functools
from typing import Callable, TypeVar, Any
import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')


def async_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,)
):
    """
    Decorator for async functions to retry on failure with exponential backoff.
    
    Args:
        max_attempts: Maximum number of retry attempts (default: 3)
        base_delay: Initial delay between retries in seconds (default: 1.0)
        max_delay: Maximum delay between retries in seconds (default: 60.0)
        exponential_base: Base for exponential backoff (default: 2.0)
        exceptions: Tuple of exception types to catch and retry (default: all)
        
    Example:
        @async_retry(max_attempts=3, base_delay=2.0)
        async def call_external_api():
            # API call that might fail
            pass
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            attempt = 1
            
            while attempt <= max_attempts:
                try:
                    return await func(*args, **kwargs)
                    
                except exceptions as e:
                    if attempt >= max_attempts:
                        # Final attempt failed - re-raise the exception
                        logger.error(
                            f"{func.__name__} failed after {max_attempts} attempts: {e}"
                        )
                        raise
                    
                    # Calculate delay with exponential backoff
                    delay = min(
                        base_delay * (exponential_base ** (attempt - 1)),
                        max_delay
                    )
                    
                    logger.warning(
                        f"{func.__name__} attempt {attempt}/{max_attempts} failed: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    
                    await asyncio.sleep(delay)
                    attempt += 1
            
        return wrapper
    return decorator


def calculate_backoff_delay(
    attempt: int,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0
) -> float:
    """
    Calculate exponential backoff delay for a given attempt number.
    
    Formula: min(base_delay * (exponential_base ^ (attempt - 1)), max_delay)
    
    Args:
        attempt: Current attempt number (1-indexed)
        base_delay: Base delay in seconds
        max_delay: Maximum delay cap
        exponential_base: Base for exponential calculation
        
    Returns:
        Delay in seconds
        
    Examples:
        attempt=1, base=1.0 -> 1.0s
        attempt=2, base=1.0 -> 2.0s
        attempt=3, base=1.0 -> 4.0s
        attempt=4, base=1.0 -> 8.0s
        attempt=10, base=1.0, max=60 -> 60.0s (capped)
    """
    delay = base_delay * (exponential_base ** (attempt - 1))
    return min(delay, max_delay)
