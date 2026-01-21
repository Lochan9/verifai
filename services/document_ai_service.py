# services/document_ai_service.py
from google.cloud import documentai_v1 as documentai
from google.api_core.client_options import ClientOptions
from typing import Dict, Optional, List
from datetime import datetime
from config import settings
import logging

logger = logging.getLogger(__name__)

class DocumentAIService:
    """
    Wrapper for Google Cloud Document AI invoice processing.
    """
    
    def __init__(self):
        self.project_id = settings.GCP_PROJECT_ID
        self.location = settings.GCP_LOCATION
        self.processor_id = settings.GCP_PROCESSOR_ID
        
        # Initialize Document AI client
        opts = ClientOptions(api_endpoint=f"{self.location}-documentai.googleapis.com")
        self.client = documentai.DocumentProcessorServiceClient(client_options=opts)
        
        # Full processor resource name
        self.processor_name = self.client.processor_path(
            self.project_id, self.location, self.processor_id
        )
        
        logger.info(f"DocumentAI initialized: {self.processor_name}")
    
    def process_invoice(self, file_content: bytes, mime_type: str) -> Dict:
        """
        Process invoice using Document AI Invoice Parser.
        
        Args:
            file_content: Raw file bytes
            mime_type: MIME type (application/pdf, image/png, image/jpeg)
        
        Returns:
            Dictionary with extracted invoice data and metadata
        """
        try:
            # Create processing request
            raw_document = documentai.RawDocument(
                content=file_content,
                mime_type=mime_type
            )
            
            request = documentai.ProcessRequest(
                name=self.processor_name,
                raw_document=raw_document
            )
            
            # Process document
            start_time = datetime.utcnow()
            result = self.client.process_document(request=request)
            processing_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            document = result.document
            
            # Extract structured data
            extracted_data = self._extract_invoice_data(document)
            
            # Add metadata
            extracted_data["metadata"] = {
                "processing_time_ms": processing_time,
                "page_count": len(document.pages),
                "processor_version": result.human_review_status if hasattr(result, 'human_review_status') else None,
            }
            
            # Include full raw response for debugging
            extracted_data["raw_response"] = self._document_to_dict(document)
            
            logger.info(f"✓ Document processed successfully in {processing_time}ms")
            return extracted_data
            
        except Exception as e:
            logger.error(f"✗ Document AI processing failed: {str(e)}")
            raise
    
    def _extract_invoice_data(self, document: documentai.Document) -> Dict:
        """
        Extract structured invoice data from Document AI response.
        """
        entities = {}
        confidence_scores = {}
        
        # Extract all entities
        for entity in document.entities:
            entity_type = entity.type_
            entity_value = entity.mention_text
            confidence = entity.confidence
            
            entities[entity_type] = entity_value
            confidence_scores[entity_type] = confidence
            
            # Handle nested entities (like line items)
            if entity.properties:
                nested = {}
                for prop in entity.properties:
                    nested[prop.type_] = prop.mention_text
                entities[f"{entity_type}_properties"] = nested
        
        # Map Document AI entity types to our schema
        invoice_data = {
            # Basic info
            "invoice_number": entities.get("invoice_id") or entities.get("invoice_number"),
            "invoice_date": self._parse_date(entities.get("invoice_date")),
            "due_date": self._parse_date(entities.get("due_date")),
            "purchase_order_number": entities.get("purchase_order"),
            "currency": entities.get("currency", "USD"),
            
            # Amounts
            "subtotal": self._parse_amount(entities.get("net_amount")),
            "tax_amount": self._parse_amount(entities.get("total_tax_amount")),
            "total_amount": self._parse_amount(entities.get("total_amount")),
            
            # Vendor (supplier)
            "vendor_name": entities.get("supplier_name"),
            "vendor_address": entities.get("supplier_address"),
            "vendor_tax_id": entities.get("supplier_tax_id"),
            
            # Customer (receiver)
            "customer_name": entities.get("receiver_name"),
            "customer_address": entities.get("receiver_address"),
            
            # Line items
            "line_items": self._extract_line_items(document),
            
            # Confidence scores
            "confidence_scores": confidence_scores,
            "average_confidence": sum(confidence_scores.values()) / len(confidence_scores) if confidence_scores else 0.0,
        }
        
        return invoice_data
    
    def _extract_line_items(self, document: documentai.Document) -> List[Dict]:
        """
        Extract line items from invoice.
        """
        line_items = []
        
        # Look for line_item entities
        for entity in document.entities:
            if entity.type_ == "line_item":
                item = {}
                for prop in entity.properties:
                    if prop.type_ == "line_item/description":
                        item["description"] = prop.mention_text
                    elif prop.type_ == "line_item/quantity":
                        item["quantity"] = self._parse_float(prop.mention_text)
                    elif prop.type_ == "line_item/unit_price":
                        item["unit_price"] = self._parse_amount(prop.mention_text)
                    elif prop.type_ == "line_item/amount":
                        item["line_total"] = self._parse_amount(prop.mention_text)
                    elif prop.type_ == "line_item/product_code":
                        item["product_code"] = prop.mention_text
                
                if item:  # Only add if we extracted something
                    line_items.append(item)
        
        return line_items
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[datetime]:
        """
        Parse date string to datetime object.
        Handles various date formats from Document AI.
        """
        if not date_str:
            return None
        
        # Document AI typically returns dates in YYYY-MM-DD format
        formats = [
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%d-%m-%Y",
            "%Y/%m/%d",
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        
        logger.warning(f"Could not parse date: {date_str}")
        return None
    
    def _parse_amount(self, amount_str: Optional[str]) -> Optional[float]:
        """
        Parse amount string to float.
        Handles currency symbols and formatting.
        """
        if not amount_str:
            return None
        
        try:
            # Remove currency symbols and formatting
            cleaned = amount_str.replace("$", "").replace("€", "").replace("£", "")
            cleaned = cleaned.replace(",", "").replace(" ", "")
            return float(cleaned)
        except (ValueError, AttributeError):
            logger.warning(f"Could not parse amount: {amount_str}")
            return None
    
    def _parse_float(self, value_str: Optional[str]) -> Optional[float]:
        """Parse string to float."""
        if not value_str:
            return None
        try:
            return float(value_str.replace(",", ""))
        except (ValueError, AttributeError):
            return None
    
    def _document_to_dict(self, document: documentai.Document) -> Dict:
        """
        Convert Document AI Document object to dictionary for storage.
        Simplified version to avoid excessive data storage.
        """
        return {
            "text": document.text[:1000] if document.text else None,  # First 1000 chars
            "entity_count": len(document.entities),
            "page_count": len(document.pages),
        }

# Singleton instance
document_ai_service = DocumentAIService()