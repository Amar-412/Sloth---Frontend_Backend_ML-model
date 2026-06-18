import { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { formatRelativeTime } from '../../utils/chatHelpers';
import ProfileDropdown from '../Dropdowns/ProfileDropdown';
import DownloadDropdown from '../Dropdowns/DownloadDropdown';
import UserAvatar from '../UserAvatar/UserAvatar';
import './Navbar.css';
import { LiquidMetalButton } from "../Liquids/liquid-metal";
import { ArrowRight } from "lucide-react"
import { LiquidMetalBorder } from "../Liquids/LiquidMetalBorder";

export default function Navbar() {
  const {
    theme,
    toggleTheme,
    activeChat,
    setSidebarOpen,
    view,
    analysisState,
    isProcessingDocument,
    startStructuredAnalysis,
    downloadStructuredAnalysis,
  } = useApp();
  const [profileOpen, setProfileOpen] = useState(false);
  const [downloadOpen, setDownloadOpen] = useState(false);

  const showDownload = view === 'chat' && activeChat;
  const showAnalyze = view === 'chat' && activeChat?.fileId;
  const isAnalyzing = analysisState.isAnalyzing;
  const isDocumentBusy = isProcessingDocument || isAnalyzing;
  const canDownload = Boolean(activeChat?.analysisReady) && !isDocumentBusy;
  const analysisLabel = isAnalyzing
    ? 'Analyzing...'
    : activeChat?.analysisReady
      ? 'Regenerate Analysis'
      : 'Generate Analysis';
  const analysisTitle = isAnalyzing
    ? 'Analysis is running'
    : 'Generate structured analysis';
  const downloadTitle = canDownload
    ? 'Download structured outputs'
    : 'Generate structured analysis first';
  const analysisVersionLabel = activeChat?.analysisVersion ? `Analysis v${activeChat.analysisVersion}` : null;
  const analysisTimeLabel = activeChat?.analysisGeneratedAt
    ? `Generated ${formatRelativeTime(activeChat.analysisGeneratedAt)}`
    : null;

  return (
    <header className="navbar">
      <button
        type="button"
        className="menu-toggle"
        onClick={() => setSidebarOpen(true)}
        aria-label="Open menu"
      >
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M3 12h18M3 6h18M3 18h18" />
        </svg>
      </button>

      <div className="navbar-spacer" />
      
      <div className="navbar-actions">
        {showAnalyze && (
          <div className="analysis-action-group">
            <LiquidMetalButton
              type="button"
              icon={<ArrowRight className="w-5 h-5 generate-analysis-btn" />}
              onClick={() => activeChat && startStructuredAnalysis(activeChat.id, activeChat.analysisReady)}
              disabled={!activeChat?.fileId || isDocumentBusy}
              aria-busy={isDocumentBusy}
              title={analysisTitle}
              metalConfig={{
                colorBack: "#2a2a2a",
                colorTint: "#6a6a6a",
                speed: 0.25,
                distortion: 0.08,
              }}
              className="
        rounded-md
        [&>div]:rounded-md
        [&>div>div]:rounded-md
      "
            >
              {analysisLabel}
            </LiquidMetalButton>
      
          </div>
        )}

        {showDownload && (
          <div className="download-group">
            <LiquidMetalButton
              type="button"
              icon={<ArrowRight className="w-5 h-5" />}
              onClick={() => canDownload && setDownloadOpen((open) => !open)}
              disabled={!canDownload}
              aria-expanded={downloadOpen}
              aria-haspopup="menu"
              title={downloadTitle}
              metalConfig={{ colorBack: "#064e3b", colorTint: "#10b981" }}
            >
              Download
            </LiquidMetalButton>
            <DownloadDropdown
              isOpen={downloadOpen}
              onClose={() => setDownloadOpen(false)}
              fileName={activeChat?.fileName ?? activeChat?.title}
              onDownload={downloadStructuredAnalysis}
              disabled={!canDownload}
              disabledLabel="Generate structured analysis first"
            />
          </div>
        )}

        <button
          type="button"
          className="nav-btn theme-toggle"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
        >
          {theme === 'dark' ? (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="5" />
              <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" />
            </svg>
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z" />
            </svg>
          )}
          <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
        </button>

        <div className="profile-group">
          <LiquidMetalBorder
            borderWidth={1}
            metalConfig={{
              colorBack: "#0f0f0f",
              colorTint: "#ff3b3b",
              speed: 0.15,
              distortion: 0.04,
            }}
          >
            <button
              type="button"
              className="nav-btn profile-btn"
              onClick={() => setProfileOpen((o) => !o)}
              aria-expanded={profileOpen}
              aria-haspopup="menu"
            >
              <UserAvatar size="md" />
            </button>
          </LiquidMetalBorder>

          <ProfileDropdown
            isOpen={profileOpen}
            onClose={() => setProfileOpen(false)}
          />
        </div>
      </div>
    </header>
  );
}
