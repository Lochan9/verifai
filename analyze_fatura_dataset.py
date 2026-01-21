"""
VerifAI - Fatura Dataset Analyzer
Analyzes invoice dataset to understand composition, quality, and characteristics
"""

import os
import json
from pathlib import Path
from typing import Dict, List, Tuple
import cv2
import numpy as np
from PIL import Image
from collections import Counter, defaultdict
from datetime import datetime
import re

class FaturaDatasetAnalyzer:
    """Comprehensive analysis of Fatura invoice dataset"""
    
    def __init__(self, dataset_path: str):
        """
        Initialize analyzer
        
        Args:
            dataset_path: Path to directory containing Fatura images
        """
        self.dataset_path = Path(dataset_path)
        self.images = []
        self.analysis_results = {}
        
    def load_dataset(self) -> List[Path]:
        """Load all image files from dataset"""
        print(f"Loading dataset from: {self.dataset_path}")
        
        # Support common image formats
        extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp']
        
        self.images = []
        for ext in extensions:
            self.images.extend(self.dataset_path.glob(f'*{ext}'))
            self.images.extend(self.dataset_path.glob(f'*{ext.upper()}'))
        
        print(f"✅ Found {len(self.images)} images")
        return self.images
    
    def analyze_image_quality(self, image_path: Path) -> Dict:
        """
        Analyze quality metrics for a single image
        
        Returns:
            Dict with quality metrics
        """
        try:
            # Load image
            img = cv2.imread(str(image_path))
            if img is None:
                return None
            
            # Convert to grayscale for analysis
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            
            # Quality metrics
            metrics = {
                'width': img.shape[1],
                'height': img.shape[0],
                'channels': img.shape[2] if len(img.shape) == 3 else 1,
                'file_size_kb': image_path.stat().st_size / 1024,
                'resolution_dpi': self._estimate_dpi(img),
                'brightness': np.mean(gray),
                'contrast': np.std(gray),
                'sharpness': self._calculate_sharpness(gray),
                'aspect_ratio': img.shape[1] / img.shape[0],
            }
            
            # Quality score (0-100)
            metrics['quality_score'] = self._calculate_quality_score(metrics)
            
            return metrics
            
        except Exception as e:
            print(f"Error analyzing {image_path}: {e}")
            return None
    
    def _estimate_dpi(self, img: np.ndarray) -> int:
        """Estimate DPI based on image dimensions"""
        # Assuming standard A4 page (8.27 x 11.69 inches)
        height_inches = 11.69
        dpi = img.shape[0] / height_inches
        return int(dpi)
    
    def _calculate_sharpness(self, gray: np.ndarray) -> float:
        """Calculate image sharpness using Laplacian variance"""
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        sharpness = laplacian.var()
        return sharpness
    
    def _calculate_quality_score(self, metrics: Dict) -> int:
        """
        Calculate overall quality score (0-100)
        Based on resolution, sharpness, contrast
        """
        score = 0
        
        # Resolution score (0-30)
        dpi = metrics['resolution_dpi']
        if dpi >= 300:
            score += 30
        elif dpi >= 200:
            score += 20
        elif dpi >= 150:
            score += 10
        
        # Sharpness score (0-40)
        sharpness = metrics['sharpness']
        if sharpness >= 500:
            score += 40
        elif sharpness >= 300:
            score += 30
        elif sharpness >= 100:
            score += 20
        else:
            score += 10
        
        # Contrast score (0-30)
        contrast = metrics['contrast']
        if contrast >= 50:
            score += 30
        elif contrast >= 30:
            score += 20
        elif contrast >= 15:
            score += 10
        
        return min(score, 100)
    
    def extract_metadata_from_filename(self, filename: str) -> Dict:
        """
        Extract metadata from filename
        Example: Template1_Instance195.jpg
        """
        metadata = {}
        
        # Extract template number
        template_match = re.search(r'Template(\d+)', filename)
        if template_match:
            metadata['template_id'] = int(template_match.group(1))
        
        # Extract instance number
        instance_match = re.search(r'Instance(\d+)', filename)
        if instance_match:
            metadata['instance_id'] = int(instance_match.group(1))
        
        return metadata
    
    def analyze_full_dataset(self) -> Dict:
        """
        Perform comprehensive analysis of entire dataset
        
        Returns:
            Complete analysis results
        """
        print("\n" + "="*60)
        print("FATURA DATASET ANALYSIS")
        print("="*60 + "\n")
        
        # Load dataset
        images = self.load_dataset()
        
        if not images:
            print("❌ No images found!")
            return {}
        
        # Initialize counters
        quality_metrics = []
        templates = []
        instances = []
        resolutions = []
        file_sizes = []
        quality_scores = []
        
        # Analyze each image
        print("\nAnalyzing images...")
        for i, img_path in enumerate(images):
            if i % 100 == 0:
                print(f"  Processed {i}/{len(images)} images...")
            
            # Quality analysis
            metrics = self.analyze_image_quality(img_path)
            if metrics:
                quality_metrics.append(metrics)
                resolutions.append(f"{metrics['width']}x{metrics['height']}")
                file_sizes.append(metrics['file_size_kb'])
                quality_scores.append(metrics['quality_score'])
            
            # Filename metadata
            metadata = self.extract_metadata_from_filename(img_path.name)
            if 'template_id' in metadata:
                templates.append(metadata['template_id'])
            if 'instance_id' in metadata:
                instances.append(metadata['instance_id'])
        
        print(f"  Processed {len(images)}/{len(images)} images ✅\n")
        
        # Compile results
        results = {
            'summary': {
                'total_images': len(images),
                'valid_images': len(quality_metrics),
                'analysis_date': datetime.now().isoformat(),
                'dataset_path': str(self.dataset_path),
            },
            'templates': {
                'unique_templates': len(set(templates)),
                'template_ids': sorted(set(templates)),
                'instances_per_template': dict(Counter(templates)),
            },
            'quality': {
                'avg_quality_score': np.mean(quality_scores),
                'min_quality_score': np.min(quality_scores),
                'max_quality_score': np.max(quality_scores),
                'quality_distribution': {
                    'excellent (90-100)': sum(1 for s in quality_scores if s >= 90),
                    'good (70-89)': sum(1 for s in quality_scores if 70 <= s < 90),
                    'fair (50-69)': sum(1 for s in quality_scores if 50 <= s < 70),
                    'poor (<50)': sum(1 for s in quality_scores if s < 50),
                }
            },
            'resolution': {
                'unique_resolutions': len(set(resolutions)),
                'most_common': Counter(resolutions).most_common(5),
                'avg_width': np.mean([m['width'] for m in quality_metrics]),
                'avg_height': np.mean([m['height'] for m in quality_metrics]),
                'avg_dpi': np.mean([m['resolution_dpi'] for m in quality_metrics]),
            },
            'file_size': {
                'avg_size_kb': np.mean(file_sizes),
                'min_size_kb': np.min(file_sizes),
                'max_size_kb': np.max(file_sizes),
                'total_size_mb': sum(file_sizes) / 1024,
            },
            'image_properties': {
                'avg_brightness': np.mean([m['brightness'] for m in quality_metrics]),
                'avg_contrast': np.mean([m['contrast'] for m in quality_metrics]),
                'avg_sharpness': np.mean([m['sharpness'] for m in quality_metrics]),
            }
        }
        
        self.analysis_results = results
        return results
    
    def print_report(self):
        """Print human-readable analysis report"""
        results = self.analysis_results
        
        if not results:
            print("No analysis results available. Run analyze_full_dataset() first.")
            return
        
        print("\n" + "="*60)
        print("DATASET SUMMARY")
        print("="*60)
        print(f"Total Images: {results['summary']['total_images']:,}")
        print(f"Valid Images: {results['summary']['valid_images']:,}")
        print(f"Dataset Path: {results['summary']['dataset_path']}")
        
        print("\n" + "="*60)
        print("TEMPLATE ANALYSIS")
        print("="*60)
        print(f"Unique Templates: {results['templates']['unique_templates']}")
        print(f"Template IDs: {results['templates']['template_ids']}")
        print("\nInstances per Template:")
        for template_id, count in sorted(results['templates']['instances_per_template'].items()):
            print(f"  Template {template_id}: {count} instances")
        
        print("\n" + "="*60)
        print("QUALITY ANALYSIS")
        print("="*60)
        print(f"Average Quality Score: {results['quality']['avg_quality_score']:.1f}/100")
        print(f"Quality Range: {results['quality']['min_quality_score']:.0f} - {results['quality']['max_quality_score']:.0f}")
        print("\nQuality Distribution:")
        for category, count in results['quality']['quality_distribution'].items():
            percentage = (count / results['summary']['valid_images']) * 100
            print(f"  {category}: {count} ({percentage:.1f}%)")
        
        print("\n" + "="*60)
        print("RESOLUTION ANALYSIS")
        print("="*60)
        print(f"Average Resolution: {results['resolution']['avg_width']:.0f} x {results['resolution']['avg_height']:.0f}")
        print(f"Average DPI: {results['resolution']['avg_dpi']:.0f}")
        print(f"Unique Resolutions: {results['resolution']['unique_resolutions']}")
        print("\nMost Common Resolutions:")
        for resolution, count in results['resolution']['most_common']:
            print(f"  {resolution}: {count} images")
        
        print("\n" + "="*60)
        print("FILE SIZE ANALYSIS")
        print("="*60)
        print(f"Average File Size: {results['file_size']['avg_size_kb']:.1f} KB")
        print(f"Size Range: {results['file_size']['min_size_kb']:.1f} - {results['file_size']['max_size_kb']:.1f} KB")
        print(f"Total Dataset Size: {results['file_size']['total_size_mb']:.1f} MB")
        
        print("\n" + "="*60)
        print("IMAGE PROPERTIES")
        print("="*60)
        print(f"Average Brightness: {results['image_properties']['avg_brightness']:.1f}")
        print(f"Average Contrast: {results['image_properties']['avg_contrast']:.1f}")
        print(f"Average Sharpness: {results['image_properties']['avg_sharpness']:.1f}")
        
        print("\n" + "="*60)
        print("RECOMMENDATIONS")
        print("="*60)
        
        # Generate recommendations
        avg_quality = results['quality']['avg_quality_score']
        avg_dpi = results['resolution']['avg_dpi']
        poor_quality_pct = (results['quality']['quality_distribution']['poor (<50)'] / 
                           results['summary']['valid_images']) * 100
        
        if avg_quality >= 80:
            print("✅ Overall quality is EXCELLENT - good for training")
        elif avg_quality >= 60:
            print("⚠️  Overall quality is GOOD - minor augmentation needed")
        else:
            print("🚨 Overall quality is LOW - heavy augmentation required")
        
        if avg_dpi >= 200:
            print("✅ Resolution is GOOD for OCR (>= 200 DPI)")
        else:
            print("⚠️  Resolution is LOW for OCR (< 200 DPI) - may affect accuracy")
        
        if poor_quality_pct > 10:
            print(f"⚠️  {poor_quality_pct:.1f}% of images are poor quality - filter or augment")
        
        print("\n✅ Analysis complete!\n")
    
    def save_report(self, output_path: str = "fatura_analysis_report.json"):
        """Save analysis results to JSON file"""
        output_file = Path(output_path)
        
        with open(output_file, 'w') as f:
            json.dump(self.analysis_results, f, indent=2)
        
        print(f"📄 Report saved to: {output_file}")
        return output_file


def main():
    """Main execution"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Analyze Fatura invoice dataset')
    parser.add_argument('dataset_path', type=str, help='Path to Fatura dataset directory')
    parser.add_argument('--output', '-o', type=str, default='fatura_analysis_report.json',
                       help='Output JSON file path')
    
    args = parser.parse_args()
    
    # Run analysis
    analyzer = FaturaDatasetAnalyzer(args.dataset_path)
    analyzer.analyze_full_dataset()
    analyzer.print_report()
    analyzer.save_report(args.output)


if __name__ == "__main__":
    main()