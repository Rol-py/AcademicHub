import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './styles.css';

// Apply the last known appearance before React paints, so there is no flash.
try {
  const storedTheme = localStorage.getItem('hub-theme') || 'system';
  const storedAccent = localStorage.getItem('hub-accent') || 'indigo';
  const resolved =
    storedTheme === 'system'
      ? window.matchMedia('(prefers-color-scheme: dark)').matches
        ? 'dark'
        : 'light'
      : storedTheme;
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.accent = storedAccent;
} catch (error) {
  document.documentElement.dataset.theme = 'dark';
  document.documentElement.dataset.accent = 'indigo';
}

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => undefined);
  });
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
