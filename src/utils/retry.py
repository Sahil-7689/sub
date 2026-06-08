import logging
import requests
import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception,
    before_sleep_log
)

logger = logging.getLogger("outreach.retry")

def is_retryable_exception(exception: Exception) -> bool:
    """Determines if an exception is transient and should be retried."""
    # HTTP requests errors (timeouts, network issues, or 5xx/429 status codes)
    if isinstance(exception, requests.RequestException):
        if exception.response is not None:
            status_code = exception.response.status_code
            if status_code == 429 or 500 <= status_code < 600:
                return True
            return False  # Do not retry client errors like 400, 401, 403, 404
        return True  # ConnectionError, Timeout, etc. are retryable

    if isinstance(exception, httpx.RequestError):
        return True
    if isinstance(exception, httpx.HTTPStatusError):
        status_code = exception.response.status_code
        if status_code == 429 or 500 <= status_code < 600:
            return True
        return False

    return False

# Standard retry decorator for API requests
api_retry_decorator = retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, min=2, max=60),
    retry=retry_if_exception(is_retryable_exception),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True
)
