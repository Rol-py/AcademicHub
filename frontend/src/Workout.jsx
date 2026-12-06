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
import { WORKOUT_KIND_OPTIONS, WORKOUT_STATUS_OPTIONS, labelFor } from './constants.js';
import {
  DAY_SHORT,
  MONTH_NAMES,
  daysInMonth,
  formatDate,
  formatDuration,
  monthCells,
  plural,
  toISODate,
  todayISO,
} from './utils.js';

const STATUS_TONE = {
  completed: 'success',
  missed: 'danger',
  rest: 'neutral',
};

function monthKey(year, month) {
  return `${year}-${String(month + 1).padStart(2, '0')}`;
}

function computeStreak(records) {
  const completed = new Set(
    records.filter((record) => record.status === 'completed').map((record) => record.date)
  );
  let cursor = new Date();
  const key = toISODate(cursor);
  if (!completed.has(key)) cursor.setDate(cursor.getDate() - 1);
  let streak = 0;
  while (completed.has(toISODate(cursor)) && streak < 3650) {
    streak += 1;
    cursor.setDate(cursor.getDate() - 1);
  }
  return streak;
}

export default function Workout() {
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const resource = useResource('/workouts/');
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth());
  const [selectedDate, setSelectedDate] = useState(null);
  const [historyLimit, setHistoryLimit] = useState(10);

  const records = resource.data || [];
  const byDate = useMemo(() => {
    const map = new Map();
    records.forEach((record) => map.set(record.date, record));
    return map;
  }, [records]);

  const cells = useMemo(() => monthCells(year, month), [year, month]);

  const monthRecords = useMemo(
    () => records.filter((record) => record.date.startsWith(monthKey(year, month))),
    [records, year, month]
  );

  const stats = useMemo(() => {
    const now = new Date();
    const isCurrent = year === now.getFullYear() && month === now.getMonth();
    const elapsed = isCurrent ? now.getDate() : daysInMonth(year, month);
    const completed = monthRecords.filter((record) => record.status === 'completed').length;
    const missed = monthRecords.filter((record) => record.status === 'missed').length;
    const rest = monthRecords.filter((record) => record.status === 'rest').length;
    const minutes = monthRecords
      .filter((record) => record.status === 'completed')
      .reduce((total, record) => total + (record.total_minutes || 0), 0);
    const consistency = elapsed > 0 ? Math.min(100, Math.round((completed / elapsed) * 100)) : 0;
    return { completed, missed, rest, minutes, consistency, elapsed };
  }, [monthRecords, year, month]);

  const streak = useMemo(() => computeStreak(records), [records]);

  const history = useMemo(
    () => records.slice().sort((a, b) => b.date.localeCompare(a.date)),
    [records]
  );

  const selectedRecord = selectedDate ? byDate.get(selectedDate) || null : null;

  function shiftMonth(delta) {
    const next = new Date(year, month + delta, 1);
    setYear(next.getFullYear());
    setMonth(next.getMonth());
  }

  function goToday() {
    const now = new Date();
    setYear(now.getFullYear());
    setMonth(now.getMonth());
  }

  function openDay(date) {
    setSelectedDate(toISODate(date));
  }

  async function deleteDay(record) {
    const ok = await confirm({
      title: `Delete ${formatDate(record.date)}?`,
      message: 'The status, notes and every activity recorded on this day will be removed.',
      confirmLabel: 'Delete record',
      danger: true,
    });
    if (!ok) return false;
    try {
      await api(`/workouts/${record.id}/`, { method: 'DELETE' });
      setSelectedDate(null);
      await resource.reload({ quiet: true });
      push('Workout record deleted.');
      return true;
    } catch (error) {
      push(error.message, 'error');
      return false;
    }
  }

  if (resource.error && !resource.data) {
    return (
      <>
        <PageHeader eyebrow="Workout track" title="A steady rhythm" />
        <DataError message={resource.error} onRetry={resource.reload} />
      </>
    );
  }

  if (!resource.data) {
    return (
      <>
        <PageHeader eyebrow="Workout track" title="A steady rhythm" />
        <div className="card">
          <LoadingBlock rows={6} />
        </div>
      </>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Workout track"
        title="A steady rhythm"
        subtitle="Mark the days you move, note what you did, and let the calendar tell the honest story."
        actions={
          <div className="head-actions">
            <button type="button" className="btn btn--soft" onClick={goToday}>
              <Icon name="calendar" size={17} />
              This month
            </button>
            <button type="button" className="btn btn--primary" onClick={() => setSelectedDate(todayISO())}>
              <Icon name="plus" size={17} />
              Log today
            </button>
          </div>
        }
      />

      {resource.error ? <InlineError>{resource.error}</InlineError> : null}

      <section className="stat-grid stat-grid--four">
        <StatCard
          icon="flame"
          label="Consistency"
          value={`${stats.consistency}%`}
          hint={`${stats.completed} of ${stats.elapsed} elapsed days completed`}
          tone="accent"
        />
        <StatCard icon="trend" label="Current streak" value={`${streak} ${plural(streak, 'day')}`} hint="Completed days in a row" />
        <StatCard icon="check" label="Days moved" value={stats.completed} hint={`${stats.missed} missed · ${stats.rest} rest`} />
        <StatCard icon="clock" label="Time trained" value={formatDuration(stats.minutes)} hint="Activities this month" />
      </section>

      <div className="workout-grid">
        <section className="card calendar-panel">
          <header className="calendar-head">
            <div>
              <p className="eyebrow">Calendar</p>
              <h2>
                {MONTH_NAMES[month]} <span>{year}</span>
              </h2>
            </div>
            <div className="calendar-nav">
              <button type="button" className="icon-btn" onClick={() => shiftMonth(-1)} aria-label="Previous month">
                <Icon name="chevronLeft" size={18} />
              </button>
              <button type="button" className="btn btn--ghost btn--sm" onClick={goToday}>
                Today
              </button>
              <button type="button" className="icon-btn" onClick={() => shiftMonth(1)} aria-label="Next month">
                <Icon name="chevronRight" size={18} />
              </button>
            </div>
          </header>

          <div className="calendar">
            <div className="calendar__weekdays">
              {DAY_SHORT.map((day) => (
                <span key={day}>{day}</span>
              ))}
            </div>
            <div className="calendar__grid">
              {cells.map((date, index) => {
                if (!date) return <span key={`blank-${index}`} className="calendar__blank" />;
                const iso = toISODate(date);
                const record = byDate.get(iso);
                const isToday = iso === todayISO();
                return (
                  <button
                    key={iso}
                    type="button"
                    className={`calendar__cell${record ? ` is-${record.status}` : ''}${isToday ? ' is-today' : ''}`}
                    onClick={() => openDay(date)}
                    aria-label={`${formatDate(date)}${record ? `, ${record.status_label}` : ', no record'}`}
                  >
                    <span className="calendar__number">{date.getDate()}</span>
                    {record ? (
                      <span className="calendar__mark">
                        {record.status === 'completed'
                          ? `${record.total_minutes || 0}m`
                          : record.status_label}
                      </span>
                    ) : (
                      <span className="calendar__add">
                        <Icon name="plus" size={11} />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="calendar-legend">
            <span>
              <i className="legend-dot legend-dot--completed" /> Completed
            </span>
            <span>
              <i className="legend-dot legend-dot--missed" /> Missed
            </span>
            <span>
              <i className="legend-dot legend-dot--rest" /> Rest
            </span>
            <span>
              <i className="legend-dot legend-dot--empty" /> Not logged
            </span>
          </div>

          <div className="calendar-summary">
            <div>
              <span>Completed</span>
              <strong>{stats.completed}</strong>
            </div>
            <div>
              <span>Missed</span>
              <strong>{stats.missed}</strong>
            </div>
            <div>
              <span>Rest</span>
              <strong>{stats.rest}</strong>
            </div>
            <div>
              <span>Minutes</span>
              <strong>{stats.minutes}</strong>
            </div>
          </div>
        </section>

        <section className="card history-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">History</p>
              <h2>Recorded days</h2>
              <p className="card-head__sub">Every completed, missed and rest day is preserved.</p>
            </div>
            <Badge tone="neutral">{records.length} total</Badge>
          </header>

          {history.length ? (
            <>
              <ul className="history-list">
                {history.slice(0, historyLimit).map((record) => (
                  <li key={record.id}>
                    <button type="button" className="history-row" onClick={() => setSelectedDate(record.date)}>
                      <span className={`history-row__dot is-${record.status}`} />
                      <span className="history-row__date">
                        <strong>{new Date(`${record.date}T00:00:00`).getDate()}</strong>
                        <small>
                          {new Intl.DateTimeFormat('en-GB', { month: 'short' }).format(
                            new Date(`${record.date}T00:00:00`)
                          )}
                        </small>
                      </span>
                      <span className="history-row__body">
                        <strong>
                          {record.activities.length
                            ? record.activities.map((activity) => activity.kind_label).slice(0, 2).join(' · ')
                            : record.status_label}
                        </strong>
                        <small>
                          {record.total_minutes ? `${formatDuration(record.total_minutes)} · ` : ''}
                          {record.notes || formatDate(record.date)}
                        </small>
                      </span>
                      <Badge tone={STATUS_TONE[record.status] || 'neutral'}>{record.status_label}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
              {history.length > historyLimit ? (
                <button type="button" className="btn btn--ghost btn--sm history-more" onClick={() => setHistoryLimit((value) => value + 10)}>
                  Show more
                  <Icon name="chevronDown" size={15} />
                </button>
              ) : null}
            </>
          ) : (
            <EmptyState
              icon="flame"
              title="No workout days yet"
              text="Tap a day on the calendar and log what you did. Rest days count too."
              action={
                <button type="button" className="btn btn--primary" onClick={() => setSelectedDate(todayISO())}>
                  Log today
                </button>
              }
            />
          )}
        </section>
      </div>

      <WorkoutDayModal
        open={Boolean(selectedDate)}
        dateISO={selectedDate}
        record={selectedRecord}
        onClose={() => setSelectedDate(null)}
        onDelete={deleteDay}
        onSaved={async (message) => {
          setSelectedDate(null);
          await resource.reload({ quiet: true });
          push(message);
        }}
      />

      {confirmElement}
    </div>
  );
}

/* ------------------------------------------------------------ Workout day modal */

function makeDraft(record) {
  if (!record) return [];
  return (record.activities || []).map((activity) => ({
    key: `existing-${activity.id}`,
    id: activity.id,
    kind: activity.kind,
    duration_minutes: activity.duration_minutes,
    notes: activity.notes || '',
    originalKind: activity.kind,
    originalDuration: activity.duration_minutes,
    originalNotes: activity.notes || '',
  }));
}

function WorkoutDayModal({ open, dateISO, record, onClose, onSaved, onDelete }) {
  const [status, setStatus] = useState('completed');
  const [notes, setNotes] = useState('');
  const [activities, setActivities] = useState([]);
  const [removed, setRemoved] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setStatus(record?.status || 'completed');
    setNotes(record?.notes || '');
    setActivities(makeDraft(record));
    setRemoved([]);
    setError('');
  }, [open, record, dateISO]);

  function updateActivity(key, patch) {
    setActivities((current) =>
      current.map((activity) => (activity.key === key ? { ...activity, ...patch } : activity))
    );
  }

  function addActivity() {
    setActivities((current) => [
      ...current,
      {
        key: `new-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        id: null,
        kind: 'running',
        duration_minutes: 30,
        notes: '',
      },
    ]);
  }

  function removeActivity(activity) {
    if (activity.id) setRemoved((current) => [...current, activity.id]);
    setActivities((current) => current.filter((item) => item.key !== activity.key));
  }

  async function submit(event) {
    event.preventDefault();
    if (!dateISO) return;
    for (const activity of activities) {
      const minutes = Number(activity.duration_minutes);
      if (!minutes || minutes < 1) {
        setError('Each activity needs a duration of at least one minute.');
        return;
      }
    }
    setBusy(true);
    setError('');
    try {
      let dayId = record?.id;
      const payload = { date: dateISO, status, notes: notes.trim() };
      if (record) {
        await api(`/workouts/${record.id}/`, { method: 'PATCH', body: payload });
      } else {
        const created = await api('/workouts/', { method: 'POST', body: payload });
        dayId = created.id;
      }

      for (const id of removed) {
        await api(`/workouts/activities/${id}/`, { method: 'DELETE' });
      }

      for (const activity of activities) {
        const body = {
          kind: activity.kind,
          duration_minutes: Number(activity.duration_minutes),
          notes: (activity.notes || '').trim(),
        };
        if (activity.id) {
          const changed =
            activity.kind !== activity.originalKind ||
            Number(activity.duration_minutes) !== Number(activity.originalDuration) ||
            (activity.notes || '') !== (activity.originalNotes || '');
          if (changed) {
            await api(`/workouts/activities/${activity.id}/`, { method: 'PATCH', body });
          }
        } else {
          await api('/workouts/activities/', { method: 'POST', body: { ...body, day: dayId } });
        }
      }

      // Adding an activity marks the day completed on the server, so restore
      // the chosen status once every activity has been written.
      if (record || activities.length) {
        await api(`/workouts/${dayId}/`, { method: 'PATCH', body: { status } });
      }

      await onSaved(record ? 'Workout day updated.' : 'Workout day logged.');
    } catch (err) {
      setError(err.message || 'Could not save this workout day.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={record ? 'Edit workout day' : 'Log a workout day'}
      subtitle={dateISO ? formatDate(dateISO) : ''}
      size="md"
      footer={
        <>
          {record ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(record)} disabled={busy}>
              <Icon name="trash" size={15} />
              Delete day
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" form="workout-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {record ? 'Save changes' : 'Save day'}
          </button>
        </>
      }
    >
      <form id="workout-form" className="form-grid" onSubmit={submit}>
        <Field label="How did the day go?">
          <Segmented
            options={WORKOUT_STATUS_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
            value={status}
            onChange={setStatus}
            label="Workout day status"
          />
        </Field>

        <div className="activity-editor">
          <div className="activity-editor__head">
            <div>
              <span className="field__label">Activities</span>
              <p className="field__hint">Add one row for each thing you did.</p>
            </div>
            <button type="button" className="btn btn--soft btn--sm" onClick={addActivity}>
              <Icon name="plus" size={15} />
              Add activity
            </button>
          </div>

          {activities.length ? (
            <div className="activity-editor__list">
              {activities.map((activity) => (
                <div key={activity.key} className="activity-row">
                  <div className="activity-row__grid">
                    <select
                      value={activity.kind}
                      onChange={(event) => updateActivity(activity.key, { kind: event.target.value })}
                      aria-label="Activity type"
                    >
                      {WORKOUT_KIND_OPTIONS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    <div className="activity-row__duration">
                      <input
                        type="number"
                        min="1"
                        max="1440"
                        value={activity.duration_minutes}
                        onChange={(event) =>
                          updateActivity(activity.key, { duration_minutes: event.target.value })
                        }
                        aria-label="Duration in minutes"
                      />
                      <span>min</span>
                    </div>
                    <input
                      type="text"
                      value={activity.notes}
                      onChange={(event) => updateActivity(activity.key, { notes: event.target.value })}
                      placeholder="Optional note"
                      maxLength={240}
                      aria-label="Activity note"
                    />
                    <button
                      type="button"
                      className="icon-btn icon-btn--danger"
                      onClick={() => removeActivity(activity)}
                      aria-label="Remove activity"
                    >
                      <Icon name="trash" size={16} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="activity-editor__empty">
              No activities yet. You can still record a rest or missed day without any.
            </p>
          )}
        </div>

        <Field label="Notes" hint="Optional — how did it feel, what will you repeat?">
          <textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            rows={3}
            placeholder="Felt strong on the last set. Next time add five minutes."
          />
        </Field>

        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}
