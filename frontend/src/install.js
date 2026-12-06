let deferredEvent = null;
const listeners = new Set();

function emit() {
  listeners.forEach((listener) => {
    try {
      listener(deferredEvent);
    } catch (error) {
      // A listener should never break the install flow.
    }
  });
}

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    deferredEvent = event;
    emit();
  });
  window.addEventListener('appinstalled', () => {
    deferredEvent = null;
    emit();
  });
}

export function getInstallEvent() {
  return deferredEvent;
}

export function onInstallEvent(listener) {
  listeners.add(listener);
  listener(deferredEvent);
  return () => listeners.delete(listener);
}

export function detectPlatform() {
  if (typeof navigator === 'undefined') return 'other';
  const ua = navigator.userAgent || '';
  const isIOS =
    /iPad|iPhone|iPod/.test(ua) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (isIOS) return 'ios';
  if (/Android/.test(ua)) return 'android';
  return 'other';
}
