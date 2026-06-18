import { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import UploadBox from '../UploadBox/UploadBox';
import MessageList from '../MessageList/MessageList';
import './ChatArea.css';
import { GlowBorderCard } from '../Liquids/GlowBorder';

export default function ChatArea() {
  const {
    activeChat,
    activeChatId,
    uploadFile,
    isProcessingDocument,
    addMessage,
    simulateAiResponse,
    isThinking,
    thinkingChatId,
    thinkingMessage,
    analysisState,
    analysisNotice,
    clearAnalysisNotice,
    chatNotice,
    clearChatNotice,
  } = useApp();
  const { user } = useAuth();

  const [input, setInput] = useState('');
  const [uploadError, setUploadError] = useState('');

  const hasFile = Boolean(activeChat?.fileId);
  const hasMessages = activeChat?.messages?.length > 0;
  const showThinking = isThinking && thinkingChatId === activeChatId;
  const showAnalysisLoading =
    !isProcessingDocument &&
    analysisState.isAnalyzing &&
    analysisState.chatId === activeChatId;
  const interactionsLocked = isProcessingDocument || isThinking;
  const analysisNoticeMessage = analysisNotice?.message;
  const analysisNoticeTone = analysisNotice?.tone || 'info';
  const chatNoticeMessage = chatNotice?.message;
  const displayTitle =
    activeChat?.title === 'New Chat' && activeChat?.fileName
      ? activeChat.fileName
      : activeChat?.title;

  const handleUpload = async (file) => {
    if (isProcessingDocument) return;
    setUploadError('');
    try {
      await uploadFile(file, user?.id, user?.email);
    } catch (error) {
      setUploadError(error.message || 'Upload failed.');
    }
  };

  const handleSend = async (e) => {
    e?.preventDefault();
    const text = input.trim();
    if (!text || !activeChatId || isThinking) return;

    clearChatNotice();

    const userId = user?.id;
    console.log('Sending:', { chatId: activeChatId, question: text, userId });

    if (!userId) {
      clearChatNotice();
      setInput('');
      return;
    }

    if (!hasFile) {
      clearChatNotice();
      setInput('');
      return;
    }

    addMessage(activeChatId, {
      id: Date.now().toString(),
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    });
    setInput('');

    await simulateAiResponse(activeChatId, text, userId);
  };

  return (
    <div
      className={`chat-area ${showThinking ? 'chat-area--thinking' : ''} ${showAnalysisLoading ? 'chat-area--analyzing' : ''}`}
    >
      {!hasFile ? (
        <div className="chat-welcome">
          <span className="welcome-logo">🦥</span>
          <h1>Welcome to Sloth</h1>
          <p className="welcome-subtext">
            Upload a document or file to get started with AI-powered analysis
          </p>
          <UploadBox onUpload={handleUpload} disabled={interactionsLocked} />
          {uploadError && <p className="upload-error">{uploadError}</p>}
        </div>
      ) : (
        <>
        <div className="chat-header">
          <GlowBorderCard  
             width="100%"
              height="60px"                
              aspectRatio="unset"  
              inset="-20px"                         
              colorPreset="platinumAI"
            className="chat-header-glow"
          >
            
              <div className="chat-file-info">
                <span className="file-icon">📄</span>
                <div>
                  <h2 className="file-name">{displayTitle}</h2>
                  {!hasMessages && !showThinking && (
                    <p className="file-hint">Start a conversation with Sloth</p>
                  )}
                </div>
              </div>
          </GlowBorderCard> 
          </div> 

            <div className="chat-body">
              {showAnalysisLoading && (
                <div className="analysis-notice analysis-notice--loading" role="status">
                  <span>{analysisState.message}</span>
                  <span className="analysis-dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </span>
                </div>
              )}
              {!showAnalysisLoading && analysisNoticeMessage && (
                <div className={`analysis-notice analysis-notice--${analysisNoticeTone}`} role="status">
                  <span>{analysisNoticeMessage}</span>
                  <button type="button" onClick={clearAnalysisNotice} aria-label="Dismiss">
                    x
                  </button>
                </div>
              )}
              {chatNoticeMessage && (
                <div className="analysis-notice analysis-notice--error" role="status">
                  <span>{chatNoticeMessage}</span>
                  <button type="button" onClick={clearChatNotice} aria-label="Dismiss">
                    x
                  </button>
                </div>
              )}
              {!hasMessages && !showThinking ? (
                <div className="chat-empty-state">
                  <p className="upload-complete">
                    Upload complete: <strong>{displayTitle}</strong>
                  </p>
                  <p>Ask anything about this file.</p>
                </div>
              ) : (
                <MessageList
                  messages={activeChat.messages}
                  isThinking={showThinking}
                  thinkingMessage={thinkingMessage}
                />
              )}
            </div>

            <form className="chat-input-bar" onSubmit={handleSend}>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask Sloth anything about your data…"
                disabled={interactionsLocked}
                aria-label="Chat message"
              />
              <button type="submit" className="send-btn" disabled={!input.trim() || interactionsLocked} aria-label="Send message">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z" />
                </svg>
              </button>
            </form>
          </>
      )}
        </div>
      );
}
