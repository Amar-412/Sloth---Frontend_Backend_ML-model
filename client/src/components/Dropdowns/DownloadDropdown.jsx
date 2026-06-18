import { useRef, useEffect } from 'react';
import './Dropdowns.css';

const FORMATS = [
  { id: 'pdf', label: 'PDF', extension: 'pdf' },
  { id: 'docx', label: 'DOCX', extension: 'docx' },
  { id: 'json', label: 'JSON', extension: 'json' },
  { id: 'txt', label: 'TXT', extension: 'txt' },
  { id: 'png', label: 'PNG', extension: 'png' },
];

export default function DownloadDropdown({
  isOpen,
  onClose,
  fileName,
  onDownload,
  disabled,
  disabledLabel,
}) {
  const ref = useRef(null);

  useEffect(() => {
    function handleClick(e) {
      if (ref.current && !ref.current.contains(e.target)) onClose();
    }
    if (isOpen) document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [isOpen, onClose]);

  const handleDownload = (format) => {
    if (disabled) return;
    onDownload?.(format);
    onClose();
  };

  if (!isOpen) return null;

  return (
    <div className="dropdown-anchor" ref={ref}>
      <div className="dropdown-menu download-dropdown visible" role="menu">
        {FORMATS.map((f) => (
          <button
            key={f.id}
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => handleDownload(f.id)}
            disabled={disabled}
            title={disabled ? disabledLabel || 'Generate structured analysis first' : `Download ${fileName} as ${f.label}`}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M7 10l5 5 5-5M12 15V3" />
            </svg>
            {f.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export { FORMATS as ANALYSIS_DOWNLOAD_FORMATS };
