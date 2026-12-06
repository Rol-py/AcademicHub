import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';
import { Icon } from './icons.jsx';

/* ------------------------------------------------------------------ Modal */

// Several dialogs can overlap (for example a delete confirmation opened from an
// edit form). Locking the page scroll per dialog used to leave `overflow: hidden`
// behind when their lifetimes interleaved, which made the whole app unscrollable.
// A shared counter that only restores scrolling once every dialog has gone keeps
// the page and dialogs reliable in every combination.
const scrollLocks = new Set();

function lockPageScroll(key) {
  scrollLocks.add(key);
  if (scrollLocks.size === 1) {
    document.body.style.overflow = 'hidden';
  }
}

function unlockPageScroll(key) {
  scrollLocks.delete(key);
  if (scrollLocks.size === 0) {
    document.body.style.overflow = '';
  }
}

export function Modal({ open, onClose, title, subtitle, children, footer, size = 'md' }) {
  const cardRef = useRef(null);
  const lockKey = useId();

  useEffect(() => {
    if (!open) return undefined;
    function onKey(event) {
      if (event.key === 'Escape') onClose?.();
    }
    lockPageScroll(lockKey);
    document.addEventListener('keydown', onKey);
    window.setTimeout(() => {
      const focusable = cardRef.current?.querySelector(
        'input, select, textarea, button, [href], [tabindex]:not([tabindex="-1"])'
      );
      focusable?.focus?.();
    }, 30);
    return () => {
      unlockPageScroll(lockKey);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, onClose, lockKey]);

  if (!open) return null;

  return createPortal(
    <div className="modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div
        className={`modal modal--${size}`}
        role="dialog"
        aria-modal="true"
        aria-label={title || 'Dialog'}
        ref={cardRef}
      >
        <header className="modal__head">
          <div>
            {title ? <h2>{title}</h2> : null}
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close dialog">
            <Icon name="close" size={18} />
          </button>
        </header>
        <div className="modal__body">{children}</div>
        {footer ? <footer className="modal__foot">{footer}</footer> : null}
      </div>
    </div>,
    document.body
  );
}

/* ------------------------------------------------------------- Confirmation */

export function useConfirm() {
  const [state, setState] = useState(null);

  const confirm = useCallback(
    (options) =>
      new Promise((resolve) => {
        setState({ ...options, resolve });
      }),
    []
  );

  const finish = (result) => {
    state?.resolve?.(result);
    setState(null);
  };

  const element = (
    <Modal
      open={Boolean(state)}
      onClose={() => finish(false)}
      title={state?.title || 'Are you sure?'}
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn--ghost" onClick={() => finish(false)}>
            Cancel
          </button>
          <button
            type="button"
            className={`btn ${state?.danger ? 'btn--danger' : 'btn--primary'}`}
            onClick={() => finish(true)}
          >
            {state?.confirmLabel || 'Confirm'}
          </button>
        </>
      }
    >
      <p className="muted">{state?.message || 'This action cannot be undone.'}</p>
    </Modal>
  );

  return [confirm, element];
}

/* ----------------------------------------------------------------- Toasts */

const ToastContext = createContext(null);
let toastId = 0;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const remove = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const push = useCallback(
    (message, tone = 'success') => {
      const id = ++toastId;
      setToasts((current) => [...current, { id, message, tone }]);
      window.setTimeout(() => remove(id), 3800);
    },
    [remove]
  );

  const value = useMemo(() => ({ push, remove }), [push, remove]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      {createPortal(
        <div className="toast-stack" aria-live="polite">
          {toasts.map((toast) => (
            <div key={toast.id} className={`toast toast--${toast.tone}`}>
              <span className="toast__dot" />
              <span>{toast.message}</span>
              <button type="button" onClick={() => remove(toast.id)} aria-label="Dismiss">
                <Icon name="close" size={14} />
              </button>
            </div>
          ))}
        </div>,
        document.body
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error('useToast must be used inside ToastProvider');
  return context;
}

/* ------------------------------------------------------------- Form pieces */

export function Field({ label, hint, error, children, className = '' }) {
  return (
    <label className={`field ${className}`}>
      {label ? <span className="field__label">{label}</span> : null}
      {children}
      {error ? <span className="field__error">{error}</span> : hint ? <span className="field__hint">{hint}</span> : null}
    </label>
  );
}

export function InlineError({ children }) {
  if (!children) return null;
  return (
    <div className="inline-error" role="alert">
      <Icon name="alert" size={16} />
      <span>{children}</span>
    </div>
  );
}

export function PageHeader({ eyebrow, title, subtitle, actions }) {
  return (
    <header className="page-head">
      <div className="page-head__copy">
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <h1>{title}</h1>
        {subtitle ? <p className="page-head__sub">{subtitle}</p> : null}
      </div>
      {actions ? <div className="page-head__actions">{actions}</div> : null}
    </header>
  );
}

export function Badge({ children, tone = 'neutral', dot = false }) {
  return (
    <span className={`badge badge--${tone}`}>
      {dot ? <span className="badge__dot" /> : null}
      {children}
    </span>
  );
}

export function EmptyState({ icon = 'spark', title, text, action }) {
  return (
    <div className="empty-state">
      <span className="empty-state__icon">
        <Icon name={icon} size={22} />
      </span>
      <h3>{title}</h3>
      {text ? <p>{text}</p> : null}
      {action ? <div className="empty-state__action">{action}</div> : null}
    </div>
  );
}

export function StatCard({ icon, label, value, hint, tone = 'default' }) {
  return (
    <article className={`stat-card stat-card--${tone}`}>
      <div className="stat-card__top">
        <span className="stat-card__icon">
          <Icon name={icon} size={18} />
        </span>
        <span className="stat-card__label">{label}</span>
      </div>
      <strong className="stat-card__value">{value}</strong>
      {hint ? <span className="stat-card__hint">{hint}</span> : null}
    </article>
  );
}

export function Segmented({ options, value, onChange, label, className = '' }) {
  return (
    <div className={`segmented ${className}`} role="group" aria-label={label || 'Options'}>
      {options.map((option) => {
        const optionValue = typeof option === 'string' ? option : option.value;
        const optionLabel = typeof option === 'string' ? option : option.label;
        return (
          <button
            key={optionValue}
            type="button"
            className={optionValue === value ? 'is-active' : ''}
            onClick={() => onChange(optionValue)}
            aria-pressed={optionValue === value}
          >
            {optionLabel}
          </button>
        );
      })}
    </div>
  );
}

export function ProgressBar({ value, label, tone = 'default' }) {
  const clamped = Math.max(0, Math.min(100, Number(value || 0)));
  return (
    <div className={`progress progress--${tone}`} aria-label={label || 'Progress'}>
      <span style={{ width: `${clamped}%` }} />
    </div>
  );
}

export function LoadingBlock({ rows = 3 }) {
  return (
    <div className="loading-block" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <span key={index} className="loading-block__row" style={{ width: `${92 - index * 12}%` }} />
      ))}
    </div>
  );
}

export function PageLoader() {
  return (
    <div className="page-loader">
      <span className="page-loader__ring" />
      <p>Loading your workspace…</p>
    </div>
  );
}

export function DataError({ message, onRetry, title = 'This section could not load' }) {
  return (
    <div className="data-error" role="alert">
      <span className="data-error__icon">
        <Icon name="alert" size={20} />
      </span>
      <div>
        <h3>{title}</h3>
        <p>{message || 'Check your connection and try again.'}</p>
      </div>
      {onRetry ? (
        <button type="button" className="btn btn--soft" onClick={() => onRetry()}>
          <Icon name="refresh" size={16} />
          Retry
        </button>
      ) : null}
    </div>
  );
}
