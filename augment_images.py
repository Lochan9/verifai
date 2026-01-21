"""
VerifAI - Image Augmentation Pipeline
Generates realistic variations of invoice images to improve model robustness
"""

import os
import cv2
import numpy as np
from pathlib import Path
from typing import Tuple, List, Dict
import random
from PIL import Image, ImageEnhance, ImageFilter
from tqdm import tqdm
import json

class InvoiceAugmenter:
    """
    Augments invoice images with realistic transformations
    Simulates real-world scanning/imaging issues
    """
    
    def __init__(self, config: Dict = None):
        """
        Initialize augmenter with configuration
        
        Args:
            config: Dictionary with augmentation parameters
        """
        self.config = config or self._default_config()
        
    def _default_config(self) -> Dict:
        """Default augmentation configuration"""
        return {
            'difficulty': {
                'easy': 0.80,      # 80% easy augmentations
                'medium': 0.15,    # 15% medium
                'hard': 0.05,      # 5% hard
            },
            'transformations': {
                # Easy transformations
                'easy': {
                    'blur': {'enabled': True, 'kernel_range': (3, 5)},
                    'rotation': {'enabled': True, 'angle_range': (-5, 5)},
                    'brightness': {'enabled': True, 'factor_range': (0.9, 1.1)},
                    'contrast': {'enabled': True, 'factor_range': (0.9, 1.1)},
                },
                # Medium transformations
                'medium': {
                    'blur': {'enabled': True, 'kernel_range': (5, 9)},
                    'rotation': {'enabled': True, 'angle_range': (-10, 10)},
                    'brightness': {'enabled': True, 'factor_range': (0.8, 1.2)},
                    'contrast': {'enabled': True, 'factor_range': (0.8, 1.2)},
                    'noise': {'enabled': True, 'amount': 0.02},
                    'resolution': {'enabled': True, 'scale': 0.7},
                },
                # Hard transformations
                'hard': {
                    'blur': {'enabled': True, 'kernel_range': (9, 15)},
                    'rotation': {'enabled': True, 'angle_range': (-15, 15)},
                    'brightness': {'enabled': True, 'factor_range': (0.6, 1.4)},
                    'contrast': {'enabled': True, 'factor_range': (0.6, 1.4)},
                    'noise': {'enabled': True, 'amount': 0.05},
                    'resolution': {'enabled': True, 'scale': 0.5},
                    'skew': {'enabled': True, 'factor_range': (-0.1, 0.1)},
                },
            },
            'augmentation_factor': 5,  # Generate 5x original dataset size
        }
    
    def apply_blur(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Apply Gaussian blur"""
        config = self.config['transformations'][difficulty]['blur']
        if not config['enabled']:
            return image
        
        kernel_size = random.randint(*config['kernel_range'])
        if kernel_size % 2 == 0:  # Kernel must be odd
            kernel_size += 1
        
        return cv2.GaussianBlur(image, (kernel_size, kernel_size), 0)
    
    def apply_motion_blur(self, image: np.ndarray, kernel_size: int = 15) -> np.ndarray:
        """Apply motion blur to simulate movement during scanning"""
        kernel = np.zeros((kernel_size, kernel_size))
        kernel[int((kernel_size-1)/2), :] = np.ones(kernel_size)
        kernel = kernel / kernel_size
        
        return cv2.filter2D(image, -1, kernel)
    
    def apply_rotation(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Rotate image to simulate misaligned scanning"""
        config = self.config['transformations'][difficulty]['rotation']
        if not config['enabled']:
            return image
        
        angle = random.uniform(*config['angle_range'])
        h, w = image.shape[:2]
        center = (w // 2, h // 2)
        
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(image, M, (w, h), 
                                 borderMode=cv2.BORDER_CONSTANT,
                                 borderValue=(255, 255, 255))
        
        return rotated
    
    def apply_brightness(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Adjust brightness"""
        config = self.config['transformations'][difficulty]['brightness']
        if not config['enabled']:
            return image
        
        factor = random.uniform(*config['factor_range'])
        
        # Convert to PIL for easier manipulation
        pil_img = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        enhancer = ImageEnhance.Brightness(pil_img)
        enhanced = enhancer.enhance(factor)
        
        # Convert back to OpenCV format
        return cv2.cvtColor(np.array(enhanced), cv2.COLOR_RGB2BGR)
    
    def apply_contrast(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Adjust contrast"""
        config = self.config['transformations'][difficulty]['contrast']
        if not config['enabled']:
            return image
        
        factor = random.uniform(*config['factor_range'])
        
        # Convert to PIL
        pil_img = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        enhancer = ImageEnhance.Contrast(pil_img)
        enhanced = enhancer.enhance(factor)
        
        # Convert back
        return cv2.cvtColor(np.array(enhanced), cv2.COLOR_RGB2BGR)
    
    def apply_noise(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Add Gaussian noise"""
        config = self.config['transformations'][difficulty].get('noise')
        if not config or not config['enabled']:
            return image
        
        amount = config['amount']
        noise = np.random.normal(0, amount * 255, image.shape)
        noisy = np.clip(image + noise, 0, 255).astype(np.uint8)
        
        return noisy
    
    def apply_salt_pepper_noise(self, image: np.ndarray, amount: float = 0.02) -> np.ndarray:
        """Add salt and pepper noise"""
        noisy = image.copy()
        
        # Salt
        num_salt = int(amount * image.size * 0.5)
        coords = [np.random.randint(0, i - 1, num_salt) for i in image.shape[:2]]
        noisy[coords[0], coords[1]] = 255
        
        # Pepper
        num_pepper = int(amount * image.size * 0.5)
        coords = [np.random.randint(0, i - 1, num_pepper) for i in image.shape[:2]]
        noisy[coords[0], coords[1]] = 0
        
        return noisy
    
    def apply_resolution_reduction(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Reduce resolution to simulate low-quality scans"""
        config = self.config['transformations'][difficulty].get('resolution')
        if not config or not config['enabled']:
            return image
        
        scale = config['scale']
        h, w = image.shape[:2]
        
        # Downscale
        small = cv2.resize(image, (int(w * scale), int(h * scale)), 
                          interpolation=cv2.INTER_AREA)
        
        # Upscale back to original size
        upscaled = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
        
        return upscaled
    
    def apply_skew(self, image: np.ndarray, difficulty: str) -> np.ndarray:
        """Apply perspective transformation (skew)"""
        config = self.config['transformations'][difficulty].get('skew')
        if not config or not config['enabled']:
            return image
        
        h, w = image.shape[:2]
        factor = random.uniform(*config['factor_range'])
        
        # Define source and destination points
        pts1 = np.float32([[0, 0], [w, 0], [0, h], [w, h]])
        pts2 = np.float32([
            [0 + w*factor, 0],
            [w - w*factor, 0],
            [0 - w*factor, h],
            [w + w*factor, h]
        ])
        
        M = cv2.getPerspectiveTransform(pts1, pts2)
        skewed = cv2.warpPerspective(image, M, (w, h),
                                     borderMode=cv2.BORDER_CONSTANT,
                                     borderValue=(255, 255, 255))
        
        return skewed
    
    def augment_image(self, image: np.ndarray, difficulty: str = 'easy') -> np.ndarray:
        """
        Apply full augmentation pipeline to an image
        
        Args:
            image: Input image (BGR format)
            difficulty: 'easy', 'medium', or 'hard'
            
        Returns:
            Augmented image
        """
        aug = image.copy()
        
        # Apply transformations in sequence
        aug = self.apply_blur(aug, difficulty)
        aug = self.apply_rotation(aug, difficulty)
        aug = self.apply_brightness(aug, difficulty)
        aug = self.apply_contrast(aug, difficulty)
        aug = self.apply_noise(aug, difficulty)
        aug = self.apply_resolution_reduction(aug, difficulty)
        
        if difficulty == 'hard':
            aug = self.apply_skew(aug, difficulty)
        
        # 20% chance to add salt-pepper noise for medium/hard
        if difficulty in ['medium', 'hard'] and random.random() < 0.2:
            aug = self.apply_salt_pepper_noise(aug, amount=0.01)
        
        # 10% chance to add motion blur for hard
        if difficulty == 'hard' and random.random() < 0.1:
            aug = self.apply_motion_blur(aug, kernel_size=9)
        
        return aug
    
    def select_difficulty(self) -> str:
        """Randomly select difficulty based on distribution"""
        rand = random.random()
        
        if rand < self.config['difficulty']['easy']:
            return 'easy'
        elif rand < self.config['difficulty']['easy'] + self.config['difficulty']['medium']:
            return 'medium'
        else:
            return 'hard'
    
    def augment_dataset(self, 
                       input_dir: str, 
                       output_dir: str,
                       num_augmentations: int = None) -> Dict:
        """
        Augment entire dataset
        
        Args:
            input_dir: Directory containing original images
            output_dir: Directory to save augmented images
            num_augmentations: Number of augmented versions per image
                              (overrides config if specified)
        
        Returns:
            Statistics dictionary
        """
        input_path = Path(input_dir)
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Get all images
        extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif']
        images = []
        for ext in extensions:
            images.extend(input_path.glob(f'*{ext}'))
            images.extend(input_path.glob(f'*{ext.upper()}'))
        
        if not images:
            print(f"❌ No images found in {input_dir}")
            return {}
        
        print(f"\n{'='*60}")
        print(f"AUGMENTATION PIPELINE")
        print(f"{'='*60}")
        print(f"Input: {len(images)} original images")
        
        # Determine number of augmentations
        aug_per_image = num_augmentations or self.config['augmentation_factor']
        total_augmented = len(images) * aug_per_image
        
        print(f"Output: {total_augmented:,} augmented images ({aug_per_image}x)")
        print(f"Output directory: {output_path}\n")
        
        # Statistics
        stats = {
            'original_images': len(images),
            'augmented_per_image': aug_per_image,
            'total_augmented': 0,
            'difficulty_distribution': {'easy': 0, 'medium': 0, 'hard': 0},
            'failed': 0,
        }
        
        # Process each image
        print("Generating augmented images...\n")
        
        for img_path in tqdm(images, desc="Processing"):
            # Load image
            image = cv2.imread(str(img_path))
            if image is None:
                stats['failed'] += 1
                continue
            
            # Generate augmented versions
            for aug_idx in range(aug_per_image):
                # Select difficulty
                difficulty = self.select_difficulty()
                stats['difficulty_distribution'][difficulty] += 1
                
                # Augment
                aug_image = self.augment_image(image, difficulty)
                
                # Save with naming convention: original_name_aug{N}_{difficulty}.jpg
                stem = img_path.stem
                output_name = f"{stem}_aug{aug_idx:03d}_{difficulty}.jpg"
                output_file = output_path / output_name
                
                cv2.imwrite(str(output_file), aug_image)
                stats['total_augmented'] += 1
        
        # Print summary
        print(f"\n{'='*60}")
        print("AUGMENTATION COMPLETE")
        print(f"{'='*60}")
        print(f"✅ Successfully augmented: {stats['total_augmented']:,} images")
        print(f"❌ Failed: {stats['failed']}")
        print(f"\nDifficulty Distribution:")
        for difficulty, count in stats['difficulty_distribution'].items():
            percentage = (count / stats['total_augmented']) * 100
            print(f"  {difficulty.capitalize()}: {count:,} ({percentage:.1f}%)")
        
        total_size_mb = sum(f.stat().st_size for f in output_path.glob('*.jpg')) / (1024 * 1024)
        print(f"\nTotal output size: {total_size_mb:.1f} MB")
        print(f"Output directory: {output_path}\n")
        
        return stats
    
    def save_config(self, output_path: str = "augmentation_config.json"):
        """Save augmentation configuration"""
        with open(output_path, 'w') as f:
            json.dump(self.config, f, indent=2)
        print(f"📄 Config saved to: {output_path}")


def main():
    """Main execution"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Augment invoice images')
    parser.add_argument('input_dir', type=str, help='Input directory with original images')
    parser.add_argument('output_dir', type=str, help='Output directory for augmented images')
    parser.add_argument('--augmentation-factor', '-a', type=int, default=5,
                       help='Number of augmented versions per image (default: 5)')
    parser.add_argument('--easy', type=float, default=0.80,
                       help='Proportion of easy augmentations (default: 0.80)')
    parser.add_argument('--medium', type=float, default=0.15,
                       help='Proportion of medium augmentations (default: 0.15)')
    parser.add_argument('--hard', type=float, default=0.05,
                       help='Proportion of hard augmentations (default: 0.05)')
    
    args = parser.parse_args()
    
    # Create custom config
    config = {
        'difficulty': {
            'easy': args.easy,
            'medium': args.medium,
            'hard': args.hard,
        },
        'augmentation_factor': args.augmentation_factor,
    }
    
    # Run augmentation
    augmenter = InvoiceAugmenter()
    augmenter.augment_dataset(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        num_augmentations=args.augmentation_factor
    )


if __name__ == "__main__":
    main()