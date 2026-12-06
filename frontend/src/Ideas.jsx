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
  Segmented,
  StatCard,
  useConfirm,
  useToast,
} from './ui.jsx';
import { Icon } from './icons.jsx';
import { CATEGORY_OPTIONS, IDEA_STATUS_OPTIONS, labelFor } from './constants.js';
import { formatDate, plural, todayISO } from './utils.js';

const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'new', label: 'New' },
  { value: 'exploring', label: 'Exploring' },
  { value: 'archived', label: 'Archived' },
];

const CATEGORY_TONE = {
  academic: 'accent',
  fitness: 'success',
  finance: 'warning',
  personal: 'neutral',
  career: 'accent',
  other: 'neutral',
};

const STATUS_TONE = {
  new: 'accent',
  exploring: 'warning',
  converted: 'success',
  archived: 'neutral',
};

export default function Ideas({ onNavigate }) {
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const resource = useResource('/ideas/');
  const [filter, setFilter] = useState('all');
  const [modal, setModal] = useState(null);
  const [convertState, setConvertState] = useState(null);

  const ideas = resource.data || [];

  const counts = useMemo(
    () => ({
      all: ideas.length,
      new: ideas.filter((idea) => idea.status === 'new').length,
      exploring: ideas.filter((idea) => idea.status === 'exploring').length,
      archived: ideas.filter((idea) => idea.status === 'archived').length,
      converted: ideas.filter((idea) => idea.status === 'converted').length,
    }),
    [ideas]
  );

  const filtered = useMemo(() => {
    const list = filter === 'all' ? ideas : ideas.filter((idea) => idea.status === filter);
    return list.slice().sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
  }, [ideas, filter]);

  async function removeIdea(idea) {
    const ok = await confirm({
      title: 'Delete this idea?',
      message: 'The idea and its notes will be removed. Any goal it already became stays in Goals.',
      confirmLabel: 'Delete idea',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/ideas/${idea.id}/`, { method: 'DELETE' });
      setModal(null);
      await resource.reload({ quiet: true });
      push('Idea deleted.');
    } catch (error) {
      push(error.message, 'error');
    }
  }

  if (resource.error && !resource.data) {
    return (
      <>
        <PageHeader eyebrow="Ideas" title="A place for sparks" />
        <DataError message={resource.error} onRetry={resource.reload} />
      </>
    );
  }

  if (!resource.data) {
    return (
      <>
        <PageHeader eyebrow="Ideas" title="A place for sparks" />
        <div className="card">
          <LoadingBlock rows={4} />
        </div>
      </>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Ideas"
        title="A place for sparks"
        subtitle="Capture the thought while it is fresh. If it grows, turn it into a goal in one step."
        actions={
          <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
            <Icon name="plus" size={17} />
            Capture an idea
          </button>
        }
      />

      {resource.error ? <InlineError>{resource.error}</InlineError> : null}

      <section className="stat-grid stat-grid--four">
        <StatCard icon="bulb" label="Captured" value={counts.all} hint="Every idea in one lightweight list" tone="accent" />
        <StatCard icon="spark" label="New" value={counts.new} hint="Fresh thoughts waiting for a look" />
        <StatCard icon="trend" label="Exploring" value={counts.exploring} hint="Ideas you are testing" />
        <StatCard icon="target" label="Became goals" value={counts.converted} hint="Ideas that grew into a plan" />
      </section>

      <div className="toolbar">
        <Segmented
          options={FILTERS.map((option) => ({ ...option, label: `${option.label} ${counts[option.value]}` }))}
          value={filter}
          onChange={setFilter}
          label="Idea filter"
        />
        <div className="toolbar__meta">
          <span>{counts.converted} converted · {counts.archived} archived</span>
        </div>
      </div>

      {filtered.length ? (
        <div className="idea-grid">
          {filtered.map((idea) => (
            <article key={idea.id} className={`idea-card${idea.status === 'archived' ? ' is-archived' : ''}`}>
              <div className="idea-card__top">
                <Badge tone={CATEGORY_TONE[idea.category] || 'neutral'}>{idea.category_label}</Badge>
                <Badge tone={STATUS_TONE[idea.status] || 'neutral'}>{idea.status_label}</Badge>
              </div>
              <h3>{idea.title}</h3>
              {idea.description ? <p>{idea.description}</p> : <p className="muted">No notes yet.</p>}
              <div className="idea-card__meta">
                <span>Captured {formatDate(idea.created_at)}</span>
                {idea.converted_goal ? (
                  <button type="button" className="link-btn" onClick={() => onNavigate('goals')}>
                    <Icon name="target" size={14} />
                    View goal
                  </button>
                ) : null}
              </div>
              <div className="idea-card__actions">
                {idea.converted_goal ? (
                  <span className="idea-card__converted">
                    <Icon name="check" size={14} />
                    Goal created
                  </span>
                ) : (
                  <button
                    type="button"
                    className="btn btn--soft btn--sm"
                    onClick={() => setConvertState({ idea })}
                  >
                    <Icon name="arrowUpRight" size={15} />
                    Convert to goal
                  </button>
                )}
                <div className="idea-card__icons">
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => setModal({ mode: 'edit', idea })}
                    aria-label={`Edit ${idea.title}`}
                  >
                    <Icon name="edit" size={16} />
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="card">
          <EmptyState
            icon="bulb"
            title={filter === 'archived' ? 'No archived ideas' : 'No ideas here yet'}
            text="A title and a sentence is enough. You can add detail later if the idea earns it."
            action={
              filter !== 'archived' ? (
                <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
                  Capture an idea
                </button>
              ) : null
            }
          />
        </div>
      )}

      <IdeaModal
        state={modal}
        onClose={() => setModal(null)}
        onSaved={async (message) => {
          setModal(null);
          await resource.reload({ quiet: true });
          push(message);
        }}
        onDelete={removeIdea}
      />

      <ConvertModal
        state={convertState}
        onClose={() => setConvertState(null)}
        onConverted={async () => {
          setConvertState(null);
          await resource.reload({ quiet: true });
          push('Idea converted into a goal.');
        }}
      />

      {confirmElement}
    </div>
  );
}

function IdeaModal({ state, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const converted = editing && state.idea?.status === 'converted';
  const [form, setForm] = useState({ title: '', description: '', category: 'personal', status: 'new' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setForm({
      title: state.idea?.title || '',
      description: state.idea?.description || '',
      category: state.idea?.category || 'personal',
      status: state.idea?.status === 'converted' ? 'converted' : state.idea?.status || 'new',
    });
    setError('');
  }, [open, state]);

  async function submit(event) {
    event.preventDefault();
    if (!form.title.trim()) {
      setError('Give the idea a short title.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        title: form.title.trim(),
        description: form.description.trim(),
        category: form.category,
      };
      if (!converted) payload.status = form.status;
      if (editing) {
        await api(`/ideas/${state.idea.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/ideas/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Idea updated.' : 'Idea captured.');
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
      title={editing ? 'Edit idea' : 'Capture an idea'}
      subtitle="Keep it light. The goal comes later if the idea earns it."
      size="sm"
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.idea)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="idea-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Capture idea'}
          </button>
        </>
      }
    >
      <form id="idea-form" className="form-grid" onSubmit={submit}>
        <Field label="Idea title">
          <input
            value={form.title}
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            placeholder="A weekly review ritual on Sunday evening"
            maxLength={180}
            autoFocus
          />
        </Field>
        <Field label="Notes" hint="Optional — a sentence is enough.">
          <textarea
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            rows={4}
            placeholder="What the idea is, or why it might be worth exploring."
          />
        </Field>
        <div className="form-row form-row--two">
          <Field label="Category">
            <select value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
              {CATEGORY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          {!converted ? (
            <Field label="Status">
              <select value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}>
                {IDEA_STATUS_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </Field>
          ) : (
            <Field label="Status">
              <input value="Converted to a goal" readOnly />
            </Field>
          )}
        </div>
        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}

function ConvertModal({ state, onClose, onConverted }) {
  const open = Boolean(state);
  const [form, setForm] = useState({
    title: '',
    category: 'personal',
    start_date: todayISO(),
    target_date: '',
    desired_outcome: '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    const target = new Date();
    target.setDate(target.getDate() + 30);
    setForm({
      title: state.idea?.title || '',
      category: state.idea?.category || 'personal',
      start_date: todayISO(),
      target_date: target.toISOString().slice(0, 10),
      desired_outcome: state.idea?.description || '',
    });
    setError('');
  }, [open, state]);

  async function submit(event) {
    event.preventDefault();
    if (!form.title.trim()) {
      setError('Give the new goal a title.');
      return;
    }
    if (!form.target_date || form.target_date < form.start_date) {
      setError('Choose a target date on or after the start date.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api(`/ideas/${state.idea.id}/convert/`, {
        method: 'POST',
        body: {
          title: form.title.trim(),
          category: form.category,
          start_date: form.start_date,
          target_date: form.target_date,
          desired_outcome: form.desired_outcome.trim(),
        },
      });
      await onConverted();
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
      title="Turn this idea into a goal"
      subtitle="The idea stays in your list and keeps a link to the goal it became."
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="convert-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : <Icon name="target" size={16} />}
            {busy ? 'Creating goal…' : 'Create goal'}
          </button>
        </>
      }
    >
      <form id="convert-form" className="form-grid" onSubmit={submit}>
        <Field label="Goal title">
          <input
            value={form.title}
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            maxLength={180}
          />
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
        <Field label="Category">
          <select value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
            {CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Desired outcome" hint="Optional — what does done look like?">
          <textarea
            value={form.desired_outcome}
            onChange={(event) => setForm({ ...form, desired_outcome: event.target.value })}
            rows={3}
          />
        </Field>
        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}
