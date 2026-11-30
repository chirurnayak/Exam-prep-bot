import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
});

export const dashboardApi = {
  getStats: () => api.get('/dashboard/stats'),
};

export const chatApi = {
  getConversations: () => api.get('/chat/conversations'),
  createConversation: (data) => api.post('/chat/conversations', null, { params: data }),
  getConversation: (id) => api.get(`/chat/conversations/${id}`),
  updateConversationDocuments: (id, documentIds, scope) => api.put(`/chat/conversations/${id}/documents`, {
    document_ids: documentIds,
    ...scope,
  }),
  updateConversationContext: (id, scope) => api.patch(`/chat/conversations/${id}`, scope),
  deleteConversation: (id) => api.delete(`/chat/conversations/${id}`),
  clearAllConversations: () => api.delete('/chat/conversations'),
  getSuggestedQuestions: (subject) => api.get('/chat/suggested-questions', { params: { subject } }),
  sendMessage: (payload) => api.post('/chat/send', payload),
};

export const documentsApi = {
  list: () => api.get('/documents/'),
  get: (id) => api.get(`/documents/${id}`),
  upload: (formData) => api.post('/documents/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  delete: (id) => api.delete(`/documents/${id}`),
};

export const quizApi = {
  list: () => api.get('/quizzes/'),
  generate: (payload) => api.post('/quizzes/generate', payload),
  getQuiz: (id) => api.get(`/quizzes/${id}`),
  submit: (id, payload) => api.post(`/quizzes/${id}/submit`, payload),
  getHistory: () => api.get('/quizzes/history/all'),
  getAttempt: (id) => api.get(`/quizzes/attempts/${id}`),
};

export const settingsApi = {
  get: () => api.get('/settings/'),
  update: (payload) => api.post('/settings/', payload),
  testOllama: (ollamaUrl) => api.post('/settings/test-ollama', { ollama_url: ollamaUrl }),
  getModels: (url) => api.get('/settings/models', { params: { url } }),
};

export default api;
