# schemas.py
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict
from datetime import datetime
from database.models import ProcessingStatus, InvoiceType

# Organization schemas
class OrganizationCreate(BaseModel):
    name: str
    email: str

def _email_looks_valid(v: str) -> str:
    s = (v or "").strip()
    if not s or "@" not in s or s.count("@") != 1:
        raise ValueError("Invalid email format")
    return s

class AuthSignup(BaseModel):
    email: str = Field(..., min_length=1, description="Email address")
    password: str = Field(..., min_length=8, max_length=20, description="8-20 characters")
    name: str = Field(..., min_length=1, description="Organization name")

    @validator("email")
    def check_email(cls, v: str) -> str:
        return _email_looks_valid(v)

class AuthLogin(BaseModel):
    email: str = Field(..., min_length=1)
    password: str

    @validator("email")
    def check_email(cls, v: str) -> str:
        return _email_looks_valid(v)

class OrgSummary(BaseModel):
    id: str
    name: str
    email: str

class AuthResponse(BaseModel):
    api_key: str
    organization: OrgSummary

class OrganizationResponse(BaseModel):
    id: str
    name: str
    email: str
    api_key: str
    is_active: bool
    plan_tier: str
    created_at: datetime
    
    class Config:
        from_attributes = True

# Invoice upload response
class InvoiceUploadResponse(BaseModel):
    invoice_id: str
    filename: str
    status: ProcessingStatus
    message: str
    celery_task_id: Optional[str] = None

# Invoice detail response
class LineItemResponse(BaseModel):
    id: str
    line_number: Optional[int]
    description: Optional[str]
    product_code: Optional[str]
    quantity: Optional[float]
    unit_price: Optional[float]
    line_total: Optional[float]
    
    class Config:
        from_attributes = True

class InvoiceDetailResponse(BaseModel):
    # IDs
    id: str
    tenant_id: str
    
    # File info
    filename: str
    file_size: Optional[int]
    file_type: Optional[str]
    
    # Status
    status: ProcessingStatus
    
    # Extracted data
    invoice_type: Optional[InvoiceType]
    invoice_number: Optional[str]
    invoice_date: Optional[datetime]
    due_date: Optional[datetime]
    purchase_order_number: Optional[str]
    
    # Amounts
    currency: Optional[str]
    subtotal: Optional[float]
    tax_amount: Optional[float]
    total_amount: Optional[float]
    
    # Vendor
    vendor_id: Optional[str]
    vendor_name: Optional[str]
    vendor_address: Optional[str]
    vendor_tax_id: Optional[str]
    
    # Customer
    customer_name: Optional[str]
    customer_address: Optional[str]
    
    # Quality metrics
    ocr_confidence_avg: Optional[float]
    
    # Validation
    is_valid: bool
    validation_errors: List[Dict] = []
    validation_warnings: List[Dict] = []
    fraud_score: float = 0.0
    
    # Line items
    line_items: List[LineItemResponse] = []
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    processed_at: Optional[datetime]
    
    class Config:
        from_attributes = True

# Invoice list response (simplified)
class InvoiceListItem(BaseModel):
    id: str
    filename: str
    status: ProcessingStatus
    invoice_number: Optional[str]
    invoice_date: Optional[datetime]
    vendor_name: Optional[str]
    total_amount: Optional[float]
    currency: Optional[str]
    created_at: datetime
    processed_at: Optional[datetime]
    validation_errors: Optional[List[Dict]] = []  # Include validation errors to detect duplicates
    validation_warnings: Optional[List[Dict]] = []  # Include validation warnings to detect issues
    fraud_score: Optional[float] = None  # Include fraud score for AI insights
    ocr_confidence_avg: Optional[float] = None  # Include OCR confidence for AI insights
    
    @validator('validation_errors', pre=True)
    def ensure_errors_list(cls, v):
        return v if v is not None and isinstance(v, list) else []
    
    @validator('validation_warnings', pre=True)
    def ensure_warnings_list(cls, v):
        return v if v is not None and isinstance(v, list) else []
    
    class Config:
        from_attributes = True

class InvoiceListResponse(BaseModel):
    invoices: List[InvoiceListItem]
    total: int
    page: int
    page_size: int

# Vendor response
class VendorResponse(BaseModel):
    id: str
    name: str
    tax_id: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    address_line1: Optional[str]
    city: Optional[str]
    country: Optional[str]
    is_verified: bool
    is_whitelisted: bool
    is_blacklisted: bool
    risk_level: str
    total_invoices: int
    total_amount: float
    average_invoice_amount: float
    created_at: datetime
    
    class Config:
        from_attributes = True

# Webhook schemas
class WebhookCreate(BaseModel):
    url: str = Field(..., description="HTTPS URL to send webhooks to")
    event_type: str = Field(..., description="Event type (e.g., invoice.completed)")
    secret: Optional[str] = Field(None, description="Secret for signature verification")
    
    @validator('url')
    def validate_url(cls, v):
        if not v.startswith('https://'):
            raise ValueError('Webhook URL must use HTTPS')
        return v
    
    @validator('event_type')
    def validate_event_type(cls, v):
        allowed = ['invoice.completed', 'invoice.failed', 'invoice.validation_failed']
        if v not in allowed:
            raise ValueError(f'Event type must be one of: {", ".join(allowed)}')
        return v

class WebhookResponse(BaseModel):
    id: str
    url: str
    event_type: str
    is_active: bool
    created_at: datetime
    last_triggered_at: Optional[datetime]
    
    class Config:
        from_attributes = True

# Processing log response
class ProcessingLogResponse(BaseModel):
    id: str
    status: ProcessingStatus
    message: str
    created_at: datetime
    processing_time_ms: Optional[int]
    
    class Config:
        from_attributes = True

# Generic success response
class SuccessResponse(BaseModel):
    success: bool = True
    message: str

# Error response
class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    details: Optional[Dict] = None