import { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, Loader2, XCircle } from 'lucide-react';
import type { ToolExecutionStep } from '../../types/chat';

export function ToolTrace({ tools }: { tools: ToolExecutionStep[] }) {
  const hasRunning = tools.some((t) => t.status === 'running');
  const [expanded, setExpanded] = useState(hasRunning || tools.some((t) => t.status === 'error'));

  if (!tools.length) return null;

  return (
    <div className="mb-2.5 rounded-xl border border-border-subtle bg-[#F6F3EE] px-3 py-2 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-2 font-medium text-ink-muted hover:text-ink"
      >
        <span className="flex items-center gap-1.5">
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          {hasRunning
            ? 'Working on your request...'
            : `${tools.length} step${tools.length === 1 ? '' : 's'} completed`}
        </span>
        {hasRunning ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
        ) : tools.some((t) => t.status === 'error') ? (
          <XCircle className="h-3.5 w-3.5 text-red-500" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
        )}
      </button>

      {expanded && (
        <ul className="mt-2 space-y-1.5 border-t border-border-subtle pt-2">
          {tools.map((step) => (
            <li key={step.id} className="flex items-start justify-between gap-2 text-ink">
              <span className="flex flex-col">
                <span className="font-medium">{step.label}</span>
                {step.error && (
                  <span className="mt-0.5 text-[11px] text-red-600">{step.error}</span>
                )}
              </span>
              <span className="mt-0.5 shrink-0">
                {step.status === 'running' && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
                )}
                {step.status === 'success' && (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                )}
                {step.status === 'error' && (
                  <XCircle className="h-3.5 w-3.5 text-red-500" />
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
