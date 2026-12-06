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
import { BarChart, ChartLegend } from './charts.jsx';
import { Icon } from './icons.jsx';
import { TRANSACTION_CATEGORY_OPTIONS, labelFor } from './constants.js';
import { formatDate, formatMoney, plural, todayISO } from './utils.js';

const HISTORY_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'income', label: 'Income' },
  { value: 'expense', label: 'Expenses' },
];

const BREAKDOWN_FILTERS = [
  { value: 'expense', label: 'Spending' },
  { value: 'income', label: 'Income' },
];

export default function Money() {
  const { push } = useToast();
  const [confirm, confirmElement] = useConfirm();
  const summaryRes = useResource('/money/summary/');
  const transactionsRes = useResource('/money/transactions/');
  const profileRes = useResource('/money/profile/');

  const [filter, setFilter] = useState('all');
  const [breakdownKind, setBreakdownKind] = useState('expense');
  const [modal, setModal] = useState(null);
  const [balanceOpen, setBalanceOpen] = useState(false);

  const summary = summaryRes.data;
  const transactions = transactionsRes.data || [];
  const profile = profileRes.data;

  const visibleTransactions = useMemo(
    () => transactions.filter((item) => (filter === 'all' ? true : item.kind === filter)),
    [transactions, filter]
  );

  const breakdown = useMemo(() => {
    const rows = (summary?.category_breakdown || []).filter((row) => row.kind === breakdownKind);
    return rows.sort((a, b) => b.total - a.total);
  }, [summary, breakdownKind]);

  const loading =
    !summaryRes.data && !transactionsRes.data && !profileRes.data && !summaryRes.error;
  const firstError = summaryRes.error || transactionsRes.error || profileRes.error;

  async function refreshAll(quiet = true) {
    await Promise.all([
      summaryRes.reload({ quiet }),
      transactionsRes.reload({ quiet }),
      profileRes.reload({ quiet }),
    ]);
  }

  async function saveBalance(amount) {
    await api('/money/profile/', { method: 'PATCH', body: { opening_balance: amount } });
    await refreshAll();
    setBalanceOpen(false);
    push('Opening balance updated.');
  }

  async function removeTransaction(item) {
    const ok = await confirm({
      title: 'Delete this transaction?',
      message: `“${item.description}” will be removed and your balance will update.`,
      confirmLabel: 'Delete transaction',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/money/transactions/${item.id}/`, { method: 'DELETE' });
      setModal(null);
      await refreshAll();
      push('Transaction deleted.');
    } catch (error) {
      push(error.message, 'error');
    }
  }

  if (firstError && !summary && !transactionsRes.data) {
    return (
      <>
        <PageHeader eyebrow="Money track" title="Your money, plainly" />
        <DataError
          message={firstError}
          onRetry={() => {
            summaryRes.reload();
            transactionsRes.reload();
            profileRes.reload();
          }}
        />
      </>
    );
  }

  if (loading) {
    return (
      <>
        <PageHeader eyebrow="Money track" title="Your money, plainly" />
        <div className="card">
          <LoadingBlock rows={6} />
        </div>
      </>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Money track"
        title="Your money, plainly"
        subtitle="Opening balance, income and expenses in Tanzanian shillings. No bank connections, just your own records."
        actions={
          <div className="head-actions">
            <button type="button" className="btn btn--soft" onClick={() => setBalanceOpen(true)}>
              <Icon name="wallet" size={17} />
              Opening balance
            </button>
            <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
              <Icon name="plus" size={17} />
              Add transaction
            </button>
          </div>
        }
      />

      {firstError ? <InlineError>{firstError}</InlineError> : null}

      {summary ? (
        <section className="stat-grid stat-grid--four">
          <StatCard
            icon="wallet"
            label="Current balance"
            value={formatMoney(summary.balance)}
            hint={`Opening ${formatMoney(summary.opening_balance)}`}
            tone="accent"
          />
          <StatCard icon="trend" label="Total income" value={formatMoney(summary.income)} hint="All income recorded" />
          <StatCard icon="money" label="Total expenses" value={formatMoney(summary.expenses)} hint="All spending recorded" />
          <StatCard
            icon="spark"
            label="Net movement"
            value={formatMoney(summary.income - summary.expenses)}
            hint="Income minus expenses"
          />
        </section>
      ) : null}

      <div className="money-grid">
        <section className="card chart-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">Six months</p>
              <h2>Income and spending</h2>
              <p className="card-head__sub">A simple monthly view of what came in and what went out.</p>
            </div>
            <Badge tone="neutral">TSh</Badge>
          </header>
          {summary?.monthly?.length ? (
            <>
              <BarChart
                labels={summary.monthly.map((row) => row.label.split(' ')[0])}
                series={[
                  { name: 'Income', data: summary.monthly.map((row) => row.income) },
                  { name: 'Expenses', data: summary.monthly.map((row) => row.expenses) },
                ]}
                currency
                height={260}
              />
              <div className="chart-panel__foot">
                <ChartLegend
                  series={[
                    { name: 'Income', data: [] },
                    { name: 'Expenses', data: [] },
                  ]}
                />
              </div>
            </>
          ) : (
            <EmptyState title="No monthly data yet" text="Add an income or expense and this chart will start to move." />
          )}
        </section>

        <section className="card breakdown-panel">
          <header className="card-head">
            <div>
              <p className="eyebrow">By category</p>
              <h2>Where it goes</h2>
            </div>
            <Segmented
              options={BREAKDOWN_FILTERS}
              value={breakdownKind}
              onChange={setBreakdownKind}
              label="Category breakdown type"
            />
          </header>

          {breakdown.length ? (
            <ul className="breakdown-list">
              {breakdown.map((row) => (
                <li key={`${row.kind}-${row.category}`}>
                  <div className="breakdown-list__top">
                    <span>{row.label}</span>
                    <strong>{formatMoney(row.total)}</strong>
                  </div>
                  <ProgressBar value={row.share} tone={breakdownKind === 'income' ? 'success' : 'default'} />
                  <span className="breakdown-list__share">{row.share}% of {breakdownKind === 'income' ? 'income' : 'spending'}</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              icon="wallet"
              title={`No ${breakdownKind === 'income' ? 'income' : 'spending'} categories yet`}
              text="Record a transaction and the breakdown will appear here."
            />
          )}
        </section>
      </div>

      <section className="card transactions-panel">
        <header className="card-head">
          <div>
            <p className="eyebrow">History</p>
            <h2>Every transaction</h2>
            <p className="card-head__sub">
              Balance = opening balance + income − expenses. Every record is kept.
            </p>
          </div>
          <Segmented options={HISTORY_FILTERS} value={filter} onChange={setFilter} label="Transaction filter" />
        </header>

        {visibleTransactions.length ? (
          <ul className="transaction-list">
            {visibleTransactions.map((item) => (
              <li key={item.id}>
                <button type="button" className="transaction-row" onClick={() => setModal({ mode: 'edit', transaction: item })}>
                  <span className={`transaction-row__icon transaction-row__icon--${item.kind}`}>
                    <Icon name={item.kind === 'income' ? 'arrowUpRight' : 'wallet'} size={17} />
                  </span>
                  <span className="transaction-row__body">
                    <strong>{item.description}</strong>
                    <small>
                      {item.category_label} · {formatDate(item.date)}
                    </small>
                  </span>
                  <span className={`transaction-row__amount is-${item.kind}`}>
                    {item.kind === 'income' ? '+' : '−'} {formatMoney(item.amount)}
                  </span>
                  <Icon name="chevronRight" size={16} className="muted-icon" />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            icon="wallet"
            title={filter === 'all' ? 'No transactions yet' : `No ${filter === 'income' ? 'income' : 'expenses'} yet`}
            text="Add your first record to start building an honest picture of your money."
            action={
              <button type="button" className="btn btn--primary" onClick={() => setModal({ mode: 'create' })}>
                Add a transaction
              </button>
            }
          />
        )}
      </section>

      <TransactionModal
        state={modal}
        onClose={() => setModal(null)}
        onSaved={async (message) => {
          setModal(null);
          await refreshAll();
          push(message);
        }}
        onDelete={removeTransaction}
      />

      <BalanceModal
        open={balanceOpen}
        opening={profile?.opening_balance ?? summary?.opening_balance ?? 0}
        onClose={() => setBalanceOpen(false)}
        onSave={saveBalance}
      />

      {confirmElement}
    </div>
  );
}

function TransactionModal({ state, onClose, onSaved, onDelete }) {
  const open = Boolean(state);
  const editing = state?.mode === 'edit';
  const [form, setForm] = useState({
    kind: 'expense',
    description: '',
    amount: '',
    category: 'food',
    date: todayISO(),
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const categories = useMemo(
    () => TRANSACTION_CATEGORY_OPTIONS.filter((option) => option.kind === 'both' || option.kind === form.kind),
    [form.kind]
  );

  useEffect(() => {
    if (!open) return;
    if (editing && state.transaction) {
      setForm({
        kind: state.transaction.kind,
        description: state.transaction.description || '',
        amount: String(state.transaction.amount || ''),
        category: state.transaction.category || 'other',
        date: state.transaction.date || todayISO(),
      });
    } else {
      setForm({ kind: 'expense', description: '', amount: '', category: 'food', date: todayISO() });
    }
    setError('');
  }, [open, state, editing]);

  function changeKind(kind) {
    const allowed = TRANSACTION_CATEGORY_OPTIONS.filter((option) => option.kind === 'both' || option.kind === kind);
    setForm((current) => ({
      ...current,
      kind,
      category: allowed.some((option) => option.value === current.category)
        ? current.category
        : allowed[0]?.value || 'other',
    }));
  }

  async function submit(event) {
    event.preventDefault();
    const amount = Number(form.amount);
    if (!form.description.trim()) {
      setError('Add a short description.');
      return;
    }
    if (!amount || amount <= 0) {
      setError('Enter an amount greater than zero.');
      return;
    }
    if (!form.date) {
      setError('Choose the date of this transaction.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload = {
        kind: form.kind,
        description: form.description.trim(),
        amount: form.amount,
        category: form.category,
        date: form.date,
      };
      if (editing) {
        await api(`/money/transactions/${state.transaction.id}/`, { method: 'PATCH', body: payload });
      } else {
        await api('/money/transactions/', { method: 'POST', body: payload });
      }
      await onSaved(editing ? 'Transaction updated.' : 'Transaction recorded.');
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
      title={editing ? 'Edit transaction' : 'Add a transaction'}
      subtitle="Everything is in Tanzanian shillings and stays on your own server."
      footer={
        <>
          {editing ? (
            <button type="button" className="btn btn--danger btn--delete" onClick={() => onDelete(state.transaction)}>
              <Icon name="trash" size={15} />
              Delete
            </button>
          ) : null}
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="transaction-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            {editing ? 'Save changes' : 'Record transaction'}
          </button>
        </>
      }
    >
      <form id="transaction-form" className="form-grid" onSubmit={submit}>
        <Field label="Type">
          <Segmented
            options={[
              { value: 'income', label: 'Income' },
              { value: 'expense', label: 'Expense' },
            ]}
            value={form.kind}
            onChange={changeKind}
            label="Transaction type"
          />
        </Field>

        <Field label="Amount (TSh)">
          <div className="money-input">
            <span>TSh</span>
            <input
              type="number"
              min="0.01"
              step="0.01"
              inputMode="decimal"
              value={form.amount}
              onChange={(event) => setForm({ ...form, amount: event.target.value })}
              placeholder="0.00"
              autoFocus
            />
          </div>
        </Field>

        <Field label="Description">
          <input
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            placeholder="Lunch at the cafeteria"
            maxLength={180}
          />
        </Field>

        <div className="form-row form-row--two">
          <Field label="Category">
            <select value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
              {categories.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Date">
            <input
              type="date"
              value={form.date}
              onChange={(event) => setForm({ ...form, date: event.target.value })}
            />
          </Field>
        </div>

        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}

function BalanceModal({ open, opening, onClose, onSave }) {
  const [amount, setAmount] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setAmount(String(opening ?? 0));
    setError('');
  }, [open, opening]);

  async function submit(event) {
    event.preventDefault();
    const value = Number(amount);
    if (Number.isNaN(value)) {
      setError('Enter a valid amount.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await onSave(amount);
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
      title="Opening balance"
      subtitle="The amount you had before you started tracking in Academic Hub."
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="balance-form" className="btn btn--primary" disabled={busy}>
            {busy ? <span className="btn__spinner" /> : null}
            Save balance
          </button>
        </>
      }
    >
      <form id="balance-form" className="form-grid" onSubmit={submit}>
        <div className="money-input money-input--lg">
          <span>TSh</span>
          <input
            type="number"
            step="0.01"
            inputMode="decimal"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            autoFocus
          />
        </div>
        <p className="field__hint">
          Balance = opening balance + all income − all expenses. Updating this does not change
          any transaction.
        </p>
        {error ? <InlineError>{error}</InlineError> : null}
      </form>
    </Modal>
  );
}
