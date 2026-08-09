import React, { useState, useEffect, useRef } from 'react';
import { Play, RotateCcw } from 'lucide-react';
import WorkflowStatus from './components/WorkflowStatus';
import AgentLogTerminal from './components/AgentLogTerminal';
import Timeline from './components/Timeline';
import LeadTable from './components/LeadTable';
import ReportViewer from './components/ReportViewer';
import KpiBar from './components/KpiBar';
import ParticleField from './components/ParticleField';
import ApprovalsPanel from './components/ApprovalsPanel';

const AGENT_KEYS = [
  "Planner Agent",
  "Lead Prioritizer Agent",
  "Sales Strategist Agent",
  "Action Agent",
  "Verification Agent",
  "CRM Janitor Agent"
];

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [leads, setLeads] = useState([]);
  const [stats, setStats] = useState({
    leads: { total: 0, status_breakdown: { active: 0, inactive: 0, contacted: 0, converted: 0, lost: 0 }, average_conversion_probability: 0 },
    actions: { emails: { total: 0, sent: 0, failed: 0 }, tasks: { total: 0, pending: 0 }, meetings: { total: 0 } },
    industry_distribution: []
  });

  const [selectedLeadDetails, setSelectedLeadDetails] = useState(null);
  const [workflowGoal, setWorkflowGoal] = useState('Increase conversions for inactive leads');
  const [isRunning, setIsRunning] = useState(false);
  const [currentWorkflowId, setCurrentWorkflowId] = useState(null);
  const [logs, setLogs] = useState([]);
  const [activeStep, setActiveStep] = useState(null);
  const [stepStatuses, setStepStatuses] = useState({});
  const [janitorReport, setJanitorReport] = useState("");
  const [approvalsRefreshSignal, setApprovalsRefreshSignal] = useState(0);

  // New: per-agent reasoning trails + timings for the redesigned pipeline cards
  const [agentLogs, setAgentLogs] = useState({});
  const [agentTimings, setAgentTimings] = useState({});
  const [runtimeMs, setRuntimeMs] = useState(null);
  const [liveKpis, setLiveKpis] = useState({ leadsTargeted: null, emailsSent: null, accuracyPct: null });

  const runStartRef = useRef(null);
  const activeStepRef = useRef(null);
  const timerRef = useRef(null);

  const backendHost = "localhost:8000";

  // Fetch leads and stats
  const refreshData = async () => {
    try {
      const leadsRes = await fetch(`http://${backendHost}/api/leads`);
      if (leadsRes.ok) {
        const data = await leadsRes.json();
        setLeads(data);
      }

      const statsRes = await fetch(`http://${backendHost}/api/statistics`);
      if (statsRes.ok) {
        const data = await statsRes.json();
        setStats(data);
      }
    } catch (err) {
      console.error("Error fetching data:", err);
    }
  };

  useEffect(() => {
    refreshData();
  }, []);

  // Runtime timer ticks while a workflow is executing
  useEffect(() => {
    if (isRunning) {
      timerRef.current = setInterval(() => {
        if (runStartRef.current) {
          setRuntimeMs(Date.now() - runStartRef.current);
        }
      }, 100);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => timerRef.current && clearInterval(timerRef.current);
  }, [isRunning]);

  // Fetch detailed interactions for drawer
  const handleSelectLead = async (leadId) => {
    try {
      const res = await fetch(`http://${backendHost}/api/leads/${leadId}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedLeadDetails(data);
      }
    } catch (err) {
      console.error("Error fetching lead details:", err);
    }
  };

  // Lightweight regex parsing of streamed log text to derive live KPI numbers
  // without requiring any backend changes.
  const updateLiveKpisFromMessage = (message) => {
    setLiveKpis(prev => {
      const next = { ...prev };

      const foundMatch = message.match(/Found (\d+) leads/i);
      if (foundMatch) next.leadsTargeted = parseInt(foundMatch[1], 10);

      const emailSuccessMatch = message.match(/EMAIL API SUCCESS/i);
      if (emailSuccessMatch) next.emailsSent = (prev.emailsSent || 0) + 1;

      const probMatch = message.match(/Prob:\s*([\d.]+)/i);
      if (probMatch) {
        const prob = parseFloat(probMatch[1]) * 100;
        next._probSum = (prev._probSum || 0) + prob;
        next._probCount = (prev._probCount || 0) + 1;
        next.accuracyPct = next._probSum / next._probCount;
      }

      return next;
    });
  };

  const handleTriggerWorkflow = async () => {
    if (!workflowGoal.trim() || isRunning) return;

    setIsRunning(true);
    setLogs([]);
    setJanitorReport("");
    setActiveStep(null);
    activeStepRef.current = null;
    setAgentLogs({});
    setAgentTimings({});
    setLiveKpis({ leadsTargeted: null, emailsSent: null, accuracyPct: null });
    runStartRef.current = Date.now();
    setRuntimeMs(0);
    setStepStatuses({
      "Planner Agent": "idle",
      "Lead Prioritizer Agent": "idle",
      "Sales Strategist Agent": "idle",
      "Action Agent": "idle",
      "Verification Agent": "idle",
      "CRM Janitor Agent": "idle"
    });

    try {
      const res = await fetch(`http://${backendHost}/api/workflows`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ goal: workflowGoal })
      });

      if (!res.ok) {
        throw new Error("Failed to start workflow");
      }

      const workflowData = await res.json();
      const wfId = workflowData.id;
      setCurrentWorkflowId(wfId);

      const socket = new WebSocket(`ws://${backendHost}/api/workflows/${wfId}/logs`);

      socket.onopen = () => {
        const entry = { agent: "System", type: "info", message: "Connecting to agent logging channel...", timestamp: Date.now() };
        setLogs(prev => [...prev, entry]);
      };

      socket.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        const timestamp = Date.now();
        const entry = { ...payload, timestamp };

        setLogs(prev => [...prev, entry]);
        updateLiveKpisFromMessage(payload.message);

        // Attribute this log line to whichever agent is currently active,
        // building the reasoning trail shown inside each pipeline card.
        const owner = AGENT_KEYS.includes(payload.agent) ? payload.agent : activeStepRef.current;
        if (owner && payload.type !== 'step_change') {
          setAgentLogs(prev => ({
            ...prev,
            [owner]: [...(prev[owner] || []), entry]
          }));
        }

        if (payload.type === "step_change") {
          const newStep = payload.message;
          const prevStep = activeStepRef.current;
          activeStepRef.current = newStep;
          setActiveStep(newStep);

          setAgentTimings(prev => {
            const next = { ...prev };
            if (prevStep && next[prevStep]) {
              next[prevStep] = { ...next[prevStep], end: timestamp };
            }
            next[newStep] = { start: timestamp };
            return next;
          });

          setStepStatuses(prev => {
            const next = { ...prev };
            if (prevStep) next[prevStep] = "completed";
            next[newStep] = "running";
            return next;
          });
        }

        if (payload.type === "workflow_completed") {
          setIsRunning(false);
          const finishedAt = Date.now();
          setStepStatuses(prev => ({ ...prev, "CRM Janitor Agent": "completed" }));
          setAgentTimings(prev => {
            const next = { ...prev };
            const last = activeStepRef.current;
            if (last && next[last]) next[last] = { ...next[last], end: finishedAt };
            return next;
          });
          setActiveStep(null);
          activeStepRef.current = null;
          socket.close();
          fetchFinalReport(wfId);
          refreshData();
          setApprovalsRefreshSignal(prev => prev + 1);
        }

        if (payload.type === "workflow_failed") {
          setIsRunning(false);
          const failedAt = Date.now();
          setStepStatuses(prev => {
            const next = { ...prev };
            if (activeStepRef.current) next[activeStepRef.current] = "failed";
            return next;
          });
          setAgentTimings(prev => {
            const next = { ...prev };
            const last = activeStepRef.current;
            if (last && next[last]) next[last] = { ...next[last], end: failedAt };
            return next;
          });
          setActiveStep(null);
          activeStepRef.current = null;
          socket.close();
          refreshData();
        }
      };

      socket.onerror = (err) => {
        console.error("Socket error:", err);
        setIsRunning(false);
      };

    } catch (err) {
      console.error(err);
      setIsRunning(false);
    }
  };

  const fetchFinalReport = async (wfId) => {
    try {
      const res = await fetch(`http://${backendHost}/api/workflows/${wfId}`);
      if (res.ok) {
        const data = await res.json();
        const report = data.shared_state?.janitor_report?.markdown_report || "";
        setJanitorReport(report);
      }
    } catch (err) {
      console.error("Error loading final report:", err);
    }
  };

  // Prefer live-streamed KPI numbers while a run is active; fall back to
  // last-known CRM stats once idle.
  const displayLeads = isRunning && liveKpis.leadsTargeted != null ? liveKpis.leadsTargeted : stats.leads.total;
  const displayEmails = isRunning && liveKpis.emailsSent != null ? liveKpis.emailsSent : stats.actions.emails.sent;
  const displayAccuracy = isRunning && liveKpis.accuracyPct != null ? liveKpis.accuracyPct : stats.leads.average_conversion_probability * 100;

  return (
    <div className="min-h-screen flex flex-col relative">
      <ParticleField />

      {/* Premium Header with animated gradient accent bar */}
      <header className="bg-dark-900 border-b border-white/5 sticky top-0 z-40 backdrop-blur-md bg-opacity-80 relative">
        <div className="h-0.5 w-full gradient-animated" />
        <div className="max-w-7xl mx-auto flex items-center justify-between py-4 px-6">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-brand-600 to-purple-600 flex items-center justify-center font-bold text-white shadow-lg shadow-brand-500/20">
              LA
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-wider text-slate-100 uppercase">Sales Workflow Automation</h1>
              <p className="text-[10px] text-slate-500 font-medium tracking-wide">AUTONOMOUS MULTI-AGENT LARGE ACTION MODEL</p>
            </div>
            {isRunning && (
              <span className="ml-2 text-[9px] uppercase tracking-wider font-bold px-2 py-1 rounded-full bg-brand-500/10 border border-brand-500/30 text-brand-400 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-brand-400 blink-dot" /> Workflow Active
              </span>
            )}
          </div>

          <nav className="flex gap-1.5 bg-dark-900 border border-white/5 p-1 rounded-lg text-xs font-semibold">
            <button
              onClick={() => setActiveTab('dashboard')}
              className={`px-4 py-1.5 rounded-md transition ${activeTab === 'dashboard' ? 'bg-white/5 text-white font-bold' : 'text-slate-400 hover:text-white'}`}
            >
              Control Center
            </button>
            <button
              onClick={() => setActiveTab('leads')}
              className={`px-4 py-1.5 rounded-md transition ${activeTab === 'leads' ? 'bg-white/5 text-white font-bold' : 'text-slate-400 hover:text-white'}`}
            >
              CRM Database
            </button>
          </nav>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6 space-y-6 relative z-10">

        {activeTab === 'dashboard' && (
          <div className="space-y-6">

            {/* Live KPI metrics bar */}
            <KpiBar
              leadsTargeted={displayLeads}
              accuracyPct={displayAccuracy}
              emailsSent={displayEmails}
              runtimeMs={runtimeMs}
              isRunning={isRunning}
            />

            {/* Objective input bar */}
            <div className="glass-panel p-6 rounded-xl flex flex-col md:flex-row gap-4 items-end md:items-center">
              <div className="flex-1 space-y-1.5">
                <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">High-Level Sales Goal Input</label>
                <input
                  type="text"
                  value={workflowGoal}
                  onChange={(e) => setWorkflowGoal(e.target.value)}
                  disabled={isRunning}
                  placeholder="E.g., Increase conversions for inactive leads"
                  className="w-full bg-dark-900 border border-white/5 px-4 py-2.5 rounded-lg text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-brand-500/50 disabled:opacity-50"
                />
              </div>
              <button
                onClick={handleTriggerWorkflow}
                disabled={isRunning || !workflowGoal}
                className="w-full md:w-auto bg-brand-600 hover:bg-brand-700 disabled:bg-slate-700 disabled:cursor-not-allowed text-white font-semibold text-xs px-6 py-3 rounded-lg flex items-center justify-center gap-2 transition duration-200 shadow-lg shadow-brand-600/20"
              >
                {isRunning ? (
                  <>
                    <RotateCcw className="animate-spin" size={14} />
                    <span>Executing LAM Workflow...</span>
                  </>
                ) : (
                  <>
                    <Play size={14} />
                    <span>Execute Autonomous Workflow</span>
                  </>
                )}
              </button>
            </div>

            {/* Agent pipeline visualization with expandable reasoning cards */}
            <WorkflowStatus
              activeStep={activeStep}
              stepStatuses={stepStatuses}
              agentLogs={agentLogs}
              agentTimings={agentTimings}
            />

            {/* Human-in-the-loop meeting approvals (Phase 3) */}
            <ApprovalsPanel
              refreshSignal={approvalsRefreshSignal}
              onDecision={() => { refreshData(); setApprovalsRefreshSignal(prev => prev + 1); }}
            />

            {/* Split screen: Live console (left/console) + Execution timeline (right) */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <AgentLogTerminal logs={logs} onClear={() => setLogs([])} />
              <Timeline events={logs} />
            </div>

            {/* Final campaign Markdown report */}
            <ReportViewer reportText={janitorReport} />

          </div>
        )}

        {activeTab === 'leads' && (
          <div className="space-y-6">
            <LeadTable
              leads={leads}
              onSelectLead={handleSelectLead}
              selectedLeadDetails={selectedLeadDetails}
              onCloseDrawer={() => setSelectedLeadDetails(null)}
            />
          </div>
        )}

      </main>

      {/* Footer */}
      <footer className="py-6 px-6 border-t border-white/5 bg-dark-900 mt-auto relative z-10">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between text-[10px] text-slate-500 font-medium tracking-wide space-y-2 md:space-y-0">
          <p>© 2026 LARGE ACTION MODEL SALES WORKFLOW PLATFORM.</p>
          <div className="flex gap-4">
            <span>LLM: Qwen (Simulated/Ollama)</span>
            <span>ML: XGBoost Classifier</span>
            <span>Framework: Antigravity</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
