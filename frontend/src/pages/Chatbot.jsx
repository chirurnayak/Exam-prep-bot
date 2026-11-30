import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Send,
  Plus,
  Trash2,
  Copy,
  Check,
  BookOpen,
  FileText,
  Sparkles,
  Bot,
  User,
  GraduationCap,
  Info,
  ChevronDown,
  Layers,
  ArrowRight,
  Paperclip,
  X,
  LoaderCircle,
  AlertCircle,
  FileCheck2
} from 'lucide-react';
import MarkdownRenderer from '../components/MarkdownRenderer';
import { chatApi, documentsApi } from '../api/client';

const RESPONSE_STYLES = [
  { id: 'fast', label: 'Fast Answer', desc: 'Concise answer with faster generation' },
  { id: 'simple', label: 'Simple Explanation', desc: 'Easy language & friendly tone' },
  { id: 'detailed', label: 'Detailed Explanation', desc: 'Comprehensive syllabus coverage' },
  { id: 'exam-answer', label: 'Exam Answer', desc: 'Structured, exam-ready response' },
  { id: '2-mark', label: '2-Mark Answer', desc: 'Exact definition + key point' },
  { id: '5-mark', label: '5-Mark Answer', desc: 'Structured with working & diagram' },
  { id: '10-mark', label: '10-Mark Answer', desc: 'Full long essay answer' },
  { id: 'point-wise', label: 'Point-Wise Notes', desc: 'Bulleted key revision points' },
  { id: 'examples', label: 'Examples & Analogies', desc: 'Real-world practical examples' },
];

const SCHOOL_CLASSES = ['Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10', 'Class 11', 'Class 12'];
const ENGINEERING_YEARS = ['First Year', 'Second Year', 'Third Year', 'Fourth Year'];
const NCERT_SUBJECTS = ['Mathematics', 'Science', 'English', 'Social Science', 'Physics', 'Chemistry', 'Biology', 'Accountancy', 'Business Studies', 'Economics', 'History', 'Geography', 'Political Science', 'Computer Science', 'Informatics Practices'];

export default function Chatbot({ studentInfo }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialConvId = searchParams.get('conv');

  const [conversations, setConversations] = useState([]);
  const [currentConvId, setCurrentConvId] = useState(initialConvId ? Number(initialConvId) : null);
  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [attachedDocuments, setAttachedDocuments] = useState([]);
  const [uploadingFiles, setUploadingFiles] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [chatError, setChatError] = useState('');

  // Tutor controls
  const [selectedClass, setSelectedClass] = useState(studentInfo?.target_class || 'Class 10');
  const [selectedSubject, setSelectedSubject] = useState(studentInfo?.favorite_subject || '');
  const [selectedEducationLevel, setSelectedEducationLevel] = useState(studentInfo?.education_level || 'School');
  const [selectedUniversity, setSelectedUniversity] = useState(studentInfo?.university || '');
  const [selectedScheme, setSelectedScheme] = useState(studentInfo?.scheme || '');
  const [selectedBranch, setSelectedBranch] = useState(studentInfo?.branch || 'General');
  const [selectedAcademicYear, setSelectedAcademicYear] = useState(studentInfo?.academic_year || '');
  const [selectedSemester, setSelectedSemester] = useState(studentInfo?.semester || '');
  const [selectedStyle, setSelectedStyle] = useState('detailed');
  const [selectedDocId, setSelectedDocId] = useState('');
  const [suggestedQuestions, setSuggestedQuestions] = useState([]);
  const [copiedMsgId, setCopiedMsgId] = useState(null);
  const [sourceModal, setSourceModal] = useState(null);
  const isEngineering = selectedEducationLevel === 'Engineering';
  const scopedDocuments = documents.filter((document) => {
    if (document.education_level !== selectedEducationLevel) return false;
    if (!isEngineering) return document.class_grade === selectedClass;
    return document.university === selectedUniversity
      && document.scheme === selectedScheme
      && document.branch === selectedBranch
      && document.academic_year === selectedAcademicYear
      && document.semester === selectedSemester;
  });
  const mismatchedAttachments = attachedDocuments.filter((document) => (
    document.education_level !== selectedEducationLevel
    || document.subject !== selectedSubject
    || (isEngineering
      ? document.university !== selectedUniversity
        || document.scheme !== selectedScheme
        || document.branch !== selectedBranch
        || document.academic_year !== selectedAcademicYear
        || document.semester !== selectedSemester
      : document.class_grade !== selectedClass)
  ));
  const availableSubjects = isEngineering
    ? [...new Set([...(studentInfo?.subjects || []), ...scopedDocuments.map((document) => document.subject)])].filter(Boolean)
    : NCERT_SUBJECTS;

  useEffect(() => {
    setSelectedEducationLevel(studentInfo?.education_level || 'School');
    setSelectedUniversity(studentInfo?.university || '');
    setSelectedScheme(studentInfo?.scheme || '');
    setSelectedBranch(studentInfo?.branch || 'General');
    setSelectedAcademicYear(studentInfo?.academic_year || '');
    setSelectedSemester(studentInfo?.semester || '');
    setSelectedClass(studentInfo?.education_level === 'Engineering' ? studentInfo?.academic_year || '' : studentInfo?.target_class || 'Class 10');
    setSelectedSubject(studentInfo?.favorite_subject || '');
  }, [studentInfo]);

  useEffect(() => {
    if (availableSubjects.length && !availableSubjects.includes(selectedSubject)) {
      setSelectedSubject(availableSubjects[0]);
    } else if (!availableSubjects.length) {
      setSelectedSubject('');
    }
  }, [availableSubjects.join('|')]);

  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);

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

  // Fetch suggested questions whenever subject changes
  useEffect(() => {
    chatApi.getSuggestedQuestions(selectedSubject)
      .then((res) => setSuggestedQuestions(res.data.questions || []))
      .catch((err) => console.error(err));
  }, [selectedSubject]);

  // Load conversation details when currentConvId changes
  useEffect(() => {
    if (currentConvId) {
      chatApi.getConversation(currentConvId)
        .then((res) => {
          setMessages(res.data.messages || []);
          setSelectedSubject(res.data.subject || 'Science');
          setSelectedClass(res.data.class_grade || 'Class 10');
          setSelectedEducationLevel(res.data.education_level || 'School');
          setSelectedUniversity(res.data.university || '');
          setSelectedScheme(res.data.scheme || '');
          setSelectedBranch(res.data.branch || 'General');
          setSelectedAcademicYear(res.data.academic_year || '');
          setSelectedSemester(res.data.semester || '');
          setSelectedStyle(res.data.response_style || 'detailed');
          setAttachedDocuments(res.data.documents || []);
          if (res.data.document_id) {
            setSelectedDocId(String(res.data.document_id));
          } else if (res.data.document_ids?.length) {
            setSelectedDocId(String(res.data.document_ids[0]));
          } else {
            setSelectedDocId('');
          }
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
    }
  };

  const fetchDocuments = async () => {
    try {
      const res = await documentsApi.list();
      setDocuments(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const handleNewConversation = async () => {
    try {
      const res = await chatApi.createConversation({
        title: 'New Study Session',
        subject: selectedSubject,
        class_grade: selectedClass,
        education_level: selectedEducationLevel,
        university: selectedUniversity,
        scheme: selectedScheme,
        branch: selectedBranch,
        academic_year: selectedAcademicYear,
        semester: selectedSemester,
        response_style: selectedStyle,
        document_id: selectedDocId ? Number(selectedDocId) : null,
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
          setSelectedDocId('');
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
      subject: selectedSubject || 'General',
      class_grade: selectedClass,
      education_level: selectedEducationLevel,
      university: selectedUniversity,
      scheme: selectedScheme,
      branch: selectedBranch,
      academic_year: selectedAcademicYear,
      semester: selectedSemester,
      response_style: selectedStyle,
    });
    const conversationId = res.data.id;
    setConversations((current) => [res.data, ...current]);
    setCurrentConvId(conversationId);
    setSearchParams({ conv: conversationId });
    return conversationId;
  };

  const updateAttachedDocuments = async (conversationId, nextDocuments) => {
    const res = await chatApi.updateConversationDocuments(
      conversationId,
      nextDocuments.map((document) => document.id),
      {
        subject: selectedSubject,
        class_grade: selectedClass,
        response_style: selectedStyle,
        education_level: selectedEducationLevel,
        university: selectedUniversity,
        scheme: selectedScheme,
        branch: selectedBranch,
        academic_year: selectedAcademicYear,
        semester: selectedSemester,
      },
    );
    setAttachedDocuments(res.data.documents || []);
    setConversations((current) => current.map((conversation) => (
      conversation.id === conversationId
        ? { ...conversation, documents: res.data.documents, document_ids: res.data.document_ids }
        : conversation
    )));
  };

  const persistConversationContext = async (updates) => {
    if (!currentConvId) return;
    const scope = {
      subject: selectedSubject,
      class_grade: selectedClass,
      response_style: selectedStyle,
      education_level: selectedEducationLevel,
      university: selectedUniversity,
      scheme: selectedScheme,
      branch: selectedBranch,
      academic_year: selectedAcademicYear,
      semester: selectedSemester,
      ...updates,
    };
    try {
      await chatApi.updateConversationContext(currentConvId, scope);
    } catch (error) {
      console.error('Failed to save chat curriculum settings:', error);
      setChatError(error.response?.data?.detail || 'Could not save this chat session settings.');
    }
  };

  const handleUploadFiles = async (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    if (!files.length) return;

    setUploadingFiles(true);
    setUploadError('');
    try {
      const conversationId = await ensureConversation();
      let nextDocuments = [...attachedDocuments];
      for (const file of files) {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('subject', selectedSubject || 'General');
        formData.append('class_grade', isEngineering ? selectedAcademicYear : selectedClass);
        formData.append('education_level', selectedEducationLevel);
        if (isEngineering) {
          formData.append('university', selectedUniversity);
          formData.append('scheme', selectedScheme);
          formData.append('branch', selectedBranch);
          formData.append('academic_year', selectedAcademicYear);
          formData.append('semester', selectedSemester);
        }

        const response = await documentsApi.upload(formData);
        const uploaded = response.data;
        const attachment = {
          id: uploaded.id,
          filename: uploaded.filename,
          processing_status: uploaded.processing_status,
          chunk_count: uploaded.chunk_count,
        };
        nextDocuments = [...nextDocuments.filter((document) => document.id !== attachment.id), attachment];
        setDocuments((current) => [uploaded, ...current.filter((document) => document.id !== uploaded.id)]);
        setAttachedDocuments(nextDocuments);
        setSelectedDocId(String(uploaded.id));
        await updateAttachedDocuments(conversationId, nextDocuments);
      }
    } catch (error) {
      console.error('Study material upload failed:', error);
      setUploadError(error.response?.data?.detail || error.message || 'Upload failed. Please try again.');
      await fetchDocuments();
    } finally {
      setUploadingFiles(false);
    }
  };

  const handleRemoveAttachment = async (documentId) => {
    const nextDocuments = attachedDocuments.filter((document) => document.id !== documentId);
    try {
      if (currentConvId) await updateAttachedDocuments(currentConvId, nextDocuments);
      else setAttachedDocuments(nextDocuments);
      if (String(documentId) === selectedDocId) setSelectedDocId('');
    } catch (error) {
      console.error('Failed to remove chat attachment:', error);
      setUploadError(error.response?.data?.detail || 'Could not remove this attachment from the chat.');
    }
  };

  const handleSendMessage = async (textToSend) => {
    const text = textToSend || inputMessage;
    if (!text || !text.trim() || loading) return;

    setInputMessage('');
    setChatError('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    const tempUserMsg = {
      id: Date.now(),
      sender: 'user',
      content: text,
      response_style: selectedStyle,
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, tempUserMsg]);
    setLoading(true);

    // Use SSE Streaming for instant real-time typing effect
    try {
      const response = await fetch('/api/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          conversation_id: currentConvId,
          document_id: selectedDocId ? Number(selectedDocId) : null,
          document_ids: [...new Set([...attachedDocuments.map((document) => document.id), ...(selectedDocId ? [Number(selectedDocId)] : [])])],
          subject: selectedSubject,
          class_grade: selectedClass,
          education_level: selectedEducationLevel,
          university: selectedUniversity,
          scheme: selectedScheme,
          branch: selectedBranch,
          academic_year: selectedAcademicYear,
          semester: selectedSemester,
          response_style: selectedStyle,
        }),
      });

      if (!response.ok) {
        throw new Error('Streaming failed');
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
              }
            } catch (e) {
              console.error('Error parsing SSE line:', e);
            }
          }
        }
      }
    } catch (err) {
      console.error('Streaming error, falling back to non-streaming API:', err);
      // Fallback
      try {
        const res = await chatApi.sendMessage({
          message: text,
          conversation_id: currentConvId,
          document_id: selectedDocId ? Number(selectedDocId) : null,
          document_ids: [...new Set([...attachedDocuments.map((document) => document.id), ...(selectedDocId ? [Number(selectedDocId)] : [])])],
          subject: selectedSubject,
          class_grade: selectedClass,
          education_level: selectedEducationLevel,
          university: selectedUniversity,
          scheme: selectedScheme,
          branch: selectedBranch,
          academic_year: selectedAcademicYear,
          semester: selectedSemester,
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
        setChatError(fallbackErr.response?.data?.detail || fallbackErr.message || 'The AI response failed. Check Ollama and try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = (content, msgId) => {
    navigator.clipboard.writeText(content);
    setCopiedMsgId(msgId);
    setTimeout(() => setCopiedMsgId(null), 2000);
  };

  return (
    <div className="flex h-[calc(100vh-5.5rem)] bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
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
                <p className="text-[10px] text-slate-400 mt-0.5">
                  {c.subject} • {c.class_grade}
                </p>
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
      <div className="flex-1 flex flex-col min-w-0 bg-white">
        {/* Top Controls Bar */}
        <div className="px-4 py-2.5 border-b border-slate-200/80 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            {/* Class Selector */}
            <select
              value={selectedClass}
              onChange={(e) => {
                const nextClass = e.target.value;
                setSelectedClass(nextClass);
                if (isEngineering) {
                  setSelectedAcademicYear(nextClass);
                  setSelectedSemester('');
                  setSelectedDocId('');
                  persistConversationContext({
                    class_grade: nextClass,
                    academic_year: nextClass,
                    semester: '',
                  });
                } else {
                  setSelectedDocId('');
                  persistConversationContext({ class_grade: nextClass });
                }
              }}
              className="bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700 shadow-xs focus:ring-1 focus:ring-brand-500"
            >
              {(isEngineering ? ENGINEERING_YEARS : SCHOOL_CLASSES).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>

            {isEngineering && (
              <>
                <select
                  value={selectedSemester}
                  onChange={(e) => {
                    setSelectedSemester(e.target.value);
                    setSelectedDocId('');
                    persistConversationContext({ semester: e.target.value });
                  }}
                  className="bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700 shadow-xs focus:ring-1 focus:ring-brand-500"
                >
                  <option value="">Select semester</option>
                  {({ 'First Year': ['1', '2'], 'Second Year': ['3', '4'], 'Third Year': ['5', '6'], 'Fourth Year': ['7', '8'] }[selectedAcademicYear] || []).map((semester) => (
                    <option key={semester} value={semester}>Semester {semester}</option>
                  ))}
                </select>
                <span className="text-[11px] text-indigo-800 bg-indigo-50 border border-indigo-100 rounded-lg px-2.5 py-1.5">
                  VTU · {selectedScheme || 'Scheme unset'} · {selectedBranch}
                </span>
              </>
            )}

            {/* Subject Selector */}
            <select
              value={selectedSubject}
              onChange={(e) => {
                setSelectedSubject(e.target.value);
                setSelectedDocId('');
                persistConversationContext({ subject: e.target.value });
              }}
              disabled={isEngineering && availableSubjects.length === 0}
              className="bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700 shadow-xs focus:ring-1 focus:ring-brand-500"
            >
              {availableSubjects.length === 0 && <option value="">Upload / configure verified subject</option>}
              {availableSubjects.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>

            {/* Study Material Selector */}
            <select
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700 shadow-xs focus:ring-1 focus:ring-brand-500 max-w-[180px] truncate"
            >
              <option value="">{isEngineering ? 'Select VTU material for syllabus grounding' : 'No specific study material'}</option>
              {scopedDocuments.filter((document) => document.subject === selectedSubject).map((d) => (
                <option key={d.id} value={d.id}>
                  📄 {d.filename}
                </option>
              ))}
            </select>
          </div>
          {isEngineering && scopedDocuments.length === 0 && (
            <p className="w-full text-[11px] text-amber-700">No uploaded materials match this VTU scheme, branch, year, and semester. VTU-specific syllabus facts will be marked unavailable.</p>
          )}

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
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-brand-600 to-purpleBrand-600 text-white flex items-center justify-center shadow-lg shadow-brand-500/25 mb-4">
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
                    Suggested Questions for {selectedSubject}:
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
                      : 'bg-gradient-to-tr from-brand-600 to-purpleBrand-600'
                  }`}
                >
                  {msg.sender === 'user' ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                </div>

                {/* Bubble */}
                <div
                  className={`rounded-2xl p-4 shadow-xs text-sm ${
                    msg.sender === 'user'
                      ? 'bg-brand-600 text-white rounded-tr-xs'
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
              <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-brand-600 to-purpleBrand-600 flex items-center justify-center text-white shrink-0 shadow-xs">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-white border border-slate-200/80 rounded-2xl rounded-tl-xs p-4 shadow-xs flex items-center gap-2">
                <span className="text-xs text-slate-500 font-medium">ExamMate AI is thinking</span>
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
        <div className="p-3 sm:p-4 border-t border-slate-200/80 bg-white">
          {attachedDocuments.length > 0 && (
            <div className="mb-3 flex flex-wrap gap-2">
              {attachedDocuments.map((document) => (
                <div key={document.id} className="flex items-center gap-2 max-w-full rounded-xl border border-brand-100 bg-brand-50/70 px-3 py-2">
                  <FileCheck2 className="w-4 h-4 shrink-0 text-brand-600" />
                  <span className="max-w-[200px] truncate text-[11px] font-medium text-slate-700">{document.filename}</span>
                  <span className="text-[10px] text-slate-500">
                    {document.processing_status === 'needs_review' ? 'Text unavailable' : 'Indexed'}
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
          {mismatchedAttachments.length > 0 && (
            <p role="status" className="mb-2 text-xs text-amber-700">
              Remove attachments that do not match the selected class, subject, and curriculum before sending.
            </p>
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
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            multiple
            onChange={handleUploadFiles}
            className="hidden"
          />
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
              placeholder={`Ask a question in ${selectedSubject} (e.g., "Explain photosynthesis for 5 marks")...`}
              className="w-full px-4 py-3 text-sm text-slate-800 placeholder-slate-400 bg-transparent resize-none focus:outline-none max-h-32"
            />
            <div className="px-3 pb-2.5 flex items-center justify-between text-xs text-slate-400">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={uploadingFiles || loading}
                  title="Attach PDF study material"
                  aria-label="Attach PDF study material"
                  className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-slate-500 hover:bg-brand-50 hover:text-brand-700 disabled:opacity-40"
                >
                  {uploadingFiles ? <LoaderCircle className="w-4 h-4 animate-spin" /> : <Paperclip className="w-4 h-4" />}
                  <span className="hidden sm:inline">{uploadingFiles ? 'Uploading...' : 'Attach PDF'}</span>
                </button>
                <span className="text-[11px] bg-slate-100 px-2 py-0.5 rounded text-slate-500">
                  {selectedStyle.toUpperCase()}
                </span>
                {(selectedDocId || attachedDocuments.length > 0) && (
                  <span className="text-[11px] bg-blue-50 text-brand-700 px-2 py-0.5 rounded">
                    RAG Active
                  </span>
                )}
              </div>
              <button
                onClick={() => handleSendMessage()}
                disabled={!inputMessage.trim() || loading || uploadingFiles || mismatchedAttachments.length > 0}
                className="p-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-40 disabled:cursor-not-allowed text-white shadow-xs transition-colors"
              >
                <Send className="w-4 h-4" />
              </button>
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
