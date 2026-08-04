import React from 'react';
import { Users, Target, Mail, Timer } from 'lucide-react';

function formatRuntime(ms) {
  if (ms == null) return '—';
  const totalSeconds = ms / 1000;
  return `${totalSeconds.toFixed(1)}s`;
}

export default function KpiBar({ leadsTargeted, accuracyPct, emailsSent, runtimeMs, isRunning }) {
  const items = [
    {
      key: 'leads',
      label: 'Leads',
      value: leadsTargeted ?? '—',
      icon: <Users size={16} />,
      accent: 'text-blue-400 bg-blue-500/10 border-blue-500/25'
    },
    {
      key: 'accuracy',
      label: 'Accuracy',
      value: accuracyPct != null ? `${accuracyPct.toFixed(0)}%` : '—',
      icon: <Target size={16} />,
      accent: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/25'
    },
    {
      key: 'emails',
      label: 'Emails',
      value: emailsSent ?? '—',
      icon: <Mail size={16} />,
      accent: 'text-purple-400 bg-purple-500/10 border-purple-500/25'
    },
    {
      key: 'runtime',
      label: 'Runtime',
      value: formatRuntime(runtimeMs),
      icon: <Timer size={16} />,
      accent: 'text-yellow-400 bg-yellow-500/10 border-yellow-500/25'
    }
  ];

  return (
    <div className="glass-panel rounded-xl px-2 py-2 grid grid-cols-2 md:grid-cols-4 divide-x divide-white/5">
      {items.map(item => (
        <div key={item.key} className="flex items-center gap-3 px-4 py-2">
          <div className={`w-9 h-9 rounded-lg border flex items-center justify-center shrink-0 ${item.accent} ${
            isRunning && item.key === 'runtime' ? 'running-glow' : ''
          }`}>
            {item.icon}
          </div>
          <div className="min-w-0">
            <p className="text-[9px] font-bold text-slate-500 uppercase tracking-wider">{item.label}</p>
            <p className="text-lg font-bold text-slate-200 font-mono tabular-nums leading-tight">{item.value}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
