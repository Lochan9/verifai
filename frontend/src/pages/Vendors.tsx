import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { Vendor } from '../api/types';
import '../styles/professional-design.css';

function formatAmount(n: number) {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(n);
}

export function Vendors() {
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toggling, setToggling] = useState<string | null>(null);

  useEffect(() => {
    let ok = true;
    setLoading(true);
    setError('');
    api.vendors
      .list({ page_size: 100 })
      .then((list) => {
        if (ok) setVendors(list as Vendor[]);
      })
      .catch((e) => {
        if (ok) {
          if (e instanceof ApiError && e.status === 429) {
            setError('Rate limit exceeded. Please wait a moment and refresh.');
          } else {
            setError(e instanceof Error ? e.message : 'Failed to load');
          }
        }
      })
      .finally(() => {
        if (ok) setLoading(false);
      });
    return () => { ok = false; };
  }, []);

  const toggleWhitelist = async (v: Vendor) => {
    const next = !v.is_whitelisted;
    setToggling(v.id);
    try {
      await api.vendors.whitelist(v.id, next);
      setVendors((prev) =>
        prev.map((x) => (x.id === v.id ? { ...x, is_whitelisted: next, is_blacklisted: next ? false : x.is_blacklisted } : x))
      );
    } finally {
      setToggling(null);
    }
  };

  const toggleBlacklist = async (v: Vendor) => {
    const next = !v.is_blacklisted;
    setToggling(v.id);
    try {
      await api.vendors.blacklist(v.id, next);
      setVendors((prev) =>
        prev.map((x) => (x.id === v.id ? { ...x, is_blacklisted: next, is_whitelisted: next ? false : x.is_whitelisted } : x))
      );
    } finally {
      setToggling(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
        <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, margin: 0, color: 'var(--pro-text-primary)' }}>
          Vendors
        </h1>

        {error && (
          <div className="pro-card" style={{ background: 'var(--pro-error-muted)', borderColor: 'var(--pro-error)' }}>
            <p style={{ color: 'var(--pro-error)', margin: 0 }}>{error}</p>
          </div>
        )}

        <div className="pro-card" style={{ padding: 0 }}>
          {loading ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 'var(--pro-space-3xl)' }}>
              <span className="spinner" style={{ width: 28, height: 28, borderWidth: 2 }} />
            </div>
          ) : vendors.length === 0 ? (
            <div style={{ padding: 'var(--pro-space-3xl)', textAlign: 'center' }}>
              <p style={{ color: 'var(--pro-text-secondary)' }}>No vendors yet. Vendors are created from processed invoices.</p>
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <div className="pro-table-container">
                <table className="pro-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Invoices</th>
                      <th>Total</th>
                      <th>Risk</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {vendors.map((v) => (
                      <tr key={v.id}>
                        <td>
                          <Link to={`/vendors/${v.id}`} style={{ color: 'inherit', textDecoration: 'none', fontWeight: 500 }}>
                            {v.name}
                          </Link>
                        </td>
                        <td style={{ color: 'var(--pro-text-secondary)' }}>{v.total_invoices}</td>
                        <td style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600 }}>{formatAmount(v.total_amount)}</td>
                        <td>
                          <span className={`pro-badge ${
                            v.is_whitelisted ? 'success' :
                            v.is_blacklisted ? 'error' :
                            v.risk_level === 'low' ? 'info' : 'warning'
                          }`}>
                            {v.is_whitelisted ? 'Whitelisted' : v.is_blacklisted ? 'Blacklisted' : v.risk_level}
                          </span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: 'var(--pro-space-sm)', flexWrap: 'wrap' }}>
                            <button
                              className="pro-btn pro-btn-secondary"
                              disabled={toggling !== null}
                              onClick={() => toggleWhitelist(v)}
                              style={{ fontSize: 'var(--pro-text-xs)', padding: '6px 12px' }}
                            >
                              {v.is_whitelisted ? 'Un-whitelist' : 'Whitelist'}
                            </button>
                            <button
                              className="pro-btn pro-btn-secondary"
                              disabled={toggling !== null}
                              onClick={() => toggleBlacklist(v)}
                              style={{ fontSize: 'var(--pro-text-xs)', padding: '6px 12px' }}
                            >
                              {v.is_blacklisted ? 'Un-blacklist' : 'Blacklist'}
                            </button>
                            <Link to={`/vendors/${v.id}`}>
                              <button className="pro-btn pro-btn-secondary" style={{ fontSize: 'var(--pro-text-xs)', padding: '6px 12px' }}>
                                View
                              </button>
                            </Link>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
    </div>
  );
}
