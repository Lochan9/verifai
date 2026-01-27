import { Component, ErrorInfo, ReactNode } from 'react';
import { Card } from './Card';
import { Button } from './Button';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null, errorInfo: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error, errorInfo: null };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundary caught an error:', error, errorInfo);
    this.setState({ error, errorInfo });
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null, errorInfo: null });
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      try {
        return (
          <div style={{ padding: '2rem', maxWidth: '600px', margin: '0 auto' }}>
            <Card>
              <h2 style={{ marginTop: 0, color: 'var(--error)' }}>Something went wrong</h2>
              <p style={{ color: 'var(--text-secondary)' }}>
                {this.state.error?.message || 'An unexpected error occurred'}
              </p>
              {process.env.NODE_ENV === 'development' && this.state.error && (
                <details style={{ marginTop: '1rem', padding: '1rem', background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)' }}>
                  <summary style={{ cursor: 'pointer', marginBottom: '0.5rem' }}>Error details</summary>
                  <pre style={{ fontSize: '0.75rem', overflow: 'auto', whiteSpace: 'pre-wrap' }}>
                    {this.state.error.stack}
                  </pre>
                </details>
              )}
              <div style={{ marginTop: '1.5rem', display: 'flex', gap: '0.75rem' }}>
                <Button onClick={this.handleReset} variant="primary">
                  Reload page
                </Button>
                <Button onClick={() => window.history.back()} variant="secondary">
                  Go back
                </Button>
              </div>
            </Card>
          </div>
        );
      } catch (e) {
        // If ErrorBoundary itself crashes, show a simple fallback
        return (
          <div style={{ padding: '2rem', textAlign: 'center' }}>
            <h2>An error occurred</h2>
            <p>Please refresh the page or contact support.</p>
            <button onClick={() => window.location.reload()} style={{ padding: '0.5rem 1rem', marginTop: '1rem' }}>
              Reload
            </button>
          </div>
        );
      }
    }

    return this.props.children;
  }
}
