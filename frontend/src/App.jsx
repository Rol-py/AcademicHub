import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AuthProvider, useAuth } from './auth.jsx';
import { PageLoader, ToastProvider, useToast } from './ui.jsx';
import { AuthScreen } from './AuthScreen.jsx';
import { Dock } from './Dock.jsx';
import { InstallPrompt } from './InstallPrompt.jsx';
import Overview from './Overview.jsx';
import Academics from './Academics.jsx';
import Workout from './Workout.jsx';
import Goals from './Goals.jsx';
import Ideas from './Ideas.jsx';
import Money from './Money.jsx';
import Settings from './Settings.jsx';
import { NAV_ITEMS } from './constants.js';
import { useMediaQuery } from './hooks.js';
import { api } from './api.js';
import { detectPlatform, getInstallEvent, onInstallEvent } from './install.js';
import { isStandalone, syncPushSubscription } from './push.js';

const PAGES = {
  overview: Overview,
  academics: Academics,
  workout: Workout,
  goals: Goals,
  ideas: Ideas,
  money: Money,
  settings: Settings,
};

const VALID_ROUTES = new Set(NAV_ITEMS.map((item) => item.id));

function readRoute() {
  const raw = (window.location.hash || '').replace(/^#\/?/, '').trim();
  return VALID_ROUTES.has(raw) ? raw : 'overview';
}

function Workspace() {
  const { user, settings, updateSettings } = useAuth();
  const { push } = useToast();
  const prefersDark = useMediaQuery('(prefers-color-scheme: dark)');
  const [route, setRoute] = useState(readRoute);
  const [visited, setVisited] = useState(() => {
    try {
      const stored = JSON.parse(localStorage.getItem('hub-visited') || '[]');
      return Array.isArray(stored) ? stored.filter((item) => VALID_ROUTES.has(item)) : [];
    } catch (error) {
      return [];
    }
  });
  const [installEvent, setInstallEvent] = useState(() => getInstallEvent());
  const [installed, setInstalled] = useState(() => isStandalone());
  const [installOpen, setInstallOpen] = useState(false);
  const [installBusy, setInstallBusy] = useState(false);
  const promptedRef = useRef(false);

  const resolvedTheme =
    settings?.theme === 'system' ? (prefersDark ? 'dark' : 'light') : settings?.theme || 'dark';

  useEffect(() => {
    function onHashChange() {
      setRoute(readRoute());
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    setVisited((current) => (current.includes(route) ? current : [...current, route]));
  }, [route]);

  useEffect(() => {
    try {
      localStorage.setItem('hub-visited', JSON.stringify(visited));
    } catch (error) {
      // The install invitation is a nicety; storage failure is not fatal.
    }
  }, [visited]);

  useEffect(() => onInstallEvent(setInstallEvent), []);

  useEffect(() => {
    function onInstalled() {
      setInstalled(true);
      setInstallEvent(null);
      setInstallOpen(false);
    }
    window.addEventListener('appinstalled', onInstalled);
    return () => window.removeEventListener('appinstalled', onInstalled);
  }, []);

  // Offer installation once, after the person has explored the workspace.
  useEffect(() => {
    if (!settings || settings.install_prompt_dismissed) return undefined;
    if (installed || installOpen || promptedRef.current) return undefined;
    if (visited.length < 3) return undefined;
    if (!installEvent && detectPlatform() !== 'ios') return undefined;
    const timer = window.setTimeout(() => {
      promptedRef.current = true;
      setInstallOpen(true);
    }, 7000);
    return () => window.clearTimeout(timer);
  }, [settings, installed, installOpen, visited, installEvent]);

  // Ask the server to evaluate due reminders while the workspace is open.
  useEffect(() => {
    if (!settings?.notifications_enabled) return undefined;
    let active = true;

    async function check() {
      if (!active || document.visibilityState !== 'visible') return;
      try {
        await api('/notifications/check/', { method: 'POST' });
      } catch (error) {
        // Reminder checks are best-effort; the app must stay usable offline.
      }
    }

    const first = window.setTimeout(check, 12_000);
    const interval = window.setInterval(check, 5 * 60_000);
    return () => {
      active = false;
      window.clearTimeout(first);
      window.clearInterval(interval);
    };
  }, [settings?.notifications_enabled]);

  useEffect(() => {
    if (!('serviceWorker' in navigator)) return undefined;
    function onMessage(event) {
      if (event.data?.type === 'pushsubscriptionchange') {
        syncPushSubscription();
      }
    }
    navigator.serviceWorker.addEventListener('message', onMessage);
    return () => navigator.serviceWorker.removeEventListener('message', onMessage);
  }, []);

  const navigate = useCallback((id) => {
    if (!VALID_ROUTES.has(id)) return;
    if (readRoute() === id) {
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    window.location.hash = id;
  }, []);

  async function dismissInstall() {
    setInstallOpen(false);
    promptedRef.current = true;
    try {
      await updateSettings({ install_prompt_dismissed: true });
    } catch (error) {
      // The prompt is already closed; a failed preference save is not disruptive.
    }
  }

  async function installApp() {
    setInstallBusy(true);
    try {
      if (installEvent && typeof installEvent.prompt === 'function') {
        await installEvent.prompt();
        const choice = await installEvent.userChoice;
        setInstallEvent(null);
        if (choice?.outcome === 'accepted') {
          setInstalled(true);
          push('Academic Hub is being installed.');
        }
      }
      setInstallOpen(false);
      promptedRef.current = true;
      await updateSettings({ install_prompt_dismissed: true });
    } catch (error) {
      push(error.message || 'The install prompt could not be opened.', 'error');
    } finally {
      setInstallBusy(false);
    }
  }

  async function toggleTheme() {
    try {
      await updateSettings({ theme: resolvedTheme === 'dark' ? 'light' : 'dark' });
    } catch (error) {
      push(error.message, 'error');
    }
  }

  const activeLabel = useMemo(
    () => NAV_ITEMS.find((item) => item.id === route)?.label || 'Overview',
    [route]
  );

  const Page = PAGES[route] || Overview;
  const installInfo = {
    installed,
    canInstall: Boolean(installEvent),
    platform: detectPlatform(),
    onInstall: installApp,
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <Dock
        active={route}
        user={user}
        resolvedTheme={resolvedTheme}
        onToggleTheme={toggleTheme}
      />

      <main className="main" id="main-content" aria-label={activeLabel}>
        <div className="page-frame" key={route}>
          <Page onNavigate={navigate} install={installInfo} />
        </div>
      </main>

      <InstallPrompt
        open={installOpen}
        canInstall={Boolean(installEvent)}
        platform={detectPlatform()}
        onInstall={installApp}
        onClose={dismissInstall}
        busy={installBusy}
      />
    </div>
  );
}

function Gate() {
  const { user, loading } = useAuth();
  if (loading) return <PageLoader />;
  if (!user) return <AuthScreen />;
  return <Workspace />;
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <Gate />
      </ToastProvider>
    </AuthProvider>
  );
}
