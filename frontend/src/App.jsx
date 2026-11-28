import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Dashboard from './pages/Dashboard';
import Chatbot from './pages/Chatbot';
import StudyMaterials from './pages/StudyMaterials';
import QuizGenerator from './pages/QuizGenerator';
import QuizHistory from './pages/QuizHistory';
import Settings from './pages/Settings';
import StudyPlanner from './pages/StudyPlanner';
import Timetable from './pages/Timetable';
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
  const [ollamaStatus, setOllamaStatus] = useState({
    connected: false,
    message: 'Checking local engine...',
  });

  const fetchGlobalSettings = async () => {
    try {
      const res = await settingsApi.get();
      setStudentInfo({
        student_name: res.data.student_name,
        target_class: res.data.target_class,
        favorite_subject: res.data.favorite_subject,
        education_level: res.data.education_level,
        university: res.data.university,
        scheme: res.data.scheme,
        branch: res.data.branch,
        academic_year: res.data.academic_year,
        semester: res.data.semester,
        subjects: res.data.subjects,
      });
      setOllamaStatus(res.data.ollama_status || { connected: false });
    } catch (err) {
      console.error(err);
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
          subtitle: 'Welcome to ExamMate AI – School Examination Assistant',
        };
      case '/chat':
        return {
          title: 'AI Exam Tutor Chatbot',
          subtitle: 'Ask academic questions, request 2-mark/5-mark answers & learn from PDFs',
        };
      case '/materials':
        return {
          title: 'My Study Materials',
          subtitle: 'Upload, manage, and index PDF textbooks with ChromaDB',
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
      case '/settings':
        return {
          title: 'System & Profile Settings',
          subtitle: 'Configure local Ollama connection, student grade, and defaults',
        };
      case '/planner':
        return { title: 'AI Study Planner', subtitle: 'Personalized exam preparation and adaptive study tasks' };
      case '/timetable':
        return { title: 'Weekly Timetable', subtitle: 'Plan, reschedule, and complete study sessions' };
      default:
        return {
          title: 'ExamMate AI',
          subtitle: 'School Examination Assistant',
        };
    }
  };

  const meta = getPageMeta();

  return (
    <div className="min-h-screen bg-slate-50 flex">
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
          ollamaStatus={ollamaStatus}
          onRefreshStatus={fetchGlobalSettings}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
          <Routes>
            <Route
              path="/"
              element={
                <Dashboard
                  studentInfo={studentInfo}
                  ollamaStatus={ollamaStatus}
                />
              }
            />
            <Route
              path="/chat"
              element={<Chatbot studentInfo={studentInfo} />}
            />
            <Route path="/materials" element={<StudyMaterials studentInfo={studentInfo} />} />
            <Route
              path="/quiz-generator"
              element={<QuizGenerator studentInfo={studentInfo} />}
            />
            <Route path="/quiz-history" element={<QuizHistory />} />
            <Route
              path="/settings"
              element={
                <Settings
                  onUpdateStudentInfo={setStudentInfo}
                  ollamaStatus={ollamaStatus}
                  onRefreshStatus={fetchGlobalSettings}
                />
              }
            />
            <Route path="/planner" element={<StudyPlanner studentInfo={studentInfo} />} />
            <Route path="/timetable" element={<Timetable />} />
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
