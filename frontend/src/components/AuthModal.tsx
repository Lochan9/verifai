import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApiKey } from '../hooks/useApiKey';
import { api } from '../api/client';
import { Button } from './Button';
import { Input } from './Input';
import { FaMicrochip } from 'react-icons/fa';

type Mode = 'login' | 'signup';

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultMode?: Mode;
  redirectTo?: string;
  preventClose?: boolean;
}

export function AuthModal({ isOpen, onClose, defaultMode = 'login', redirectTo, preventClose = false }: AuthModalProps) {
  const [mode, setMode] = useState<Mode>(defaultMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { setApiKey } = useApiKey();
  const navigate = useNavigate();

  useEffect(() => {
    if (isOpen) setMode(defaultMode);
  }, [isOpen, defaultMode]);

  const reset = () => {
    setError('');
    setEmail('');
    setPassword('');
    setName('');
  };

  const close = () => {
    reset();
    onClose();
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!email.trim()) {
      setError('Email is required');
      return;
    }
    if (!password) {
      setError('Password is required');
      return;
    }
    if (mode === 'signup' && !name.trim()) {
      setError('Organization name is required');
      return;
    }
    if (mode === 'signup' && password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }
    if (mode === 'signup' && password.length > 20) {
      setError('Password cannot exceed 20 characters');
      return;
    }
    setLoading(true);
    try {
      const res = mode === 'signup'
        ? await api.auth.signup({ email: email.trim(), password, name: name.trim() })
        : await api.auth.login({ email: email.trim(), password });
      
      // Set API key and ensure it's stored before navigation
      if (res.api_key) {
        setApiKey(res.api_key);
        // Small delay to ensure localStorage is updated
        await new Promise(resolve => setTimeout(resolve, 50));
      }
      
      close();
      navigate(redirectTo || '/dashboard');
    } catch (err) {
      console.error('Auth error:', err);
      setError(err instanceof Error ? err.message : 'Something went wrong');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="auth-modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={(e) => {
        if (!preventClose && e.target === e.currentTarget) {
          close();
        }
      }}
    >
      <div className="auth-modal">
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <div style={{ 
            fontSize: '3rem', 
            color: 'var(--primary)', 
            marginBottom: '0.75rem',
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            width: '64px',
            height: '64px',
            borderRadius: '50%',
            background: 'var(--accent-muted)',
            margin: '0 auto 0.75rem'
          }}>
            <FaMicrochip />
          </div>
          <h2 id="auth-modal-title" style={{ 
            margin: 0, 
            fontSize: '1.75rem', 
            fontWeight: 800, 
            color: 'var(--text)',
            letterSpacing: '-0.02em',
            marginBottom: '0.25rem'
          }}>
            VerifAI
          </h2>
          <p style={{ 
            margin: '0.25rem 0 0', 
            fontSize: '0.9375rem', 
            color: 'var(--text-secondary)',
            fontWeight: 500
          }}>
            Enterprise Invoice Intelligence
          </p>
        </div>
        <div className="auth-modal-header" style={{ justifyContent: 'flex-end', marginBottom: 0 }}>
          <button
            type="button"
            onClick={close}
            className="auth-modal-close"
            aria-label="Close"
          >
            ×
          </button>
        </div>
        {(redirectTo === '/dashboard' || redirectTo === '/' || preventClose) && (
          <p className="auth-modal-hint" style={{ margin: '0 0 1rem', fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            {preventClose ? 'Please sign in to continue' : 'Sign in to access your dashboard.'}
          </p>
        )}
        <div className="auth-modal-tabs">
          <button
            type="button"
            className={mode === 'login' ? 'active' : ''}
            onClick={() => { setMode('login'); setError(''); }}
          >
            Sign in
          </button>
          <button
            type="button"
            className={mode === 'signup' ? 'active' : ''}
            onClick={() => { setMode('signup'); setError(''); }}
          >
            Sign up
          </button>
        </div>
        <form onSubmit={submit} className="auth-modal-form">
          {mode === 'signup' && (
            <Input
              label="Organization name"
              type="text"
              placeholder="Acme Inc."
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoComplete="organization"
            />
          )}
          <Input
            label="Email"
            type="email"
            placeholder="you@company.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
          />
          <Input
            label="Password"
            type="password"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
            maxLength={mode === 'signup' ? 20 : undefined}
          />
          {mode === 'signup' && (
            <p style={{ margin: '-0.5rem 0 0', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              {password.length > 0 ? `${password.length}/20 characters` : '8-20 characters'}
            </p>
          )}
          {error && (
            <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--error)' }}>{error}</p>
          )}
          <Button type="submit" variant="primary" loading={loading} className="w-full">
            {mode === 'login' ? 'Sign in' : 'Create account'}
          </Button>
        </form>
      </div>
    </div>
  );
}
