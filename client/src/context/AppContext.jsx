import { createContext, useContext, useState, useCallback, useMemo, useEffect, useRef } from 'react';
import { createChatFromFile, createChatFromSummary, formatRelativeTime, sortChats } from '../utils/chatHelpers';
import { uploadFileAPI } from '../services/apiClient';
import { fetchFileStatus, startDocumentProcessing } from '../services/fileService';
import {
  askQuestion,
  createChatSession,
  deleteChatSession,
  fetchChat,
  fetchChats,
  fetchChatMessageStatus,
  renameChatSession,
} from '../services/chatService';
import {
  fetchAnalysisStatus,
  runStructuredAnalysis,
  downloadStructuredOutput,
} from '../services/analysisService';

const AppContext = createContext(null);

const DEFAULT_PROFILE = {
  name: 'Sloth User',
  avatar: '🦥',
  avatarUrl: null,
  email: 'user@sloth.ai',
  password: '••••••••',
  gender: 'prefer-not-to-say',
  profession: 'Data Analyst',
};

const THINKING_MESSAGES = [
  'Sloth is thinking…',
  'Analyzing your data…',
  'Understanding your document…',
];

const PROCESSING_POLL_INTERVAL_MS = 1500;
const PROCESSING_MAX_WAIT_MS = 8 * 60 * 1000;

const DEFAULT_NOTICE = { message: '', tone: 'info' };

function formatAnalysisError(error) {
  const message = error?.message || String(error || '');
  const lowerMessage = message.toLowerCase();
  if (lowerMessage.includes('timed out')) {
    return 'Analysis timed out. Please try again.';
  }
  if (lowerMessage.includes('failed to fetch') || lowerMessage.includes('network')) {
    return 'Network issue while contacting the analysis service. Please retry.';
  }
  if (lowerMessage.includes('ai service') || lowerMessage.includes('service unavailable')) {
    return 'AI service is unavailable. Please try again shortly.';
  }
  if (lowerMessage.includes('malformed') || lowerMessage.includes('invalid json') || lowerMessage.includes('unexpected token')) {
    return 'AI response was malformed. Please retry the analysis.';
  }
  if (lowerMessage.includes('no extractable text') || lowerMessage.includes('empty') || lowerMessage.includes('content')) {
    return 'Document content could not be processed. Please try a different file.';
  }
  return message || 'Structured analysis failed. Please try again.';
}

function formatChatError(error) {
  const message = error?.message || String(error || '');
  const lowerMessage = message.toLowerCase();
  if (lowerMessage.includes('timed out')) {
    return 'Chat request timed out. Please try again.';
  }
  if (lowerMessage.includes('failed to fetch') || lowerMessage.includes('network')) {
    return 'Network issue while contacting the AI service. Please retry.';
  }
  if (lowerMessage.includes('ai service') || lowerMessage.includes('service unavailable')) {
    return 'AI service is unavailable. Please try again shortly.';
  }
  return message || 'Unable to get a response right now. Please try again.';
}

function normalizeMessages(messages = []) {
  return messages.map((message) => ({
    id: message.id ? String(message.id) : `${Date.now()}-${Math.random().toString(16).slice(2)}`,
    role: message.role,
    content: (() => {
      if (message.role === 'assistant' && message.response) {
        return message.response;
      }

      if (message.role === 'assistant' && message.status === 'pending') {
        return '🦥 Sloth is thinking...';
      }

      return message.content;
    })(),
    status: message.status ?? 'completed',
    timestamp: message.created_at ?? message.timestamp ?? new Date().toISOString(),
  }));
}

function buildProfileFromUser(initialUser) {
  if (!initialUser) return DEFAULT_PROFILE;
  return {
    ...DEFAULT_PROFILE,
    name: initialUser.name,
    email: initialUser.email,
    gender: initialUser.gender ?? DEFAULT_PROFILE.gender,
    profession: initialUser.profession ?? DEFAULT_PROFILE.profession,
  };
}

export function AppProvider({ children, initialUser = null }) {
  const [theme, setTheme] = useState('dark');
  const [view, setViewState] = useState('chat');
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [thinkingChatId, setThinkingChatId] = useState(null);
  const [thinkingMessageIndex, setThinkingMessageIndex] = useState(0);
  const [profile, setProfile] = useState(() => buildProfileFromUser(initialUser));
  const [profileEditing, setProfileEditing] = useState(false);
  const [analysisState, setAnalysisState] = useState({
    isAnalyzing: false,
    chatId: null,
    message: '',
    error: '',
  });
  const [analysisNotice, setAnalysisNotice] = useState(DEFAULT_NOTICE);
  const [chatNotice, setChatNotice] = useState(DEFAULT_NOTICE);
  const [isProcessingDocument, setIsProcessingDocument] = useState(false);
  const analysisLockRef = useRef(false);
  const processingLockRef = useRef(false);

  useEffect(() => {
    if (!initialUser) return;
    const nextProfile = buildProfileFromUser(initialUser);
    setProfile((current) => ({
      ...current,
      name: nextProfile.name,
      email: nextProfile.email,
      gender: nextProfile.gender,
      profession: nextProfile.profession,
    }));
  }, [initialUser]);

  useEffect(() => {
    let isMounted = true;
    if (!initialUser?.id) {
      setChats([]);
      setActiveChatId(null);
      return () => {
        isMounted = false;
      };
    }

    const loadChats = async () => {
      const result = await fetchChats(initialUser.id);
      if (!isMounted) return;
      if (!result?.success) {
        console.error(result?.error || 'Failed to load chats');
        setChats([]);
        return;
      }

      const mapped = result.data.map((chat) => createChatFromSummary(chat));
      setChats(mapped);
      setActiveChatId((current) => (mapped.some((chat) => chat.id === current) ? current : null));
    };

    loadChats();
    return () => {
      isMounted = false;
    };
  }, [initialUser]);

  const isThinking = thinkingChatId !== null;
  const thinkingMessage = THINKING_MESSAGES[thinkingMessageIndex];

  const activeChat = useMemo(
    () => chats.find((c) => c.id === activeChatId) ?? null,
    [chats, activeChatId]
  );

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === 'dark' ? 'light' : 'dark'));
  }, []);

  const newChat = useCallback(() => {
    if (isProcessingDocument) {
      console.info('navigation_blocked', { action: 'new_chat' });
      return;
    }
    setActiveChatId(null);
    setViewState('chat');
    setSidebarOpen(false);
    setAnalysisNotice(DEFAULT_NOTICE);
    setChatNotice(DEFAULT_NOTICE);
  }, [isProcessingDocument]);

  const selectChat = useCallback(
    async (id) => {
      if (isProcessingDocument) {
        console.info('navigation_blocked', { action: 'select_chat', chatId: id });
        return;
      }
      setActiveChatId(id);
      setViewState('chat');
      setSidebarOpen(false);
      setAnalysisNotice(DEFAULT_NOTICE);
      setChatNotice(DEFAULT_NOTICE);

      if (!initialUser?.id) return;
      const result = await fetchChat(id, initialUser.id);
      if (!result?.success) {
        console.error(result?.error || 'Failed to load chat');
        return;
      }

      const chatData = result.data;
      const messages = normalizeMessages(chatData.messages || []);
      let analysisStatus = chatData.analysis_status || (chatData.has_analysis ? 'completed' : 'pending');
      let analysisReady = analysisStatus === 'completed';
      let statusResult = null;

      if (chatData.file_id && initialUser?.id) {
        statusResult = await fetchAnalysisStatus(chatData.file_id, initialUser.id);
        if (statusResult?.success) {
          analysisStatus = statusResult.data?.analysis_status || analysisStatus;
          analysisReady = analysisStatus === 'completed' || Boolean(statusResult.data?.has_analysis);
        }
      }

      setChats((prev) => {
        const existing = prev.find((chat) => chat.id === id);
        const summary = createChatFromSummary({ ...chatData, id });
        const fileName = chatData.file_name ?? existing?.fileName ?? summary.fileName;
        const statusData = chatData.file_id && initialUser?.id ? statusResult?.data : null;
        const merged = {
          ...existing,
          ...summary,
          fileName,
          analysisReady,
          analysisStatus,
          analysisVersion: statusData?.analysis_version ?? summary.analysisVersion ?? existing?.analysisVersion ?? null,
          analysisGeneratedAt:
            statusData?.analysis_generated_at ?? summary.analysisGeneratedAt ?? existing?.analysisGeneratedAt ?? null,
          messages,
          pinned: existing?.pinned ?? summary.pinned,
          archived: existing?.archived ?? summary.archived,
        };

        if (!existing) {
          return [merged, ...prev];
        }

        return prev.map((chat) => (chat.id === id ? merged : chat));
      });
    },
    [initialUser, isProcessingDocument]
  );

  const setView = useCallback(
    (nextView) => {
      if (isProcessingDocument) {
        console.info('navigation_blocked', { action: 'set_view', nextView });
        return;
      }
      setViewState(nextView);
    },
    [isProcessingDocument]
  );

  const pollAnalysisStatus = useCallback(async (fileId, userId) => {
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const start = Date.now();

    while (true) {
      const statusResult = await fetchAnalysisStatus(fileId, userId);
      if (!statusResult?.success) {
        throw new Error(statusResult?.error || 'Failed to fetch analysis status');
      }

      const status = statusResult.data?.analysis_status || 'pending';
      if (status === 'completed') {
        return statusResult.data;
      }

      if (status === 'failed') {
        throw new Error('Structured analysis failed.');
      }

      if (Date.now() - start > PROCESSING_MAX_WAIT_MS) {
        throw new Error('Analysis timed out. Please try again.');
      }

      await wait(PROCESSING_POLL_INTERVAL_MS);
    }
  }, []);

  const applyAnalysisStatusToChat = useCallback((chatId, statusData) => {
    setChats((prev) =>
      prev.map((item) =>
        item.id === chatId
          ? {
              ...item,
              analysisReady: statusData?.analysis_status === 'completed' || Boolean(statusData?.has_analysis),
              analysisStatus: statusData?.analysis_status || item.analysisStatus,
              analysisVersion: statusData?.analysis_version ?? item.analysisVersion,
              analysisGeneratedAt: statusData?.analysis_generated_at ?? item.analysisGeneratedAt,
            }
          : item
      )
    );
  }, []);
  const pollFileStatus = useCallback(async (fileId, userId) => {
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const start = Date.now();

    while (true) {
      const statusResult = await fetchFileStatus(fileId, userId);
      if (!statusResult?.success) {
        throw new Error(statusResult?.error || 'Failed to fetch file status');
      }

      const status = statusResult.data?.processing_status || 'uploading';
      if (status === 'ready') {
        return statusResult.data;
      }

      if (status === 'failed') {
        throw new Error('Document processing failed.');
      }

      if (Date.now() - start > PROCESSING_MAX_WAIT_MS) {
        throw new Error('Document processing timed out.');
      }

      await wait(PROCESSING_POLL_INTERVAL_MS);
    }
  }, []);

  const uploadFile = useCallback(async (file, userId, email) => {
    if (!file) return null;
    if (!userId && !email) {
      throw new Error('User identity is required');
    }

    if (processingLockRef.current) {
      throw new Error('Document processing is already running.');
    }

    processingLockRef.current = true;
    setIsProcessingDocument(true);
    setViewState('chat');
    setAnalysisNotice(DEFAULT_NOTICE);
    setChatNotice(DEFAULT_NOTICE);
    console.info('upload_started', { name: file.name, size: file.size });

    try {
      const response = await uploadFileAPI(file, userId, email);
      if (!response?.success) {
        throw new Error(response?.error || 'Upload failed');
      }

      const fileId = response.file?.id;
      if (!fileId) {
        throw new Error('Upload did not return a file id.');
      }

      if (!userId) {
        throw new Error('User session is missing. Please sign in again.');
      }

      const processResult = await startDocumentProcessing(fileId, userId);
      if (!processResult?.success) {
        throw new Error(processResult?.error || 'Failed to start document processing');
      }

      console.info('processing_started', { fileId });
      await pollFileStatus(fileId, userId);
      console.info('processing_completed', { fileId });

      const chatResult = await createChatSession(userId, fileId);
      if (!chatResult?.success) {
        throw new Error(chatResult?.error || 'Failed to create chat session');
      }

      const newChat = createChatFromFile(
        file,
        fileId,
        chatResult.data?.chat_id,
        chatResult.data?.title
      );
      setChats((prev) => [newChat, ...prev]);
      setActiveChatId(newChat.id);
      setViewState('chat');
      setAnalysisNotice(DEFAULT_NOTICE);
      setChatNotice(DEFAULT_NOTICE);
      console.info('navigation_triggered', { chatId: newChat.id, fileId });
      return newChat.id;
    } catch (error) {
      console.error('upload_processing_failed', error);
      throw error;
    } finally {
      processingLockRef.current = false;
      setIsProcessingDocument(false);
    }
  }, [pollFileStatus]);

  const addMessage = useCallback((chatId, message) => {
    const now = new Date().toISOString();
    setChats((prev) =>
      prev.map((c) =>
        c.id === chatId
          ? { ...c, messages: [...c.messages, message], updatedAt: now }
          : c
      )
    );
  }, []);

  const pollChatMessageStatus = useCallback(async (messageId, userId) => {
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    while (true) {
      const statusResult = await fetchChatMessageStatus(messageId, userId);
      if (!statusResult?.success) {
        throw new Error(statusResult?.error || 'Failed to fetch message status');
      }

      const status = statusResult.data?.status || 'pending';
      if (status === 'completed') {
        return statusResult.data?.response || '';
      }

      if (status === 'failed') {
        throw new Error(statusResult.data?.response || 'AI response failed');
      }

      await wait(1500);
    }
  }, []);

  const simulateAiResponse = useCallback(
    async (chatId, userText, userId) => {
      setThinkingChatId(chatId);
      setThinkingMessageIndex(0);

      const interval = setInterval(() => {
        setThinkingMessageIndex((i) => (i + 1) % THINKING_MESSAGES.length);
      }, 2200);

      try {
        if (!userId) {
          throw new Error('User session is missing. Please sign in again.');
        }

        const startResult = await askQuestion(chatId, userText, userId);
        if (!startResult?.success) {
          throw new Error(startResult?.error || 'Failed to start the chat response.');
        }

        const startData = startResult.data || {};
        const messageId = startData.message_id;
        if (!messageId) {
          throw new Error('Chat response could not be started.');
        }

        if (startData?.title || startData?.updated_at) {
          setChats((prev) =>
            prev.map((chat) =>
              chat.id === chatId
                ? {
                    ...chat,
                    title: startData.title ?? chat.title,
                    updatedAt: startData.updated_at ?? chat.updatedAt,
                  }
                : chat
            )
          );
        }

        const answer = await pollChatMessageStatus(messageId, userId);

        addMessage(chatId, {
          id: String(messageId),
          role: 'assistant',
          content: answer,
          status: 'completed',
          timestamp: new Date().toISOString(),
        });
      } catch (error) {
        setChatNotice({ message: formatChatError(error), tone: 'error' });
      } finally {
        clearInterval(interval);
        setThinkingChatId(null);
      }
    },
    [addMessage, pollChatMessageStatus]
  );

  const clearAnalysisNotice = useCallback(() => {
    setAnalysisNotice(DEFAULT_NOTICE);
  }, []);

  const clearChatNotice = useCallback(() => {
    setChatNotice(DEFAULT_NOTICE);
  }, []);

  const startStructuredAnalysis = useCallback(
    async (chatId, force = false) => {
      if (analysisLockRef.current) {
        setAnalysisNotice({ message: 'Analysis is already running.', tone: 'info' });
        return { success: false };
      }

      if (!initialUser?.id) {
        setAnalysisNotice({ message: 'User session is missing. Please sign in again.', tone: 'error' });
        return { success: false };
      }

      const chat = chats.find((item) => item.id === chatId);
      if (!chat?.fileId) {
        setAnalysisNotice({ message: 'Upload a document before generating structured analysis.', tone: 'error' });
        return { success: false };
      }

      setIsProcessingDocument(true);
      setAnalysisState({
        isAnalyzing: true,
        chatId,
        message: '🦥 Sloth is analyzing your document...',
        error: '',
      });
      analysisLockRef.current = true;
      setAnalysisNotice(DEFAULT_NOTICE);
      setChatNotice(DEFAULT_NOTICE);

      setChats((prev) =>
        prev.map((item) =>
          item.id === chatId
            ? { ...item, analysisReady: false, analysisStatus: 'processing' }
            : item
        )
      );

      try {
        const result = await runStructuredAnalysis(chat.fileId, initialUser.id, force);
        if (!result?.success) {
          const message = formatAnalysisError({ message: result?.error });
          setAnalysisState({
            isAnalyzing: false,
            chatId: null,
            message: '',
            error: message,
          });
          setChats((prev) =>
            prev.map((item) =>
              item.id === chatId
                ? { ...item, analysisReady: false, analysisStatus: 'failed' }
                : item
            )
          );
          setAnalysisNotice({ message, tone: 'error' });
          return { success: false };
        }

        let analysisData = result.data;

        if (analysisData?.analysis_status === 'processing') {
          analysisData = await pollAnalysisStatus(chat.fileId, initialUser.id);
        }

        applyAnalysisStatusToChat(chatId, analysisData);

        setAnalysisState({
          isAnalyzing: false,
          chatId: null,
          message: '',
          error: '',
        });

        if (result?.data?.cached) {
          setAnalysisNotice({ message: 'Structured analysis is already available.', tone: 'info' });
        } else {
          const versionLabel = analysisData?.analysis_version ? ` (v${analysisData.analysis_version})` : '';
          setAnalysisNotice({
            message: `Structured analysis is ready for download${versionLabel}.`,
            tone: 'success',
          });
        }
        return { success: true };
      } catch (error) {
        const message = formatAnalysisError(error);
        setAnalysisState({
          isAnalyzing: false,
          chatId: null,
          message: '',
          error: message,
        });
        setChats((prev) =>
          prev.map((item) =>
            item.id === chatId
              ? { ...item, analysisReady: false, analysisStatus: 'failed' }
              : item
          )
        );
        setAnalysisNotice({ message, tone: 'error' });
        return { success: false };
      } finally {
        analysisLockRef.current = false;
        setIsProcessingDocument(false);
      }
    },
    [initialUser, chats, pollAnalysisStatus, applyAnalysisStatusToChat]
  );

  const DOWNLOAD_EXTENSIONS = {
    pdf: 'pdf',
    docx: 'docx',
    json: 'json',
    txt: 'txt',
    png: 'png',
    jpg: 'png',
    jpeg: 'png',
    csv: 'csv',
  };

  const downloadStructuredAnalysis = useCallback(
    async (format) => {
      if (!initialUser?.id) {
        setAnalysisNotice({ message: 'User session is missing. Please sign in again.', tone: 'error' });
        return;
      }

      if (!activeChat?.fileId) {
        setAnalysisNotice({ message: 'Upload a document before downloading structured analysis.', tone: 'error' });
        return;
      }

      if (!activeChat.analysisReady) {
        setAnalysisNotice({ message: 'Generate structured analysis before downloading.', tone: 'info' });
        return;
      }

      const result = await downloadStructuredOutput(
        activeChat.fileId,
        initialUser.id,
        format,
        activeChat.analysisVersion
      );
      if (!result?.success) {
        setAnalysisNotice({
          message: formatAnalysisError({ message: result?.error }) || 'Download failed.',
          tone: 'error',
        });
        return;
      }

      const blob = result.data;
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      const baseName = (activeChat.fileName || activeChat.title || 'analysis').replace(/\s+/g, '_');
      const extension = DOWNLOAD_EXTENSIONS[format] || format;
      const versionSuffix = activeChat.analysisVersion ? `_v${activeChat.analysisVersion}` : '';
      anchor.href = url;
      anchor.download = `${baseName}${versionSuffix}_structured.${extension}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
    },
    [activeChat, initialUser]
  );

  const deleteChat = useCallback(
    async (chatId) => {
      if (initialUser?.id) {
        const result = await deleteChatSession(chatId, initialUser.id);
        if (!result?.success) {
          console.error(result?.error || 'Failed to delete chat');
          return;
        }
      }

      setChats((prev) => prev.filter((c) => c.id !== chatId));
      setActiveChatId((id) => (id === chatId ? null : id));
    },
    [initialUser]
  );

  const pinChat = useCallback((chatId) => {
    setChats((prev) =>
      prev.map((c) => (c.id === chatId ? { ...c, pinned: true, updatedAt: new Date().toISOString() } : c))
    );
  }, []);

  const unpinChat = useCallback((chatId) => {
    setChats((prev) =>
      prev.map((c) => (c.id === chatId ? { ...c, pinned: false } : c))
    );
  }, []);

  const archiveChat = useCallback((chatId) => {
    setChats((prev) =>
      prev.map((c) =>
        c.id === chatId ? { ...c, archived: true, pinned: false } : c
      )
    );
    setActiveChatId((id) => (id === chatId ? null : id));
  }, []);

  const unarchiveChat = useCallback((chatId) => {
    setChats((prev) =>
      prev.map((c) => (c.id === chatId ? { ...c, archived: false } : c))
    );
  }, []);

  const renameChat = useCallback(
    async (chatId, title) => {
      const trimmed = title.trim();
      if (!trimmed) return;

      if (initialUser?.id) {
        const result = await renameChatSession(chatId, trimmed, initialUser.id);
        if (!result?.success) {
          console.error(result?.error || 'Failed to rename chat');
          return;
        }

        setChats((prev) =>
          prev.map((c) =>
            c.id === chatId
              ? {
                  ...c,
                  title: result.data?.title ?? trimmed,
                  updatedAt: result.data?.updated_at ?? new Date().toISOString(),
                }
              : c
          )
        );
        return;
      }

      setChats((prev) =>
        prev.map((c) =>
          c.id === chatId ? { ...c, title: trimmed, updatedAt: new Date().toISOString() } : c
        )
      );
    },
    [initialUser]
  );

  const updateProfile = useCallback((updates) => {
    setProfile((p) => ({ ...p, ...updates }));
  }, []);

  const saveProfile = useCallback((updates) => {
    setProfile((p) => ({ ...p, ...updates }));
    setProfileEditing(false);
  }, []);

  const uploadProfileImage = useCallback((file) => {
    if (!file?.type.startsWith('image/')) return;
    const reader = new FileReader();
    reader.onload = () => {
      const avatarUrl = reader.result;
      setProfile((p) => ({ ...p, avatarUrl, avatar: '' }));
    };
    reader.readAsDataURL(file);
  }, []);

  const matchesSearch = useCallback(
    (chat) => {
      const q = searchQuery.toLowerCase();
      return (
        (chat.title || '').toLowerCase().includes(q) ||
        (chat.fileName || '').toLowerCase().includes(q)
      );
    },
    [searchQuery]
  );

  const recentChats = useMemo(() => {
    return sortChats(chats.filter((c) => !c.archived && matchesSearch(c)));
  }, [chats, matchesSearch]);

  const archivedChats = useMemo(() => {
    return sortChats(chats.filter((c) => c.archived && matchesSearch(c)));
  }, [chats, matchesSearch]);

  const value = {
    theme,
    toggleTheme,
    view,
    setView,
    chats,
    activeChatId,
    activeChat,
    searchQuery,
    setSearchQuery,
    sidebarOpen,
    setSidebarOpen,
    isThinking,
    thinkingChatId,
    thinkingMessage,
    isProcessingDocument,
    setIsProcessingDocument,
    analysisState,
    analysisNotice,
    clearAnalysisNotice,
    chatNotice,
    clearChatNotice,
    profile,
    profileEditing,
    setProfileEditing,
    recentChats,
    archivedChats,
    newChat,
    selectChat,
    uploadFile,
    addMessage,
    simulateAiResponse,
    startStructuredAnalysis,
    downloadStructuredAnalysis,
    saveProfile,
    updateProfile,
    uploadProfileImage,
    deleteChat,
    pinChat,
    unpinChat,
    archiveChat,
    unarchiveChat,
    renameChat,
    formatRelativeTime,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
