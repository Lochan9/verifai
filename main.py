# main.py
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, Depends, HTTPException, Header, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, OperationalError
from typing import Optional, List
import uuid
from datetime import datetime
import logging

from config import settings
from database.connection import get_db, init_db
from database.models import (
    Organization, Invoice, Vendor, Webhook, User, ProcessingStatus, ProcessingLog
)
from passlib.context import CryptContext

password_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
from services.storage_service import storage_service
from tasks.process_invoice import process_invoice_task
from schemas import (
    OrganizationCreate, OrganizationResponse,
    AuthSignup, AuthLogin, AuthResponse, OrgSummary,
    InvoiceUploadResponse, InvoiceDetailResponse, InvoiceListResponse, InvoiceListItem,
    VendorResponse, WebhookCreate, WebhookResponse, ProcessingLogResponse, SuccessResponse,
)

# Configure logging first
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Lifespan event handler (replaces deprecated on_event)
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database on startup."""
    # Startup
    init_db()
    logger.info(f"{settings.APP_NAME} v{settings.APP_VERSION} started")
    yield
    # Shutdown (if needed)
    logger.info(f"{settings.APP_NAME} shutting down")

# Initialize FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    description="""
    Enterprise-grade invoice processing and validation API.
    
    ## Features
    
    * **Document AI OCR**: Extract 20+ fields from PDF, PNG, or JPG invoices
    * **Validation**: Duplicate detection, business rules, data quality checks
    * **Fraud Detection**: Anomaly detection and risk scoring
    * **Webhooks**: Real-time notifications for invoice events
    * **Multi-tenant**: Complete data isolation per organization
    * **Audit Trail**: Full processing logs for compliance
    
    ## Authentication
    
    All API endpoints (except `/api/v1/organizations` and `/health`) require an API key.
    Include it in the `X-API-Key` header.
    
    ## Processing Flow
    
    1. Upload invoice via `POST /api/v1/invoices/upload`
    2. Invoice is queued and processed asynchronously
    3. Document AI extracts data
    4. Validation and fraud detection run
    5. Results saved to database
    6. Webhooks triggered (if configured)
    
    Average processing time: ~4.6 seconds
    """,
    contact={
        "name": "VerifAI Support",
        "url": "https://verifai.example.com/support",
    },
    license_info={
        "name": "Proprietary",
    },
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logging middleware (first, to log all requests)
from middleware.logging import LoggingMiddleware
app.add_middleware(LoggingMiddleware)

# Rate limiting middleware
from middleware.rate_limit import RateLimitMiddleware
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=300,  # 300 requests per minute per API key (generous limit for dashboard)
    requests_per_hour=10000   # 10000 requests per hour per API key (generous limit for active usage)
)

# Enhanced error handlers
from middleware.error_handler import (
    validation_exception_handler,
    http_exception_handler,
    general_exception_handler
)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

# Authentication dependency
async def get_current_organization(
    x_api_key: str = Header(..., description="API key for authentication"),
    db: Session = Depends(get_db)
) -> Organization:
    """
    Validate API key and return organization.
    """
    org = db.query(Organization).filter(
        Organization.api_key == x_api_key,
        Organization.is_active == True
    ).first()
    
    if not org:
        raise HTTPException(status_code=401, detail="Invalid or inactive API key")
    
    return org

# ============================================================================
# ORGANIZATION ENDPOINTS
# ============================================================================

@app.post("/api/v1/organizations", response_model=OrganizationResponse)
def create_organization(
    org_data: OrganizationCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new organization (tenant).
    In production, this would be called by your registration/onboarding process.
    """
    # Check if email already exists
    existing = db.query(Organization).filter(Organization.email == org_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Organization with this email already exists")
    
    # Create organization
    org = Organization(
        name=org_data.name,
        email=org_data.email,
        api_key=f"vfai_{uuid.uuid4().hex}"  # Generate API key
    )
    db.add(org)
    db.commit()
    db.refresh(org)
    
    return org

@app.get("/api/v1/organizations/me", response_model=OrganizationResponse)
def get_current_org_info(
    current_org: Organization = Depends(get_current_organization)
):
    """
    Get current organization information.
    """
    return current_org

# ============================================================================
# AUTH ENDPOINTS (email/password)
# ============================================================================

@app.post("/api/v1/auth/signup", response_model=AuthResponse)
def auth_signup(data: AuthSignup, db: Session = Depends(get_db)):
    """
    Sign up: create organization + user. Returns api_key for API access.
    """
    try:
        existing_org = db.query(Organization).filter(Organization.email == data.email).first()
        if existing_org:
            raise HTTPException(status_code=400, detail="An account with this email already exists")
        existing_user = db.query(User).filter(User.email == data.email).first()
        if existing_user:
            raise HTTPException(status_code=400, detail="An account with this email already exists")

        # Validate password length (8-20 characters)
        # Pydantic already validates min_length=8 and max_length=20, but we double-check here
        if len(data.password) < 8:
            raise HTTPException(
                status_code=400,
                detail="Password must be at least 8 characters.",
            )
        if len(data.password) > 20:
            raise HTTPException(
                status_code=400,
                detail="Password cannot exceed 20 characters.",
            )
        
        org = Organization(
            name=data.name,
            email=data.email,
            api_key=f"vfai_{uuid.uuid4().hex}",
        )
        db.add(org)
        db.flush()
        
        # Hash password with error handling for bcrypt compatibility issues
        try:
            password_hash = password_ctx.hash(data.password)
        except ValueError as hash_err:
            err_msg = str(hash_err).lower()
            # If bcrypt throws 72-byte error for a valid-length password, it's a version issue
            if "password" in err_msg and ("72" in err_msg or "byte" in err_msg) and len(data.password) <= 20:
                logger.error("Bcrypt version compatibility issue: %s (password length: %d)", hash_err, len(data.password))
                raise HTTPException(
                    status_code=500,
                    detail="Password hashing service error. Please ensure bcrypt is properly installed: pip install bcrypt==4.1.2",
                )
            # Re-raise other ValueErrors to be caught by outer handler
            raise
        
        user = User(
            email=data.email,
            password_hash=password_hash,
            organization_id=org.id,
        )
        db.add(user)
        db.commit()
        db.refresh(org)
        return AuthResponse(
            api_key=org.api_key,
            organization=OrgSummary(id=org.id, name=org.name, email=org.email),
        )
    except HTTPException:
        raise
    except IntegrityError as e:
        db.rollback()
        logger.warning("Signup IntegrityError: %s", e)
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists",
        )
    except OperationalError as e:
        db.rollback()
        logger.exception("Signup OperationalError: %s", e)
        err = str(e).lower()
        if "does not exist" in err or "relation" in err or "table" in err:
            raise HTTPException(
                status_code=503,
                detail="Database schema may be out of date. Restart the API to initialize tables, or run migrations.",
            )
        raise HTTPException(
            status_code=503,
            detail="Database temporarily unavailable. Please try again later.",
        )
    except ValueError as e:
        db.rollback()
        err_msg = str(e).lower()
        password_len = len(data.password)
        # Log the actual error for debugging
        logger.error("Signup ValueError caught: %s (full error: %s, password length: %d)", 
                     e, repr(e), password_len)
        
        # Check if this is a bcrypt 72-byte error, but only if password is actually > 20 chars
        # (bcrypt may throw this error due to version issues even for short passwords)
        if "password" in err_msg and ("cannot be longer than 72 bytes" in err_msg or "exceed 72" in err_msg or "truncate" in err_msg):
            if password_len > 20:
                # Password is actually too long
                raise HTTPException(
                    status_code=400,
                    detail="Password cannot exceed 20 characters.",
                )
            else:
                # Password is valid length but bcrypt is failing - likely version issue
                logger.error("Bcrypt error for valid password length (%d chars). This may indicate a bcrypt/passlib version compatibility issue.", password_len)
                raise HTTPException(
                    status_code=500,
                    detail="Password hashing failed. Please contact support or try again later.",
                )
        
        # For other ValueErrors, include the actual error message for debugging
        error_detail = str(e)
        if getattr(settings, "DEBUG", False):
            error_detail = f"Validation error: {error_detail} (password length: {password_len})"
        raise HTTPException(status_code=400, detail=error_detail)
    except Exception as e:
        db.rollback()
        logger.exception("Signup unexpected error: %s", e)
        detail = "Sign-up failed. Please try again or contact support."
        if getattr(settings, "DEBUG", False):
            detail = f"Sign-up failed: {type(e).__name__}: {e!s}"
        raise HTTPException(status_code=500, detail=detail)


@app.post("/api/v1/auth/login", response_model=AuthResponse)
def auth_login(data: AuthLogin, db: Session = Depends(get_db)):
    """
    Log in with email + password. Returns api_key for API access.
    """
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not password_ctx.verify(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org or not org.is_active:
        raise HTTPException(status_code=403, detail="Organization is inactive")
    return AuthResponse(
        api_key=org.api_key,
        organization=OrgSummary(id=org.id, name=org.name, email=org.email),
    )


# ============================================================================
# INVOICE ENDPOINTS
# ============================================================================

@app.post("/api/v1/invoices/upload", response_model=InvoiceUploadResponse)
async def upload_invoice(
    file: UploadFile = File(..., description="Invoice file (PDF, PNG, or JPG)"),
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Upload an invoice for processing.
    
    The invoice will be:
    1. Validated (file type, size)
    2. Stored in cloud storage
    3. Queued for OCR processing
    4. Processed asynchronously with Document AI
    5. Validated and enriched
    
    You can poll the status using GET /api/v1/invoices/{invoice_id}
    or register a webhook to get notified when processing completes.
    """
    try:
        # Read file content
        file_content = await file.read()
        
        # Validate and save file
        file_path, file_type, file_size = storage_service.save_upload(
            file_content=file_content,
            filename=file.filename,
            tenant_id=current_org.id
        )
        
        # Create invoice record
        invoice = Invoice(
            tenant_id=current_org.id,
            filename=file.filename,
            file_path=file_path,
            file_size=file_size,
            file_type=file_type,
            status=ProcessingStatus.UPLOADED
        )
        db.add(invoice)
        db.commit()
        db.refresh(invoice)
        
        # Queue for processing
        task = process_invoice_task.delay(invoice.id)
        invoice.celery_task_id = task.id
        invoice.status = ProcessingStatus.QUEUED
        db.commit()
        
        return InvoiceUploadResponse(
            invoice_id=invoice.id,
            filename=invoice.filename,
            status=invoice.status,
            message="Invoice uploaded and queued for processing",
            celery_task_id=task.id
        )
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.get("/api/v1/invoices", response_model=InvoiceListResponse)
def list_invoices(
    status: Optional[ProcessingStatus] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    List all invoices for the organization.
    """
    query = db.query(Invoice).filter(Invoice.tenant_id == current_org.id)
    
    # Filter by status if provided
    if status:
        query = query.filter(Invoice.status == status)
    
    # Get total count
    total = query.count()
    
    # Paginate
    offset = (page - 1) * page_size
    invoices = query.order_by(Invoice.created_at.desc()).offset(offset).limit(page_size).all()
    
    return InvoiceListResponse(
        invoices=invoices,
        total=total,
        page=page,
        page_size=page_size
    )

@app.get("/api/v1/invoices/{invoice_id}", response_model=InvoiceDetailResponse)
def get_invoice(
    invoice_id: str,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Get detailed information about a specific invoice.
    """
    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id,
        Invoice.tenant_id == current_org.id
    ).first()
    
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    return invoice

@app.get("/api/v1/invoices/{invoice_id}/logs", response_model=List[ProcessingLogResponse])
def get_invoice_logs(
    invoice_id: str,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Get processing logs for an invoice (audit trail).
    """
    # Verify invoice belongs to organization
    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id,
        Invoice.tenant_id == current_org.id
    ).first()
    
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    logs = db.query(ProcessingLog).filter(
        ProcessingLog.invoice_id == invoice_id
    ).order_by(ProcessingLog.created_at.asc()).all()
    
    return logs

@app.delete("/api/v1/invoices/{invoice_id}", response_model=SuccessResponse)
def delete_invoice(
    invoice_id: str,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Delete an invoice and its associated data.
    """
    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id,
        Invoice.tenant_id == current_org.id
    ).first()
    
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    # Delete file from storage
    storage_service.delete_file(invoice.file_path)
    
    # Delete from database (cascade will handle line items and logs)
    db.delete(invoice)
    db.commit()
    
    return SuccessResponse(message="Invoice deleted successfully")

# ============================================================================
# VENDOR ENDPOINTS
# ============================================================================

@app.get("/api/v1/vendors", response_model=List[VendorResponse])
def list_vendors(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    List all vendors for the organization.
    """
    offset = (page - 1) * page_size
    vendors = db.query(Vendor).filter(
        Vendor.tenant_id == current_org.id
    ).order_by(Vendor.total_amount.desc()).offset(offset).limit(page_size).all()
    
    return vendors

@app.get("/api/v1/vendors/{vendor_id}", response_model=VendorResponse)
def get_vendor(
    vendor_id: str,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Get detailed information about a specific vendor.
    """
    vendor = db.query(Vendor).filter(
        Vendor.id == vendor_id,
        Vendor.tenant_id == current_org.id
    ).first()
    
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    return vendor

@app.patch("/api/v1/vendors/{vendor_id}/whitelist")
def whitelist_vendor(
    vendor_id: str,
    whitelist: bool,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Add or remove vendor from whitelist.
    """
    vendor = db.query(Vendor).filter(
        Vendor.id == vendor_id,
        Vendor.tenant_id == current_org.id
    ).first()
    
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    vendor.is_whitelisted = whitelist
    if whitelist:
        vendor.is_blacklisted = False  # Can't be both
    db.commit()
    
    return SuccessResponse(
        message=f"Vendor {'added to' if whitelist else 'removed from'} whitelist"
    )

@app.patch("/api/v1/vendors/{vendor_id}/blacklist")
def blacklist_vendor(
    vendor_id: str,
    blacklist: bool,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Add or remove vendor from blacklist.
    """
    vendor = db.query(Vendor).filter(
        Vendor.id == vendor_id,
        Vendor.tenant_id == current_org.id
    ).first()
    
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    vendor.is_blacklisted = blacklist
    if blacklist:
        vendor.is_whitelisted = False  # Can't be both
    db.commit()
    
    return SuccessResponse(
        message=f"Vendor {'added to' if blacklist else 'removed from'} blacklist"
    )

# ============================================================================
# WEBHOOK ENDPOINTS
# ============================================================================

@app.post("/api/v1/webhooks", response_model=WebhookResponse)
def create_webhook(
    webhook_data: WebhookCreate,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Register a webhook URL to receive event notifications.
    
    Events:
    - invoice.completed: Sent when invoice processing completes successfully
    - invoice.failed: Sent when invoice processing fails
    - invoice.validation_failed: Sent when validation rules fail
    """
    webhook = Webhook(
        tenant_id=current_org.id,
        url=webhook_data.url,
        event_type=webhook_data.event_type,
        secret=webhook_data.secret or f"whsec_{uuid.uuid4().hex}"
    )
    db.add(webhook)
    db.commit()
    db.refresh(webhook)
    
    return webhook

@app.get("/api/v1/webhooks", response_model=List[WebhookResponse])
def list_webhooks(
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    List all registered webhooks.
    """
    webhooks = db.query(Webhook).filter(
        Webhook.tenant_id == current_org.id
    ).all()
    return webhooks

@app.delete("/api/v1/webhooks/{webhook_id}", response_model=SuccessResponse)
def delete_webhook(
    webhook_id: str,
    current_org: Organization = Depends(get_current_organization),
    db: Session = Depends(get_db)
):
    """
    Delete a webhook.
    """
    webhook = db.query(Webhook).filter(
        Webhook.id == webhook_id,
        Webhook.tenant_id == current_org.id
    ).first()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    db.delete(webhook)
    db.commit()
    
    return SuccessResponse(message="Webhook deleted successfully")

# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.get("/health")
def health_check():
    """
    Health check endpoint for monitoring.
    """
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.utcnow().isoformat()
    }

# Serve frontend (SPA) when built
_frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if _frontend_dist.is_dir():
    _assets = _frontend_dist / "assets"
    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        """Serve index.html for SPA routes (everything not API/docs/health/assets)."""
        if full_path.startswith("api") or full_path == "health" or full_path.startswith("docs") or full_path == "openapi.json":
            raise HTTPException(status_code=404, detail="Not found")
        index = _frontend_dist / "index.html"
        if not index.is_file():
            raise HTTPException(status_code=404, detail="Frontend not built")
        return FileResponse(str(index))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)