import React, { useEffect, useMemo, useState } from 'react';
import { api } from './api.js';
import { useAuth } from './auth.jsx';
import { useResource } from './hooks.js';
import {
  Badge,
  DataError,
  InlineError,
  LoadingBlock,
  PageHeader,
  useConfirm,
  useToast,
} from './ui.jsx';
import { Icon } from './icons.jsx';
import { ACCENT_OPTIONS, THEME_OPTIONS } from './constants.js';
import {
  disablePush,
  enablePush,
  isStandalone,
  notificationPermission,
  pushSupported,
} from './push.js';
import { formatDateTime, initials } from './utils.js';

function Toggle({ checked, onChange, disabled, label }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={`toggle${checked ? ' is-on' : ''}`}
      onClick={() => onChange(!checked)}
      disabled={disabled}
    >
      <span className="toggle__thumb" />
    </button>
  );
}

export default function Settings({ install }) {
  const {
    user,
    settings,
    updateSettings,
    logout,
    pushDevices,
    setPushDevices,
    pushConfigured,
    refreshProfile,
  } = useAuth();
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const configRes = useResource('/notifications/config/');

  const [permission, setPermission] = useState(() => notificationPermission());
  const [saving, setSaving] = useState('');
  const [pushBusy, setPushBusy] = useState(false);
  const [testBusy, setTestBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [reminderTime, setReminderTime] = useState('18:00');

  useEffect(() => {
    if (settings?.workout_reminder_time) {
      setReminderTime(String(settings.workout_reminder_time).slice(0, 5));
    }
  }, [settings?.workout_reminder_time]);

  const config = configRes.data;
  const supported = pushSupported();
  const secure = typeof window === 'undefined' ? true : window.isSecureContext;
  const installed = install?.installed ?? isStandalone();
  const devices = pushDevices;
  const vapidKey = config?.vapid_public_key || '';
  const configured = config?.push_configured ?? pushConfigured;

  const permissionLabel = useMemo(() => {
    if (!supported) return 'Not supported on this browser';
    if (permission === 'granted') return 'Allowed on this device';
    if (permission === 'denied') return 'Blocked in browser settings';
    return 'Not requested yet';
  }, [permission, supported]);

  async function patchSettings(patch, label) {
    const key = Object.keys(patch)[0] || 'settings';
    setSaving(key);
    setNotice(null);
    try {
      await updateSettings(patch);
      if (label) push(label);
    } catch (error) {
      setNotice({ tone: 'error', text: error.message });
    } finally {
      setSaving('');
    }
  }

  async function handleEnable() {
    setPushBusy(true);
    setNotice(null);
    try {
      await enablePush(vapidKey);
      setPermission(notificationPermission());
      const profile = await refreshProfile();
      setPushDevices(profile.push_devices || 0);
      setNotice({ tone: 'success', text: 'This device is ready for system notifications.' });
      push('Notifications enabled on this device.');
    } catch (error) {
      setNotice({ tone: 'error', text: error.message });
    } finally {
      setPushBusy(false);
    }
  }

  async function handleDisable() {
    setPushBusy(true);
    setNotice(null);
    try {
      await disablePush();
      const profile = await refreshProfile();
      setPushDevices(profile.push_devices || 0);
      setPermission(notificationPermission());
      setNotice({ tone: 'success', text: 'This device will no longer receive system notifications.' });
      push('Notifications turned off for this device.');
    } catch (error) {
      setNotice({ tone: 'error', text: error.message });
    } finally {
      setPushBusy(false);
    }
  }

  async function handleTest() {
    setTestBusy(true);
    setNotice(null);
    try {
      await api('/notifications/test/', { method: 'POST' });
      setNotice({ tone: 'success', text: 'Test notification sent. Check your notification shade.' });
      push('Test notification sent.');
    } catch (error) {
      setNotice({ tone: 'error', text: error.message });
    } finally {
      setTestBusy(false);
    }
  }

  async function commitReminder() {
    if (!reminderTime || reminderTime === String(settings?.workout_reminder_time || '').slice(0, 5)) return;
    await patchSettings({ workout_reminder_time: reminderTime }, 'Workout reminder time saved.');
  }

  async function handleSignOut() {
    const ok = await confirm({
      title: 'Sign out of Academic Hub?',
      message: 'Your records stay safely on the server and will be here when you return.',
      confirmLabel: 'Sign out',
    });
    if (!ok) return;
    await logout();
  }

  if (!settings) {
    return (
      <div className="page">
        <PageHeader eyebrow="Settings" title="Make it yours" />
        <div className="card">
          <LoadingBlock rows={5} />
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Settings"
        title="Make it yours"
        subtitle="Appearance, system notifications and the small preferences that make the workspace feel right."
        actions={
          <button type="button" className="btn btn--ghost" onClick={handleSignOut}>
            <Icon name="logout" size={17} />
            Sign out
          </button>
        }
      />

      <div className="settings-grid">
        <section className="card settings-card">
          <header className="card-head">
            <div>
              <p className="eyebrow">Appearance</p>
              <h2>Light, dark or follow your device</h2>
              <p className="card-head__sub">Your choice is stored on the server and applied before the app paints.</p>
            </div>
          </header>

          <div className="theme-choices">
            {THEME_OPTIONS.map((option) => (
              <button
                key={option.value}
                type="button"
                className={`theme-choice${settings.theme === option.value ? ' is-active' : ''}`}
                onClick={() => patchSettings({ theme: option.value })}
                disabled={Boolean(saving)}
              >
                <span className={`theme-choice__preview theme-choice__preview--${option.value}`}>
                  <span className="theme-choice__bar" />
                  <span className="theme-choice__line" />
                  <span className="theme-choice__line theme-choice__line--short" />
                </span>
                <span className="theme-choice__label">
                  <Icon name={option.icon} size={16} />
                  {option.label}
                </span>
                {settings.theme === option.value ? (
                  <span className="theme-choice__check">
                    <Icon name="check" size={13} />
                  </span>
                ) : null}
              </button>
            ))}
          </div>

          <div className="settings-block">
            <div className="settings-block__head">
              <div>
                <h3>Accent colour</h3>
                <p>Used for highlights, charts and the active navigation item.</p>
              </div>
              <span className="settings-block__value">{ACCENT_OPTIONS.find((item) => item.value === settings.accent)?.label}</span>
            </div>
            <div className="accent-choices">
              {ACCENT_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  className={`accent-choice${settings.accent === option.value ? ' is-active' : ''}`}
                  style={{ '--swatch': option.color }}
                  onClick={() => patchSettings({ accent: option.value })}
                  disabled={Boolean(saving)}
                  aria-label={`Use ${option.label} accent`}
                  aria-pressed={settings.accent === option.value}
                >
                  <span className="accent-choice__swatch">
                    {settings.accent === option.value ? <Icon name="check" size={14} /> : null}
                  </span>
                  <span>{option.label}</span>
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="card settings-card">
          <header className="card-head">
            <div>
              <p className="eyebrow">Notifications</p>
              <h2>System reminders, not an inbox</h2>
              <p className="card-head__sub">
                Reminders arrive in your device notification shade through Web Push. There is no
                in-app notification feed.
              </p>
            </div>
            <Badge tone={devices > 0 ? 'success' : 'neutral'} dot>
              {devices > 0 ? `${devices} ${devices === 1 ? 'device' : 'devices'}` : 'No device'}
            </Badge>
          </header>

          {configRes.error ? (
            <DataError message={configRes.error} onRetry={configRes.reload} />
          ) : !config ? (
            <LoadingBlock rows={3} />
          ) : (
            <>
              <div className="push-status">
                <div className="push-status__row">
                  <span className="push-status__icon">
                    <Icon name={permission === 'granted' ? 'bell' : 'alert'} size={19} />
                  </span>
                  <div>
                    <strong>{permissionLabel}</strong>
                    <span>{configured ? 'Server push keys are configured.' : 'Server push keys are missing.'}</span>
                  </div>
                  <Badge tone={permission === 'granted' ? 'success' : permission === 'denied' ? 'danger' : 'neutral'}>
                    {permission === 'granted' ? 'Granted' : permission === 'denied' ? 'Blocked' : 'Not set'}
                  </Badge>
                </div>

                {!secure ? (
                  <div className="callout callout--warning">
                    <Icon name="alert" size={18} />
                    <p>
                      System notifications need HTTPS (or localhost). Open the installed app from a
                      secure address to enable them.
                    </p>
                  </div>
                ) : null}

                {!supported ? (
                  <div className="callout callout--warning">
                    <Icon name="alert" size={18} />
                    <p>This browser does not support Web Push. Try Chrome on Android or a recent desktop browser.</p>
                  </div>
                ) : null}

                {!configured ? (
                  <div className="callout callout--warning">
                    <Icon name="alert" size={18} />
                    <p>Push is not configured on the server yet. Add VAPID keys to the environment to enable it.</p>
                  </div>
                ) : null}

                <div className="push-actions">
                  {devices > 0 ? (
                    <>
                      <button type="button" className="btn btn--primary" onClick={handleTest} disabled={testBusy || pushBusy}>
                        {testBusy ? <span className="btn__spinner" /> : <Icon name="bell" size={16} />}
                        Send test notification
                      </button>
                      <button type="button" className="btn btn--ghost" onClick={handleDisable} disabled={pushBusy}>
                        Turn off this device
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      className="btn btn--primary"
                      onClick={handleEnable}
                      disabled={pushBusy || !supported || !configured || permission === 'denied'}
                    >
                      {pushBusy ? <span className="btn__spinner" /> : <Icon name="bell" size={16} />}
                      Enable notifications on this device
                    </button>
                  )}
                </div>

                {permission === 'denied' ? (
                  <p className="field__hint">
                    Notifications are blocked for this site. Allow them in your browser’s site
                    settings, then try again.
                  </p>
                ) : null}
              </div>

              <div className="settings-block">
                <div className="settings-block__head">
                  <div>
                    <h3>Reminder types</h3>
                    <p>Choose which reminders are allowed to reach your devices.</p>
                  </div>
                </div>

                <div className="setting-rows">
                  <div className="setting-row">
                    <div>
                      <strong>All notifications</strong>
                      <span>Master switch for every reminder below.</span>
                    </div>
                    <Toggle
                      checked={settings.notifications_enabled}
                      onChange={(value) => patchSettings({ notifications_enabled: value }, value ? 'Notifications resumed.' : 'Notifications paused.')}
                      label="All notifications"
                      disabled={Boolean(saving)}
                    />
                  </div>
                  {[
                    { key: 'study_notifications', title: 'Study sessions', text: 'Ten minutes before a planned study block, and when it ends.' },
                    { key: 'lecture_notifications', title: 'Lectures and tutorials', text: 'Shortly before a class on your official timetable.' },
                    { key: 'task_notifications', title: 'Outstanding tasks', text: 'A morning nudge when tasks are due or overdue.' },
                    { key: 'workout_notifications', title: 'Workout reminders', text: 'A gentle reminder when no workout is recorded for the day.' },
                  ].map((row) => (
                    <div key={row.key} className={`setting-row${settings.notifications_enabled ? '' : ' is-muted'}`}>
                      <div>
                        <strong>{row.title}</strong>
                        <span>{row.text}</span>
                      </div>
                      <Toggle
                        checked={settings[row.key]}
                        onChange={(value) => patchSettings({ [row.key]: value })}
                        label={row.title}
                        disabled={Boolean(saving) || !settings.notifications_enabled}
                      />
                    </div>
                  ))}
                  <div className={`setting-row${settings.notifications_enabled && settings.workout_notifications ? '' : ' is-muted'}`}>
                    <div>
                      <strong>Workout reminder time</strong>
                      <span>A reminder is sent if the day is still unrecorded.</span>
                    </div>
                    <input
                      type="time"
                      className="setting-row__time"
                      value={reminderTime}
                      onChange={(event) => setReminderTime(event.target.value)}
                      onBlur={commitReminder}
                      disabled={!settings.notifications_enabled || !settings.workout_notifications || Boolean(saving)}
                    />
                  </div>
                </div>
              </div>

              {notice ? (
                <div className={`notice notice--${notice.tone}`}>
                  <Icon name={notice.tone === 'error' ? 'alert' : 'check'} size={17} />
                  <span>{notice.text}</span>
                </div>
              ) : null}
            </>
          )}
        </section>

        <section className="card settings-card">
          <header className="card-head">
            <div>
              <p className="eyebrow">Install</p>
              <h2>Home screen app</h2>
              <p className="card-head__sub">
                Academic Hub installs as a Progressive Web App with its own icon and offline shell.
              </p>
            </div>
            <Badge tone={installed ? 'success' : 'neutral'} dot>
              {installed ? 'Installed' : 'Not installed'}
            </Badge>
          </header>

          {installed ? (
            <div className="install-status">
              <span className="install-status__mark">
                <Icon name="check" size={22} />
              </span>
              <div>
                <strong>You are using the installed app</strong>
                <p>System notifications can be enabled above. The app shell is available offline.</p>
              </div>
            </div>
          ) : (
            <div className="install-status">
              <span className="install-status__mark install-status__mark--soft">
                <Icon name="install" size={22} />
              </span>
              <div>
                <strong>Add Academic Hub to your home screen</strong>
                <p>
                  {install?.canInstall
                    ? 'Install for a full-screen experience and system notifications.'
                    : install?.platform === 'ios'
                      ? 'Use Safari’s share menu and choose “Add to Home Screen”.'
                      : 'Use your browser menu and choose “Install app” or “Add to Home screen”.'}
                </p>
              </div>
              {install?.canInstall ? (
                <button type="button" className="btn btn--soft" onClick={install.onInstall}>
                  <Icon name="install" size={16} />
                  Install
                </button>
              ) : null}
            </div>
          )}
        </section>

        <section className="card settings-card">
          <header className="card-head">
            <div>
              <p className="eyebrow">Account</p>
              <h2>Your workspace</h2>
              <p className="card-head__sub">This account owns every record in the workspace.</p>
            </div>
          </header>

          <div className="account-card">
            <span className="account-card__avatar">{initials(user?.display_name || user?.username)}</span>
            <div>
              <strong>{user?.display_name || user?.username}</strong>
              <span>@{user?.username}</span>
            </div>
            <button type="button" className="btn btn--ghost" onClick={handleSignOut}>
              <Icon name="logout" size={16} />
              Sign out
            </button>
          </div>

          <div className="about-grid">
            <div>
              <span className="mini-label">Workspace</span>
              <strong>Academic Hub</strong>
              <small>Personal management workspace</small>
            </div>
            <div>
              <span className="mini-label">Data</span>
              <strong>Own server</strong>
              <small>Your records stay private</small>
            </div>
            <div>
              <span className="mini-label">Theme</span>
              <strong>{THEME_OPTIONS.find((item) => item.value === settings.theme)?.label}</strong>
              <small>{ACCENT_OPTIONS.find((item) => item.value === settings.accent)?.label} accent</small>
            </div>
          </div>
        </section>
      </div>

      {confirmElement}
    </div>
  );
}
