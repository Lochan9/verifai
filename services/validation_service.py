# services/validation_service.py
"""
Invoice validation service - checks for duplicates, business rules, and data quality.
"""
from database.connection import get_db_context
from database.models import Invoice, Vendor
from typing import Dict, List, Tuple
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class ValidationService:
    """
    Validates invoices against business rules and checks for duplicates.
    """
    
    def validate_invoice(self, db, invoice: Invoice, extracted_data: dict) -> Tuple[bool, List[Dict], List[Dict]]:
        """
        Validate an invoice and return validation results.
        
        Returns:
            Tuple of (is_valid, errors, warnings)
        """
        errors = []
        warnings = []
        
        # 1. Check for duplicate invoice numbers
        duplicate_error = self._check_duplicate_invoice_number(db, invoice)
        if duplicate_error:
            errors.append(duplicate_error)
        
        # 2. Validate required fields
        required_errors, required_warnings = self._validate_required_fields(extracted_data)
        errors.extend(required_errors)
        warnings.extend(required_warnings)
        
        # 3. Validate amounts (math checks)
        amount_errors, amount_warnings = self._validate_amounts(extracted_data)
        errors.extend(amount_errors)
        warnings.extend(amount_warnings)
        
        # 4. Validate dates
        date_errors, date_warnings = self._validate_dates(extracted_data)
        errors.extend(date_errors)
        warnings.extend(date_warnings)
        
        # 5. Validate vendor
        vendor_warnings = self._validate_vendor(db, invoice, extracted_data)
        warnings.extend(vendor_warnings)
        
        # 6. Validate line items
        line_item_warnings = self._validate_line_items(extracted_data)
        warnings.extend(line_item_warnings)
        
        # 7. Check data quality (confidence thresholds)
        quality_warnings = self._check_data_quality(extracted_data)
        warnings.extend(quality_warnings)
        
        is_valid = len(errors) == 0
        
        return is_valid, errors, warnings
    
    def _check_duplicate_invoice_number(self, db, invoice: Invoice) -> Dict | None:
        """Check if invoice number already exists for this tenant."""
        if not invoice.invoice_number:
            return None
        
        existing = db.query(Invoice).filter(
            Invoice.tenant_id == invoice.tenant_id,
            Invoice.invoice_number == invoice.invoice_number,
            Invoice.id != invoice.id,
            Invoice.status.in_(["completed", "processing"])
        ).first()
        
        if existing:
            return {
                "field": "invoice_number",
                "message": f"Duplicate invoice number: {invoice.invoice_number} (existing invoice: {existing.id})",
                "severity": "error"
            }
        
        return None
    
    def _validate_required_fields(self, extracted_data: dict) -> List[Dict]:
        """Check that critical fields are present."""
        errors = []
        warnings = []
        # Strictly required (block completion if missing)
        required = {
            "total_amount": "Total amount",
            "vendor_name": "Vendor name",
        }
        # Important but downgrade to warning so we don't block messy real-world invoices
        optional_required = {
            "invoice_number": "Invoice number",
            "invoice_date": "Invoice date",
        }
        
        for field, label in required.items():
            value = extracted_data.get(field)
            if not value or (isinstance(value, str) and not value.strip()):
                errors.append({
                    "field": field,
                    "message": f"Missing required field: {label}",
                    "severity": "error"
                })
        
        for field, label in optional_required.items():
            value = extracted_data.get(field)
            if not value or (isinstance(value, str) and not value.strip()):
                warnings.append({
                    "field": field,
                    "message": f"Missing recommended field: {label}",
                    "severity": "warning"
                })
        
        return errors, warnings
    
    def _validate_amounts(self, extracted_data: dict) -> Tuple[List[Dict], List[Dict]]:
        """Validate amount calculations and consistency."""
        errors = []
        warnings = []
        
        subtotal = extracted_data.get("subtotal")
        tax_amount = extracted_data.get("tax_amount")
        total_amount = extracted_data.get("total_amount")
        discount_amount = extracted_data.get("discount_amount") or 0.0
        
        # Check if amounts are positive
        if total_amount is not None and total_amount <= 0:
            errors.append({
                "field": "total_amount",
                "message": "Total amount must be greater than zero",
                "severity": "error"
            })
        
        # Check math: subtotal - discount + tax ≈ total (with tolerance)
        # Use discount when present (e.g. "DISCOUNT (1.85%): (-) 13.42"); use abs in case parsed negative
        if all(x is not None for x in [subtotal, tax_amount, total_amount]):
            d = abs(float(discount_amount)) if discount_amount else 0.0
            calculated_total = subtotal - d + tax_amount
            tolerance = max(0.01, 0.02 * abs(total_amount))  # 1 cent or 2% of total
            if abs(calculated_total - total_amount) > tolerance:
                formula = "subtotal - discount + tax" if d else "subtotal + tax"
                msg = (
                    f"Amount mismatch: {formula} = {calculated_total:.2f}, "
                    f"but total is {total_amount} (review recommended)"
                )
                warnings.append({
                    "field": "amounts",
                    "message": msg,
                    "severity": "warning"
                })
        
        # Warning if tax is unusually high (> 30%)
        if subtotal and tax_amount and subtotal > 0:
            tax_rate = (tax_amount / subtotal) * 100
            if tax_rate > 30:
                warnings.append({
                    "field": "tax_amount",
                    "message": f"Unusually high tax rate: {tax_rate:.1f}%",
                    "severity": "warning"
                })
        
        return errors, warnings
    
    def _validate_dates(self, extracted_data: dict) -> Tuple[List[Dict], List[Dict]]:
        """Validate invoice dates."""
        errors = []
        warnings = []
        
        invoice_date = extracted_data.get("invoice_date")
        due_date = extracted_data.get("due_date")
        
        if invoice_date:
            # Check if invoice date is in the future
            if isinstance(invoice_date, datetime) and invoice_date > datetime.utcnow():
                warnings.append({
                    "field": "invoice_date",
                    "message": "Invoice date is in the future",
                    "severity": "warning"
                })
            
            # Check if invoice date is too old (> 1 year)
            if isinstance(invoice_date, datetime):
                one_year_ago = datetime.utcnow() - timedelta(days=365)
                if invoice_date < one_year_ago:
                    warnings.append({
                        "field": "invoice_date",
                        "message": "Invoice date is more than 1 year old",
                        "severity": "warning"
                    })
        
        # Check due date is after invoice date
        if invoice_date and due_date:
            if isinstance(invoice_date, datetime) and isinstance(due_date, datetime):
                if due_date < invoice_date:
                    errors.append({
                        "field": "due_date",
                        "message": "Due date is before invoice date",
                        "severity": "error"
                    })
        
        return errors, warnings
    
    def _validate_vendor(self, db, invoice: Invoice, extracted_data: dict) -> List[Dict]:
        """Validate vendor information."""
        warnings = []
        vendor_name = extracted_data.get("vendor_name")
        
        if vendor_name:
            # Check if vendor is blacklisted
            vendor = db.query(Vendor).filter(
                Vendor.tenant_id == invoice.tenant_id,
                Vendor.name == vendor_name
            ).first()
            
            if vendor:
                if vendor.is_blacklisted:
                    warnings.append({
                        "field": "vendor",
                        "message": f"Vendor '{vendor_name}' is blacklisted",
                        "severity": "warning"
                    })
                elif vendor.risk_level == "high":
                    warnings.append({
                        "field": "vendor",
                        "message": f"Vendor '{vendor_name}' has high risk level",
                        "severity": "warning"
                    })
        
        return warnings
    
    def _validate_line_items(self, extracted_data: dict) -> List[Dict]:
        """Validate line items."""
        warnings = []
        line_items = extracted_data.get("line_items", [])
        
        if not line_items:
            warnings.append({
                "field": "line_items",
                "message": "No line items found in invoice",
                "severity": "warning"
            })
        
        # Check line item math
        for idx, item in enumerate(line_items, 1):
            quantity = item.get("quantity")
            unit_price = item.get("unit_price")
            line_total = item.get("line_total")
            
            if all(x is not None for x in [quantity, unit_price, line_total]):
                calculated = quantity * unit_price
                tolerance = 0.01
                if abs(calculated - line_total) > tolerance:
                    warnings.append({
                        "field": f"line_items[{idx}]",
                        "message": f"Line item {idx} math mismatch: {quantity} × {unit_price} = {calculated}, but total is {line_total}",
                        "severity": "warning"
                    })
        
        return warnings
    
    def _check_data_quality(self, extracted_data: dict) -> List[Dict]:
        """Check OCR confidence and data quality."""
        warnings = []
        
        avg_confidence = extracted_data.get("average_confidence", 0.0)
        
        # Warn if confidence is low
        if avg_confidence < 0.5:
            warnings.append({
                "field": "ocr_confidence",
                "message": f"Low OCR confidence: {avg_confidence * 100:.1f}% - extracted data may be inaccurate",
                "severity": "warning"
            })
        elif avg_confidence < 0.7:
            warnings.append({
                "field": "ocr_confidence",
                "message": f"Moderate OCR confidence: {avg_confidence * 100:.1f}% - review recommended",
                "severity": "warning"
            })
        
        return warnings

# Singleton instance
validation_service = ValidationService()
