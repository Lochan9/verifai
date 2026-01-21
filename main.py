# main.py
from fastapi import FastAPI, File, UploadFile, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import Optional, List
import uuid
from datetime import datetime

from config import settings
from database.connection import get_db, init_db
from database.models import (
    Organization, Invoice, Vendor, Webhook, ProcessingStatus, ProcessingLog
)
from services.storage_service import storage_service
from tasks.process_invoice import process_invoice_task
from schemas import *

# Initialize FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Enterprise-grade invoice processing and validation API"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize database on startup."""
    # init_db()  # Commented out - initialize separately
    print(f"✓ {settings.APP_NAME} v{settings.APP_VERSION} started")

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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)