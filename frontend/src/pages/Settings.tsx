import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Organization } from '../api/types';
import { useApiKey } from '../hooks/useApiKey';
import '../styles/professional-design.css';

export function Settings() {
  const { apiKey, setApiKey } = useApiKey();
  const [org, setOrg] = useState<Organization | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [masked, setMasked] = useState(true);

  useEffect(() => {
    let ok = true;
    setLoading(true);
    setError('');
    api.orgs
      .me()
      .then((o) => {
        if (ok) setOrg(o as Organization);
      })
      .catch((e) => {
        if (ok) {
          if (e instanceof ApiError && e.status === 429) {
            // Try cached org data
            const cached = sessionStorage.getItem('verifai_org');
            if (cached) {
              try {
                setOrg(JSON.parse(cached));
                setError('');
              } catch {
                setError('Rate limit exceeded. Please wait a moment and refresh.');
              }
            } else {
              setError('Rate limit exceeded. Please wait a moment and refresh.');
            }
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

  const logout = () => setApiKey(null);

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 280 }}>
        <span className="spinner" style={{ width: 32, height: 32, borderWidth: 3 }} />
      </div>
    );
  }

  if (error) {
    return (
      <div className="pro-card">
        <p style={{ color: 'var(--pro-error)' }}>{error}</p>
      </div>
    );
  }

  const displayKey = apiKey
    ? masked
      ? `${apiKey.slice(0, 12)}${'•'.repeat(24)}${apiKey.slice(-4)}`
      : apiKey
    : '—';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
        <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, margin: 0, color: 'var(--pro-text-primary)' }}>
          Settings
        </h1>

        <div className="pro-card">
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-lg)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            Organization
          </h2>
          <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: 'var(--pro-space-sm) var(--pro-space-lg)', margin: 0, fontSize: 'var(--pro-text-sm)' }}>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Name</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{org?.name ?? '—'}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Email</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{org?.email ?? '—'}</dd>
            <dt style={{ color: 'var(--pro-text-tertiary)' }}>Plan</dt>
            <dd style={{ color: 'var(--pro-text-primary)' }}>{org?.plan_tier ?? '—'}</dd>
          </dl>
        </div>

        <div className="pro-card">
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-md)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            API key
          </h2>
          <p style={{ color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)', marginBottom: 'var(--pro-space-md)' }}>
            Use this key in the <code style={{ background: 'var(--pro-bg-tertiary)', padding: '2px 6px', borderRadius: 'var(--pro-radius-sm)', fontFamily: 'var(--pro-font-mono)', fontSize: 'var(--pro-text-xs)' }}>X-API-Key</code> header for API requests.
          </p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 'var(--pro-space-sm)',
              padding: 'var(--pro-space-md)',
              background: 'var(--pro-bg-tertiary)',
              borderRadius: 'var(--pro-radius-md)',
              fontFamily: 'var(--pro-font-mono)',
              fontSize: 'var(--pro-text-sm)',
            }}
          >
            <span style={{ wordBreak: 'break-all', color: 'var(--pro-text-primary)' }}>{displayKey}</span>
            {apiKey && (
              <button className="pro-btn pro-btn-secondary" onClick={() => setMasked((m) => !m)} style={{ fontSize: 'var(--pro-text-xs)', padding: '6px 12px' }}>
                {masked ? 'Show' : 'Hide'}
              </button>
            )}
          </div>
        </div>

        <div className="pro-card">
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-md)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            Sign out
          </h2>
          <p style={{ color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)', marginBottom: 'var(--pro-space-lg)' }}>
            Clear your API key from this device. You can sign back in with the same key.
          </p>
          <button className="pro-btn pro-btn-secondary" onClick={logout}>
            Sign out
          </button>
        </div>
    </div>
  );
}
