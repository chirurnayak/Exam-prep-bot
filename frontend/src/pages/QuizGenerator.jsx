import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import confetti from 'canvas-confetti';
import {
  HelpCircle,
  Sparkles,
  ArrowRight,
  ArrowLeft,
  CheckCircle2,
  XCircle,
  RotateCcw,
  Award,
  BookOpen,
  Check,
  AlertCircle,
  FileText,
  FileCheck2,
  Paperclip,
  X,
  Trash2,
  LoaderCircle
} from 'lucide-react';
import { quizApi, documentsApi } from '../api/client';

const DIFFICULTIES = ['Easy', 'Medium', 'Hard'];

export default function QuizGenerator({ studentInfo }) {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const preSelectedDocId = searchParams.get('doc');

  const [documents, setDocuments] = useState([]);
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('Medium');
  const [questionCount, setQuestionCount] = useState(5);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState(preSelectedDocId ? [Number(preSelectedDocId)] : []);
  const [uploadingFiles, setUploadingFiles] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [generationError, setGenerationError] = useState('');
  const fileInputRef = useRef(null);

  // Active quiz state
  const [generating, setGenerating] = useState(false);
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [currentQIndex, setCurrentQIndex] = useState(0);
  const [userAnswers, setUserAnswers] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [quizResult, setQuizResult] = useState(null);
  useEffect(() => {
    documentsApi.list().then((res) => {
      setDocuments(res.data);
      if (preSelectedDocId && res.data.some((document) => document.id === Number(preSelectedDocId))) {
        setSelectedDocumentIds((current) => current.includes(Number(preSelectedDocId))
          ? current
          : [...current, Number(preSelectedDocId)]);
      }
    }).catch((error) => {
      console.error('Could not load quiz study materials:', error);
      setUploadError(error.response?.data?.detail || error.message || 'Could not load study materials.');
    });
  }, [preSelectedDocId]);

  const handleUploadFiles = async (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    if (!files.length) return;
    setUploadingFiles(true);
    setUploadError('');
    try {
      const educationLevel = studentInfo?.education_level || 'School';
      for (const file of files) {
        const formData = new FormData();
        formData.append('file', file);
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
        const response = await documentsApi.upload(formData);
        setDocuments((current) => [
          response.data,
          ...current.filter((document) => document.id !== response.data.id),
        ]);
        setSelectedDocumentIds((current) => [...new Set([...current, response.data.id])]);
      }
    } catch (error) {
      console.error('Quiz source upload failed:', error);
      setUploadError(error.response?.data?.detail || error.message || 'PDF upload failed. Please try again.');
      documentsApi.list().then((res) => setDocuments(res.data)).catch((refreshError) => {
        console.error('Could not refresh quiz study materials:', refreshError);
      });
    } finally {
      setUploadingFiles(false);
    }
  };

  const toggleDocument = (documentId) => {
    setSelectedDocumentIds((current) => current.includes(documentId)
      ? current.filter((id) => id !== documentId)
      : [...current, documentId]);
  };

  const handleDeleteDocument = async (document) => {
    if (!window.confirm(`Permanently remove "${document.filename}" from ExamMate AI?`)) return;

    setUploadError('');
    try {
      await documentsApi.delete(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setSelectedDocumentIds((current) => current.filter((id) => id !== document.id));
    } catch (error) {
      console.error('Failed to delete study material:', error);
      setUploadError(error.response?.data?.detail || 'Could not delete this PDF. Please try again.');
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (selectedDocumentIds.length === 0) {
      setGenerationError('Upload and select at least one PDF study material.');
      return;
    }

    setGenerating(true);
    setGenerationError('');
    setQuizResult(null);
    setUserAnswers({});
    setCurrentQIndex(0);

    try {
      const res = await quizApi.generate({
        topic: topic.trim(),
        difficulty,
        question_count: Number(questionCount),
        document_ids: selectedDocumentIds,
        question_type: 'mcq',
      });
      setActiveQuiz(res.data);
    } catch (err) {
      console.error(err);
      setGenerationError(err.response?.data?.detail || err.message || 'Quiz generation failed. Please try again.');
    } finally {
      setGenerating(false);
    }
  };

  const handleSelectOption = (questionId, option) => {
    setUserAnswers((prev) => ({
      ...prev,
      [questionId]: option,
    }));
  };

  const handleSubmitQuiz = async () => {
    if (!activeQuiz) return;

    // Check if unanswered questions remain
    const unanswered = activeQuiz.questions.filter((q) => !userAnswers[q.id]);
    if (unanswered.length > 0) {
      const confirmSubmit = window.confirm(
        `You have ${unanswered.length} unanswered question(s). Are you sure you want to submit?`
      );
      if (!confirmSubmit) return;
    }

    setSubmitting(true);
    try {
      const answersPayload = activeQuiz.questions.map((q) => ({
        question_id: q.id,
        answer: userAnswers[q.id] || '',
      }));

      const res = await quizApi.submit(activeQuiz.id, { answers: answersPayload });
      setQuizResult(res.data);

      // Trigger celebratory confetti if passed well!
      if (res.data.percentage >= 70) {
        confetti({
          particleCount: 100,
          spread: 70,
          origin: { y: 0.6 },
        });
      }
    } catch (err) {
      console.error(err);
      alert(err.response?.data?.detail || err.message || 'Failed to submit quiz. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const resetQuiz = () => {
    setActiveQuiz(null);
    setQuizResult(null);
    setUserAnswers({});
    setCurrentQIndex(0);
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Page Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">
          AI Quiz Generator & Practice Test
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Build multiple-choice practice quizzes strictly from uploaded PDFs, then review instant grading and tutor explanations.
        </p>
      </div>

      {/* 1. Configuration & Generation Card */}
      {!activeQuiz && !quizResult && (
        <div className="premium-panel rounded-2xl p-6">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
            <Sparkles className="w-4 h-4 text-brand-600" />
            Generate a PDF-Grounded Practice Quiz
          </h3>

          <form onSubmit={handleGenerate} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Topic or chapter (optional)</label>
                <input
                  type="text"
                  value={topic}
                  onChange={(event) => setTopic(event.target.value)}
                  placeholder="Leave blank to cover the selected PDFs"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs text-slate-800 placeholder-slate-400 focus:bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Difficulty</label>
                <select
                  value={difficulty}
                  onChange={(event) => setDifficulty(event.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500"
                >
                  {DIFFICULTIES.map((level) => <option key={level} value={level}>{level}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Number of questions (1–30)</label>
                <input
                  type="number"
                  min="1"
                  max="30"
                  value={questionCount}
                  onChange={(event) => setQuestionCount(event.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Source PDFs</label>
                  <p className="mt-1 text-[11px] text-slate-500">Questions and answers are generated only from the selected documents.</p>
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,application/pdf"
                  multiple
                  onChange={handleUploadFiles}
                  className="hidden"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={uploadingFiles}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-[#C65D21] bg-[#C65D21] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#A94E1B] disabled:opacity-50"
                >
                  {uploadingFiles ? <LoaderCircle className="w-4 h-4 animate-spin" /> : <Paperclip className="w-4 h-4" />}
                  {uploadingFiles ? 'Uploading PDFs...' : 'Upload PDF(s)'}
                </button>
            </div>
              {uploadError && <p role="alert" className="mt-3 flex items-center gap-1.5 text-xs text-rose-700"><AlertCircle className="w-4 h-4" />{uploadError}</p>}
              <div className="mt-3 max-h-52 overflow-y-auto divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
                {documents.map((document) => (
                  <div key={document.id} className="flex items-center gap-3 px-3 py-2.5 hover:bg-brand-50/50">
                    <input
                      type="checkbox"
                      checked={selectedDocumentIds.includes(document.id)}
                      onChange={() => toggleDocument(document.id)}
                      disabled={uploadingFiles || generating}
                      className="accent-brand-600 cursor-pointer"
                      aria-label={`Use ${document.filename} for the quiz`}
                    />
                    <FileText className="w-4 h-4 shrink-0 text-brand-600" />
                    <span className="min-w-0 flex-1 truncate text-xs font-medium text-slate-700">{document.filename}</span>
                    <span className="text-[10px] text-slate-400">
                      {document.processing_status === 'needs_review' ? 'Text unavailable' : `${document.chunk_count || 0} chunks`}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleDeleteDocument(document)}
                      disabled={uploadingFiles || generating}
                      className="shrink-0 rounded-md p-1.5 text-slate-400 hover:bg-[#FCE8E8] hover:text-[#B93832] disabled:opacity-40"
                      title={`Remove ${document.filename}`}
                      aria-label={`Remove ${document.filename}`}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {documents.length === 0 && <p className="px-3 py-5 text-center text-xs text-slate-400">Upload PDFs to begin.</p>}
              </div>
              {selectedDocumentIds.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {documents.filter((document) => selectedDocumentIds.includes(document.id)).map((document) => (
                    <span key={document.id} className="inline-flex max-w-full items-center gap-1.5 rounded-lg bg-brand-50 px-2.5 py-1.5 text-[11px] text-brand-800">
                      <FileCheck2 className="w-3.5 h-3.5 shrink-0" />
                      <span className="max-w-[220px] truncate">{document.filename}</span>
                      <button type="button" onClick={() => toggleDocument(document.id)} aria-label={`Remove ${document.filename}`} className="text-brand-500 hover:text-rose-600">
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            {generationError && <p role="alert" className="flex items-center gap-1.5 text-xs text-rose-700"><AlertCircle className="w-4 h-4 shrink-0" />{generationError}</p>}

            <div className="pt-2 flex justify-end">
              <button
                type="submit"
                disabled={generating || uploadingFiles || selectedDocumentIds.length === 0 || !Number.isInteger(Number(questionCount)) || Number(questionCount) < 1 || Number(questionCount) > 30}
                className="px-6 py-2.5 rounded-xl bg-[#C65D21] hover:bg-[#A94E1B] disabled:opacity-40 text-white font-semibold text-xs shadow-sm transition-all flex items-center gap-2"
              >
                {generating ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    Generating Questions with AI...
                  </>
                ) : (
                  <>
                    <HelpCircle className="w-4 h-4" />
                    Generate & Start Quiz
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* 2. Interactive Quiz Taking Mode */}
      {activeQuiz && !quizResult && (
        <div className="premium-panel rounded-2xl p-6 space-y-6">
          {/* Header & Progress */}
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div>
                <span className="px-2 py-0.5 rounded-md bg-brand-50 text-brand-700 font-semibold text-[10px] uppercase">
                  {activeQuiz.subject} • {activeQuiz.difficulty}
                </span>
                <h3 className="text-base font-bold text-slate-900 mt-1">
                  {activeQuiz.title}
                </h3>
              </div>
              <span className="text-xs font-bold text-slate-500 bg-slate-100 px-3 py-1 rounded-full">
                Question {currentQIndex + 1} of {activeQuiz.questions.length}
              </span>
            </div>

            {/* Progress bar */}
            <div className="w-full bg-slate-100 h-1.5 rounded-full mt-3 overflow-hidden">
              <div
                className="bg-brand-600 h-full transition-all duration-300 rounded-full"
                style={{
                  width: `${((currentQIndex + 1) / activeQuiz.questions.length) * 100}%`,
                }}
              />
            </div>
          </div>

          {/* Current Question Display */}
          {activeQuiz.questions[currentQIndex] && (
            <div className="space-y-4">
              <h4 className="text-sm font-semibold text-slate-900 leading-relaxed">
                {currentQIndex + 1}. {activeQuiz.questions[currentQIndex].question_text}
              </h4>

              {/* Options */}
              <div className="space-y-2.5">
                {activeQuiz.questions[currentQIndex].options?.map((opt, oIdx) => {
                  const isSelected = userAnswers[activeQuiz.questions[currentQIndex].id] === opt;
                  return (
                    <button
                      key={oIdx}
                      type="button"
                      onClick={() => handleSelectOption(activeQuiz.questions[currentQIndex].id, opt)}
                      className={`w-full text-left p-3.5 rounded-xl border text-xs transition-all flex items-start gap-3 ${
                        isSelected
                          ? 'bg-brand-50 border-brand-500 text-brand-900 font-medium shadow-xs'
                          : 'bg-white border-slate-200/80 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      <span
                        className={`w-5 h-5 rounded-full flex items-center justify-center font-bold text-[11px] shrink-0 ${
                          isSelected ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {String.fromCharCode(65 + oIdx)}
                      </span>
                      <span className="flex-1 mt-0.5">{opt}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Navigation Controls */}
          <div className="pt-4 border-t border-slate-100 flex items-center justify-between">
            <button
              onClick={() => setCurrentQIndex((prev) => Math.max(prev - 1, 0))}
              disabled={currentQIndex === 0}
              className="px-4 py-2 rounded-xl border border-slate-200 disabled:opacity-30 text-xs font-semibold text-slate-700 hover:bg-slate-50 flex items-center gap-1.5 transition-colors"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Previous
            </button>

            {currentQIndex < activeQuiz.questions.length - 1 ? (
              <button
                onClick={() => setCurrentQIndex((prev) => Math.min(prev + 1, activeQuiz.questions.length - 1))}
                className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold shadow-xs flex items-center gap-1.5 transition-colors"
              >
                Next
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            ) : (
              <button
                onClick={handleSubmitQuiz}
                disabled={submitting}
                className="px-5 py-2 rounded-xl bg-[#B93832] hover:bg-[#8E2824] disabled:opacity-40 text-white text-xs font-semibold shadow-xs flex items-center gap-1.5 transition-colors"
              >
                {submitting ? 'Submitting...' : 'Submit & Score'}
                <Check className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* 3. Quiz Results & Detailed Explanations Screen */}
      {quizResult && (
        <div className="space-y-6">
          {/* Result Summary Card */}
          <div className="premium-panel rounded-2xl p-6 text-center">
            <div className="inline-flex p-3 rounded-2xl bg-brand-50 text-brand-600 mb-3">
              <Award className="w-10 h-10" />
            </div>
            <h3 className="text-xl font-extrabold text-slate-900">
              Quiz Completed!
            </h3>
            <p className="text-xs text-slate-500 mt-1">
              {quizResult.quiz_title}
            </p>

            <div className="my-5 inline-flex items-center gap-6 px-6 py-3 rounded-2xl bg-slate-50 border border-slate-200/60">
              <div>
                <span className="text-2xl font-bold text-slate-900">
                  {quizResult.score} / {quizResult.total_marks}
                </span>
                <span className="block text-[10px] uppercase font-semibold text-slate-400">Score</span>
              </div>
              <div className="h-8 w-px bg-slate-200" />
              <div>
                <span className={`text-2xl font-bold ${
                  quizResult.percentage >= 80 ? 'text-emerald-600' : quizResult.percentage >= 50 ? 'text-brand-600' : 'text-rose-600'
                }`}>
                  {quizResult.percentage}%
                </span>
                <span className="block text-[10px] uppercase font-semibold text-slate-400">Percentage</span>
              </div>
            </div>

            <div className="flex justify-center gap-3">
              <button
                onClick={resetQuiz}
                className="px-4 py-2 rounded-xl bg-brand-600 text-white font-semibold text-xs hover:bg-brand-700 shadow-xs flex items-center gap-2"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Take Another Quiz
              </button>
              <button
                onClick={() => navigate('/quiz-history')}
                className="px-4 py-2 rounded-xl border border-slate-200 text-slate-700 font-semibold text-xs hover:bg-slate-50"
              >
                View History
              </button>
            </div>
          </div>

          {/* Detailed Question-by-Question Breakdown */}
          <div className="premium-panel rounded-2xl p-6 space-y-5">
            <h4 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-3">
              Detailed Question Analysis & Explanations
            </h4>

            {quizResult.evaluations?.map((ev, idx) => (
              <div
                key={idx}
                className={`p-4 rounded-xl border transition-all ${
                  ev.is_correct
                    ? 'bg-emerald-50/40 border-emerald-200'
                    : 'bg-rose-50/40 border-rose-200'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2">
                    {ev.is_correct ? (
                      <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                    ) : (
                      <XCircle className="w-5 h-5 text-rose-600 shrink-0" />
                    )}
                    <h5 className="font-semibold text-xs text-slate-900">
                      Question {idx + 1}: {ev.question_text}
                    </h5>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded text-[11px] font-bold shrink-0 ${
                      ev.is_correct ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                    }`}
                  >
                    {ev.marks_awarded} / {ev.total_marks} Mark
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                  <div className="p-2 rounded-lg bg-white border border-slate-200/80">
                    <span className="text-[10px] font-bold text-slate-400 block uppercase">Your Answer</span>
                    <span className={ev.is_correct ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-semibold'}>
                      {ev.user_answer}
                    </span>
                  </div>

                  <div className="p-2 rounded-lg bg-white border border-slate-200/80">
                    <span className="text-[10px] font-bold text-slate-400 block uppercase">Correct Answer</span>
                    <span className="text-emerald-700 font-semibold">
                      {ev.correct_answer}
                    </span>
                  </div>
                </div>

                {/* Explanation */}
                <div className="mt-3 p-3 rounded-lg bg-white border border-slate-200 text-xs text-slate-700">
                  <p className="font-semibold text-brand-800 flex items-center gap-1.5 mb-1">
                    <BookOpen className="w-3.5 h-3.5" /> Tutor Explanation:
                  </p>
                  <p className="leading-relaxed">{ev.explanation}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
