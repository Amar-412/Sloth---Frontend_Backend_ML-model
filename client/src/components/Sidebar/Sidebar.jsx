import { useApp } from '../../context/AppContext';
import ChatListItem from './ChatListItem';
import './Sidebar.css';

export default function Sidebar() {
  const {
    recentChats,
    archivedChats,
    activeChatId,
    searchQuery,
    setSearchQuery,
    newChat,
    sidebarOpen,
    setSidebarOpen,
    isProcessingDocument,
  } = useApp();

  const hasAnyChats = recentChats.length > 0 || archivedChats.length > 0;

  return (
    <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
      <div className="sidebar-header">
        <div className="sidebar-logo">
          <span className="logo-emoji" aria-hidden="true">🦥</span>
          <span className="logo-text">Sloth</span>
        </div>
        <button type="button" className="sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M18 6L6 18M6 6l12 12" />
          </svg>
        </button>
      </div>

      <button
        type="button"
        className="new-chat-btn"
        onClick={newChat}
        disabled={isProcessingDocument}
        aria-disabled={isProcessingDocument}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M12 5v14M5 12h14" />
        </svg>
        New Chat
      </button>

      <div className="sidebar-search">
        <svg className="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="11" cy="11" r="8" />
          <path d="M21 21l-4.35-4.35" />
        </svg>
        <input
          type="search"
          placeholder="Search chats…"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          aria-label="Search chats"
        />
      </div>

      <div className="sidebar-section">
        <h3 className="section-label">Recents</h3>
        <ul className="chat-list">
          {!hasAnyChats && !searchQuery && (
            <li className="chat-list-empty">No chats yet — upload a file to start</li>
          )}
          {searchQuery && recentChats.length === 0 && archivedChats.length === 0 && (
            <li className="chat-list-empty">No chats found</li>
          )}
          {recentChats.map((chat) => (
            <ChatListItem key={chat.id} chat={chat} isActive={activeChatId === chat.id} />
          ))}
        </ul>

        {archivedChats.length > 0 && (
          <>
            <h3 className="section-label section-label--archived">Archived</h3>
            <ul className="chat-list chat-list--archived">
              {archivedChats.map((chat) => (
                <ChatListItem key={chat.id} chat={chat} isActive={activeChatId === chat.id} />
              ))}
            </ul>
          </>
        )}
      </div>
    </aside>
  );
}
