import { useRef, useState } from 'react';
import './UploadBox.css';

const ACCEPTED = '.pdf,.csv,.docx,.txt';
const MAX_SIZE = 25 * 1024 * 1024;

export default function UploadBox({ onUpload, disabled = false }) {
  const inputRef = useRef(null);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState('');

  const handleFile = (file) => {
    if (disabled) return;
    setError('');
    if (!file) return;
    if (file.size > MAX_SIZE) {
      setError('File exceeds 25MB limit.');
      return;
    }
    onUpload(file);
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files[0];
    handleFile(file);
  };

  return (
    <div
      className={`upload-box ${dragOver ? 'drag-over' : ''} ${disabled ? 'upload-box--disabled' : ''}`}
      onDragOver={(e) => {
        if (disabled) return;
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={onDrop}
      onClick={() => !disabled && inputRef.current?.click()}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
      onKeyDown={(e) => e.key === 'Enter' && !disabled && inputRef.current?.click()}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED}
        className="upload-input"
        disabled={disabled}
        onChange={(e) => handleFile(e.target.files[0])}
        aria-hidden
      />
      <div className="upload-icon">
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12" />
        </svg>
      </div>
      <p className="upload-title">Drop your data. Sloth will handle it.</p>
      <p className="upload-formats">
        PDF, CSV, DOCX, TXT — up to 25MB
      </p>
      {error && <p className="upload-error">{error}</p>}
    </div>
  );
}
