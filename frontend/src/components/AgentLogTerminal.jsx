import React, { useEffect, useRef } from 'react';
import { Terminal, Download, Trash2 } from 'lucide-react';

// Map log/message type to a colored dot + row styling, so the console is scannable at a glance.
function getTypeMeta(type, agent) {
  if (type === 'error') return { dot: '🔴', text: 'text-red-400', bg: 'hover:bg-red-500/5' };
  if (type === 'warning') return { dot: '🟡', text: 'text-yellow-400', bg: 'hover:bg-yellow-500/5' };
  if (type === 'success' || type === 'workflow_completed') return { dot: '🟢', text: 'text-emerald-400', bg: 'hover:bg-emerald-500/5' };
  if (type === 'step_change') return { dot: '🟣', text: 'text-purple-400 font-semibold', bg: 'hover:bg-purple-500/5' };
  if ((agent || '').toLowerCase().includes('strategist')) return { dot: '🔵', text: 'text-blue-300', bg: 'hover:bg-blue-500/5' };
  return { dot: '⚪', text: 'text-slate-300', bg: 'hover:bg-white/5' };
}

export default function AgentLogTerminal({ logs, onClear }) {
  const terminalEndRef = useRef(null);

  useEffect(() => {
    terminalEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs]);

  const handleExportLogs = () => {
    const text = logs.map(l => `[${l.agent}] [${l.type.toUpperCase()}] ${l.message}`).join('\n');
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `agent_run_logs_${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="glass-panel rounded-xl overflow-hidden flex flex-col h-[400px]">
      <div className="bg-dark-900 px-4 py-2 border-b border-white/5 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <Terminal size={16} className="text-brand-500 animate-pulse" />
          <span className="text-xs font-mono font-semibold tracking-wider text-slate-400">LIVE CONSOLE</span>
        </div>
        <div className="flex gap-2">
          <button
            onClick={handleExportLogs}
            disabled={logs.length === 0}
            className="p-1 hover:bg-white/5 disabled:opacity-30 rounded text-slate-400 hover:text-white transition"
            title="Download Logs"
          >
            <Download size={14} />
          </button>
          <button
            onClick={onClear}
            disabled={logs.length === 0}
            className="p-1 hover:bg-white/5 disabled:opacity-30 rounded text-slate-400 hover:text-white transition"
            title="Clear Logs"
          >
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 font-mono text-xs leading-relaxed space-y-0.5 bg-[#05070c] selection:bg-brand-500/30">
        {logs.length === 0 ? (
          <div className="h-full flex items-center justify-center text-slate-600 italic">
            Console idle. Trigger a workflow goal above to watch agents execute.
          </div>
        ) : (
          logs.map((log, idx) => {
            const meta = getTypeMeta(log.type, log.agent);
            return (
              <div key={idx} className={`py-0.5 px-1.5 rounded flex items-start gap-2 transition-colors ${meta.bg}`}>
                <span className="shrink-0 select-none leading-[1.4]">{meta.dot}</span>
                {log.timestamp && (
                  <span className="text-slate-600 shrink-0 select-none">
                    {new Date(log.timestamp).toLocaleTimeString('en-US', { hour12: false })}
                  </span>
                )}
                <span className="text-slate-500 font-semibold select-none shrink-0">
                  [{log.agent}]
                </span>
                <span className={meta.text}>{log.message}</span>
              </div>
            );
          })
        )}
        <div ref={terminalEndRef} />
      </div>
    </div>
  );
}
