import type { Toast } from '../context/ToastContext';

interface ToastProps {
  toast: Toast;
  onDismiss: (id: number) => void;
}

export function Toast({ toast, onDismiss }: ToastProps) {
  const bg =
    toast.type === 'success'
      ? 'var(--success-muted)'
      : toast.type === 'error'
        ? 'var(--error-muted)'
        : 'var(--bg-muted)';
  const color =
    toast.type === 'success'
      ? 'var(--success)'
      : toast.type === 'error'
        ? 'var(--error)'
        : 'var(--text-secondary)';

  return (
    <div
      role="alert"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '0.75rem',
        padding: '0.75rem 1rem',
        background: bg,
        color,
        borderRadius: 'var(--radius)',
        boxShadow: 'var(--shadow-lg)',
        fontSize: '0.875rem',
      }}
    >
      <span>{toast.message}</span>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss"
        style={{
          background: 'none',
          border: 'none',
          padding: 4,
          cursor: 'pointer',
          opacity: 0.7,
          color: 'inherit',
        }}
      >
        ×
      </button>
    </div>
  );
}
