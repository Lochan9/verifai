# services/webhook_service.py
import httpx
import hmac
import hashlib
import json
from database.connection import get_db_context
from database.models import Webhook
from config import settings
from datetime import datetime
import logging
from typing import Dict

logger = logging.getLogger(__name__)

class WebhookService:
    """
    Service for triggering webhooks to notify customers of events.
    """
    
    def trigger_webhook(self, tenant_id: str, event_type: str, payload: Dict):
        """
        Trigger all active webhooks for a tenant and event type.
        
        Args:
            tenant_id: Organization ID
            event_type: Event type (e.g., "invoice.completed", "invoice.failed")
            payload: Data to send to webhook URL
        """
        try:
            with get_db_context() as db:
                # Find active webhooks for this tenant and event
                webhooks = db.query(Webhook).filter(
                    Webhook.tenant_id == tenant_id,
                    Webhook.event_type == event_type,
                    Webhook.is_active == True
                ).all()
                
                if not webhooks:
                    logger.debug(f"No webhooks configured for {event_type} on tenant {tenant_id}")
                    return
                
                logger.info(f"Triggering {len(webhooks)} webhook(s) for {event_type}")
                
                for webhook in webhooks:
                    self._send_webhook(db, webhook, payload)
        
        except Exception as e:
            logger.error(f"Error triggering webhooks: {str(e)}")
    
    def _send_webhook(self, db, webhook: Webhook, payload: Dict):
        """
        Send webhook HTTP request.
        """
        try:
            # Prepare payload
            webhook_payload = {
                "event_type": webhook.event_type,
                "timestamp": datetime.utcnow().isoformat(),
                "data": payload
            }
            
            # Generate signature for verification
            signature = self._generate_signature(webhook.secret, webhook_payload)
            
            # Send HTTP POST request
            headers = {
                "Content-Type": "application/json",
                "X-VerifAI-Signature": signature,
                "X-VerifAI-Event": webhook.event_type,
            }
            
            with httpx.Client(timeout=settings.WEBHOOK_TIMEOUT_SECONDS) as client:
                response = client.post(
                    webhook.url,
                    json=webhook_payload,
                    headers=headers
                )
                
                # Update webhook status
                webhook.last_triggered_at = datetime.utcnow()
                webhook.last_status_code = response.status_code
                
                if response.status_code in [200, 201, 202, 204]:
                    webhook.retry_count = 0  # Reset on success
                    logger.info(f"✓ Webhook delivered: {webhook.url} ({response.status_code})")
                else:
                    webhook.retry_count += 1
                    logger.warning(f"✗ Webhook failed: {webhook.url} ({response.status_code})")
                    
                    # Disable webhook if max retries exceeded
                    if webhook.retry_count >= webhook.max_retries:
                        webhook.is_active = False
                        logger.error(f"Webhook disabled after {webhook.retry_count} failures: {webhook.url}")
                
                db.commit()
        
        except httpx.TimeoutException:
            logger.error(f"Webhook timeout: {webhook.url}")
            webhook.retry_count += 1
            db.commit()
        
        except Exception as e:
            logger.error(f"Webhook error: {webhook.url} - {str(e)}")
            webhook.retry_count += 1
            db.commit()
    
    def _generate_signature(self, secret: str, payload: Dict) -> str:
        """
        Generate HMAC signature for webhook verification.
        Customers can verify the signature to ensure the webhook is from VerifAI.
        """
        if not secret:
            return ""
        
        payload_bytes = json.dumps(payload, sort_keys=True).encode('utf-8')
        signature = hmac.new(
            secret.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        
        return signature

# Singleton instance
webhook_service = WebhookService()