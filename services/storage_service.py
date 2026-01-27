# services/storage_service.py
import os
import uuid
from typing import BinaryIO, Tuple
from datetime import datetime
from config import settings
import logging

# Try to import magic, fallback to extension-based detection
try:
    import magic
    HAS_MAGIC = True
except ImportError:
    HAS_MAGIC = False
    logging.warning("python-magic not available, using file extension detection")

logger = logging.getLogger(__name__)

class StorageService:
    """
    Handle file uploads to local filesystem, S3, or Google Cloud Storage.
    """
    
    def __init__(self):
        self.storage_type = settings.STORAGE_TYPE
        
        if self.storage_type == "local":
            self.base_path = settings.STORAGE_PATH
        elif self.storage_type == "s3":
            import boto3
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION
            )
            self.bucket_name = settings.AWS_BUCKET_NAME
        elif self.storage_type == "gcs":
            from google.cloud import storage as gcs
            self.gcs_client = gcs.Client()
            self.bucket_name = settings.GCS_BUCKET_NAME
            self.bucket = self.gcs_client.bucket(self.bucket_name)
    
    def save_upload(
        self, 
        file_content: bytes, 
        filename: str, 
        tenant_id: str
    ) -> Tuple[str, str, int]:
        """
        Save uploaded file.
        
        Args:
            file_content: File bytes
            filename: Original filename
            tenant_id: Organization ID for multi-tenancy
        
        Returns:
            Tuple of (file_path, file_type, file_size)
        """
        # Validate file type (pass filename for extension-based detection)
        file_type = self._get_file_type(file_content, filename)
        if not self._is_allowed_file_type(filename):
            raise ValueError(f"File type not allowed: {filename}")
        
        logger.info(f"Detected file type: {file_type} for {filename}")
        
        # Validate file size
        file_size = len(file_content)
        max_size = settings.MAX_FILE_SIZE_MB * 1024 * 1024
        if file_size > max_size:
            raise ValueError(f"File size exceeds limit: {file_size} > {max_size}")
        
        # Generate unique filename
        file_extension = os.path.splitext(filename)[1].lower()
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        
        # Create tenant-specific path
        date_path = datetime.utcnow().strftime("%Y/%m/%d")
        relative_path = f"{tenant_id}/uploads/{date_path}/{unique_filename}"
        
        # Save file
        if self.storage_type == "local":
            file_path = self._save_local(file_content, relative_path)
        elif self.storage_type == "s3":
            file_path = self._save_s3(file_content, relative_path)
        elif self.storage_type == "gcs":
            file_path = self._save_gcs(file_content, relative_path)
        else:
            raise ValueError(f"Unknown storage type: {self.storage_type}")
        
        logger.info(f"✓ File saved: {file_path} ({file_size} bytes)")
        return file_path, file_type, file_size
    
    def get_file(self, file_path: str) -> bytes:
        """
        Retrieve file content.
        """
        if self.storage_type == "local":
            return self._get_local(file_path)
        elif self.storage_type == "s3":
            return self._get_s3(file_path)
        elif self.storage_type == "gcs":
            return self._get_gcs(file_path)
        else:
            raise ValueError(f"Unknown storage type: {self.storage_type}")
    
    def delete_file(self, file_path: str) -> bool:
        """
        Delete file.
        """
        try:
            if self.storage_type == "local":
                full_path = os.path.join(self.base_path, file_path)
                if os.path.exists(full_path):
                    os.remove(full_path)
                    return True
            elif self.storage_type == "s3":
                self.s3_client.delete_object(
                    Bucket=self.bucket_name,
                    Key=file_path
                )
                return True
            elif self.storage_type == "gcs":
                blob = self.bucket.blob(file_path)
                blob.delete()
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {str(e)}")
            return False
    
    def _save_local(self, file_content: bytes, relative_path: str) -> str:
        """Save file to local filesystem."""
        full_path = os.path.join(self.base_path, relative_path)
        
        # Create directories if needed
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        
        # Write file
        with open(full_path, 'wb') as f:
            f.write(file_content)
        
        return relative_path
    
    def _save_s3(self, file_content: bytes, relative_path: str) -> str:
        """Save file to S3."""
        self.s3_client.put_object(
            Bucket=self.bucket_name,
            Key=relative_path,
            Body=file_content
        )
        return relative_path
    
    def _save_gcs(self, file_content: bytes, relative_path: str) -> str:
        """Save file to Google Cloud Storage."""
        blob = self.bucket.blob(relative_path)
        blob.upload_from_string(file_content)
        return relative_path
    
    def _get_local(self, file_path: str) -> bytes:
        """Get file from local filesystem."""
        full_path = os.path.join(self.base_path, file_path)
        with open(full_path, 'rb') as f:
            return f.read()
    
    def _get_s3(self, file_path: str) -> bytes:
        """Get file from S3."""
        response = self.s3_client.get_object(
            Bucket=self.bucket_name,
            Key=file_path
        )
        return response['Body'].read()
    
    def _get_gcs(self, file_path: str) -> bytes:
        """Get file from Google Cloud Storage."""
        blob = self.bucket.blob(file_path)
        return blob.download_as_bytes()
    
    def _get_file_type(self, file_content: bytes, filename: str = None) -> str:
        """
        Detect file type from content or filename.
        Returns simple type: 'pdf', 'png', 'jpg', 'jpeg'
        """
        # First try to detect from file extension (most reliable)
        if filename:
            ext = os.path.splitext(filename)[1].lower()
            if ext == '.pdf':
                return 'pdf'
            elif ext in ['.jpg', '.jpeg']:
                return 'jpg'
            elif ext == '.png':
                return 'png'
        
        # Fallback: try magic if available
        if HAS_MAGIC:
            try:
                mime = magic.from_buffer(file_content, mime=True)
                # Convert MIME type to simple type
                if mime == 'application/pdf':
                    return 'pdf'
                elif mime == 'image/png':
                    return 'png'
                elif mime in ['image/jpeg', 'image/jpg']:
                    return 'jpg'
            except Exception:
                pass
        
        # Final fallback: use filename extension if provided
        if filename:
            ext = os.path.splitext(filename)[1].lower()
            if ext == '.pdf':
                return 'pdf'
            elif ext in ['.jpg', '.jpeg']:
                return 'jpg'
            elif ext == '.png':
                return 'png'
        
        # Last resort: default to pdf
        logger.warning("Could not determine file type, defaulting to 'pdf'")
        return 'pdf'
    
    def _is_allowed_file_type(self, filename: str) -> bool:
        """
        Check if file extension is allowed.
        """
        file_extension = os.path.splitext(filename)[1].lower()
        return file_extension in settings.ALLOWED_FILE_TYPES

# Singleton instance
storage_service = StorageService()