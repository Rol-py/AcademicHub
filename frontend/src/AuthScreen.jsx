import React, { useState } from 'react';
import { AppMark, Icon } from './icons.jsx';
import { Field, InlineError } from './ui.jsx';
import { useAuth } from './auth.jsx';

const HIGHLIGHTS = [
  { icon: 'academics', title: 'Academics in one calm place', text: 'Official timetable, personal study sessions and semester folders.' },
  { icon: 'flame', title: 'A workout rhythm you can see', text: 'A monthly calendar, activities and honest consistency.' },
  { icon: 'target', title: 'Goals and ideas that move', text: 'Capture a thought, turn it into a goal, celebrate the finish.' },
  { icon: 'wallet', title: 'Money without the noise', text: 'Opening balance, income and expenses in Tanzanian shillings.' },
];

export function AuthScreen() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ first_name: '', username: '', password: '', confirm: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const isRegister = mode === 'register';

  function update(name, value) {
    setForm((current) => ({ ...current, [name]: value }));
  }

  function switchMode(next) {
    setMode(next);
    setError('');
    setForm((current) => ({ ...current, password: '', confirm: '' }));
  }

  async function submit(event) {
    event.preventDefault();
    setError('');
    if (!form.username.trim()) {
      setError('Enter your username.');
      return;
    }
    if (!form.password) {
      setError('Enter your password.');
      return;
    }
    if (isRegister && form.password.length < 8) {
      setError('Use a password of at least 8 characters.');
      return;
    }
    if (isRegister && form.password !== form.confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      if (isRegister) {
        await register({
          first_name: form.first_name.trim(),
          username: form.username.trim(),
          password: form.password,
        });
      } else {
        await login(form.username.trim(), form.password);
      }
    } catch (err) {
      setError(err.message || 'Could not sign in. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <section className="auth__brand">
        <div className="auth__orb auth__orb--one" aria-hidden="true" />
        <div className="auth__orb auth__orb--two" aria-hidden="true" />
        <div className="auth__brand-top">
          <AppMark size={46} />
          <div>
            <strong>Academic Hub</strong>
            <span>Your personal workspace</span>
          </div>
        </div>

        <div className="auth__brand-copy">
          <p className="eyebrow">A quieter way to keep it together</p>
          <h1>
            Everything that matters,
            <br />
            in one considered place.
          </h1>
          <p>
            Academics, workouts, goals, ideas and money — designed to stay out of your way
            while keeping the whole picture close.
          </p>
        </div>

        <ul className="auth__highlights">
          {HIGHLIGHTS.map((item) => (
            <li key={item.title}>
              <span className="auth__highlight-icon">
                <Icon name={item.icon} size={18} />
              </span>
              <div>
                <strong>{item.title}</strong>
                <span>{item.text}</span>
              </div>
            </li>
          ))}
        </ul>

        <p className="auth__footnote">
          <Icon name="shield" size={14} />
          Private by default. Your records belong to you.
        </p>
      </section>

      <section className="auth__panel">
        <div className="auth__card">
          <header className="auth__card-head">
            <span className="auth__eyebrow">{isRegister ? 'Create your space' : 'Welcome back'}</span>
            <h2>{isRegister ? 'Start your workspace' : 'Sign in to continue'}</h2>
            <p>
              {isRegister
                ? 'A few details and your personal hub is ready.'
                : 'Use the account you already use for Academic Hub.'}
            </p>
          </header>

          <form className="auth__form" onSubmit={submit} noValidate>
            {isRegister ? (
              <Field label="First name" hint="Optional — used to greet you.">
                <input
                  type="text"
                  value={form.first_name}
                  onChange={(event) => update('first_name', event.target.value)}
                  autoComplete="given-name"
                  maxLength={150}
                  placeholder="e.g. Amina"
                />
              </Field>
            ) : null}

            <Field label="Username">
              <input
                type="text"
                value={form.username}
                onChange={(event) => update('username', event.target.value)}
                autoComplete="username"
                autoCapitalize="none"
                spellCheck="false"
                maxLength={150}
                placeholder="your username"
                required
              />
            </Field>

            <Field label="Password" hint={isRegister ? 'At least 8 characters.' : undefined}>
              <div className="password-input">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={form.password}
                  onChange={(event) => update('password', event.target.value)}
                  autoComplete={isRegister ? 'new-password' : 'current-password'}
                  placeholder="••••••••"
                  required
                />
                <button
                  type="button"
                  className="password-input__toggle"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  <Icon name={showPassword ? 'moon' : 'sun'} size={16} />
                </button>
              </div>
            </Field>

            {isRegister ? (
              <Field label="Confirm password">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={form.confirm}
                  onChange={(event) => update('confirm', event.target.value)}
                  autoComplete="new-password"
                  placeholder="••••••••"
                  required
                />
              </Field>
            ) : null}

            {error ? <InlineError>{error}</InlineError> : null}

            <button type="submit" className="btn btn--primary btn--block btn--lg" disabled={busy}>
              {busy ? <span className="btn__spinner" /> : null}
              {busy
                ? isRegister
                  ? 'Creating your space…'
                  : 'Signing in…'
                : isRegister
                  ? 'Create my workspace'
                  : 'Sign in'}
            </button>
          </form>

          <div className="auth__switch">
            <span>{isRegister ? 'Already have an account?' : 'New to Academic Hub?'}</span>
            <button type="button" className="link-btn" onClick={() => switchMode(isRegister ? 'login' : 'register')}>
              {isRegister ? 'Sign in instead' : 'Create an account'}
            </button>
          </div>
        </div>

        <p className="auth__legal">
          Academic Hub keeps your records on your own server. No advertising, no third-party
          tracking.
        </p>
      </section>
    </div>
  );
}
