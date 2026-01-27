import { useEffect, useState, useRef, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import type { InvoiceListResponse, InvoiceListItem } from '../api/types';
import { isDuplicateInvoice, getInvoiceDisplayStatus, formatStatusText } from '../api/types';
import { useToast } from '../context/ToastContext';
import { FaCloudUploadAlt, FaFileImage, FaFilePdf, FaSyncAlt, FaInbox, FaEye } from 'react-icons/fa';
import '../styles/professional-design.css';

function formatDate(s: string) {
  try {
    return new Date(s).toLocaleDateString(undefined, { dateStyle: 'short' });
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

export function Invoices() {
  const [data, setData] = useState<InvoiceListResponse | null>(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [dragover, setDragover] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const { success, error: toastError } = useToast();

  const refetch = useCallback(() => {
    return api.invoices.list({ page, page_size: 20, status: statusFilter || undefined })
      .then((res) => {
        setData(res as InvoiceListResponse);
        setError(''); // Clear error on success
        return res;
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 429) {
          // Rate limit - try to use cached data
          const cached = sessionStorage.getItem('verifai_invoices');
          if (cached) {
            try {
              const parsed = JSON.parse(cached);
              setData({ invoices: parsed, total: parsed.length, page: 1, page_size: 20 });
              setError('Rate limit exceeded. Showing cached data.');
            } catch {
              setError('Rate limit exceeded. Please wait a moment and refresh.');
            }
          } else {
            setError('Rate limit exceeded. Please wait a moment and refresh.');
          }
        } else {
          setError(e instanceof Error ? e.message : 'Failed to load');
        }
        throw e;
      });
  }, [page, statusFilter]);

  useEffect(() => {
    let ok = true;
    setLoading(true);
    setError('');
    refetch()
      .then((res) => {
        // Cache invoices for rate limit fallback
        if (res && res.invoices && res.invoices.length > 0) {
          try {
            sessionStorage.setItem('verifai_invoices', JSON.stringify(res.invoices));
          } catch {
            // Ignore storage errors
          }
        }
      })
      .finally(() => {
        if (ok) setLoading(false);
      });
    return () => { ok = false; };
  }, [refetch]);

  useEffect(() => {
    if (!data) return;
    const hasActive = data.invoices.some(
      (inv) => inv.status === 'queued' || inv.status === 'processing'
    );
    if (!hasActive) return;
    // Increased polling interval to 15 seconds to reduce rate limit issues
    const interval = setInterval(() => refetch().catch(() => {}), 15000);
    return () => clearInterval(interval);
  }, [data, refetch]);

  const onUpload = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await api.invoices.upload(file);
      success(`Uploaded ${file.name}`);
      await refetch();
    } catch (err) {
      toastError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    onUpload(e.target.files);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragover(false);
    if (!uploading) onUpload(e.dataTransfer.files);
  };

  const filteredInvoices = data?.invoices.filter((inv) => {
    if (!searchQuery) return true;
    const q = searchQuery.toLowerCase();
    return (
      inv.filename?.toLowerCase().includes(q) ||
      inv.invoice_number?.toLowerCase().includes(q) ||
      inv.vendor_name?.toLowerCase().includes(q)
    );
  }) ?? [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-lg)' }}>
        <div>
          <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, color: 'var(--pro-text-primary)', margin: '0 0 var(--pro-space-sm)' }}>
            Upload Invoice
          </h1>
          <p style={{ color: 'var(--pro-text-tertiary)', fontSize: 'var(--pro-text-sm)', margin: 0 }}>
            Process with AI-powered OCR · PDF, JPG, PNG
          </p>
        </div>

        <div
          className={`pro-upload-zone ${dragover ? 'dragover' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragover(true); }}
          onDragLeave={() => setDragover(false)}
          onDrop={handleDrop}
          onClick={() => !uploading && fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg"
            onChange={handleInputChange}
            disabled={uploading}
            style={{ display: 'none' }}
          />
          <div className="pro-upload-icon">
            <FaCloudUploadAlt />
          </div>
          <div className="pro-upload-text">Drop Invoice Here</div>
          <div className="pro-upload-subtext">
            {uploading ? 'Processing…' : 'Enterprise-grade OCR · 95%+ accuracy'}
          </div>
          <div className="pro-format-badges">
            <span className="pro-format-badge"><FaFileImage /> JPG / PNG</span>
            <span className="pro-format-badge"><FaFilePdf /> PDF</span>
          </div>
          <button
            className="pro-btn pro-btn-primary"
            disabled={uploading}
            style={{ marginTop: 'var(--pro-space-lg)' }}
            onClick={(e) => { e.stopPropagation(); fileInputRef.current?.click(); }}
          >
            {uploading ? 'Uploading...' : 'Upload · Select File'}
          </button>
        </div>

        <div style={{ display: 'flex', gap: 'var(--pro-space-sm)', flexWrap: 'wrap' }}>
          <input
            type="text"
            placeholder="Search invoices…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pro-search"
            style={{ maxWidth: 300 }}
          />
          <select
            className="pro-search"
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            style={{ width: 'auto', minWidth: 160 }}
          >
            <option value="">All statuses</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
            <option value="validation_failed">Validation Failed</option>
          </select>
        </div>

        {error && (
          <div className="pro-card" style={{ 
            background: 'var(--pro-error-muted)', 
            borderColor: 'var(--pro-error)',
            borderWidth: '2px'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-md)' }}>
              <div style={{ fontSize: '24px' }}>⚠️</div>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 'var(--pro-text-base)', fontWeight: 600, color: 'var(--pro-error)', marginBottom: 'var(--pro-space-xs)' }}>
                  Error loading invoices
                </div>
                <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)' }}>
                  {error}
                </div>
              </div>
              <button className="pro-btn pro-btn-secondary" onClick={() => refetch()}>
                <FaSyncAlt /> Retry
              </button>
            </div>
          </div>
        )}

        <div className="pro-card" style={{ padding: 0 }}>
          <div className="pro-card-header" style={{ padding: 'var(--pro-space-lg)', borderBottom: '1px solid var(--pro-border)' }}>
            <h2 className="pro-card-title" style={{ margin: 0 }}>All Invoices</h2>
            <button
              type="button"
              className="pro-btn pro-btn-secondary"
              onClick={() => refetch()}
              aria-label="Refresh"
            >
              <FaSyncAlt /> Refresh
            </button>
          </div>
          <div style={{ padding: 'var(--pro-space-lg)' }}>
            {loading ? (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 'var(--pro-space-3xl)' }}>
                <span className="spinner" style={{ width: 28, height: 28, borderWidth: 2 }} />
              </div>
            ) : !data || data.invoices.length === 0 ? (
              <div style={{ padding: 'var(--pro-space-3xl)', textAlign: 'center' }}>
                <div style={{ fontSize: '48px', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-md)', opacity: 0.5 }}>
                  <FaInbox />
                </div>
                <h3 style={{ fontSize: 'var(--pro-text-lg)', fontWeight: 600, color: 'var(--pro-text-primary)', marginBottom: 'var(--pro-space-sm)' }}>
                  No invoices yet
                </h3>
                <p style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)', maxWidth: '400px', margin: '0 auto' }}>
                  Upload your first invoice using the upload zone above to get started with VerifAI.
                </p>
              </div>
            ) : (
              <>
                <div className="pro-table-container">
                  <table className="pro-table">
                    <thead>
                      <tr>
                        <th>File / #</th>
                        <th>Vendor</th>
                        <th style={{ textAlign: 'right' }}>Date</th>
                        <th style={{ textAlign: 'right' }}>Amount</th>
                        <th>Status</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredInvoices.length === 0 ? (
                        <tr>
                          <td colSpan={6} style={{ padding: 'var(--pro-space-xl)', textAlign: 'center', color: 'var(--pro-text-tertiary)' }}>
                            {searchQuery ? 'No invoices match your search' : 'No invoices found'}
                          </td>
                        </tr>
                      ) : (
                        filteredInvoices.map((inv) => (
                          <tr key={inv.id} onClick={() => navigate(`/invoices/${inv.id}`)} style={{ cursor: 'pointer' }}>
                            <td>
                              <Link
                                to={`/invoices/${inv.id}`}
                                style={{ color: 'inherit', textDecoration: 'none' }}
                                onClick={(e) => e.stopPropagation()}
                              >
                                <span style={{ display: 'block', maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 500 }}>
                                  {inv.filename || inv.invoice_number || '—'}
                                </span>
                              </Link>
                            </td>
                            <td style={{ color: 'var(--pro-text-secondary)' }}>
                              <span style={{ display: 'block', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                {inv.vendor_name || '—'}
                              </span>
                            </td>
                            <td style={{ color: 'var(--pro-text-secondary)', textAlign: 'right' }}>
                              {formatDate(inv.invoice_date || inv.created_at)}
                            </td>
                            <td style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600, textAlign: 'right' }}>
                              {formatAmount(inv.total_amount, inv.currency)}
                            </td>
                            <td>
                              {(() => {
                                const displayStatus = getInvoiceDisplayStatus(inv, data?.invoices);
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
                            </td>
                            <td>
                              <Link
                                to={`/invoices/${inv.id}`}
                                style={{ color: 'var(--pro-accent-primary)', textDecoration: 'none', fontWeight: 600 }}
                                onClick={(e) => e.stopPropagation()}
                              >
                                <FaEye />
                              </Link>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
                {data && data.total > data.page_size && (
                  <div
                    style={{ 
                      display: 'flex', 
                      alignItems: 'center', 
                      justifyContent: 'space-between',
                      padding: 'var(--pro-space-md) var(--pro-space-lg)', 
                      borderTop: '1px solid var(--pro-border)' 
                    }}
                  >
                    <span style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)' }}>
                      {data.total} total · page {data.page}
                    </span>
                    <div style={{ display: 'flex', gap: 'var(--pro-space-sm)' }}>
                      <button
                        className="pro-btn pro-btn-secondary"
                        disabled={page <= 1}
                        onClick={() => setPage((p) => p - 1)}
                      >
                        Previous
                      </button>
                      <button
                        className="pro-btn pro-btn-secondary"
                        disabled={page * data.page_size >= data.total}
                        onClick={() => setPage((p) => p + 1)}
                      >
                        Next
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
    </div>
  );
}
