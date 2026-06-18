export function formatRelativeTime(isoString) {
  if (!isoString) return '';
  const diff = Date.now() - new Date(isoString).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hr ago`;
  const days = Math.floor(hrs / 24);
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days} days ago`;
  return new Date(isoString).toLocaleDateString();
}

export function sortChats(chats) {
  return [...chats].sort((a, b) => {
    if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
    return new Date(b.updatedAt) - new Date(a.updatedAt);
  });
}

export function createChatFromFile(file, fileId, chatId, title = 'New Chat') {
  const now = new Date().toISOString();
  return {
    id: chatId ?? `${Date.now()}`,
    fileId,
    title,
    fileName: file?.name ?? 'Document',
    messages: [],
    pinned: false,
    archived: false,
    analysisReady: false,
    analysisStatus: 'pending',
    analysisVersion: null,
    analysisGeneratedAt: null,
    createdAt: now,
    updatedAt: now,
    file,
  };
}

export function createChatFromSummary(summary) {
  const updatedAt = summary.updated_at || summary.updatedAt || new Date().toISOString();
  return {
    id: summary.id ?? summary.chat_id ?? `${Date.now()}`,
    fileId: summary.file_id ?? summary.fileId ?? null,
    title: summary.title ?? 'New Chat',
    fileName: summary.file_name ?? summary.fileName ?? 'Document',
    messages: summary.messages ?? [],
    pinned: summary.pinned ?? false,
    archived: summary.archived ?? false,
    analysisReady: summary.has_analysis ?? summary.analysisReady ?? false,
    analysisStatus: summary.analysis_status ?? summary.analysisStatus ?? 'pending',
    analysisVersion: summary.analysis_version ?? summary.analysisVersion ?? null,
    analysisGeneratedAt: summary.analysis_generated_at ?? summary.analysisGeneratedAt ?? null,
    createdAt: summary.created_at ?? summary.createdAt ?? updatedAt,
    updatedAt,
  };
}
