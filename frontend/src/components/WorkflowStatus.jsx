import React, { useState } from 'react';
import {
  CheckCircle2, AlertCircle, RefreshCw, Circle, ChevronDown,
  Brain, ListOrdered, Sparkles, Zap, ShieldCheck, Database
} from 'lucide-react';

const AGENT_NODES = [
  { key: "Planner Agent", title: "Planner", desc: "Decomposes objective", icon: Brain },
  { key: "Lead Prioritizer Agent", title: "Prioritizer", desc: "XGBoost scoring", icon: ListOrdered },
  { key: "Sales Strategist Agent", title: "Strategist", desc: "RAG + LLM outreach", icon: Sparkles },
  { key: "Action Agent", title: "Action Agent", desc: "APIs, tasks & emails", icon: Zap },
  { key: "Verification Agent", title: "Verifier", desc: "Log audits & retries", icon: ShieldCheck },
  { key: "CRM Janitor Agent", title: "CRM Sync", desc: "Status commit & report", icon: Database }
];

function formatElapsed(start, end) {
  if (!start) return null;
  const endTime = end || Date.now();
  const secs = (endTime - start) / 1000;
  return `${secs.toFixed(1)}s`;
}

export default function WorkflowStatus({ activeStep, stepStatuses, agentLogs = {}, agentTimings = {} }) {
  const [expanded, setExpanded] = useState(null);

  const getNodeState = (agentName) => {
    const status = stepStatuses[agentName];
    if (status === "completed") {
      return { color: "bg-emerald-500/10 border-emerald-500/80 text-emerald-400", icon: <CheckCircle2 size={16} />, label: "Success" };
    }
    if (status === "failed") {
      return { color: "bg-red-500/10 border-red-500/80 text-red-400", icon: <AlertCircle size={16} />, label: "Failed" };
    }
    if (status === "running" || activeStep === agentName) {
      return { color: "bg-brand-500/10 border-brand-500 text-brand-400 running-glow", icon: <RefreshCw size={16} className="animate-spin" />, label: "Running" };
    }
    return { color: "bg-dark-900 border-white/10 text-slate-500", icon: <Circle size={14} />, label: "Idle" };
  };

  // Progress percentage: count completed / total nodes, plus half-credit for a running node
  const completedCount = AGENT_NODES.filter(n => stepStatuses[n.key] === "completed").length;
  const runningExists = AGENT_NODES.some(n => stepStatuses[n.key] === "running" || activeStep === n.key);
  const progressPct = Math.min(
    100,
    ((completedCount + (runningExists ? 0.5 : 0)) / AGENT_NODES.length) * 100
  );

  return (
    <div className="glass-panel p-6 rounded-xl space-y-6">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold tracking-wider text-slate-400">AGENT PIPELINE</h3>
        {activeStep && (
          <span className="text-xs bg-brand-500/10 border border-brand-500/25 px-2.5 py-0.5 rounded-full text-brand-400 font-medium flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-brand-400 blink-dot" />
            Active: {activeStep}
          </span>
        )}
      </div>

      {/* Overall progress bar */}
      <div className="space-y-1.5">
        <div className="relative h-2 rounded-full bg-white/5 overflow-hidden">
          <div
            className={`h-full rounded-full gradient-animated transition-all duration-500 relative ${runningExists ? 'progress-shimmer' : ''}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <div className="flex justify-between text-[10px] text-slate-500 font-mono">
          <span>{completedCount}/{AGENT_NODES.length} agents complete</span>
          <span>{progressPct.toFixed(0)}%</span>
        </div>
      </div>

      {/* Pipeline nodes */}
      <div className="grid grid-cols-1 md:grid-cols-6 gap-3 relative">
        {AGENT_NODES.map((node, index) => {
          const { color, icon, label } = getNodeState(node.key);
          const status = stepStatuses[node.key];
          const isCompleted = status === "completed";
          const isRunning = status === "running" || activeStep === node.key;
          const isFailed = status === "failed";
          const isOpen = expanded === node.key;
          const timing = agentTimings[node.key] || {};
          const elapsed = formatElapsed(timing.start, timing.end);
          const logs = agentLogs[node.key] || [];
          const Icon = node.icon;

          return (
            <div key={node.key} className="flex flex-col items-center text-center relative z-10">
              {index > 0 && (
                <div className={`hidden md:block absolute right-[65%] top-[20px] w-[70%] h-0.5 z-[-1] border-t-2 border-dashed ${
                  isCompleted ? "border-emerald-500/40" : isRunning ? "border-brand-500/40 animate-pulse" : "border-white/5"
                }`} />
              )}

              <button
                onClick={() => setExpanded(isOpen ? null : node.key)}
                className={`w-full flex flex-col items-center rounded-xl border px-2 py-3 transition-all duration-300 ${color} ${isRunning ? 'card-glow' : ''} hover:brightness-110`}
              >
                <div className="w-9 h-9 rounded-full border-2 border-current/30 flex items-center justify-center mb-1.5">
                  {icon}
                </div>
                <Icon size={12} className="opacity-60 mb-1" />
                <p className="text-xs font-semibold text-slate-200">{node.title}</p>
                <p className="text-[9px] text-slate-500 font-medium">{node.desc}</p>
                <div className="flex items-center gap-1.5 mt-1.5">
                  <span className={`text-[9px] px-1.5 py-0.5 rounded font-mono uppercase tracking-wider font-semibold ${
                    isCompleted ? "text-emerald-400 bg-emerald-500/5" : isFailed ? "text-red-400 bg-red-500/5" : isRunning ? "text-brand-400 bg-brand-500/5" : "text-slate-600 bg-white/5"
                  }`}>
                    {label}
                  </span>
                  {elapsed && <span className="text-[9px] text-slate-500 font-mono">{elapsed}</span>}
                </div>
                <ChevronDown size={12} className={`mt-1.5 text-slate-500 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
              </button>

              {/* Expandable agent card: reasoning trail */}
              <div className="expand-panel w-full" style={{ gridTemplateRows: isOpen ? '1fr' : '0fr' }}>
                <div className="overflow-hidden">
                  <div className="mt-2 w-full text-left glass-card rounded-lg p-3 space-y-1.5 max-h-40 overflow-y-auto">
                    {logs.length === 0 ? (
                      <p className="text-[10px] text-slate-500 italic">No activity yet.</p>
                    ) : (
                      logs.map((l, i) => (
                        <p key={i} className={`text-[10px] leading-snug ${
                          l.type === 'error' ? 'text-red-400' : l.type === 'warning' ? 'text-yellow-400' : 'text-slate-400'
                        }`}>
                          <span className="mr-1 select-none">
                            {i === logs.length - 1 && isRunning ? '⏳' : '✔'}
                          </span>
                          {l.message}
                        </p>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
