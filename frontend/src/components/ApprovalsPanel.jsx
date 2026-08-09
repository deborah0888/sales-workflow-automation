import React, { useState, useEffect, useCallback } from 'react';
import { CalendarClock, Building2, User, Clock, CheckCircle2, XCircle, Loader2, ExternalLink } from 'lucide-react';

const backendHost = "localhost:8000";

function formatDateTime(iso, timezone) {
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      weekday: 'short', month: 'short', day: 'numeric',
      hour: 'numeric', minute: '2-digit',
    }) + ` (${timezone})`;
  } catch {
    return iso;
  }
}

export default function ApprovalsPanel({ refreshSignal, onDecision }) {
  const [pending, setPending] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actioningId, setActioningId] = useState(null);
  const [error, setError] = useState(null);
  const [lastDecision, setLastDecision] = useState(null); // { id, decision, ics_file, download_name } | null

  const fetchPending = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`http://${backendHost}/api/meetings/pending-approvals`);
      if (!res.ok) throw new Error("Failed to load pending approvals");
      const data = await res.json();
      setPending(data);
    } catch (err) {
      setError(err.message || "Could not reach the backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPending();
  }, [fetchPending, refreshSignal]);

  const handleDecision = async (meeting, decision) => {
    setActioningId(meeting.id);
    setError(null);
    try {
      const res = await fetch(`http://${backendHost}/api/meetings/${meeting.id}/${decision}`, {
        method: 'POST',
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `Failed to ${decision} meeting`);
      }
      setPending(prev => prev.filter(m => m.id !== meeting.id));
      setLastDecision({
        id: meeting.id,
        decision,
        title: meeting.title,
        leadName: meeting.lead_name,
        ics_file: data.ics_file,
        download_name: data.download_name,
      });
      if (onDecision) onDecision();
    } catch (err) {
      setError(err.message || `Failed to ${decision} meeting.`);
    } finally {
      setActioningId(null);
    }
  };

  return (
    <div className="glass-panel p-6 rounded-xl border border-white/5 space-y-4">
      <div className="flex items-center justify-between border-b border-white/5 pb-3">
        <div className="flex items-center gap-2">
          <CalendarClock size={18} className="text-amber-400" />
          <span className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
            Meeting Approvals
          </span>
          {pending.length > 0 && (
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-400">
              {pending.length} pending
            </span>
          )}
        </div>
        <button
          onClick={fetchPending}
          disabled={loading}
          className="text-[10px] uppercase tracking-wider font-semibold text-slate-500 hover:text-slate-300 transition disabled:opacity-40"
        >
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">
          {error}
        </div>
      )}

      {lastDecision && (
        <div
          className={`text-xs rounded-lg px-3 py-2.5 border flex items-center gap-2 ${
            lastDecision.decision === 'approve'
              ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300'
              : 'bg-slate-700/30 border-white/5 text-slate-400'
          }`}
        >
          {lastDecision.decision === 'approve' ? (
            <>
              <CheckCircle2 size={14} className="shrink-0" />
              <span>
                Meeting scheduled successfully — "{lastDecision.title}" with {lastDecision.leadName}.
                {lastDecision.download_name && (
                  <span className="text-slate-500"> ({lastDecision.download_name})</span>
                )}
              </span>
            </>
          ) : (
            <>
              <XCircle size={14} className="shrink-0" />
              <span>Meeting proposal rejected — "{lastDecision.title}" with {lastDecision.leadName}.</span>
            </>
          )}
        </div>
      )}

      {!loading && pending.length === 0 && !error && (
        <div className="text-center text-slate-500 italic text-xs py-6">
          No meetings are currently awaiting approval.
        </div>
      )}

      <div className="space-y-3">
        {pending.map((meeting) => (
          <div
            key={meeting.id}
            className="rounded-lg border border-white/5 bg-dark-900/60 p-4 space-y-3"
          >
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <CalendarClock size={14} className="text-brand-400" />
                  {meeting.title}
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                  <span className="flex items-center gap-1.5">
                    <User size={12} /> {meeting.lead_name}
                  </span>
                  {meeting.lead_company && (
                    <span className="flex items-center gap-1.5">
                      <Building2 size={12} /> {meeting.lead_company}
                    </span>
                  )}
                  <span className="flex items-center gap-1.5">
                    <Clock size={12} /> {formatDateTime(meeting.start_time, meeting.timezone)}
                  </span>
                </div>
                {meeting.approval_reason && (
                  <p className="text-xs text-slate-500 leading-relaxed max-w-2xl">
                    {meeting.approval_reason}
                  </p>
                )}
              </div>
            </div>

            <div className="flex gap-2 pt-1">
              <button
                onClick={() => handleDecision(meeting, 'approve')}
                disabled={actioningId === meeting.id}
                className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 disabled:cursor-not-allowed text-white transition"
              >
                {actioningId === meeting.id ? <Loader2 size={12} className="animate-spin" /> : <CheckCircle2 size={12} />}
                Approve
              </button>
              <button
                onClick={() => handleDecision(meeting, 'reject')}
                disabled={actioningId === meeting.id}
                className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-dark-900 border border-white/10 hover:border-red-500/40 hover:text-red-400 disabled:opacity-40 disabled:cursor-not-allowed text-slate-300 transition"
              >
                {actioningId === meeting.id ? <Loader2 size={12} className="animate-spin" /> : <XCircle size={12} />}
                Reject
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
