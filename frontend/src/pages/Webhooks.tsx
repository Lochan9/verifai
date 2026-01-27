import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Webhook, WebhookCreate } from '../api/types';
import { useToast } from '../context/ToastContext';
import '../styles/professional-design.css';

const EVENT_TYPES: WebhookCreate['event_type'][] = [
  'invoice.completed',
  'invoice.failed',
  'invoice.validation_failed',
];

function formatDate(s: string | undefined) {
  if (!s) return '—';
  try {
    return new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return '—';
  }
}

export function Webhooks() {
  const [webhooks, setWebhooks] = useState<Webhook[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [url, setUrl] = useState('');
  const [eventType, setEventType] = useState<WebhookCreate['event_type']>('invoice.completed');
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const { success, error: toastError } = useToast();

  const refetch = () =>
    api.webhooks
      .list()
      .then((list) => setWebhooks(list as Webhook[]))
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load'));

  useEffect(() => {
    let ok = true;
    setLoading(true);
    setError('');
    api.webhooks
      .list()
      .then((list) => {
        if (ok) setWebhooks(list as Webhook[]);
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

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setCreating(true);
    try {
      await api.webhooks.create({ url: url.trim(), event_type: eventType });
      success('Webhook created');
      setUrl('');
      await refetch();
    } catch (err) {
      toastError(err instanceof Error ? err.message : 'Create failed');
    } finally {
      setCreating(false);
    }
  };

  const remove = async (id: string) => {
    setDeleting(id);
    try {
      await api.webhooks.delete(id);
      success('Webhook deleted');
      await refetch();
    } catch (err) {
      toastError(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setDeleting(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-xl)' }}>
        <h1 style={{ fontSize: 'var(--pro-text-2xl)', fontWeight: 600, margin: 0, color: 'var(--pro-text-primary)' }}>
          Webhooks
        </h1>

        {error && (
          <div className="pro-card" style={{ background: 'var(--pro-error-muted)', borderColor: 'var(--pro-error)' }}>
            <p style={{ color: 'var(--pro-error)', margin: 0 }}>{error}</p>
          </div>
        )}

        <div className="pro-card">
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', marginBottom: 'var(--pro-space-lg)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            Add webhook
          </h2>
          <form onSubmit={create} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-lg)', maxWidth: 480 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-sm)' }}>
              <label style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 500, color: 'var(--pro-text-secondary)' }}>
                URL (HTTPS)
              </label>
              <input
                className="pro-search"
                type="url"
                placeholder="https://your-server.com/webhooks/verifai"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                required
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-sm)' }}>
              <label style={{ fontSize: 'var(--pro-text-sm)', fontWeight: 500, color: 'var(--pro-text-secondary)' }}>
                Event
              </label>
              <select
                className="pro-search"
                value={eventType}
                onChange={(e) => setEventType(e.target.value as WebhookCreate['event_type'])}
              >
                {EVENT_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <button type="submit" className="pro-btn pro-btn-primary" disabled={creating}>
              {creating ? 'Adding...' : 'Add webhook'}
            </button>
          </form>
        </div>

        <div className="pro-card" style={{ padding: 0 }}>
          <h2 style={{ fontSize: 'var(--pro-text-sm)', color: 'var(--pro-text-tertiary)', padding: 'var(--pro-space-lg) var(--pro-space-lg) 0', marginBottom: 'var(--pro-space-md)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
            Registered webhooks
          </h2>
          {loading ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 'var(--pro-space-3xl)' }}>
              <span className="spinner" style={{ width: 28, height: 28, borderWidth: 2 }} />
            </div>
          ) : webhooks.length === 0 ? (
            <div style={{ padding: 'var(--pro-space-xl)', textAlign: 'center' }}>
              <p style={{ color: 'var(--pro-text-secondary)', fontSize: 'var(--pro-text-sm)' }}>No webhooks yet.</p>
            </div>
          ) : (
            <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
              {webhooks.map((w) => (
                <li
                  key={w.id}
                  style={{
                    padding: 'var(--pro-space-lg)',
                    borderBottom: '1px solid var(--pro-border-light)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 'var(--pro-space-lg)',
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <p style={{ margin: 0, fontWeight: 500, color: 'var(--pro-text-primary)' }}>{w.url}</p>
                    <p style={{ margin: 'var(--pro-space-xs) 0 0', color: 'var(--pro-text-tertiary)', fontSize: 'var(--pro-text-sm)' }}>
                      {w.event_type} · Last triggered: {formatDate(w.last_triggered_at)}
                    </p>
                  </div>
                  <button
                    className="pro-btn pro-btn-secondary"
                    onClick={() => remove(w.id)}
                    disabled={deleting !== null}
                    style={{ color: 'var(--pro-error)', borderColor: 'var(--pro-error)' }}
                  >
                    {deleting === w.id ? '…' : 'Delete'}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
    </div>
  );
}
