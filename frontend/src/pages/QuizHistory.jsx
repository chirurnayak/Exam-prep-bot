import React, { useState, useEffect } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  History,
  Award,
  Calendar,
  CheckCircle2,
  XCircle,
  Eye,
  HelpCircle,
  BookOpen,
  ArrowRight,
  Trash2
} from 'lucide-react';
import { quizApi } from '../api/client';

export default function QuizHistory() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const initialAttemptId = searchParams.get('attempt');

  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedAttempt, setSelectedAttempt] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [deletingAttemptId, setDeletingAttemptId] = useState(null);
  const [deleteError, setDeleteError] = useState('');
  const [historyError, setHistoryError] = useState('');
  const [detailError, setDetailError] = useState('');

  useEffect(() => {
    fetchHistory();
  }, []);

  useEffect(() => {
    if (initialAttemptId) {
      loadAttemptDetail(Number(initialAttemptId));
    }
  }, [initialAttemptId]);

  const fetchHistory = async () => {
    try {
      const res = await quizApi.getHistory();
      setHistory(res.data);
    } catch (err) {
      console.error(err);
      setHistoryError(err.response?.data?.detail || err.message || 'Could not load quiz history.');
    } finally {
      setLoading(false);
    }
  };

  const loadAttemptDetail = async (attemptId) => {
    setLoadingDetail(true);
    setDetailError('');
    try {
      const res = await quizApi.getAttempt(attemptId);
      setSelectedAttempt(res.data);
      setSearchParams({ attempt: attemptId });
    } catch (err) {
      console.error(err);
      setDetailError(err.response?.data?.detail || err.message || 'Could not load this quiz attempt.');
    } finally {
      setLoadingDetail(false);
    }
  };

  const closeDetail = () => {
    setSelectedAttempt(null);
    setSearchParams({});
  };

  const deleteAttempt = async (attempt) => {
    if (!window.confirm(`Delete the quiz attempt "${attempt.quiz_title}"?`)) return;

    setDeletingAttemptId(attempt.id);
    setDeleteError('');
    try {
      await quizApi.deleteAttempt(attempt.id);
      setHistory((current) => current.filter((item) => item.id !== attempt.id));
      if (selectedAttempt?.id === attempt.id) closeDetail();
    } catch (error) {
      console.error(error);
      setDeleteError(error.response?.data?.detail || 'Could not delete this quiz history entry.');
    } finally {
      setDeletingAttemptId(null);
    }
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">
            Quiz History & Performance
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Track past test attempts, review grading records, and study tutor explanations for questions answered incorrectly.
          </p>
        </div>
        <button
          onClick={() => navigate('/quiz-generator')}
          className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-semibold text-xs shadow-xs transition-colors flex items-center gap-2 self-start"
        >
          <HelpCircle className="w-4 h-4" />
          Take New Quiz
        </button>
      </div>

      {/* History List Table / Cards */}
      <div className="premium-panel rounded-2xl overflow-hidden">
        {historyError && (
          <div role="alert" className="mx-4 mt-4 rounded-xl border border-[#EFBABA] bg-[#FCE8E8] px-3 py-2 text-xs font-medium text-[#8E2824]">
            {historyError}
          </div>
        )}
        {detailError && (
          <div role="alert" className="mx-4 mt-4 rounded-xl border border-[#EFBABA] bg-[#FCE8E8] px-3 py-2 text-xs font-medium text-[#8E2824]">
            {detailError}
          </div>
        )}
        {deleteError && (
          <div role="alert" className="mx-4 mt-4 rounded-xl border border-[#EFBABA] bg-[#FCE8E8] px-3 py-2 text-xs font-medium text-[#8E2824]">
            {deleteError}
          </div>
        )}
        {loading ? (
          <div className="py-12 text-center text-xs text-slate-400">
            Loading past quiz attempts...
          </div>
        ) : historyError ? null : history.length === 0 ? (
          <div className="py-12 text-center text-slate-400 p-6">
            <History className="w-10 h-10 mx-auto text-slate-300 mb-2" />
            <p className="text-xs font-semibold text-slate-600">No quiz records found</p>
            <p className="text-[11px] text-slate-400 mt-1">
              Complete your first practice quiz to see performance metrics here.
            </p>
            <button
              onClick={() => navigate('/quiz-generator')}
              className="mt-4 px-4 py-2 rounded-xl bg-brand-50 text-brand-700 font-semibold text-xs hover:bg-brand-100"
            >
              Start Practice Quiz
            </button>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {history.map((item) => (
              <div
                key={item.id}
                className="premium-entry mx-2 my-2 p-4 sm:p-5 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[10px] font-bold uppercase">
                      {item.subject}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-brand-50 text-brand-700 text-[10px] font-semibold">
                      {item.difficulty}
                    </span>
                  </div>
                  <h4 className="text-sm font-bold text-slate-900 mt-1.5 truncate">
                    {item.quiz_title}
                  </h4>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Topic: <strong>{item.topic}</strong>
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    {item.question_count || 0} questions
                    {item.document_names?.length > 0 && <> · PDFs: {item.document_names.join(', ')}</>}
                  </p>
                  <p className="text-[11px] text-slate-400 flex items-center gap-1.5 mt-1.5">
                    <Calendar className="w-3.5 h-3.5" />
                    {new Date(item.completed_at).toLocaleString()}
                  </p>
                </div>

                <div className="flex items-center gap-4 sm:gap-6 self-end sm:self-center">
                  <div className="text-right">
                    <span className="text-base font-extrabold text-slate-900 block">
                      {item.score} / {item.total_marks}
                    </span>
                    <span
                      className={`text-[11px] font-bold px-2 py-0.5 rounded-full inline-block mt-0.5 ${
                        item.percentage >= 80
                          ? 'bg-emerald-100 text-emerald-800'
                          : item.percentage >= 50
                          ? 'bg-brand-100 text-brand-800'
                          : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {item.percentage}%
                    </span>
                  </div>

                  <button
                    onClick={() => loadAttemptDetail(item.id)}
                    disabled={loadingDetail}
                    className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-brand-50 hover:text-brand-700 text-slate-700 font-semibold text-xs flex items-center gap-1.5 transition-colors"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    {loadingDetail ? 'Loading...' : 'Review'}
                  </button>
                  <button
                    onClick={() => deleteAttempt(item)}
                    disabled={deletingAttemptId === item.id}
                    className="p-2 rounded-xl border border-[#D6D6D6] bg-white text-[#B93832] hover:bg-[#FCE8E8] hover:border-[#EFBABA] disabled:opacity-50 transition-colors"
                    title={`Delete ${item.quiz_title}`}
                    aria-label={`Delete ${item.quiz_title}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Review Modal */}
      {selectedAttempt && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="premium-panel rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col p-6 shadow-2xl">
            {/* Header */}
            <div className="flex items-start justify-between pb-4 border-b border-slate-100">
              <div>
                <span className="text-[10px] font-bold text-brand-700 uppercase bg-brand-50 px-2 py-0.5 rounded">
                  {selectedAttempt.subject} • {selectedAttempt.difficulty}
                </span>
                <h3 className="text-base font-bold text-slate-900 mt-1">
                  {selectedAttempt.quiz_title}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Completed on {new Date(selectedAttempt.completed_at).toLocaleString()}
                </p>
                <p className="text-[11px] text-slate-500 mt-1">
                  {selectedAttempt.question_count || 0} questions
                  {selectedAttempt.document_names?.length > 0 && <> · PDFs: {selectedAttempt.document_names.join(', ')}</>}
                </p>
              </div>

              <div className="text-right flex items-center gap-3">
                <div className="text-right">
                  <span className="text-lg font-bold text-slate-900">
                    {selectedAttempt.score} / {selectedAttempt.total_marks}
                  </span>
                  <span className="text-xs font-bold text-brand-600 block">
                    {selectedAttempt.percentage}%
                  </span>
                </div>
                <button
                  onClick={closeDetail}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
                >
                  ✕
                </button>
              </div>
            </div>

            {/* Questions List */}
            <div className="flex-1 overflow-y-auto py-4 space-y-4">
              {selectedAttempt.evaluations?.map((ev, idx) => (
                <div
                  key={idx}
                  className={`p-4 rounded-xl border text-xs ${
                    ev.is_correct
                      ? 'bg-emerald-50/40 border-emerald-200'
                      : 'bg-rose-50/40 border-rose-200'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {ev.is_correct ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
                      )}
                      <span className="font-semibold text-slate-900">
                        {idx + 1}. {ev.question_text}
                      </span>
                    </div>
                    <span className="font-bold text-[10px] text-slate-500 shrink-0">
                      {ev.marks_awarded}/{ev.total_marks}
                    </span>
                  </div>

                  <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2 rounded bg-white border border-slate-200/80">
                      <span className="text-slate-400 block text-[10px] uppercase font-bold">Your Choice</span>
                      <span className={ev.is_correct ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-semibold'}>
                        {ev.user_answer}
                      </span>
                    </div>
                    <div className="p-2 rounded bg-white border border-slate-200/80">
                      <span className="text-slate-400 block text-[10px] uppercase font-bold">Correct Answer</span>
                      <span className="text-emerald-700 font-semibold">
                        {ev.correct_answer}
                      </span>
                    </div>
                  </div>

                  {/* Explanation */}
                  <div className="mt-2.5 p-2.5 rounded bg-white border border-slate-200 text-slate-700 text-[11px]">
                    <p className="font-bold text-brand-800 flex items-center gap-1 mb-0.5">
                      <BookOpen className="w-3 h-3" /> Teacher Explanation:
                    </p>
                    <p className="leading-relaxed">{ev.explanation}</p>
                  </div>
                </div>
              ))}
            </div>

            {/* Footer */}
            <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
              <button
                onClick={() => deleteAttempt(selectedAttempt)}
                disabled={deletingAttemptId === selectedAttempt.id}
                className="px-3.5 py-2 rounded-xl border border-[#D6D6D6] bg-white text-[#B93832] hover:bg-[#FCE8E8] hover:border-[#EFBABA] disabled:opacity-50 font-semibold text-xs flex items-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete Attempt
              </button>
              <button
                onClick={closeDetail}
                className="px-4 py-2 rounded-xl bg-brand-600 text-white font-semibold text-xs hover:bg-brand-700"
              >
                Done Reviewing
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
