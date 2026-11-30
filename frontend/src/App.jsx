import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Dashboard from './pages/Dashboard';
import Chatbot from './pages/Chatbot';
import QuizGenerator from './pages/QuizGenerator';
import QuizHistory from './pages/QuizHistory';
import Examinations from './pages/Examinations';
import Settings from './pages/Settings';
import { settingsApi } from './api/client';

function AppContent() {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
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
  const [geminiStatus, setGeminiStatus] = useState({
    connected: false,
    message: 'Checking Gemini API connection...',
  });

  const fetchGlobalSettings = async () => {
    try {
      const [settings, connection] = await Promise.all([
        settingsApi.get(),
        settingsApi.testGemini(),
      ]);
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
      setGeminiStatus(connection.data);
    } catch (err) {
      console.error(err);
      setGeminiStatus({
        connected: false,
        message: err.response?.data?.detail || 'Could not check the Gemini API connection.',
      });
    }
  };

  useEffect(() => {
    fetchGlobalSettings();
  }, []);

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
        studentInfo={studentInfo}
      />

      {/* Main App Container */}
      <div className="flex-1 lg:pl-64 flex flex-col min-h-screen">
        <Header
          title={meta.title}
          subtitle={meta.subtitle}
          onToggleMobile={() => setMobileOpen(!mobileOpen)}
          geminiStatus={geminiStatus}
          onRefreshStatus={fetchGlobalSettings}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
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
