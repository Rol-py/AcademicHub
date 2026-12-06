import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, getToken, setToken as persistToken } from './api.js';

const AuthContext = createContext(null);

function resolvedTheme(theme) {
  if (theme === 'system') {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  return theme === 'light' ? 'light' : 'dark';
}

export function applyTheme(theme = 'system', accent = 'indigo') {
  const resolved = resolvedTheme(theme);
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.accent = accent || 'indigo';
  const meta = document.getElementById('theme-color-meta');
  if (meta) meta.setAttribute('content', resolved === 'dark' ? '#0b0d10' : '#f4f5f8');
  try {
    localStorage.setItem('hub-theme', theme);
    localStorage.setItem('hub-accent', accent || 'indigo');
  } catch (error) {
    // Non-essential: the server still stores the real preference.
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [settings, setSettings] = useState(null);
  const [pushDevices, setPushDevices] = useState(0);
  const [pushConfigured, setPushConfigured] = useState(false);
  const [loading, setLoading] = useState(true);

  const signOutLocal = useCallback(() => {
    persistToken('');
    setUser(null);
    setSettings(null);
    setPushDevices(0);
  }, []);

  const applySession = useCallback((data) => {
    persistToken(data.token);
    setUser(data.user);
    setSettings(data.settings);
    setPushDevices(data.push_devices || 0);
    setPushConfigured(Boolean(data.push_configured));
    applyTheme(data.settings?.theme, data.settings?.accent);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!getToken()) {
        setLoading(false);
        return;
      }
      try {
        const data = await api('/auth/me/');
        if (cancelled) return;
        setUser(data.user);
        setSettings(data.settings);
        setPushDevices(data.push_devices || 0);
        setPushConfigured(Boolean(data.push_configured));
        applyTheme(data.settings?.theme, data.settings?.accent);
      } catch (error) {
        if (!cancelled) signOutLocal();
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [signOutLocal]);

  useEffect(() => {
    function onExpired() {
      signOutLocal();
    }
    window.addEventListener('hub-auth-expired', onExpired);
    return () => window.removeEventListener('hub-auth-expired', onExpired);
  }, [signOutLocal]);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    function onChange() {
      if ((settings?.theme || 'system') === 'system') {
        applyTheme('system', settings?.accent || 'indigo');
      }
    }
    media.addEventListener?.('change', onChange);
    return () => media.removeEventListener?.('change', onChange);
  }, [settings?.theme, settings?.accent]);

  const login = useCallback(async (username, password) => {
    const data = await api('/auth/login/', {
      method: 'POST',
      body: { username, password },
    });
    applySession(data);
    return data;
  }, [applySession]);

  const register = useCallback(async (payload) => {
    const data = await api('/auth/register/', { method: 'POST', body: payload });
    applySession(data);
    return data;
  }, [applySession]);

  const logout = useCallback(async () => {
    try {
      await api('/auth/logout/', { method: 'POST' });
    } catch (error) {
      // Signing out locally is more important than the network acknowledgement.
    }
    signOutLocal();
  }, [signOutLocal]);

  const updateSettings = useCallback(async (patch) => {
    const data = await api('/settings/', { method: 'PATCH', body: patch });
    setSettings(data);
    applyTheme(data.theme, data.accent);
    return data;
  }, []);

  const refreshProfile = useCallback(async () => {
    const data = await api('/auth/me/');
    setUser(data.user);
    setSettings(data.settings);
    setPushDevices(data.push_devices || 0);
    setPushConfigured(Boolean(data.push_configured));
    return data;
  }, []);

  const value = useMemo(
    () => ({
      user,
      settings,
      pushDevices,
      setPushDevices,
      pushConfigured,
      loading,
      login,
      register,
      logout,
      updateSettings,
      refreshProfile,
    }),
    [
      user,
      settings,
      pushDevices,
      pushConfigured,
      loading,
      login,
      register,
      logout,
      updateSettings,
      refreshProfile,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
