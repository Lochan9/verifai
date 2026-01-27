# middleware/logging.py
"""
Request/response logging middleware for monitoring and debugging.
"""
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import logging
import time
import json

logger = logging.getLogger(__name__)

class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Logs all requests and responses for monitoring.
    """
    
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # Extract API key (masked) for logging
        api_key = request.headers.get("X-API-Key", "")
        api_key_masked = f"{api_key[:8]}..." if api_key else "none"
        
        # Log request
        logger.info(
            f"Request: {request.method} {request.url.path} | "
            f"API Key: {api_key_masked} | "
            f"IP: {request.client.host if request.client else 'unknown'}"
        )
        
        # Process request
        response = await call_next(request)
        
        # Calculate processing time
        process_time = time.time() - start_time
        
        # Log response
        logger.info(
            f"Response: {request.method} {request.url.path} | "
            f"Status: {response.status_code} | "
            f"Time: {process_time:.3f}s"
        )
        
        # Add custom header with processing time
        response.headers["X-Process-Time"] = f"{process_time:.3f}"
        
        return response
