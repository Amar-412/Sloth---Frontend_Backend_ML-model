const DEFAULT_TIMEOUT_MS = 30000;
const UPLOAD_TIMEOUT_MS = 120000;
const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

const normalizeError = (error) => {
  if (error?.name === 'AbortError') {
    return new Error('Request timed out');
  }

  return error instanceof Error ? error : new Error('Request failed');
};

const request = async (path, options = {}) => {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, headers, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...fetchOptions,
      headers: {
        Accept: 'application/json',
        ...headers,
      },
      signal: controller.signal,
    });

    const contentType = response.headers.get('content-type') || '';
    const hasJson = contentType.includes('application/json');
    const data = hasJson ? await response.json() : await response.text();

    if (!response.ok) {
      if (data && typeof data === 'object' && data.error) {
        throw new Error(data.error);
      }

      throw new Error(`Request failed: ${response.status}`);
    }

    return data;
  } catch (error) {
    throw normalizeError(error);
  } finally {
    clearTimeout(timeoutId);
  }
};

const postJson = (path, body, options = {}) =>
  request(path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    body: JSON.stringify(body),
    ...options,
  });

const putJson = (path, body, options = {}) =>
  request(path, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    body: JSON.stringify(body),
    ...options,
  });

export const getBackendRoot = () => request('/');
export const getBackendHealth = () => request('/health');
export const registerUserAPI = (name, email, password) => postJson('/auth/register', { name, email, password });
export const loginUserAPI = (email, password) => postJson('/auth/login', { email, password });
export const sendChatMessage = (chatId, question, userId) =>
  postJson('/chat', {
    chat_id: chatId,
    question,
    user_id: userId,
  });
export const getChatMessageStatus = (messageId, userId) =>
  request(`/chat/message/${messageId}?user_id=${encodeURIComponent(userId)}`);
export const createChat = (userId, fileId = null) =>
  postJson('/chat/create', {
    user_id: userId,
    file_id: fileId,
  });
export const listChats = (userId) => request(`/chat/list?user_id=${encodeURIComponent(userId)}`);
export const getChat = (chatId, userId) =>
  request(`/chat/${chatId}?user_id=${encodeURIComponent(userId)}`);
export const renameChatAPI = (chatId, title, userId) =>
  putJson(`/chat/${chatId}`, {
    title,
    user_id: userId,
  });
export const deleteChatAPI = (chatId, userId) =>
  request(`/chat/${chatId}?user_id=${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  });
export const uploadFileAPI = (file, userId, email) => {
  const formData = new FormData();
  formData.append('file', file);
  if (userId) {
    formData.append('user_id', String(userId));
  } else if (email) {
    formData.append('email', email);
  }

  return request('/upload', {
    method: 'POST',
    body: formData,
    timeoutMs: UPLOAD_TIMEOUT_MS,
  });
};

export const startFileProcessing = (fileId, userId) =>
  postJson(`/file/${fileId}/process`, { user_id: userId }, { timeoutMs: 20000 });

export const getFileStatus = (fileId, userId) =>
  request(`/file/${fileId}/status?user_id=${encodeURIComponent(userId)}`, { timeoutMs: 20000 });

export const chatWithDocument = (chatId, question, userId) =>
  sendChatMessage(chatId, question, userId);
export const getUserProfile = (userId) => request(`/user/profile?user_id=${encodeURIComponent(userId)}`);
export const updateUserProfile = (userId, profile) =>
  putJson(`/user/profile?user_id=${encodeURIComponent(userId)}`, profile);
export const analyzeDocument = (fileId, userId, force = false) =>
  postJson(
    `/analysis/${fileId}?force=${force ? 'true' : 'false'}`,
    {
      user_id: userId,
    },
    { timeoutMs: 30000 }
  );
export const getAnalysisStatus = (fileId, userId) =>
  request(`/analysis/${fileId}/status?user_id=${encodeURIComponent(userId)}`);
export const downloadAnalysisFile = async (fileId, userId, format, version = null, timeoutMs = 120000) => {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  const versionQuery = version ? `&version=${encodeURIComponent(version)}` : '';

  try {
    const response = await fetch(
      `${API_BASE_URL}/analysis/${fileId}/download?format=${encodeURIComponent(format)}&user_id=${encodeURIComponent(userId)}${versionQuery}`,
      {
        method: 'GET',
        headers: { Accept: 'application/octet-stream' },
        signal: controller.signal,
      }
    );

    const contentType = response.headers.get('content-type') || '';
    if (!response.ok) {
      if (contentType.includes('application/json')) {
        const data = await response.json();
        if (data?.error) throw new Error(data.error);
      }
      throw new Error(`Request failed: ${response.status}`);
    }

    return response.blob();
  } catch (error) {
    throw normalizeError(error);
  } finally {
    clearTimeout(timeoutId);
  }
};
