import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Menu, Send, ShoppingBag, Sparkles, Square } from 'lucide-react';
import { toast } from 'sonner';
import { extractApiError } from '../api/axios';
import { streamChatMessage, streamChatResume } from '../api/chat';
import {
  createConversation,
  getConversation,
} from '../api/conversations';
import { CartPanel } from '../components/cart/CartPanel';
import { MessageBubble } from '../components/chat/MessageBubble';
import { AppLayout } from '../components/layout/AppLayout';
import { ApprovalModal } from '../components/orders/ApprovalModal';
import { useAppState } from '../contexts/AppStateContext';
import { useAuth } from '../contexts/AuthContext';
import type { ChatMessage, SSEEvent, ToolExecutionStep } from '../types/chat';
import type { PendingApproval } from '../types/conversation';
import type { OrderPreview, OrderSummary } from '../types/order';
import { getToolLabel } from '../utils/format';

const STARTER_PROMPTS = [
  'Find the best-rated restaurants near me.',
  'Suggest vegetarian food under ₹300.',
  'I want to order something spicy.',
  'Recommend something based on my previous orders.',
];

export default function Chat() {
  const { user, clearUser } = useAuth();
  const {
    cart,
    latestPreview,
    conversations,
    loadConversations,
    upsertConversation,
    removeConversation,
    updateCartFromTool,
    refreshCart,
    clearCartState,
    setLatestPreview,
    recordOrder,
  } = useAppState();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [approvalSubmitting, setApprovalSubmitting] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const activeThreadRef = useRef<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    activeThreadRef.current = activeThreadId;
  }, [activeThreadId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  const openConversation = useCallback(async (threadId: string) => {
    abortRef.current?.abort();
    setIsStreaming(false);
    setActiveThreadId(threadId);
    activeThreadRef.current = threadId;
    setSearchParams({ thread: threadId }, { replace: true });
    try {
      const detail = await getConversation(threadId);
      setMessages(
        detail.messages.map((m, i) => ({
          id: `${threadId}-${i}`,
          role: m.role,
          content: m.content,
        }))
      );
      setPendingApproval(detail.pending_approval ?? null);
    } catch (err) {
      toast.error(extractApiError(err, 'Could not load conversation history.'));
    }
  }, [setSearchParams]);

  useEffect(() => {
    let mounted = true;
    void refreshCart();
    (async () => {
      const list = await loadConversations();
      if (!mounted) return;
      const requestedThread = searchParams.get('thread');
      if (requestedThread && list.some((c) => c.thread_id === requestedThread)) {
        await openConversation(requestedThread);
      }
    })();
    return () => {
      mounted = false;
      abortRef.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleNewChat = useCallback(() => {
    abortRef.current?.abort();
    setIsStreaming(false);
    setActiveThreadId(null);
    activeThreadRef.current = null;
    setMessages([]);
    setPendingApproval(null);
    setLatestPreview(null);
    setSearchParams({}, { replace: true });
  }, [setLatestPreview, setSearchParams]);

  const handleDeleteConversation = async (threadId: string) => {
    try {
      await removeConversation(threadId);
      if (activeThreadId === threadId) {
        handleNewChat();
      }
      toast.success('Conversation deleted.');
    } catch (err) {
      toast.error(extractApiError(err, 'Could not delete conversation.'));
    }
  };

  const applySSEEvent = (
    event: SSEEvent,
    assistantMsgId: string,
    targetThreadId: string
  ) => {
    // Prevent stale events from a previous conversation from leaking into the active view
    if (activeThreadRef.current !== targetThreadId) return;

    if (event.event === 'message') {
      const chunk = typeof event.data.content === 'string' ? event.data.content : '';
      if (!chunk) return;
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, content: m.content + chunk } : m))
      );
      return;
    }

    if (event.event === 'tool_start') {
      const toolName = String(event.data.tool || 'tool');
      const step: ToolExecutionStep = {
        id: `${assistantMsgId}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        tool: toolName,
        label: getToolLabel(toolName),
        status: 'running',
      };
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, tools: [...(m.tools || []), step] } : m
        )
      );
      return;
    }

    if (event.event === 'tool_result') {
      const toolName = String(event.data.tool || 'tool');
      const statusVal = event.data.status === 'error' ? 'error' : 'success';
      const resultObj =
        event.data.result && typeof event.data.result === 'object'
          ? (event.data.result as Record<string, unknown>)
          : null;
      const errDetail =
        statusVal === 'error' && resultObj && typeof resultObj.error === 'string'
          ? resultObj.error
          : undefined;

      setMessages((prev) =>
        prev.map((m) => {
          if (m.id !== assistantMsgId || !m.tools) return m;
          const idx = [...m.tools]
            .reverse()
            .findIndex((t) => t.tool === toolName && t.status === 'running');
          if (idx === -1) return m;
          const realIdx = m.tools.length - 1 - idx;
          const updated = [...m.tools];
          updated[realIdx] = { ...updated[realIdx], status: statusVal, error: errDetail };
          return { ...m, tools: updated };
        })
      );

      // Sync real cart / preview / placed order data from MCP tool results
      if (statusVal === 'success' && resultObj && resultObj.ok !== false) {
        if (toolName === 'add_to_cart' || toolName === 'view_cart') {
          if (Array.isArray(resultObj.items)) {
            updateCartFromTool(resultObj);
          } else {
            void refreshCart();
          }
        } else if (toolName === 'preview_order') {
          setLatestPreview(resultObj as unknown as OrderPreview);
        } else if (toolName === 'place_order' && typeof resultObj.id === 'string') {
          clearCartState();
          setLatestPreview(null);
          recordOrder(resultObj as unknown as OrderSummary);
          toast.success(`Order ${resultObj.id} placed!`);
        }
      }
      return;
    }

    if (event.event === 'approval_required') {
      setPendingApproval(event.data as unknown as PendingApproval);
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, isStreaming: false } : m))
      );
      return;
    }

    if (event.event === 'final') {
      const finalText = typeof event.data.content === 'string' ? event.data.content : '';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? { ...m, content: m.content || finalText, isStreaming: false }
            : m
        )
      );
      return;
    }

    if (event.event === 'error') {
      const errMsg = String(event.data.error || 'An error occurred.');
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? { ...m, content: errMsg, isStreaming: false, isError: true }
            : m
        )
      );
      toast.error(errMsg);
    }
  };

  const sendMessage = async (textToSend?: string) => {
    const text = (textToSend ?? input).trim();
    if (!text || isStreaming) return;

    setInput('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    let threadId = activeThreadId;
    if (!threadId) {
      try {
        const created = await createConversation(text.slice(0, 80));
        threadId = created.thread_id;
        setActiveThreadId(threadId);
        activeThreadRef.current = threadId;
        upsertConversation(created);
        setSearchParams({ thread: threadId }, { replace: true });
      } catch (err) {
        toast.error(extractApiError(err, 'Could not start a new conversation.'));
        return;
      }
    }

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: text,
    };
    const assistantMsgId = `a-${Date.now()}`;
    const assistantMsg: ChatMessage = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      tools: [],
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setIsStreaming(true);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChatMessage({
        threadId,
        message: text,
        signal: controller.signal,
        onUnauthorized: () => {
          clearUser();
          navigate('/login');
        },
        onEvent: (ev) => applySSEEvent(ev, assistantMsgId, threadId!),
      });
    } catch (err) {
      if (!controller.signal.aborted) {
        const errMsg = err instanceof Error ? err.message : 'Streaming failed.';
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, content: errMsg, isStreaming: false, isError: true }
              : m
          )
        );
        toast.error(errMsg);
      }
    } finally {
      if (!controller.signal.aborted) {
        setIsStreaming(false);
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId ? { ...m, isStreaming: false } : m))
        );
        void loadConversations();
      }
    }
  };

  const handleResumeApproval = async (decision: 'approve' | 'reject') => {
    if (!activeThreadId || approvalSubmitting) return;
    // Hide modal immediately on click so the user sees the streaming conversation response
    setPendingApproval(null);
    setApprovalSubmitting(true);
    const threadId = activeThreadId;

    // Reuse the trailing empty assistant placeholder if the paused turn produced no text/tools
    const lastMsg = messages[messages.length - 1];
    const canReuseLast =
      lastMsg &&
      lastMsg.role === 'assistant' &&
      !lastMsg.content &&
      (!lastMsg.tools || lastMsg.tools.length === 0);
    const assistantMsgId = canReuseLast ? lastMsg.id : `r-${Date.now()}`;

    if (canReuseLast) {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, isStreaming: true } : m))
      );
    } else {
      setMessages((prev) => [
        ...prev,
        {
          id: assistantMsgId,
          role: 'assistant',
          content: '',
          tools: [],
          isStreaming: true,
        },
      ]);
    }
    setIsStreaming(true);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChatResume({
        threadId,
        decision,
        signal: controller.signal,
        onUnauthorized: () => {
          clearUser();
          navigate('/login');
        },
        onEvent: (ev) => applySSEEvent(ev, assistantMsgId, threadId),
      });
    } catch (err) {
      if (!controller.signal.aborted) {
        const errMsg = err instanceof Error ? err.message : 'Could not resume order confirmation.';
        toast.error(errMsg);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, content: errMsg, isStreaming: false, isError: true }
              : m
          )
        );
      }
    } finally {
      setApprovalSubmitting(false);
      setIsStreaming(false);
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, isStreaming: false } : m))
      );
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void sendMessage();
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    setIsStreaming(false);
    setMessages((prev) => prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m)));
  };

  const handlePreviewCheckout = () => {
    setCartOpen(false);
    void sendMessage('Please preview my order so I can review and confirm.');
  };

  return (
    <AppLayout
      conversations={conversations}
      activeThreadId={activeThreadId}
      onNewChat={handleNewChat}
      onSelectConversation={openConversation}
      onDeleteConversation={handleDeleteConversation}
      sidebarOpen={sidebarOpen}
      onCloseSidebar={() => setSidebarOpen(false)}
      rightPanel={
        <CartPanel onPreviewCheckout={handlePreviewCheckout} disabled={isStreaming} />
      }
    >
      {/* Header */}
      <header className="flex items-center justify-between border-b border-border-subtle bg-white px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
            className="rounded-lg p-1.5 text-ink-muted hover:bg-[#F5F1EC] lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div>
            <h1 className="text-[15px] font-bold text-ink">
              {conversations.find((c) => c.thread_id === activeThreadId)?.title ||
                'Twiggy Genie'}
            </h1>
            <p className="text-[11px] text-ink-muted">
              {[user?.city, user?.diet ? `Diet: ${user.diet}` : null]
                .filter(Boolean)
                .join(' · ') || 'Ask for restaurants, menus, cart updates, or tracking'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setCartOpen(true)}
          aria-label="Open cart"
          className="relative inline-flex items-center gap-1.5 rounded-xl border border-border-subtle bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:bg-[#F5F1EC] xl:hidden"
        >
          <ShoppingBag className="h-4 w-4 text-brand-500" />
          <span>Cart</span>
          {cart.total_items > 0 && (
            <span className="rounded-full bg-brand-500 px-1.5 py-0.5 text-[10px] font-bold text-white">
              {cart.total_items}
            </span>
          )}
        </button>
      </header>

      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center py-10 text-center sm:py-16">
              <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">
                <Sparkles className="h-7 w-7" />
              </div>
              <h2 className="text-2xl font-bold tracking-tight text-ink">
                What are you craving today{user?.name ? `, ${user.name.split(' ')[0]}` : ''}?
              </h2>
              <p className="mt-2 max-w-md text-sm text-ink-muted">
                Tell me your mood, cuisine, or budget in English or Hinglish. I&apos;ll respect your
                dietary preferences and always ask before placing an order.
              </p>

              <div className="mt-8 grid w-full max-w-xl gap-2.5 sm:grid-cols-2">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="rounded-xl border border-border-subtle bg-white px-4 py-3 text-left text-sm font-medium text-ink shadow-xs transition hover:border-brand-200 hover:bg-brand-50/50"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)
          )}
          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input composer */}
      <div className="border-t border-border-subtle bg-white px-4 py-3 sm:px-6 sm:py-4">
        <div className="mx-auto max-w-3xl">
          <div className="flex items-end gap-2 rounded-2xl border border-border-subtle bg-[#FAF8F5] px-3 py-2 focus-within:border-brand-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-brand-100">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                e.target.style.height = 'auto';
                e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`;
              }}
              onKeyDown={handleKeyDown}
              placeholder="Ask Twiggy Genie to find food, update cart, or track orders..."
              className="max-h-36 flex-1 resize-none bg-transparent py-1.5 text-sm text-ink outline-none placeholder:text-ink-muted"
            />
            {isStreaming ? (
              <button
                type="button"
                onClick={handleStop}
                aria-label="Stop generating"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-ink text-white transition hover:bg-black"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="button"
                disabled={!input.trim()}
                onClick={() => void sendMessage()}
                aria-label="Send message"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-500 text-white transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
          <p className="mt-1.5 text-center text-[11px] text-ink-muted">
            Enter to send · Shift + Enter for new line
          </p>
        </div>
      </div>

      {/* Mobile Cart Slide-Over */}
      {cartOpen && (
        <div className="fixed inset-0 z-40 flex justify-end xl:hidden">
          <div
            className="fixed inset-0 bg-black/35"
            onClick={() => setCartOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-50 h-full w-80 max-w-[90vw] shadow-xl">
            <CartPanel
              onPreviewCheckout={handlePreviewCheckout}
              disabled={isStreaming}
              onClose={() => setCartOpen(false)}
            />
          </div>
        </div>
      )}

      {/* HITL Order Approval Modal */}
      {pendingApproval && (
        <ApprovalModal
          preview={latestPreview}
          submitting={approvalSubmitting}
          onApprove={() => void handleResumeApproval('approve')}
          onReject={() => void handleResumeApproval('reject')}
        />
      )}
    </AppLayout>
  );
}
