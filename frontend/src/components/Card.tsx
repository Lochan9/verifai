import type { HTMLAttributes } from 'react';

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  padding?: 'none' | 'sm' | 'md';
}

export function Card({ padding = 'md', className = '', children, ...props }: CardProps) {
  const paddingClass = padding === 'none' ? 'card--p-none' : padding === 'sm' ? 'card--p-sm' : 'card--p-md';
  return (
    <div className={`card ${paddingClass} ${className}`} {...props}>
      {children}
    </div>
  );
}
