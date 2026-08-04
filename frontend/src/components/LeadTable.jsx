import React, { useState } from 'react';
import { Mail, Phone, Building2, Calendar, MessageSquare, X, BarChart3, Clock, AlertTriangle } from 'lucide-react';

export default function LeadTable({ leads, onSelectLead, selectedLeadDetails, onCloseDrawer }) {
  const [statusFilter, setStatusFilter] = useState("");

  const filteredLeads = statusFilter 
    ? leads.filter(l => l.status === statusFilter) 
    : leads;

  // Helper to color conversion probability indicators
  const getProbabilityBadge = (prob) => {
    const pct = (prob * 100).toFixed(0);
    let color = "text-red-400 bg-red-500/10 border-red-500/20";
    let barColor = "bg-red-500";
    if (prob >= 0.70) {
      color = "text-emerald-400 bg-emerald-500/10 border-emerald-500/20";
      barColor = "bg-emerald-500";
    } else if (prob >= 0.40) {
      color = "text-yellow-400 bg-yellow-500/10 border-yellow-500/20";
      barColor = "bg-yellow-500";
    }
    
    return (
      <div className="flex items-center gap-2">
        <div className="w-16 bg-white/5 rounded-full h-1.5 overflow-hidden">
          <div className={`h-full ${barColor}`} style={{ width: `${pct}%` }}></div>
        </div>
        <span className={`text-[10px] px-1.5 py-0.5 rounded-full border font-mono font-bold ${color}`}>{pct}%</span>
      </div>
    );
  };

  // Helper to style lead status badges
  const getStatusBadge = (status) => {
    const states = {
      converted: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20",
      contacted: "bg-yellow-500/10 text-yellow-400 border-yellow-500/20",
      inactive: "bg-slate-500/10 text-slate-400 border-slate-500/20",
      active: "bg-blue-500/10 text-blue-400 border-blue-500/20",
      lost: "bg-red-500/10 text-red-400 border-red-500/20"
    };
    return (
      <span className={`text-[10px] px-2 py-0.5 rounded-full border font-medium capitalize ${states[status] || "bg-white/5 text-white/50"}`}>
        {status}
      </span>
    );
  };

  return (
    <div className="relative">
      <div className="flex flex-col md:flex-row gap-4 items-start md:items-center justify-between mb-4">
        <h3 className="text-sm font-semibold tracking-wider text-slate-400 uppercase">Lead Pipeline & Machine Learning Scoring</h3>
        <div className="flex gap-2 text-xs">
          <span className="text-slate-400 font-medium py-1">Filter status:</span>
          {["", "inactive", "contacted", "converted", "lost"].map(status => (
            <button
              key={status}
              onClick={() => setStatusFilter(status)}
              className={`px-3 py-1 rounded transition border ${
                statusFilter === status 
                  ? "bg-brand-500/10 border-brand-500 text-brand-400 font-semibold" 
                  : "bg-white/5 border-white/5 text-slate-400 hover:bg-white/10"
              }`}
            >
              {status === "" ? "All" : status}
            </button>
          ))}
        </div>
      </div>

      {/* Leads Table Card */}
      <div className="glass-panel rounded-xl overflow-hidden border border-white/5">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-dark-900 border-b border-white/5 text-slate-400 font-semibold uppercase tracking-wider">
                <th className="px-6 py-3.5">Name</th>
                <th className="px-6 py-3.5">Company</th>
                <th className="px-6 py-3.5">Industry</th>
                <th className="px-6 py-3.5">Employee Count</th>
                <th className="px-6 py-3.5">CRM Status</th>
                <th className="px-6 py-3.5">Conversion Probability</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filteredLeads.length === 0 ? (
                <tr>
                  <td colSpan="6" className="px-6 py-12 text-center text-slate-500 italic">
                    No leads found matching current filter.
                  </td>
                </tr>
              ) : (
                filteredLeads.map(lead => (
                  <tr 
                    key={lead.id} 
                    onClick={() => onSelectLead(lead.id)}
                    className="hover:bg-white/5 cursor-pointer transition select-none"
                  >
                    <td className="px-6 py-4 font-semibold text-slate-200">
                      {lead.first_name} {lead.last_name}
                    </td>
                    <td className="px-6 py-4 text-slate-300">{lead.company}</td>
                    <td className="px-6 py-4 text-slate-400">{lead.industry}</td>
                    <td className="px-6 py-4 text-slate-400 font-mono">{lead.employee_count?.toLocaleString()}</td>
                    <td className="px-6 py-4">{getStatusBadge(lead.status)}</td>
                    <td className="px-6 py-4">{getProbabilityBadge(lead.conversion_probability)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Customer Interaction History slide-out drawer */}
      {selectedLeadDetails && (
        <div className="fixed inset-y-0 right-0 w-[450px] bg-[#0c1220] border-l border-white/10 z-50 shadow-2xl flex flex-col transition-all duration-300">
          {/* Drawer Header */}
          <div className="p-4 bg-dark-900 border-b border-white/5 flex items-center justify-between">
            <div>
              <h4 className="font-semibold text-sm text-slate-200">
                {selectedLeadDetails.first_name} {selectedLeadDetails.last_name}
              </h4>
              <p className="text-[10px] text-brand-400 font-medium flex items-center gap-1 mt-0.5">
                <Building2 size={10} /> {selectedLeadDetails.company} ({selectedLeadDetails.industry})
              </p>
            </div>
            <button onClick={onCloseDrawer} className="p-1 hover:bg-white/5 rounded text-slate-400 hover:text-white transition">
              <X size={16} />
            </button>
          </div>

          {/* Drawer Scrollable Content */}
          <div className="flex-1 overflow-y-auto p-5 space-y-6">
            {/* Contact details */}
            <div className="glass-card p-4 rounded-lg space-y-2">
              <h5 className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Contact Info</h5>
              <div className="space-y-1.5 text-xs text-slate-300">
                <div className="flex items-center gap-2">
                  <Mail size={12} className="text-slate-500" />
                  <a href={`mailto:${selectedLeadDetails.email}`} className="hover:underline text-brand-400">{selectedLeadDetails.email}</a>
                </div>
                {selectedLeadDetails.phone && (
                  <div className="flex items-center gap-2">
                    <Phone size={12} className="text-slate-500" />
                    <span>{selectedLeadDetails.phone}</span>
                  </div>
                )}
                <div className="flex items-center gap-2">
                  <BarChart3 size={12} className="text-slate-500" />
                  <span className="text-slate-400">ML Conversion Probability: </span>
                  <span className="font-bold text-slate-200">{(selectedLeadDetails.conversion_probability * 100).toFixed(1)}%</span>
                </div>
              </div>
            </div>

            {/* Interaction history timeline */}
            <div className="space-y-4">
              <h5 className="text-[10px] font-bold text-slate-500 uppercase tracking-wider flex items-center gap-1.5">
                <Clock size={12} /> Communication History Timeline ({selectedLeadDetails.interactions?.length || 0})
              </h5>
              
              <div className="relative border-l border-white/5 pl-4 ml-2 space-y-4">
                {selectedLeadDetails.interactions?.length === 0 ? (
                  <p className="text-xs text-slate-500 italic pl-1">No historical interactions recorded.</p>
                ) : (
                  selectedLeadDetails.interactions.map((interaction, idx) => {
                    const isPositive = interaction.sentiment === "positive";
                    const isNegative = interaction.sentiment === "negative";
                    const sentimentColor = isPositive 
                      ? "text-emerald-400 bg-emerald-500/10 border-emerald-500/20" 
                      : isNegative 
                      ? "text-red-400 bg-red-500/10 border-red-500/20" 
                      : "text-slate-400 bg-slate-500/10 border-slate-500/20";
                      
                    return (
                      <div key={interaction.id} className="relative group">
                        {/* Timeline dot */}
                        <div className="absolute -left-[21px] top-1.5 w-2 h-2 rounded-full bg-brand-500 ring-4 ring-[#0c1220]"></div>
                        
                        <div className="glass-card p-3 rounded-lg text-xs space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-300 capitalize flex items-center gap-1">
                              <MessageSquare size={10} className="text-brand-500" /> {interaction.type} ({interaction.direction})
                            </span>
                            <span className="text-[9px] text-slate-500 font-mono">
                              {new Date(interaction.interaction_date).toISOString().slice(0,10)}
                            </span>
                          </div>
                          
                          <p className="text-slate-300 font-medium">{interaction.summary}</p>
                          <p className="text-slate-400 text-[10px] italic">{interaction.notes}</p>
                          
                          <div className="flex items-center justify-between pt-1 border-t border-white/5">
                            <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded border uppercase tracking-wider ${sentimentColor}`}>
                              Sentiment: {interaction.sentiment}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
