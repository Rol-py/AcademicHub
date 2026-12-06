import React, { useState } from 'react';
import { useAuth } from './auth.jsx';
import { api } from './api.js';
import { useResource } from './hooks.js';
import {
  Badge,
  DataError,
  EmptyState,
  InlineError,
  LoadingBlock,
  PageHeader,
  ProgressBar,
  Segmented,
  StatCard,
  useToast,
} from './ui.jsx';
import { BarChart, ChartLegend, LineChart } from './charts.jsx';
import { Icon } from './icons.jsx';
import {
  ACTIVITY_ICONS,
  CATEGORY_OPTIONS,
  labelFor,
} from './constants.js';
import {
  formatDate,
  formatDateTime,
  formatDuration,
  formatMoney,
  formatTime,
  greeting,
  relativeDay,
  todayISO,
} from './utils.js';

const METRICS = [
  { value: 'academics', label: 'Academics' },
  { value: 'workout', label: 'Workout' },
  { value: 'goals', label: 'Goals' },
  { value: 'money', label: 'Money' },
];

const METRIC_COPY = {
  academics: 'Study minutes completed over the last seven days.',
  workout: 'Completed workout days across the last eight weeks.',
  goals: 'Goals completed over the last six months.',
  money: 'Income and expenses over the last six months.',
};

export default function Overview({ onNavigate }) {
  const { user } = useAuth();
  const { push } = useToast();
  const overview = useResource('/overview/');
  const [metric, setMetric] = useState('academics');
  const [taskTitle, setTaskTitle] = useState('');
  const [taskBusy, setTaskBusy] = useState(false);
  const [completing, setCompleting] = useState(null);
  const [taskError, setTaskError] = useState('');

  const data = overview.data;
  const graph = data?.graphs?.[metric];
  const tasks = data?.tasks?.items || [];
  const nextClass = data?.academics?.next_class;

  async function addTask(event) {
    event.preventDefault();
    const title = taskTitle.trim();
    if (!title) {
      setTaskError('Write a short task first.');
      return;
    }
    setTaskBusy(true);
    setTaskError('');
    try {
      await api('/tasks/', {
        method: 'POST',
        body: { title, due_date: todayISO() },
      });
      setTaskTitle('');
      await overview.reload({ quiet: true });
      push('Task added to your overview.');
    } catch (error) {
      setTaskError(error.message);
    } finally {
      setTaskBusy(false);
    }
  }

  async function completeTask(task) {
    setCompleting(task.id);
    try {
      await api(`/tasks/${task.id}/complete/`, { method: 'POST' });
      await overview.reload({ quiet: true });
      push('Task completed.');
    } catch (error) {
      push(error.message, 'error');
    } finally {
      setCompleting(null);
    }
  }

  if (overview.error && !data) {
    return (
      <>
        <PageHeader eyebrow="Overview" title="Your week at a glance" />
        <DataError message={overview.error} onRetry={overview.reload} />
      </>
    );
  }

  if (!data) {
    return (
      <>
        <PageHeader eyebrow="Overview" title="Your week at a glance" />
        <div className="card">
          <LoadingBlock rows={6} />
        </div>
      </>
    );
  }

  const academic = data.academics;
  const workout = data.workout;
  const goals = data.goals;
  const money = data.money;
  const recent = data.recent || [];

  return (
    <div className="page">
      <PageHeader
        eyebrow={new Intl.DateTimeFormat('en-GB', {
          weekday: 'long',
          day: 'numeric',
          month: 'long',
        }).format(new Date())}
        title={`${greeting()}, ${user?.display_name || user?.username}`}
        subtitle="A quiet command centre for the things you are building."
        actions={
          <div className="head-actions">
            <button type="button" className="btn btn--soft" onClick={() => onNavigate('academics')}>
              <Icon name="book" size={17} />
              Study planner
            </button>
            <button type="button" className="btn btn--primary" onClick={() => onNavigate('workout')}>
              <Icon name="plus" size={17} />
              Log workout
            </button>
          </div>
        }
      />

      {overview.error ? <InlineError>{overview.error}</InlineError> : null}

      <section className="stat-grid" aria-label="Summary">
        <StatCard
          icon="academics"
          label="Academic progress"
          value={`${academic.completion_rate}%`}
          hint={`${academic.completed_sessions} of ${academic.total_sessions} sessions this week · ${formatDuration(
            academic.study_minutes
          )} studied`}
          tone="accent"
        />
        <StatCard
          icon="flame"
          label="Workout consistency"
          value={`${workout.consistency}%`}
          hint={`${workout.streak}-day streak · ${formatDuration(workout.minutes)} this month`}
        />
        <StatCard
          icon="target"
          label="Goal completion"
          value={`${goals.completion_rate}%`}
          hint={`${goals.active} active · ${goals.completed} of ${goals.total} completed`}
        />
        <StatCard
          icon="wallet"
          label="Current balance"
          value={formatMoney(money.balance)}
          hint={`Income ${formatMoney(money.income)} · Expenses ${formatMoney(money.expenses)}`}
        />
      </section>

      <div className="overview-grid">
        <section className="card chart-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">Momentum</p>
              <h2>Your recent rhythm</h2>
              <p className="card-head__sub">{METRIC_COPY[metric]}</p>
            </div>
            <Segmented options={METRICS} value={metric} onChange={setMetric} label="Choose chart metric" />
          </header>

          {graph ? (
            <>
              {metric === 'academics' ? (
                <LineChart labels={graph.labels} series={graph.series} height={260} />
              ) : (
                <BarChart
                  labels={graph.labels}
                  series={graph.series}
                  currency={metric === 'money'}
                  height={260}
                />
              )}
              <div className="chart-panel__foot">
                <ChartLegend series={graph.series} />
                <button type="button" className="link-btn" onClick={() => onNavigate(metric === 'workout' ? 'workout' : metric)}>
                  Open {METRICS.find((item) => item.value === metric)?.label}
                  <Icon name="arrowUpRight" size={14} />
                </button>
              </div>
            </>
          ) : (
            <EmptyState title="No chart yet" text="Add a little activity and this view will come to life." />
          )}
        </section>

        <section className="card next-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">Next up</p>
              <h2>Your next class</h2>
            </div>
            <Badge tone="accent">{academic.weekly_classes} weekly</Badge>
          </header>

          {nextClass ? (
            <div className="next-class">
              <span className="next-class__bar" style={{ background: nextClass.colour }} />
              <div className="next-class__body">
                <div className="next-class__meta">
                  <Badge tone="neutral">{nextClass.kind_label}</Badge>
                  <span>{relativeDay(nextClass.occurs_on)}</span>
                </div>
                <strong>{nextClass.course}</strong>
                <span className="next-class__name">{nextClass.course_name || 'Scheduled class'}</span>
                <div className="next-class__facts">
                  <span>
                    <Icon name="clock" size={15} />
                    {formatTime(nextClass.start_time)} – {formatTime(nextClass.end_time)}
                  </span>
                  {nextClass.venue ? (
                    <span>
                      <Icon name="calendar" size={15} />
                      {nextClass.venue}
                    </span>
                  ) : null}
                </div>
              </div>
            </div>
          ) : (
            <EmptyState
              icon="calendar"
              title="No classes on the timetable"
              text="Add your official timetable to see what is coming next."
              action={
                <button type="button" className="btn btn--soft" onClick={() => onNavigate('academics')}>
                  Open timetable
                </button>
              }
            />
          )}

          <div className="next-panel__split">
            <div>
              <span className="mini-label">Upcoming study</span>
              <strong>{academic.upcoming_sessions}</strong>
              <small>planned sessions</small>
            </div>
            <div>
              <span className="mini-label">This month</span>
              <strong>{workout.completed_days}</strong>
              <small>workout days</small>
            </div>
          </div>
        </section>

        <section className="card tasks-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">Outstanding</p>
              <h2>Tasks that need you</h2>
            </div>
            <Badge tone={data.tasks.open_count ? 'warning' : 'success'} dot>
              {data.tasks.open_count} open
            </Badge>
          </header>

          <form className="quick-add" onSubmit={addTask}>
            <input
              type="text"
              value={taskTitle}
              onChange={(event) => setTaskTitle(event.target.value)}
              placeholder="Add a small task for today…"
              maxLength={200}
              aria-label="New task"
            />
            <button type="submit" className="icon-btn icon-btn--solid" disabled={taskBusy} aria-label="Add task">
              {taskBusy ? <span className="btn__spinner" /> : <Icon name="plus" size={17} />}
            </button>
          </form>
          {taskError ? <InlineError>{taskError}</InlineError> : null}

          {tasks.length ? (
            <ul className="task-list">
              {tasks.map((task) => (
                <li key={task.id} className={completing === task.id ? 'is-busy' : ''}>
                  <button
                    type="button"
                    className="task-check"
                    onClick={() => completeTask(task)}
                    disabled={completing === task.id}
                    aria-label={`Complete ${task.title}`}
                  >
                    <Icon name="check" size={14} />
                  </button>
                  <div className="task-list__body">
                    <strong>{task.title}</strong>
                    {task.due_date ? (
                      <span className={task.is_overdue ? 'text-danger' : task.is_due_today ? 'text-warning' : ''}>
                        {task.is_overdue ? 'Overdue · ' : task.is_due_today ? 'Due today · ' : 'Due '}
                        {formatDate(task.due_date)}
                      </span>
                    ) : (
                      <span>No due date</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              icon="check"
              title="Nothing outstanding"
              text="A clear list is a good place to start. Add a task above when something comes up."
            />
          )}
        </section>

        <section className="card activity-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">Recently</p>
              <h2>Latest activity</h2>
            </div>
            <Icon name="trend" size={18} className="muted-icon" />
          </header>

          {recent.length ? (
            <ol className="activity-list">
              {recent.map((row, index) => (
                <li key={`${row.at}-${index}`}>
                  <span className={`activity-list__icon activity-list__icon--${row.kind}`}>
                    <Icon name={ACTIVITY_ICONS[row.kind] || 'spark'} size={16} />
                  </span>
                  <div className="activity-list__body">
                    <strong>{row.title}</strong>
                    <span>{row.detail}</span>
                  </div>
                  <time dateTime={row.at}>{formatDateTime(row.at)}</time>
                </li>
              ))}
            </ol>
          ) : (
            <EmptyState
              icon="spark"
              title="Your story starts here"
              text="Complete a study session, a goal or a workout and it will appear in this timeline."
            />
          )}
        </section>
      </div>

      <section className="jump-grid" aria-label="Jump to a section">
        <button type="button" className="jump-card" onClick={() => onNavigate('goals')}>
          <span className="jump-card__icon" style={{ background: 'var(--accent-soft)' }}>
            <Icon name="target" size={19} />
          </span>
          <span>
            <strong>{goals.active} active goals</strong>
            <small>{goals.active ? 'Keep the next step small.' : 'Set a direction for the semester.'}</small>
          </span>
          <Icon name="chevronRight" size={16} />
        </button>
        <button type="button" className="jump-card" onClick={() => onNavigate('ideas')}>
          <span className="jump-card__icon" style={{ background: 'var(--surface-3)' }}>
            <Icon name="bulb" size={19} />
          </span>
          <span>
            <strong>Capture an idea</strong>
            <small>Lightweight notes that can become goals.</small>
          </span>
          <Icon name="chevronRight" size={16} />
        </button>
        <button type="button" className="jump-card" onClick={() => onNavigate('money')}>
          <span className="jump-card__icon" style={{ background: 'var(--surface-3)' }}>
            <Icon name="wallet" size={19} />
          </span>
          <span>
            <strong>Review your money</strong>
            <small>Opening balance, income and spending.</small>
          </span>
          <Icon name="chevronRight" size={16} />
        </button>
      </section>
    </div>
  );
}
