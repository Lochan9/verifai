import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { InvoiceDetail } from '../api/types';
import { isDuplicateInvoice, getInvoiceDisplayStatus, formatStatusText } from '../api/types';
import {
  FaTimes,
  FaFileInvoice,
  FaCheckCircle,
  FaExclamationTriangle,
  FaSpinner,
  FaExternalLinkAlt,
} from 'react-icons/fa';
import '../styles/professional-design.css';
import '../styles/luxury-dashboard.css';

interface InvoiceModalProps {
  invoiceId: string;
  isOpen: boolean;
  onClose: () => void;
  onViewFull?: () => void;
}

function formatDate(s: string | undefined) {
  if (!s) return '—';
  try {
    return new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return '—';
  }
}

function formatAmount(n: number | undefined, c?: string) {
  if (n == null) return '—';
  let currency = (c || 'USD').trim().toUpperCase();
  const symbolMap: Record<string, string> = {
    '$': 'USD',
    '€': 'EUR',
    '£': 'GBP',
    '¥': 'JPY',
    '₹': 'INR',
  };
  if (symbolMap[currency]) {
    currency = symbolMap[currency];
  }
  if (!/^[A-Z]{3}$/.test(currency)) {
    currency = 'USD';
  }
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(n);
  } catch (e) {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD' }).format(n);
  }
}

export function InvoiceModal({ invoiceId, isOpen, onClose, onViewFull }: InvoiceModalProps) {
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen || !invoiceId) return;

    let ok = true;
    setLoading(true);
    setError('');
    
    api.invoices
      .get(invoiceId)
      .then((inv) => {
        if (ok) setInvoice(inv);
      })
      .catch((e) => {
        if (ok) setError(e instanceof Error ? e.message : 'Failed to load invoice');
      })
      .finally(() => {
        if (ok) setLoading(false);
      });

    return () => {
      ok = false;
    };
  }, [invoiceId, isOpen]);

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    if (isOpen) {
      document.addEventListener('keydown', handleEscape);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      document.removeEventListener('keydown', handleEscape);
      document.body.style.overflow = '';
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="invoice-modal-overlay"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0, 0, 0, 0.7)',
        backdropFilter: 'blur(4px)',
        zIndex: 1000,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 'var(--pro-space-lg)',
      }}
    >
      <div
        className="invoice-modal"
        style={{
          background: 'var(--pro-bg-secondary)',
          border: '1px solid var(--pro-border)',
          borderRadius: 'var(--pro-radius-lg)',
          maxWidth: '800px',
          width: '100%',
          maxHeight: '90vh',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          boxShadow: 'var(--pro-shadow-xl)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          style={{
            padding: 'var(--pro-space-xl)',
            borderBottom: '1px solid var(--pro-border)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 'var(--pro-space-md)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-md)', flex: 1, minWidth: 0 }}>
            <div
              style={{
                width: '40px',
                height: '40px',
                borderRadius: '50%',
                background: 'var(--pro-accent-muted)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--pro-accent-primary)',
                flexShrink: 0,
              }}
            >
              <FaFileInvoice />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <h2
                style={{
                  margin: 0,
                  fontSize: 'var(--pro-text-xl)',
                  fontWeight: 600,
                  color: 'var(--pro-text-primary)',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {invoice?.invoice_number || invoice?.filename || `Invoice #${invoiceId.slice(0, 8)}`}
              </h2>
              {invoice && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-sm)', marginTop: '4px' }}>
                  {(() => {
                    const displayStatus = getInvoiceDisplayStatus(invoice);
                    if (displayStatus === 'duplicated') {
                      return (
                        <span className="luxury-badge duplicated">duplicated</span>
                      );
                    }
                    return (
                      <span
                        className={`luxury-badge ${
                          displayStatus === 'completed'
                            ? 'success'
                            : displayStatus === 'validation_error'
                              ? 'error'
                              : displayStatus === 'processing'
                                ? 'info'
                                : 'warning'
                        }`}
                      >
                        {displayStatus === 'processing' && <FaSpinner style={{ animation: 'spin 1s linear infinite', marginRight: '4px' }} />}
                        {displayStatus === 'completed' && <FaCheckCircle style={{ marginRight: '4px', fontSize: '10px' }} />}
                        {displayStatus === 'validation_error' && <FaExclamationTriangle style={{ marginRight: '4px', fontSize: '10px' }} />}
                        {formatStatusText(displayStatus)}
                      </span>
                    );
                  })()}
                </div>
              )}
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-sm)' }}>
            {onViewFull && (
              <button
                onClick={onViewFull}
                style={{
                  padding: '8px 12px',
                  background: 'transparent',
                  border: '1px solid var(--pro-border)',
                  borderRadius: 'var(--pro-radius-sm)',
                  color: 'var(--pro-text-primary)',
                  fontSize: 'var(--pro-text-sm)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  transition: 'all 0.2s',
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.borderColor = 'var(--pro-accent-primary)';
                  e.currentTarget.style.color = 'var(--pro-accent-primary)';
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.borderColor = 'var(--pro-border)';
                  e.currentTarget.style.color = 'var(--pro-text-primary)';
                }}
              >
                <FaExternalLinkAlt style={{ fontSize: '12px' }} />
                View Full
              </button>
            )}
            <button
              onClick={onClose}
              style={{
                width: '32px',
                height: '32px',
                borderRadius: '50%',
                background: 'transparent',
                border: 'none',
                color: 'var(--pro-text-secondary)',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transition: 'all 0.2s',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = 'var(--pro-bg-tertiary)';
                e.currentTarget.style.color = 'var(--pro-text-primary)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'transparent';
                e.currentTarget.style.color = 'var(--pro-text-secondary)';
              }}
            >
              <FaTimes />
            </button>
          </div>
        </div>

        {/* Content */}
        <div
          style={{
            padding: 'var(--pro-space-xl)',
            overflowY: 'auto',
            flex: 1,
          }}
        >
          {loading ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 'var(--pro-space-3xl)' }}>
              <FaSpinner style={{ animation: 'spin 1s linear infinite', fontSize: '24px', color: 'var(--pro-accent-primary)' }} />
            </div>
          ) : error ? (
            <div style={{ padding: 'var(--pro-space-xl)', textAlign: 'center' }}>
              <FaExclamationTriangle style={{ fontSize: '32px', color: 'var(--pro-error)', marginBottom: 'var(--pro-space-md)' }} />
              <p style={{ color: 'var(--pro-error)', margin: 0 }}>{error}</p>
            </div>
          ) : invoice ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
              {/* Key Details */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 'var(--pro-space-lg)' }}>
                <div>
                  <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Vendor
                  </div>
                  <div style={{ fontSize: 'var(--pro-text-base)', fontWeight: 600, color: 'var(--pro-text-primary)' }}>
                    {invoice.vendor_name || '—'}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Invoice Date
                  </div>
                  <div style={{ fontSize: 'var(--pro-text-base)', color: 'var(--pro-text-primary)' }}>
                    {formatDate(invoice.invoice_date)}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Due Date
                  </div>
                  <div style={{ fontSize: 'var(--pro-text-base)', color: 'var(--pro-text-primary)' }}>
                    {formatDate(invoice.due_date)}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Total Amount
                  </div>
                  <div style={{ fontSize: 'var(--pro-text-lg)', fontWeight: 700, color: 'var(--pro-text-primary)', fontFamily: 'var(--pro-font-mono)' }}>
                    {formatAmount(invoice.total_amount, invoice.currency)}
                  </div>
                </div>
              </div>

              {/* Financial Breakdown */}
              {(invoice.subtotal || invoice.tax_amount) && (
                <div style={{ borderTop: '1px solid var(--pro-border)', paddingTop: 'var(--pro-space-lg)' }}>
                  <div style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 600, color: 'var(--pro-text-secondary)', marginBottom: 'var(--pro-space-md)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Financial Breakdown
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 'var(--pro-space-md)' }}>
                    {invoice.subtotal != null && (
                      <div>
                        <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>Subtotal</div>
                        <div style={{ fontSize: 'var(--pro-text-base)', fontFamily: 'var(--pro-font-mono)', color: 'var(--pro-text-primary)' }}>
                          {formatAmount(invoice.subtotal, invoice.currency)}
                        </div>
                      </div>
                    )}
                    {invoice.tax_amount != null && (
                      <div>
                        <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>Tax</div>
                        <div style={{ fontSize: 'var(--pro-text-base)', fontFamily: 'var(--pro-font-mono)', color: 'var(--pro-text-primary)' }}>
                          {formatAmount(invoice.tax_amount, invoice.currency)}
                        </div>
                      </div>
                    )}
                    {invoice.total_amount != null && (
                      <div>
                        <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>Total</div>
                        <div style={{ fontSize: 'var(--pro-text-lg)', fontWeight: 700, fontFamily: 'var(--pro-font-mono)', color: 'var(--pro-text-primary)' }}>
                          {formatAmount(invoice.total_amount, invoice.currency)}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Validation Errors/Warnings */}
              {invoice.validation_errors && invoice.validation_errors.length > 0 && (
                <div style={{ borderTop: '1px solid var(--pro-border)', paddingTop: 'var(--pro-space-lg)' }}>
                  <div style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 600, color: 'var(--pro-error)', marginBottom: 'var(--pro-space-sm)' }}>
                    Validation Errors
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 'var(--pro-space-lg)', color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)' }}>
                    {invoice.validation_errors.map((e: Record<string, unknown>, i: number) => (
                      <li key={i}>{String(e.message ?? e)}</li>
                    ))}
                  </ul>
                </div>
              )}

              {invoice.validation_warnings && invoice.validation_warnings.length > 0 && (
                <div style={{ borderTop: '1px solid var(--pro-border)', paddingTop: 'var(--pro-space-lg)' }}>
                  <div style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 600, color: 'var(--pro-warning)', marginBottom: 'var(--pro-space-sm)' }}>
                    Validation Warnings
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 'var(--pro-space-lg)', color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)' }}>
                    {invoice.validation_warnings.map((w: Record<string, unknown>, i: number) => (
                      <li key={i}>{String(w.message ?? w)}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Additional Info */}
              <div style={{ borderTop: '1px solid var(--pro-border)', paddingTop: 'var(--pro-space-lg)' }}>
                <div style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 600, color: 'var(--pro-text-secondary)', marginBottom: 'var(--pro-space-md)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                  Additional Information
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 'var(--pro-space-md)' }}>
                  {invoice.purchase_order_number && (
                    <div>
                      <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>PO Number</div>
                      <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-primary)' }}>{invoice.purchase_order_number}</div>
                    </div>
                  )}
                  {invoice.ocr_confidence_avg != null && (
                    <div>
                      <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>OCR Confidence</div>
                      <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-primary)' }}>
                        {(invoice.ocr_confidence_avg * 100).toFixed(1)}%
                      </div>
                    </div>
                  )}
                  {invoice.fraud_score > 0 && (
                    <div>
                      <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>Fraud Score</div>
                      <div style={{ fontSize: 'var(--pro-text-sm)', color: invoice.fraud_score > 70 ? 'var(--pro-error)' : invoice.fraud_score > 50 ? 'var(--pro-warning)' : 'var(--pro-text-primary)' }}>
                        {invoice.fraud_score.toFixed(1)}
                      </div>
                    </div>
                  )}
                  <div>
                    <div style={{ fontSize: 'var(--pro-text-xs)', color: 'var(--pro-text-tertiary)', marginBottom: '4px' }}>Created</div>
                    <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-primary)' }}>{formatDate(invoice.created_at)}</div>
                  </div>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}

// Ensure default export for compatibility
export default InvoiceModal;
