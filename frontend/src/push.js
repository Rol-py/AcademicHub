import { api } from './api.js';

export function pushSupported() {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

export function isStandalone() {
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    window.navigator.standalone === true
  );
}

export async function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return null;
  if (!import.meta.env.PROD && !['8000', '80', '443'].includes(window.location.port)) {
    return null;
  }
  const registration = await navigator.serviceWorker.register('/sw.js');
  return navigator.serviceWorker.ready;
}

export async function existingSubscription() {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration();
  if (!registration) return null;
  return registration.pushManager.getSubscription();
}

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = window.atob(base64);
  const output = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) output[i] = raw.charCodeAt(i);
  return output;
}

export async function enablePush(vapidPublicKey) {
  if (!pushSupported()) {
    throw new Error('This browser does not support Web Push notifications.');
  }
  if (!vapidPublicKey) {
    throw new Error('The server has not been configured with Web Push keys.');
  }
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    throw new Error('Notification permission was not granted.');
  }
  const registration = await registerServiceWorker();
  if (!registration) throw new Error('The service worker is not available.');

  let subscription = await registration.pushManager.getSubscription();
  if (!subscription) {
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
    });
  }
  await api('/notifications/subscribe/', {
    method: 'POST',
    body: subscription.toJSON(),
  });
  return subscription;
}

export async function disablePush() {
  const subscription = await existingSubscription();
  if (subscription) {
    await api('/notifications/unsubscribe/', {
      method: 'POST',
      body: { endpoint: subscription.endpoint },
    }).catch(() => undefined);
    await subscription.unsubscribe();
  }
  return true;
}

/** Re-register an existing browser subscription with the backend after login. */
export async function syncPushSubscription() {
  if (!pushSupported() || !import.meta.env.PROD) return false;
  try {
    const registration = await navigator.serviceWorker.getRegistration();
    if (!registration) return false;
    const subscription = await registration.pushManager.getSubscription();
    if (!subscription) return false;
    await api('/notifications/subscribe/', {
      method: 'POST',
      body: subscription.toJSON(),
    });
    return true;
  } catch (error) {
    return false;
  }
}

export function notificationPermission() {
  if (!('Notification' in window)) return 'unsupported';
  return Notification.permission;
}
