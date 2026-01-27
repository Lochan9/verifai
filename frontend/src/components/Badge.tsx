type Variant = 'success' | 'error' | 'warning' | 'muted' | 'accent';

interface BadgeProps {
  variant?: Variant;
  children: React.ReactNode;
  className?: string;
}

export function Badge({ variant = 'muted', children, className = '' }: BadgeProps) {
  return <span className={`badge badge--${variant} ${className}`}>{children}</span>;
}
