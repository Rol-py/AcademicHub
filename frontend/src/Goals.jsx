import React, { useEffect, useMemo, useState } from 'react';
import { api } from './api.js';
import { useResource } from './hooks.js';
import {
  Badge,
  DataError,
  EmptyState,
  Field,
  InlineError,
  LoadingBlock,
  Modal,
  PageHeader,
  ProgressBar,
  Segmented,
  StatCard,
  useConfirm,
  useToast,
} from './ui.jsx';
import { Icon } from './icons.jsx';
import { CATEGORY_OPTIONS, labelFor } from './constants.js';
import { formatDate, formatDateTime, plural, todayISO } from './utils.js';

const FILTERS = [
  { value: 'active', label: 'Active' },
  { value: 'completed', label: 'Completed' },
  { value: 'all', label: 'All' },
];

const CATEGORY_TONE = {
  academic: 'accent',
  fitness: 'success',
  finance: 'warning',
  personal: 'neutral',
  career: 'accent',
  other: 'neutral',
};

export default function Goals() {
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const resource = useResource('/goals/');
  const [filter, setFilter] = useState('active');
  const [modal, setModal] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const goals = resource.data || [];

  const counts = useMemo(
    () => ({
      active: goals.filter((goal) => goal.status === 'active').length,
      completed: goals.filter((goal) => goal.status === 'completed').length,
      all: goals.length,
    }),
    [goals]
  );

  const filtered = useMemo(() => {
    const list = goals.filter((goal) => (filter === 'all' ? true : goal.status === filter));
    return list.sort((a, b) => {
      if (a.status !== b.status) return a.status === 'active' ? -1 : 1;
      return String(a.target_date).localeCompare(String(b.target_date));
    });
  }, [goals, filter]);

  const stats = useMemo(() => {
    const completionRate = goals.length ? Math.round((counts.completed / goals.length) * 100) : 0;
    const dueSoon = goals.filter(
      (goal) => goal.status === 'active' && goal.days_remaining !== null && goal.days_remaining >= 0 && goal.days_remaining <= 7
    ).length;
    const overdue = goals.filter(
      (goal) => goal.status === 'active' && goal.days_remaining !== null && goal.days_remaining < 0
    ).length;
    return { completionRate, dueSoon, overdue };
  }, [goals, counts.completed]);

  async function changeStatus(goal, action) {
    setBusyId(goal.id);
    try {
      await api(`/goals/${goal.id}/${action}/`, { method: 'POST' });
      await resource.reload({ quiet: true });
      push(action === 'complete' ? 'Goal completed. That timestamp is preserved.' : 'Goal reopened.');
    } catch (error) {
      push(error.message, 'error');
    } finally {
      setBusyId(null);
    }
  }

  async function removeGoal(goal) {
    const ok = await confirm({
      title: 'Delete this goal?',
      message: 'Its description, dates and completion history will be removed permanently.',
      confirmLabel: 'Delete goal',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/goals/${goal.id}/`, { method: 'DELETE' });
      setModal(null);
      await resource.reload({ quiet: true });
      push('Goal deleted.');
    } catch (error) {
      push(error.message, 'error');
    }
  }

  if (resource.error && !resource.data) {
    return (
      <>
        <PageHeader eyebrow="Personal goals" title="What you are working toward" />
        <DataError message={resource.error} onRetry={resource.reload} />
      </>
    );
  }

  if (!resource.data) {
    return (
      <>
        <PageHeader eyebrow="Personal goals" title="What you are working toward" />
        <div className="card">
          <LoadingBlock rows={5} />
        </div>
      </>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Personal goals"
        title="What you are working toward"
        subtitle="Give each goal a direction and a date. When you finish, the moment is kept."
        actions={
          <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
            <Icon name="plus" size={17} />
            New goal
          </button>
        }
      />

      {resource.error ? <InlineError>{resource.error}</InlineError> : null}

      <section className="stat-grid stat-grid--four">
        <StatCard icon="target" label="Active goals" value={counts.active} hint={stats.overdue ? `${stats.overdue} past target` : 'In progress'} tone="accent" />
        <StatCard icon="check" label="Completed" value={counts.completed} hint="Preserved with timestamps" />
        <StatCard icon="trend" label="Completion rate" value={`${stats.completionRate}%`} hint={`${counts.completed} of ${counts.all} goals`} />
        <StatCard icon="clock" label="Due this week" value={stats.dueSoon} hint="Active targets within seven days" />
      </section>

      <div className="toolbar">
        <Segmented
          options={FILTERS.map((option) => ({ ...option, label: `${option.label} ${counts[option.value]}` }))}
          value={filter}
          onChange={setFilter}
          label="Goal filter"
        />
        <div className="toolbar__meta">
          <span>{counts.all} {plural(counts.all, 'goal')} in total</span>
        </div>
      </div>

      {filtered.length ? (
        <div className="goal-grid">
          {filtered.map((goal) => {
            const remaining = goal.days_remaining;
            const overdue = goal.status === 'active' && remaining !== null && remaining < 0;
            const dueSoon = goal.status === 'active' && remaining !== null && remaining >= 0 && remaining <= 7;
            return (
              <article key={goal.id} className={`goal-card${goal.status === 'completed' ? ' is-completed' : ''}`}>
                <div className="goal-card__top">
                  <Badge tone={CATEGORY_TONE[goal.category] || 'neutral'}>{goal.category_label}</Badge>
                  <Badge tone={goal.status === 'completed' ? 'success' : 'accent'} dot>
                    {goal.status_label}
                  </Badge>
                </div>

                <h3>{goal.title}</h3>
                {goal.description ? <p className="goal-card__description">{goal.description}</p> : null}

                {goal.desired_outcome ? (
                  <div className="goal-card__outcome">
                    <span className="mini-label">Desired outcome</span>
                    <p>{goal.desired_outcome}</p>
                  </div>
                ) : null}

                <div className="goal-card__dates">
                  <span>
                    <Icon name="calendar" size={14} />
                    {formatDate(goal.start_date)} → {formatDate(goal.target_date)}
                  </span>
                  <span>Created {formatDate(goal.created_at)}</span>
                </div>

                <div className="goal-card__statusline">
                  {goal.status === 'completed' ? (
                    <span className="goal-card__done">
                      <Icon name="check" size={14} />
                      Completed {formatDateTime(goal.completed_at)}
                    </span>
                  ) : overdue ? (
                    <span className="text-danger">
                      <Icon name="alert" size={14} />
                      {Math.abs(remaining)} {plural(Math.abs(remaining), 'day')} past target
                    </span>
                  ) : dueSoon ? (
                    <span className="text-warning">
                      <Icon name="clock" size={14} />
                      {remaining === 0 ? 'Target is today' : `${remaining} ${plural(remaining, 'day')} left`}
                    </span>
                  ) : (
                    <span className="muted">
                      <Icon name="target" size={14} />
                      {remaining !== null ? `${remaining} ${plural(remaining, 'day')} left` : 'No deadline'}
                    </span>
                  )}
                  <div className="goal-card__actions">
                    {goal.status === 'active' ? (
                      <button
                        type="button"
                        className="btn btn--soft btn--sm"
                        disabled={busyId === goal.id}
                        onClick={() => changeStatus(goal, 'complete')}
                      >
                        <Icon name="check" size={15} />
                        Complete
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        disabled={busyId === goal.id}
                        onClick={() => changeStatus(goal, 'reopen')}
                      >
                        <Icon name="refresh" size={15} />
                        Reopen
                      </button>
                    )}
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => setModal({ mode: 'edit', goal })}
                      aria-label={`Edit ${goal.title}`}
                    >
                      <Icon name="edit" size={16} />
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <EmptyState
            icon="target"
            title={filter === 'completed' ? 'No completed goals yet' : filter === 'active' ? 'No active goals' : 'No goals yet'}
            text={
              filter === 'completed'
                ? 'When you complete a goal, it moves here with the exact moment it was finished.'
                : 'Choose something meaningful, give it a target date, and describe what success looks like.'
            }
            action={
              filter !== 'completed' ? (
                <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
                  Create a goal
                </button>
              ) : null
            }
          />
        </div>
      )}

      <GoalModal
        state={modal}
        onClose={() => setModal(null)}
        onSaved={async (message) => {
          setModal(null);
          await resource.reload({ quiet: true });
          push(message);
        }}
        onDelete={removeGoal}
      />

      {confirmElement}
    </div>
  );
}

function GoalModal({ state, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({
    title: '',
    category: 'personal',
    description: '',
    desired_outcome: '',
    start_date: todayISO(),
    target_date: '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    const target = new Date();
    target.setDate(target.getDate() + 30);
    setForm({
      title: state.goal?.title || '',
      category: state.goal?.category || 'personal',
      description: state.goal?.description || '',
      desired_outcome: state.goal?.desired_outcome || '',
      start_date: state.goal?.start_date || todayISO(),
      target_date: state.goal?.target_date || target.toISOString().slice(0, 10),
    });
    setError('');
  }, [open, state]);

  async function submit(event) {
    event.preventDefault();
    if (!form.title.trim()) {
      setError('Give your goal a clear title.');
      return;
    }
    if (!form.start_date || !form.target_date) {
      setError('Choose both a start date and a target date.');
      return;
    }
    if (form.target_date < form.start_date) {
      setError('The target date cannot be before the start date.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        title: form.title.trim(),
        category: form.category,
        description: form.description.trim(),
        desired_outcome: form.desired_outcome.trim(),
        start_date: form.start_date,
        target_date: form.target_date,
      };
      if (editing) {
        await api(`/goals/${state.goal.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/goals/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Goal updated.' : 'Goal created.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'Edit goal' : 'Create a goal'}
      subtitle="A goal is easier to finish when the outcome is concrete."
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.goal)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="goal-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Create goal'}
          </button>
        </>
      }
    >
      <form id="goal-form" className="form-grid" onSubmit={submit}>
        <Field label="Goal title">
          <input
            value={form.title}
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            placeholder="Finish the control systems revision"
            maxLength={180}
            autoFocus
          />
        </Field>

        <Field label="Category">
          <select value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
            {CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </Field>

        <div className="form-row form-row--two">
          <Field label="Start date">
            <input
              type="date"
              value={form.start_date}
              onChange={(event) => setForm({ ...form, start_date: event.target.value })}
            />
          </Field>
          <Field label="Target date">
            <input
              type="date"
              value={form.target_date}
              onChange={(event) => setForm({ ...form, target_date: event.target.value })}
            />
          </Field>
        </div>

        <Field label="Description" hint="Optional — why does this matter?">
          <textarea
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            rows={3}
            placeholder="What this goal is, and how you plan to approach it."
          />
        </Field>

        <Field label="Desired outcome" hint="What will be true when you finish?">
          <textarea
            value={form.desired_outcome}
            onChange={(event) => setForm({ ...form, desired_outcome: event.target.value })}
            rows={3}
            placeholder="I can solve a full past paper without notes, in under two hours."
          />
        </Field>

        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}
