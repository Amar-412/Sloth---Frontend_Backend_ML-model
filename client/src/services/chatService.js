import {
  sendChatMessage,
  createChat,
  listChats,
  getChat,
  renameChatAPI,
  deleteChatAPI,
  getChatMessageStatus,
} from './apiClient';

export async function askQuestion(chatId, question, userId) {
  try {
    const response = await sendChatMessage(chatId, question, userId);
    if (response?.success === false) {
      return { success: false, error: response?.error || 'Failed to start chat response' };
    }
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to fetch' };
  }
}

export async function fetchChatMessageStatus(messageId, userId) {
  try {
    const response = await getChatMessageStatus(messageId, userId);
    if (response?.success === false) {
      return { success: false, error: response?.error || 'Failed to fetch message status' };
    }
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to fetch message status' };
  }
}

export async function createChatSession(userId, fileId) {
  try {
    const response = await createChat(userId, fileId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to create chat' };
  }
}

export async function fetchChats(userId) {
  try {
    const response = await listChats(userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to load chats' };
  }
}

export async function fetchChat(chatId, userId) {
  try {
    const response = await getChat(chatId, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to load chat' };
  }
}

export async function renameChatSession(chatId, title, userId) {
  try {
    const response = await renameChatAPI(chatId, title, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to rename chat' };
  }
}

export async function deleteChatSession(chatId, userId) {
  try {
    const response = await deleteChatAPI(chatId, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to delete chat' };
  }
}
