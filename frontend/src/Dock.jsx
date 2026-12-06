import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AppMark, Icon } from './icons.jsx';
import { NAV_ITEMS } from './constants.js';
import { initials } from './utils.js';

export function Dock({ active, user, resolvedTheme, onToggleTheme }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef(null);
  const panelRef = useRef(null);
  const activeItem = NAV_ITEMS.find((item) => item.id === active) || NAV_ITEMS[0];

  const close = useCallback((returnFocus = false) => {
    setOpen(false);
    if (returnFocus) {
      // Focus the trigger synchronously: it is always visible, and this keeps
      // focus correct even when animation frames are throttled in a background tab.
      triggerRef.current?.focus({ preventScroll: true });
    }
  }, []);

  // Collapse the panel whenever the workspace moves to another section.
  useEffect(() => {
    setOpen(false);
  }, [active]);

  useEffect(() => {
    if (!open) return undefined;

    function onKey(event) {
      if (event.key === 'Escape') {
        event.preventDefault();
        close(true);
      }
    }

    document.addEventListener('keydown', onKey);
    // Let the arc begin expanding before handing it keyboard focus.
    const timer = window.setTimeout(() => {
      const target =
        panelRef.current?.querySelector('.dock__node.is-active') ||
        panelRef.current?.querySelector('.dock__node');
      target?.focus?.({ preventScroll: true });
    }, 180);

    return () => {
      document.removeEventListener('keydown', onKey);
      window.clearTimeout(timer);
    };
  }, [open, close]);

  function handleSelect(event, id) {
    if (event.metaKey || event.ctrlKey || event.shiftKey) {
      setOpen(false);
      return;
    }
    if (id === active) {
      event.preventDefault();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    // Collapse and hand focus back to the trigger, so keyboard users are never
    // left on a link that has just been hidden inside the collapsed arc.
    close(true);
  }

  return (
    <aside className={`dock${open ? ' is-open' : ''}`} aria-label="Primary navigation">
      <button
        type="button"
        className="dock__scrim"
        aria-label="Close navigation"
        aria-hidden={!open}
        tabIndex={-1}
        onClick={() => close(true)}
      />

      <div className="dock__cluster">
        <div className="dock__utils">
          <button
            type="button"
            className="dock__utility"
            onClick={onToggleTheme}
            aria-label={
              resolvedTheme === 'dark' ? 'Switch to light appearance' : 'Switch to dark appearance'
            }
            title={resolvedTheme === 'dark' ? 'Light appearance' : 'Dark appearance'}
            tabIndex={open ? -1 : 0}
          >
            <Icon name={resolvedTheme === 'dark' ? 'sun' : 'moon'} size={17} />
          </button>
          <a
            className="dock__avatar"
            href="#settings"
            aria-label="Your profile and settings"
            title={user?.display_name || 'Settings'}
            tabIndex={open ? -1 : 0}
          >
            {initials(user?.display_name || user?.username)}
          </a>
        </div>

        <button
          ref={triggerRef}
          type="button"
          className="dock__fab"
          aria-expanded={open}
          aria-controls="dock-arc"
          aria-label={
            open ? 'Close navigation' : `Open navigation. Current section: ${activeItem.label}`
          }
          onClick={() => setOpen((current) => !current)}
        >
          <span className="dock__fab-mark" aria-hidden="true">
            <AppMark size={34} />
          </span>
          <span className="dock__fab-close" aria-hidden="true">
            <Icon name="close" size={22} strokeWidth={2} />
          </span>
        </button>
      </div>

      <nav
        id="dock-arc"
        ref={panelRef}
        className="dock__arc"
        aria-label="Sections"
        aria-hidden={!open}
      >
        <span className="dock__orbit" aria-hidden="true" />
        {NAV_ITEMS.map((item, index) => {
          const isActive = item.id === active;
          return (
            <a
              key={item.id}
              href={`#${item.id}`}
              className={`dock__node${isActive ? ' is-active' : ''}`}
              style={{ '--i': index }}
              aria-current={isActive ? 'page' : undefined}
              aria-label={item.label}
              title={item.label}
              tabIndex={open ? 0 : -1}
              onClick={(event) => handleSelect(event, item.id)}
            >
              <span className="dock__node-icon">
                <Icon name={item.icon} size={21} />
              </span>
              <span className="dock__node-label">{item.label}</span>
              {isActive ? <span className="dock__pulse" aria-hidden="true" /> : null}
            </a>
          );
        })}
      </nav>
    </aside>
  );
}
