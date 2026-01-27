const API_BASE = '/api/v1';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function getApiKey(): string | null {
  return localStorage.getItem('verifai_api_key');
}

// Helper to add timeout to fetch
function fetchWithTimeout(url: string, options: RequestInit, timeoutMs = 30000): Promise<Response> {
  return Promise.race([
    fetch(url, options),
    new Promise<Response>((_, reject) =>
      setTimeout(() => reject(new Error('Request timeout')), timeoutMs)
    ),
  ]);
}

// Simple request cache to prevent duplicate requests
const requestCache = new Map<string, { data: unknown; timestamp: number }>();
const CACHE_TTL = 5000; // 5 seconds cache for GET requests

async function request<T>(
  path: string,
  options: RequestInit & { apiKey?: string | null } = {}
): Promise<T> {
  const { apiKey: explicitKey, ...init } = options;
  const key = explicitKey ?? getApiKey();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(init.headers as Record<string, string>),
  };
  if (key) headers['X-API-Key'] = key;

  // Check cache for GET requests
  const isGet = !init.method || init.method === 'GET';
  const cacheKey = `${path}:${key || 'no-key'}`;
  if (isGet) {
    const cached = requestCache.get(cacheKey);
    if (cached && Date.now() - cached.timestamp < CACHE_TTL) {
      return cached.data as T;
    }
  }

  let res: Response;
  try {
    res = await fetchWithTimeout(`${API_BASE}${path}`, { ...init, headers }, 30000);
  } catch (err) {
    if (err instanceof Error && err.message === 'Request timeout') {
      throw new ApiError('Request timed out. Please check your connection and try again.', 408);
    }
    throw new ApiError(err instanceof Error ? err.message : 'Network error', 0);
  }

  const text = await res.text();
  let data: unknown;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    throw new Error(res.ok ? 'Invalid response' : text || res.statusText);
  }

  if (!res.ok) {
    const d = data as { detail?: string | { msg?: string }[]; error?: string; details?: { field?: string; message?: string }[] };
    let msg: string;
    if (typeof d?.detail === 'string') {
      msg = d.detail;
    } else if (typeof d?.error === 'string') {
      msg = d.error;
    } else if (Array.isArray(d?.details) && d.details.length > 0) {
      const first = d.details[0];
      msg = first?.message
        ? (first.field ? `${first.field}: ${first.message}` : String(first.message))
        : 'Validation error';
    } else if (d?.detail && typeof d.detail === 'object' && Array.isArray(d.detail)) {
      const first = (d.detail as { msg?: string; loc?: unknown[] })[0];
      msg = first?.msg ?? 'Validation error';
    } else if (typeof (d?.detail as { msg?: string })?.msg === 'string') {
      msg = (d.detail as { msg: string }).msg;
    } else {
      msg = res.statusText || 'Request failed';
    }
    throw new ApiError(msg, res.status);
  }

  return data as T;
}

export const api = {
  health: () => fetch('/health').then((r) => r.json()) as Promise<{ status: string; app: string; version: string }>,

  auth: {
    signup: (body: { email: string; password: string; name: string }) =>
      request<{ api_key: string; organization: { id: string; name: string; email: string } }>('/auth/signup', {
        method: 'POST',
        body: JSON.stringify(body),
        apiKey: null,
      }),
    login: (body: { email: string; password: string }) =>
      request<{ api_key: string; organization: { id: string; name: string; email: string } }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(body),
        apiKey: null,
      }),
  },

  orgs: {
    create: (body: { name: string; email: string }) =>
      request<{ id: string; name: string; email: string; api_key: string }>('/organizations', {
        method: 'POST',
        body: JSON.stringify(body),
        apiKey: null,
      }),
    me: () => request<{ id: string; name: string; email: string; api_key: string }>('/organizations/me'),
  },

  invoices: {
    upload: async (file: File) => {
      const key = getApiKey();
      if (!key) throw new Error('API key required');
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(`${API_BASE}/invoices/upload`, {
        method: 'POST',
        headers: { 'X-API-Key': key },
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? res.statusText);
      return data;
    },
    list: (params?: { status?: string; page?: number; page_size?: number }) => {
      const q = new URLSearchParams();
      if (params?.status) q.set('status', params.status);
      if (params?.page) q.set('page', String(params.page));
      if (params?.page_size) q.set('page_size', String(params.page_size));
      const query = q.toString();
      return request<{ invoices: unknown[]; total: number; page: number; page_size: number }>(
        `/invoices${query ? `?${query}` : ''}`
      );
    },
    get: (id: string) => request<import('./types').InvoiceDetail>(`/invoices/${id}`),
    logs: (id: string) => request<import('./types').ProcessingLog[]>(`/invoices/${id}/logs`),
    delete: (id: string) => request<{ success: boolean; message: string }>(`/invoices/${id}`, { method: 'DELETE' }),
  },

  vendors: {
    list: (params?: { page?: number; page_size?: number }) => {
      const q = new URLSearchParams();
      if (params?.page) q.set('page', String(params.page));
      if (params?.page_size) q.set('page_size', String(params.page_size));
      const query = q.toString();
      return request<import('./types').Vendor[]>(`/vendors${query ? `?${query}` : ''}`);
    },
    get: (id: string) => request<import('./types').Vendor>(`/vendors/${id}`),
    whitelist: (id: string, whitelist: boolean) =>
      request<{ success: boolean; message: string }>(`/vendors/${id}/whitelist?whitelist=${whitelist}`, {
        method: 'PATCH',
      }),
    blacklist: (id: string, blacklist: boolean) =>
      request<{ success: boolean; message: string }>(`/vendors/${id}/blacklist?blacklist=${blacklist}`, {
        method: 'PATCH',
      }),
  },

  webhooks: {
    list: () => request<import('./types').Webhook[]>('/webhooks'),
    create: (body: import('./types').WebhookCreate) =>
      request<import('./types').Webhook>('/webhooks', { method: 'POST', body: JSON.stringify(body) }),
    delete: (id: string) =>
      request<{ success: boolean; message: string }>(`/webhooks/${id}`, { method: 'DELETE' }),
  },
};
