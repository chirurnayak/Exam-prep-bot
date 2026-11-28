import React, { useState, useEffect } from 'react';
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
  Clock,
  Check,
  AlertCircle
} from 'lucide-react';
import { quizApi, documentsApi } from '../api/client';

const NCERT_SUBJECTS = ['Mathematics', 'Science', 'English', 'Social Science', 'Physics', 'Chemistry', 'Biology', 'Accountancy', 'Business Studies', 'Economics', 'History', 'Geography', 'Political Science', 'Computer Science', 'Informatics Practices'];
const DIFFICULTIES = ['Easy', 'Medium', 'Hard'];

export default function QuizGenerator({ studentInfo }) {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const preSelectedDocId = searchParams.get('doc');

  const [documents, setDocuments] = useState([]);
  const [topic, setTopic] = useState('');
  const [subject, setSubject] = useState(studentInfo?.favorite_subject || '');
  const [classGrade, setClassGrade] = useState(studentInfo?.target_class || 'Class 10');
  const [difficulty, setDifficulty] = useState('Medium');
  const [questionCount, setQuestionCount] = useState(5);
  const [questionType, setQuestionType] = useState('mcq');
  const [selectedDocId, setSelectedDocId] = useState(preSelectedDocId || '');

  // Active quiz state
  const [generating, setGenerating] = useState(false);
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [currentQIndex, setCurrentQIndex] = useState(0);
  const [userAnswers, setUserAnswers] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [quizResult, setQuizResult] = useState(null);
  const isEngineering = studentInfo?.education_level === 'Engineering';
  const scopedDocuments = documents.filter((document) => {
    if (document.education_level !== studentInfo?.education_level) return false;
    if (!isEngineering) return document.class_grade === classGrade;
    return document.university === studentInfo?.university
      && document.scheme === studentInfo?.scheme
      && document.branch === studentInfo?.branch
      && document.academic_year === studentInfo?.academic_year
      && document.semester === studentInfo?.semester;
  });
  const availableSubjects = isEngineering
    ? [...new Set([...(studentInfo?.subjects || []), ...scopedDocuments.map((document) => document.subject)])].filter(Boolean)
    : NCERT_SUBJECTS;

  useEffect(() => {
    if (availableSubjects.length && !availableSubjects.includes(subject)) setSubject(availableSubjects[0]);
    if (!availableSubjects.length) setSubject('');
  }, [availableSubjects.join('|')]);

  useEffect(() => {
    if (!isEngineering) setClassGrade(studentInfo?.target_class || 'Class 10');
  }, [isEngineering, studentInfo?.target_class]);

  useEffect(() => {
    documentsApi.list().then((res) => setDocuments(res.data)).catch(console.error);
  }, []);

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!topic.trim()) {
      alert('Please enter a topic for the quiz.');
      return;
    }
    if (isEngineering && !scopedDocuments.some((document) => String(document.id) === selectedDocId && document.subject === subject)) {
      alert('Select VTU material matching the selected subject and curriculum scope.');
      return;
    }

    setGenerating(true);
    setQuizResult(null);
    setUserAnswers({});
    setCurrentQIndex(0);

    try {
      const res = await quizApi.generate({
        topic: topic.trim(),
        subject,
        class_grade: isEngineering ? studentInfo.academic_year : classGrade,
        difficulty,
        question_count: Number(questionCount),
        document_id: selectedDocId ? Number(selectedDocId) : null,
        question_type: questionType,
        education_level: studentInfo?.education_level || 'School',
        university: studentInfo?.university || '',
        scheme: studentInfo?.scheme || '',
        branch: studentInfo?.branch || 'General',
        academic_year: studentInfo?.academic_year || '',
        semester: studentInfo?.semester || '',
      });
      setActiveQuiz(res.data);
    } catch (err) {
      console.error(err);
      alert('Failed to generate quiz. Please check backend connection.');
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
      alert('Failed to submit quiz.');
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
          Generate custom academic quizzes on any chapter or syllabus topic. Get instant grading and comprehensive tutor explanations for incorrect answers.
        </p>
      </div>

      {/* 1. Configuration & Generation Card */}
      {!activeQuiz && !quizResult && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
            <Sparkles className="w-4 h-4 text-brand-600" />
            Configure Your Practice Quiz
          </h3>

          <form onSubmit={handleGenerate} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Topic or Chapter Name <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g., Photosynthesis, Newton's Laws of Motion, Quadratic Equations..."
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs text-slate-800 placeholder-slate-400 focus:bg-white focus:ring-1 focus:ring-brand-500"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {isEngineering ? 'VTU Subject (from verified syllabus/material)' : 'NCERT Subject'}
                </label>
                <select
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  disabled={isEngineering && availableSubjects.length === 0}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500"
                >
                  {availableSubjects.length === 0 && <option value="">Upload / configure VTU subject</option>}
                  {availableSubjects.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>

              {!isEngineering && <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  NCERT Class
                </label>
                <select
                  value={classGrade}
                  onChange={(e) => setClassGrade(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500"
                >
                  {['Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10', 'Class 11', 'Class 12'].map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>}

              {isEngineering && <div className="sm:col-span-2 p-3 rounded-xl bg-indigo-50 border border-indigo-100 text-xs text-indigo-900">
                VTU · {studentInfo?.scheme || 'Scheme unset'} · {studentInfo?.branch} · {studentInfo?.academic_year} · Semester {studentInfo?.semester}
              </div>}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Difficulty
                </label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500"
                >
                  {DIFFICULTIES.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Number of Questions
                </label>
                <div className="flex items-center gap-3">
                  {[5, 10, 15, 20].map((num) => (
                    <button
                      key={num}
                      type="button"
                      onClick={() => setQuestionCount(num)}
                      className={`flex-1 py-2 rounded-xl text-xs font-semibold border transition-all ${
                        questionCount === num
                          ? 'bg-brand-50 border-brand-500 text-brand-700 shadow-xs'
                          : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {num} Questions
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Question Type</label>
                <select value={questionType} onChange={(e) => setQuestionType(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs">
                  <option value="mcq">Multiple Choice</option>
                  <option value="true_false">True / False</option>
                  <option value="fill_blank">Fill in the blanks</option>
                  <option value="short_answer">Short answer</option>
                  <option value="numerical">Numerical</option>
                  <option value="programming">Programming</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {isEngineering ? 'Required VTU syllabus / subject material' : 'Optional NCERT Grounding Material'}
                </label>
                <select
                  value={selectedDocId}
                  onChange={(e) => setSelectedDocId(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 focus:bg-white focus:ring-1 focus:ring-brand-500 truncate"
                >
                  <option value="">{isEngineering ? 'Select VTU material' : 'NCERT curriculum (no selected PDF)'}</option>
                  {scopedDocuments.filter((document) => !isEngineering || document.subject === subject).map((d) => (
                    <option key={d.id} value={d.id}>
                      📄 {d.filename} ({d.subject})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="submit"
                disabled={generating || !topic.trim() || (isEngineering && (!subject || !scopedDocuments.some((document) => String(document.id) === selectedDocId && document.subject === subject)))}
                className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-brand-600 to-purpleBrand-600 hover:opacity-95 disabled:opacity-40 text-white font-semibold text-xs shadow-md shadow-brand-500/20 transition-all flex items-center gap-2"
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
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6 space-y-6">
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
                className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-xs font-semibold shadow-xs flex items-center gap-1.5 transition-colors"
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
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6 text-center">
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
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6 space-y-5">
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
