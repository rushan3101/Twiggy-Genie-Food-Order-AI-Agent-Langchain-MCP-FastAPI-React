import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  LogOut,
  MessageSquare,
  Package,
  Plus,
  Settings,
  Trash2,
  X,
} from 'lucide-react';
import { BrandLogo } from '../common/BrandLogo';
import { useAppState } from '../../contexts/AppStateContext';
import { useAuth } from '../../contexts/AuthContext';
import type { Conversation } from '../../types/conversation';
import { cn, formatRelativeTime } from '../../utils/format';

interface AppLayoutProps {
  children: React.ReactNode;
  conversations?: Conversation[];
  activeThreadId?: string | null;
  onNewChat?: () => void;
  onSelectConversation?: (threadId: string) => void;
  onDeleteConversation?: (threadId: string) => void;
  sidebarOpen: boolean;
  onCloseSidebar: () => void;
  rightPanel?: React.ReactNode;
}

export function AppLayout({
  children,
  conversations: conversationsProp,
  activeThreadId,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  sidebarOpen,
  onCloseSidebar,
  rightPanel,
}: AppLayoutProps) {
  const { user, logout } = useAuth();
  const { conversations: sharedConversations, removeConversation, loadConversations } = useAppState();
  const location = useLocation();
  const navigate = useNavigate();

  const conversations = conversationsProp ?? sharedConversations;

  React.useEffect(() => {
    if (!conversationsProp && sharedConversations.length === 0) {
      void loadConversations();
    }
  }, [conversationsProp, sharedConversations.length, loadConversations]);

  const handleDeleteConv = (threadId: string) => {
    if (onDeleteConversation) {
      onDeleteConversation(threadId);
    } else {
      void removeConversation(threadId);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex h-full flex-col border-r border-border-subtle bg-white">
      <div className="flex items-center justify-between px-4 py-4">
        <Link to="/" onClick={onCloseSidebar}>
          <BrandLogo />
        </Link>
        <button
          type="button"
          onClick={onCloseSidebar}
          aria-label="Close sidebar"
          className="rounded-lg p-1.5 text-ink-muted hover:bg-[#F5F1EC] hover:text-ink lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={() => {
            if (onNewChat) {
              onNewChat();
            } else {
              navigate('/');
            }
            onCloseSidebar();
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-500 px-3.5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-600"
        >
          <Plus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      <nav className="space-y-0.5 px-3 pb-3">
        <Link
          to="/"
          onClick={onCloseSidebar}
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition',
            location.pathname === '/'
              ? 'bg-brand-50 text-brand-700'
              : 'text-ink-muted hover:bg-[#F6F3EE] hover:text-ink'
          )}
        >
          <MessageSquare className="h-4 w-4" />
          Chat
        </Link>
        <Link
          to="/orders"
          onClick={onCloseSidebar}
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition',
            location.pathname === '/orders'
              ? 'bg-brand-50 text-brand-700'
              : 'text-ink-muted hover:bg-[#F6F3EE] hover:text-ink'
          )}
        >
          <Package className="h-4 w-4" />
          Orders
        </Link>
        <Link
          to="/settings"
          onClick={onCloseSidebar}
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition',
            location.pathname === '/settings'
              ? 'bg-brand-50 text-brand-700'
              : 'text-ink-muted hover:bg-[#F6F3EE] hover:text-ink'
          )}
        >
          <Settings className="h-4 w-4" />
          Settings
        </Link>
      </nav>

      <div className="flex-1 overflow-y-auto border-t border-border-subtle px-3 py-3">
        <div className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          Conversations
        </div>
        {conversations.length === 0 ? (
          <p className="px-2 text-xs text-ink-muted">No conversations yet.</p>
        ) : (
          <ul className="space-y-1">
            {conversations.map((conv) => {
              const isActive = conv.thread_id === activeThreadId && location.pathname === '/';
              return (
                <li key={conv.thread_id} className="group flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => {
                      if (onSelectConversation) {
                        onSelectConversation(conv.thread_id);
                      } else {
                        navigate(`/?thread=${encodeURIComponent(conv.thread_id)}`);
                      }
                      onCloseSidebar();
                    }}
                    className={cn(
                      'flex min-w-0 flex-1 flex-col rounded-xl px-2.5 py-2 text-left transition',
                      isActive ? 'bg-[#F5F1EC] text-ink' : 'text-ink-muted hover:bg-[#FAF8F5] hover:text-ink'
                    )}
                  >
                    <span className="truncate text-[13px] font-medium text-ink">
                      {conv.title || 'New conversation'}
                    </span>
                    <span className="text-[11px] text-ink-muted">
                      {formatRelativeTime(conv.updated_at)}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteConv(conv.thread_id)}
                    aria-label={`Delete conversation ${conv.title}`}
                    className="rounded-lg p-1.5 text-ink-muted opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100 focus:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="border-t border-border-subtle p-3">
        <div className="flex items-center justify-between gap-2 rounded-xl bg-[#FAF8F5] px-3 py-2.5">
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-ink">
              {user?.name || user?.email?.split('@')[0] || 'User'}
            </div>
            <div className="truncate text-[11px] text-ink-muted">
              {[user?.city, user?.diet].filter(Boolean).join(' · ') || user?.email}
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            aria-label="Logout"
            title="Logout"
            className="shrink-0 rounded-lg p-1.5 text-ink-muted transition hover:bg-white hover:text-red-600"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-canvas">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile sidebar drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/35"
            onClick={onCloseSidebar}
            aria-hidden="true"
          />
          <aside className="relative z-50 h-full w-72 max-w-[85vw] shadow-xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main area */}
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">{children}</main>

      {/* Optional desktop right panel */}
      {rightPanel && (
        <aside className="hidden w-80 shrink-0 border-l border-border-subtle xl:block">
          {rightPanel}
        </aside>
      )}
    </div>
  );
}
