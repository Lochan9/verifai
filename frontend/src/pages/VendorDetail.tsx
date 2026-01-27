import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { api } from '../api/client';
import type { Vendor } from '../api/types';
import '../styles/professional-design.css';

function formatAmount(n: number) {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD' }).format(n);
}

export function VendorDetail() {
  const { id } = useParams<{ id: string }>();
  const [vendor, setVendor] = useState<Vendor | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toggling, setToggling] = useState(false);

  useEffect(() => {
    if (!id) return;
    let ok = true;
    setLoading(true);
    setError('');
    api.vendors
      .get(id)
      .then((v) => {
        if (ok) setVendor(v);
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
  }, [id]);

  const toggleWhitelist = async () => {
    if (!vendor) return;
    setToggling(true);
    try {
      await api.vendors.whitelist(vendor.id, !vendor.is_whitelisted);
      setVendor((v) => (v ? { ...v, is_whitelisted: !v.is_whitelisted, is_blacklisted: false } : null));
    } finally {
      setToggling(false);
    }
  };

  const toggleBlacklist = async () => {
    if (!vendor) return;
    setToggling(true);
    try {
      await api.vendors.blacklist(vendor.id, !vendor.is_blacklisted);
      setVendor((v) => (v ? { ...v, is_blacklisted: !v.is_blacklisted, is_whitelisted: false } : null));
    } finally {
      setToggling(false);
    }
  };

  if (loading || !id) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 280 }}>
        <span className="spinner" style={{ width: 32, height: 32, borderWidth: 3 }} />
      </div>
    );
  }

  if (error || !vendor) {
    return (
      <div className="pro-card">
        <p style={{ color: 'var(--pro-error)' }}>{error || 'Vendor not found'}</p>
        <Link to="/vendors" style={{ color: 'var(--pro-accent-primary)', marginTop: 'var(--pro-space-md)', display: 'inline-block', fontSize: 'var(--pro-text-sm)' }}>
          ← Back to vendors
        </Link>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 'var(--pro-space-md)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--pro-space-lg)', flexWrap: 'wrap' }}>
            <Link to="/vendors" style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-secondary)', textDecoration: 'none' }}>
              ← Vendors
            </Link>
            <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, margin: 0, color: 'var(--pro-text-primary)' }}>
              {vendor.name}
            </h1>
            <span className={`pro-badge ${
              vendor.is_whitelisted ? 'success' :
              vendor.is_blacklisted ? 'error' :
              vendor.risk_level === 'low' ? 'info' : 'warning'
            }`}>
              {vendor.is_whitelisted ? 'Whitelisted' : vendor.is_blacklisted ? 'Blacklisted' : vendor.risk_level}
            </span>
          </div>
          <div style={{ display: 'flex', gap: 'var(--pro-space-sm)' }}>
            <button className="pro-btn pro-btn-secondary" onClick={toggleWhitelist} disabled={toggling}>
              {vendor.is_whitelisted ? 'Un-whitelist' : 'Whitelist'}
            </button>
            <button className="pro-btn pro-btn-secondary" onClick={toggleBlacklist} disabled={toggling}>
              {vendor.is_blacklisted ? 'Un-blacklist' : 'Blacklist'}
            </button>
          </div>
        </div>

        <div className="pro-card">
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-lg)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            Details
          </h2>
          <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: 'var(--pro-space-sm) var(--pro-space-lg)', margin: 0, fontSize: 'var(--pro-text-sm)' }}>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Tax ID</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{vendor.tax_id || '—'}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Email</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{vendor.email || '—'}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Phone</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{vendor.phone || '—'}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Address</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>
              {[vendor.address_line1, vendor.city, vendor.country].filter(Boolean).join(', ') || '—'}
            </dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Total invoices</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{vendor.total_invoices}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Total amount</dt>
            <dd style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600 }}>{formatAmount(vendor.total_amount)}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Average invoice</dt>
            <dd style={{ fontFamily: 'var(--pro-font-mono)', fontWeight: 600 }}>{formatAmount(vendor.average_invoice_amount)}</dd>
          </dl>
        </div>
    </div>
  );
}
