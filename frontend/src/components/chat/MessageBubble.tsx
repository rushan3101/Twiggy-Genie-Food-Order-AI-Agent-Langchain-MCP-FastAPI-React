import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { AlertCircle, Sparkles, User } from 'lucide-react';
import type { ChatMessage } from '../../types/chat';
import { ToolTrace } from './ToolTrace';

export function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === 'user';

  if (
    !isUser &&
    !message.content &&
    !message.isStreaming &&
    !message.isError &&
    (!message.tools || message.tools.length === 0)
  ) {
    return null;
  }

  if (isUser) {
    return (
      <div className="flex items-start justify-end gap-2.5">
        <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-ink px-4 py-2.5 text-[15px] leading-relaxed text-white shadow-xs sm:max-w-[70%]">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#ECE7E0] text-ink">
          <User className="h-3.5 w-3.5" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2.5">
      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600 ring-1 ring-brand-100">
        {message.isError ? <AlertCircle className="h-4 w-4 text-red-500" /> : <Sparkles className="h-3.5 w-3.5" />}
      </div>
      <div className="min-w-0 max-w-[88%] flex-1 sm:max-w-[78%]">
        {message.tools && message.tools.length > 0 && <ToolTrace tools={message.tools} />}
        {(message.content || message.isStreaming || message.isError) && (
          <div
            className={
              message.isError
                ? 'rounded-2xl rounded-tl-sm border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800'
                : 'rounded-2xl rounded-tl-sm border border-border-subtle bg-white px-4 py-3 text-ink shadow-xs'
            }
          >
            {message.content ? (
              <div className="genie-prose overflow-x-auto">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
              </div>
            ) : message.isStreaming ? (
              <div className="flex items-center gap-1.5 py-1 text-sm text-ink-muted">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-500" />
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-500 [animation-delay:150ms]" />
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-500 [animation-delay:300ms]" />
              </div>
            ) : null}
          </div>
        )}
      </div>
    </div>
  );
}
