import React from 'react';
import { AppMark, Icon } from './icons.jsx';
import { Modal } from './ui.jsx';

const BENEFITS = [
  { icon: 'install', text: 'Opens full-screen, like a native app.' },
  { icon: 'bell', text: 'System notifications for study, class and workout reminders.' },
  { icon: 'refresh', text: 'A calm home screen shortcut that works offline.' },
];

export function InstallPrompt({ open, canInstall, platform, onInstall, onClose, busy }) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Keep Academic Hub close"
      subtitle="Add it to your home screen for a quieter, app-like experience."
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn--ghost" onClick={onClose} disabled={busy}>
            Not now
          </button>
          {canInstall ? (
            <button type="button" className="btn btn--primary" onClick={onInstall} disabled={busy}>
              {busy ? <span className="btn__spinner" /> : <Icon name="install" size={17} />}
              {busy ? 'Opening…' : 'Install app'}
            </button>
          ) : (
            <button type="button" className="btn btn--primary" onClick={onClose} disabled={busy}>
              Got it
            </button>
          )}
        </>
      }
    >
      <div className="install-sheet">
        <div className="install-sheet__mark">
          <AppMark size={62} />
        </div>
        <p className="install-sheet__lead">
          Academic Hub can live on your home screen, with its own icon and system reminders.
          This invitation only appears once.
        </p>
        <ul className="install-sheet__list">
          {BENEFITS.map((item) => (
            <li key={item.text}>
              <span>
                <Icon name={item.icon} size={17} />
              </span>
              {item.text}
            </li>
          ))}
        </ul>
        {!canInstall ? (
          <div className="install-sheet__hint">
            <Icon name={platform === 'ios' ? 'phone' : 'alert'} size={17} />
            <p>
              {platform === 'ios'
                ? 'On iPhone or iPad, open the share menu in Safari and choose “Add to Home Screen”.'
                : 'Use your browser menu and choose “Install app” or “Add to Home screen”.'}
            </p>
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
