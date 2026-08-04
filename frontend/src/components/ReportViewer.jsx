import React from 'react';
import { FileText, Calendar, CheckSquare, ShieldCheck } from 'lucide-react';

export default function ReportViewer({ reportText }) {
  if (!reportText) {
    return (
      <div className="glass-panel p-8 rounded-xl text-center text-slate-500 italic text-sm">
        Report is compile-pending. Run a workflow above to generate the final campaign summary report.
      </div>
    );
  }

  // Simple, robust B2B markdown-like parser to render clean layouts without extra dependencies
  const parseMarkdown = (text) => {
    const lines = text.split('\n');
    const elements = [];
    let tableRows = [];
    let isTable = false;

    lines.forEach((line, index) => {
      const trimmed = line.trim();

      // Table line parser
      if (trimmed.startsWith('|')) {
        isTable = true;
        const columns = trimmed.split('|')
          .map(col => col.trim())
          .filter((col, idx, arr) => idx > 0 && idx < arr.length - 1);
        
        // Skip separator line e.g., | :--- | :--- |
        if (columns.length > 0 && !columns[0].includes('---')) {
          tableRows.push(columns);
        }
        return;
      }

      // If we were parsing a table and the line ended, flush it
      if (isTable && !trimmed.startsWith('|')) {
        isTable = false;
        if (tableRows.length > 0) {
          const headers = tableRows[0];
          const body = tableRows.slice(1);
          elements.push(
            <div key={`table-${index}`} className="my-4 overflow-x-auto rounded-lg border border-white/5">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-dark-900 border-b border-white/5 text-slate-400 font-semibold uppercase">
                    {headers.map((h, i) => <th key={i} className="px-4 py-3">{h}</th>)}
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 bg-slate-900/20">
                  {body.map((row, rIdx) => (
                    <tr key={rIdx} className="hover:bg-white/5">
                      {row.map((cell, cIdx) => <td key={cIdx} className="px-4 py-3 text-slate-300 font-medium">{cell}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
          tableRows = [];
        }
      }

      // Headers
      if (trimmed.startsWith('# ')) {
        elements.push(
          <h2 key={index} className="text-xl font-bold text-slate-100 mt-2 mb-3 border-b border-white/5 pb-2 flex items-center gap-2">
            <FileText className="text-brand-500" size={20} /> {trimmed.substring(2)}
          </h2>
        );
      } else if (trimmed.startsWith('## ')) {
        elements.push(
          <h3 key={index} className="text-sm font-bold text-slate-300 tracking-wider uppercase mt-6 mb-3 flex items-center gap-2">
            <ShieldCheck className="text-emerald-500" size={16} /> {trimmed.substring(3)}
          </h3>
        );
      } else if (trimmed.startsWith('- ')) {
        elements.push(
          <div key={index} className="flex items-start gap-2 text-xs text-slate-300 my-1 ml-4">
            <span className="text-brand-500 font-bold select-none">•</span>
            <span>{trimmed.substring(2)}</span>
          </div>
        );
      } else if (trimmed.startsWith('**')) {
        // Simple bold parser
        elements.push(<p key={index} className="text-xs text-slate-400 my-1 font-medium">{trimmed}</p>);
      } else if (trimmed) {
        elements.push(<p key={index} className="text-xs text-slate-300 leading-relaxed my-2">{trimmed}</p>);
      }
    });

    // Flush any remaining tables
    if (tableRows.length > 0) {
      const headers = tableRows[0];
      const body = tableRows.slice(1);
      elements.push(
        <div key="table-final" className="my-4 overflow-x-auto rounded-lg border border-white/5">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="bg-dark-900 border-b border-white/5 text-slate-400 font-semibold uppercase">
                {headers.map((h, i) => <th key={i} className="px-4 py-3">{h}</th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5 bg-slate-900/20">
              {body.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-white/5">
                  {row.map((cell, cIdx) => <td key={cIdx} className="px-4 py-3 text-slate-300 font-medium">{cell}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    return elements;
  };

  return (
    <div className="glass-panel p-6 rounded-xl border border-white/5 space-y-4">
      <div className="flex items-center justify-between border-b border-white/5 pb-3">
        <div className="flex items-center gap-2">
          <ShieldCheck size={18} className="text-emerald-400" />
          <span className="text-xs font-semibold tracking-wider text-slate-400 uppercase">CAMPAIGN AUDIT & SUMMARIES</span>
        </div>
      </div>
      <div className="space-y-1">
        {parseMarkdown(reportText)}
      </div>
    </div>
  );
}
