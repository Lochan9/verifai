import { useEffect, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import type { InvoiceDetail as InvDetail, ProcessingLog, InvoiceListItem } from '../api/types';
import { isDuplicateInvoice, getInvoiceDisplayStatus, formatStatusText } from '../api/types';
import { useToast } from '../context/ToastContext';
import '../styles/professional-design.css';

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
  // Normalize currency code - handle symbols and invalid codes
  let currency = (c || 'USD').trim().toUpperCase();
  // Map common currency symbols to ISO codes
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
  // Validate currency code (must be 3 uppercase letters)
  if (!/^[A-Z]{3}$/.test(currency)) {
    currency = 'USD'; // Default to USD for invalid codes
  }
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(n);
  } catch (e) {
    // Fallback if currency is still invalid
    return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD' }).format(n);
  }
}

export function InvoiceDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [invoice, setInvoice] = useState<InvDetail | null>(null);
  const [logs, setLogs] = useState<ProcessingLog[]>([]);
  const [allInvoices, setAllInvoices] = useState<InvoiceListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');
  const { success, error: toastError } = useToast();

  useEffect(() => {
    if (!id) return;
    let ok = true;
    setLoading(true);
    setError('');
    
    // Load invoice detail and logs
    Promise.all([api.invoices.get(id), api.invoices.logs(id)])
      .then(([inv, logList]) => {
        if (ok) {
          setInvoice(inv);
          setLogs(logList as ProcessingLog[]);
        }
      })
      .catch((e) => {
        if (ok) {
          if (e instanceof ApiError && e.status === 429) {
            setError('Rate limit exceeded. Please wait a moment and refresh.');
          } else {
            setError(e instanceof Error ? e.message : 'Failed to load');
          }
        }
      });
    
    // Load all invoices for duplicate detection (with error handling)
    api.invoices.list({ page_size: 100 })
      .then((res) => {
        if (ok && res.invoices) {
          setAllInvoices(res.invoices as InvoiceListItem[]);
        }
      })
      .catch((e) => {
        // Silently fail - duplicate detection will still work with validation_errors
        if (e instanceof ApiError && e.status === 429) {
          // Try cached invoices
          const cached = sessionStorage.getItem('verifai_invoices');
          if (cached) {
            try {
              const parsed = JSON.parse(cached);
              setAllInvoices(parsed);
            } catch {
              // Ignore cache parse errors
            }
          }
        }
      })
      .finally(() => {
        if (ok) setLoading(false);
      });
    
    return () => { ok = false; };
  }, [id]);

  const onDelete = async () => {
    if (!id || !confirm('Delete this invoice? This cannot be undone.')) return;
    setDeleting(true);
    try {
      await api.invoices.delete(id);
      success('Invoice deleted');
      navigate('/invoices');
    } catch (e) {
      toastError(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setDeleting(false);
    }
  };

  if (loading || !id) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 280 }}>
        <span className="spinner" style={{ width: 32, height: 32, borderWidth: 3 }} />
      </div>
    );
  }

  if (error || !invoice) {
    return (
      <div className="pro-card">
        <p style={{ color: 'var(--pro-error)' }}>{error || 'Invoice not found'}</p>
        <Link to="/invoices" style={{ color: 'var(--pro-accent-primary)', marginTop: 'var(--pro-space-md)', display: 'inline-block', fontSize: 'var(--pro-text-sm)' }}>
          ← Back to invoices
        </Link>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 'var(--pro-space-md)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-lg)', flexWrap: 'wrap' }}>
            <Link to="/invoices" style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)', textDecoration: 'none' }}>
              ← Invoices
            </Link>
            <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, margin: 0, color: 'var(--pro-text-primary)' }}>
              {invoice.invoice_number || invoice.filename || invoice.id}
            </h1>
            {(() => {
              const displayStatus = getInvoiceDisplayStatus(invoice, allInvoices);
              if (displayStatus === 'duplicated') {
                return (
                  <span className="pro-badge duplicated">
                    duplicated
                  </span>
                );
              }
              return (
                <span className={`pro-badge ${
                  displayStatus === 'completed' ? 'success' :
                  displayStatus === 'validation_error' ? 'error' :
                  displayStatus === 'processing' ? 'info' : 'warning'
                }`}>
                  {formatStatusText(displayStatus)}
                </span>
              );
            })()}
          </div>
          <button className="pro-btn pro-btn-secondary" onClick={onDelete} disabled={deleting} style={{ color: 'var(--pro-error)', borderColor: 'var(--pro-error)' }}>
            {deleting ? 'Deleting...' : 'Delete'}
          </button>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(400px, 1fr))', gap: 'var(--pro-space-lg)' }}>
          <div className="pro-card">
            <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-lg)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
              Details
            </h2>
            <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: 'var(--pro-space-sm) var(--pro-space-lg)', margin: 0, fontSize: 'var(--pro-text-sm)' }}>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>File</dt>
              <dd style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{invoice.filename}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Vendor</dt>
              <dd>{invoice.vendor_name || '—'}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Invoice date</dt>
              <dd>{formatDate(invoice.invoice_date)}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Due date</dt>
              <dd>{formatDate(invoice.due_date)}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>PO number</dt>
              <dd>{invoice.purchase_order_number || '—'}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Subtotal</dt>
              <dd style={{ fontFamily: 'var(--pro-font-mono)' }}>{formatAmount(invoice.subtotal, invoice.currency)}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Tax</dt>
              <dd style={{ fontFamily: 'var(--pro-font-mono)' }}>{formatAmount(invoice.tax_amount, invoice.currency)}</dd>
              <dt style={{ color: 'var(--pro-text-tertiary)' }}>Total</dt>
              <dd style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600 }}>{formatAmount(invoice.total_amount, invoice.currency)}</dd>
              {invoice.ocr_confidence_avg != null && (
                <>
                  <dt style={{ color: 'var(--pro-text-tertiary)' }}>OCR confidence</dt>
                  <dd>{(invoice.ocr_confidence_avg * 100).toFixed(1)}%</dd>
                </>
              )}
              {invoice.fraud_score > 0 && (
                <>
                  <dt style={{ color: 'var(--pro-text-tertiary)' }}>Fraud score</dt>
                  <dd>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-sm)' }}>
                      <span>{invoice.fraud_score.toFixed(1)}</span>
                      <div
                        style={{
                          flex: 1,
                          height: 8,
                          background: 'var(--pro-bg-tertiary)',
                          borderRadius: 'var(--pro-radius-sm)',
                          overflow: 'hidden',
                          maxWidth: 120,
                        }}
                      >
                        <div
                          style={{
                            width: `${invoice.fraud_score}%`,
                            height: '100%',
                            background:
                              invoice.fraud_score > 70
                                ? 'var(--pro-error)'
                                : invoice.fraud_score > 50
                                  ? 'var(--pro-warning)'
                                  : 'var(--pro-accent-primary)',
                          }}
                        />
                      </div>
                      {invoice.fraud_score > 70 && (
                        <span className="pro-badge error">High risk</span>
                      )}
                      {invoice.fraud_score > 50 && invoice.fraud_score <= 70 && (
                        <span className="pro-badge warning">Medium risk</span>
                      )}
                    </div>
                  </dd>
                </>
              )}
            </dl>
            {invoice.validation_errors && invoice.validation_errors.length > 0 && (
              <div style={{ marginTop: 'var(--pro-space-lg)', paddingTop: 'var(--pro-space-lg)', borderTop: '1px solid var(--pro-border)' }}>
                <h3 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-sm)', fontWeight: 600 }}>
                  Validation errors
                </h3>
                <ul style={{ margin: 0, paddingLeft: 'var(--pro-space-lg)', color: 'var(--pro-error)', fontSize: 'var(--pro-text-sm)' }}>
                  {invoice.validation_errors.map((e: Record<string, unknown>, i: number) => (
                    <li key={i}>{String(e.message ?? e)}</li>
                  ))}
                </ul>
              </div>
            )}
            {invoice.validation_warnings && invoice.validation_warnings.length > 0 && (
              <div style={{ marginTop: 'var(--pro-space-lg)', paddingTop: 'var(--pro-space-lg)', borderTop: '1px solid var(--pro-border)' }}>
                <h3 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-sm)', fontWeight: 600 }}>
                  Validation warnings
                </h3>
                <ul style={{ margin: 0, paddingLeft: 'var(--pro-space-lg)', color: 'var(--pro-warning)', fontSize: 'var(--pro-text-sm)' }}>
                  {invoice.validation_warnings.map((w: Record<string, unknown>, i: number) => (
                    <li key={i}>{String(w.message ?? w)}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="pro-card">
            <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-lg)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
              Processing logs
            </h2>
            {logs.length === 0 ? (
              <p style={{ color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)' }}>No logs.</p>
            ) : (
              <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                {logs.map((log) => (
                  <li
                    key={log.id}
                    style={{
                      padding: 'var(--pro-space-sm) 0',
                      borderBottom: '1px solid var(--pro-border-light)',
                      fontSize: 'var(--pro-text-sm)',
                    }}
                  >
                    <span style={{ color: 'var(--pro-text-tertiary)' }}>{formatDate(log.created_at)}</span>
                    {' · '}
                    <span className={`pro-badge ${
                      log.status === 'completed' ? 'success' :
                      log.status === 'failed' || log.status === 'validation_failed' ? 'error' :
                      log.status === 'processing' ? 'info' : 'warning'
                    }`}>
                      {formatStatusText(log.status)}
                    </span>
                    {' · '}
                    {log.message}
                    {log.processing_time_ms != null && (
                      <span style={{ color: 'var(--pro-text-tertiary)' }}> ({log.processing_time_ms}ms)</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {invoice.line_items && invoice.line_items.length > 0 && (
          <div className="pro-card" style={{ padding: 0 }}>
            <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', padding: 'var(--pro-space-lg) var(--pro-space-lg) 0', marginBottom: 'var(--pro-space-sm)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
              Line items
            </h2>
            <div style={{ overflowX: 'auto' }}>
              <div className="pro-table-container">
                <table className="pro-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Description</th>
                      <th>Qty</th>
                      <th>Unit price</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoice.line_items.map((li) => (
                      <tr key={li.id}>
                        <td>{li.line_number ?? '—'}</td>
                        <td>{li.description ?? '—'}</td>
                        <td>{li.quantity ?? '—'}</td>
                        <td style={{ fontFamily: 'var(--pro-font-mono)' }}>
                          {formatAmount(li.unit_price, invoice.currency)}
                        </td>
                        <td style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600 }}>
                          {formatAmount(li.line_total, invoice.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
    </div>
  );
}
