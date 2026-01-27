import { useEffect, useState } from 'react';
import { Link, Outlet, useNavigate, useLocation } from 'react-router-dom';
import { useApiKey } from '../hooks/useApiKey';
import { api, ApiError } from '../api/client';
import {
  FaChartLine,
  FaUpload,
  FaUsers,
  FaLink,
  FaCog,
  FaMicrochip,
  FaSignOutAlt,
  FaSearch,
  FaBell,
  FaChevronDown,
} from 'react-icons/fa';
import '../styles/professional-design.css';

const nav = [
  { to: '/dashboard', label: 'Dashboard', icon: FaChartLine },
  { to: '/invoices', label: 'Invoices', icon: FaUpload },
  { to: '/vendors', label: 'Vendors', icon: FaUsers },
  { to: '/webhooks', label: 'Webhooks', icon: FaLink },
  { to: '/settings', label: 'Settings', icon: FaCog },
];

export function Layout() {
  const { setApiKey } = useApiKey();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [health, setHealth] = useState<{ status: string } | null>(null);
  const [org, setOrg] = useState<{ name: string; email: string } | null>(null);

  useEffect(() => {
    let ok = true;
    setHealth(null);
    setOrg(null);
    Promise.all([
      api.health().catch((e) => {
        console.warn('Health check failed:', e);
        return null;
      }),
      api.orgs.me().catch((e) => {
        console.warn('Failed to load org:', e);
        if (e instanceof ApiError && e.status === 429) {
          const cached = sessionStorage.getItem('verifai_org');
          if (cached) {
            try {
              return JSON.parse(cached);
            } catch {
              return null;
            }
          }
        }
        return null;
      }),
    ]).then(([h, o]) => {
      if (!ok) return;
      setHealth(h as { status: string } | null);
      if (o) {
        setOrg(o as { name: string; email: string } | null);
        sessionStorage.setItem('verifai_org', JSON.stringify(o));
      }
    });
    return () => { ok = false; };
  }, []);

  const logout = () => {
    setApiKey(null);
    navigate('/');
  };

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map((n) => n[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  const connected = health != null;

  return (
    <div className="professional-dashboard">
      {/* Professional Sidebar */}
      <aside className="pro-sidebar">
        <div className="pro-sidebar-header">
          <Link to="/dashboard" className="pro-sidebar-logo">
            <FaMicrochip />
            <span>VerifAI</span>
          </Link>
        </div>
        <nav className="pro-sidebar-nav">
          {nav.map(({ to, label, icon: Icon }) => {
            const active =
              pathname === to ||
              (to !== '/dashboard' && pathname.startsWith(to));
            return (
              <Link
                key={to}
                to={to}
                className={`pro-nav-item ${active ? 'active' : ''}`}
              >
                <Icon />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="pro-sidebar-footer">
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '8px',
              fontSize: '12px',
              color: connected ? 'var(--pro-success)' : 'var(--pro-text-tertiary)',
              marginBottom: '12px',
            }}
          >
            <div
              style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: connected ? 'var(--pro-success)' : 'var(--pro-text-tertiary)',
                boxShadow: connected ? '0 0 8px var(--pro-success)' : 'none',
              }}
            />
            <span>{connected ? 'Active' : 'Offline'}</span>
          </div>
          {org && (
            <div
              style={{
                fontSize: '11px',
                color: 'var(--pro-text-tertiary)',
                padding: '8px',
                marginBottom: '8px',
                lineHeight: '1.4',
              }}
            >
              {org.name}
              <br />
              {org.email}
            </div>
          )}
          <button
            type="button"
            onClick={logout}
            className="pro-nav-item"
            style={{ border: 'none', background: 'transparent', cursor: 'pointer', width: '100%' }}
          >
            <FaSignOutAlt />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Professional Header */}
      <header className="pro-header">
        <div className="pro-header-left">
          <h1>
            {pathname === '/dashboard'
              ? 'Dashboard'
              : pathname === '/invoices'
                ? 'Invoices'
                : pathname === '/vendors'
                  ? 'Vendors'
                  : pathname === '/webhooks'
                    ? 'Webhooks'
                    : pathname === '/settings'
                      ? 'Settings'
                      : 'VerifAI'}
          </h1>
        </div>
        <div className="pro-header-right">
          <input
            type="search"
            placeholder="Search invoices, vendors..."
            className="pro-search"
          />
          <button className="pro-icon-btn" aria-label="Notifications">
            <FaBell />
          </button>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}>
            <div className="pro-user-avatar">
              {org ? getInitials(org.name) : 'U'}
            </div>
            <FaChevronDown style={{ fontSize: '12px', color: 'var(--pro-text-tertiary)' }} />
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="pro-main-content">
        <Outlet />
      </main>
    </div>
  );
}
