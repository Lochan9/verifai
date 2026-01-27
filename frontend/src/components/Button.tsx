import type { ButtonHTMLAttributes } from 'react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md' | 'lg';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading,
  disabled,
  className = '',
  children,
  ...props
}: ButtonProps) {
  const sizeClass = size !== 'md' ? `btn--${size}` : '';
  const classNames = [`btn`, `btn--${variant}`, sizeClass, loading && 'btn--loading', className].filter(Boolean).join(' ');

  return (
    <button className={classNames} disabled={disabled || loading} {...props}>
      {loading ? (
        <>
          <span className="spinner" aria-hidden />
          <span>Loading…</span>
        </>
      ) : (
        children
      )}
    </button>
  );
}
