import { useState, useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import { useApiKey } from '../hooks/useApiKey';
import { AuthModal } from './AuthModal';
import '../styles/professional-design.css';

export function DashboardWithAuth() {
  const { isAuthenticated } = useApiKey();
  const [authOpen, setAuthOpen] = useState(!isAuthenticated);
  const [authMode, setAuthMode] = useState<'login' | 'signup'>('login');

  useEffect(() => {
    // Open auth modal if not authenticated
    if (!isAuthenticated) {
      setAuthOpen(true);
    } else {
      setAuthOpen(false);
    }
  }, [isAuthenticated]);

  // If authenticated, redirect to normal dashboard route (which uses Layout)
  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  // If not authenticated, show auth modal on a clean background
  return (
    <div className="professional-dashboard" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      {authOpen && (
        <AuthModal
          isOpen={authOpen}
          onClose={() => {
            // Prevent closing if not authenticated
            if (!isAuthenticated) {
              return;
            }
            setAuthOpen(false);
          }}
          defaultMode={authMode}
          redirectTo="/dashboard"
          preventClose={!isAuthenticated}
        />
      )}
    </div>
  );
}
