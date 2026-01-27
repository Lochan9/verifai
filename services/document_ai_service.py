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
            # Validate file content
            if not file_content or len(file_content) == 0:
                raise ValueError("File content is empty")
            
            # Normalize MIME type (handle variations)
            mime_type = mime_type.lower().strip()
            if mime_type == 'image/jpg':
                mime_type = 'image/jpeg'  # Standardize to image/jpeg
            
            # Log what we're sending
            logger.info(f"Document AI request: MIME type={mime_type}, file size={len(file_content)} bytes, processor={self.processor_name}")
            
            # Validate MIME type
            supported_mimes = ['application/pdf', 'image/png', 'image/jpeg']
            if mime_type not in supported_mimes:
                raise ValueError(
                    f"Unsupported MIME type: {mime_type}. "
                    f"Supported types: {', '.join(supported_mimes)}"
                )
            
            # Validate file signature (magic bytes) for images
            if mime_type.startswith('image/'):
                # Check JPEG signature: FF D8 FF
                if mime_type == 'image/jpeg':
                    if len(file_content) < 3 or file_content[:3] != b'\xff\xd8\xff':
                        logger.warning("File does not have JPEG signature, but continuing anyway")
                # Check PNG signature: 89 50 4E 47
                elif mime_type == 'image/png':
                    if len(file_content) < 4 or file_content[:4] != b'\x89PNG':
                        logger.warning("File does not have PNG signature, but continuing anyway")
            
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
            logger.info(f"Sending request to Document AI processor: {self.processor_name}")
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
            error_msg = str(e)
            logger.error(f"✗ Document AI processing failed: {error_msg}")
            
            # Provide more helpful error messages
            if "400" in error_msg or "Unsupported" in error_msg or "file format" in error_msg.lower():
                logger.error(f"  File MIME type sent: {mime_type}")
                logger.error(f"  File size: {len(file_content)} bytes")
                logger.error(f"  Supported formats: PDF, PNG, JPEG")
                raise ValueError(
                    f"Document AI does not support this file format. "
                    f"Received MIME type: {mime_type}. "
                    f"Supported formats: application/pdf, image/png, image/jpeg. "
                    f"Please ensure the file is a valid PDF, PNG, or JPEG image."
                )
            raise
    
    def _date_from_normalized(self, nv) -> Optional[datetime]:
        """Build datetime from Document AI normalized date_value (year, month, day)."""
        if not nv or not getattr(nv, "date_value", None):
            return None
        d = nv.date_value
        y = getattr(d, "year", 0) or 0
        m = getattr(d, "month", 0) or 0
        day = getattr(d, "day", 0) or 0
        if not (y and m and day):
            return None
        try:
            return datetime(int(y), int(m), int(day))
        except (ValueError, TypeError):
            return None

    def _extract_invoice_data(self, document: documentai.Document) -> Dict:
        """
        Extract structured invoice data from Document AI response.
        """
        entities = {}
        confidence_scores = {}
        normalized_dates = {}  # type -> datetime from normalized_value.date_value
        
        # Extract all entities
        all_date_entities = []  # Collect all date-like entities for debugging
        for entity in document.entities:
            entity_type = entity.type_
            entity_value = entity.mention_text
            confidence = entity.confidence
            
            entities[entity_type] = entity_value
            confidence_scores[entity_type] = confidence
            
            # Collect date-related entities for debugging
            if "date" in entity_type.lower() or entity_type in ("invoice_date", "due_date", "date"):
                all_date_entities.append((entity_type, entity_value, confidence))
            
            # Store normalized dates when available (Document AI returns date_value)
            if entity_type in ("invoice_date", "due_date", "date") and getattr(
                entity, "normalized_value", None
            ):
                nd = self._date_from_normalized(entity.normalized_value)
                if nd:
                    normalized_dates[entity_type] = nd
            
            # Handle nested entities (like line items)
            if entity.properties:
                nested = {}
                for prop in entity.properties:
                    nested[prop.type_] = prop.mention_text
                entities[f"{entity_type}_properties"] = nested
        
        # Log all date entities found for debugging
        if all_date_entities:
            logger.info(f"Found date-related entities: {all_date_entities}")
        else:
            logger.warning("No date-related entities found in Document AI response")
        
        # Invoice number: use PO as fallback when no explicit invoice number (e.g. "PO Number :35" only)
        inv_num = entities.get("invoice_id") or entities.get("invoice_number")
        if not inv_num and entities.get("purchase_order"):
            inv_num = entities.get("purchase_order")
        po_number = entities.get("purchase_order")

        # Invoice/due date: raw text first, then normalized date_value
        inv_date_raw = entities.get("invoice_date") or entities.get("date")
        due_date_raw = entities.get("due_date")
        
        # Log what we're getting for debugging
        if inv_date_raw:
            logger.info(f"Found invoice_date raw text: {inv_date_raw}")
        if due_date_raw:
            logger.info(f"Found due_date raw text: {due_date_raw}")
        if normalized_dates:
            logger.info(f"Found normalized dates: {normalized_dates}")
        
        # Try parsing dates - log each attempt
        inv_date = None
        if inv_date_raw:
            logger.info(f"Attempting to parse invoice_date: '{inv_date_raw}'")
            inv_date = self._parse_date(inv_date_raw)
            if inv_date:
                logger.info(f"✓ Successfully parsed invoice_date: {inv_date}")
            else:
                logger.warning(f"✗ Failed to parse invoice_date: '{inv_date_raw}'")
        
        # Try normalized dates as fallback
        if not inv_date:
            inv_date = normalized_dates.get("invoice_date") or normalized_dates.get("date")
            if inv_date:
                logger.info(f"✓ Using normalized invoice_date: {inv_date}")
        
        due_date = None
        if due_date_raw:
            logger.info(f"Attempting to parse due_date: '{due_date_raw}'")
            due_date = self._parse_date(due_date_raw)
            if due_date:
                logger.info(f"✓ Successfully parsed due_date: {due_date}")
            else:
                logger.warning(f"✗ Failed to parse due_date: '{due_date_raw}'")
        
        # Try normalized dates as fallback
        if not due_date:
            due_date = normalized_dates.get("due_date")
            if due_date:
                logger.info(f"✓ Using normalized due_date: {due_date}")
        
        # Fallback: If dates not found in entities, try extracting from document text
        if not inv_date or not due_date:
            doc_text = ''
            if hasattr(document, 'text') and document.text:
                doc_text = document.text
                logger.info(f"Document text available, length: {len(doc_text)} chars")
                # Log first 500 chars for debugging
                logger.debug(f"Document text preview: {doc_text[:500]}")
            else:
                logger.warning("Document text not available for fallback extraction")
            
            if doc_text:
                text_dates = self._extract_dates_from_text(doc_text)
                if not inv_date and text_dates.get('invoice_date'):
                    inv_date = text_dates['invoice_date']
                    logger.info(f"✓ Extracted invoice_date from text: {inv_date}")
                if not due_date and text_dates.get('due_date'):
                    due_date = text_dates['due_date']
                    logger.info(f"✓ Extracted due_date from text: {due_date}")
                
                # Log if text extraction didn't find dates
                if not inv_date and not text_dates.get('invoice_date'):
                    logger.warning("Text extraction did not find invoice_date")
                if not due_date and not text_dates.get('due_date'):
                    logger.warning("Text extraction did not find due_date")
        
        # Log final results
        if inv_date:
            logger.info(f"✓ Final invoice_date: {inv_date}")
        else:
            logger.warning(f"✗ No invoice_date extracted (raw: {inv_date_raw}, normalized: {normalized_dates.get('invoice_date')})")
        
        if due_date:
            logger.info(f"✓ Final due_date: {due_date}")
        else:
            logger.warning(f"✗ No due_date extracted (raw: {due_date_raw}, normalized: {normalized_dates.get('due_date')})")
        
        # Log parsing results
        if not inv_date and inv_date_raw:
            logger.warning(f"Could not parse invoice_date: {inv_date_raw}")
        if not due_date and due_date_raw:
            logger.warning(f"Could not parse due_date: {due_date_raw}")

        # Discount: some invoices have DISCOUNT (1.85%): (-) 13.42
        discount_amount = self._parse_amount(
            entities.get("discount_amount")
            or entities.get("total_discount_amount")
            or entities.get("discount")
            or entities.get("adjustment_amount")
        )

        # Log final extraction summary
        logger.info(f"Date extraction summary - invoice_date: {inv_date}, due_date: {due_date}")
        if not inv_date:
            logger.warning("⚠️ Invoice date was NOT extracted - this will cause validation warnings")
        if not due_date:
            logger.warning("⚠️ Due date was NOT extracted")
        
        # Map Document AI entity types to our schema
        invoice_data = {
            # Basic info
            "invoice_number": inv_num,
            "invoice_date": inv_date,
            "due_date": due_date,
            "purchase_order_number": po_number,
            "currency": entities.get("currency", "USD"),
            
            # Amounts
            "subtotal": self._parse_amount(entities.get("net_amount") or entities.get("subtotal") or entities.get("gross_amount")),
            "tax_amount": self._parse_amount(entities.get("total_tax_amount")),
            "total_amount": self._parse_amount(entities.get("total_amount")),
            "discount_amount": discount_amount,
            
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
        First tries Document AI entities, then falls back to text-based extraction.
        """
        line_items = []
        line_item_count = 0
        
        # Step 1: Try Document AI entities first
        logger.info("Extracting line items from Document AI entities...")
        for entity in document.entities:
            if entity.type_ == "line_item":
                line_item_count += 1
                item = {}
                props_found = []
                
                for prop in entity.properties:
                    prop_type = prop.type_
                    prop_value = prop.mention_text.strip() if prop.mention_text else ""
                    
                    if prop_type == "line_item/description":
                        item["description"] = prop_value
                        props_found.append("description")
                    elif prop_type == "line_item/quantity":
                        qty = self._parse_float(prop_value)
                        if qty is not None:
                            item["quantity"] = qty
                            props_found.append("quantity")
                    elif prop_type == "line_item/unit_price":
                        price = self._parse_amount(prop_value)
                        if price is not None:
                            item["unit_price"] = price
                            props_found.append("unit_price")
                    elif prop_type == "line_item/amount":
                        amount = self._parse_amount(prop_value)
                        if amount is not None:
                            item["line_total"] = amount
                            props_found.append("line_total")
                    elif prop_type == "line_item/product_code":
                        item["product_code"] = prop_value
                        props_found.append("product_code")
                
                if item:
                    logger.debug(f"Line item {line_item_count} from entities: {props_found} - {item}")
                    line_items.append(item)
        
        logger.info(f"Found {len(line_items)} line items from Document AI entities")
        
        # Step 2: If we got incomplete line items or none at all, try text-based extraction
        doc_text = ''
        if hasattr(document, 'text') and document.text:
            doc_text = document.text
        
        # Check if we need fallback: if we have no items, or if many items are missing fields
        incomplete_items = sum(1 for item in line_items 
                              if not item.get('description') or 
                                 (not item.get('quantity') and not item.get('unit_price') and not item.get('line_total')))
        
        if len(line_items) == 0 or incomplete_items > len(line_items) * 0.5:
            logger.info(f"Line items incomplete ({incomplete_items}/{len(line_items)} incomplete), trying text-based extraction...")
            text_items = self._extract_line_items_from_text(doc_text)
            
            if text_items:
                logger.info(f"Found {len(text_items)} line items from text extraction")
                # Merge: prefer entity-based items, but fill gaps with text items
                if len(line_items) == 0:
                    # No entities found, use text extraction
                    line_items = text_items
                else:
                    # Merge: combine entity items with text items, avoiding duplicates
                    merged_items = self._merge_line_items(line_items, text_items)
                    if len(merged_items) > len(line_items):
                        logger.info(f"Merged {len(merged_items)} line items (was {len(line_items)})")
                        line_items = merged_items
        else:
            logger.info(f"Line items from entities look complete ({len(line_items)} items, {incomplete_items} incomplete)")
        
        # Step 3: Merge adjacent items that are clearly part of the same line item
        merged_items = self._merge_adjacent_line_items(line_items)
        logger.info(f"Merged {len(line_items)} items into {len(merged_items)} items")
        
        # Step 4: Clean up and validate line items
        cleaned_items = []
        for idx, item in enumerate(merged_items, 1):
            cleaned = self._clean_line_item(item, idx)
            if cleaned:
                cleaned_items.append(cleaned)
        
        logger.info(f"Final line items count: {len(cleaned_items)}")
        
        # Log summary of what was extracted
        if cleaned_items:
            complete_items = sum(1 for item in cleaned_items 
                               if item.get('description') and 
                                  (item.get('quantity') or item.get('unit_price') or item.get('line_total')))
            logger.info(f"Line items summary: {complete_items}/{len(cleaned_items)} complete (have description + qty/price/total)")
            for idx, item in enumerate(cleaned_items[:5], 1):  # Log first 5 items
                logger.debug(f"  Item {idx}: desc={bool(item.get('description'))}, qty={item.get('quantity')}, "
                           f"price={item.get('unit_price')}, total={item.get('line_total')}")
        else:
            logger.warning("No line items extracted!")
        
        return cleaned_items
    
    def _extract_line_items_from_text(self, text: str) -> List[Dict]:
        """
        Fallback: Extract line items from document text using pattern matching.
        Looks for table-like structures with description, quantity, rate, and amount.
        """
        import re
        if not text:
            return []
        
        line_items = []
        
        # Pattern 1: Look for table rows with format: Description | Qty | Rate | Amount
        # Example: "AI Model Integration & API Development    80 hrs    $125.00    $10,000.00"
        
        # Find the line items section (usually after headers like "DESCRIPTION", "QTY", "RATE", "AMOUNT")
        lines = text.split('\n')
        
        # Find where line items start (look for table headers)
        start_idx = -1
        for i, line in enumerate(lines):
            if re.search(r'(?i)(description|qty|quantity|rate|price|amount|total)', line):
                # Check if this looks like a table header row
                header_words = len(re.findall(r'\b(description|qty|quantity|rate|price|amount|total)\b', line, re.I))
                if header_words >= 2:
                    start_idx = i + 1
                    logger.debug(f"Found line items table starting at line {start_idx}")
                    break
        
        if start_idx == -1:
            # No clear table header, search entire document
            start_idx = 0
        
        # Extract line items from remaining lines
        current_item = {}
        for i in range(start_idx, len(lines)):
            line = lines[i].strip()
            if not line or len(line) < 5:
                continue
            
            # Skip summary lines (Subtotal, Tax, Total)
            if re.search(r'(?i)^(subtotal|tax|total|amount due|balance)', line):
                break
            
            # Try to match a line item pattern
            # Pattern: Description (possibly multi-line) followed by numbers (qty, rate, amount)
            # Look for lines with currency amounts at the end
            amount_match = re.search(r'\$[\d,]+\.?\d{0,2}$', line)
            if amount_match:
                # This might be a line item row
                # Try to extract: description, qty, rate, amount
                parts = re.split(r'\s{2,}|\t', line)  # Split on multiple spaces or tabs
                parts = [p.strip() for p in parts if p.strip()]
                
                if len(parts) >= 2:
                    item = {}
                    # Last part is usually the amount
                    amount_str = parts[-1].replace('$', '').replace(',', '').strip()
                    amount = self._parse_amount(amount_str)
                    if amount:
                        item['line_total'] = amount
                    
                    # Second-to-last might be rate
                    if len(parts) >= 3:
                        rate_str = parts[-2].replace('$', '').replace(',', '').strip()
                        rate = self._parse_amount(rate_str)
                        if rate:
                            item['unit_price'] = rate
                    
                    # Third-to-last might be quantity
                    if len(parts) >= 4:
                        qty_str = parts[-3].strip()
                        # Handle "80 hrs" format
                        qty_match = re.search(r'(\d+\.?\d*)', qty_str)
                        if qty_match:
                            qty = self._parse_float(qty_match.group(1))
                            if qty:
                                item['quantity'] = qty
                    
                    # Everything before is description
                    desc_parts = parts[:-3] if len(parts) >= 4 else parts[:-2] if len(parts) >= 3 else parts[:-1]
                    if desc_parts:
                        item['description'] = ' '.join(desc_parts).strip()
                    
                    if item.get('description') or item.get('line_total'):
                        # Check if this continues the previous item (multi-line description)
                        if current_item and not current_item.get('line_total') and item.get('description'):
                            # Merge with previous - this is a continuation
                            if current_item.get('description'):
                                current_item['description'] += ' ' + item['description']
                            else:
                                current_item['description'] = item['description']
                            # Update with financial data
                            for key in ['quantity', 'unit_price', 'line_total', 'product_code']:
                                if item.get(key) and not current_item.get(key):
                                    current_item[key] = item[key]
                        else:
                            # This is a new item - save previous one
                            if current_item:
                                line_items.append(current_item)
                            current_item = item
                    continue
            
            # If we have a current item without an amount, this might be a continuation line
            # Only continue if the line doesn't look like a new item (no numbers/currency)
            if current_item and not current_item.get('line_total'):
                # Check if this line looks like a continuation (no currency, no standalone numbers)
                has_currency = bool(re.search(r'\$', line))
                has_standalone_number = bool(re.search(r'^\d+\.?\d*\s*(hrs?|hours?|ea|each|pcs?|pieces?)?$', line, re.I))
                
                if not has_currency and not has_standalone_number:
                    # Likely a continuation of description
                    if current_item.get('description'):
                        current_item['description'] += ' ' + line
                    else:
                        current_item['description'] = line
                else:
                    # This might be a new item starting - finalize current
                    if current_item:
                        line_items.append(current_item)
                    current_item = {}
        
        # Add the last item
        if current_item:
            line_items.append(current_item)
        
        return line_items
    
    def _merge_adjacent_line_items(self, items: List[Dict]) -> List[Dict]:
        """
        Merge adjacent line items that are clearly part of the same invoice line.
        This handles cases where Document AI splits a single line item into multiple entries.
        
        Rules:
        - If an item has no qty/price/total but has description, merge with next item
        - If an item has price/total but no qty, try to calculate qty or merge with previous
        - Merge items where one is clearly a continuation/sub-description of another
        """
        if not items:
            return []
        
        merged = []
        i = 0
        
        while i < len(items):
            current = items[i].copy()
            
            # Look ahead to see if we should merge with next item(s)
            j = i + 1
            while j < len(items):
                next_item = items[j]
                
                # Check if we should merge:
                # 1. Current has description but no financial data, next has financial data
                should_merge = False
                
                current_has_data = current.get('quantity') or current.get('unit_price') or current.get('line_total')
                next_has_data = next_item.get('quantity') or next_item.get('unit_price') or next_item.get('line_total')
                
                if not current_has_data and next_has_data:
                    # Current is just description, next has the data - merge
                    should_merge = True
                elif current_has_data and not next_has_data:
                    # Current has data, next is just description - merge
                    should_merge = True
                elif not current_has_data and not next_has_data:
                    # Both are just descriptions - merge if they're short (likely continuation)
                    if (len(current.get('description', '')) < 100 and 
                        len(next_item.get('description', '')) < 100):
                        should_merge = True
                
                if should_merge:
                    # Merge descriptions
                    if current.get('description') and next_item.get('description'):
                        current['description'] = current['description'] + ' ' + next_item['description']
                    elif next_item.get('description'):
                        current['description'] = next_item['description']
                    
                    # Merge financial data (prefer non-None values)
                    if not current.get('quantity') and next_item.get('quantity'):
                        current['quantity'] = next_item['quantity']
                    if not current.get('unit_price') and next_item.get('unit_price'):
                        current['unit_price'] = next_item['unit_price']
                    if not current.get('line_total') and next_item.get('line_total'):
                        current['line_total'] = next_item['line_total']
                    if not current.get('product_code') and next_item.get('product_code'):
                        current['product_code'] = next_item['product_code']
                    
                    j += 1
                else:
                    break
            
            merged.append(current)
            i = j
        
        return merged
    
    def _merge_line_items(self, entity_items: List[Dict], text_items: List[Dict]) -> List[Dict]:
        """
        Merge line items from entity extraction and text extraction.
        Prefer entity items but fill gaps with text items.
        """
        # For now, if we have entity items, use them. Otherwise use text items.
        # A more sophisticated merge would match items by description similarity
        if len(entity_items) > 0 and any(item.get('description') for item in entity_items):
            return entity_items
        return text_items
    
    def _clean_line_item(self, item: Dict, line_number: int) -> Optional[Dict]:
        """
        Clean and validate a line item, ensuring required fields are present.
        Calculates missing values when possible.
        """
        cleaned = {
            'description': item.get('description', '').strip(),
            'quantity': item.get('quantity'),
            'unit_price': item.get('unit_price'),
            'line_total': item.get('line_total'),
            'product_code': item.get('product_code', '').strip() or None,
        }
        
        # Remove None values (but keep empty string for description)
        cleaned = {k: v for k, v in cleaned.items() if v is not None or k == 'description'}
        
        # At minimum, we need a description or a line_total
        if not cleaned.get('description') and not cleaned.get('line_total'):
            logger.debug(f"Skipping line item {line_number}: no description or total")
            return None
        
        # Calculate missing values when we have enough information
        
        # 1. Calculate line_total if we have quantity and unit_price but no total
        if cleaned.get('quantity') and cleaned.get('unit_price') and not cleaned.get('line_total'):
            cleaned['line_total'] = round(cleaned['quantity'] * cleaned['unit_price'], 2)
            logger.debug(f"Calculated line_total for item {line_number}: {cleaned['line_total']}")
        
        # 2. Calculate quantity if we have unit_price and line_total but no quantity
        elif cleaned.get('unit_price') and cleaned.get('line_total') and not cleaned.get('quantity'):
            if cleaned['unit_price'] != 0:
                cleaned['quantity'] = round(cleaned['line_total'] / cleaned['unit_price'], 2)
                logger.debug(f"Calculated quantity for item {line_number}: {cleaned['quantity']}")
        
        # 3. Calculate unit_price if we have quantity and line_total but no unit_price
        elif cleaned.get('quantity') and cleaned.get('line_total') and not cleaned.get('unit_price'):
            if cleaned['quantity'] != 0:
                cleaned['unit_price'] = round(cleaned['line_total'] / cleaned['quantity'], 2)
                logger.debug(f"Calculated unit_price for item {line_number}: {cleaned['unit_price']}")
        
        # Remove None values again after calculations
        cleaned = {k: v for k, v in cleaned.items() if v is not None or k == 'description'}
        
        # Clean up description (remove extra whitespace)
        if cleaned.get('description'):
            cleaned['description'] = ' '.join(cleaned['description'].split())
        
        return cleaned
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[datetime]:
        """
        Parse date string to datetime object.
        Handles various date formats from Document AI (e.g. 20-Mar-2008, 2008-03-20).
        """
        if not date_str:
            return None
        if isinstance(date_str, datetime):
            return date_str
        s = str(date_str).strip()
        if not s:
            return None

        # Log what we're trying to parse with hex representation to catch hidden characters
        logger.info(f"Parsing date string: '{s[:100]}' (length: {len(s)}, repr: {repr(s[:100])})")
        # Show hex representation of first 50 chars to catch Unicode issues
        hex_repr = ' '.join(f'{ord(c):02x}' for c in s[:50])
        logger.debug(f"Date string hex (first 50 chars): {hex_repr}")

        formats = [
            "%B %d, %Y",   # January 15, 2026 (full month name)
            "%b %d, %Y",   # Jan 15, 2026 (abbreviated month)
            "%d %B %Y",    # 15 January 2026
            "%d %b %Y",    # 15 Jan 2026
            "%B %d %Y",    # January 15 2026 (no comma)
            "%b %d %Y",    # Jan 15 2026 (no comma)
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%d-%m-%Y",
            "%Y/%m/%d",
            "%d-%b-%Y",    # 20-Mar-2008
            "%d-%b-%y",    # 20-Mar-08
            "%b-%d-%Y",    # Mar-20-2008
            "%d %b %Y",    # 20 Mar 2008
            "%d.%m.%Y",
            "%Y.%m.%d",
        ]

        for fmt in formats:
            try:
                parsed = datetime.strptime(s, fmt)
                logger.debug(f"Successfully parsed date '{s}' using format '{fmt}' -> {parsed}")
                return parsed
            except ValueError as e:
                continue

        # If all formats failed, try a more flexible approach
        # Sometimes dates have extra whitespace, Unicode characters, or punctuation
        import re
        import unicodedata
        
        # Try multiple normalization strategies
        normalization_attempts = []
        
        # 1. Normalize whitespace (including Unicode spaces)
        normalized1 = re.sub(r'[\s\u00A0\u2000-\u200B\u2028\u2029]+', ' ', s)  # Normalize all whitespace
        normalized1 = normalized1.strip()
        if normalized1 != s:
            normalization_attempts.append(("whitespace", normalized1))
        
        # 2. Remove non-ASCII characters that might interfere (but keep letters/numbers/punctuation)
        normalized2 = ''.join(c for c in normalized1 if c.isprintable() or c.isspace())
        normalized2 = re.sub(r'\s+', ' ', normalized2).strip()
        if normalized2 != normalized1:
            normalization_attempts.append(("non-printable", normalized2))
        
        # 3. Try without comma if present
        if ',' in normalized2:
            normalized3 = normalized2.replace(',', '').strip()
            normalization_attempts.append(("no-comma", normalized3))
        
        # Try all normalization attempts
        for norm_type, normalized in normalization_attempts:
            logger.debug(f"Trying {norm_type} normalized date string: '{normalized}'")
            for fmt in formats:
                try:
                    parsed = datetime.strptime(normalized, fmt)
                    logger.info(f"✓ Successfully parsed date '{s}' (normalized via {norm_type} to '{normalized}') using format '{fmt}' -> {parsed}")
                    return parsed
                except ValueError:
                    continue
        
        logger.warning(f"Could not parse date: '{date_str}' (tried {len(formats)} formats)")
        return None
    
    def _extract_dates_from_text(self, text: str) -> Dict[str, Optional[datetime]]:
        """
        Fallback: Extract dates from document text using regex patterns.
        Used when Document AI entities don't include date information.
        """
        import re
        if not text:
            logger.debug("_extract_dates_from_text: No text provided")
            return {"invoice_date": None, "due_date": None}
        
        logger.info(f"_extract_dates_from_text: Searching in {len(text)} characters of text")
        result = {"invoice_date": None, "due_date": None}
        
        # Look for invoice date - try to find text near labels
        invoice_date_labels = ['Invoice Date', 'Invoice date', 'Date', 'DATE', 'Dated']
        for label in invoice_date_labels:
            # More flexible pattern: label (case-insensitive) + optional colon/space + date
            # Try full month name first (e.g., "Invoice Date: January 15, 2026")
            # Use capturing group to get just the date part
            pattern1 = rf'(?i){re.escape(label)}[\s:]+((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{{1,2}},?\s+\d{{4}})'
            match = re.search(pattern1, text)
            if match:
                date_part = match.group(1).strip()  # Get the captured date group
                parsed = self._parse_date(date_part)
                if parsed:
                    result["invoice_date"] = parsed
                    logger.info(f"Extracted invoice_date from text using label '{label}': '{date_part}' -> {parsed}")
                    break
                else:
                    logger.warning(f"Matched date pattern but failed to parse: '{date_part}'")
            
            # Try abbreviated month (e.g., "Invoice Date: Jan 15, 2026")
            if not result["invoice_date"]:
                pattern2 = rf'(?i){re.escape(label)}[\s:]+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+\d{{1,2}},?\s+\d{{4}})'
                match = re.search(pattern2, text)
                if match:
                    date_part = match.group(1).strip()  # Get the captured date group
                    parsed = self._parse_date(date_part)
                    if parsed:
                        result["invoice_date"] = parsed
                        logger.info(f"Extracted invoice_date from text using label '{label}': '{date_part}' -> {parsed}")
                        break
                    else:
                        logger.warning(f"Matched abbreviated date pattern but failed to parse: '{date_part}'")
            
            # Try numeric formats
            if not result["invoice_date"]:
                patterns = [
                    (rf'(?i){re.escape(label)}[\s:]+(\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}})', 'YYYY-MM-DD'),
                    (rf'(?i){re.escape(label)}[\s:]+(\d{{1,2}}[-/]\d{{1,2}}[-/]\d{{4}})', 'MM-DD-YYYY'),
                ]
                for pattern, fmt_desc in patterns:
                    match = re.search(pattern, text)
                    if match:
                        date_part = match.group(1).strip()  # Get the captured date group
                        parsed = self._parse_date(date_part)
                        if parsed:
                            result["invoice_date"] = parsed
                            logger.info(f"Extracted invoice_date from text using label '{label}' ({fmt_desc}): '{date_part}' -> {parsed}")
                            break
                        else:
                            logger.warning(f"Matched numeric date pattern ({fmt_desc}) but failed to parse: '{date_part}'")
                if result["invoice_date"]:
                    break
        
        # Look for due date
        due_date_labels = ['Due Date', 'Due date', 'Due', 'Payment Due', 'DUE DATE']
        for label in due_date_labels:
            # Try full month name first (e.g., "Due Date: February 14, 2026")
            pattern1 = rf'(?i){re.escape(label)}[\s:]+((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{{1,2}},?\s+\d{{4}})'
            match = re.search(pattern1, text)
            if match:
                date_part = match.group(1).strip()  # Get the captured date group
                parsed = self._parse_date(date_part)
                if parsed:
                    result["due_date"] = parsed
                    logger.info(f"Extracted due_date from text using label '{label}': '{date_part}' -> {parsed}")
                    break
                else:
                    logger.warning(f"Matched due date pattern but failed to parse: '{date_part}'")
            
            # Try abbreviated month
            if not result["due_date"]:
                pattern2 = rf'(?i){re.escape(label)}[\s:]+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+\d{{1,2}},?\s+\d{{4}})'
                match = re.search(pattern2, text)
                if match:
                    date_part = match.group(1).strip()  # Get the captured date group
                    parsed = self._parse_date(date_part)
                    if parsed:
                        result["due_date"] = parsed
                        logger.info(f"Extracted due_date from text using label '{label}': '{date_part}' -> {parsed}")
                        break
                    else:
                        logger.warning(f"Matched abbreviated due date pattern but failed to parse: '{date_part}'")
            
            # Try numeric formats
            if not result["due_date"]:
                patterns = [
                    (rf'(?i){re.escape(label)}[\s:]+(\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}})', 'YYYY-MM-DD'),
                    (rf'(?i){re.escape(label)}[\s:]+(\d{{1,2}}[-/]\d{{1,2}}[-/]\d{{4}})', 'MM-DD-YYYY'),
                ]
                for pattern, fmt_desc in patterns:
                    match = re.search(pattern, text)
                    if match:
                        date_part = match.group(1).strip()  # Get the captured date group
                        parsed = self._parse_date(date_part)
                        if parsed:
                            result["due_date"] = parsed
                            logger.info(f"Extracted due_date from text using label '{label}' ({fmt_desc}): '{date_part}' -> {parsed}")
                            break
                        else:
                            logger.warning(f"Matched numeric due date pattern ({fmt_desc}) but failed to parse: '{date_part}'")
                if result["due_date"]:
                    break
        
        return result
    
    def _parse_amount(self, amount_str: Optional[str]) -> Optional[float]:
        """
        Parse amount string to float.
        Handles currency symbols, (-) 13.42 style discounts, and (13.42).
        """
        if not amount_str:
            return None
        
        try:
            cleaned = str(amount_str).replace("$", "").replace("€", "").replace("£", "")
            cleaned = cleaned.replace(",", "").replace(" ", "")
            # Discounts: "(-)13.42" or "(13.42)" -> negative
            negate = "(-)" in cleaned or (cleaned.startswith("(") and ")" in cleaned)
            cleaned = cleaned.replace("(-)", "").strip("()")
            if not cleaned:
                return None
            value = float(cleaned)
            return -value if negate else value
        except (ValueError, AttributeError):
            logger.warning(f"Could not parse amount: {amount_str}")
            return None
    
    def _parse_float(self, value_str: Optional[str]) -> Optional[float]:
        """
        Parse string to float.
        Handles formats like "80", "80.5", "80 hrs", "80hrs", "80,000", etc.
        """
        if not value_str:
            return None
        
        import re
        try:
            # Remove commas and extract the first number
            cleaned = str(value_str).replace(",", "").strip()
            # Extract number (handles "80 hrs", "80hrs", "80.5", etc.)
            match = re.search(r'(\d+\.?\d*)', cleaned)
            if match:
                return float(match.group(1))
            return float(cleaned)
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