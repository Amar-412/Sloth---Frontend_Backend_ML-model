import { useState, useRef, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import './ChatListItem.css';

export default function ChatListItem({ chat, isActive }) {
  const {
    selectChat,
    formatRelativeTime,
    deleteChat,
    pinChat,
    unpinChat,
    archiveChat,
    unarchiveChat,
    renameChat,
  } = useApp();

  const [menuOpen, setMenuOpen] = useState(false);
  const [isRenaming, setIsRenaming] = useState(false);
  const [renameValue, setRenameValue] = useState(chat.title);
  const menuRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    function handleClickOutside(e) {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    }
    if (menuOpen) document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [menuOpen]);

  useEffect(() => {
    if (isRenaming) inputRef.current?.focus();
  }, [isRenaming]);

  const handleRenameSubmit = () => {
    renameChat(chat.id, renameValue);
    setIsRenaming(false);
    setMenuOpen(false);
  };

  const handleRenameStart = () => {
    setRenameValue(chat.title);
    setIsRenaming(true);
    setMenuOpen(false);
  };

  return (
    <li className={`chat-list-item ${isActive ? 'active' : ''} ${chat.pinned ? 'pinned' : ''}`}>
      {isRenaming ? (
        <form
          className="chat-rename-form"
          onSubmit={(e) => {
            e.preventDefault();
            handleRenameSubmit();
          }}
        >
          <input
            ref={inputRef}
            type="text"
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            onBlur={handleRenameSubmit}
            onKeyDown={(e) => e.key === 'Escape' && setIsRenaming(false)}
            aria-label="Rename chat"
          />
        </form>
      ) : (
        <>
          <button
            type="button"
            className="chat-item"
            onClick={() => selectChat(chat.id)}
          >
            <span className="chat-item-icon">{chat.pinned ? '📌' : '📄'}</span>
            <span className="chat-item-info">
              <span className="chat-item-name">{chat.title}</span>
              <span className="chat-item-time">{formatRelativeTime(chat.updatedAt)}</span>
            </span>
          </button>
          <div className="chat-item-actions" ref={menuRef}>
            <button
              type="button"
              className="chat-menu-btn"
              onClick={(e) => {
                e.stopPropagation();
                setMenuOpen((o) => !o);
              }}
              aria-label="Chat options"
              aria-expanded={menuOpen}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                <circle cx="12" cy="5" r="2" />
                <circle cx="12" cy="12" r="2" />
                <circle cx="12" cy="19" r="2" />
              </svg>
            </button>
            {menuOpen && (
              <div className="chat-context-menu" role="menu">
                <button type="button" role="menuitem" onClick={handleRenameStart}>
                  Rename
                </button>
                {chat.pinned ? (
                  <button type="button" role="menuitem" onClick={() => { unpinChat(chat.id); setMenuOpen(false); }}>
                    Unpin
                  </button>
                ) : (
                  <button type="button" role="menuitem" onClick={() => { pinChat(chat.id); setMenuOpen(false); }}>
                    Pin
                  </button>
                )}
                {chat.archived ? (
                  <button type="button" role="menuitem" onClick={() => { unarchiveChat(chat.id); setMenuOpen(false); }}>
                    Unarchive
                  </button>
                ) : (
                  <button type="button" role="menuitem" onClick={() => { archiveChat(chat.id); setMenuOpen(false); }}>
                    Archive
                  </button>
                )}
                <button
                  type="button"
                  role="menuitem"
                  className="menu-item--danger"
                  onClick={() => { deleteChat(chat.id); setMenuOpen(false); }}
                >
                  Delete
                </button>
              </div>
            )}
          </div>
        </>
      )}
    </li>
  );
}
