/* Academic Hub — Web Push subscription helper for the devices page. */
(() => {
  "use strict";

  const panel = document.querySelector("[data-push-setup]");
  if (!panel) return;

  const statusEl = panel.querySelector("[data-push-status]");
  const messageEl = panel.querySelector("[data-push-message]");
  const enableBtn = panel.querySelector("[data-push-enable]");
  const disableBtn = panel.querySelector("[data-push-disable]");

  const urls = {
    subscribe: panel.dataset.subscribeUrl,
    unsubscribe: panel.dataset.unsubscribeUrl,
    vapid: panel.dataset.vapidUrl,
  };
  const ready = panel.dataset.ready === "true";

  const setStatus = (text, tone) => {
    if (!statusEl) return;
    statusEl.textContent = text;
    statusEl.classList.remove("pill--success", "pill--warning", "pill--quiet");
    statusEl.classList.add(tone || "pill--quiet");
  };

  const setMessage = (text, isError) => {
    if (!messageEl) return;
    messageEl.textContent = text || "";
    messageEl.classList.toggle("is-error", Boolean(isError));
  };

  const readCookie = (name) => {
    const match = document.cookie.match(new RegExp("(^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : "";
  };

  const urlBase64ToUint8Array = (base64) => {
    const padding = "=".repeat((4 - (base64.length % 4)) % 4);
    const normalised = (base64 + padding).replace(/-/g, "+").replace(/_/g, "/");
    const raw = window.atob(normalised);
    const output = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i += 1) output[i] = raw.charCodeAt(i);
    return output;
  };

  const postJson = (url, body) =>
    fetch(url, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": readCookie("csrftoken"),
      },
      body: JSON.stringify(body),
    });

  const syncButtons = (subscribed) => {
    if (enableBtn) enableBtn.hidden = subscribed;
    if (disableBtn) disableBtn.hidden = !subscribed;
  };

  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    setStatus("Not supported", "pill--warning");
    setMessage("This browser does not support Web Push. Try Chrome or Edge on Windows, or Chrome on Android.", true);
    if (enableBtn) enableBtn.disabled = true;
    return;
  }

  if (!ready) {
    setStatus("Server not configured", "pill--warning");
    if (enableBtn) enableBtn.disabled = true;
    return;
  }

  const getRegistration = async () => {
    const existing = await navigator.serviceWorker.getRegistration("/");
    if (existing) return existing;
    return navigator.serviceWorker.register("/service-worker.js");
  };

  const refresh = async () => {
    try {
      const registration = await navigator.serviceWorker.getRegistration("/");
      const subscription = registration ? await registration.pushManager.getSubscription() : null;
      const subscribed = Boolean(subscription);
      syncButtons(subscribed);
      if (subscribed) {
        setStatus("Subscribed", "pill--success");
      } else if (Notification.permission === "denied") {
        setStatus("Blocked", "pill--warning");
        setMessage("Notifications are blocked for this site. Allow them in the browser's site settings, then reload.", true);
      } else {
        setStatus("Not subscribed", "pill--quiet");
      }
    } catch (error) {
      setStatus("Unknown", "pill--warning");
    }
  };

  const enable = async () => {
    setMessage("");
    try {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setStatus("Blocked", "pill--warning");
        setMessage("Permission was not granted, so nothing can be pushed to this device.", true);
        return;
      }

      const registration = await getRegistration();
      await navigator.serviceWorker.ready;

      let key = panel.dataset.vapidKey;
      if (!key) {
        const response = await fetch(urls.vapid, { credentials: "include" });
        const data = await response.json();
        key = data.key;
      }
      if (!key) {
        setMessage("The server has no public VAPID key, so subscribing is not possible yet.", true);
        return;
      }

      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(key),
      });

      const response = await postJson(urls.subscribe, subscription.toJSON());
      if (!response.ok) throw new Error("The server rejected the subscription.");

      setStatus("Subscribed", "pill--success");
      setMessage("This device is subscribed. The server will push reminders as they come due.");
      syncButtons(true);
    } catch (error) {
      setMessage(error.message || "Could not subscribe this device.", true);
      setStatus("Failed", "pill--warning");
    }
  };

  const disable = async () => {
    setMessage("");
    try {
      const registration = await navigator.serviceWorker.getRegistration("/");
      const subscription = registration ? await registration.pushManager.getSubscription() : null;
      if (subscription) {
        const endpoint = subscription.endpoint;
        await subscription.unsubscribe();
        await postJson(urls.unsubscribe, { endpoint });
      }
      setStatus("Not subscribed", "pill--quiet");
      setMessage("This device will no longer receive push notifications.");
      syncButtons(false);
    } catch (error) {
      setMessage("Could not unsubscribe this device.", true);
    }
  };

  if (enableBtn) enableBtn.addEventListener("click", enable);
  if (disableBtn) disableBtn.addEventListener("click", disable);

  refresh();
})();
