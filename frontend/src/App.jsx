import React, { useState, useEffect, useRef, useCallback } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Dashboard from './pages/Dashboard';
import Chatbot from './pages/Chatbot';
import QuizGenerator from './pages/QuizGenerator';
import QuizHistory from './pages/QuizHistory';
import Examinations from './pages/Examinations';
import Settings from './pages/Settings';
import AuthPage from './pages/AuthPage';
import { authApi, settingsApi } from './api/client';

function AppContent() {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [auth, setAuth] = useState({ loading: true, user: null, error: '' });
  const [geminiStatus, setGeminiStatus] = useState({
    connected: null,
    checking: true,
    message: 'Checking Gemini API connection...',
  });
  const geminiStatusCheckedAt = useRef(0);
  const geminiStatusRequest = useRef(null);
  const [signOutError, setSignOutError] = useState('');
  const [authNotice, setAuthNotice] = useState('');
  const [studentInfo, setStudentInfo] = useState({
    student_name: 'Student',
    target_class: 'Class 10',
    favorite_subject: 'Science',
    education_level: 'School',
    university: '',
    scheme: '',
    branch: 'General',
    academic_year: '',
    semester: '',
    subjects: [],
  });
  const fetchGlobalSettings = async () => {
    try {
      const settings = await settingsApi.get();
      setStudentInfo({
        student_name: settings.data.student_name,
        target_class: settings.data.target_class,
        favorite_subject: settings.data.favorite_subject,
        education_level: settings.data.education_level,
        university: settings.data.university,
        scheme: settings.data.scheme,
        branch: settings.data.branch,
        academic_year: settings.data.academic_year,
        semester: settings.data.semester,
        subjects: settings.data.subjects,
      });
    } catch (err) {
      console.error(err);
    }
  };

  const refreshGeminiStatus = useCallback(async () => {
    if (geminiStatusRequest.current) return geminiStatusRequest.current;

    setGeminiStatus((status) => ({ ...status, checking: true }));
    const request = settingsApi.testGemini()
      .then((connection) => {
        geminiStatusCheckedAt.current = Date.now();
        setGeminiStatus({ ...connection.data, checking: false });
      })
      .catch((err) => {
        console.error(err);
        geminiStatusCheckedAt.current = Date.now();
        setGeminiStatus({
          connected: false,
          checking: false,
          message: err.response?.data?.detail || 'Could not check the Gemini API connection.',
        });
      })
      .finally(() => {
        geminiStatusRequest.current = null;
      });
    geminiStatusRequest.current = request;
    return request;
  }, []);

  useEffect(() => {
    authApi.me()
      .then((response) => {
        setAuth({ loading: false, user: response.data, error: '' });
        fetchGlobalSettings();
      })
      .catch((err) => {
        if (err.response?.status === 401) {
          setAuth({ loading: false, user: null, error: '' });
        } else {
          setAuth({
            loading: false,
            user: null,
            error: err.response?.data?.detail || err.message || 'Could not connect to the service.',
          });
        }
      });
  }, []);

  useEffect(() => {
    if (!auth.user) return undefined;

    const refreshIfStale = () => {
      if (
        document.visibilityState === 'visible'
        && Date.now() - geminiStatusCheckedAt.current >= 60000
      ) {
        refreshGeminiStatus();
      }
    };
    const refreshOnReconnect = () => refreshGeminiStatus();

    refreshGeminiStatus();
    window.addEventListener('focus', refreshIfStale);
    window.addEventListener('online', refreshOnReconnect);
    document.addEventListener('visibilitychange', refreshIfStale);
    return () => {
      window.removeEventListener('focus', refreshIfStale);
      window.removeEventListener('online', refreshOnReconnect);
      document.removeEventListener('visibilitychange', refreshIfStale);
    };
  }, [auth.user, refreshGeminiStatus]);

  useEffect(() => {
    if (!authNotice) return undefined;
    const timer = window.setTimeout(() => setAuthNotice(''), 4500);
    return () => window.clearTimeout(timer);
  }, [authNotice]);

  const handleSignOut = async () => {
    setSignOutError('');
    try {
      await authApi.signOut();
      setAuth({ loading: false, user: null, error: '' });
    } catch (err) {
      console.error(err);
      setSignOutError('Could not sign out. Please try again.');
    }
  };

  if (auth.loading) {
    return <div className="min-h-screen bg-[#F1F1F1] flex items-center justify-center text-slate-600">Loading your workspace...</div>;
  }
  if (!auth.user) {
    return (
      <>
        {auth.error && (
          <div role="alert" className="fixed top-3 left-1/2 z-10 -translate-x-1/2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-700 shadow">
            {auth.error}
          </div>
        )}
        <AuthPage
          key={location.pathname}
          onAuthenticated={(user) => {
            setAuth({ loading: false, user, error: '' });
            setAuthNotice(`Welcome back, ${user.full_name || user.email}.`);
            fetchGlobalSettings();
          }}
        />
      </>
    );
  }

  const getPageMeta = () => {
    switch (location.pathname) {
      case '/':
        return {
          title: 'Academic Dashboard',
          subtitle: 'Welcome to ExamMate AI – Examination Assistant',
        };
      case '/chat':
        return {
          title: 'AI Exam Tutor Chatbot',
          subtitle: 'Ask academic questions, request 2-mark/5-mark answers & learn from PDFs',
        };
      case '/quiz-generator':
        return {
          title: 'AI Quiz Generator',
          subtitle: 'Create customized practice tests & receive instant scoring feedback',
        };
      case '/quiz-history':
        return {
          title: 'Quiz Performance & History',
          subtitle: 'Review past scores, grading metrics, and tutor explanations',
        };
      case '/examinations':
        return {
          title: 'Examinations & Mock Tests',
          subtitle: 'Create timed exams, track progress, and review submitted answers',
        };
      case '/settings':
        return {
          title: 'System & Profile Settings',
          subtitle: 'Configure your student profile, Gemini AI, and answer preferences',
        };
      default:
        return {
          title: 'ExamMate AI',
          subtitle: 'Examination Assistant',
        };
    }
  };

  const meta = getPageMeta();

  return (
    <div className="min-h-screen bg-[#F1F1F1] flex">
      {/* Sidebar Navigation */}
      <Sidebar
        mobileOpen={mobileOpen}
        setMobileOpen={setMobileOpen}
        user={auth.user}
        studentInfo={studentInfo}
        onSignOut={handleSignOut}
        signOutError={signOutError}
      />

      {/* Main App Container */}
      <div className="flex-1 lg:pl-64 flex flex-col min-h-screen">
        <Header
          title={meta.title}
          subtitle={meta.subtitle}
          onToggleMobile={() => setMobileOpen(!mobileOpen)}
          geminiStatus={geminiStatus}
          onRefreshStatus={refreshGeminiStatus}
          user={auth.user}
          onSignOut={handleSignOut}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
          {authNotice && (
            <p role="status" className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              {authNotice}
            </p>
          )}
          <Routes>
            <Route
              path="/"
              element={
                <Dashboard
                  studentInfo={studentInfo}
                  geminiStatus={geminiStatus}
                />
              }
            />
            <Route
              path="/chat"
              element={<Chatbot studentInfo={studentInfo} />}
            />
            <Route
              path="/quiz-generator"
              element={<QuizGenerator studentInfo={studentInfo} />}
            />
            <Route path="/quiz-history" element={<QuizHistory />} />
            <Route
              path="/examinations"
              element={<Examinations studentInfo={studentInfo} />}
            />
            <Route
              path="/settings"
              element={
                <Settings
                  onUpdateStudentInfo={setStudentInfo}
                  geminiStatus={geminiStatus}
                  onGeminiStatusChange={setGeminiStatus}
                />
              }
            />
            <Route path="/materials" element={<Navigate to="/chat" replace />} />
            <Route path="/planner" element={<Navigate to="/chat" replace />} />
            <Route path="/timetable" element={<Navigate to="/chat" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Router>
      <AppContent />
    </Router>
  );
}
