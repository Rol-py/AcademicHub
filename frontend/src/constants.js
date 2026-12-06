export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: 'overview' },
  { id: 'academics', label: 'Academics', icon: 'academics' },
  { id: 'workout', label: 'Workout', icon: 'workout' },
  { id: 'goals', label: 'Goals', icon: 'goals' },
  { id: 'ideas', label: 'Ideas', icon: 'ideas' },
  { id: 'money', label: 'Money', icon: 'money' },
  { id: 'settings', label: 'Settings', icon: 'settings' },
];

export function labelFor(options, value) {
  return options.find((option) => option.value === value)?.label || value || '';
}

export const CATEGORY_OPTIONS = [
  { value: 'academic', label: 'Academic' },
  { value: 'fitness', label: 'Fitness' },
  { value: 'finance', label: 'Finance' },
  { value: 'personal', label: 'Personal' },
  { value: 'career', label: 'Career' },
  { value: 'other', label: 'Other' },
];

export const CLASS_KIND_OPTIONS = [
  { value: 'lecture', label: 'Lecture' },
  { value: 'tutorial', label: 'Tutorial' },
  { value: 'lab', label: 'Practical' },
  { value: 'seminar', label: 'Seminar' },
  { value: 'other', label: 'Other' },
];

export const WORKOUT_STATUS_OPTIONS = [
  { value: 'completed', label: 'Completed' },
  { value: 'missed', label: 'Missed' },
  { value: 'rest', label: 'Rest day' },
];

export const WORKOUT_KIND_OPTIONS = [
  { value: 'running', label: 'Running' },
  { value: 'strength', label: 'Strength training' },
  { value: 'pushups', label: 'Push-ups' },
  { value: 'stretching', label: 'Stretching' },
  { value: 'cycling', label: 'Cycling' },
  { value: 'walking', label: 'Walking' },
  { value: 'other', label: 'Other' },
];

export const IDEA_STATUS_OPTIONS = [
  { value: 'new', label: 'New' },
  { value: 'exploring', label: 'Exploring' },
  { value: 'archived', label: 'Archived' },
];

export const TRANSACTION_CATEGORY_OPTIONS = [
  { value: 'allowance', label: 'Allowance', kind: 'income' },
  { value: 'salary', label: 'Salary', kind: 'income' },
  { value: 'gift', label: 'Gift', kind: 'income' },
  { value: 'savings', label: 'Savings', kind: 'income' },
  { value: 'food', label: 'Food', kind: 'expense' },
  { value: 'transport', label: 'Transport', kind: 'expense' },
  { value: 'rent', label: 'Rent', kind: 'expense' },
  { value: 'academic', label: 'Academic needs', kind: 'expense' },
  { value: 'data', label: 'Internet and data', kind: 'expense' },
  { value: 'health', label: 'Health', kind: 'expense' },
  { value: 'entertainment', label: 'Entertainment', kind: 'expense' },
  { value: 'other', label: 'Other', kind: 'both' },
];

export const THEME_OPTIONS = [
  { value: 'system', label: 'System', icon: 'monitor' },
  { value: 'light', label: 'Light', icon: 'sun' },
  { value: 'dark', label: 'Dark', icon: 'moon' },
];

export const ACCENT_OPTIONS = [
  { value: 'indigo', label: 'Indigo', color: '#6366f1' },
  { value: 'teal', label: 'Teal', color: '#14b8a6' },
  { value: 'emerald', label: 'Emerald', color: '#10b981' },
  { value: 'amber', label: 'Amber', color: '#f59e0b' },
  { value: 'rose', label: 'Rose', color: '#f43f5e' },
  { value: 'violet', label: 'Violet', color: '#8b5cf6' },
];

export const ACTIVITY_ICONS = {
  academic: 'book',
  goal: 'target',
  workout: 'flame',
  money: 'wallet',
  idea: 'bulb',
  task: 'check',
};
