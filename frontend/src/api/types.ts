export type ProcessingStatus =
  | 'uploaded'
  | 'queued'
  | 'processing'
  | 'completed'
  | 'failed'
  | 'validation_failed';

export interface Organization {
  id: string;
  name: string;
  email: string;
  api_key: string;
  is_active: boolean;
  plan_tier: string;
  created_at: string;
}

export interface InvoiceUploadResponse {
  invoice_id: string;
  filename: string;
  status: ProcessingStatus;
  message: string;
  celery_task_id?: string;
}

export interface LineItem {
  id: string;
  line_number?: number;
  description?: string;
  product_code?: string;
  quantity?: number;
  unit_price?: number;
  line_total?: number;
}

export interface InvoiceDetail {
  id: string;
  tenant_id: string;
  filename: string;
  file_size?: number;
  file_type?: string;
  status: ProcessingStatus;
  invoice_number?: string;
  invoice_date?: string;
  due_date?: string;
  purchase_order_number?: string;
  currency?: string;
  subtotal?: number;
  tax_amount?: number;
  total_amount?: number;
  vendor_id?: string;
  vendor_name?: string;
  vendor_address?: string;
  vendor_tax_id?: string;
  customer_name?: string;
  customer_address?: string;
  ocr_confidence_avg?: number;
  is_valid: boolean;
  validation_errors: Record<string, unknown>[];
  validation_warnings: Record<string, unknown>[];
  fraud_score: number;
  line_items: LineItem[];
  created_at: string;
  updated_at: string;
  processed_at?: string;
}

// Helper function to check if invoice is duplicate
// This takes priority over status - if duplicate is detected, show "duplicate" not "validation_failed"
export function isDuplicateInvoice(invoice: InvoiceListItem | InvoiceDetail): boolean {
  // Always check validation_errors first - duplicates are marked there
  // Handle null, undefined, or empty array cases
  const errors = invoice.validation_errors;
  
  // If we have validation errors, check them first
  if (errors && Array.isArray(errors) && errors.length > 0) {
    // Ensure errors is an array
    const errorsArray = Array.isArray(errors) ? errors : [errors];
    
    // Check each validation error for duplicate indicators
    const hasDuplicateError = errorsArray.some((err: Record<string, unknown>) => {
    // Handle case where err might be a string directly
    if (typeof err === 'string') {
      const errStr = err.toLowerCase();
      return errStr.includes('duplicate') || 
             errStr.includes('already exists') ||
             errStr.includes('already processed') ||
             errStr.includes('existing invoice');
    }
    
    // Also check the stringified error object itself (in case structure is different)
    const errStringified = JSON.stringify(err).toLowerCase();
    if (errStringified.includes('duplicate') || 
        errStringified.includes('already exists') ||
        errStringified.includes('existing invoice')) {
      return true;
    }
    
    // Check multiple possible fields and formats
    const message = err.message || err.error || err.detail || err.msg || err.text || '';
    const field = err.field || err.field_name || '';
    
    // Convert to string and lowercase for comparison
    const messageStr = String(message).toLowerCase();
    const fieldStr = String(field).toLowerCase();
    
    // Primary check: message contains duplicate keywords (matches backend format: "Duplicate invoice number: ...")
    // Backend sends: "Duplicate invoice number: {number} (existing invoice: {id})"
    if (messageStr.includes('duplicate') || 
        messageStr.includes('already exists') ||
        messageStr.includes('already processed') ||
        messageStr.includes('duplicate invoice') ||
        messageStr.includes('existing invoice')) {
      return true;
    }
    
    // Secondary check: if field is invoice_number and status is validation_failed, 
    // check if the error message suggests it's a duplicate
    // This catches cases where the error message format might be slightly different
    if (fieldStr === 'invoice_number' && invoice.status === 'validation_failed') {
      // If there's a meaningful message (not empty, not generic validation errors), it's likely a duplicate
      // Be more lenient - if it's not a generic validation error, assume it's a duplicate
      const isGenericError = messageStr.includes('required') || 
                             messageStr.includes('invalid') ||
                             messageStr.includes('missing') ||
                             messageStr.includes('empty') ||
                             messageStr.includes('format') ||
                             messageStr.length === 0;
      
      if (!isGenericError) {
        return true;
      }
    }
    
    // Tertiary check: if status is validation_failed and there's ANY error with invoice_number field,
    // and the message contains numbers or IDs (suggesting it references another invoice), it's likely a duplicate
    if (fieldStr === 'invoice_number' && 
        invoice.status === 'validation_failed' && 
        messageStr.length > 10 && // Meaningful message
        (/\d/.test(messageStr) || messageStr.includes('existing') || messageStr.includes('id'))) {
      return true;
    }
    
      return false;
    });
    
    if (hasDuplicateError) {
      return true;
    }
  }
  
  // Fallback: If status is validation_failed, invoice_number exists, and there are validation errors,
  // but we couldn't detect duplicate keywords, check if the error is on invoice_number field
  // This handles edge cases where error format might be different
  if (invoice.status === 'validation_failed' && invoice.invoice_number && errors && Array.isArray(errors) && errors.length > 0) {
    // If there are errors but we didn't detect duplicate keywords, check if any error is related to invoice_number
    const errorsArray = Array.isArray(errors) ? errors : [errors];
    const hasInvoiceNumberError = errorsArray.some((err: Record<string, unknown>) => {
      if (typeof err === 'string') {
        return false; // Already checked above
      }
      const field = String(err.field || err.field_name || '').toLowerCase();
      return field === 'invoice_number';
    });
    
    // If there's an invoice_number field error and status is validation_failed,
    // it's very likely a duplicate (since invoice_number errors in validation_failed usually mean duplicate)
    if (hasInvoiceNumberError) {
      return true;
    }
  }
  
  return false;
}

// Helper function to format status text for display (replace underscores with spaces)
export function formatStatusText(status: string): string {
  return status.replace(/_/g, ' ');
}

// Helper function to get display status - prioritizes duplicate over validation_error
// Optionally accepts all invoices list for cross-checking duplicates
// Rules:
// - If everything is correct → return "completed"
// - If duplicated → return "duplicated"
// - For any other error → return "validation_error"
export function getInvoiceDisplayStatus(
  invoice: InvoiceListItem | InvoiceDetail,
  allInvoices?: (InvoiceListItem | InvoiceDetail)[]
): string {
  // Check for duplicate first using validation_errors
  let isDuplicate = isDuplicateInvoice(invoice);
  
  // Fallback: If status is validation_failed/validation_error and we have all invoices list,
  // check if another invoice with same invoice_number exists and is completed
  if (!isDuplicate && (invoice.status === 'validation_failed' || invoice.status === 'validation_error') && invoice.invoice_number && allInvoices) {
    const hasCompletedDuplicate = allInvoices.some((inv) => 
      inv.id !== invoice.id &&
      inv.invoice_number === invoice.invoice_number &&
      inv.status === 'completed'
    );
    if (hasCompletedDuplicate) {
      isDuplicate = true;
    }
  }
  
  // Rule 1: If duplicated → return "duplicated"
  if (isDuplicate) {
    return 'duplicated';
  }
  
  // Rule 2: If invoice has validation errors or warnings, show as "validation_error"
  // Check for validation errors (handle null, undefined, or empty array)
  const validationErrors = invoice.validation_errors;
  if (validationErrors && Array.isArray(validationErrors) && validationErrors.length > 0) {
    return 'validation_error';
  }
  
  // Check for validation warnings (even if status is "completed")
  // This is critical - warnings should override "completed" status
  // Handle all cases: null, undefined, missing field, empty array, or non-empty array
  const validationWarnings = invoice.validation_warnings;
  if (validationWarnings != null) { // Checks for both null and undefined
    const warningsArray = Array.isArray(validationWarnings) ? validationWarnings : [];
    if (warningsArray.length > 0) {
      return 'validation_error';
    }
  }
  
  // Rule 3: If status indicates an error (failed, validation_failed), return "validation_error"
  if (invoice.status === 'failed' || invoice.status === 'validation_failed') {
    return 'validation_error';
  }
  
  // Rule 4: If everything is correct → return "completed" (or original status if it's a valid non-error status)
  if (invoice.status === 'completed') {
    return 'completed';
  }
  
  // For other statuses (uploaded, queued, processing), return as-is
  return invoice.status;
}

export interface InvoiceListItem {
  id: string;
  filename: string;
  status: ProcessingStatus;
  invoice_number?: string;
  invoice_date?: string;
  vendor_name?: string;
  total_amount?: number;
  currency?: string;
  created_at: string;
  processed_at?: string;
  validation_errors?: Record<string, unknown>[];
  validation_warnings?: Record<string, unknown>[];
  fraud_score?: number;
  ocr_confidence_avg?: number;
}

export interface InvoiceListResponse {
  invoices: InvoiceListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface ProcessingLog {
  id: string;
  status: ProcessingStatus;
  message: string;
  created_at: string;
  processing_time_ms?: number;
}

export interface Vendor {
  id: string;
  name: string;
  tax_id?: string;
  email?: string;
  phone?: string;
  address_line1?: string;
  city?: string;
  country?: string;
  is_verified: boolean;
  is_whitelisted: boolean;
  is_blacklisted: boolean;
  risk_level: string;
  total_invoices: number;
  total_amount: number;
  average_invoice_amount: number;
  created_at: string;
}

export interface Webhook {
  id: string;
  url: string;
  event_type: string;
  is_active: boolean;
  created_at: string;
  last_triggered_at?: string;
}

export interface WebhookCreate {
  url: string;
  event_type: 'invoice.completed' | 'invoice.failed' | 'invoice.validation_failed';
  secret?: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  timestamp: string;
}
