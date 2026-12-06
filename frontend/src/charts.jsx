import React from 'react';
import { formatCompactMoney } from './utils.js';

function maxOf(series) {
  const values = series.flatMap((item) => item.data.map((value) => Number(value) || 0));
  return Math.max(1, ...values);
}

function niceTicks(max, count = 4) {
  return Array.from({ length: count + 1 }, (_, index) => (max / count) * index);
}

function formatTick(value, currency) {
  if (currency) return formatCompactMoney(value);
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(value);
}

export function LineChart({ labels, series, currency = false, height = 250 }) {
  const width = 760;
  const pad = { left: 48, right: 18, top: 22, bottom: 34 };
  const innerWidth = width - pad.left - pad.right;
  const innerHeight = height - pad.top - pad.bottom;
  const max = maxOf(series);
  const ticks = niceTicks(max);
  const data = series[0]?.data || [];
  const count = Math.max(1, data.length);
  const step = count > 1 ? innerWidth / (count - 1) : 0;
  const points = data.map((value, index) => {
    const x = count > 1 ? pad.left + step * index : pad.left + innerWidth / 2;
    const y = pad.top + innerHeight - (Number(value) / max) * innerHeight;
    return { x, y, value: Number(value) || 0, label: labels[index] };
  });
  const path = points.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`).join(' ');
  const area = points.length
    ? `${path} L ${points[points.length - 1].x} ${pad.top + innerHeight} L ${points[0].x} ${pad.top + innerHeight} Z`
    : '';

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={series[0]?.name || 'Progress chart'}>
        <defs>
          <linearGradient id="chart-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.34" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.01" />
          </linearGradient>
        </defs>
        {ticks.map((tick, index) => {
          const y = pad.top + innerHeight - (tick / max) * innerHeight;
          return (
            <g key={index}>
              <line x1={pad.left} x2={width - pad.right} y1={y} y2={y} className="chart__grid" />
              <text x={pad.left - 10} y={y + 4} textAnchor="end" className="chart__tick">
                {formatTick(tick, currency)}
              </text>
            </g>
          );
        })}
        {area ? <path d={area} fill="url(#chart-fill)" /> : null}
        {path ? <path d={path} className="chart__line" /> : null}
        {points.map((point, index) => (
          <g key={index}>
            <circle cx={point.x} cy={point.y} r="3.4" className="chart__dot">
              <title>{`${point.label}: ${currency ? formatTick(point.value, true) : point.value}`}</title>
            </circle>
            <text x={point.x} y={height - 12} textAnchor="middle" className="chart__tick">
              {labels[index]}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function BarChart({ labels, series, currency = false, height = 250 }) {
  const width = 760;
  const pad = { left: 48, right: 18, top: 22, bottom: 34 };
  const innerWidth = width - pad.left - pad.right;
  const innerHeight = height - pad.top - pad.bottom;
  const max = maxOf(series);
  const ticks = niceTicks(max);
  const groupWidth = innerWidth / Math.max(1, labels.length);
  const barGap = 4;
  const barWidth = Math.max(
    4,
    (groupWidth * 0.58 - barGap * (series.length - 1)) / Math.max(1, series.length)
  );

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={series.map((item) => item.name).join(' and ')}>
        {ticks.map((tick, index) => {
          const y = pad.top + innerHeight - (tick / max) * innerHeight;
          return (
            <g key={index}>
              <line x1={pad.left} x2={width - pad.right} y1={y} y2={y} className="chart__grid" />
              <text x={pad.left - 10} y={y + 4} textAnchor="end" className="chart__tick">
                {formatTick(tick, currency)}
              </text>
            </g>
          );
        })}
        {labels.map((label, groupIndex) => {
          const groupStart =
            pad.left + groupWidth * groupIndex + (groupWidth - (barWidth * series.length + barGap * (series.length - 1))) / 2;
          return (
            <g key={label + groupIndex}>
              {series.map((item, seriesIndex) => {
                const value = Number(item.data[groupIndex]) || 0;
                const barHeight = (value / max) * innerHeight;
                const x = groupStart + seriesIndex * (barWidth + barGap);
                const y = pad.top + innerHeight - barHeight;
                return (
                  <rect
                    key={item.name}
                    x={x}
                    y={y}
                    width={barWidth}
                    height={Math.max(barHeight, value > 0 ? 2 : 0)}
                    rx={Math.min(5, barWidth / 2)}
                    className={`chart__bar chart__bar--${seriesIndex}`}
                  >
                    <title>{`${label} · ${item.name}: ${currency ? formatTick(value, true) : value}`}</title>
                  </rect>
                );
              })}
              <text x={groupStart + (barWidth * series.length + barGap * (series.length - 1)) / 2} y={height - 12} textAnchor="middle" className="chart__tick">
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function ChartLegend({ series }) {
  if (series.length < 2) {
    return <span className="chart__legend-single">{series[0]?.name}</span>;
  }
  return (
    <div className="chart__legend">
      {series.map((item, index) => (
        <span key={item.name}>
          <i className={`chart__swatch chart__swatch--${index}`} />
          {item.name}
        </span>
      ))}
    </div>
  );
}

export function Sparkbars({ values }) {
  const max = Math.max(1, ...values);
  return (
    <div className="sparkbars" aria-hidden="true">
      {values.map((value, index) => (
        <span key={index} style={{ height: `${Math.max(8, (value / max) * 100)}%` }} />
      ))}
    </div>
  );
}
