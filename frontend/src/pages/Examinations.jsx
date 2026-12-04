import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlarmClock,
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookmarkCheck,
  CheckCircle2,
  Clock3,
  FileText,
  History,
  LoaderCircle,
  RotateCcw,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import { documentsApi, examinationApi } from '../api/client';

const QUESTION_TYPES = [
  { value: 'mcq', label: 'Multiple choice' },
  { value: 'short_answer', label: 'Short answer' },
  { value: 'long_answer', label: 'Long answer / written' },
];
const QUESTION_MODES = [
  { value: 'mcq', label: 'Multiple choice', types: ['mcq'] },
  { value: 'short_answer', label: 'Short answer', types: ['short_answer'] },
  { value: 'mixed', label: 'Mixed (both)', types: ['mcq', 'short_answer'] },
];
const SOURCE_MODES = [
  { value: 'ai_only', label: 'Generate with AI' },
  { value: 'paper_only', label: 'Use paper questions only' },
  { value: 'similar', label: 'Generate similar questions' },
  { value: 'mix', label: 'Mix paper and AI questions' },
];
const ACTIVE_ATTEMPT_KEY = 'exammate-active-examination-attempt';

function formatTime(seconds) {
  const safeSeconds = Math.max(0, seconds);
  const hours = Math.floor(safeSeconds / 3600);
  const minutes = Math.floor((safeSeconds % 3600) / 60);
  const remainder = safeSeconds % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
    : `${minutes}:${String(remainder).padStart(2, '0')}`;
}

function parseServerDate(value) {
  if (!value) return null;
  const normalized = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`;
  return new Date(normalized);
}

function errorMessage(error, fallback) {
  return error.response?.data?.detail || error.message || fallback;
}

function attemptDraftKey(attemptId) {
  return `${ACTIVE_ATTEMPT_KEY}-${attemptId}`;
}

function getQuestionKind(question) {
  if (Array.isArray(question.options) && question.options.length > 0) {
    return question.options.length === 4 ? 'mcq' : 'invalid_mcq';
  }
  return question.question_type === 'mcq' ? 'invalid_mcq' : 'written';
}

function readAttemptDraft(attemptId) {
  try {
    const raw = window.localStorage.getItem(attemptDraftKey(attemptId));
    if (!raw) return null;
    const draft = JSON.parse(raw);
    return draft && typeof draft === 'object' ? draft : null;
  } catch {
    window.localStorage.removeItem(attemptDraftKey(attemptId));
    return null;
  }
}

export default function Examinations({ studentInfo }) {
  const [view, setView] = useState('setup');
  const [documents, setDocuments] = useState([]);
  const [examinations, setExaminations] = useState([]);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState([]);
  const [sourceFiles, setSourceFiles] = useState([]);
  const [sourceFileStatus, setSourceFileStatus] = useState('');
  const [sourcePreview, setSourcePreview] = useState(null);
  const [previewingSources, setPreviewingSources] = useState(false);
  const [creating, setCreating] = useState(false);
  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [reevaluating, setReevaluating] = useState(false);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [createdExam, setCreatedExam] = useState(null);

  const [title, setTitle] = useState('');
  const [subject, setSubject] = useState(studentInfo?.favorite_subject || '');
  const [topic, setTopic] = useState('');
  const [questionCount, setQuestionCount] = useState(10);
  const [durationMinutes, setDurationMinutes] = useState(30);
  const [questionTypes, setQuestionTypes] = useState(['mcq']);
  const [difficulty, setDifficulty] = useState('Mixed');
  const [marksPerQuestion, setMarksPerQuestion] = useState('');
  const [negativeMarking, setNegativeMarking] = useState(0);
  const [sourceMode, setSourceMode] = useState('ai_only');
  const [practiceMode, setPracticeMode] = useState(false);

  const [activeAttempt, setActiveAttempt] = useState(null);
  const [resultAttempt, setResultAttempt] = useState(null);
  const [answers, setAnswers] = useState({});
  const [visitedIds, setVisitedIds] = useState([]);
  const [reviewIds, setReviewIds] = useState([]);
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [autosaveState, setAutosaveState] = useState('saved');
  const [lastSavedAt, setLastSavedAt] = useState(null);
  const [saving, setSaving] = useState(false);
  const [activeQuestionError, setActiveQuestionError] = useState('');
  const progressRef = useRef({ answers: {}, visitedIds: [], reviewIds: [] });
  const saveInFlightRef = useRef(false);
  const autoSubmitRef = useRef(false);
  const submitInFlightRef = useRef(false);
  const handleSubmitRef = useRef(null);
  const fileInputRef = useRef(null);

  const currentQuestion = activeAttempt?.questions?.[currentQuestionIndex];
  const extractedQuestions = useMemo(
    () => (sourcePreview?.sources || []).flatMap((source) => source.questions || []),
    [sourcePreview],
  );
  const sourceLabels = useMemo(
    () => (sourcePreview?.sources || []).map((source) => source.source_label),
    [sourcePreview],
  );

  useEffect(() => {
    if (!subject && studentInfo?.favorite_subject) setSubject(studentInfo.favorite_subject);
  }, [studentInfo?.favorite_subject, subject]);

  const refreshLibrary = useCallback(async () => {
    const [docsResult, examsResult] = await Promise.all([
      documentsApi.list(),
      examinationApi.list(),
    ]);
    setDocuments(docsResult.data);
    setExaminations(examsResult.data);
  }, []);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const response = await examinationApi.getHistory();
      setHistory(response.data);
    } catch (requestError) {
      setError(errorMessage(requestError, 'Could not load examination history.'));
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  const applyAttempt = useCallback((attempt) => {
    setActiveAttempt(attempt.status === 'active' ? attempt : null);
    const draft = attempt.status === 'active' ? readAttemptDraft(attempt.attempt_id) : null;
    const serverAnswers = Object.fromEntries((attempt.answers || []).map((answer) => [answer.question_id, answer.answer || '']));
    const draftAnswers = draft?.answers && typeof draft.answers === 'object' && !Array.isArray(draft.answers)
      ? draft.answers
      : {};
    setAnswers({ ...serverAnswers, ...draftAnswers });
    const visited = [...new Set([
      ...(attempt.answers || []).filter((answer) => answer.visited).map((answer) => answer.question_id),
      ...(Array.isArray(draft?.visitedIds) ? draft.visitedIds.filter(Number.isInteger) : []),
    ])];
    if (attempt.status === 'active' && attempt.questions?.[0]?.id && !visited.includes(attempt.questions[0].id)) {
      visited.push(attempt.questions[0].id);
    }
    setVisitedIds(visited);
    setReviewIds(Array.isArray(draft?.reviewIds)
      ? draft.reviewIds.filter(Number.isInteger)
      : (attempt.answers || []).filter((answer) => answer.marked_for_review).map((answer) => answer.question_id));
    setCurrentQuestionIndex(0);
    setSecondsLeft(attempt.remaining_seconds || 0);
    setError('');
    setSuccessMessage('');
    if (attempt.status === 'submitted') {
      setResultAttempt(attempt);
      setView('result');
      window.localStorage.removeItem(ACTIVE_ATTEMPT_KEY);
    } else {
      setResultAttempt(null);
      setView('active');
      window.localStorage.setItem(ACTIVE_ATTEMPT_KEY, String(attempt.attempt_id));
      setActiveQuestionError('');
    }
  }, []);

  useEffect(() => {
    refreshLibrary().catch((loadError) => {
      setError(errorMessage(loadError, 'Could not load examination data.'));
    });

    const storedAttemptId = window.localStorage.getItem(ACTIVE_ATTEMPT_KEY);
    if (storedAttemptId) {
      examinationApi.getAttempt(storedAttemptId)
        .then((response) => applyAttempt(response.data))
        .catch((loadError) => {
          if (loadError.response?.status === 404) {
            window.localStorage.removeItem(ACTIVE_ATTEMPT_KEY);
          }
          setError(errorMessage(loadError, 'Could not recover the saved examination.'));
        });
    }
  }, [applyAttempt, refreshLibrary]);

  useEffect(() => {
    progressRef.current = { answers, visitedIds, reviewIds };
  }, [answers, visitedIds, reviewIds]);

  useEffect(() => {
    if (view !== 'active' || !activeAttempt) return;
    try {
      window.localStorage.setItem(
        attemptDraftKey(activeAttempt.attempt_id),
        JSON.stringify({ ...progressRef.current, saved_at: Date.now() }),
      );
    } catch {
      setActiveQuestionError('Could not save an offline draft in this browser.');
    }
  }, [activeAttempt, answers, reviewIds, view, visitedIds]);

  const saveProgress = useCallback(async (attemptId) => {
    if (!attemptId || saveInFlightRef.current) return;
    saveInFlightRef.current = true;
    setSaving(true);
    setAutosaveState('saving');
    const snapshot = progressRef.current;
    const payload = {
      answers: Object.entries(snapshot.answers).map(([questionId, answer]) => ({
        question_id: Number(questionId),
        answer,
      })),
      visited_question_ids: snapshot.visitedIds,
      review_question_ids: snapshot.reviewIds,
    };
    try {
      await examinationApi.saveProgress(attemptId, payload);
      setAutosaveState('saved');
      setLastSavedAt(new Date());
    } catch (saveError) {
      setAutosaveState('error');
      setActiveQuestionError(errorMessage(saveError, 'Progress could not be saved. Check your connection.'));
    } finally {
      saveInFlightRef.current = false;
      setSaving(false);
    }
  }, []);

  useEffect(() => {
    if (view !== 'active' || !activeAttempt) return undefined;
    const saveTimer = window.setTimeout(
      () => saveProgress(activeAttempt.attempt_id),
      1200,
    );
    return () => window.clearTimeout(saveTimer);
  }, [activeAttempt, answers, reviewIds, saveProgress, view, visitedIds]);

  useEffect(() => {
    if (view !== 'active' || !activeAttempt) return undefined;
    const saveInterval = window.setInterval(
      () => saveProgress(activeAttempt.attempt_id),
      5000,
    );
    return () => window.clearInterval(saveInterval);
  }, [activeAttempt, saveProgress, view]);

  useEffect(() => {
    if (view !== 'active' || !activeAttempt) return undefined;
    const timerId = window.setInterval(() => {
      const remaining = Math.max(
        0,
        Math.ceil((parseServerDate(activeAttempt.deadline_at).getTime() - Date.now()) / 1000),
      );
      setSecondsLeft(remaining);
      if (remaining === 0 && !autoSubmitRef.current) {
        autoSubmitRef.current = true;
        handleSubmitRef.current?.(true);
      }
    }, 1000);
    return () => window.clearInterval(timerId);
  }, [activeAttempt, view]);

  const previewSources = async () => {
    if (!sourceFiles.length && !selectedDocumentIds.length) {
      setError('Choose a question-paper file or an uploaded study document to preview.');
      return;
    }
    setPreviewingSources(true);
    setError('');
    setSourcePreview(null);
    setSourceFileStatus('Processing selected sources…');
    try {
      const formData = new FormData();
      sourceFiles.forEach((file) => formData.append('files', file));
      selectedDocumentIds.forEach((documentId) => formData.append('document_ids', documentId));
      const response = await examinationApi.previewSources(formData);
      setSourcePreview(response.data);
      if (!response.data.question_count) {
        setError(response.data.message || 'No readable questions were extracted.');
        setSourceFileStatus('Processing complete: no questions identified');
      } else {
        setSuccessMessage(`Found ${response.data.question_count} readable question(s) across the selected sources.`);
        setSourceFileStatus(`Processing complete: ${response.data.question_count} question(s) extracted`);
      }
    } catch (previewError) {
      setError(errorMessage(previewError, 'Could not read the selected question-paper source.'));
      setSourceFileStatus('Processing failed');
    } finally {
      setPreviewingSources(false);
    }
  };

  const toggleQuestionType = (type) => {
    setQuestionTypes((current) => current.includes(type)
      ? current.filter((value) => value !== type)
      : [...current, type]);
  };

  const selectQuestionMode = (mode) => {
    const additionalTypes = questionTypes.filter((type) => type === 'long_answer');
    setQuestionTypes([...mode.types, ...additionalTypes]);
  };

  const toggleSourceDocument = (documentId) => {
    setSelectedDocumentIds((current) => current.includes(documentId)
      ? current.filter((id) => id !== documentId)
      : [...current, documentId]);
    setSourcePreview(null);
    setSuccessMessage('');
  };

  const removeSourceFile = (fileIndex) => {
    setSourceFiles((current) => current.filter((_, index) => index !== fileIndex));
    setSourceFileStatus('');
    setSourcePreview(null);
    setSuccessMessage('');
  };

  const addSourceFiles = (fileList) => {
    const allowedExtensions = /\.(pdf|jpg|jpeg|png)$/i;
    const maxBytes = 25 * 1024 * 1024;
    const accepted = [];
    const rejected = [];
    Array.from(fileList || []).forEach((file) => {
      if (!allowedExtensions.test(file.name)) {
        rejected.push(`${file.name}: unsupported file type`);
      } else if (file.size > maxBytes) {
        rejected.push(`${file.name}: exceeds the 25MB limit`);
      } else {
        accepted.push(file);
      }
    });
    setSourceFiles((current) => {
      const existing = new Set(current.map((file) => `${file.name}:${file.size}:${file.lastModified}`));
      return [
        ...current,
        ...accepted.filter((file) => !existing.has(`${file.name}:${file.size}:${file.lastModified}`)),
      ];
    });
    setSourcePreview(null);
    setSuccessMessage('');
    setSourceFileStatus(rejected.length
      ? `${rejected.join('; ')}`
      : accepted.length
        ? `${accepted.length} file(s) ready to process`
        : 'No new files selected');
    if (rejected.length) setError(rejected.join('; '));
  };

  const createExam = async (event) => {
    event.preventDefault();
    setError('');
    setSuccessMessage('');
    if (!questionTypes.length) {
      setError('Select at least one question type.');
      return;
    }
    if (sourceMode !== 'ai_only' && !extractedQuestions.length) {
      setError('Preview a question paper or study document before creating this source-based exam.');
      return;
    }
    if (sourceMode === 'paper_only' && extractedQuestions.length < Number(questionCount)) {
      setError(`Only ${extractedQuestions.length} questions were extracted. Reduce the question count or choose a mode that generates additional questions.`);
      return;
    }
    setCreating(true);
    try {
      const response = await examinationApi.create({
        title: title.trim() || `${subject.trim()} Mock Examination`,
        subject: subject.trim(),
        topic: topic.trim(),
        question_count: Number(questionCount),
        duration_minutes: Number(durationMinutes),
        question_types: questionTypes,
        difficulty,
        marks_per_question: marksPerQuestion === '' ? null : Number(marksPerQuestion),
        negative_marking: questionTypes.includes('mcq') ? Number(negativeMarking) : 0,
        source_mode: sourceMode,
        source_document_ids: selectedDocumentIds,
        source_labels: sourceLabels,
        source_questions: sourceMode === 'ai_only' ? [] : extractedQuestions,
        practice_mode: practiceMode,
      });
      setCreatedExam(response.data);
      setView('summary');
      refreshLibrary().catch((refreshError) => {
        setError(errorMessage(refreshError, 'Exam created, but the examination list could not be refreshed.'));
      });
    } catch (createError) {
      setError(errorMessage(createError, 'Could not create the examination.'));
    } finally {
      setCreating(false);
    }
  };

  const startExam = async (examinationId) => {
    setStarting(true);
    setError('');
    try {
      const response = await examinationApi.start(examinationId);
      autoSubmitRef.current = false;
      applyAttempt(response.data);
    } catch (startError) {
      setError(errorMessage(startError, 'Could not start the examination.'));
    } finally {
      setStarting(false);
    }
  };

  const updateAnswer = (questionId, value) => {
    setAnswers((current) => ({ ...current, [questionId]: value }));
    setVisitedIds((current) => current.includes(questionId) ? current : [...current, questionId]);
    setActiveQuestionError('');
  };

  const selectQuestion = (index) => {
    const questionId = activeAttempt.questions[index]?.id;
    if (questionId) setVisitedIds((current) => current.includes(questionId) ? current : [...current, questionId]);
    setCurrentQuestionIndex(index);
    setActiveQuestionError('');
  };

  const toggleReview = () => {
    if (!currentQuestion) return;
    setReviewIds((current) => current.includes(currentQuestion.id)
      ? current.filter((id) => id !== currentQuestion.id)
      : [...current, currentQuestion.id]);
  };

  const handleSubmit = async (automatic = false) => {
    if (!activeAttempt || submitInFlightRef.current) return;
    if (!automatic && !window.confirm('Submit this examination? You will not be able to change your answers afterward.')) {
      return;
    }
    submitInFlightRef.current = true;
    setSubmitting(true);
    setActiveQuestionError('');
    const snapshot = progressRef.current;
    try {
      const response = await examinationApi.submit(activeAttempt.attempt_id, {
        answers: Object.entries(snapshot.answers).map(([questionId, answer]) => ({
          question_id: Number(questionId),
          answer,
        })),
        visited_question_ids: snapshot.visitedIds,
        review_question_ids: snapshot.reviewIds,
      });
      setActiveAttempt(null);
      setResultAttempt(response.data);
      setView('result');
      window.localStorage.removeItem(ACTIVE_ATTEMPT_KEY);
      window.localStorage.removeItem(attemptDraftKey(activeAttempt.attempt_id));
      refreshHistory().catch(() => {});
      refreshLibrary().catch(() => {});
    } catch (submitError) {
      setActiveQuestionError(errorMessage(submitError, 'Could not submit the examination.'));
      try {
        const latest = await examinationApi.getAttempt(activeAttempt.attempt_id);
        if (latest.data.status === 'submitted') {
          setActiveAttempt(null);
          setResultAttempt(latest.data);
          setView('result');
          window.localStorage.removeItem(ACTIVE_ATTEMPT_KEY);
          window.localStorage.removeItem(attemptDraftKey(activeAttempt.attempt_id));
        }
      } catch (recoveryError) {
        autoSubmitRef.current = false;
        setActiveQuestionError(errorMessage(recoveryError, 'Submission status could not be confirmed.'));
      }
    } finally {
      submitInFlightRef.current = false;
      setSubmitting(false);
    }
  };
  handleSubmitRef.current = handleSubmit;

  const openHistory = async () => {
    setView('history');
    await refreshHistory();
  };

  const openResult = async (attemptId) => {
    setError('');
    setStarting(true);
    try {
      const response = await examinationApi.getAttempt(attemptId);
      setResultAttempt(response.data);
      setView(response.data.status === 'active' ? 'active' : 'result');
      if (response.data.status === 'active') applyAttempt(response.data);
    } catch (loadError) {
      setError(errorMessage(loadError, 'Could not load that examination result.'));
    } finally {
      setStarting(false);
    }
  };

  const retryExam = async (attemptId) => {
    setStarting(true);
    setError('');
    try {
      const response = await examinationApi.retry(attemptId);
      autoSubmitRef.current = false;
      applyAttempt(response.data);
    } catch (retryError) {
      setError(errorMessage(retryError, 'Could not start another attempt.'));
    } finally {
      setStarting(false);
    }
  };

  const retryEvaluation = async () => {
    if (!resultAttempt?.attempt_id) return;
    setReevaluating(true);
    setError('');
    try {
      const response = await examinationApi.reevaluate(resultAttempt.attempt_id);
      setResultAttempt(response.data);
    } catch (evaluationError) {
      setError(errorMessage(evaluationError, 'Could not retry the written-answer evaluation.'));
    } finally {
      setReevaluating(false);
    }
  };

  const cancelCreatedExam = () => {
    setCreatedExam(null);
    setSourcePreview(null);
    setSourceFiles([]);
    setView('setup');
  };

  const formatDate = (date) => (date ? parseServerDate(date).toLocaleString() : '—');
  const activeQuestionAnswered = currentQuestion
    ? Boolean((answers[currentQuestion.id] || '').trim())
    : false;
  const activeRemaining = activeAttempt?.questions?.length || 0;
  const answeredCount = activeAttempt?.questions?.filter((question) => (answers[question.id] || '').trim()).length || 0;
  const currentQuestionKind = currentQuestion ? getQuestionKind(currentQuestion) : null;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">Examinations & Mock Tests</h2>
          <p className="mt-1 text-xs text-slate-500">
            Set up timed exams, work through saved questions, and review your performance separately from quizzes.
          </p>
        </div>
        {view !== 'active' && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => { setView('setup'); setError(''); }}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${view !== 'history' ? 'bg-[#171717] text-white' : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}`}
            >
              Exam setup
            </button>
            <button
              type="button"
              onClick={openHistory}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${view === 'history' ? 'bg-[#171717] text-white' : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}`}
            >
              <History className="h-3.5 w-3.5" />
              History
            </button>
          </div>
        )}
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-3 text-xs text-rose-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
          <button type="button" onClick={() => setError('')} className="ml-auto shrink-0 rounded p-0.5 hover:bg-rose-100" aria-label="Dismiss error">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
      {successMessage && view === 'setup' && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800">
          {successMessage}
        </div>
      )}

      {view === 'setup' && (
        <>
          <form onSubmit={createExam} className="premium-panel space-y-5 rounded-2xl p-4 sm:p-6">
            <div className="flex items-start gap-3">
              <div className="premium-icon flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-50 text-[#B93832]">
                <AlarmClock className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-slate-900">Configure a new examination</h3>
                <p className="mt-1 text-xs text-slate-500">The timer begins only after you review the generated exam and start it.</p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <label className="text-xs font-semibold text-slate-700">
                Exam title
                <input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={200} placeholder={`${subject || 'Subject'} Mock Examination`} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Subject
                <input required value={subject} onChange={(event) => setSubject(event.target.value)} maxLength={100} placeholder="e.g. Mathematics" className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Topic or units (optional)
                <input value={topic} onChange={(event) => setTopic(event.target.value)} maxLength={500} placeholder="e.g. Unit 2, Thermodynamics" className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Number of questions (1–60)
                <input required type="number" min="1" max="60" value={questionCount} onChange={(event) => setQuestionCount(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Duration (minutes)
                <input required type="number" min="1" max="240" value={durationMinutes} onChange={(event) => setDurationMinutes(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Difficulty
                <select value={difficulty} onChange={(event) => setDifficulty(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800">
                  {['Easy', 'Medium', 'Hard', 'Mixed'].map((level) => <option key={level}>{level}</option>)}
                </select>
              </label>
            </div>

            <fieldset>
              <legend className="text-xs font-semibold text-slate-700">Question types</legend>
              <div className="mt-2 flex flex-wrap gap-2" role="radiogroup" aria-label="Question type mode">
                {QUESTION_MODES.map((mode) => {
                  const selectedTypes = questionTypes.filter((type) => type !== 'long_answer').sort();
                  const modeTypes = [...mode.types].sort();
                  const selected = selectedTypes.join(',') === modeTypes.join(',');
                  return (
                    <label key={mode.value} className={`inline-flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-xs ${selected ? 'border-[#B93832] bg-rose-50 text-[#8E2824]' : 'border-slate-200 bg-white text-slate-600'}`}>
                      <input type="radio" name="question-type-mode" checked={selected} onChange={() => selectQuestionMode(mode)} className="accent-[#B93832]" />
                      {mode.label}
                    </label>
                  );
                })}
              </div>
              <label className="mt-2 inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
                <input type="checkbox" checked={questionTypes.includes('long_answer')} onChange={() => toggleQuestionType('long_answer')} className="accent-[#B93832]" />
                Also include long-answer questions
              </label>
              <p className="mt-1 text-[11px] text-slate-500">Mixed exams split the requested questions as evenly as possible between MCQs and short answers.</p>
            </fieldset>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="text-xs font-semibold text-slate-700">
                Marks per question (optional)
                <input type="number" min="0.1" max="100" step="0.1" value={marksPerQuestion} onChange={(event) => setMarksPerQuestion(event.target.value)} placeholder="Use question/source marks" className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white" />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Negative marks for each incorrect MCQ
                <input type="number" min="0" max="100" step="0.25" value={negativeMarking} onChange={(event) => setNegativeMarking(event.target.value)} disabled={!questionTypes.includes('mcq')} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 font-normal text-slate-800 focus:bg-white disabled:opacity-50" />
              </label>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
              <label className="block text-xs font-semibold text-slate-700">
                Question source
                <select value={sourceMode} onChange={(event) => {
                  const nextMode = event.target.value;
                  setSourceMode(nextMode);
                  setSourcePreview(null);
                  setSuccessMessage('');
                  if (nextMode === 'ai_only') setSourceFiles([]);
                }} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs font-normal text-slate-800 sm:max-w-md">
                  {SOURCE_MODES.map((mode) => <option key={mode.value} value={mode.value}>{mode.label}</option>)}
                </select>
              </label>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                {sourceMode === 'ai_only'
                  ? 'Generate new questions for the selected subject; selected study documents can ground the questions.'
                  : sourceMode === 'paper_only'
                    ? 'Only questions extracted from the selected source are used. You may need to lower the requested count.'
                    : sourceMode === 'similar'
                      ? 'Generate new questions inspired by the uploaded material; extracted paper questions are not included.'
                      : 'Use readable source questions first, then generate new questions to reach your requested count.'}
              </p>

              <div className="mt-4">
                <p className="text-xs font-semibold text-slate-700">Study documents / question papers</p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {sourceMode === 'ai_only'
                    ? 'Selected stored documents can ground AI-generated questions.'
                    : 'Choose stored PDFs or upload PDF/image question papers. Uploads are analyzed in memory and not retained.'}
                </p>
                <div className="mt-2 max-h-40 divide-y divide-slate-200 overflow-y-auto rounded-lg border border-slate-200 bg-white">
                  {documents.map((document) => (
                    <label key={document.id} className="flex cursor-pointer items-center gap-2.5 px-3 py-2.5 text-xs hover:bg-slate-50">
                      <input type="checkbox" checked={selectedDocumentIds.includes(document.id)} onChange={() => toggleSourceDocument(document.id)} className="accent-[#B93832]" />
                      <FileText className="h-4 w-4 shrink-0 text-[#B93832]" />
                      <span className="min-w-0 flex-1 truncate font-medium text-slate-700">{document.filename}</span>
                      <span className="shrink-0 text-[10px] text-slate-400">
                        {document.processing_status === 'failed'
                          ? 'Processing failed'
                          : document.processing_status === 'processing' || document.processing_status === 'waiting'
                            ? 'Processing…'
                            : document.processing_status === 'needs_review'
                              ? 'Needs review'
                              : `${document.chunk_count || 0} text chunks`}
                      </span>
                    </label>
                  ))}
                  {!documents.length && <p className="px-3 py-4 text-center text-xs text-slate-400">No stored documents yet. Upload a source paper below.</p>}
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                    multiple
                    onChange={(event) => {
                      addSourceFiles(event.target.files);
                      event.target.value = '';
                    }}
                    className="hidden"
                  />
                  {sourceMode !== 'ai_only' && (
                    <button type="button" onClick={() => fileInputRef.current?.click()} className="inline-flex items-center gap-2 rounded-xl border border-[#B93832] bg-white px-3.5 py-2 text-xs font-semibold text-[#8E2824] hover:bg-rose-50">
                      <Upload className="h-4 w-4" />
                      Add PDF or image
                    </button>
                  )}
                  {sourceMode !== 'ai_only' && !!sourceFiles.length && (
                    <div className="flex min-w-0 flex-1 flex-wrap gap-1.5">
                      {sourceFiles.map((file, index) => (
                        <span key={`${file.name}-${index}`} className="inline-flex max-w-full items-center gap-1.5 rounded-lg bg-white px-2.5 py-1.5 text-[11px] text-slate-600 ring-1 ring-slate-200">
                          <span className="max-w-[200px] truncate">{file.name}</span>
                          <button type="button" onClick={() => removeSourceFile(index)} aria-label={`Remove ${file.name}`}><X className="h-3 w-3" /></button>
                        </span>
                      ))}
                    </div>
                  )}
                  {sourceMode !== 'ai_only' && (
                    <button type="button" onClick={previewSources} disabled={previewingSources} className="inline-flex items-center gap-2 rounded-xl bg-[#171717] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#303030] disabled:opacity-50">
                      {previewingSources ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                      {previewingSources ? 'Reading sources…' : 'Extract questions'}
                    </button>
                  )}
                </div>
                {sourceFileStatus && (
                  <p className="mt-2 text-[11px] text-slate-500">{sourceFileStatus}</p>
                )}
                {sourceMode !== 'ai_only' && sourcePreview && (
                  <div className="mt-3 rounded-xl border border-slate-200 bg-white p-3">
                    <p className="text-xs font-semibold text-slate-800">
                      {sourcePreview.question_count} question(s) extracted for review
                    </p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      {extractedQuestions.filter((question) => question.question_type === 'mcq').length} MCQ · {' '}
                      {extractedQuestions.filter((question) => question.question_type === 'short_answer').length} short · {' '}
                      {extractedQuestions.filter((question) => question.question_type === 'long_answer').length} long
                    </p>
                    <ul className="mt-2 max-h-40 space-y-2 overflow-y-auto text-[11px] text-slate-600">
                      {sourcePreview.sources.flatMap((source, sourceIndex) => source.questions.map((question, questionIndex) => (
                        <li key={`${sourceIndex}-${questionIndex}`} className="border-l-2 border-[#B93832]/50 pl-2.5">
                          <span className="font-semibold">{source.source_label} · {question.question_type.replace('_', ' ')}</span>
                          <p className="mt-0.5">{question.question_text}</p>
                        </li>
                      )))}
                    </ul>
                    {sourceMode === 'paper_only' && sourcePreview.question_count < Number(questionCount) && (
                      <p className="mt-2 text-[11px] font-medium text-amber-700">
                        The source has fewer questions than requested. Reduce the question count or choose a mode that generates additional questions.
                      </p>
                    )}
                  </div>
                )}
              </div>
            </div>

            <label className="flex items-start gap-2 text-xs text-slate-600">
              <input type="checkbox" checked={practiceMode} onChange={(event) => setPracticeMode(event.target.checked)} className="mt-0.5 accent-[#B93832]" />
              <span><strong className="text-slate-700">Practice mode:</strong> allow correct answers and explanations to appear while taking the exam.</span>
            </label>

            <div className="flex justify-end border-t border-slate-100 pt-4">
              <button type="submit" disabled={creating || previewingSources || !subject.trim() || Number(questionCount) < 1 || Number(questionCount) > 60 || Number(durationMinutes) < 1 || Number(durationMinutes) > 240} className="inline-flex items-center gap-2 rounded-xl bg-[#B93832] px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-[#982F2A] disabled:opacity-50">
                {creating ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {creating ? 'Preparing exam…' : 'Generate exam questions'}
              </button>
            </div>
          </form>

          {!!examinations.length && (
            <section className="premium-panel rounded-2xl p-4 sm:p-5">
              <div className="mb-3 flex items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Your examination sets</h3>
                  <p className="mt-1 text-[11px] text-slate-500">Start a saved exam or continue an active attempt.</p>
                </div>
                <button type="button" onClick={refreshLibrary} className="text-xs font-semibold text-[#8E2824] hover:underline">Refresh</button>
              </div>
              <div className="divide-y divide-slate-100">
                {examinations.map((exam) => (
                  <div key={exam.id} className="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-800">{exam.title}</p>
                      <p className="mt-1 text-[11px] text-slate-500">{exam.subject} · {exam.question_count} questions · {exam.duration_minutes} min · {exam.attempt_count} attempt(s)</p>
                    </div>
                    <button type="button" onClick={() => startExam(exam.id)} disabled={starting} className="shrink-0 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:border-[#B93832] hover:text-[#8E2824] disabled:opacity-50">
                      {exam.latest_attempt?.status === 'active' ? 'Resume exam' : 'Start / retry'}
                    </button>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}

      {view === 'summary' && createdExam && (
        <section className="premium-panel space-y-5 rounded-2xl p-5 sm:p-7">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700"><CheckCircle2 className="h-6 w-6" /></div>
            <div>
              <h3 className="text-base font-bold text-slate-900">Your examination is ready</h3>
              <p className="mt-1 text-xs text-slate-500">Review the configuration. The countdown will not start until you begin.</p>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <h4 className="text-sm font-bold text-slate-900">{createdExam.title}</h4>
            <p className="mt-1 text-xs text-slate-500">{createdExam.subject}{createdExam.topic ? ` · ${createdExam.topic}` : ''} · {createdExam.difficulty}</p>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Questions', createdExam.question_count],
                ['Time limit', `${createdExam.duration_minutes} min`],
                ['Question types', createdExam.question_types.map((type) => QUESTION_TYPES.find((item) => item.value === type)?.label).join(', ')],
                ['Total marks', createdExam.questions.reduce((total, question) => total + Number(question.marks || 0), 0)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-white p-3">
                  <p className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-1 text-xs font-semibold text-slate-800">{value}</p>
                </div>
              ))}
            </div>
            {createdExam.source_labels?.length > 0 && <p className="mt-3 text-[11px] text-slate-500">Sources: {createdExam.source_labels.join(', ')}</p>}
            <p className="mt-3 text-[11px] text-slate-500">Negative marking: {createdExam.negative_marking} per incorrect MCQ · {createdExam.practice_mode ? 'Practice mode on' : 'Answers hidden until submission'}</p>
          </div>
          {createdExam.question_count < createdExam.requested_question_count && (
            <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              This paper-only exam contains {createdExam.question_count} readable questions; no questions were invented to fill the requested count.
            </p>
          )}
          <div className="flex flex-col-reverse justify-between gap-3 sm:flex-row">
            <button type="button" onClick={cancelCreatedExam} className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">
              <ArrowLeft className="h-4 w-4" /> Back to setup
            </button>
            <button type="button" onClick={() => startExam(createdExam.id)} disabled={starting} className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#B93832] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#982F2A] disabled:opacity-50">
              {starting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Clock3 className="h-4 w-4" />}
              Start examination
            </button>
          </div>
        </section>
      )}

      {view === 'active' && activeAttempt && currentQuestion && (
        <section className="space-y-4">
          <div className="premium-panel rounded-2xl p-4 sm:p-5">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="text-[10px] font-bold uppercase tracking-wider text-[#8E2824]">{activeAttempt.exam.subject} · {activeAttempt.exam.difficulty}</p>
                <h3 className="mt-1 truncate text-base font-bold text-slate-900">{activeAttempt.exam.title}</h3>
                <p className="mt-1 text-[11px] text-slate-500">{answeredCount} of {activeRemaining} answered</p>
              </div>
              <div className={`flex shrink-0 items-center gap-2 rounded-xl border px-3.5 py-2.5 ${secondsLeft <= 300 ? 'border-rose-200 bg-rose-50 text-[#8E2824]' : 'border-slate-200 bg-white text-slate-800'}`} aria-live="polite">
                <Clock3 className="h-4 w-4" />
                <span className="font-mono text-lg font-bold tabular-nums">{formatTime(secondsLeft)}</span>
                {secondsLeft <= 300 && <span className="text-[10px] font-semibold">Time low</span>}
              </div>
            </div>
            <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full rounded-full bg-[#B93832] transition-all" style={{ width: `${(answeredCount / Math.max(activeRemaining, 1)) * 100}%` }} />
            </div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
              <span>{saving || autosaveState === 'saving' ? 'Saving progress…' : autosaveState === 'error' ? 'Autosave issue' : lastSavedAt ? `Saved ${lastSavedAt.toLocaleTimeString()}` : 'Progress autosaves automatically'}</span>
              <button type="button" onClick={() => saveProgress(activeAttempt.attempt_id)} className="font-semibold text-[#8E2824] hover:underline">Save now</button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_250px]">
            <div className="premium-panel min-h-[420px] rounded-2xl p-4 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <p className="text-xs font-bold text-slate-700">Question {currentQuestionIndex + 1} of {activeRemaining}</p>
                <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-[10px] font-semibold uppercase text-slate-600">{currentQuestionKind === 'invalid_mcq' ? 'incomplete mcq' : currentQuestionKind === 'mcq' ? 'mcq' : currentQuestion.question_type.replace('_', ' ')} · {currentQuestion.marks} mark(s)</span>
              </div>
              <h4 className="py-5 text-sm font-semibold leading-relaxed text-slate-900">{currentQuestion.question_text}</h4>
              {currentQuestionKind === 'mcq' ? (
                <div className="space-y-2.5" role="radiogroup" aria-label="Answer choices">
                  {(currentQuestion.options || []).map((option, index) => {
                    const selected = answers[currentQuestion.id] === option;
                    return (
                      <button key={`${currentQuestion.id}-${index}`} type="button" role="radio" aria-checked={selected} onClick={() => updateAnswer(currentQuestion.id, option)} className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left text-xs transition-colors ${selected ? 'border-[#B93832] bg-rose-50 text-[#70221F]' : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}`}>
                        <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${selected ? 'bg-[#B93832] text-white' : 'bg-slate-100 text-slate-600'}`}>{String.fromCharCode(65 + index)}</span>
                        <span className="pt-0.5">{option}</span>
                      </button>
                    );
                  })}
                </div>
              ) : currentQuestionKind === 'invalid_mcq' ? (
                <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  This MCQ is incomplete because it does not have exactly four options. It cannot be answered as a written question.
                </p>
              ) : (
                <textarea value={answers[currentQuestion.id] || ''} onChange={(event) => updateAnswer(currentQuestion.id, event.target.value)} rows={currentQuestion.question_type === 'long_answer' ? 9 : 5} maxLength={10000} placeholder="Type your answer here…" className="w-full resize-y rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs leading-relaxed text-slate-800 focus:bg-white" />
              )}
              {activeAttempt.exam.practice_mode && currentQuestion.correct_answer && (
                <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                  <p className="font-bold">Practice answer</p>
                  <p className="mt-1">{currentQuestion.correct_answer}</p>
                  {currentQuestion.explanation && <p className="mt-1 text-emerald-800">{currentQuestion.explanation}</p>}
                </div>
              )}
              {activeQuestionError && <p role="alert" className="mt-3 text-xs text-rose-700">{activeQuestionError}</p>}

              <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => updateAnswer(currentQuestion.id, '')} disabled={!activeQuestionAnswered} className="rounded-lg px-3 py-2 text-xs font-semibold text-slate-500 hover:bg-slate-100 disabled:opacity-40">Clear answer</button>
                <button type="button" onClick={toggleReview} className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold ${reviewIds.includes(currentQuestion.id) ? 'bg-amber-100 text-amber-800' : 'text-slate-600 hover:bg-slate-100'}`}>
                  <BookmarkCheck className="h-4 w-4" /> {reviewIds.includes(currentQuestion.id) ? 'Marked for review' : 'Mark for review'}
                </button>
                <div className="ml-auto flex items-center gap-2">
                  <button type="button" onClick={() => selectQuestion(Math.max(0, currentQuestionIndex - 1))} disabled={currentQuestionIndex === 0} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 disabled:opacity-40">
                    <ArrowLeft className="h-3.5 w-3.5" /> Previous
                  </button>
                  {currentQuestionIndex < activeRemaining - 1 ? (
                    <button type="button" onClick={() => selectQuestion(currentQuestionIndex + 1)} className="inline-flex items-center gap-1 rounded-lg bg-[#171717] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#303030]">
                      Next <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  ) : (
                    <button type="button" onClick={() => handleSubmit(false)} disabled={submitting} className="inline-flex items-center gap-1.5 rounded-lg bg-[#B93832] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#982F2A] disabled:opacity-50">
                      {submitting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />} Submit exam
                    </button>
                  )}
                </div>
              </div>
            </div>

            <aside className="premium-panel h-fit rounded-2xl p-4">
              <h4 className="text-xs font-bold text-slate-800">Question navigator</h4>
              <div className="mt-3 grid grid-cols-5 gap-2 sm:grid-cols-8 lg:grid-cols-4">
                {activeAttempt.questions.map((question, index) => {
                  const answered = Boolean((answers[question.id] || '').trim());
                  const visited = visitedIds.includes(question.id);
                  const review = reviewIds.includes(question.id);
                  let className = 'border-slate-200 bg-white text-slate-600';
                  if (answered) className = 'border-emerald-300 bg-emerald-50 text-emerald-800';
                  else if (visited) className = 'border-rose-200 bg-rose-50 text-[#8E2824]';
                  if (review) className = 'border-amber-300 bg-amber-50 text-amber-800';
                  if (index === currentQuestionIndex) className += ' ring-2 ring-[#B93832] ring-offset-1';
                  return (
                    <button key={question.id} type="button" onClick={() => selectQuestion(index)} aria-label={`Question ${index + 1}${answered ? ', answered' : visited ? ', not answered' : ', not visited'}${review ? ', marked for review' : ''}`} className={`relative flex h-9 items-center justify-center rounded-lg border text-xs font-bold ${className}`}>
                      {index + 1}
                      {review && <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-amber-500" />}
                    </button>
                  );
                })}
              </div>
              <div className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-[10px] text-slate-500">
                <p><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm border border-emerald-300 bg-emerald-50" />Answered</p>
                <p><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm border border-rose-200 bg-rose-50" />Visited, not answered</p>
                <p><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm border border-slate-200 bg-white" />Not visited</p>
                <p><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm border border-amber-300 bg-amber-50" />Marked for review</p>
              </div>
              <button type="button" onClick={() => handleSubmit(false)} disabled={submitting} className="mt-4 w-full rounded-xl bg-[#B93832] px-3 py-2.5 text-xs font-bold text-white hover:bg-[#982F2A] disabled:opacity-50">
                {submitting ? 'Submitting…' : 'Submit examination'}
              </button>
            </aside>
          </div>
        </section>
      )}

      {view === 'result' && resultAttempt && (
        <section className="space-y-4">
          <div className="premium-panel rounded-2xl p-5 sm:p-7">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-wider text-[#8E2824]">Examination result</p>
                <h3 className="mt-1 text-lg font-bold text-slate-900">{resultAttempt.exam?.title || resultAttempt.title || 'Examination'}</h3>
                <p className="mt-1 text-xs text-slate-500">Submitted {formatDate(resultAttempt.submitted_at)}</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-slate-50 px-5 py-3 text-center">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Marks obtained</p>
                <p className="mt-1 text-2xl font-extrabold text-[#171717]">{resultAttempt.result?.score ?? 0}<span className="text-base font-semibold text-slate-400"> / {resultAttempt.result?.total_marks ?? 0}</span></p>
                <p className="mt-1 text-[11px] font-bold text-[#8E2824]">{resultAttempt.result?.accuracy ?? 0}% accuracy</p>
              </div>
            </div>
            <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-5">
              {[
                ['Correct', resultAttempt.result?.correct_count ?? 0, 'text-emerald-700'],
                ['Incorrect', resultAttempt.result?.incorrect_count ?? 0, 'text-rose-700'],
                ['Unanswered', resultAttempt.result?.unanswered_count ?? 0, 'text-slate-700'],
                ['Reviewed', resultAttempt.result?.reviewed_count ?? 0, 'text-amber-700'],
                ['Time used', formatTime(resultAttempt.result?.completion_seconds ?? 0), 'text-slate-700'],
              ].map(([label, value, color]) => (
                <div key={label} className="rounded-xl border border-slate-100 bg-white p-3">
                  <p className="text-[10px] font-medium text-slate-500">{label}</p>
                  <p className={`mt-1 text-sm font-bold ${color}`}>{value}</p>
                </div>
              ))}
            </div>
            {resultAttempt.result?.evaluation_error && (
              <div role="alert" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <p>Some written answers could not be evaluated: {resultAttempt.result.evaluation_error}</p>
                <button type="button" onClick={retryEvaluation} disabled={reevaluating} className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-white px-3 py-1.5 font-semibold hover:bg-amber-100 disabled:opacity-50">
                  {reevaluating && <LoaderCircle className="h-3.5 w-3.5 animate-spin" />}
                  {reevaluating ? 'Retrying evaluation…' : 'Retry written-answer evaluation'}
                </button>
              </div>
            )}
            <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
              <button type="button" onClick={() => retryExam(resultAttempt.attempt_id)} disabled={starting} className="inline-flex items-center gap-2 rounded-xl bg-[#B93832] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#982F2A] disabled:opacity-50">
                {starting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />} Retry examination
              </button>
              <button type="button" onClick={() => { setView('setup'); setResultAttempt(null); setError(''); }} className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">Create another</button>
            </div>
          </div>

          <div className="space-y-3">
            <h4 className="px-1 text-sm font-bold text-slate-900">Question-by-question review</h4>
            {(resultAttempt.result?.evaluations || []).map((evaluation, index) => (
              <article key={evaluation.question_id} className="premium-panel rounded-2xl p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h5 className="flex-1 text-xs font-semibold leading-relaxed text-slate-900">{index + 1}. {evaluation.question_text}</h5>
                  <span className={`rounded-lg px-2.5 py-1 text-[10px] font-bold ${evaluation.is_correct ? 'bg-emerald-50 text-emerald-800' : evaluation.is_unanswered ? 'bg-slate-100 text-slate-600' : 'bg-rose-50 text-rose-800'}`}>
                    {evaluation.marks_awarded} / {evaluation.total_marks} marks
                  </span>
                </div>
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="rounded-xl bg-slate-50 p-3">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Your answer</p>
                    <p className="mt-1 whitespace-pre-wrap text-xs text-slate-700">{evaluation.user_answer || 'No answer provided'}</p>
                  </div>
                  <div className="rounded-xl bg-emerald-50/70 p-3">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-700">Expected answer / marking guide</p>
                    <p className="mt-1 whitespace-pre-wrap text-xs text-slate-700">{evaluation.correct_answer || evaluation.marking_guide || 'No reference answer was available.'}</p>
                  </div>
                </div>
                {evaluation.feedback && <p className="mt-3 text-xs leading-relaxed text-slate-600">{evaluation.feedback}</p>}
                {!!evaluation.missing_points?.length && <p className="mt-2 text-xs text-amber-800"><strong>Important points to add:</strong> {evaluation.missing_points.join('; ')}</p>}
                {evaluation.answer_structure_feedback && <p className="mt-2 text-xs text-slate-600"><strong>Answer structure:</strong> {evaluation.answer_structure_feedback}</p>}
                {evaluation.explanation && <p className="mt-2 text-xs text-slate-600"><strong>Explanation:</strong> {evaluation.explanation}</p>}
                {evaluation.is_ai_estimate && !evaluation.is_unanswered && (
                  <p className="mt-3 flex items-center gap-1.5 text-[10px] font-medium text-amber-700">
                    <AlertCircle className="h-3.5 w-3.5" /> AI-generated evaluation/answer estimate, not an official score.
                  </p>
                )}
              </article>
            ))}
          </div>
        </section>
      )}

      {view === 'history' && (
        <section className="premium-panel overflow-hidden rounded-2xl">
          <div className="flex items-center justify-between gap-3 border-b border-slate-100 p-4 sm:p-5">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Examination history</h3>
              <p className="mt-1 text-[11px] text-slate-500">Completed mock exams are separate from quiz attempts and chat history.</p>
            </div>
            <button type="button" onClick={refreshHistory} disabled={historyLoading} className="rounded-lg px-3 py-2 text-xs font-semibold text-[#8E2824] hover:bg-rose-50 disabled:opacity-50">{historyLoading ? 'Loading…' : 'Refresh'}</button>
          </div>
          {historyLoading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" />Loading examination history…</div>
          ) : !history.length ? (
            <div className="px-5 py-12 text-center">
              <History className="mx-auto h-9 w-9 text-slate-300" />
              <p className="mt-3 text-xs font-semibold text-slate-700">No completed examinations yet</p>
              <p className="mt-1 text-[11px] text-slate-500">Your exam results will appear here after submission.</p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {history.map((item) => (
                <div key={item.attempt_id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:px-5">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-slate-800">{item.title}</p>
                    <p className="mt-1 text-[11px] text-slate-500">{item.subject} · {item.question_count} questions · {item.duration_minutes} min</p>
                    <p className="mt-1 text-[10px] text-slate-400">{formatDate(item.submitted_at)}</p>
                  </div>
                  <div className="flex items-center justify-between gap-4 sm:justify-end">
                    <div className="text-right">
                      <p className="text-sm font-extrabold text-slate-900">{item.score} / {item.total_marks}</p>
                      <p className="text-[10px] font-semibold text-[#8E2824]">{item.accuracy}% accuracy</p>
                    </div>
                    <button type="button" onClick={() => openResult(item.attempt_id)} disabled={starting} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:border-[#B93832] hover:text-[#8E2824] disabled:opacity-50">Review</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
