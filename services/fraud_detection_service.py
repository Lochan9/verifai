# services/fraud_detection_service.py
"""
Fraud detection service - anomaly detection and risk scoring.
"""
from database.connection import get_db_context
from database.models import Invoice, Vendor
from typing import Dict, Tuple, List
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class FraudDetectionService:
    """
    Detects anomalies and calculates fraud risk scores for invoices.
    """
    
    def calculate_fraud_score(self, db, invoice: Invoice, extracted_data: dict) -> float:
        """
        Calculate fraud risk score (0-100, higher = more risky).
        
        Returns:
            Fraud score between 0 and 100
        """
        score = 0.0
        factors = []
        
        # 1. Vendor risk (0-30 points)
        vendor_score, vendor_factors = self._check_vendor_risk(db, invoice, extracted_data)
        score += vendor_score
        factors.extend(vendor_factors)
        
        # 2. Amount anomalies (0-25 points)
        amount_score, amount_factors = self._check_amount_anomalies(db, invoice, extracted_data)
        score += amount_score
        factors.extend(amount_factors)
        
        # 3. Date anomalies (0-15 points)
        date_score, date_factors = self._check_date_anomalies(extracted_data)
        score += date_score
        factors.extend(date_factors)
        
        # 4. Duplicate patterns (0-20 points)
        duplicate_score, duplicate_factors = self._check_duplicate_patterns(db, invoice, extracted_data)
        score += duplicate_score
        factors.extend(duplicate_factors)
        
        # 5. Data quality issues (0-10 points)
        quality_score, quality_factors = self._check_data_quality_issues(extracted_data)
        score += quality_score
        factors.extend(quality_factors)
        
        # Cap at 100
        score = min(score, 100.0)
        
        if factors:
            logger.info(f"Fraud score for invoice {invoice.id}: {score:.1f} - Factors: {', '.join(factors)}")
        
        return round(score, 1)
    
    def _check_vendor_risk(self, db, invoice: Invoice, extracted_data: dict) -> Tuple[float, List[str]]:
        """Check vendor-related risk factors."""
        score = 0.0
        factors = []
        vendor_name = extracted_data.get("vendor_name")
        
        if not vendor_name:
            return 0.0, []
        
        vendor = db.query(Vendor).filter(
            Vendor.tenant_id == invoice.tenant_id,
            Vendor.name == vendor_name
        ).first()
        
        if vendor:
            # Blacklisted vendor = high risk
            if vendor.is_blacklisted:
                score += 30.0
                factors.append("vendor_blacklisted")
            
            # Risk level
            if vendor.risk_level == "high":
                score += 15.0
                factors.append("vendor_high_risk")
            elif vendor.risk_level == "medium":
                score += 5.0
                factors.append("vendor_medium_risk")
            
            # New vendor (first invoice) = moderate risk
            if vendor.total_invoices == 1:
                score += 5.0
                factors.append("new_vendor")
        else:
            # Unknown vendor = moderate risk
            score += 10.0
            factors.append("unknown_vendor")
        
        return score, factors
    
    def _check_amount_anomalies(self, db, invoice: Invoice, extracted_data: dict) -> Tuple[float, List[str]]:
        """Check for unusual amounts."""
        score = 0.0
        factors = []
        total_amount = extracted_data.get("total_amount")
        
        if not total_amount:
            return 0.0, []
        
        # Get vendor's historical data
        vendor_name = extracted_data.get("vendor_name")
        if vendor_name:
            vendor = db.query(Vendor).filter(
                Vendor.tenant_id == invoice.tenant_id,
                Vendor.name == vendor_name
            ).first()
            
            if vendor and vendor.total_invoices > 0:
                avg_amount = vendor.average_invoice_amount
                
                # Check if amount is significantly different from average
                if avg_amount > 0:
                    ratio = total_amount / avg_amount
                    
                    # Much larger than average
                    if ratio > 3.0:
                        score += 20.0
                        factors.append("amount_3x_above_avg")
                    elif ratio > 2.0:
                        score += 10.0
                        factors.append("amount_2x_above_avg")
                    
                    # Much smaller than average
                    elif ratio < 0.1:
                        score += 15.0
                        factors.append("amount_10x_below_avg")
                    elif ratio < 0.3:
                        score += 8.0
                        factors.append("amount_3x_below_avg")
        
        # Check for round numbers (potential red flag)
        if total_amount % 1000 == 0 and total_amount >= 10000:
            score += 5.0
            factors.append("round_large_amount")
        
        # Check for unusually large amounts
        if total_amount > 100000:
            score += 8.0
            factors.append("very_large_amount")
        
        return score, factors
    
    def _check_date_anomalies(self, extracted_data: dict) -> Tuple[float, List[str]]:
        """Check for date-related anomalies."""
        score = 0.0
        factors = []
        
        invoice_date = extracted_data.get("invoice_date")
        due_date = extracted_data.get("due_date")
        
        if invoice_date and isinstance(invoice_date, datetime):
            # Future date
            if invoice_date > datetime.utcnow():
                score += 10.0
                factors.append("future_invoice_date")
            
            # Very old date
            one_year_ago = datetime.utcnow() - timedelta(days=365)
            if invoice_date < one_year_ago:
                score += 8.0
                factors.append("very_old_invoice")
        
        # Unusual payment terms
        if invoice_date and due_date:
            if isinstance(invoice_date, datetime) and isinstance(due_date, datetime):
                days_diff = (due_date - invoice_date).days
                
                # Very short payment terms
                if days_diff < 7:
                    score += 5.0
                    factors.append("short_payment_terms")
                
                # Very long payment terms
                if days_diff > 90:
                    score += 3.0
                    factors.append("long_payment_terms")
        
        return score, factors
    
    def _check_duplicate_patterns(self, db, invoice: Invoice, extracted_data: dict) -> Tuple[float, List[str]]:
        """Check for duplicate invoice patterns."""
        score = 0.0
        factors = []
        
        invoice_number = extracted_data.get("invoice_number")
        total_amount = extracted_data.get("total_amount")
        vendor_name = extracted_data.get("vendor_name")
        
        if invoice_number:
            # Check for similar invoice numbers (potential duplicates)
            similar = db.query(Invoice).filter(
                Invoice.tenant_id == invoice.tenant_id,
                Invoice.invoice_number.like(f"%{invoice_number[:5]}%"),
                Invoice.id != invoice.id,
                Invoice.status.in_(["completed", "processing"])
            ).count()
            
            if similar > 3:
                score += 10.0
                factors.append("many_similar_invoice_numbers")
        
        # Check for same amount from same vendor (potential duplicate)
        if total_amount and vendor_name:
            same_amount = db.query(Invoice).filter(
                Invoice.tenant_id == invoice.tenant_id,
                Invoice.vendor_name == vendor_name,
                Invoice.total_amount == total_amount,
                Invoice.id != invoice.id,
                Invoice.status.in_(["completed", "processing"]),
                Invoice.created_at >= datetime.utcnow() - timedelta(days=30)
            ).count()
            
            if same_amount > 0:
                score += 15.0
                factors.append("duplicate_amount_same_vendor")
        
        return score, factors
    
    def _check_data_quality_issues(self, extracted_data: dict) -> Tuple[float, List[str]]:
        """Check for data quality issues that might indicate fraud."""
        score = 0.0
        factors = []
        
        # Low OCR confidence
        avg_confidence = extracted_data.get("average_confidence", 1.0)
        if avg_confidence < 0.5:
            score += 8.0
            factors.append("very_low_ocr_confidence")
        elif avg_confidence < 0.7:
            score += 3.0
            factors.append("low_ocr_confidence")
        
        # Missing critical fields
        critical_fields = ["invoice_number", "invoice_date", "total_amount", "vendor_name"]
        missing = sum(1 for field in critical_fields if not extracted_data.get(field))
        if missing >= 2:
            score += 5.0
            factors.append("missing_critical_fields")
        
        return score, factors

# Singleton instance
fraud_detection_service = FraudDetectionService()
