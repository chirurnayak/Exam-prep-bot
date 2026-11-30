import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileText,
  MessageSquare,
  Award,
  Sparkles,
  ArrowRight,
  Upload,
  HelpCircle,
  Clock,
  CheckCircle2,
  AlertTriangle,
  Cpu,
  BookOpen,
  MessageCircle
} from 'lucide-react';
import { dashboardApi } from '../api/client';

export default function Dashboard({ studentInfo, ollamaStatus }) {
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchStats = async () => {
    try {
      const res = await dashboardApi.getStats();
      setStats(res.data);
    } catch (err) {
      console.error('Error fetching dashboard stats:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
  }, []);

  const studentName = studentInfo?.student_name || stats?.current_settings?.student_name || 'Student';
  const targetClass = studentInfo?.target_class || stats?.current_settings?.target_class || 'Class 10';
  const favoriteSubject = studentInfo?.favorite_subject || stats?.current_settings?.favorite_subject || 'Science';

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Welcome Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-brand-600 via-brand-700 to-purpleBrand-700 text-white p-6 sm:p-8 shadow-xl shadow-brand-500/15">
        <div className="absolute right-0 top-0 bottom-0 w-1/3 bg-white/5 blur-3xl pointer-events-none" />
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 backdrop-blur-md text-xs font-semibold text-white mb-3">
            <Sparkles className="w-3.5 h-3.5 text-brand-200" />
            AI-Powered Academic Exam Assistant
          </div>
          <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Welcome back, {studentName}! 👋
          </h2>
          <p className="mt-2 text-brand-100 text-sm sm:text-base leading-relaxed">
            Ready to prepare for your <strong>{targetClass}</strong> examinations? Ask questions, study from your uploaded textbook PDFs, or test your readiness with AI-generated quizzes.
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button
              onClick={() => navigate('/chat')}
              className="px-4 py-2.5 rounded-xl bg-white text-brand-700 font-semibold text-sm hover:bg-brand-50 transition-all shadow-md flex items-center gap-2"
            >
              <MessageSquare className="w-4 h-4 text-brand-600" />
              Ask AI Tutor
            </button>
            <button
              onClick={() => navigate('/chat')}
              className="px-4 py-2.5 rounded-xl bg-white/15 backdrop-blur-md text-white font-medium text-sm hover:bg-white/20 transition-all flex items-center gap-2"
            >
              <Upload className="w-4 h-4" />
              Upload PDF Notes
            </button>
            <button
              onClick={() => navigate('/quiz-generator')}
              className="px-4 py-2.5 rounded-xl bg-white/15 backdrop-blur-md text-white font-medium text-sm hover:bg-white/20 transition-all flex items-center gap-2"
            >
              <HelpCircle className="w-4 h-4" />
              Take Practice Quiz
            </button>
          </div>
        </div>
      </div>

      {/* Primary Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">
        {/* Stat 1 */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Study Materials
            </span>
            <div className="w-10 h-10 rounded-xl bg-blue-50 text-brand-600 flex items-center justify-center">
              <FileText className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-slate-900">
              {loading ? '...' : stats?.total_documents ?? 0}
            </span>
            <p className="text-xs text-slate-500 mt-1">
              Uploaded PDFs & textbooks indexed
            </p>
          </div>
          <button
            onClick={() => navigate('/chat')}
            className="mt-4 text-xs font-semibold text-brand-600 hover:text-brand-700 flex items-center gap-1 group"
          >
            Manage materials
            <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
          </button>
        </div>
        {/* Stat 2 */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Questions Answered
            </span>
            <div className="w-10 h-10 rounded-xl bg-purple-50 text-purpleBrand-600 flex items-center justify-center">
              <MessageSquare className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-slate-900">
              {loading ? '...' : stats?.total_questions_asked ?? 0}
            </span>
            <p className="text-xs text-slate-500 mt-1">
              Concepts explained by tutor
            </p>
          </div>
          <button
            onClick={() => navigate('/chat')}
            className="mt-4 text-xs font-semibold text-purpleBrand-600 hover:text-purpleBrand-700 flex items-center gap-1 group"
          >
            Open chatbot
            <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
          </button>
        </div>

        {/* Stat 3 */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Quizzes Completed
            </span>
            <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Award className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-slate-900">
              {loading ? '...' : stats?.total_quizzes_completed ?? 0}
            </span>
            <p className="text-xs text-slate-500 mt-1">
              Practice tests evaluated with feedback
            </p>
          </div>
          <button
            onClick={() => navigate('/quiz-history')}
            className="mt-4 text-xs font-semibold text-emerald-600 hover:text-emerald-700 flex items-center gap-1 group"
          >
            View past scores
            <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
          </button>
        </div>
      </div>

      {/* Ollama Local AI Engine Card */}
      <div className={`p-4 sm:p-5 rounded-2xl border ${
        ollamaStatus?.connected
          ? 'bg-emerald-50/50 border-emerald-200'
          : 'bg-amber-50/50 border-amber-200'
      }`}>
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className={`p-2.5 rounded-xl ${
              ollamaStatus?.connected ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'
            }`}>
              <Cpu className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h4 className="text-sm font-bold text-slate-900">
                  {ollamaStatus?.connected ? 'Ollama Local AI Engine Active' : 'Ollama Offline – Local Demo Mode'}
                </h4>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                  ollamaStatus?.connected ? 'bg-emerald-200 text-emerald-800' : 'bg-amber-200 text-amber-900'
                }`}>
                  {ollamaStatus?.connected ? 'Connected' : 'Standalone'}
                </span>
              </div>
              <p className="text-xs text-slate-600 mt-1">
                {ollamaStatus?.connected ? (
                  <>Active Model: <strong>{ollamaStatus?.models?.[0] || 'Ollama Model'}</strong> running 100% private and offline on your machine.</>
                ) : (
                  <>ExamMate AI is currently using the built-in pedagogical curriculum engine. To switch to your local Ollama LLM, start Ollama (e.g. <code>ollama run llama3</code>) and check Settings.</>
                )}
              </p>
            </div>
          </div>
          <button
            onClick={() => navigate('/settings')}
            className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 transition-colors shrink-0"
          >
            Configure Engine
          </button>
        </div>
      </div>

      {/* Two Column Layout: Recent Chats & Recent Quiz Results */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Conversations */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-brand-600" />
              <h3 className="font-bold text-sm text-slate-900">Recent Chat Sessions</h3>
            </div>
            <button
              onClick={() => navigate('/chat')}
              className="text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              Start New
            </button>
          </div>

          <div className="mt-3 divide-y divide-slate-100 flex-1">
            {stats?.recent_conversations && stats.recent_conversations.length > 0 ? (
              stats.recent_conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => navigate(`/chat?conv=${c.id}`)}
                  className="py-3 px-2 rounded-xl hover:bg-slate-50 cursor-pointer transition-colors group flex items-start justify-between gap-3"
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-slate-800 truncate group-hover:text-brand-600">
                      {c.title}
                    </p>
                    <p className="text-xs text-slate-400 truncate mt-0.5">
                      {c.last_message}
                    </p>
                    <div className="flex items-center gap-2 mt-1.5 text-[11px] text-slate-400">
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        {c.subject}
                      </span>
                      <span>•</span>
                      <span>{c.message_count} messages</span>
                    </div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-300 group-hover:text-brand-600 group-hover:translate-x-0.5 transition-all mt-1" />
                </div>
              ))
            ) : (
              <div className="py-8 text-center text-slate-400">
                <BookOpen className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                <p className="text-xs">No chat sessions yet. Ask your first academic question!</p>
                <button
                  onClick={() => navigate('/chat')}
                  className="mt-3 px-3 py-1.5 text-xs font-semibold text-brand-600 bg-brand-50 rounded-lg hover:bg-brand-100"
                >
                  Ask ExamMate AI
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Recent Quiz Results */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <div className="flex items-center gap-2">
              <Award className="w-4 h-4 text-emerald-600" />
              <h3 className="font-bold text-sm text-slate-900">Recent Quiz Performance</h3>
            </div>
            <button
              onClick={() => navigate('/quiz-generator')}
              className="text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              New Quiz
            </button>
          </div>

          <div className="mt-3 divide-y divide-slate-100 flex-1">
            {stats?.recent_quiz_results && stats.recent_quiz_results.length > 0 ? (
              stats.recent_quiz_results.map((q) => (
                <div
                  key={q.id}
                  onClick={() => navigate(`/quiz-history?attempt=${q.id}`)}
                  className="py-3 px-2 rounded-xl hover:bg-slate-50 cursor-pointer transition-colors group flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-slate-800 truncate group-hover:text-brand-600">
                      {q.quiz_title}
                    </p>
                    <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-400">
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        {q.subject}
                      </span>
                      <span>•</span>
                      <span>Topic: {q.topic}</span>
                    </div>
                  </div>
                  <div className="text-right">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-bold ${
                      q.percentage >= 80
                        ? 'bg-emerald-100 text-emerald-700'
                        : q.percentage >= 50
                        ? 'bg-blue-100 text-brand-700'
                        : 'bg-rose-100 text-rose-700'
                    }`}>
                      {q.score}/{q.total_marks} ({q.percentage}%)
                    </span>
                    <p className="text-[10px] text-slate-400 mt-1">
                      {new Date(q.completed_at).toLocaleDateString()}
                    </p>
                  </div>
                </div>
              ))
            ) : (
              <div className="py-8 text-center text-slate-400">
                <HelpCircle className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                <p className="text-xs">No quizzes attempted yet. Test your knowledge!</p>
                <button
                  onClick={() => navigate('/quiz-generator')}
                  className="mt-3 px-3 py-1.5 text-xs font-semibold text-brand-600 bg-brand-50 rounded-lg hover:bg-brand-100"
                >
                  Create First Quiz
                </button>
              </div>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={() => navigate('/chat')}
          title="Chat with AI Tutor"
          aria-label="Chat with AI Tutor"
          className="group fixed bottom-6 right-6 z-30 w-14 h-14 rounded-full bg-gradient-to-tr from-brand-600 to-purpleBrand-600 text-white shadow-xl shadow-brand-700/30 flex items-center justify-center transition-transform hover:scale-105 active:scale-95 focus:outline-none focus:ring-4 focus:ring-brand-300"
        >
          <MessageCircle className="w-6 h-6" />
          <span className="absolute right-full mr-3 whitespace-nowrap rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white opacity-0 transition-opacity group-hover:opacity-100 pointer-events-none">
            Chat with AI Tutor
          </span>
        </button>
      </div>
    </div>
  );
}
