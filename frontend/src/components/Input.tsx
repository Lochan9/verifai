import type { InputHTMLAttributes } from 'react';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export function Input({ label, error, id, className = '', ...props }: InputProps) {
  const inputId = id || (label ? `input-${label.replace(/\s/g, '-')}` : undefined);
  return (
    <div className="flex flex-col gap-2">
      {label && (
        <label htmlFor={inputId} className="text-sm font-medium text-secondary">
          {label}
        </label>
      )}
      <input id={inputId} className={`input ${error ? 'input--error' : ''} ${className}`} {...props} />
      {error && <span className="text-sm text-[var(--error)]">{error}</span>}
    </div>
  );
}
