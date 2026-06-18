import {
  analyzeDocument,
  getAnalysisStatus,
  downloadAnalysisFile,
} from './apiClient';

export async function runStructuredAnalysis(fileId, userId, force = false) {
  try {
    const response = await analyzeDocument(fileId, userId, force);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to analyze document' };
  }
}

export async function fetchAnalysisStatus(fileId, userId) {
  try {
    const response = await getAnalysisStatus(fileId, userId);
    return { success: true, data: response };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to fetch analysis status' };
  }
}

export async function downloadStructuredOutput(fileId, userId, format, version = null) {
  try {
    const blob = await downloadAnalysisFile(fileId, userId, format, version);
    return { success: true, data: blob };
  } catch (error) {
    return { success: false, error: error.message || 'Failed to download analysis' };
  }
}
