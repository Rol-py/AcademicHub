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
import { CLASS_KIND_OPTIONS, labelFor } from './constants.js';
import {
  DAY_NAMES,
  DAY_SHORT,
  formatDate,
  formatDuration,
  formatTime,
  plural,
  relativeDay,
  todayISO,
} from './utils.js';

const TABS = [
  { value: 'timetable', label: 'Timetable' },
  { value: 'planner', label: 'Study planner' },
  { value: 'materials', label: 'Materials' },
];

const PLANNER_FILTERS = [
  { value: 'upcoming', label: 'Upcoming' },
  { value: 'history', label: 'History' },
  { value: 'all', label: 'All' },
];

function timeInput(value, fallback) {
  return value ? String(value).slice(0, 5) : fallback;
}

function errorText(error) {
  return error?.message || 'Something went wrong. Try again.';
}

export default function Academics() {
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const coursesRes = useResource('/academics/courses/');
  const timetableRes = useResource('/academics/timetable/');
  const sessionsRes = useResource('/academics/study-sessions/');
  const materialsRes = useResource('/academics/materials/');

  const [tab, setTab] = useState('timetable');
  const [plannerFilter, setPlannerFilter] = useState('upcoming');
  const [courseModal, setCourseModal] = useState(null);
  const [classModal, setClassModal] = useState(null);
  const [sessionModal, setSessionModal] = useState(null);
  const [materialModal, setMaterialModal] = useState(null);
  const [sessionBusy, setSessionBusy] = useState(null);

  const courses = coursesRes.data || [];
  const timetable = timetableRes.data || [];
  const sessions = sessionsRes.data || [];
  const materials = materialsRes.data || [];

  const anyLoading =
    !coursesRes.data && !timetableRes.data && !sessionsRes.data && !materialsRes.data && !coursesRes.error;
  const firstError = coursesRes.error || timetableRes.error || sessionsRes.error || materialsRes.error;

  const courseById = useMemo(() => {
    const map = new Map();
    courses.forEach((course) => map.set(course.id, course));
    return map;
  }, [courses]);

  const entriesByDay = useMemo(() => {
    const groups = Array.from({ length: 7 }, () => []);
    timetable
      .slice()
      .sort((a, b) => String(a.start_time).localeCompare(String(b.start_time)))
      .forEach((entry) => {
        if (entry.day >= 0 && entry.day <= 6) groups[entry.day].push(entry);
      });
    return groups;
  }, [timetable]);

  const plannerSessions = useMemo(() => {
    const list = sessions.filter((session) => {
      if (plannerFilter === 'upcoming') return session.status === 'planned';
      if (plannerFilter === 'history') return session.status !== 'planned';
      return true;
    });
    return list.sort((a, b) => {
      const aKey = `${a.date}T${a.start_time}`;
      const bKey = `${b.date}T${b.start_time}`;
      if (plannerFilter === 'history') return bKey.localeCompare(aKey);
      return aKey.localeCompare(bKey);
    });
  }, [sessions, plannerFilter]);

  const plannerStats = useMemo(() => {
    const planned = sessions.filter((session) => session.status === 'planned').length;
    const completed = sessions.filter((session) => session.status === 'completed').length;
    const missed = sessions.filter((session) => session.status === 'missed').length;
    const minutes = sessions
      .filter((session) => session.status === 'completed')
      .reduce((total, session) => total + (session.duration_minutes || 0), 0);
    return { planned, completed, missed, minutes };
  }, [sessions]);

  async function refreshAll(quiet = true) {
    await Promise.all([
      coursesRes.reload({ quiet }),
      timetableRes.reload({ quiet }),
      sessionsRes.reload({ quiet }),
      materialsRes.reload({ quiet }),
    ]);
  }

  async function changeSessionStatus(session, action) {
    setSessionBusy(session.id);
    try {
      await api(`/academics/study-sessions/${session.id}/${action}/`, { method: 'POST' });
      await sessionsRes.reload({ quiet: true });
      push(
        action === 'complete'
          ? 'Study session marked complete.'
          : action === 'miss'
            ? 'Study session marked as missed.'
            : 'Study session reopened.'
      );
    } catch (error) {
      push(errorText(error), 'error');
    } finally {
      setSessionBusy(null);
    }
  }

  async function deleteCourse(course) {
    const ok = await confirm({
      title: `Delete ${course.code}?`,
      message:
        'Its timetable classes will be removed too, and study sessions will lose this subject. Existing study records are kept.',
      confirmLabel: 'Delete subject',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/academics/courses/${course.id}/`, { method: 'DELETE' });
      setCourseModal(null);
      await refreshAll();
      push(`${course.code} removed.`);
    } catch (error) {
      push(errorText(error), 'error');
    }
  }

  async function deleteEntry(entry) {
    const ok = await confirm({
      title: 'Delete this class?',
      message: 'The class will be removed from your official weekly timetable.',
      confirmLabel: 'Delete class',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/academics/timetable/${entry.id}/`, { method: 'DELETE' });
      setClassModal(null);
      await refreshAll();
      push('Class removed from the timetable.');
    } catch (error) {
      push(errorText(error), 'error');
    }
  }

  async function deleteSession(session) {
    const ok = await confirm({
      title: 'Delete this study session?',
      message: 'Its topics, planned time and completion history will be removed.',
      confirmLabel: 'Delete session',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/academics/study-sessions/${session.id}/`, { method: 'DELETE' });
      setSessionModal(null);
      await refreshAll();
      push('Study session deleted.');
    } catch (error) {
      push(errorText(error), 'error');
    }
  }

  async function deleteMaterial(material) {
    const ok = await confirm({
      title: 'Remove this folder card?',
      message: 'Only the card is removed. The Google Drive folder itself is untouched.',
      confirmLabel: 'Remove card',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/academics/materials/${material.id}/`, { method: 'DELETE' });
      setMaterialModal(null);
      await refreshAll();
      push('Material card removed.');
    } catch (error) {
      push(errorText(error), 'error');
    }
  }

  function openCreate() {
    if (tab === 'timetable') setClassModal({ mode: 'create', day: new Date().getDay() === 0 ? 0 : new Date().getDay() - 1 });
    else if (tab === 'planner') setSessionModal({ mode: 'create' });
    else setMaterialModal({ mode: 'create' });
  }

  const createLabel =
    tab === 'timetable' ? 'Add class' : tab === 'planner' ? 'Plan a session' : 'Add folder';

  return (
    <div className="page">
      <PageHeader
        eyebrow="Academics"
        title="Your academic rhythm"
        subtitle="The official timetable, your own study plan, and the semester folders you return to."
        actions={
          <div className="head-actions">
            <button type="button" className="btn btn--soft" onClick={() => setCourseModal({ mode: 'create' })}>
              <Icon name="book" size={17} />
              Add subject
            </button>
            <button type="button" className="btn btn--primary" onClick={openCreate}>
              <Icon name="plus" size={17} />
              {createLabel}
            </button>
          </div>
        }
      />

      <div className="toolbar">
        <Segmented options={TABS} value={tab} onChange={setTab} label="Academics view" />
        <div className="toolbar__meta">
          <span>{courses.length} {plural(courses.length, 'subject')}</span>
          <span className="dot-sep" />
          <span>{timetable.length} {plural(timetable.length, 'weekly class', 'weekly classes')}</span>
        </div>
      </div>

      {firstError ? (
        <DataError
          message={firstError}
          onRetry={() => {
            coursesRes.reload();
            timetableRes.reload();
            sessionsRes.reload();
            materialsRes.reload();
          }}
        />
      ) : null}

      {anyLoading ? (
        <div className="card">
          <LoadingBlock rows={5} />
        </div>
      ) : null}

      {tab === 'timetable' && !anyLoading ? (
        <>
          <section className="subject-strip" aria-label="Subjects">
            {courses.length ? (
              courses.map((course) => (
                <button
                  key={course.id}
                  type="button"
                  className="subject-chip"
                  onClick={() => setCourseModal({ mode: 'edit', course })}
                  title={`Edit ${course.code}`}
                >
                  <span className="subject-chip__swatch" style={{ background: course.colour }} />
                  <span className="subject-chip__body">
                    <strong>{course.code}</strong>
                    <small>{course.name || 'Untitled subject'}</small>
                  </span>
                  <span className="subject-chip__meta">
                    {course.class_count} {plural(course.class_count, 'class', 'classes')}
                  </span>
                  <Icon name="edit" size={14} />
                </button>
              ))
            ) : (
              <EmptyState
                icon="book"
                title="Add your subjects"
                text="Subjects connect the official timetable to your personal study sessions."
                action={
                  <button type="button" className="btn btn--primary" onClick={() => setCourseModal({ mode: 'create' })}>
                    Add first subject
                  </button>
                }
              />
            )}
          </section>

          <section className="card timetable-panel">
            <header className="card-head">
              <div>
                <p className="eyebrow">Official timetable</p>
                <h2>Your week on campus</h2>
                <p className="card-head__sub">
                  This is the fixed university timetable, separate from your personal study planner.
                </p>
              </div>
              <Badge tone="neutral">{timetable.length} {plural(timetable.length, 'class', 'classes')}</Badge>
            </header>

            <div className="timetable-board">
              {DAY_NAMES.map((dayName, dayIndex) => (
                <div key={dayName} className="timetable-day">
                  <header className="timetable-day__head">
                    <span>{DAY_SHORT[dayIndex]}</span>
                    <small>{entriesByDay[dayIndex].length || '—'}</small>
                  </header>
                  <div className="timetable-day__list">
                    {entriesByDay[dayIndex].length ? (
                      entriesByDay[dayIndex].map((entry) => {
                        const course = entry.course_detail || courseById.get(entry.course) || {};
                        return (
                          <button
                            key={entry.id}
                            type="button"
                            className="class-card"
                            style={{ '--class-colour': course.colour || 'var(--accent)' }}
                            onClick={() => setClassModal({ mode: 'edit', entry })}
                          >
                            <span className="class-card__time">
                              {formatTime(entry.start_time)} – {formatTime(entry.end_time)}
                            </span>
                            <strong>{course.code || 'Class'}</strong>
                            <span className="class-card__kind">{entry.kind_label}</span>
                            {entry.venue ? <span className="class-card__venue">{entry.venue}</span> : null}
                          </button>
                        );
                      })
                    ) : (
                      <p className="timetable-day__empty">No classes</p>
                    )}
                    <button
                      type="button"
                      className="class-add"
                      onClick={() => setClassModal({ mode: 'create', day: dayIndex })}
                    >
                      <Icon name="plus" size={13} />
                      Add
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </>
      ) : null}

      {tab === 'planner' && !anyLoading ? (
        <>
          <section className="stat-grid stat-grid--four">
            <StatCard icon="clock" label="Planned" value={plannerStats.planned} hint="Sessions waiting for you" tone="accent" />
            <StatCard icon="check" label="Completed" value={plannerStats.completed} hint="Finished with a timestamp" />
            <StatCard icon="alert" label="Missed" value={plannerStats.missed} hint="Kept in your history" />
            <StatCard icon="book" label="Study time" value={formatDuration(plannerStats.minutes)} hint="Completed sessions in total" />
          </section>

          <div className="toolbar toolbar--tight">
            <Segmented
              options={PLANNER_FILTERS}
              value={plannerFilter}
              onChange={setPlannerFilter}
              label="Study session filter"
            />
            <button type="button" className="btn btn--primary" onClick={() => setSessionModal({ mode: 'create' })}>
              <Icon name="plus" size={17} />
              Plan a session
            </button>
          </div>

          {plannerSessions.length ? (
            <div className="session-list">
              {plannerSessions.map((session) => {
                const statusTone =
                  session.status === 'completed' ? 'success' : session.status === 'missed' ? 'danger' : 'accent';
                const details = session.course_details || [];
                return (
                  <article key={session.id} className="session-card">
                    <div className="session-card__date">
                      <strong>{new Date(`${session.date}T00:00:00`).getDate()}</strong>
                      <span>
                        {new Intl.DateTimeFormat('en-GB', { month: 'short' }).format(
                          new Date(`${session.date}T00:00:00`)
                        )}
                      </span>
                    </div>
                    <div className="session-card__body">
                      <div className="session-card__top">
                        <div>
                          <h3>{session.topics}</h3>
                          <p>
                            {formatTime(session.start_time)} – {formatTime(session.end_time)} ·{' '}
                            {formatDuration(session.duration_minutes)} · {relativeDay(session.date)}
                          </p>
                        </div>
                        <Badge tone={statusTone}>{session.status_label}</Badge>
                      </div>
                      <div className="session-card__subjects">
                        {details.length ? (
                          details.map((course) => (
                            <span key={course.id} className="mini-subject" style={{ '--mini-colour': course.colour }}>
                              {course.code}
                            </span>
                          ))
                        ) : (
                          <span className="muted">No subject linked</span>
                        )}
                      </div>
                      {session.notes ? <p className="session-card__notes">{session.notes}</p> : null}
                      <div className="session-card__foot">
                        <span className="session-card__stamp">
                          {session.completed_at
                            ? `Completed ${formatDate(session.completed_at)}`
                            : `Planned on ${formatDate(session.created_at)}`}
                        </span>
                        <div className="session-card__actions">
                          {session.status === 'planned' ? (
                            <>
                              <button
                                type="button"
                                className="btn btn--soft btn--sm"
                                disabled={sessionBusy === session.id}
                                onClick={() => changeSessionStatus(session, 'complete')}
                              >
                                <Icon name="check" size={15} />
                                Complete
                              </button>
                              <button
                                type="button"
                                className="btn btn--ghost btn--sm"
                                disabled={sessionBusy === session.id}
                                onClick={() => changeSessionStatus(session, 'miss')}
                              >
                                Missed
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              className="btn btn--ghost btn--sm"
                              disabled={sessionBusy === session.id}
                              onClick={() => changeSessionStatus(session, 'reopen')}
                            >
                              <Icon name="refresh" size={15} />
                              Reopen
                            </button>
                          )}
                          <button
                            type="button"
                            className="icon-btn"
                            onClick={() => setSessionModal({ mode: 'edit', session })}
                            aria-label="Edit study session"
                          >
                            <Icon name="edit" size={16} />
                          </button>
                        </div>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="card">
              <EmptyState
                icon="clock"
                title={plannerFilter === 'history' ? 'No study history yet' : 'Your planner is clear'}
                text={
                  plannerFilter === 'history'
                    ? 'Complete or miss a planned session and it will be preserved here with a timestamp.'
                    : 'Set aside a block of time, choose the subjects, and write down what you intend to study.'
                }
                action={
                  plannerFilter !== 'history' ? (
                    <button type="button" className="btn btn--primary" onClick={() => setSessionModal({ mode: 'create' })}>
                      Plan a session
                    </button>
                  ) : null
                }
              />
            </div>
          )}
        </>
      ) : null}

      {tab === 'materials' && !anyLoading ? (
        <>
          {materials.length ? (
            <div className="material-grid">
              {materials.map((material) => (
                <article key={material.id} className="material-card">
                  <span className="material-card__icon">
                    <Icon name="folder" size={24} />
                  </span>
                  <div className="material-card__body">
                    <span className="eyebrow">Semester folder</span>
                    <h3>{material.semester}</h3>
                    <p>Opens in Google Drive</p>
                  </div>
                  <div className="material-card__actions">
                    <a
                      className="btn btn--soft btn--sm"
                      href={material.drive_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <Icon name="link" size={15} />
                      Open Drive
                    </a>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => setMaterialModal({ mode: 'edit', material })}
                      aria-label={`Edit ${material.semester}`}
                    >
                      <Icon name="edit" size={16} />
                    </button>
                  </div>
                </article>
              ))}
              <button type="button" className="material-card material-card--add" onClick={() => setMaterialModal({ mode: 'create' })}>
                <Icon name="plus" size={22} />
                <span>Add another semester folder</span>
              </button>
            </div>
          ) : (
            <div className="card">
              <EmptyState
                icon="folder"
                title="No material folders yet"
                text="Keep each semester's Google Drive folder one tap away."
                action={
                  <button type="button" className="btn btn--primary" onClick={() => setMaterialModal({ mode: 'create' })}>
                    Add a folder card
                  </button>
                }
              />
            </div>
          )}
        </>
      ) : null}

      <CourseModal
        state={courseModal}
        onClose={() => setCourseModal(null)}
        onSaved={async (message) => {
          await refreshAll();
          setCourseModal(null);
          push(message);
        }}
        onDelete={deleteCourse}
      />

      <ClassModal
        state={classModal}
        courses={courses}
        onClose={() => setClassModal(null)}
        onSaved={async (message) => {
          await refreshAll();
          setClassModal(null);
          push(message);
        }}
        onDelete={deleteEntry}
      />

      <SessionModal
        state={sessionModal}
        courses={courses}
        onClose={() => setSessionModal(null)}
        onSaved={async (message) => {
          await refreshAll();
          setSessionModal(null);
          push(message);
        }}
        onDelete={deleteSession}
      />

      <MaterialModal
        state={materialModal}
        onClose={() => setMaterialModal(null)}
        onSaved={async (message) => {
          await refreshAll();
          setMaterialModal(null);
          push(message);
        }}
        onDelete={deleteMaterial}
      />

      {confirmElement}
    </div>
  );
}

/* --------------------------------------------------------------- Course modal */

function CourseModal({ state, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({ code: '', name: '', lecturer: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setForm({
      code: state.course?.code || '',
      name: state.course?.name || '',
      lecturer: state.course?.lecturer || '',
    });
    setError('');
  }, [open, state]);

  async function submit(event) {
    event.preventDefault();
    if (!form.code.trim()) {
      setError('Enter a course code, for example EE321.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        lecturer: form.lecturer.trim(),
      };
      if (editing) {
        await api(`/academics/courses/${state.course.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/academics/courses/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Subject updated.' : 'Subject added.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? `Edit ${state?.course?.code || 'subject'}` : 'Add a subject'}
      subtitle="Subjects link the official timetable to your study planner."
      size="sm"
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.course)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="course-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Add subject'}
          </button>
        </>
      }
    >
      <form id="course-form" className="form-grid" onSubmit={submit}>
        <Field label="Course code">
          <input
            value={form.code}
            onChange={(event) => setForm({ ...form, code: event.target.value.toUpperCase() })}
            placeholder="EE321"
            maxLength={20}
            autoFocus
          />
        </Field>
        <Field label="Course name" hint="Optional.">
          <input
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
            placeholder="Control Systems"
            maxLength={120}
          />
        </Field>
        <Field label="Lecturer" hint="Optional.">
          <input
            value={form.lecturer}
            onChange={(event) => setForm({ ...form, lecturer: event.target.value })}
            placeholder="Dr. Mushi"
            maxLength={120}
          />
        </Field>
        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}

/* ---------------------------------------------------------------- Class modal */

function ClassModal({ state, courses, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({
    course: '',
    day: 0,
    start_time: '08:00',
    end_time: '10:00',
    venue: '',
    kind: 'lecture',
    notes: '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    if (editing && state.entry) {
      setForm({
        course: String(state.entry.course),
        day: state.entry.day,
        start_time: timeInput(state.entry.start_time, '08:00'),
        end_time: timeInput(state.entry.end_time, '10:00'),
        venue: state.entry.venue || '',
        kind: state.entry.kind || 'lecture',
        notes: state.entry.notes || '',
      });
    } else {
      setForm({
        course: courses[0] ? String(courses[0].id) : '',
        day: state.day ?? 0,
        start_time: '08:00',
        end_time: '10:00',
        venue: '',
        kind: 'lecture',
        notes: '',
      });
    }
    setError('');
  }, [open, state, editing, courses]);

  async function submit(event) {
    event.preventDefault();
    if (!form.course) {
      setError('Add a subject first, then choose it here.');
      return;
    }
    if (!form.start_time || !form.end_time) {
      setError('Enter a start and end time.');
      return;
    }
    if (form.end_time <= form.start_time) {
      setError('The end time must be after the start time.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        course: Number(form.course),
        day: Number(form.day),
        start_time: form.start_time,
        end_time: form.end_time,
        venue: form.venue.trim(),
        kind: form.kind,
        notes: form.notes.trim(),
      };
      if (editing) {
        await api(`/academics/timetable/${state.entry.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/academics/timetable/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Class updated.' : 'Class added to the timetable.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'Edit class' : 'Add a timetable class'}
      subtitle="This is the official weekly timetable. Personal study lives in the planner."
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.entry)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="class-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Add class'}
          </button>
        </>
      }
    >
      <form id="class-form" className="form-grid" onSubmit={submit}>
        {courses.length ? (
          <Field label="Subject">
            <select value={form.course} onChange={(event) => setForm({ ...form, course: event.target.value })}>
              {courses.map((course) => (
                <option key={course.id} value={course.id}>
                  {course.code}
                  {course.name ? ` — ${course.name}` : ''}
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <InlineError>Add a subject before scheduling a class.</InlineError>
        )}

        <div className="form-row form-row--two">
          <Field label="Day">
            <select value={form.day} onChange={(event) => setForm({ ...form, day: Number(event.target.value) })}>
              {DAY_NAMES.map((day, index) => (
                <option key={day} value={index}>
                  {day}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Type">
            <select value={form.kind} onChange={(event) => setForm({ ...form, kind: event.target.value })}>
              {CLASS_KIND_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <div className="form-row form-row--two">
          <Field label="Starts">
            <input
              type="time"
              value={form.start_time}
              onChange={(event) => setForm({ ...form, start_time: event.target.value })}
            />
          </Field>
          <Field label="Ends">
            <input
              type="time"
              value={form.end_time}
              onChange={(event) => setForm({ ...form, end_time: event.target.value })}
            />
          </Field>
        </div>

        <Field label="Venue" hint="Optional.">
          <input
            value={form.venue}
            onChange={(event) => setForm({ ...form, venue: event.target.value })}
            placeholder="TX04, PB 06, Computer Lab…"
            maxLength={120}
          />
        </Field>

        <Field label="Notes" hint="Optional.">
          <input
            value={form.notes}
            onChange={(event) => setForm({ ...form, notes: event.target.value })}
            placeholder="Group presentation day, bring calculator…"
            maxLength={240}
          />
        </Field>

        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}

/* -------------------------------------------------------------- Session modal */

function SessionModal({ state, courses, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({
    topics: '',
    courses: [],
    date: todayISO(),
    start_time: '18:00',
    end_time: '20:00',
    notes: '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    if (editing && state.session) {
      setForm({
        topics: state.session.topics || '',
        courses: (state.session.courses || []).map(Number),
        date: state.session.date || todayISO(),
        start_time: timeInput(state.session.start_time, '18:00'),
        end_time: timeInput(state.session.end_time, '20:00'),
        notes: state.session.notes || '',
      });
    } else {
      setForm({
        topics: '',
        courses: [],
        date: todayISO(),
        start_time: '18:00',
        end_time: '20:00',
        notes: '',
      });
    }
    setError('');
  }, [open, state, editing]);

  function toggleCourse(id) {
    setForm((current) => ({
      ...current,
      courses: current.courses.includes(id)
        ? current.courses.filter((value) => value !== id)
        : [...current.courses, id],
    }));
  }

  async function submit(event) {
    event.preventDefault();
    if (!form.topics.trim()) {
      setError('Write down what you intend to study.');
      return;
    }
    if (!form.date) {
      setError('Choose a date for this session.');
      return;
    }
    if (form.end_time <= form.start_time) {
      setError('The end time must be after the start time.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        topics: form.topics.trim(),
        courses: form.courses,
        date: form.date,
        start_time: form.start_time,
        end_time: form.end_time,
        notes: form.notes.trim(),
      };
      if (editing) {
        await api(`/academics/study-sessions/${state.session.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/academics/study-sessions/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Study session updated.' : 'Study session planned.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'Edit study session' : 'Plan a study session'}
      subtitle="Personal study is deliberately separate from your official timetable."
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.session)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="session-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Plan session'}
          </button>
        </>
      }
    >
      <form id="session-form" className="form-grid" onSubmit={submit}>
        <Field label="Topics" hint="What exactly will you work through?">
          <input
            value={form.topics}
            onChange={(event) => setForm({ ...form, topics: event.target.value })}
            placeholder="Problem set 3, chapter 4 revision…"
            maxLength={200}
            autoFocus
          />
        </Field>

        <div className="field">
          <span className="field__label">Subjects</span>
          {courses.length ? (
            <div className="chip-select">
              {courses.map((course) => {
                const selected = form.courses.includes(course.id);
                return (
                  <button
                    key={course.id}
                    type="button"
                    className={`chip-select__item${selected ? ' is-selected' : ''}`}
                    onClick={() => toggleCourse(course.id)}
                    aria-pressed={selected}
                  >
                    <span style={{ background: course.colour }} />
                    {course.code}
                  </button>
                );
              })}
            </div>
          ) : (
            <p className="field__hint">No subjects yet. You can still plan a session without one.</p>
          )}
        </div>

        <Field label="Date">
          <input
            type="date"
            value={form.date}
            onChange={(event) => setForm({ ...form, date: event.target.value })}
          />
        </Field>

        <div className="form-row form-row--two">
          <Field label="Starts">
            <input
              type="time"
              value={form.start_time}
              onChange={(event) => setForm({ ...form, start_time: event.target.value })}
            />
          </Field>
          <Field label="Ends">
            <input
              type="time"
              value={form.end_time}
              onChange={(event) => setForm({ ...form, end_time: event.target.value })}
            />
          </Field>
        </div>

        <Field label="Notes" hint="Optional.">
          <textarea
            value={form.notes}
            onChange={(event) => setForm({ ...form, notes: event.target.value })}
            placeholder="Where you will study, what to bring, how you will check your understanding…"
            rows={3}
          />
        </Field>

        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}

/* ------------------------------------------------------------- Material modal */

function MaterialModal({ state, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({ semester: '', drive_url: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setForm({
      semester: state.material?.semester || '',
      drive_url: state.material?.drive_url || '',
    });
    setError('');
  }, [open, state]);

  async function submit(event) {
    event.preventDefault();
    if (!form.semester.trim()) {
      setError('Give this folder a name, for example “Semester 2 — 2026”.');
      return;
    }
    if (!/^https?:\/\/([a-z0-9-]+\.)*drive\.google\.com\/|^https?:\/\/docs\.google\.com\//i.test(form.drive_url.trim())) {
      setError('Paste a Google Drive folder link.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = { semester: form.semester.trim(), drive_url: form.drive_url.trim() };
      if (editing) {
        await api(`/academics/materials/${state.material.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/academics/materials/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Material card updated.' : 'Material folder added.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'Edit folder card' : 'Add a semester folder'}
      subtitle="Only a Google Drive folder link is stored — files stay in your Drive."
      size="sm"
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.material)}>
              <Icon name="trash" size={15} />
              Remove
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="material-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Add folder'}
          </button>
        </>
      }
    >
      <form id="material-form" className="form-grid" onSubmit={submit}>
        <Field label="Semester or collection">
          <input
            value={form.semester}
            onChange={(event) => setForm({ ...form, semester: event.target.value })}
            placeholder="3rd year materials"
            maxLength={120}
            autoFocus
          />
        </Field>
        <Field label="Google Drive folder link">
          <input
            type="url"
            value={form.drive_url}
            onChange={(event) => setForm({ ...form, drive_url: event.target.value })}
            placeholder="https://drive.google.com/drive/folders/…"
            maxLength={500}
          />
        </Field>
        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}
