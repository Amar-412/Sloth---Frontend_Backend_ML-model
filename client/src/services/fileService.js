import { startFileProcessing, getFileStatus } from './apiClient';

export async function startDocumentProcessing(fileId, userId) {
  try {
    const response = await startFileProcessing(fileId, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to start processing' };
  }
}

export async function fetchFileStatus(fileId, userId) {
  try {
    const response = await getFileStatus(fileId, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to fetch file status' };
  }
}
