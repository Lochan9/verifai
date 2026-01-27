# database/models.py
from sqlalchemy import (
    Column, String, Integer, Float, DateTime, Boolean, 
    Text, ForeignKey, JSON, Enum as SQLEnum
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
import uuid

Base = declarative_base()

# Enums
class ProcessingStatus(str, enum.Enum):
    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    VALIDATION_FAILED = "validation_failed"

class InvoiceType(str, enum.Enum):
    STANDARD = "standard"
    CREDIT_NOTE = "credit_note"
    DEBIT_NOTE = "debit_note"
    PROFORMA = "proforma"

# Multi-tenant Organizations
class Organization(Base):
    __tablename__ = "organizations"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    api_key = Column(String(255), unique=True, index=True)
    
    # Settings
    settings = Column(JSON, default=dict)  # Validation thresholds, rules, etc.
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Subscription info
    is_active = Column(Boolean, default=True)
    plan_tier = Column(String(50), default="free")  # free, basic, pro, enterprise
    
    # Relationships
    invoices = relationship("Invoice", back_populates="organization", cascade="all, delete-orphan")
    vendors = relationship("Vendor", back_populates="organization", cascade="all, delete-orphan")
    webhooks = relationship("Webhook", back_populates="organization", cascade="all, delete-orphan")
    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")


# Users (email/password auth, one per org for signup flow)
class User(Base):
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    organization_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    organization = relationship("Organization", back_populates="users")

# Main Invoice Table
class Invoice(Base):
    __tablename__ = "invoices"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    
    # File info
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)  # S3/Cloud Storage path
    file_size = Column(Integer)
    file_type = Column(String(50))  # pdf, png, jpg
    
    # Processing status
    status = Column(SQLEnum(ProcessingStatus), default=ProcessingStatus.UPLOADED, index=True)
    celery_task_id = Column(String(255), index=True)  # Track async job
    
    # Extracted data (from Document AI)
    invoice_type = Column(SQLEnum(InvoiceType), default=InvoiceType.STANDARD)
    invoice_number = Column(String(100), index=True)
    invoice_date = Column(DateTime, index=True)
    due_date = Column(DateTime)
    purchase_order_number = Column(String(100), index=True)
    
    # Amounts
    currency = Column(String(3), default="USD")
    subtotal = Column(Float)
    tax_amount = Column(Float)
    total_amount = Column(Float, index=True)
    
    # Vendor info (denormalized for quick access)
    vendor_id = Column(String(36), ForeignKey("vendors.id"), index=True)
    vendor_name = Column(String(255), index=True)
    vendor_address = Column(Text)
    vendor_tax_id = Column(String(50))
    
    # Customer/Buyer info
    customer_name = Column(String(255))
    customer_address = Column(Text)
    
    # OCR confidence scores
    ocr_confidence_avg = Column(Float)  # Average confidence across all fields
    ocr_confidence_scores = Column(JSON)  # Detailed scores per field
    
    # Raw OCR data
    document_ai_response = Column(JSON)  # Full Document AI response for debugging
    
    # Validation results
    is_valid = Column(Boolean, default=True)
    validation_errors = Column(JSON, default=[])  # List of validation errors
    validation_warnings = Column(JSON, default=[])  # List of warnings
    fraud_score = Column(Float, default=0.0)  # 0-100, calculated by fraud detection
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    processed_at = Column(DateTime)
    
    # Metadata
    meta_data = Column(JSON, default={})  # Custom fields, tags, etc.
    
    # Relationships
    organization = relationship("Organization", back_populates="invoices")
    vendor = relationship("Vendor", back_populates="invoices")
    line_items = relationship("InvoiceLineItem", back_populates="invoice", cascade="all, delete-orphan")
    processing_logs = relationship("ProcessingLog", back_populates="invoice", cascade="all, delete-orphan")

# Invoice Line Items
class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    invoice_id = Column(String(36), ForeignKey("invoices.id"), nullable=False, index=True)
    tenant_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    
    # Line item details
    line_number = Column(Integer)  # Order in the invoice
    description = Column(Text)
    product_code = Column(String(100))
    quantity = Column(Float)
    unit_price = Column(Float)
    unit_of_measure = Column(String(50))  # ea, kg, lb, etc.
    
    # Amounts
    line_total = Column(Float)
    tax_rate = Column(Float)  # Percentage
    tax_amount = Column(Float)
    discount_amount = Column(Float)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    invoice = relationship("Invoice", back_populates="line_items")

# Vendor Master Data
class Vendor(Base):
    __tablename__ = "vendors"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    
    # Vendor identification
    name = Column(String(255), nullable=False, index=True)
    tax_id = Column(String(50), index=True)  # VAT, EIN, etc.
    email = Column(String(255))
    phone = Column(String(50))
    website = Column(String(255))
    
    # Address
    address_line1 = Column(String(255))
    address_line2 = Column(String(255))
    city = Column(String(100))
    state = Column(String(100))
    postal_code = Column(String(20))
    country = Column(String(100))
    
    # Business info
    industry = Column(String(100))
    duns_number = Column(String(20))  # Dun & Bradstreet ID
    
    # Validation status
    is_verified = Column(Boolean, default=False)
    is_whitelisted = Column(Boolean, default=False)
    is_blacklisted = Column(Boolean, default=False)
    risk_level = Column(String(20), default="medium")  # low, medium, high
    
    # Statistics
    total_invoices = Column(Integer, default=0)
    total_amount = Column(Float, default=0.0)
    average_invoice_amount = Column(Float, default=0.0)
    first_invoice_date = Column(DateTime)
    last_invoice_date = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Metadata
    notes = Column(Text)
    meta_data = Column(JSON, default={})
    
    # Relationships
    organization = relationship("Organization", back_populates="vendors")
    invoices = relationship("Invoice", back_populates="vendor")

# Processing Logs (Audit Trail)
class ProcessingLog(Base):
    __tablename__ = "processing_logs"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    invoice_id = Column(String(36), ForeignKey("invoices.id"), nullable=False, index=True)
    tenant_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    
    # Log details
    status = Column(SQLEnum(ProcessingStatus), nullable=False)
    message = Column(Text)
    error_details = Column(JSON)  # Stack traces, error codes, etc.
    
    # Performance metrics
    processing_time_ms = Column(Integer)  # Milliseconds
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    invoice = relationship("Invoice", back_populates="processing_logs")

# Webhooks for notifications
class Webhook(Base):
    __tablename__ = "webhooks"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(36), ForeignKey("organizations.id"), nullable=False, index=True)
    
    # Webhook config
    url = Column(String(512), nullable=False)
    event_type = Column(String(50), nullable=False)  # invoice.completed, invoice.failed, etc.
    is_active = Column(Boolean, default=True)
    secret = Column(String(255))  # For signature verification
    
    # Retry config
    max_retries = Column(Integer, default=3)
    retry_count = Column(Integer, default=0)
    last_triggered_at = Column(DateTime)
    last_status_code = Column(Integer)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    organization = relationship("Organization", back_populates="webhooks")

# Database indexes for performance
# These are created in Alembic migrations, but documented here for reference:
# - invoices: (tenant_id, status, created_at)
# - invoices: (tenant_id, invoice_number)
# - invoices: (tenant_id, vendor_id, invoice_date)
# - vendors: (tenant_id, name)
# - vendors: (tenant_id, tax_id)
# - processing_logs: (invoice_id, created_at)