import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { useApiKey } from './hooks/useApiKey';
import { ToastProvider } from './context/ToastContext';
import { Layout } from './components/Layout';
import { ToastContainer } from './components/ToastContainer';
import { ErrorBoundary } from './components/ErrorBoundary';
import { DashboardWithAuth } from './components/DashboardWithAuth';
import { Dashboard } from './pages/Dashboard';
import { Invoices } from './pages/Invoices';
import { InvoiceDetail } from './pages/InvoiceDetail';
import { Vendors } from './pages/Vendors';
import { VendorDetail } from './pages/VendorDetail';
import { Webhooks } from './pages/Webhooks';
import { Settings } from './pages/Settings';

function Protected({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useApiKey();
  
  if (!isAuthenticated) {
    // Redirect to root (DashboardWithAuth) for authentication
    return <Navigate to="/" replace />;
  }
  
  return <>{children}</>;
}

export default function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <ErrorBoundary>
          <Routes>
            <Route path="/" element={<DashboardWithAuth />} />
            <Route path="/login" element={<Navigate to="/" replace />} />
            <Route
              element={
                <Protected>
                  <Layout />
                </Protected>
              }
            >
              <Route path="dashboard" element={<Dashboard />} />
              <Route path="invoices" element={<Invoices />} />
              <Route path="invoices/:id" element={<InvoiceDetail />} />
              <Route path="vendors" element={<Vendors />} />
              <Route path="vendors/:id" element={<VendorDetail />} />
              <Route path="webhooks" element={<Webhooks />} />
              <Route path="settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </ErrorBoundary>

        <ToastContainer />
      </ToastProvider>
    </ErrorBoundary>
  );
}
