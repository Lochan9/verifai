"""
VerifAI - Improved OCR Extraction Pipeline
Enhanced preprocessing and smarter field extraction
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
    bbox: Optional[Tuple[int, int, int, int]] = None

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

class ImprovedOCRExtractor:
    """
    Enhanced OCR extractor with better preprocessing and field extraction
    """
    
    def __init__(self, config: Dict = None):
        """Initialize with configuration"""
        self.config = config or self._default_config()
        
        try:
            pytesseract.get_tesseract_version()
        except Exception as e:
            print(f"❌ Tesseract not found. Please install tesseract-ocr")
            raise e
    
    def _default_config(self) -> Dict:
        """Enhanced default configuration"""
        return {
            'tesseract': {
                'lang': 'eng',
                'config': '--oem 3 --psm 6',
            },
            'preprocessing': {
                'grayscale': True,
                'denoise': True,
                'sharpen': True,
                'deskew': True,
                'adaptive_threshold': True,
                'morphology': True,
            },
            'confidence_threshold': 50.0,
        }
    
    def enhance_contrast(self, image: np.ndarray) -> np.ndarray:
        """Enhance image contrast using CLAHE"""
        if len(image.shape) == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(image)
        return enhanced
    
    def sharpen_image(self, image: np.ndarray) -> np.ndarray:
        """Sharpen image to improve text clarity"""
        kernel = np.array([[-1, -1, -1],
                          [-1,  9, -1],
                          [-1, -1, -1]])
        sharpened = cv2.filter2D(image, -1, kernel)
        return sharpened
    
    def deskew_image(self, image: np.ndarray) -> np.ndarray:
        """Correct skew/rotation in scanned documents"""
        # Detect lines using HoughLines
        edges = cv2.Canny(image, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi/180, 200)
        
        if lines is None:
            return image
        
        # Calculate average angle
        angles = []
        for rho, theta in lines[:10]:  # Use first 10 lines
            angle = np.degrees(theta) - 90
            if abs(angle) < 45:  # Only consider small angles
                angles.append(angle)
        
        if not angles:
            return image
        
        median_angle = np.median(angles)
        
        # Rotate image
        (h, w) = image.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(image, M, (w, h), 
                                 flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
        
        return rotated
    
    def apply_morphology(self, image: np.ndarray) -> np.ndarray:
        """Apply morphological operations to clean up image"""
        # Remove small noise
        kernel = np.ones((2, 2), np.uint8)
        cleaned = cv2.morphologyEx(image, cv2.MORPH_CLOSE, kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel)
        return cleaned
    
    def preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """
        Enhanced preprocessing pipeline
        """
        processed = image.copy()
        
        # Convert to grayscale
        if len(processed.shape) == 3:
            processed = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
        
        # Enhance contrast
        processed = self.enhance_contrast(processed)
        
        # Denoise
        if self.config['preprocessing']['denoise']:
            processed = cv2.fastNlMeansDenoising(processed, None, 10, 7, 21)
        
        # Sharpen
        if self.config['preprocessing']['sharpen']:
            processed = self.sharpen_image(processed)
        
        # Deskew (may be slow, optional)
        if self.config['preprocessing']['deskew']:
            try:
                processed = self.deskew_image(processed)
            except:
                pass  # Skip if deskew fails
        
        # Adaptive thresholding
        if self.config['preprocessing']['adaptive_threshold']:
            processed = cv2.adaptiveThreshold(
                processed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                cv2.THRESH_BINARY, 11, 2
            )
        
        # Morphology
        if self.config['preprocessing']['morphology']:
            processed = self.apply_morphology(processed)
        
        return processed
    
    def extract_text_with_boxes(self, image: np.ndarray) -> Tuple[str, List[Dict]]:
        """Extract text with bounding boxes"""
        preprocessed = self.preprocess_image(image)
        
        # Get detailed data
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
            text = data['text'][i].strip()
            if not text:
                continue
            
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
        """
        Enhanced vendor name extraction
        Look for company indicators and position
        """
        lines = text.split('\n')
        
        # Company indicators
        company_keywords = ['LLC', 'Inc', 'Corp', 'Ltd', 'Company', 'Co.', 'Corporation']
        
        # First try: lines with company keywords
        for i, line in enumerate(lines[:10]):  # Check first 10 lines
            line = line.strip()
            if any(keyword in line for keyword in company_keywords):
                line_words = [w for w in word_data if w['text'] in line]
                avg_conf = np.mean([w['conf'] for w in line_words]) if line_words else 0
                return ExtractedField('vendor_name', line, avg_conf)
        
        # Second try: First non-empty line that's not an address
        address_indicators = ['Address:', 'Apt', 'Suite', 'Street', 'Ave', 'Road']
        for line in lines[:5]:
            line = line.strip()
            if len(line) > 5 and not any(ind in line for ind in address_indicators):
                # Check if it has capital letters (company names are usually capitalized)
                if any(char.isupper() for char in line):
                    line_words = [w for w in word_data if w['text'] in line]
                    avg_conf = np.mean([w['conf'] for w in line_words]) if line_words else 0
                    return ExtractedField('vendor_name', line, avg_conf)
        
        # Fallback: first substantial line
        for line in lines[:5]:
            line = line.strip()
            if len(line) > 5:
                line_words = [w for w in word_data if w['text'] in line]
                avg_conf = np.mean([w['conf'] for w in line_words]) if line_words else 0
                return ExtractedField('vendor_name', line, avg_conf)
        
        return ExtractedField('vendor_name', '', 0.0)
    
    def extract_dates(self, text: str) -> Tuple[ExtractedField, ExtractedField]:
        """
        Enhanced date extraction with multiple formats
        """
        # Extended date patterns
        date_patterns = [
            r'(\d{1,2}[-/]\w{3}[-/]\d{4})',           # 16-May-2009
            r'(\d{1,2}[-/]\d{1,2}[-/]\d{4})',         # 16/05/2009 or 05-16-2009
            r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})',         # 2009-05-16
            r'(\w{3}\s+\d{1,2},?\s+\d{4})',           # May 16, 2009
            r'(\d{1,2}\s+\w{3}\s+\d{4})',             # 16 May 2009
            r'(\w{3}\.?\s+\d{1,2},?\s+\d{4})',        # May. 16, 2009
        ]
        
        invoice_date = None
        due_date = None
        
        # Look for invoice date
        for pattern in date_patterns:
            if not invoice_date:
                # Try multiple labels
                for label in ['Date', 'Invoice Date', 'DATE', 'Dated']:
                    match = re.search(rf'{label}[\s:]*' + pattern, text, re.IGNORECASE)
                    if match:
                        invoice_date = match.group(1)
                        break
        
        # Look for due date
        for pattern in date_patterns:
            if not due_date:
                for label in ['Due Date', 'Due', 'Payment Due', 'DUE DATE']:
                    match = re.search(rf'{label}[\s:]*' + pattern, text, re.IGNORECASE)
                    if match:
                        due_date = match.group(1)
                        break
        
        return (
            ExtractedField('invoice_date', invoice_date or '', 85.0 if invoice_date else 0.0),
            ExtractedField('due_date', due_date or '', 85.0 if due_date else 0.0)
        )
    
    def extract_numbers(self, text: str) -> Dict[str, ExtractedField]:
        """Enhanced number extraction"""
        fields = {}
        
        # PO Number - more flexible
        po_patterns = [
            r'(?:PO\s*Number|PO\s*#|Purchase\s*Order)[\s:]*(\w+)',
            r'(?:PO)[\s:]*(\d+)',
        ]
        
        po_number = None
        for pattern in po_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                po_number = match.group(1)
                break
        
        fields['po_number'] = ExtractedField('po_number', po_number or '', 85.0 if po_number else 0.0)
        
        # Invoice Number - more flexible
        inv_patterns = [
            r'(?:Invoice\s*Number|Invoice\s*#|Inv\s*#)[\s:]*(\w+)',
            r'(?:Invoice|INVOICE)[\s#:]*(\w+)',
        ]
        
        inv_number = None
        for pattern in inv_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                inv_number = match.group(1)
                # Make sure it's not just "Invoice" itself
                if inv_number.lower() not in ['invoice', 'number']:
                    break
        
        fields['invoice_number'] = ExtractedField('invoice_number', inv_number or '', 85.0 if inv_number else 0.0)
        
        return fields
    
    def extract_amounts(self, text: str) -> Dict[str, ExtractedField]:
        """Enhanced amount extraction"""
        fields = {}
        
        # More flexible amount pattern
        amount_patterns = [
            r'\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',    # $123.45 or $1,234.56
            r'(\d{1,3}(?:,\d{3})*(?:\.\d{2}))',          # 123.45
        ]
        
        # Subtotal
        for pattern in amount_patterns:
            match = re.search(r'(?:SUB[_\s-]?TOTAL|Subtotal)[\s:$]*' + pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).replace(',', '')
                fields['subtotal'] = ExtractedField('subtotal', value, 85.0)
                break
        if 'subtotal' not in fields:
            fields['subtotal'] = ExtractedField('subtotal', '', 0.0)
        
        # Tax
        for pattern in amount_patterns:
            match = re.search(r'(?:TAX|Tax|VAT)[\s:$\(]*(?:\d+\.?\d*%)?[\s:$\)]*' + pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).replace(',', '')
                fields['tax_amount'] = ExtractedField('tax_amount', value, 85.0)
                break
        if 'tax_amount' not in fields:
            fields['tax_amount'] = ExtractedField('tax_amount', '', 0.0)
        
        # Discount
        for pattern in amount_patterns:
            match = re.search(r'(?:DISCOUNT|Discount)[\s:$\(-]*' + pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).replace(',', '')
                fields['discount'] = ExtractedField('discount', value, 85.0)
                break
        if 'discount' not in fields:
            fields['discount'] = ExtractedField('discount', '', 0.0)
        
        # Total - usually the largest amount or last amount
        for pattern in amount_patterns:
            match = re.search(r'(?:TOTAL|Total|Grand\s*Total)[\s:$]*' + pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).replace(',', '')
                fields['total_amount'] = ExtractedField('total_amount', value, 90.0)
                break
        if 'total_amount' not in fields:
            fields['total_amount'] = ExtractedField('total_amount', '', 0.0)
        
        return fields
    
    def extract_invoice_data(self, image_path: str) -> InvoiceData:
        """
        Complete enhanced extraction pipeline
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
        
        # Extract individual fields with enhanced methods
        vendor = self.extract_vendor_name(full_text, word_data)
        invoice_date, due_date = self.extract_dates(full_text)
        numbers = self.extract_numbers(full_text)
        amounts = self.extract_amounts(full_text)
        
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
            line_items=[],
            ocr_confidence=avg_confidence,
            processing_time_ms=processing_time,
        )
        
        return invoice_data
    
    def batch_extract(self, input_dir: str, output_file: str = "extracted_data_improved.json") -> pd.DataFrame:
        """Batch extraction with improved methods"""
        input_path = Path(input_dir)
        
        extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif']
        images = []
        for ext in extensions:
            images.extend(input_path.glob(f'*{ext}'))
            images.extend(input_path.glob(f'*{ext.upper()}'))
        
        if not images:
            print(f"❌ No images found in {input_dir}")
            return pd.DataFrame()
        
        print(f"\n{'='*60}")
        print(f"IMPROVED OCR EXTRACTION PIPELINE")
        print(f"{'='*60}")
        print(f"Processing {len(images)} invoices...\n")
        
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
        
        df = pd.DataFrame(results)
        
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
        for col in ['vendor_name', 'invoice_date', 'invoice_number', 'total_amount', 'po_number']:
            if col in df.columns:
                success_rate = (df[col].notna().sum() / len(df)) * 100
                print(f"  {col}: {success_rate:.1f}%")
        
        return df


def main():
    """Main execution"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Extract data from invoices using IMPROVED OCR')
    parser.add_argument('input_dir', type=str, help='Directory with invoice images')
    parser.add_argument('--output', '-o', type=str, default='extracted_data_improved.json',
                       help='Output JSON file')
    parser.add_argument('--single', '-s', type=str, help='Process single image')
    
    args = parser.parse_args()
    
    extractor = ImprovedOCRExtractor()
    
    if args.single:
        print(f"Processing single image: {args.single}")
        invoice_data = extractor.extract_invoice_data(args.single)
        print(json.dumps(asdict(invoice_data), indent=2))
    else:
        df = extractor.batch_extract(args.input_dir, args.output)
        csv_output = args.output.replace('.json', '.csv')
        df.to_csv(csv_output, index=False)
        print(f"📄 CSV saved to: {csv_output}\n")


if __name__ == "__main__":
    main()