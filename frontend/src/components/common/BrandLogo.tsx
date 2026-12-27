import { Sparkles } from 'lucide-react';
import { cn } from '../../utils/format';

export function BrandLogo({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm">
        <Sparkles className="h-4.5 w-4.5" />
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="text-[15px] font-bold tracking-tight text-ink">Twiggy Genie</div>
          <div className="text-[11px] font-medium text-ink-muted">AI Food Assistant</div>
        </div>
      )}
    </div>
  );
}
