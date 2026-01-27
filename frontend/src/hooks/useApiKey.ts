import { useCallback, useEffect, useState } from 'react';

const STORAGE_KEY = 'verifai_api_key';

export function useApiKey() {
  const [apiKey, setApiKeyState] = useState<string | null>(() =>
    typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
  );

  const setApiKey = useCallback((key: string | null) => {
    if (key) localStorage.setItem(STORAGE_KEY, key);
    else localStorage.removeItem(STORAGE_KEY);
    setApiKeyState(key);
  }, []);

  return { apiKey, setApiKey, isAuthenticated: !!apiKey };
}
