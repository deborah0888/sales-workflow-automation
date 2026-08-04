import React from 'react';
import { Clock } from 'lucide-react';

function formatTime(ts) {
  const d = new Date(ts);
  return d.toLocaleTimeString('en-US', { hour12: false });
}

export default function Timeline({ events = [] }) {
  return (
    <div className="glass-panel rounded-xl p-4 flex flex-col h-[400px]">
      <div className="flex items-center gap-2 pb-3 border-b border-white/5 mb-3 shrink-0">
        <Clock size={14} className="text-brand-500" />
        <span className="text-xs font-mono font-semibold tracking-wider text-slate-400">EXECUTION TIMELINE</span>
      </div>
      <div className="flex-1 overflow-y-auto pr-1">
        {events.length === 0 ? (
          <div className="h-full flex items-center justify-center text-slate-600 italic text-xs">
            No events yet.
          </div>
        ) : (
          <div className="relative border-l border-white/10 ml-2 space-y-3">
            {events.map((ev, idx) => (
              <div key={idx} className="relative pl-4">
                <span className={`absolute -left-[5px] top-1 w-2 h-2 rounded-full ring-4 ring-[#0c1220] ${
                  ev.type === 'error' ? 'bg-red-500' : ev.type === 'success' ? 'bg-emerald-500' : ev.type === 'step_change' ? 'bg-brand-500' : 'bg-slate-500'
                }`} />
                <p className="text-[10px] font-mono text-slate-500">{formatTime(ev.timestamp)}</p>
                <p className="text-xs text-slate-300 leading-snug">
                  <span className="font-semibold text-slate-400">{ev.agent}</span>{' '}
                  {ev.message}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
