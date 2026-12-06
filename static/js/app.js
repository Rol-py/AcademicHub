/* Academic Hub — progressive enhancement for navigation, messages and auth. */
(() => {
  "use strict";

  const body = document.body;
  const sidebar = document.getElementById("sidebar");
  const openButton = document.querySelector("[data-nav-open]");
  const scrim = document.querySelector(".nav-scrim");
  const mobileQuery = window.matchMedia("(max-width: 1023px)");
  let lastFocused = null;

  /* ---------- Navigation: drawer (small) / collapsible rail (wide) ---------- */
  const navIsOpen = () => body.classList.contains("nav-open");

  // The same topbar button opens the drawer on small screens and collapses the
  // labelled sidebar to its icon rail on wide screens.
  const syncNavButton = () => {
    if (!openButton) return;
    if (mobileQuery.matches) {
      openButton.setAttribute("aria-label", "Open navigation");
      openButton.setAttribute("aria-expanded", String(navIsOpen()));
    } else {
      openButton.setAttribute(
        "aria-label",
        body.classList.contains("nav-collapsed") ? "Expand navigation" : "Collapse navigation"
      );
      openButton.setAttribute("aria-expanded", "true");
    }
  };

  const syncSidebarInert = () => {
    if (!sidebar) return;
    sidebar.inert = mobileQuery.matches && !navIsOpen();
  };

  syncSidebarInert();
  syncNavButton();

  const focusableInSidebar = () => {
    if (!sidebar) return [];
    return Array.from(
      sidebar.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )
    ).filter((el) => el.offsetParent !== null);
  };

  function openNav() {
    if (!sidebar) return;
    lastFocused = document.activeElement;
    sidebar.inert = false;
    body.classList.add("nav-open");
    if (scrim) scrim.hidden = false;
    syncNavButton();
    window.setTimeout(() => {
      const [first] = focusableInSidebar();
      if (first) first.focus({ preventScroll: true });
    }, 60);
  }

  function closeNav({ restoreFocus = true } = {}) {
    if (!navIsOpen()) return;
    body.classList.remove("nav-open");
    if (scrim) scrim.hidden = true;
    syncNavButton();
    if (restoreFocus) {
      const target = lastFocused instanceof HTMLElement ? lastFocused : openButton;
      if (target) target.focus();
    }
    syncSidebarInert();
  }

  if (openButton) {
    openButton.addEventListener("click", () => {
      if (mobileQuery.matches) {
        if (navIsOpen()) closeNav();
        else openNav();
        return;
      }

      body.classList.toggle("nav-collapsed");
      document.querySelectorAll(".rail-tooltip.is-visible").forEach((node) => {
        node.classList.remove("is-visible");
      });
      syncNavButton();
    });
  }

  document.querySelectorAll("[data-nav-close]").forEach((element) => {
    element.addEventListener("click", () => closeNav());
  });

  if (scrim) {
    scrim.addEventListener("click", () => closeNav());
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && navIsOpen()) {
      closeNav();
    }
  });

  if (sidebar) {
    sidebar.addEventListener("keydown", (event) => {
      if (event.key !== "Tab" || !navIsOpen() || !mobileQuery.matches) return;

      const focusable = focusableInSidebar();
      if (focusable.length === 0) return;

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
  }

  const handleViewportChange = (event) => {
    if (!event.matches && navIsOpen()) {
      closeNav({ restoreFocus: false });
    }
    syncSidebarInert();
    syncNavButton();
  };

  if (typeof mobileQuery.addEventListener === "function") {
    mobileQuery.addEventListener("change", handleViewportChange);
  } else if (typeof mobileQuery.addListener === "function") {
    mobileQuery.addListener(handleViewportChange);
  }

  /* ---------- Icon-rail tooltips ----------
     A single floating bubble names the hovered or focused rail control. It is
     positioned in script space so it never clips against the scrolling rail. */
  const tooltipTargets = Array.from(document.querySelectorAll("[data-tooltip]"));
  if (tooltipTargets.length) {
    const bubble = document.createElement("div");
    bubble.className = "rail-tooltip";
    bubble.setAttribute("role", "tooltip");
    bubble.setAttribute("aria-hidden", "true");
    document.body.appendChild(bubble);

    let tooltipTarget = null;

    const positionBubble = (target) => {
      const rect = target.getBoundingClientRect();
      const width = bubble.offsetWidth;
      const height = bubble.offsetHeight;
      let left = rect.right + 12;
      if (left + width > window.innerWidth - 8) {
        left = rect.left - width - 12;
      }
      const centered = rect.top + rect.height / 2 - height / 2;
      const top = Math.max(8, Math.min(centered, window.innerHeight - height - 8));
      bubble.style.left = Math.round(Math.max(8, left)) + "px";
      bubble.style.top = Math.round(top) + "px";
    };

    // When the label is already readable the bubble would be redundant; keep it
    // for the icon-only rail and for icon-only controls such as Sign out.
    const hasVisibleLabel = (target) => {
      const label = target.querySelector(".nav-link__label, .brand__text");
      return !!(label && label.getBoundingClientRect().width > 4);
    };

    const showBubble = (target) => {
      if (hasVisibleLabel(target)) {
        hideBubble();
        return;
      }
      tooltipTarget = target;
      bubble.textContent = target.getAttribute("data-tooltip") || "";
      bubble.classList.add("is-visible");
      positionBubble(target);
    };

    const hideBubble = () => {
      tooltipTarget = null;
      bubble.classList.remove("is-visible");
    };

    tooltipTargets.forEach((target) => {
      target.addEventListener("pointerenter", () => showBubble(target));
      target.addEventListener("pointerleave", hideBubble);
      target.addEventListener("focus", () => showBubble(target));
      target.addEventListener("blur", hideBubble);
    });

    const repositionBubble = () => {
      if (tooltipTarget) positionBubble(tooltipTarget);
    };
    window.addEventListener("scroll", repositionBubble, true);
    window.addEventListener("resize", repositionBubble);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") hideBubble();
    });
  }

  /* ---------- Dismissible status messages ---------- */
  document.querySelectorAll("[data-dismissible]").forEach((alert, index) => {
    const dismiss = () => {
      alert.classList.add("is-leaving");
      window.setTimeout(() => alert.remove(), 200);
    };

    const closeButton = alert.querySelector("[data-dismiss]");
    if (closeButton) closeButton.addEventListener("click", dismiss);

    // Only successes clear themselves; warnings and errors stay until dismissed.
    if (alert.classList.contains("alert--success")) {
      window.setTimeout(dismiss, 6000 + index * 400);
    }
  });

  /* ---------- Password visibility ---------- */
  document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    const wrapper = button.closest(".field__password");
    const input = wrapper ? wrapper.querySelector("[data-password-input]") : null;
    if (!input) return;

    button.addEventListener("click", () => {
      const shouldShow = input.type === "password";
      input.type = shouldShow ? "text" : "password";
      button.textContent = shouldShow ? "Hide" : "Show";
      button.setAttribute("aria-pressed", String(shouldShow));
      button.setAttribute("aria-label", shouldShow ? "Hide password" : "Show password");
      input.focus({ preventScroll: true });
    });
  });

  /* ---------- Excel import: chosen file name ---------- */
  document.querySelectorAll("[data-file-input]").forEach((input) => {
    const drop = input.closest(".file-drop");
    const label = drop ? drop.querySelector("[data-file-name]") : null;
    if (!drop || !label) return;

    const placeholder = label.textContent;

    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file) {
        label.textContent = placeholder;
        drop.classList.remove("has-file");
        return;
      }
      label.textContent = file.name;
      drop.classList.add("has-file");
    });
  });

  /* ---------- Auto-submit filter selects ---------- */
  document.querySelectorAll("[data-auto-submit]").forEach((control) => {
    control.addEventListener("change", () => {
      const form = control.form;
      if (!form) return;
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit();
      } else {
        form.submit();
      }
    });
  });

  /* ---------- Import mode: replace acknowledgement ---------- */
  const replaceAck = document.querySelector("[data-replace-ack]");
  const replaceBox = document.querySelector("[data-replace-checkbox]");
  const modeInputs = Array.from(document.querySelectorAll("[data-import-mode]"));

  if (replaceAck && replaceBox && modeInputs.length > 0) {
    const syncAck = () => {
      const replacing = modeInputs.some(
        (input) => input.value === "replace" && input.checked
      );
      replaceAck.classList.toggle("is-muted", !replacing);
      replaceBox.disabled = !replacing;
      if (!replacing) replaceBox.checked = false;
    };

    modeInputs.forEach((input) => input.addEventListener("change", syncAck));
    syncAck();
  }

  /* ---------- Study planner: recurrence fields ---------- */
  const repeatSelect = document.querySelector("[data-repeat-select]");
  const recurrenceFields = Array.from(
    document.querySelectorAll("[data-recurrence-fields]")
  );

  if (repeatSelect && recurrenceFields.length > 0) {
    const syncRecurrence = () => {
      const weekly = repeatSelect.value === "weekly";
      recurrenceFields.forEach((field) => {
        field.hidden = !weekly;
        field.setAttribute("aria-hidden", String(!weekly));
      });
    };

    repeatSelect.addEventListener("change", syncRecurrence);
    syncRecurrence();
  }

  /* ---------- Theme: five colour appearances ---------- */
  const THEME_KEY = "academicHubTheme";
  const root = document.documentElement;
  const systemLight = window.matchMedia("(prefers-color-scheme: light)");

  // Appearance id -> light/dark family, and -> the browser chrome colour.
  const THEME_MODES = {
    dark: "dark",
    light: "light",
    cream: "light",
    azure: "light",
    emerald: "light",
  };
  const THEME_COLORS = {
    dark: "#070b12",
    light: "#f3f5fa",
    cream: "#faf6ef",
    azure: "#eef4ff",
    emerald: "#f0f7f2",
  };

  const isTheme = (value) =>
    typeof value === "string" &&
    Object.prototype.hasOwnProperty.call(THEME_MODES, value);

  const deviceTheme = () => (systemLight.matches ? "light" : "dark");

  // Normalise any stored value (including the retired "system") to an appearance.
  const normaliseTheme = (value) => (isTheme(value) ? value : deviceTheme());

  const themeModeOf = (theme) => THEME_MODES[theme] || "dark";

  const applyTheme = (theme) => {
    root.setAttribute("data-theme", theme);
    root.setAttribute("data-theme-mode", themeModeOf(theme));
    const meta = document.getElementById("theme-color-meta");
    if (meta) {
      meta.setAttribute("content", THEME_COLORS[theme] || "#070b12");
    }
  };

  const readPreference = () => {
    let stored = null;
    try {
      stored = localStorage.getItem(THEME_KEY);
    } catch (error) {
      stored = null;
    }
    return normaliseTheme(
      stored || root.getAttribute("data-theme-preference") || "dark"
    );
  };

  const writePreference = (theme) => {
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch (error) {
      /* Storage disabled: the account value still applies on the next load. */
    }
    root.setAttribute("data-theme-preference", theme);
  };

  const csrfToken = () => {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) return meta.content;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  };

  const saveThemeToServer = (theme, endpoint) => {
    if (!endpoint || typeof window.fetch !== "function") return;
    window.fetch(endpoint, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
      },
      body: JSON.stringify({ theme: theme }),
    }).catch(() => {
      /* The browser copy already applies; the account value catches up later. */
    });
  };

  const syncThemeToggle = (theme) => {
    const mode = themeModeOf(theme);
    const next = mode === "light" ? "dark" : "light";
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      button.setAttribute("aria-label", "Switch to " + next + " theme");
      button.setAttribute("title", "Switch to " + next + " theme");
      button.setAttribute("aria-pressed", String(mode === "dark"));
    });
  };

  const setTheme = (theme, { persist = true } = {}) => {
    const resolved = normaliseTheme(theme);
    if (persist) writePreference(resolved);
    applyTheme(resolved);
    syncThemeToggle(resolved);
    return resolved;
  };

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const mode = root.getAttribute("data-theme-mode") === "light" ? "light" : "dark";
      const next = mode === "light" ? "dark" : "light";
      setTheme(next);
      saveThemeToServer(next, button.getAttribute("data-theme-endpoint"));
    });
  });

  /* Settings → Appearance: preview the choice at once, commit it on submit. */
  const themeForm = document.querySelector("[data-theme-form]");
  if (themeForm) {
    themeForm.querySelectorAll("[data-theme-option]").forEach((input) => {
      input.addEventListener("change", () => {
        if (!input.checked) return;
        setTheme(input.getAttribute("data-theme-value") || "dark", {
          persist: false,
        });
      });
    });
    themeForm.addEventListener("submit", () => {
      const checked = themeForm.querySelector("[data-theme-option]:checked");
      if (checked) {
        writePreference(checked.getAttribute("data-theme-value") || "dark");
      }
    });
  }

  // Reflect whatever the pre-paint script resolved, and label the toggle.
  const initialTheme = isTheme(root.getAttribute("data-theme"))
    ? root.getAttribute("data-theme")
    : readPreference();
  applyTheme(initialTheme);
  syncThemeToggle(initialTheme);

  /* ---------- Progressive web app: service worker ---------- */
  if ("serviceWorker" in navigator && window.isSecureContext) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/service-worker.js").catch(() => {
        /* Registration is best-effort; the app works without it. */
      });
    });
  }
})();
