"""
VerifAI - Google Document AI Invoice Extractor
Uses Google Cloud Document AI Invoice Parser for high-accuracy extraction
"""

import os
from pathlib import Path
from typing import Dict, List, Optional
import json
from datetime import datetime
from dataclasses import dataclass, asdict
import pandas as pd
from tqdm import tqdm

# Google Cloud Document AI
from google.cloud import documentai_v1 as documentai
from google.api_core.client_options import ClientOptions

@dataclass
class InvoiceData:
    """Extracted invoice data from Document AI"""
    invoice_id: str
    
    # Supplier/Vendor
    supplier_name: Optional[str] = None
    supplier_address: Optional[str] = None
    supplier_tax_id: Optional[str] = None
    
    # Customer/Receiver
    receiver_name: Optional[str] = None
    receiver_address: Optional[str] = None
    
    # Invoice details
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    purchase_order: Optional[str] = None
    
    # Amounts
    currency: Optional[str] = None
    net_amount: Optional[float] = None
    total_tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    
    # Line items
    line_items: List[Dict] = None
    
    # Metadata
    confidence_score: float = 0.0
    processing_time_ms: float = 0.0
    extraction_timestamp: str = None
    
    def __post_init__(self):
        if self.line_items is None:
            self.line_items = []
        if self.extraction_timestamp is None:
            self.extraction_timestamp = datetime.now().isoformat()


class DocumentAIExtractor:
    """
    Extract invoice data using Google Cloud Document AI
    90-95% accuracy for invoices
    """
    
    def __init__(self, 
                 project_id: str,
                 location: str = "us",
                 processor_id: str = None,
                 credentials_path: str = None):
        """
        Initialize Document AI client
        
        Args:
            project_id: Your Google Cloud project ID
            location: Processor location (default: "us")
            processor_id: Invoice Parser processor ID
            credentials_path: Path to service account JSON (optional if env var set)
        """
        self.project_id = project_id
        self.location = location
        self.processor_id = processor_id
        
        # Set credentials if provided
        if credentials_path:
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = credentials_path
        
        # Initialize client
        opts = ClientOptions(api_endpoint=f"{location}-documentai.googleapis.com")
        self.client = documentai.DocumentProcessorServiceClient(client_options=opts)
        
        # Build processor name
        self.processor_name = self.client.processor_path(
            project_id, location, processor_id
        )
        
        print(f"✅ Document AI initialized")
        print(f"   Project: {project_id}")
        print(f"   Processor: {processor_id}")
        print(f"   Location: {location}\n")
    
    def extract_invoice_data(self, image_path: str) -> InvoiceData:
        """
        Extract structured data from invoice using Document AI
        
        Args:
            image_path: Path to invoice image
            
        Returns:
            InvoiceData object with extracted fields
        """
        start_time = datetime.now()
        
        # Read image file
        with open(image_path, "rb") as image_file:
            image_content = image_file.read()
        
        # Configure the request
        raw_document = documentai.RawDocument(
            content=image_content,
            mime_type=self._get_mime_type(image_path)
        )
        
        request = documentai.ProcessRequest(
            name=self.processor_name,
            raw_document=raw_document
        )
        
        # Process document
        result = self.client.process_document(request=request)
        document = result.document
        
        # Extract entities
        invoice_data = self._parse_entities(document, image_path)
        
        # Calculate processing time
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        invoice_data.processing_time_ms = processing_time
        
        # Calculate confidence (average of all entities)
        if document.entities:
            confidences = [entity.confidence for entity in document.entities if entity.confidence > 0]
            invoice_data.confidence_score = sum(confidences) / len(confidences) * 100 if confidences else 0
        
        return invoice_data
    
    def _get_mime_type(self, file_path: str) -> str:
        """Determine MIME type from file extension"""
        ext = Path(file_path).suffix.lower()
        mime_types = {
            '.pdf': 'application/pdf',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.tiff': 'image/tiff',
            '.tif': 'image/tiff',
        }
        return mime_types.get(ext, 'image/jpeg')
    
    def _parse_entities(self, document: documentai.Document, image_path: str) -> InvoiceData:
        """
        Parse Document AI entities into InvoiceData
        """
        invoice_data = InvoiceData(
            invoice_id=Path(image_path).stem
        )
        
        # Entity type mapping
        entity_map = {
            'supplier_name': 'supplier_name',
            'supplier_address': 'supplier_address',
            'supplier_tax_id': 'supplier_tax_id',
            'receiver_name': 'receiver_name',
            'receiver_address': 'receiver_address',
            'invoice_id': 'invoice_number',
            'invoice_date': 'invoice_date',
            'due_date': 'due_date',
            'purchase_order': 'purchase_order',
            'currency': 'currency',
            'net_amount': 'net_amount',
            'total_tax_amount': 'total_tax_amount',
            'total_amount': 'total_amount',
        }
        
        # Extract entities
        for entity in document.entities:
            entity_type = entity.type_
            
            if entity_type in entity_map:
                field_name = entity_map[entity_type]
                value = entity.mention_text.strip()
                
                # Convert numeric fields
                if field_name in ['net_amount', 'total_tax_amount', 'total_amount']:
                    try:
                        # Remove currency symbols and convert
                        value = value.replace('$', '').replace(',', '').strip()
                        value = float(value)
                    except:
                        value = None
                
                setattr(invoice_data, field_name, value)
            
            # Extract line items
            elif entity_type == 'line_item':
                line_item = {}
                for prop in entity.properties:
                    prop_type = prop.type_
                    prop_value = prop.mention_text.strip()
                    
                    if prop_type == 'line_item/description':
                        line_item['description'] = prop_value
                    elif prop_type == 'line_item/quantity':
                        try:
                            line_item['quantity'] = float(prop_value)
                        except:
                            line_item['quantity'] = prop_value
                    elif prop_type == 'line_item/unit_price':
                        try:
                            price = prop_value.replace('$', '').replace(',', '').strip()
                            line_item['unit_price'] = float(price)
                        except:
                            line_item['unit_price'] = prop_value
                    elif prop_type == 'line_item/amount':
                        try:
                            amount = prop_value.replace('$', '').replace(',', '').strip()
                            line_item['amount'] = float(amount)
                        except:
                            line_item['amount'] = prop_value
                
                if line_item:
                    invoice_data.line_items.append(line_item)
        
        return invoice_data
    
    def batch_extract(self, 
                     input_dir: str, 
                     output_file: str = "documentai_results.json",
                     max_files: int = None) -> pd.DataFrame:
        """
        Extract data from all invoices in directory
        
        Args:
            input_dir: Directory with invoice images
            output_file: Output JSON file path
            max_files: Maximum number of files to process (None = all)
            
        Returns:
            DataFrame with extracted data
        """
        input_path = Path(input_dir)
        
        # Get all images
        extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif', '.pdf']
        images = []
        for ext in extensions:
            images.extend(input_path.glob(f'*{ext}'))
            images.extend(input_path.glob(f'*{ext.upper()}'))
        
        if max_files:
            images = images[:max_files]
        
        if not images:
            print(f"❌ No images found in {input_dir}")
            return pd.DataFrame()
        
        print(f"\n{'='*60}")
        print(f"GOOGLE DOCUMENT AI - INVOICE EXTRACTION")
        print(f"{'='*60}")
        print(f"Processing {len(images)} invoices...")
        print(f"Estimated cost: ${len(images) * 0.0015:.2f} (~$1.50 per 1000 pages)\n")
        
        # Process all images
        results = []
        failed = 0
        
        for img_path in tqdm(images, desc="Extracting"):
            try:
                invoice_data = self.extract_invoice_data(str(img_path))
                results.append(asdict(invoice_data))
            except Exception as e:
                print(f"\n❌ Failed: {img_path.name}: {e}")
                failed += 1
        
        # Create DataFrame
        df = pd.DataFrame(results)
        
        # Save JSON
        output_path = Path(output_file)
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        
        # Print summary
        print(f"\n{'='*60}")
        print("EXTRACTION COMPLETE")
        print(f"{'='*60}")
        print(f"✅ Successfully processed: {len(results)}")
        print(f"❌ Failed: {failed}")
        
        if len(results) > 0:
            print(f"\n📊 Extraction Statistics:")
            print(f"  Average confidence: {df['confidence_score'].mean():.1f}%")
            print(f"  Average processing time: {df['processing_time_ms'].mean():.0f}ms")
            
            print(f"\n💰 Cost Breakdown:")
            print(f"  Pages processed: {len(results)}")
            print(f"  Total cost: ${len(results) * 0.0015:.2f}")
            
            print(f"\n📄 Results saved to: {output_path}")
            
            # Field extraction success rates
            print(f"\n📈 Field Extraction Success Rates:")
            for col in ['supplier_name', 'invoice_number', 'invoice_date', 'total_amount', 'purchase_order']:
                if col in df.columns:
                    success_rate = (df[col].notna().sum() / len(df)) * 100
                    print(f"  {col}: {success_rate:.1f}%")
        
        # Save CSV
        csv_output = output_file.replace('.json', '.csv')
        df.to_csv(csv_output, index=False)
        print(f"📄 CSV saved to: {csv_output}\n")
        
        return df


def main():
    """Main execution"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Extract invoice data using Google Cloud Document AI'
    )
    parser.add_argument('input_dir', type=str, 
                       help='Directory with invoice images')
    parser.add_argument('--output', '-o', type=str, 
                       default='documentai_results.json',
                       help='Output JSON file')
    parser.add_argument('--project-id', type=str, required=True,
                       help='Google Cloud Project ID')
    parser.add_argument('--processor-id', type=str, required=True,
                       help='Document AI Processor ID')
    parser.add_argument('--location', type=str, default='us',
                       help='Processor location (default: us)')
    parser.add_argument('--credentials', type=str,
                       help='Path to service account JSON')
    parser.add_argument('--single', '-s', type=str,
                       help='Process single image')
    parser.add_argument('--max-files', type=int,
                       help='Maximum number of files to process')
    
    args = parser.parse_args()
    
    # Initialize extractor
    extractor = DocumentAIExtractor(
        project_id=args.project_id,
        location=args.location,
        processor_id=args.processor_id,
        credentials_path=args.credentials
    )
    
    # Process single or batch
    if args.single:
        print(f"Processing single image: {args.single}\n")
        invoice_data = extractor.extract_invoice_data(args.single)
        print(json.dumps(asdict(invoice_data), indent=2))
    else:
        df = extractor.batch_extract(
            args.input_dir, 
            args.output,
            max_files=args.max_files
        )


if __name__ == "__main__":
    main()