"""
VerifAI - OCR Extraction Pipeline (Stage 2)
Extracts text and fields from invoice images using Tesseract OCR
"""

import cv2
import numpy as np
import pytesseract
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import re
import json
from datetime import datetime
from dataclasses import dataclass, asdict
import pandas as pd

@dataclass
class ExtractedField:
    """Represents an extracted field from invoice"""
    field_name: str
    value: str
    confidence: float
    bbox: Optional[Tuple[int, int, int, int]] = None  # (x, y, width, height)

@dataclass
class InvoiceData:
    """Complete extracted invoice data"""
    invoice_id: str
    vendor_name: Optional[str] = None
    customer_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None
    
    # Amounts
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    tax_rate: Optional[float] = None
    discount: Optional[float] = None
    total_amount: Optional[float] = None
    
    # Line items
    line_items: List[Dict] = None
    
    # Metadata
    ocr_confidence: float = 0.0
    extraction_timestamp: str = None
    processing_time_ms: float = 0.0
    
    def __post_init__(self):
        if self.line_items is None:
            self.line_items = []
        if self.extraction_timestamp is None:
            self.extraction_timestamp = datetime.now().isoformat()

class OCRExtractor:
    """
    Extracts text and structured data from invoice images
    Stage 2 of VerifAI pipeline
    """
    
    def __init__(self, config: Dict = None):
        """
        Initialize OCR extractor
        
        Args:
            config: Configuration dictionary
        """
        self.config = config or self._default_config()
        
        # Verify Tesseract is installed
        try:
            pytesseract.get_tesseract_version()
        except Exception as e:
            print(f"❌ Tesseract not found. Please install: sudo apt-get install tesseract-ocr")
            raise e
    
    def _default_config(self) -> Dict:
        """Default configuration"""
        return {
            'tesseract': {
                'lang': 'eng',
                'config': '--oem 3 --psm 6',  # LSTM + Assume uniform block of text
            },
            'preprocessing': {
                'grayscale': True,
                'denoise': True,
                'threshold': True,
            },
            'confidence_threshold': 50.0,  # Minimum confidence for field extraction
        }
    
    def preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """
        Preprocess image to improve OCR accuracy
        
        Args:
            image: Input image (BGR format)
            
        Returns:
            Preprocessed image
        """
        processed = image.copy()
        
        # Convert to grayscale
        if self.config['preprocessing']['grayscale']:
            if len(processed.shape) == 3:
                processed = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
        
        # Denoise
        if self.config['preprocessing']['denoise']:
            processed = cv2.fastNlMeansDenoising(processed, None, 10, 7, 21)
        
        # Adaptive thresholding
        if self.config['preprocessing']['threshold']:
            processed = cv2.adaptiveThreshold(
                processed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                cv2.THRESH_BINARY, 11, 2
            )
        
        return processed
    
    def extract_text_with_boxes(self, image: np.ndarray) -> Tuple[str, List[Dict]]:
        """
        Extract text with bounding boxes using Tesseract
        
        Returns:
            (full_text, word_data)
            word_data: List of dicts with keys: text, conf, left, top, width, height
        """
        # Preprocess
        preprocessed = self.preprocess_image(image)
        
        # Get detailed data from Tesseract
        data = pytesseract.image_to_data(
            preprocessed, 
            lang=self.config['tesseract']['lang'],
            config=self.config['tesseract']['config'],
            output_type=pytesseract.Output.DICT
        )
        
        # Extract full text
        full_text = pytesseract.image_to_string(
            preprocessed,
            lang=self.config['tesseract']['lang'],
            config=self.config['tesseract']['config']
        )
        
        # Parse word-level data
        word_data = []
        n_boxes = len(data['text'])
        
        for i in range(n_boxes):
            # Skip empty text
            text = data['text'][i].strip()
            if not text:
                continue
            
            # Skip low confidence
            conf = float(data['conf'][i])
            if conf < 0:
                continue
            
            word_data.append({
                'text': text,
                'conf': conf,
                'left': data['left'][i],
                'top': data['top'][i],
                'width': data['width'][i],
                'height': data['height'][i],
            })
        
        return full_text, word_data
    
    def extract_vendor_name(self, text: str, word_data: List[Dict]) -> ExtractedField:
        """Extract vendor name (usually at top of invoice)"""
        lines = text.split('\n')
        
        # Vendor name is typically in first 5 lines
        for line in lines[:5]:
            line = line.strip()
            # Look for company-like patterns (capitalized, multiple words)
            if len(line) > 5 and any(char.isupper() for char in line):
                # Calculate average confidence for this line
                line_words = [w for w in word_data if w['text'] in line]
                avg_conf = np.mean([w['conf'] for w in line_words]) if line_words else 0
                
                return ExtractedField(
                    field_name='vendor_name',
                    value=line,
                    confidence=avg_conf
                )
        
        return ExtractedField('vendor_name', '', 0.0)
    
    def extract_dates(self, text: str) -> Tuple[ExtractedField, ExtractedField]:
        """Extract invoice date and due date"""
        # Date patterns
        date_patterns = [
            r'(\d{1,2}[-/]\w{3}[-/]\d{4})',  # 16-May-2009
            r'(\d{1,2}[-/]\d{1,2}[-/]\d{4})',  # 16/05/2009 or 05-16-2009
            r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})',  # 2009-05-16
        ]
        
        invoice_date = None
        due_date = None
        
        for pattern in date_patterns:
            # Look for invoice date
            if not invoice_date:
                match = re.search(r'(?:Date|date|DATE)[\s:]*' + pattern, text)
                if match:
                    invoice_date = match.group(1)
            
            # Look for due date
            if not due_date:
                match = re.search(r'(?:Due Date|due date|DUE DATE)[\s:]*' + pattern, text)
                if match:
                    due_date = match.group(1)
        
        return (
            ExtractedField('invoice_date', invoice_date or '', 80.0 if invoice_date else 0.0),
            ExtractedField('due_date', due_date or '', 80.0 if due_date else 0.0)
        )
    
    def extract_numbers(self, text: str) -> Dict[str, ExtractedField]:
        """Extract PO number, invoice number"""
        fields = {}
        
        # PO Number
        po_match = re.search(r'(?:PO Number|PO|Purchase Order)[\s:]*(\d+)', text, re.IGNORECASE)
        if po_match:
            fields['po_number'] = ExtractedField('po_number', po_match.group(1), 85.0)
        else:
            fields['po_number'] = ExtractedField('po_number', '', 0.0)
        
        # Invoice Number (if not found, might be in format "Invoice #123" or just a number)
        inv_match = re.search(r'(?:Invoice|INVOICE)[\s#:]*(\d+)', text)
        if inv_match:
            fields['invoice_number'] = ExtractedField('invoice_number', inv_match.group(1), 85.0)
        else:
            fields['invoice_number'] = ExtractedField('invoice_number', '', 0.0)
        
        return fields
    
    def extract_amounts(self, text: str) -> Dict[str, ExtractedField]:
        """Extract monetary amounts (subtotal, tax, total)"""
        fields = {}
        
        # Amount pattern: $123.45 or 123.45
        amount_pattern = r'\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
        
        # Subtotal
        subtotal_match = re.search(r'(?:SUB[_\s]?TOTAL|Subtotal)[\s:$]*' + amount_pattern, text, re.IGNORECASE)
        if subtotal_match:
            value = subtotal_match.group(1).replace(',', '')
            fields['subtotal'] = ExtractedField('subtotal', value, 85.0)
        else:
            fields['subtotal'] = ExtractedField('subtotal', '', 0.0)
        
        # Tax
        tax_match = re.search(r'(?:TAX|Tax|VAT)[\s:$]*' + amount_pattern, text, re.IGNORECASE)
        if tax_match:
            value = tax_match.group(1).replace(',', '')
            fields['tax_amount'] = ExtractedField('tax_amount', value, 85.0)
        else:
            fields['tax_amount'] = ExtractedField('tax_amount', '', 0.0)
        
        # Discount
        discount_match = re.search(r'(?:DISCOUNT|Discount)[\s:$]*' + amount_pattern, text, re.IGNORECASE)
        if discount_match:
            value = discount_match.group(1).replace(',', '')
            fields['discount'] = ExtractedField('discount', value, 85.0)
        else:
            fields['discount'] = ExtractedField('discount', '', 0.0)
        
        # Total
        total_match = re.search(r'(?:TOTAL|Total)[\s:$]*' + amount_pattern, text, re.IGNORECASE)
        if total_match:
            value = total_match.group(1).replace(',', '')
            fields['total_amount'] = ExtractedField('total_amount', value, 90.0)
        else:
            fields['total_amount'] = ExtractedField('total_amount', '', 0.0)
        
        return fields
    
    def extract_line_items(self, text: str) -> List[Dict]:
        """Extract line items (basic implementation)"""
        # Look for item descriptions and prices in table-like structure
        # This is a simplified version - production would use more sophisticated parsing
        
        line_items = []
        lines = text.split('\n')
        
        # Pattern: Item name followed by quantity and price
        item_pattern = r'(.+?)\s+(\d+\.?\d*)\s+\$?\s*(\d+\.\d{2})'
        
        for line in lines:
            match = re.search(item_pattern, line)
            if match:
                line_items.append({
                    'description': match.group(1).strip(),
                    'quantity': float(match.group(2)),
                    'price': float(match.group(3)),
                })
        
        return line_items
    
    def extract_invoice_data(self, image_path: str) -> InvoiceData:
        """
        Complete extraction pipeline for an invoice
        
        Args:
            image_path: Path to invoice image
            
        Returns:
            InvoiceData object with extracted fields
        """
        start_time = datetime.now()
        
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not load image: {image_path}")
        
        # Extract text and boxes
        full_text, word_data = self.extract_text_with_boxes(image)
        
        # Calculate overall OCR confidence
        confidences = [w['conf'] for w in word_data if w['conf'] > 0]
        avg_confidence = np.mean(confidences) if confidences else 0.0
        
        # Extract individual fields
        vendor = self.extract_vendor_name(full_text, word_data)
        invoice_date, due_date = self.extract_dates(full_text)
        numbers = self.extract_numbers(full_text)
        amounts = self.extract_amounts(full_text)
        line_items = self.extract_line_items(full_text)
        
        # Processing time
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        
        # Create InvoiceData object
        invoice_data = InvoiceData(
            invoice_id=Path(image_path).stem,
            vendor_name=vendor.value if vendor.value else None,
            invoice_date=invoice_date.value if invoice_date.value else None,
            due_date=due_date.value if due_date.value else None,
            po_number=numbers['po_number'].value if numbers['po_number'].value else None,
            invoice_number=numbers['invoice_number'].value if numbers['invoice_number'].value else None,
            subtotal=float(amounts['subtotal'].value) if amounts['subtotal'].value else None,
            tax_amount=float(amounts['tax_amount'].value) if amounts['tax_amount'].value else None,
            discount=float(amounts['discount'].value) if amounts['discount'].value else None,
            total_amount=float(amounts['total_amount'].value) if amounts['total_amount'].value else None,
            line_items=line_items,
            ocr_confidence=avg_confidence,
            processing_time_ms=processing_time,
        )
        
        return invoice_data
    
    def batch_extract(self, input_dir: str, output_file: str = "extracted_data.json") -> pd.DataFrame:
        """
        Extract data from all invoices in directory
        
        Args:
            input_dir: Directory containing invoice images
            output_file: Output JSON file path
            
        Returns:
            DataFrame with extracted data
        """
        input_path = Path(input_dir)
        
        # Get all images
        extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif']
        images = []
        for ext in extensions:
            images.extend(input_path.glob(f'*{ext}'))
            images.extend(input_path.glob(f'*{ext.upper()}'))
        
        if not images:
            print(f"❌ No images found in {input_dir}")
            return pd.DataFrame()
        
        print(f"\n{'='*60}")
        print(f"OCR EXTRACTION PIPELINE")
        print(f"{'='*60}")
        print(f"Processing {len(images)} invoices...\n")
        
        # Extract data
        results = []
        failed = 0
        
        from tqdm import tqdm
        for img_path in tqdm(images, desc="Extracting"):
            try:
                invoice_data = self.extract_invoice_data(str(img_path))
                results.append(asdict(invoice_data))
            except Exception as e:
                print(f"Failed to process {img_path.name}: {e}")
                failed += 1
        
        # Create DataFrame
        df = pd.DataFrame(results)
        
        # Save to JSON
        output_path = Path(output_file)
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        
        print(f"\n{'='*60}")
        print("EXTRACTION COMPLETE")
        print(f"{'='*60}")
        print(f"✅ Successfully processed: {len(results)}")
        print(f"❌ Failed: {failed}")
        print(f"\n📊 Extraction Statistics:")
        print(f"  Average OCR confidence: {df['ocr_confidence'].mean():.1f}%")
        print(f"  Average processing time: {df['processing_time_ms'].mean():.0f}ms")
        print(f"\n📄 Results saved to: {output_path}\n")
        
        # Field extraction rates
        print("Field Extraction Success Rates:")
        for col in ['vendor_name', 'invoice_date', 'total_amount', 'po_number']:
            if col in df.columns:
                success_rate = (df[col].notna().sum() / len(df)) * 100
                print(f"  {col}: {success_rate:.1f}%")
        
        return df


def main():
    """Main execution"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Extract data from invoice images using OCR')
    parser.add_argument('input_dir', type=str, help='Directory with invoice images')
    parser.add_argument('--output', '-o', type=str, default='extracted_data.json',
                       help='Output JSON file')
    parser.add_argument('--single', '-s', type=str, help='Process single image')
    
    args = parser.parse_args()
    
    # Initialize extractor
    extractor = OCRExtractor()
    
    if args.single:
        # Process single image
        print(f"Processing single image: {args.single}")
        invoice_data = extractor.extract_invoice_data(args.single)
        print(json.dumps(asdict(invoice_data), indent=2))
    else:
        # Batch process
        df = extractor.batch_extract(args.input_dir, args.output)
        
        # Save CSV as well
        csv_output = args.output.replace('.json', '.csv')
        df.to_csv(csv_output, index=False)
        print(f"📄 CSV saved to: {csv_output}\n")


if __name__ == "__main__":
    main()