import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Send,
  Plus,
  Trash2,
  Copy,
  Check,
  BookOpen,
  Bot,
  User,
  GraduationCap,
  ChevronDown,
  Layers,
  ArrowRight,
  Paperclip,
  X,
  LoaderCircle,
  AlertCircle,
  FileCheck2,
  Mic,
  ImagePlus
} from 'lucide-react';
import MarkdownRenderer from '../components/MarkdownRenderer';
import { API_BASE_URL, chatApi, documentsApi } from '../api/client';

const MAX_IMAGE_SIZE_MB = 10;
const MAX_IMAGE_SIZE_BYTES = MAX_IMAGE_SIZE_MB * 1024 * 1024;
const MAX_DOCUMENT_SIZE_MB = 30;
const MAX_DOCUMENT_SIZE_BYTES = MAX_DOCUMENT_SIZE_MB * 1024 * 1024;
const formatFileSize = (size) => (
  size < 1024
    ? `${size} B`
    : size < 1024 * 1024
      ? `${Math.round(size / 1024)} KB`
      : `${(size / (1024 * 1024)).toFixed(1)} MB`
);
const DEFAULT_IMAGE_MESSAGE = 'Please inspect the attached image. Identify the visible content, extract and explain readable text, and answer any visible questions.';
const SUPPORTED_DOCUMENT_EXTENSIONS = new Set(['pdf', 'docx', 'txt']);
const SUPPORTED_IMAGE_TYPES = {
  png: ['image/png'],
  jpg: ['image/jpeg', 'image/jpg'],
  jpeg: ['image/jpeg', 'image/jpg'],
  webp: ['image/webp'],
};

const RESPONSE_STYLES = [
  { id: 'fast', label: 'Fast Answer', desc: 'Concise answer with faster generation' },
  { id: 'simple', label: 'Simple Explanation', desc: 'Easy language & friendly tone' },
  { id: 'detailed', label: 'Detailed Explanation', desc: 'Step-by-step explanation' },
  { id: 'exam-answer', label: 'Exam Answer', desc: 'Structured, exam-ready response' },
  { id: '2-mark', label: '2-Mark Answer', desc: 'Exact definition + key point' },
  { id: '5-mark', label: '5-Mark Answer', desc: 'Structured with working & diagram' },
  { id: '10-mark', label: '10-Mark Answer', desc: 'Full long essay answer' },
  { id: 'point-wise', label: 'Point-Wise Notes', desc: 'Bulleted key revision points' },
  { id: 'examples', label: 'Examples & Analogies', desc: 'Real-world practical examples' },
];

export default function Chatbot({ studentInfo }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialConvId = searchParams.get('conv');

  const [conversations, setConversations] = useState([]);
  const [currentConvId, setCurrentConvId] = useState(initialConvId ? Number(initialConvId) : null);
  const currentConvIdRef = useRef(currentConvId);
  currentConvIdRef.current = currentConvId;
  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [analyzingImage, setAnalyzingImage] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [attachedDocuments, setAttachedDocuments] = useState([]);
  const [uploadingFiles, setUploadingFiles] = useState(false);
  const [uploadQueue, setUploadQueue] = useState([]);
  const [isDocumentDragActive, setIsDocumentDragActive] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [chatError, setChatError] = useState('');
  const [pendingImage, setPendingImage] = useState(null);
  const [documentSearch, setDocumentSearch] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isVoiceStopping, setIsVoiceStopping] = useState(false);
  const [voiceError, setVoiceError] = useState('');

  const [selectedStyle, setSelectedStyle] = useState('detailed');
  const [suggestedQuestions, setSuggestedQuestions] = useState([]);
  const [copiedMsgId, setCopiedMsgId] = useState(null);
  const [sourceModal, setSourceModal] = useState(null);

  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);
  const imageFileInputRef = useRef(null);
  const uploadControllersRef = useRef(new Map());
  const cancelledUploadsRef = useRef(new Set());
  const recognitionRef = useRef(null);
  const voiceSessionRef = useRef(null);
  const imagePreviewUrlsRef = useRef(new Set());
  const completedUploadAttachmentsRef = useRef(new Set());

  const revokeImagePreview = (previewUrl) => {
    if (!previewUrl || !imagePreviewUrlsRef.current.has(previewUrl)) return;
    URL.revokeObjectURL(previewUrl);
    imagePreviewUrlsRef.current.delete(previewUrl);
  };

  const updateInputMessage = (value) => {
    setInputMessage(value);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 120)}px`;
    }
  };

  const handleToggleVoiceDictation = () => {
    if (recognitionRef.current) {
      if (isListening && !isVoiceStopping) {
        setIsListening(false);
        setIsVoiceStopping(true);
        try {
          recognitionRef.current.stop();
        } catch (error) {
          console.error('Could not stop voice dictation:', error);
          setIsListening(true);
          setIsVoiceStopping(false);
          setVoiceError('Could not stop voice dictation. Please try again.');
        }
      }
      return;
    }

    setVoiceError('');
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setVoiceError('Voice dictation is not supported in this browser. Please use a supported browser or type your message.');
      return;
    }

    let recognition;
    try {
      recognition = new SpeechRecognition();
    } catch (error) {
      console.error('Could not create voice recognition:', error);
      setVoiceError('Could not start voice dictation. Check microphone permissions and try again.');
      return;
    }

    const session = { baseText: inputMessage, cancelled: false };
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language || 'en-US';

    recognition.onresult = (event) => {
      if (session.cancelled) return;

      let transcript = '';
      for (let index = 0; index < event.results.length; index += 1) {
        transcript += event.results[index][0]?.transcript || '';
      }
      const separator = session.baseText && transcript && !/\s$/.test(session.baseText) ? ' ' : '';
      updateInputMessage(`${session.baseText}${separator}${transcript}`);
    };

    recognition.onerror = (event) => {
      if (session.cancelled || event.error === 'aborted') return;
      const messagesByError = {
        'not-allowed': 'Microphone permission was denied. Allow microphone access to dictate a message.',
        'service-not-allowed': 'Microphone permission was denied. Allow microphone access to dictate a message.',
        'audio-capture': 'No microphone was found. Connect a microphone and try again.',
        network: 'Voice recognition could not connect. Check your connection and try again.',
        'no-speech': 'No speech was detected. Try speaking again.',
      };
      setVoiceError(messagesByError[event.error] || 'Voice dictation encountered an error. Please try again or type your message.');
    };

    recognition.onend = () => {
      if (recognitionRef.current === recognition) recognitionRef.current = null;
      if (voiceSessionRef.current === session) voiceSessionRef.current = null;
      setIsListening(false);
      setIsVoiceStopping(false);
    };

    recognitionRef.current = recognition;
    voiceSessionRef.current = session;
    try {
      recognition.start();
      setIsListening(true);
    } catch (error) {
      console.error('Could not start voice dictation:', error);
      recognitionRef.current = null;
      voiceSessionRef.current = null;
      setIsListening(false);
      setVoiceError('Could not start voice dictation. Check microphone permissions and try again.');
    }
  };

  const handleCancelVoiceDictation = () => {
    const session = voiceSessionRef.current;
    if (!session) return;

    session.cancelled = true;
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    voiceSessionRef.current = null;
    updateInputMessage(session.baseText);
    setIsListening(false);
    setIsVoiceStopping(false);
    setVoiceError('');

    if (recognition) {
      try {
        recognition.abort();
      } catch (error) {
        console.error('Could not cancel voice dictation:', error);
      }
    }
  };

  useEffect(() => () => {
    uploadControllersRef.current.forEach((controller) => controller.abort());
    uploadControllersRef.current.clear();
    const recognition = recognitionRef.current;
    if (recognition) {
      if (voiceSessionRef.current) voiceSessionRef.current.cancelled = true;
      recognition.onresult = null;
      recognition.onerror = null;
      recognition.onend = null;
      recognitionRef.current = null;
      voiceSessionRef.current = null;
      try {
        recognition.abort();
      } catch (error) {
        console.error('Could not stop voice dictation during cleanup:', error);
      }
    }
    imagePreviewUrlsRef.current.forEach((previewUrl) => URL.revokeObjectURL(previewUrl));
    imagePreviewUrlsRef.current.clear();
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  // Load conversations & documents list
  useEffect(() => {
    fetchConversations();
    fetchDocuments();
  }, []);

  // Use generic suggestions; the selected PDFs provide the session's study context.
  useEffect(() => {
    chatApi.getSuggestedQuestions('General')
      .then((res) => setSuggestedQuestions(res.data.questions || []))
      .catch((err) => console.error(err));
  }, []);

  // Load conversation details when currentConvId changes
  useEffect(() => {
    if (currentConvId) {
      chatApi.getConversation(currentConvId)
        .then((res) => {
          setMessages(res.data.messages || []);
          setSelectedStyle(res.data.response_style || 'detailed');
          setAttachedDocuments(res.data.documents || []);
        })
        .catch((err) => {
          console.error(err);
          setCurrentConvId(null);
        });
    } else {
      setMessages([]);
    }
  }, [currentConvId]);

  const fetchConversations = async () => {
    try {
      const res = await chatApi.getConversations();
      setConversations(res.data);
      if (!currentConvId && res.data.length > 0 && !initialConvId) {
        setCurrentConvId(res.data[0].id);
      }
    } catch (err) {
      console.error(err);
      setChatError(err.response?.data?.detail || err.message || 'Could not load chat sessions.');
    }
  };

  const fetchDocuments = async () => {
    try {
      const res = await documentsApi.list();
      setDocuments(res.data);
    } catch (err) {
      console.error(err);
      setUploadError(err.response?.data?.detail || err.message || 'Could not load study materials.');
    }
  };

  const hasProcessingDocuments = documents.some(
    (document) => ['waiting', 'processing'].includes(document.processing_status),
  );

  useEffect(() => {
    if (!hasProcessingDocuments) return undefined;
    const interval = window.setInterval(fetchDocuments, 3000);
    return () => window.clearInterval(interval);
  }, [hasProcessingDocuments]);

  const handleNewConversation = async () => {
    try {
      const res = await chatApi.createConversation({
        title: 'New Study Session',
        response_style: selectedStyle,
      });
      setConversations((current) => [res.data, ...current]);
      setCurrentConvId(res.data.id);
      setAttachedDocuments(res.data.documents || []);
      setSearchParams({ conv: res.data.id });
    } catch (err) {
      console.error(err);
      setChatError(err.response?.data?.detail || 'Could not create a new chat session.');
    }
  };

  const handleDeleteConversation = async (e, convId) => {
    e.stopPropagation();
    if (!window.confirm('Delete this conversation history?')) return;
    try {
      await chatApi.deleteConversation(convId);
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (currentConvId === convId) {
        setCurrentConvId(remaining.length > 0 ? remaining[0].id : null);
        if (remaining.length > 0) setSearchParams({ conv: remaining[0].id });
        else {
          setAttachedDocuments([]);
          setSearchParams({});
        }
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleClearAll = async () => {
    if (!window.confirm('Clear all conversation histories?')) return;
    try {
      await chatApi.clearAllConversations();
      setConversations([]);
      setCurrentConvId(null);
      setMessages([]);
      setAttachedDocuments([]);
      setSelectedDocId('');
      setSearchParams({});
    } catch (err) {
      console.error(err);
    }
  };

  const ensureConversation = async () => {
    if (currentConvId) return currentConvId;
    const res = await chatApi.createConversation({
      title: 'New Study Session',
      response_style: selectedStyle,
    });
    const conversationId = res.data.id;
    setConversations((current) => [res.data, ...current]);
    setCurrentConvId(conversationId);
    setSearchParams({ conv: conversationId });
    return conversationId;
  };

  const updateAttachedDocuments = async (
    conversationId,
    nextDocuments,
    responseStyle = selectedStyle,
  ) => {
    const res = await chatApi.updateConversationDocuments(
      conversationId,
      nextDocuments.map((document) => document.id),
      { response_style: responseStyle },
    );
    if (currentConvIdRef.current === conversationId) {
      setAttachedDocuments(res.data.documents || []);
    }
    setConversations((current) => current.map((conversation) => (
      conversation.id === conversationId
        ? { ...conversation, documents: res.data.documents, document_ids: res.data.document_ids }
        : conversation
    )));
  };

  const handleToggleDocument = async (document) => {
    const isAttached = attachedDocuments.some((item) => item.id === document.id);
    const nextDocuments = isAttached
      ? attachedDocuments.filter((item) => item.id !== document.id)
      : [...attachedDocuments, document];
    setUploadError('');
    try {
      const conversationId = await ensureConversation();
      await updateAttachedDocuments(conversationId, nextDocuments);
    } catch (error) {
      console.error('Failed to update selected study materials:', error);
      setUploadError(error.response?.data?.detail || "Could not update this chat's study materials.");
    }
  };

  const persistConversationContext = async (updates) => {
    if (!currentConvId) return;
    const scope = {
      response_style: selectedStyle,
      ...updates,
    };
    try {
      await chatApi.updateConversationContext(currentConvId, scope);
    } catch (error) {
      console.error('Failed to save chat settings:', error);
      setChatError(error.response?.data?.detail || 'Could not save this chat session settings.');
    }
  };

  const updateUploadQueueItem = (uploadId, updates) => {
    setUploadQueue((current) => current.map((item) => (
      item.id === uploadId ? { ...item, ...updates } : item
    )));
  };

  const upsertDocument = (document) => {
    setDocuments((current) => [
      document,
      ...current.filter((item) => item.id !== document.id),
    ]);
  };

  const getUploadErrorMessage = (error) => {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (error.code === 'ERR_CANCELED' || error.name === 'AbortError') return 'Upload canceled.';
    if (error.isAxiosError && !error.response) {
      return 'Connection interrupted. Check your network and retry this file.';
    }
    if (error.message) return error.message;
    return 'The upload failed. Please retry this file.';
  };

  const uploadOneDocument = async (item, conversationId) => {
    const controller = new AbortController();
    uploadControllersRef.current.set(item.id, controller);
    updateUploadQueueItem(item.id, { status: 'uploading', progress: 0, error: '' });

    try {
      const formData = new FormData();
      formData.append('file', item.file);
      const educationLevel = studentInfo?.education_level || 'School';
      formData.append('education_level', educationLevel);
      formData.append('subject', studentInfo?.favorite_subject || 'General');
      if (educationLevel === 'Engineering') {
        formData.append('class_grade', studentInfo?.academic_year || '');
        formData.append('university', studentInfo?.university || '');
        formData.append('scheme', studentInfo?.scheme || '');
        formData.append('branch', studentInfo?.branch || '');
        formData.append('academic_year', studentInfo?.academic_year || '');
        formData.append('semester', studentInfo?.semester || '');
      } else {
        formData.append('class_grade', studentInfo?.target_class || 'Class 10');
      }

      const response = await documentsApi.upload(formData, {
        signal: controller.signal,
        onUploadProgress: (event) => {
          if (!event.total || controller.signal.aborted) return;
          const progress = Math.min(99, Math.round((event.loaded / event.total) * 100));
          updateUploadQueueItem(item.id, {
            progress,
            status: 'uploading',
          });
        },
      });
      const document = response.data;
      updateUploadQueueItem(item.id, {
        documentId: document.id,
        conversationId,
        progress: 100,
        status: document.processing_status,
      });
      upsertDocument(document);

      if (document.processing_status === 'needs_review') {
        const message = document.processing_error || 'No selectable text was found in this document.';
        updateUploadQueueItem(item.id, {
          status: 'failed',
          error: message,
          retryable: false,
        });
        throw new Error(message);
      }
      if (document.processing_status === 'failed') {
        throw new Error(document.processing_error || 'The server could not process this document.');
      }
      if (document.processing_status === 'completed') {
        updateUploadQueueItem(item.id, { status: 'completed', progress: 100 });
      }
      return document;
    } finally {
      if (uploadControllersRef.current.get(item.id) === controller) {
        uploadControllersRef.current.delete(item.id);
      }
    }
  };

  const attachCompletedDocuments = async (conversationId, completedDocuments) => {
    const readyDocuments = completedDocuments.filter(
      (document) => document.processing_status === 'completed',
    );
    if (!readyDocuments.length) return;
    const conversation = await chatApi.getConversation(conversationId);
    const byId = new Map(
      [...(conversation.data.documents || []), ...readyDocuments]
        .map((document) => [document.id, document]),
    );
    await updateAttachedDocuments(
      conversationId,
      Array.from(byId.values()),
      conversation.data.response_style || selectedStyle,
    );
  };

  useEffect(() => {
    const documentsById = new Map(documents.map((document) => [document.id, document]));
    const readyUploadsByConversation = new Map();
    let changed = false;
    const nextQueue = uploadQueue.map((item) => {
      if (!item.documentId || !['waiting', 'processing'].includes(item.status)) return item;
      const document = documentsById.get(item.documentId);
      if (!document) return item;

      if (document.processing_status === 'completed') {
        changed = true;
        if (!completedUploadAttachmentsRef.current.has(item.id)) {
          completedUploadAttachmentsRef.current.add(item.id);
          if (item.conversationId) {
            const ready = readyUploadsByConversation.get(item.conversationId) || [];
            ready.push(document);
            readyUploadsByConversation.set(item.conversationId, ready);
          }
        }
        return { ...item, status: 'completed', progress: 100, error: '' };
      }
      if (['failed', 'needs_review'].includes(document.processing_status)) {
        changed = true;
        return {
          ...item,
          status: 'failed',
          error: document.processing_error || 'The server could not process this document.',
          retryable: document.processing_status !== 'needs_review',
        };
      }
      if (document.processing_status !== item.status) {
        changed = true;
        return { ...item, status: document.processing_status };
      }
      return item;
    });

    if (changed) setUploadQueue(nextQueue);
    readyUploadsByConversation.forEach((readyDocuments, conversationId) => {
      attachCompletedDocuments(conversationId, readyDocuments).catch((error) => {
        console.error('Could not attach the processed study material to this chat:', error);
        setUploadError(
          error.response?.data?.detail || 'The material is ready, but could not be attached to this chat.',
        );
      });
    });
  }, [documents, uploadQueue]);

  const validateDocumentFile = (file) => {
    const extension = file.name.split('.').pop()?.toLowerCase();
    if (!SUPPORTED_DOCUMENT_EXTENSIONS.has(extension)) {
      return 'Unsupported file type. Choose a PDF, DOCX, or TXT file.';
    }
    if (file.size === 0) return 'This file is empty.';
    if (file.size > MAX_DOCUMENT_SIZE_BYTES) {
      return `Files must be ${MAX_DOCUMENT_SIZE_MB}MB or smaller.`;
    }
    return '';
  };

  const enqueueDocumentFiles = async (files) => {
    if (!files.length) return;
    const items = files.map((file, index) => {
      const validationError = validateDocumentFile(file);
      return {
        id: window.crypto?.randomUUID?.() || `${Date.now()}-${index}-${Math.random()}`,
        file,
        filename: file.name,
        status: validationError ? 'failed' : 'waiting',
        progress: 0,
        error: validationError,
        retryable: !validationError,
        documentId: null,
      };
    });
    setUploadQueue((current) => [...current, ...items]);
    const readyItems = items.filter((item) => !item.error);
    if (!readyItems.length) return;

    setUploadingFiles(true);
    setUploadError('');
    let conversationId;
    try {
      conversationId = await ensureConversation();
    } catch (error) {
      const message = getUploadErrorMessage(error);
      readyItems.forEach((item) => updateUploadQueueItem(item.id, { status: 'failed', error: message }));
      setUploadingFiles(false);
      return;
    }

    const completedDocuments = [];
    let nextItemIndex = 0;
    const uploadWorker = async () => {
      while (nextItemIndex < readyItems.length) {
        const item = readyItems[nextItemIndex];
        nextItemIndex += 1;
        if (cancelledUploadsRef.current.has(item.id)) continue;
        try {
          completedDocuments.push(await uploadOneDocument(item, conversationId));
        } catch (error) {
          console.error(`Study material upload failed for ${item.filename}:`, error);
          updateUploadQueueItem(item.id, { status: 'failed', error: getUploadErrorMessage(error) });
        }
      }
    };

    try {
      await Promise.all(
        Array.from({ length: Math.min(2, readyItems.length) }, () => uploadWorker()),
      );
      try {
        await attachCompletedDocuments(conversationId, completedDocuments);
      } catch (error) {
        console.error('Could not attach uploaded study materials to this chat:', error);
        setUploadError(error.response?.data?.detail || 'Files uploaded, but could not attach them to this chat.');
      }
    } finally {
      setUploadingFiles(false);
      await fetchDocuments();
    }
  };

  const handleUploadFiles = (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    enqueueDocumentFiles(files);
  };

  const handleDocumentDrop = (event) => {
    event.preventDefault();
    setIsDocumentDragActive(false);
    enqueueDocumentFiles(Array.from(event.dataTransfer.files || []));
  };

  const handleRetryUpload = async (item) => {
    if (!item.file || uploadingFiles) return;
    cancelledUploadsRef.current.delete(item.id);
    setUploadingFiles(true);
    setUploadError('');
    try {
      const conversationId = await ensureConversation();
      const document = await uploadOneDocument(item, conversationId);
      await attachCompletedDocuments(conversationId, [document]);
      await fetchDocuments();
    } catch (error) {
      console.error(`Study material retry failed for ${item.filename}:`, error);
      updateUploadQueueItem(item.id, { status: 'failed', error: getUploadErrorMessage(error) });
    } finally {
      setUploadingFiles(false);
    }
  };

  const handleCancelUpload = async (item) => {
    cancelledUploadsRef.current.add(item.id);
    uploadControllersRef.current.get(item.id)?.abort();
    updateUploadQueueItem(item.id, { status: 'failed', error: 'Upload canceled.' });
    if (!item.documentId) return;
    try {
      await documentsApi.delete(item.documentId);
      setDocuments((current) => current.filter((document) => document.id !== item.documentId));
      const nextDocuments = attachedDocuments.filter((document) => document.id !== item.documentId);
      setAttachedDocuments(nextDocuments);
      if (currentConvId) await updateAttachedDocuments(currentConvId, nextDocuments);
    } catch (error) {
      console.error('Could not cancel document processing:', error);
      updateUploadQueueItem(item.id, {
        status: 'failed',
        error: 'Upload stopped, but the server could not remove the saved copy. Remove it from Study materials.',
      });
    }
  };

  const handleDismissUpload = (uploadId) => {
    completedUploadAttachmentsRef.current.delete(uploadId);
    setUploadQueue((current) => current.filter((item) => item.id !== uploadId));
  };

  const handleRemoveUploadedItem = async (item) => {
    const document = documents.find((candidate) => candidate.id === item.documentId);
    if (document) await handleDeleteDocument(document);
    handleDismissUpload(item.id);
  };

  const handleSelectImage = (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    setUploadError('');
    const extension = file.name.split('.').pop()?.toLowerCase();
    const acceptedMimeTypes = SUPPORTED_IMAGE_TYPES[extension];
    if (!acceptedMimeTypes || (file.type && !acceptedMimeTypes.includes(file.type.toLowerCase()))) {
      setUploadError('Unsupported image type. Choose a PNG, JPG, JPEG, or WEBP image.');
      return;
    }
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      setUploadError(`Images must be ${MAX_IMAGE_SIZE_MB}MB or smaller.`);
      return;
    }
    if (file.size === 0) {
      setUploadError('The selected image is empty.');
      return;
    }

    if (pendingImage) revokeImagePreview(pendingImage.previewUrl);
    const previewUrl = URL.createObjectURL(file);
    imagePreviewUrlsRef.current.add(previewUrl);
    setPendingImage({ file, previewUrl });
  };

  const handleRemovePendingImage = () => {
    if (pendingImage) revokeImagePreview(pendingImage.previewUrl);
    setPendingImage(null);
  };

  const handleRemoveAttachment = async (documentId) => {
    const nextDocuments = attachedDocuments.filter((document) => document.id !== documentId);
    try {
      if (currentConvId) await updateAttachedDocuments(currentConvId, nextDocuments);
      else setAttachedDocuments(nextDocuments);
    } catch (error) {
      console.error('Failed to remove chat attachment:', error);
      setUploadError(error.response?.data?.detail || 'Could not remove this attachment from the chat.');
    }
  };

  const handleDeleteDocument = async (document) => {
    if (!window.confirm(`Permanently remove "${document.filename}" from ExamMate AI?`)) return;

    setUploadError('');
    try {
      await documentsApi.delete(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      const nextDocuments = attachedDocuments.filter((item) => item.id !== document.id);
      setAttachedDocuments(nextDocuments);
      if (currentConvId) {
        await updateAttachedDocuments(currentConvId, nextDocuments);
      }
    } catch (error) {
      console.error('Failed to delete study material:', error);
      setUploadError(error.response?.data?.detail || 'Could not delete this study material. Please try again.');
    }
  };

  const handleSendMessage = async (textToSend) => {
    const originalInputText = textToSend || inputMessage;
    const imageToSend = pendingImage;
    if ((!originalInputText.trim() && !imageToSend) || loading || recognitionRef.current) return;
    const text = originalInputText.trim() ? originalInputText : DEFAULT_IMAGE_MESSAGE;

    setInputMessage('');
    setPendingImage(null);
    setChatError('');
    setAnalyzingImage(Boolean(imageToSend));
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    const tempUserMsg = {
      id: Date.now(),
      sender: 'user',
      content: text,
      response_style: selectedStyle,
      created_at: new Date().toISOString(),
      imagePreviewUrl: imageToSend?.previewUrl,
      imageFilename: imageToSend?.file.name,
    };

    setMessages((prev) => [...prev, tempUserMsg]);
    setLoading(true);
    const streamController = new AbortController();
    const streamTimeout = window.setTimeout(() => streamController.abort(), 180000);

    // Use SSE Streaming for instant real-time typing effect
    try {
      let response;
      if (imageToSend) {
        const formData = new FormData();
        formData.append('image', imageToSend.file);
        formData.append('message', text);
        if (currentConvId) formData.append('conversation_id', currentConvId);
        attachedDocuments.forEach((document) => formData.append('document_ids', document.id));
        formData.append('response_style', selectedStyle);
        response = await fetch(`${API_BASE_URL}/chat/stream-image`, {
          credentials: 'include',
          method: 'POST',
          body: formData,
          signal: streamController.signal,
        });
      } else {
        response = await fetch(`${API_BASE_URL}/chat/stream`, {
          credentials: 'include',
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: text,
            conversation_id: currentConvId,
            document_ids: attachedDocuments.map((document) => document.id),
            response_style: selectedStyle,
          }),
          signal: streamController.signal,
        });
      }

      if (!response.ok) {
        const errorBody = await response.json().catch(() => ({}));
        setChatError(errorBody.detail || 'Gemini could not complete the response.');
        if (imageToSend) {
          setPendingImage(imageToSend);
          updateInputMessage(originalInputText);
          setMessages((prev) => prev.filter((message) => message.id !== tempUserMsg.id));
        }
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let assistantText = '';
      let receivedSources = [];
      let convId = currentConvId;

      // Add placeholder assistant message
      const tempAsstId = Date.now() + 1;
      setMessages((prev) => [
        ...prev,
        {
          id: tempAsstId,
          sender: 'assistant',
          content: '',
          sources: [],
          response_style: selectedStyle,
          created_at: new Date().toISOString(),
        },
      ]);

      let buffer = '';
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop(); // keep partial line

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.substring(6));
              if (data.event === 'meta') {
                convId = data.conversation_id;
                receivedSources = data.sources || [];
                if (!currentConvId && convId) {
                  setCurrentConvId(convId);
                  setSearchParams({ conv: convId });
                  fetchConversations();
                }
              } else if (data.event === 'token') {
                assistantText += data.text;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === tempAsstId
                      ? { ...m, content: assistantText, sources: receivedSources }
                      : m
                  )
                );
              } else if (data.event === 'done') {
                setLoading(false);
                fetchConversations();
              } else if (data.event === 'error') {
                setChatError(data.message || 'Gemini could not complete the response.');
                setMessages((prev) => prev.filter((message) => message.id !== tempAsstId));
              }
            } catch (e) {
              console.error('Error parsing SSE line:', e);
            }
          }
        }
      }
    } catch (err) {
      if (imageToSend) {
        console.error('Image chat stream failed:', err);
        setChatError(streamController.signal.aborted
          ? 'The response timed out. The backend may be starting; please retry shortly.'
          : err.message || 'Image analysis failed. Please try again.');
        setPendingImage(imageToSend);
        updateInputMessage(originalInputText);
        setMessages((prev) => prev.filter((message) => message.id !== tempUserMsg.id));
        return;
      }
      console.error('Streaming error, falling back to non-streaming API:', err);
      // Fallback
      try {
        const res = await chatApi.sendMessage({
          message: text,
          conversation_id: currentConvId,
          document_ids: attachedDocuments.map((document) => document.id),
          response_style: selectedStyle,
        });
        setMessages((prev) => [
          ...prev,
          {
            id: res.data.message_id,
            sender: 'assistant',
            content: res.data.content,
            sources: res.data.sources,
            response_style: selectedStyle,
            created_at: res.data.created_at,
          },
        ]);
        if (!currentConvId) {
          setCurrentConvId(res.data.conversation_id);
          setSearchParams({ conv: res.data.conversation_id });
          fetchConversations();
        }
      } catch (fallbackErr) {
        console.error(fallbackErr);
        setChatError(fallbackErr.response?.data?.detail || fallbackErr.message || 'The AI response failed. Check the Gemini API configuration and try again.');
      }
    } finally {
      window.clearTimeout(streamTimeout);
      setLoading(false);
      setAnalyzingImage(false);
    }
  };

  const handleCopy = (content, msgId) => {
    navigator.clipboard.writeText(content);
    setCopiedMsgId(msgId);
    setTimeout(() => setCopiedMsgId(null), 2000);
  };

  return (
    <div className="premium-panel flex h-[calc(100vh-5.5rem)] rounded-2xl overflow-hidden">
      {/* Left Conversations Sidebar */}
      <div className="w-72 border-r border-slate-200/80 bg-slate-50/50 flex flex-col hidden md:flex">
        <div className="p-3 border-b border-slate-200/60 flex items-center justify-between">
          <button
            onClick={handleNewConversation}
            className="flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-semibold text-xs shadow-xs transition-colors"
          >
            <Plus className="w-4 h-4" />
            New Chat Session
          </button>
          {conversations.length > 0 && (
            <button
              onClick={handleClearAll}
              className="ml-2 p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
              title="Clear all chats"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => {
                setCurrentConvId(c.id);
                setSearchParams({ conv: c.id });
              }}
              className={`p-2.5 rounded-xl cursor-pointer text-xs transition-all group flex items-start justify-between gap-2 ${
                currentConvId === c.id
                  ? 'bg-brand-50 text-brand-900 border border-brand-200 font-medium'
                  : 'text-slate-600 hover:bg-slate-100/80 hover:text-slate-900'
              }`}
            >
              <div className="min-w-0 flex-1">
                <p className="font-semibold truncate">{c.title}</p>
                {c.documents?.length > 0 && (
                  <p className="text-[10px] text-brand-600 mt-1 truncate">
                    {c.documents.length} attached study {c.documents.length === 1 ? 'material' : 'materials'}
                  </p>
                )}
              </div>
              <button
                onClick={(e) => handleDeleteConversation(e, c.id)}
                className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-100 hover:text-rose-600 text-slate-400 transition-opacity"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}

          {conversations.length === 0 && (
            <div className="p-6 text-center text-slate-400 text-xs">
              <Bot className="w-8 h-8 mx-auto text-slate-300 mb-2" />
              No past conversations
            </div>
          )}
        </div>
      </div>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col min-w-0 bg-gradient-to-b from-white to-[#F7F7F7]">
        {/* Top Controls Bar */}
        <div className="px-4 py-2.5 border-b border-slate-200/80 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <details className="relative">
              <summary className="list-none cursor-pointer bg-white border border-slate-200 rounded-lg px-3 py-1.5 font-medium text-slate-700 shadow-xs hover:border-brand-300">
                <Layers className="w-3.5 h-3.5 inline mr-1.5 text-brand-600" />
                Study materials ({attachedDocuments.length})
                <ChevronDown className="w-3.5 h-3.5 inline ml-1.5 text-slate-400" />
              </summary>
              <div className="premium-panel absolute left-0 top-full mt-2 z-20 w-72 max-h-80 overflow-hidden rounded-xl shadow-xl">
                <div className="p-2 border-b border-slate-100">
                  <input
                    value={documentSearch}
                    onChange={(event) => setDocumentSearch(event.target.value)}
                    placeholder="Search uploaded materials"
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs focus:border-brand-400 focus:outline-none"
                  />
                </div>
                <div className="max-h-64 overflow-y-auto p-1.5">
                  {documents
                    .filter((document) => document.filename.toLowerCase().includes(documentSearch.toLowerCase()))
                    .map((document) => (
                      <div key={document.id} className="flex items-start gap-2 rounded-lg px-2 py-2 hover:bg-slate-50">
                        <input
                          type="checkbox"
                          checked={attachedDocuments.some((item) => item.id === document.id)}
                          onChange={() => handleToggleDocument(document)}
                          disabled={uploadingFiles || loading || document.processing_status !== 'completed'}
                          className="mt-0.5 accent-brand-600 cursor-pointer"
                          aria-label={`Use ${document.filename} in this chat`}
                        />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-xs font-medium text-slate-700">{document.filename}</span>
                          <span className="block text-[10px] text-slate-400">
                            {document.processing_status === 'waiting'
                              ? 'Waiting to process'
                              : document.processing_status === 'processing'
                                ? 'Processing and indexing'
                                : document.processing_status === 'failed'
                                  ? 'Processing failed'
                                  : document.processing_status === 'needs_review'
                                    ? 'No searchable text'
                                    : `${document.chunk_count || 0} indexed chunks`}
                          </span>
                          {document.processing_error && (
                            <span className="block text-[10px] text-rose-600">{document.processing_error}</span>
                          )}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleDeleteDocument(document)}
                          disabled={uploadingFiles || loading}
                          className="shrink-0 rounded-md p-1.5 text-slate-400 hover:bg-[#FCE8E8] hover:text-[#B93832] disabled:opacity-40"
                          title={`Remove ${document.filename}`}
                          aria-label={`Remove ${document.filename}`}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  {documents.length === 0 && (
                    <p className="p-3 text-center text-xs text-slate-400">Upload a PDF, DOCX, or TXT to add study material.</p>
                  )}
                  {documents.length > 0 && documents.filter((document) => document.filename.toLowerCase().includes(documentSearch.toLowerCase())).length === 0 && (
                    <p className="p-3 text-center text-xs text-slate-400">No matching materials.</p>
                  )}
                </div>
              </div>
            </details>
          </div>

          {/* Response Style Selector */}
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-semibold text-slate-400 hidden sm:inline">Style:</span>
            <select
              value={selectedStyle}
              onChange={(e) => {
                setSelectedStyle(e.target.value);
                persistConversationContext({ response_style: e.target.value });
              }}
              className="bg-brand-50 text-brand-800 border border-brand-200 font-semibold rounded-lg px-2.5 py-1.5 shadow-xs focus:ring-1 focus:ring-brand-500"
            >
              {RESPONSE_STYLES.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center max-w-lg mx-auto text-center py-10">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-brand-700 to-brand-500 text-white flex items-center justify-center shadow-md shadow-brand-500/20 mb-4">
                <GraduationCap className="w-9 h-9" />
              </div>
              <h3 className="text-lg font-bold text-slate-900">
                ExamMate AI Tutor is Ready!
              </h3>
              <p className="text-xs text-slate-500 mt-1.5 max-w-sm">
                Ask any academic question, request a 2-mark or 5-mark structured exam answer, or learn from your uploaded textbooks.
              </p>

              {/* Suggested Questions */}
              {suggestedQuestions.length > 0 && (
                <div className="mt-6 w-full space-y-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 text-left">
                    Suggested Questions:
                  </p>
                  <div className="grid grid-cols-1 gap-2 text-left">
                    {suggestedQuestions.map((q, idx) => (
                      <button
                        key={idx}
                        onClick={() => handleSendMessage(q)}
                        className="px-3 py-2 rounded-xl border border-slate-200/80 bg-slate-50/60 hover:bg-brand-50 hover:border-brand-200 hover:text-brand-700 text-xs text-slate-700 text-left transition-all flex items-center justify-between group"
                      >
                        <span className="truncate">{q}</span>
                        <ArrowRight className="w-3.5 h-3.5 text-slate-300 group-hover:text-brand-600 group-hover:translate-x-0.5 transition-all shrink-0 ml-2" />
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-3 max-w-3xl ${
                  msg.sender === 'user' ? 'ml-auto flex-row-reverse' : 'mr-auto'
                }`}
              >
                {/* Avatar */}
                <div
                  className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 text-white shadow-xs ${
                    msg.sender === 'user'
                      ? 'bg-slate-700'
                      : 'bg-gradient-to-br from-brand-700 to-brand-500'
                  }`}
                >
                  {msg.sender === 'user' ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                </div>

                {/* Bubble */}
                <div
                  className={`rounded-2xl p-4 shadow-xs text-sm ${
                    msg.sender === 'user'
                      ? 'bg-brand-50 text-brand-900 border border-brand-100 rounded-tr-xs'
                      : 'bg-white border border-slate-200/80 text-slate-800 rounded-tl-xs'
                  }`}
                >
                  {/* Style pill for assistant */}
                  {msg.sender === 'assistant' && msg.response_style && (
                    <div className="flex items-center justify-between gap-3 pb-2 mb-2 border-b border-slate-100">
                      <span className="px-2 py-0.5 rounded-md bg-brand-50 text-brand-700 font-semibold text-[10px] tracking-wide uppercase">
                        {msg.response_style}
                      </span>
                      <button
                        onClick={() => handleCopy(msg.content, msg.id)}
                        className="text-slate-400 hover:text-slate-600 text-xs flex items-center gap-1 transition-colors"
                        title="Copy answer"
                      >
                        {copiedMsgId === msg.id ? (
                          <>
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                            <span className="text-emerald-600 text-[11px]">Copied</span>
                          </>
                        ) : (
                          <>
                            <Copy className="w-3.5 h-3.5" />
                            <span className="text-[11px]">Copy</span>
                          </>
                        )}
                      </button>
                    </div>
                  )}

                  {msg.imagePreviewUrl && (
                    <div className="mb-2">
                      <img
                        src={msg.imagePreviewUrl}
                        alt={msg.imageFilename || 'Uploaded study image'}
                        className="max-h-64 max-w-full rounded-xl border border-brand-100 object-contain"
                      />
                      {msg.imageFilename && (
                        <p className="mt-1 text-[11px] text-slate-500">{msg.imageFilename}</p>
                      )}
                    </div>
                  )}
                  {msg.sender === 'user' ? (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  ) : (
                    <MarkdownRenderer content={msg.content} />
                  )}

                  {/* Sources citation list */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="mt-3 pt-2.5 border-t border-slate-100 flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1">
                        <BookOpen className="w-3 h-3 text-brand-600" /> Grounded in:
                      </span>
                      {msg.sources.map((s, idx) => (
                        <button
                          key={idx}
                          onClick={() => setSourceModal(s)}
                          className="px-2 py-0.5 rounded-md bg-slate-100 hover:bg-brand-50 text-[11px] text-brand-700 font-medium border border-slate-200/80 transition-colors"
                        >
                          📄 {s.document} (P. {s.page})
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {/* Loading indicator */}
          {loading && (
            <div className="flex gap-3 max-w-xl mr-auto">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-brand-700 to-brand-500 flex items-center justify-center text-white shrink-0 shadow-xs">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-white border border-slate-200/80 rounded-2xl rounded-tl-xs p-4 shadow-xs flex items-center gap-2">
                <span className="text-xs text-slate-500 font-medium">
                  {analyzingImage ? 'ExamMate AI is analyzing your image' : 'ExamMate AI is thinking'}
                </span>
                <div className="flex items-center gap-1">
                  <span className="w-1.5 h-1.5 bg-brand-600 rounded-full animate-pulse-dot-1" />
                  <span className="w-1.5 h-1.5 bg-brand-600 rounded-full animate-pulse-dot-2" />
                  <span className="w-1.5 h-1.5 bg-brand-600 rounded-full animate-pulse-dot-3" />
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Bottom Input Area */}
        <div
          className={`relative p-3 sm:p-4 border-t border-slate-200/80 bg-gradient-to-b from-[#FAFAFA] to-[#F1F1F1] ${
            isDocumentDragActive ? 'ring-2 ring-inset ring-brand-400 bg-brand-50/70' : ''
          }`}
          onDragEnter={(event) => {
            event.preventDefault();
            setIsDocumentDragActive(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setIsDocumentDragActive(false);
          }}
          onDrop={handleDocumentDrop}
        >
          {isDocumentDragActive && (
            <div className="pointer-events-none absolute inset-2 z-20 flex items-center justify-center rounded-xl border-2 border-dashed border-brand-500 bg-white/95 text-sm font-semibold text-brand-700">
              <Paperclip className="mr-2 h-5 w-5" />
              Drop PDF, DOCX, or TXT files to upload
            </div>
          )}
          {uploadQueue.length > 0 && (
            <div className="mb-3 max-h-56 space-y-2 overflow-y-auto rounded-xl border border-slate-200 bg-white p-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold text-slate-700">Study material uploads</p>
                <button
                  type="button"
                  onClick={() => setUploadQueue((current) => current.filter(
                    (item) => ['waiting', 'uploading', 'processing'].includes(item.status),
                  ))}
                  className="text-[11px] font-medium text-slate-500 hover:text-slate-800"
                  aria-label="Clear finished upload statuses"
                >
                  Clear finished
                </button>
              </div>
              <div className="space-y-2" role="list" aria-label="Upload status by file">
                {uploadQueue.map((item) => {
                  const active = ['waiting', 'uploading', 'processing'].includes(item.status);
                  const statusLabel = item.status.charAt(0).toUpperCase() + item.status.slice(1);
                  return (
                    <div
                      key={item.id}
                      role="listitem"
                      className="flex items-start gap-2 rounded-lg border border-slate-100 bg-slate-50/70 p-2.5"
                    >
                      <span className="mt-0.5 shrink-0">
                        {item.status === 'completed' ? (
                          <Check className="h-4 w-4 text-emerald-600" />
                        ) : item.status === 'failed' ? (
                          <AlertCircle className="h-4 w-4 text-rose-600" />
                        ) : item.status === 'waiting' ? (
                          <FileCheck2 className="h-4 w-4 text-slate-400" />
                        ) : (
                          <LoaderCircle className="h-4 w-4 animate-spin text-brand-600" />
                        )}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                          <p className="truncate text-xs font-medium text-slate-800">
                            {item.filename}
                            {item.file && (
                              <span className="ml-1.5 font-normal text-slate-500">
                                {formatFileSize(item.file.size)}
                              </span>
                            )}
                          </p>
                          <span className={`text-[10px] font-semibold ${
                            item.status === 'completed'
                              ? 'text-emerald-700'
                              : item.status === 'failed'
                                ? 'text-rose-700'
                                : 'text-brand-700'
                          }`}>{statusLabel}</span>
                        </div>
                        {item.status === 'uploading' && (
                          <div className="mt-1.5">
                            <div
                              className="h-1.5 overflow-hidden rounded-full bg-slate-200"
                              role="progressbar"
                              aria-label={`Upload progress for ${item.filename}`}
                              aria-valuemin="0"
                              aria-valuemax="100"
                              aria-valuenow={item.progress}
                            >
                              <div
                                className="h-full rounded-full bg-brand-600 transition-all"
                                style={{ width: `${item.progress}%` }}
                              />
                            </div>
                            <p className="mt-1 text-[10px] text-slate-500">{item.progress}% uploaded</p>
                          </div>
                        )}
                        {item.status === 'waiting' && (
                          <p className="mt-1 text-[10px] text-slate-500">Upload complete · waiting for a processing worker</p>
                        )}
                        {item.status === 'processing' && (
                          <p className="mt-1 text-[10px] text-slate-500">
                            Upload complete · extracting and indexing in the background
                          </p>
                        )}
                        {item.status === 'completed' && (
                          <p className="mt-1 text-[10px] font-medium text-emerald-700">Ready for chatbot use</p>
                        )}
                        {item.error && (
                          <p className={`mt-1 text-[10px] ${
                            item.status === 'completed' ? 'text-amber-700' : 'text-rose-700'
                          }`}>{item.error}</p>
                        )}
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        {active && (
                          <button
                            type="button"
                            onClick={() => handleCancelUpload(item)}
                            className="rounded-md px-1.5 py-1 text-[10px] font-medium text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                            title={`Cancel ${item.filename}`}
                            aria-label={`Cancel ${item.filename}`}
                          >
                            Cancel
                          </button>
                        )}
                        {item.status === 'failed' && item.file && (
                          <button
                            type="button"
                            onClick={() => handleRetryUpload(item)}
                            disabled={uploadingFiles || !item.retryable}
                            className="rounded-md px-1.5 py-1 text-[10px] font-semibold text-brand-700 hover:bg-brand-50 disabled:opacity-40"
                          >
                            Retry
                          </button>
                        )}
                        {item.status === 'completed' && item.documentId && (
                          <button
                            type="button"
                            onClick={() => handleRemoveUploadedItem(item)}
                            className="rounded-md p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-700"
                            title={`Remove ${item.filename} from uploaded materials`}
                            aria-label={`Remove ${item.filename} from uploaded materials`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                        {!active && (
                          <button
                            type="button"
                            onClick={() => handleDismissUpload(item.id)}
                            className="rounded-md p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                            title={`Dismiss ${item.filename} status`}
                            aria-label={`Dismiss ${item.filename} status`}
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          {attachedDocuments.length > 0 && (
            <div className="mb-3 flex flex-wrap gap-2">
              {attachedDocuments.map((document) => (
                <div key={document.id} className="flex items-center gap-2 max-w-full rounded-xl border border-brand-100 bg-brand-50/70 px-3 py-2">
                  <FileCheck2 className="w-4 h-4 shrink-0 text-brand-600" />
                  <span className="max-w-[200px] truncate text-[11px] font-medium text-slate-700">{document.filename}</span>
                  <span className="text-[10px] text-slate-500">
                    {document.processing_status === 'completed'
                      ? 'Indexed'
                      : document.processing_status === 'failed'
                        ? 'Processing failed'
                        : 'Text unavailable'}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleRemoveAttachment(document.id)}
                    disabled={uploadingFiles || loading}
                    className="rounded-full p-0.5 text-slate-400 hover:bg-white hover:text-rose-600 disabled:opacity-40"
                    title="Remove from this chat"
                    aria-label={`Remove ${document.filename} from this chat`}
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
          {uploadError && (
            <p role="alert" className="mb-2 flex items-center gap-1.5 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0" /> {uploadError}
            </p>
          )}
          {chatError && (
            <p role="alert" className="mb-2 flex items-center gap-1.5 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0" /> {chatError}
            </p>
          )}
          {voiceError && (
            <p role="alert" className="mb-2 flex items-center gap-1.5 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0" /> {voiceError}
            </p>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
            multiple
            onChange={handleUploadFiles}
            className="hidden"
          />
          <input
            ref={imageFileInputRef}
            type="file"
            accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
            onChange={handleSelectImage}
            className="hidden"
          />
          {pendingImage && (
            <div className="mb-3 inline-flex max-w-full items-center gap-3 rounded-xl border border-[#F1C4C4] bg-[#FCE8E8] p-2.5">
              <img
                src={pendingImage.previewUrl}
                alt={`Preview of ${pendingImage.file.name}`}
                className="h-14 w-14 shrink-0 rounded-lg border border-white object-cover"
              />
              <div className="min-w-0">
                <p className="max-w-[220px] truncate text-xs font-semibold text-slate-800">
                  {pendingImage.file.name}
                </p>
                <p className="text-[11px] text-slate-500">
                  Image ready to send · {(pendingImage.file.size / (1024 * 1024)).toFixed(1)} MB
                </p>
              </div>
              <button
                type="button"
                onClick={handleRemovePendingImage}
                disabled={loading}
                title="Remove image"
                aria-label="Remove image"
                className="shrink-0 rounded-full p-1 text-slate-500 hover:bg-white hover:text-[#B93832] disabled:opacity-40"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}
          <div className="relative rounded-2xl border border-slate-300 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-500/20 bg-white shadow-xs transition-all">
            <textarea
              ref={textareaRef}
              rows={1}
              value={inputMessage}
              onChange={(e) => {
                setInputMessage(e.target.value);
                e.target.style.height = 'auto';
                e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px`;
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage();
                }
              }}
              placeholder="Ask your AI tutor a question or request an exam-style answer..."
              className="w-full px-4 py-3 text-sm text-slate-800 placeholder-slate-400 bg-transparent resize-none focus:outline-none max-h-32"
            />
            <div className="px-3 pb-2.5 flex items-center justify-between text-xs text-slate-400">
              <div className="flex min-w-0 flex-wrap items-center gap-x-1 gap-y-1 sm:gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={uploadingFiles || loading}
                  title={`Upload PDF, DOCX, or TXT study materials (max ${MAX_DOCUMENT_SIZE_MB}MB each)`}
                  aria-label="Upload study materials"
                  className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-slate-500 hover:bg-brand-50 hover:text-brand-700 disabled:opacity-40"
                >
                  {uploadingFiles ? <LoaderCircle className="w-4 h-4 animate-spin" /> : <Paperclip className="w-4 h-4" />}
                  <span className="text-[11px]">{uploadingFiles ? 'Uploading...' : 'Upload materials'}</span>
                </button>
                <span className="hidden text-[10px] text-slate-400 md:inline">
                  PDF, DOCX, TXT · up to {MAX_DOCUMENT_SIZE_MB}MB
                </span>
                <button
                  type="button"
                  onClick={() => imageFileInputRef.current?.click()}
                  disabled={uploadingFiles || loading}
                  title={`Upload an image (PNG, JPG, JPEG, or WEBP; max ${MAX_IMAGE_SIZE_MB}MB)`}
                  aria-label="Upload image"
                  className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-slate-500 hover:bg-brand-50 hover:text-brand-700 disabled:opacity-40"
                >
                  <ImagePlus className="h-4 w-4" />
                  <span className="text-[11px]">Upload Image</span>
                </button>
                <span className="text-[11px] bg-slate-100 px-2 py-0.5 rounded text-slate-500">
                  {selectedStyle.toUpperCase()}
                </span>
                {attachedDocuments.length > 0 && (
                  <span className="text-[11px] bg-secondary-surface text-brand-700 px-2 py-0.5 rounded">
                    RAG Active
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                {isListening && (
                  <span className="hidden sm:flex items-center gap-1.5 mr-1 text-[11px] font-medium text-rose-700">
                    <span className="w-2 h-2 rounded-full bg-rose-600" />
                    Listening...
                  </span>
                )}
                {isVoiceStopping && (
                  <span className="hidden sm:inline mr-1 text-[11px] font-medium text-slate-500">
                    Finishing...
                  </span>
                )}
                {(isListening || isVoiceStopping) && (
                  <button
                    type="button"
                    onClick={handleCancelVoiceDictation}
                    title="Cancel voice dictation"
                    aria-label="Cancel voice dictation"
                    className="p-2 rounded-xl text-slate-500 hover:bg-rose-50 hover:text-rose-700 transition-colors"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleToggleVoiceDictation}
                  disabled={isVoiceStopping}
                  title={isListening ? 'Stop dictation' : 'Dictate message'}
                  aria-label={isListening ? 'Stop dictation' : 'Dictate message'}
                  aria-pressed={isListening}
                  className={`p-2 rounded-xl transition-colors disabled:cursor-wait ${
                    isListening
                      ? 'bg-rose-50 text-rose-700 hover:bg-rose-100'
                      : 'text-slate-500 hover:bg-brand-50 hover:text-brand-700'
                  }`}
                >
                  <Mic className="w-4 h-4" />
                </button>
                <button
                  onClick={() => handleSendMessage()}
                  disabled={(!inputMessage.trim() && !pendingImage) || loading || uploadingFiles || isListening || isVoiceStopping}
                  aria-label="Send message"
                  className="p-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-40 disabled:cursor-not-allowed text-white shadow-xs transition-colors"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Source Citation Modal */}
      {sourceModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-slate-200">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2 text-brand-700 font-bold text-sm">
                <BookOpen className="w-4 h-4" />
                Textbook Source Verification
              </div>
              <button
                onClick={() => setSourceModal(null)}
                className="text-slate-400 hover:text-slate-600 font-bold text-sm"
              >
                ✕
              </button>
            </div>
            <div className="mt-4 space-y-2">
              <p className="text-xs font-semibold text-slate-600">
                Document: <span className="text-slate-900 font-bold">{sourceModal.document}</span> (Page {sourceModal.page})
              </p>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 font-mono leading-relaxed">
                "{sourceModal.snippet}"
              </div>
            </div>
            <div className="mt-5 text-right">
              <button
                onClick={() => setSourceModal(null)}
                className="px-4 py-2 rounded-xl bg-brand-600 text-white font-semibold text-xs hover:bg-brand-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
