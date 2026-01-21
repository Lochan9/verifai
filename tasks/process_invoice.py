# tasks/process_invoice.py
from tasks.celery_app import celery_app
from database.connection import get_db_context
from database.models import Invoice, ProcessingStatus, ProcessingLog, Vendor, InvoiceLineItem
from services.document_ai_service import document_ai_service
from services.storage_service import storage_service
from services.webhook_service import webhook_service
from datetime import datetime
from sqlalchemy.orm import Session
import logging
import traceback

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, max_retries=3)
def process_invoice_task(self, invoice_id: str):
    """
    Main task to process an invoice through the complete pipeline:
    1. Load invoice from database
    2. Get file content from storage
    3. Process with Document AI
    4. Extract and validate data
    5. Update vendor information
    6. Save results to database
    7. Trigger webhooks
    
    Args:
        invoice_id: UUID of the invoice to process
    """
    start_time = datetime.utcnow()
    
    try:
        with get_db_context() as db:
            # 1. Load invoice
            invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
            if not invoice:
                logger.error(f"Invoice not found: {invoice_id}")
                return {"status": "error", "message": "Invoice not found"}
            
            _update_status(db, invoice, ProcessingStatus.PROCESSING, "Starting processing")
            
            # 2. Get file content
            logger.info(f"Processing invoice {invoice_id}: {invoice.filename}")
            file_content = storage_service.get_file(invoice.file_path)
            
            # Determine MIME type
            mime_type = _get_mime_type(invoice.file_type)
            
            # 3. Process with Document AI
            _update_status(db, invoice, ProcessingStatus.PROCESSING, "Extracting data with Document AI")
            extracted_data = document_ai_service.process_invoice(file_content, mime_type)
            
            # 4. Update invoice with extracted data
            _update_invoice_data(db, invoice, extracted_data)
            
            # 5. Handle vendor
            vendor = _get_or_create_vendor(db, invoice, extracted_data)
            invoice.vendor_id = vendor.id if vendor else None
            
            # 6. Create line items
            _create_line_items(db, invoice, extracted_data.get("line_items", []))
            
            # 7. Mark as completed
            processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
            invoice.processed_at = datetime.utcnow()
            _update_status(
                db, 
                invoice, 
                ProcessingStatus.COMPLETED, 
                f"Processing completed successfully in {processing_time_ms:.0f}ms"
            )
            
            db.commit()
            
            logger.info(f"✓ Invoice {invoice_id} processed successfully")
            
            # 8. Trigger webhooks (async, don't wait)
            webhook_service.trigger_webhook(
                tenant_id=invoice.tenant_id,
                event_type="invoice.completed",
                payload={
                    "invoice_id": invoice_id,
                    "invoice_number": invoice.invoice_number,
                    "total_amount": invoice.total_amount,
                    "vendor_name": invoice.vendor_name,
                    "status": invoice.status.value,
                }
            )
            
            return {
                "status": "success",
                "invoice_id": invoice_id,
                "processing_time_ms": processing_time_ms
            }
    
    except Exception as e:
        logger.error(f"✗ Error processing invoice {invoice_id}: {str(e)}")
        logger.error(traceback.format_exc())
        
        # Update status to failed
        try:
            with get_db_context() as db:
                invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
                if invoice:
                    _update_status(
                        db,
                        invoice,
                        ProcessingStatus.FAILED,
                        f"Processing failed: {str(e)}",
                        error_details={"error": str(e), "traceback": traceback.format_exc()}
                    )
                    db.commit()
                    
                    # Trigger failure webhook
                    webhook_service.trigger_webhook(
                        tenant_id=invoice.tenant_id,
                        event_type="invoice.failed",
                        payload={
                            "invoice_id": invoice_id,
                            "error": str(e),
                            "status": ProcessingStatus.FAILED.value,
                        }
                    )
        except Exception as update_error:
            logger.error(f"Failed to update error status: {str(update_error)}")
        
        # Retry logic
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=60 * (self.request.retries + 1))
        
        return {
            "status": "error",
            "invoice_id": invoice_id,
            "error": str(e)
        }

def _update_status(
    db: Session, 
    invoice: Invoice, 
    status: ProcessingStatus, 
    message: str,
    error_details: dict = None
):
    """Update invoice status and create log entry."""
    invoice.status = status
    invoice.updated_at = datetime.utcnow()
    
    # Create log entry
    log = ProcessingLog(
        invoice_id=invoice.id,
        tenant_id=invoice.tenant_id,
        status=status,
        message=message,
        error_details=error_details
    )
    db.add(log)
    db.flush()

def _get_mime_type(file_type: str) -> str:
    """Convert file type to MIME type."""
    mime_mapping = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
    }
    return mime_mapping.get(file_type.lower(), "application/pdf")

def _update_invoice_data(db: Session, invoice: Invoice, extracted_data: dict):
    """Update invoice with extracted data from Document AI."""
    # Basic fields
    invoice.invoice_number = extracted_data.get("invoice_number")
    invoice.invoice_date = extracted_data.get("invoice_date")
    invoice.due_date = extracted_data.get("due_date")
    invoice.purchase_order_number = extracted_data.get("purchase_order_number")
    invoice.currency = extracted_data.get("currency", "USD")
    
    # Amounts
    invoice.subtotal = extracted_data.get("subtotal")
    invoice.tax_amount = extracted_data.get("tax_amount")
    invoice.total_amount = extracted_data.get("total_amount")
    
    # Vendor info
    invoice.vendor_name = extracted_data.get("vendor_name")
    invoice.vendor_address = extracted_data.get("vendor_address")
    invoice.vendor_tax_id = extracted_data.get("vendor_tax_id")
    
    # Customer info
    invoice.customer_name = extracted_data.get("customer_name")
    invoice.customer_address = extracted_data.get("customer_address")
    
    # Confidence scores
    invoice.ocr_confidence_avg = extracted_data.get("average_confidence")
    invoice.ocr_confidence_scores = extracted_data.get("confidence_scores", {})
    
    # Store raw Document AI response (simplified)
    invoice.document_ai_response = extracted_data.get("raw_response", {})
    
    db.flush()

def _get_or_create_vendor(db: Session, invoice: Invoice, extracted_data: dict) -> Vendor:
    """Get existing vendor or create new one."""
    vendor_name = extracted_data.get("vendor_name")
    vendor_tax_id = extracted_data.get("vendor_tax_id")
    
    if not vendor_name:
        return None
    
    # Try to find existing vendor by tax ID first
    vendor = None
    if vendor_tax_id:
        vendor = db.query(Vendor).filter(
            Vendor.tenant_id == invoice.tenant_id,
            Vendor.tax_id == vendor_tax_id
        ).first()
    
    # If not found by tax ID, try by name
    if not vendor:
        vendor = db.query(Vendor).filter(
            Vendor.tenant_id == invoice.tenant_id,
            Vendor.name == vendor_name
        ).first()
    
    # Create new vendor if not found
    if not vendor:
        vendor = Vendor(
            tenant_id=invoice.tenant_id,
            name=vendor_name,
            tax_id=vendor_tax_id,
            address_line1=extracted_data.get("vendor_address"),
            total_invoices=0,
            total_amount=0.0,
            first_invoice_date=invoice.invoice_date or datetime.utcnow()
        )
        db.add(vendor)
        db.flush()
        logger.info(f"Created new vendor: {vendor_name}")
    
    # Update vendor statistics
    vendor.total_invoices += 1
    vendor.total_amount += invoice.total_amount or 0.0
    vendor.average_invoice_amount = vendor.total_amount / vendor.total_invoices
    vendor.last_invoice_date = invoice.invoice_date or datetime.utcnow()
    vendor.updated_at = datetime.utcnow()
    
    db.flush()
    return vendor

def _create_line_items(db: Session, invoice: Invoice, line_items_data: list):
    """Create invoice line items."""
    for idx, item_data in enumerate(line_items_data, start=1):
        line_item = InvoiceLineItem(
            invoice_id=invoice.id,
            tenant_id=invoice.tenant_id,
            line_number=idx,
            description=item_data.get("description"),
            product_code=item_data.get("product_code"),
            quantity=item_data.get("quantity"),
            unit_price=item_data.get("unit_price"),
            line_total=item_data.get("line_total"),
        )
        db.add(line_item)
    
    if line_items_data:
        logger.info(f"Created {len(line_items_data)} line items for invoice {invoice.id}")
    
    db.flush()