import { useEffect, useState, useMemo } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import type { InvoiceListItem } from '../api/types';
import { isDuplicateInvoice, getInvoiceDisplayStatus, formatStatusText } from '../api/types';
import { useApiKey } from '../hooks/useApiKey';
import { CountUp } from '../components/CountUp';
import { CircularGauge } from '../components/CircularGauge';
import { InvoiceModal } from '../components/InvoiceModal';
import { Feed } from '../components/Feed';
import {
  FaFileInvoice,
  FaCheckCircle,
  FaDollarSign,
  FaArrowUp,
  FaEye,
  FaUsers,
  FaLink,
  FaExclamationTriangle,
  FaSpinner,
  FaTrophy,
  FaHourglassHalf,
} from 'react-icons/fa';
import '../styles/professional-design.css';
import '../styles/luxury-dashboard.css';

interface Stats {
  total: number;
  completed: number;
  failed: number;
  totalAmount: number;
  avgAmount: number;
}

function formatCurrency(amount: number | undefined) {
  if (amount == null || isNaN(amount)) return '$0';
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(amount);
}

function formatDate(dateString: string) {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffMins < 60) {
    return `${diffMins}m ago`;
  } else if (diffHours < 24) {
    return `${diffHours}h ago`;
  } else if (diffDays === 1) {
    return 'Yesterday';
  } else if (diffDays < 7) {
    return `${diffDays}d ago`;
  }
  return date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: date.getFullYear() !== now.getFullYear() ? 'numeric' : undefined,
  });
}

export function Dashboard() {
  const { setApiKey } = useApiKey();
  const navigate = useNavigate();
  const [org, setOrg] = useState<{ name: string; email: string } | null>(null);
  const [invoices, setInvoices] = useState<InvoiceListItem[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<string | null>(null);

  useEffect(() => {
    const cachedOrg = sessionStorage.getItem('verifai_org');
    if (cachedOrg) {
      try {
        setOrg(JSON.parse(cachedOrg));
      } catch {
        // Invalid cache, ignore
      }
    }
    
    // Try to load cached invoices on mount as fallback
    const cachedInvoices = sessionStorage.getItem('verifai_invoices');
    if (cachedInvoices) {
      try {
        const parsed = JSON.parse(cachedInvoices);
        if (parsed.length > 0) {
          setInvoices(parsed);
          // Use display status for consistent counting (optimized - calculate once per invoice)
          const invoiceStatuses = new Map<string, string>();
          parsed.forEach((i: InvoiceListItem) => {
            invoiceStatuses.set(i.id, getInvoiceDisplayStatus(i, parsed));
          });
          
          const completed = parsed.filter((i: InvoiceListItem) => {
            return invoiceStatuses.get(i.id) === 'completed';
          }).length;
          const failed = parsed.filter((i: InvoiceListItem) => {
            const status = invoiceStatuses.get(i.id);
            return status === 'validation_error' || status === 'duplicated';
          }).length;
          const completedInvoices = parsed.filter((i: InvoiceListItem) => {
            return invoiceStatuses.get(i.id) === 'completed' && i.total_amount != null;
          });
          const totalAmount = completedInvoices.reduce((sum: number, i: InvoiceListItem) => sum + (i.total_amount || 0), 0);
          const avgAmount = completedInvoices.length > 0 ? totalAmount / completedInvoices.length : 0;
          setStats({
            total: completed || 0, // Total invoices = only completed invoices
            completed: completed || 0,
            failed: failed || 0,
            totalAmount: totalAmount || 0,
            avgAmount: avgAmount || 0,
          });
        } else {
          // Set empty stats so KPIs render with zeros
          setStats({
            total: 0,
            completed: 0,
            failed: 0,
            totalAmount: 0,
            avgAmount: 0,
          });
        }
      } catch {
        // Invalid cache - set empty stats so KPIs render
        setStats({
          total: 0,
          completed: 0,
          failed: 0,
          totalAmount: 0,
          avgAmount: 0,
        });
      }
    } else {
      // No cache - set empty stats so KPIs render
      setStats({
        total: 0,
        completed: 0,
        failed: 0,
        totalAmount: 0,
        avgAmount: 0,
      });
    }
  }, []);

  useEffect(() => {
    let ok = true;
    setLoading(true);
    setError('');
    (async () => {
      try {
        let orgRes, listRes;

        if (!org) {
          try {
            orgRes = await api.orgs.me();
            if (orgRes) {
              sessionStorage.setItem('verifai_org', JSON.stringify(orgRes));
              setOrg(orgRes);
            }
          } catch (e) {
            if (e instanceof ApiError) {
              if (e.status === 401) {
                setApiKey(null);
                navigate('/?auth=login&redirect=%2Fdashboard', { replace: true });
                return;
              }
              if (e.status === 429) {
                const cached = sessionStorage.getItem('verifai_org');
                if (cached) {
                  try {
                    orgRes = JSON.parse(cached);
                    setOrg(orgRes);
                  } catch {
                    // Invalid cache
                  }
                }
                if (!orgRes) {
                  setError('Rate limit exceeded. Please wait a moment and refresh.');
                  setLoading(false);
                  return;
                }
              } else {
                console.warn('Failed to load organization:', e);
              }
            }
          }
        }

        try {
          listRes = await api.invoices.list({ page_size: 100 });
        } catch (e) {
          console.warn('Failed to load invoices:', e);
          if (e instanceof ApiError && e.status === 429) {
            // Rate limit exceeded - try to use cached invoices if available
            const cachedInvoices = sessionStorage.getItem('verifai_invoices');
            if (cachedInvoices) {
              try {
                const parsed = JSON.parse(cachedInvoices);
                listRes = { invoices: parsed, total: parsed.length, page: 1, page_size: 100 };
                // Don't set error - just use cached data silently
              } catch {
                listRes = { invoices: [], total: 0, page: 1, page_size: 100 };
                setError('Rate limit exceeded. Please wait 60 seconds and refresh the page.');
              }
            } else {
              listRes = { invoices: [], total: 0, page: 1, page_size: 100 };
              setError('Rate limit exceeded. Please wait 60 seconds and refresh the page.');
            }
          } else {
            listRes = { invoices: [], total: 0, page: 1, page_size: 100 };
          }
        }

        if (!ok) return;

        const invList = (listRes.invoices as InvoiceListItem[]).slice();
        setInvoices(invList);
        // Cache invoices for use when rate limited
        if (invList.length > 0) {
          try {
            sessionStorage.setItem('verifai_invoices', JSON.stringify(invList));
          } catch {
            // Ignore storage errors
          }
        }
        // Use display status for consistent counting (optimized - calculate once per invoice)
        const invoiceStatuses = new Map<string, string>();
        invList.forEach((i) => {
          invoiceStatuses.set(i.id, getInvoiceDisplayStatus(i, invList));
        });
        
        const completed = invList.filter((i) => {
          return invoiceStatuses.get(i.id) === 'completed';
        }).length;
        const failed = invList.filter((i) => {
          const status = invoiceStatuses.get(i.id);
          return status === 'validation_error' || status === 'duplicated';
        }).length;
        const completedInvoices = invList.filter((i) => {
          return invoiceStatuses.get(i.id) === 'completed' && i.total_amount != null;
        });
        const totalAmount = completedInvoices.reduce((sum, i) => sum + (i.total_amount || 0), 0);
        const avgAmount =
          completedInvoices.length > 0 ? totalAmount / completedInvoices.length : 0;
        // Always set stats, even if empty, so KPIs render
        setStats({
          total: completed || 0, // Total invoices = only completed invoices
          completed: completed || 0,
          failed: failed || 0,
          totalAmount: totalAmount || 0,
          avgAmount: avgAmount || 0,
        });
      } catch (e) {
        if (!ok) return;
        if (e instanceof ApiError && e.status === 401) {
          setApiKey(null);
          navigate('/?auth=login&redirect=%2Fdashboard', { replace: true });
          return;
        }
        if (e instanceof ApiError && e.status === 429) {
          setError('Rate limit exceeded. Please wait a moment and refresh the page.');
        } else {
          setError(e instanceof Error ? e.message : 'Failed to load dashboard');
        }
      } finally {
        if (ok) setLoading(false);
      }
    })();
    return () => {
      ok = false;
    };
  }, [setApiKey, navigate, org]);

  const recentInvoices = useMemo(() => {
    // Sort by created_at (most recent first) and take top 8
    // Show all invoices regardless of status
    return [...invoices]
      .sort((a, b) => {
        const dateA = a.created_at ? new Date(a.created_at).getTime() : 0;
        const dateB = b.created_at ? new Date(b.created_at).getTime() : 0;
        return dateB - dateA; // Most recent first
      })
      .slice(0, 8);
  }, [invoices]);

  const successRate = useMemo(() => {
    if (!stats || !invoices.length) return 0;
    // Calculate success rate as: completed / (completed + failed + other final states)
    // Since total now represents completed count, we need to calculate from invoices
    const invoiceStatuses = new Map<string, string>();
    invoices.forEach((inv) => {
      invoiceStatuses.set(inv.id, getInvoiceDisplayStatus(inv, invoices));
    });
    const completedCount = invoices.filter((inv) => invoiceStatuses.get(inv.id) === 'completed').length;
    const failedCount = invoices.filter((inv) => {
      const status = invoiceStatuses.get(inv.id);
      return status === 'validation_error' || status === 'duplicated';
    }).length;
    const finalStatesTotal = completedCount + failedCount;
    if (finalStatesTotal === 0) return 0;
    return parseFloat(((completedCount / finalStatesTotal) * 100).toFixed(1));
  }, [stats, invoices]);

  // Calculate top vendor (this month)
  const topVendor = useMemo(() => {
    if (!invoices.length) return null;
    const now = new Date();
    const startOfMonth = new Date(now.getFullYear(), now.getMonth(), 1);
    
    const vendorMap = new Map<string, { name: string; count: number; total: number }>();
    
    invoices.forEach((inv) => {
      const displayStatus = getInvoiceDisplayStatus(inv, invoices);
      if (inv.vendor_name && displayStatus === 'completed') {
        const invDate = inv.created_at ? new Date(inv.created_at) : null;
        // Only count invoices from this month
        if (invDate && invDate >= startOfMonth) {
          const existing = vendorMap.get(inv.vendor_name) || { name: inv.vendor_name, count: 0, total: 0 };
          existing.count += 1;
          existing.total += inv.total_amount || 0;
          vendorMap.set(inv.vendor_name, existing);
        }
      }
    });

    let top: { name: string; count: number; total: number } | null = null;
    vendorMap.forEach((vendor) => {
      if (!top || vendor.total > top.total) {
        top = vendor;
      }
    });

    // If no vendors this month, fall back to all-time top vendor
    if (!top) {
      const allTimeMap = new Map<string, { name: string; count: number; total: number }>();
      invoices.forEach((inv) => {
        const displayStatus = getInvoiceDisplayStatus(inv, invoices);
        if (inv.vendor_name && displayStatus === 'completed') {
          const existing = allTimeMap.get(inv.vendor_name) || { name: inv.vendor_name, count: 0, total: 0 };
          existing.count += 1;
          existing.total += inv.total_amount || 0;
          allTimeMap.set(inv.vendor_name, existing);
        }
      });
      allTimeMap.forEach((vendor) => {
        if (!top || vendor.total > top.total) {
          top = vendor;
        }
      });
    }

    return top;
  }, [invoices]);

  // Calculate pending invoices
  const pendingInvoices = useMemo(() => {
    return invoices.filter((inv) => 
      inv.status === 'queued' || 
      inv.status === 'processing' || 
      inv.status === 'validation_failed'
    ).length;
  }, [invoices]);

  // Calculate average wait time (mock for now - would need created_at vs processed_at)
  const avgWaitTime = '2.3 hrs';

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: '60vh' }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 'var(--pro-space-md)' }}>
          <div className="skeleton" style={{ width: '48px', height: '48px', borderRadius: '50%' }} />
          <div className="skeleton" style={{ width: '200px', height: '20px' }} />
        </div>
      </div>
    );
  }

  if (error && !stats && invoices.length === 0) {
    const isRateLimit = error.includes('Rate limit exceeded');
    return (
      <div className="luxury-stat-card" style={{ maxWidth: '600px', margin: '48px auto', padding: 'var(--pro-space-xl)' }}>
        <div style={{ color: 'var(--pro-error)', fontSize: 'var(--pro-text-lg)', fontWeight: 600, marginBottom: 'var(--pro-space-md)', display: 'flex', alignItems: 'center', gap: 'var(--pro-space-sm)' }}>
          {isRateLimit ? '⏱️' : '⚠️'} {isRateLimit ? 'Rate Limit Exceeded' : 'Error Loading Dashboard'}
        </div>
        <div style={{ color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)', marginBottom: 'var(--pro-space-lg)', lineHeight: 1.6 }}>
          {error}
        </div>
        {isRateLimit && (
          <div style={{ display: 'flex', gap: 'var(--pro-space-md)', flexWrap: 'wrap' }}>
            <button 
              className="luxury-primary-action" 
              onClick={() => {
                setError('');
                setLoading(true);
                window.location.reload();
              }}
            >
              Refresh Page
            </button>
            <button 
              className="luxury-secondary-action" 
              onClick={() => {
                setError('');
                // Try to load cached invoices
                const cached = sessionStorage.getItem('verifai_invoices');
                if (cached) {
                  try {
                    const parsed = JSON.parse(cached);
                    setInvoices(parsed);
                    // Use display status for consistent counting (optimized - calculate once per invoice)
                    const invoiceStatuses = new Map<string, string>();
                    parsed.forEach((i: InvoiceListItem) => {
                      invoiceStatuses.set(i.id, getInvoiceDisplayStatus(i, parsed));
                    });
                    
                    const completedCount = parsed.filter((i: InvoiceListItem) => {
                      return invoiceStatuses.get(i.id) === 'completed';
                    }).length;
                    setStats({
                      total: completedCount, // Total invoices = only completed invoices
                      completed: completedCount,
                      failed: parsed.filter((i: InvoiceListItem) => {
                        const status = invoiceStatuses.get(i.id);
                        return status === 'validation_error' || status === 'duplicated';
                      }).length,
                      totalAmount: parsed.filter((i: InvoiceListItem) => {
                        return invoiceStatuses.get(i.id) === 'completed' && i.total_amount;
                      }).reduce((sum: number, i: InvoiceListItem) => sum + (i.total_amount || 0), 0),
                      avgAmount: 0
                    });
                  } catch {
                    setError('Failed to load cached data. Please wait 60 seconds and refresh.');
                  }
                } else {
                  setError('No cached data available. Please wait 60 seconds and refresh.');
                }
              }}
            >
              Use Cached Data
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <>
      {/* Show warning banner if using cached data due to rate limit */}
      {error && error.includes('Rate limit exceeded') && invoices.length > 0 && (
        <div className="luxury-stat-card" style={{ 
          marginBottom: 'var(--pro-space-lg)', 
          background: 'var(--pro-warning-muted)',
          borderColor: 'var(--pro-warning)',
          borderWidth: '1px',
          borderStyle: 'solid'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-sm)', color: 'var(--pro-warning)' }}>
            <span>⏱️</span>
            <span style={{ fontSize: 'var(--pro-text-sm)' }}>
              Rate limit exceeded. Showing cached data. Please wait a moment before refreshing.
            </span>
            <button 
              onClick={() => setError('')}
              style={{ 
                marginLeft: 'auto', 
                background: 'transparent', 
                border: 'none', 
                color: 'var(--pro-warning)', 
                cursor: 'pointer',
                fontSize: '18px'
              }}
            >
              ×
            </button>
          </div>
        </div>
      )}
      
      {/* Luxury Stats Cards */}
      {stats && (
        <div className="pro-stats-grid">
          <div className="luxury-stat-card blue" onClick={() => navigate('/invoices')}>
            <div className="luxury-stat-header">
              <div>
                <div className="luxury-stat-label">Total Invoices</div>
                <div className="luxury-stat-value">
                  <CountUp end={stats.total} />
                </div>
              </div>
              <div className="luxury-stat-icon-container blue">
                <FaFileInvoice className="luxury-stat-icon" />
              </div>
            </div>
            <div className="luxury-stat-change positive">
              <FaArrowUp style={{ fontSize: '10px' }} />
              <span>All time</span>
            </div>
          </div>

          <div className="luxury-stat-card gold" onClick={() => topVendor && navigate('/vendors')}>
            <div className="luxury-stat-header">
              <div>
                <div className="luxury-stat-label">⭐ Top Vendor</div>
                <div className="luxury-stat-value" style={{ fontSize: '20px', lineHeight: '1.3', fontWeight: 600 }}>
                  {topVendor ? topVendor.name : '—'}
                </div>
                <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)', marginTop: '6px', fontWeight: 500 }}>
                  {topVendor ? formatCurrency(topVendor.total) + ' this month' : 'No vendors yet'}
                </div>
              </div>
              <div className="luxury-stat-icon-container gold">
                <FaTrophy className="luxury-stat-icon" />
              </div>
            </div>
            <div className="luxury-stat-change positive">
              <FaArrowUp style={{ fontSize: '10px' }} />
              <span>{topVendor ? `${topVendor.count} invoices processed` : '—'}</span>
            </div>
          </div>

          <div className="luxury-stat-card purple" onClick={() => navigate('/invoices')}>
            <div className="luxury-stat-header">
              <div>
                <div className="luxury-stat-label">Total Amount</div>
                <div className="luxury-stat-value" style={{ fontSize: '40px' }}>
                  {formatCurrency(stats.totalAmount)}
                </div>
              </div>
              <div className="luxury-stat-icon-container purple">
                <FaDollarSign className="luxury-stat-icon" />
              </div>
            </div>
            <div className="luxury-stat-change">
              <span>Avg: {formatCurrency(stats.avgAmount)}</span>
            </div>
          </div>

          <div className="luxury-stat-card amber" onClick={() => navigate('/invoices?status=processing')}>
            <div className="luxury-stat-header">
              <div>
                <div className="luxury-stat-label">📊 Pending Review</div>
                <div className="luxury-stat-value">
                  <CountUp end={pendingInvoices} />
                </div>
                <div style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)', marginTop: '4px', fontWeight: 500 }}>
                  awaiting approval
                </div>
              </div>
              <div className="luxury-stat-icon-container amber">
                <FaHourglassHalf className="luxury-stat-icon" />
              </div>
            </div>
            <div className="luxury-stat-change">
              <span>Avg. wait time: {avgWaitTime}</span>
            </div>
          </div>
        </div>
      )}

      {/* Main Content Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 'var(--pro-space-lg)' }}>
        {/* Recent Invoices Table */}
        <div className="luxury-stat-card" style={{ padding: 0, display: 'flex', flexDirection: 'column' }}>
          {/* Header with Title and View All Button */}
          <div style={{ 
            padding: 'var(--pro-space-sm) var(--pro-space-md)', 
            borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 'var(--pro-space-sm)'
          }}>
            <h2 className="pro-card-title" style={{ margin: 0, fontSize: 'var(--pro-text-base)', fontWeight: 600, color: 'var(--pro-text-primary)' }}>
              Recent Invoices
            </h2>
            <Link 
              to="/invoices" 
              style={{ 
                textDecoration: 'none',
                padding: '4px 10px',
                background: 'transparent',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: 'var(--pro-radius-sm)',
                color: 'var(--pro-text-primary)',
                fontSize: 'var(--pro-text-xs)',
                fontWeight: 500,
                transition: 'all 0.2s',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '3px'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = 'rgba(59, 130, 246, 0.5)';
                e.currentTarget.style.background = 'rgba(59, 130, 246, 0.05)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = 'rgba(255, 255, 255, 0.1)';
                e.currentTarget.style.background = 'transparent';
              }}
            >
              View All
            </Link>
          </div>
          
          {/* List Content */}
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {invoices.length === 0 ? (
              <div style={{ padding: '64px', textAlign: 'center', color: 'var(--pro-text-tertiary)' }}>
                <FaFileInvoice style={{ fontSize: '48px', marginBottom: '16px', opacity: 0.5 }} />
                <div style={{ fontSize: '16px', marginBottom: '8px', fontWeight: 600, color: 'var(--pro-text-primary)' }}>
                  No invoices yet
                </div>
                <div style={{ fontSize: '14px', marginBottom: '24px', color: 'var(--pro-text-secondary)' }}>
                  Let's process your first one!
                </div>
                <Link to="/invoices" className="luxury-primary-action" style={{ textDecoration: 'none', display: 'inline-flex' }}>
                  <FaFileInvoice /> Upload Invoice
                </Link>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column' }}>
                {/* Column Headers */}
                <div style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 'var(--pro-space-md)',
                  padding: 'var(--pro-space-md) var(--pro-space-lg)',
                  background: 'var(--pro-bg-tertiary)',
                  borderBottom: '1px solid var(--pro-border)',
                  fontSize: 'var(--pro-text-xs)',
                  fontWeight: 600,
                  color: 'var(--pro-text-tertiary)',
                  textTransform: 'uppercase',
                  letterSpacing: '0.5px',
                  position: 'sticky',
                  top: 0,
                  zIndex: 10
                }}>
                  <div style={{ minWidth: '150px', flexShrink: 0 }}>Invoice</div>
                  <div style={{ flex: 1, minWidth: '140px' }}>Vendor</div>
                  <div style={{ minWidth: '110px', textAlign: 'right' }}>Amount</div>
                  <div style={{ minWidth: '120px', textAlign: 'right' }}>Status</div>
                  <div style={{ minWidth: '100px', textAlign: 'right' }}>Date</div>
                  <div style={{ minWidth: '40px', textAlign: 'center' }}></div>
                </div>

                {/* Invoice Rows */}
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  {recentInvoices.map((inv) => {
                    const displayStatus = getInvoiceDisplayStatus(inv, invoices);
                    return (
                      <div
                        key={inv.id}
                        onClick={() => setSelectedInvoiceId(inv.id)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 'var(--pro-space-md)',
                          padding: 'var(--pro-space-md) var(--pro-space-lg)',
                          background: 'var(--pro-bg-secondary)',
                          borderBottom: '1px solid var(--pro-border-light)',
                          cursor: 'pointer',
                          transition: 'all 0.15s ease',
                          borderLeft: '3px solid transparent'
                        }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.borderLeftColor = 'var(--pro-accent-primary)';
                          e.currentTarget.style.background = 'var(--pro-bg-tertiary)';
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.borderLeftColor = 'transparent';
                          e.currentTarget.style.background = 'var(--pro-bg-secondary)';
                        }}
                      >
                        {/* Invoice Number */}
                        <div style={{ minWidth: '150px', flexShrink: 0 }}>
                          <div style={{ 
                            fontSize: 'var(--pro-text-base)', 
                            fontWeight: 600, 
                            color: 'var(--pro-text-primary)',
                            fontFamily: 'var(--pro-font-mono)',
                            lineHeight: '1.4'
                          }}>
                            {inv.invoice_number || inv.filename || `#${inv.id.slice(0, 8)}`}
                          </div>
                        </div>

                        {/* Vendor */}
                        <div style={{ flex: 1, minWidth: '140px' }}>
                          <div style={{ 
                            fontSize: 'var(--pro-text-base)', 
                            color: 'var(--pro-text-primary)',
                            fontWeight: 500,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            whiteSpace: 'nowrap',
                            lineHeight: '1.4'
                          }}>
                            {inv.vendor_name || '—'}
                          </div>
                        </div>

                        {/* Amount */}
                        <div style={{ minWidth: '110px', textAlign: 'right' }}>
                          <div style={{ 
                            fontSize: 'var(--pro-text-base)', 
                            fontWeight: 700, 
                            color: 'var(--pro-text-primary)',
                            fontFamily: 'var(--pro-font-mono)',
                            lineHeight: '1.4'
                          }}>
                            {inv.total_amount ? formatCurrency(inv.total_amount) : '—'}
                          </div>
                        </div>

                        {/* Status Badge */}
                        <div style={{ minWidth: '120px', textAlign: 'right' }}>
                          {displayStatus === 'duplicated' ? (
                            <span className="luxury-badge duplicated" style={{ fontSize: '10px', padding: '4px 8px', lineHeight: '1.3' }}>
                              duplicated
                            </span>
                          ) : (
                            <span className={`luxury-badge ${
                              displayStatus === 'completed'
                                ? 'success'
                                : displayStatus === 'validation_error'
                                  ? 'error'
                                  : displayStatus === 'processing'
                                    ? 'info'
                                    : 'warning'
                            }`} style={{ fontSize: '10px', padding: '4px 8px', lineHeight: '1.3' }}>
                              {displayStatus === 'processing' && <FaSpinner style={{ animation: 'spin 1s linear infinite', marginRight: '4px', fontSize: '8px' }} />}
                              {displayStatus === 'completed' && <FaCheckCircle style={{ marginRight: '4px', fontSize: '8px' }} />}
                              {displayStatus === 'validation_error' && <FaExclamationTriangle style={{ marginRight: '4px', fontSize: '8px' }} />}
                              {formatStatusText(displayStatus)}
                            </span>
                          )}
                        </div>

                        {/* Date */}
                        <div style={{ minWidth: '100px', textAlign: 'right' }}>
                          <div style={{ 
                            fontSize: 'var(--pro-text-sm)', 
                            color: 'var(--pro-text-tertiary)',
                            lineHeight: '1.4'
                          }}>
                            {inv.created_at ? formatDate(inv.created_at) : '—'}
                          </div>
                        </div>

                        {/* View Link */}
                        <div style={{ minWidth: '40px', textAlign: 'center' }} onClick={(e) => e.stopPropagation()}>
                          <Link
                            to={`/invoices/${inv.id}`}
                            style={{ 
                              color: 'var(--pro-accent-primary)', 
                              textDecoration: 'none',
                              display: 'inline-flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              width: '32px',
                              height: '32px',
                              borderRadius: 'var(--pro-radius-sm)',
                              transition: 'all 0.2s'
                            }}
                            onMouseEnter={(e) => {
                              e.currentTarget.style.background = 'rgba(59, 130, 246, 0.1)';
                            }}
                            onMouseLeave={(e) => {
                              e.currentTarget.style.background = 'transparent';
                            }}
                          >
                            <FaEye style={{ fontSize: '14px' }} />
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Feed & System Overview */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-lg)' }}>
          {/* Feed */}
          <Feed invoices={invoices} />

          {/* System Overview */}
          {stats && (
            <div className="luxury-stat-card" style={{ padding: 'var(--pro-space-xl)' }}>
              <h2 className="pro-card-title" style={{ marginBottom: 'var(--pro-space-lg)', fontSize: 'var(--pro-text-lg)' }}>
                System Overview
              </h2>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)', alignItems: 'center' }}>
                <CircularGauge value={successRate} label="Efficiency" />
                <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-md)' }}>
                  <div>
                    <div style={{ fontSize: '12px', color: 'var(--pro-text-tertiary)', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                      Failed Invoices
                    </div>
                    <div style={{ 
                      display: 'flex', 
                      alignItems: 'center', 
                      gap: '8px',
                      fontSize: '24px', 
                      fontWeight: 700, 
                      color: stats.failed > 0 ? '#F87171' : '#34D399'
                    }}>
                      {stats.failed > 0 && <FaExclamationTriangle style={{ fontSize: '16px' }} />}
                      {stats.failed === 0 && <FaCheckCircle style={{ fontSize: '16px' }} />}
                      <CountUp end={stats.failed} />
                    </div>
                    {stats.failed === 0 && (
                      <div style={{ fontSize: '12px', color: 'var(--pro-success)', marginTop: '4px' }}>
                        No failures ✓
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Invoice Modal */}
      {selectedInvoiceId && (
        <InvoiceModal
          invoiceId={selectedInvoiceId}
          isOpen={!!selectedInvoiceId}
          onClose={() => setSelectedInvoiceId(null)}
          onViewFull={() => {
            navigate(`/invoices/${selectedInvoiceId}`);
            setSelectedInvoiceId(null);
          }}
        />
      )}

      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </>
  );
}
