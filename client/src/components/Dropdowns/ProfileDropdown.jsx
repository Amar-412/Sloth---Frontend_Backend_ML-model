import { useRef, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import './Dropdowns.css';

export default function ProfileDropdown({ isOpen, onClose }) {
  const { setView, isProcessingDocument } = useApp();
  const { logoutUser } = useAuth();
  const ref = useRef(null);

  useEffect(() => {
    function handleClick(e) {
      if (ref.current && !ref.current.contains(e.target)) onClose();
    }
    if (isOpen) document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="dropdown-menu profile-dropdown" ref={ref} role="menu">
      <button
        type="button"
        className="dropdown-item"
        role="menuitem"
        onClick={() => {
          if (isProcessingDocument) return;
          setView('profile');
          onClose();
        }}
        aria-disabled={isProcessingDocument}
        disabled={isProcessingDocument}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2" />
          <circle cx="12" cy="7" r="4" />
        </svg>
        Profile
      </button>
      <button
        type="button"
        className="dropdown-item dropdown-item--danger"
        role="menuitem"
        onClick={() => {
          if (isProcessingDocument) return;
          logoutUser();
          onClose();
        }}
        aria-disabled={isProcessingDocument}
        disabled={isProcessingDocument}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9" />
        </svg>
        Logout
      </button>
    </div>
  );
}
