import axios from 'axios';

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, '');
const configuredApiUrl = configuredApiBaseUrl
  ? (/\/api$/i.test(configuredApiBaseUrl) ? configuredApiBaseUrl : `${configuredApiBaseUrl}/api`)
  : '/api';
export const API_BASE_URL = import.meta.env.PROD ? '/api' : configuredApiUrl;

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 180000,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.response.use(undefined, (error) => {
  if (!error.response && error.code !== 'ERR_CANCELED') {
    error.message = error.code === 'ECONNABORTED'
      ? 'The backend did not respond in time. Render may be starting; please retry shortly.'
      : 'Could not reach the backend. Check your connection and retry; the Render service may be waking up.';
  }
  return Promise.reject(error);
});

export const authApi = {
  signIn: (credentials) => api.post('/auth/signin', credentials),
  signUp: (credentials) => api.post('/auth/signup', credentials),
  signOut: () => api.post('/auth/signout'),
  me: () => api.get('/auth/me'),
  forgotPassword: (payload) => api.post('/auth/forgot-password', payload),
  resetPassword: (payload) => api.post('/auth/reset-password', payload),
};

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
  get: (id, options = {}) => api.get(`/documents/${id}`, options),
  upload: (formData, options = {}) => api.post('/documents/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: options.onUploadProgress,
    signal: options.signal,
    timeout: options.timeout || 300000,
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
  deleteAttempt: (id) => api.delete(`/quizzes/attempts/${id}`),
};

export const examinationApi = {
  list: () => api.get('/examinations/'),
  create: (payload) => api.post('/examinations/', payload),
  get: (id) => api.get(`/examinations/detail/${id}`),
  previewSources: (formData) => api.post('/examinations/sources/preview', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000,
  }),
  start: (id) => api.post(`/examinations/${id}/start`),
  getAttempt: (id) => api.get(`/examinations/attempts/${id}`),
  saveProgress: (id, payload) => api.patch(`/examinations/attempts/${id}/progress`, payload),
  submit: (id, payload) => api.post(`/examinations/attempts/${id}/submit`, payload),
  reevaluate: (id) => api.post(`/examinations/attempts/${id}/reevaluate`),
  getHistory: () => api.get('/examinations/history'),
  retry: (id) => api.post(`/examinations/attempts/${id}/retry`),
};

export const settingsApi = {
  get: () => api.get('/settings/'),
  update: (payload) => api.post('/settings/', payload),
  testGemini: () => api.post('/settings/test-gemini'),
};

export default api;
