# middleware/rate_limit.py
"""
Rate limiting middleware for FastAPI.
Limits requests per API key to prevent abuse.
"""
from fastapi import Request, HTTPException, Header
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from typing import Optional
from datetime import datetime, timedelta
from collections import defaultdict
import time
import logging

logger = logging.getLogger(__name__)

class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware.
    Tracks requests per API key and blocks if limit exceeded.
    """
    
    def __init__(self, app: ASGIApp, requests_per_minute: int = 60, requests_per_hour: int = 1000):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        
        # In-memory store: {api_key: [(timestamp, ...), ...]}
        # In production, use Redis for distributed rate limiting
        self.request_times: dict[str, list[float]] = defaultdict(list)
        self._cleanup_interval = 60  # Clean up old entries every 60 seconds
        self._last_cleanup = time.time()
    
    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health checks, docs, and auth
        if request.url.path in ["/health", "/docs", "/openapi.json", "/"]:
            return await call_next(request)
        if request.url.path.startswith("/api/v1/auth/"):
            return await call_next(request)
        
        # Get API key from header
        api_key = request.headers.get("X-API-Key")
        
        if not api_key:
            # No API key = no rate limiting (public endpoints like /organizations)
            return await call_next(request)
        
        # Clean up old entries periodically
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            self._cleanup_old_entries(current_time)
            self._last_cleanup = current_time
        
        # Check rate limits
        if not self._check_rate_limit(api_key, current_time):
            logger.warning(f"Rate limit exceeded for API key: {api_key[:10]}...")
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Rate limit exceeded",
                    "message": f"Too many requests. Limit: {self.requests_per_minute}/min, {self.requests_per_hour}/hour",
                    "retry_after": 60
                },
                headers={"Retry-After": "60"}
            )
        
        # Record request
        self.request_times[api_key].append(current_time)
        
        # Process request
        response = await call_next(request)
        return response
    
    def _check_rate_limit(self, api_key: str, current_time: float) -> bool:
        """Check if request is within rate limits."""
        times = self.request_times[api_key]
        
        # Remove entries older than 1 hour
        one_hour_ago = current_time - 3600
        times[:] = [t for t in times if t > one_hour_ago]
        
        # Check hourly limit (before adding this request)
        if len(times) >= self.requests_per_hour:
            return False
        
        # Check per-minute limit (last 60 seconds, before adding this request)
        one_minute_ago = current_time - 60
        recent_requests = [t for t in times if t > one_minute_ago]
        
        if len(recent_requests) >= self.requests_per_minute:
            return False
        
        return True
    
    def _cleanup_old_entries(self, current_time: float):
        """Remove old entries to prevent memory leak."""
        one_hour_ago = current_time - 3600
        
        keys_to_remove = []
        for api_key, times in self.request_times.items():
            times[:] = [t for t in times if t > one_hour_ago]
            if not times:
                keys_to_remove.append(api_key)
        
        for key in keys_to_remove:
            del self.request_times[key]
