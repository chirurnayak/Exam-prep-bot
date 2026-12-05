import React, { useState, useEffect } from 'react';
import {
  Cpu,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Save,
  BookOpen
} from 'lucide-react';
import { settingsApi } from '../api/client';

const CLASSES = ['Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10', 'Class 11', 'Class 12'];
const RESPONSE_STYLES = [
  { id: 'fast', label: 'Fast Answer' },
  { id: 'simple', label: 'Simple Explanation' },
  { id: 'detailed', label: 'Detailed Explanation' },
  { id: 'exam-answer', label: 'Exam Answer' },
  { id: '2-mark', label: '2-Mark Answer' },
  { id: '5-mark', label: '5-Mark Answer' },
  { id: '10-mark', label: '10-Mark Answer' },
  { id: 'point-wise', label: 'Point-Wise Notes' },
  { id: 'examples', label: 'Examples & Analogies' },
];

export default function Settings({ onUpdateStudentInfo, geminiStatus, onGeminiStatusChange }) {
  const [studentName, setStudentName] = useState('Student');
  const [targetClass, setTargetClass] = useState('Class 10');
  const [defaultStyle, setDefaultStyle] = useState('detailed');
  const [educationLevel, setEducationLevel] = useState('School');
  const [university, setUniversity] = useState('');
  const [scheme, setScheme] = useState('');
  const [branch, setBranch] = useState('General');
  const [academicYear, setAcademicYear] = useState('');
  const [semester, setSemester] = useState('');
  const [subjects, setSubjects] = useState([]);
  const [subjectsText, setSubjectsText] = useState('');

  const [testingGemini, setTestingGemini] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState(null);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    try {
      const res = await settingsApi.get();
      const d = res.data;
      setStudentName(d.student_name);
      setTargetClass(d.target_class);
      setDefaultStyle(d.default_response_style);
      setEducationLevel(d.education_level || 'School');
      setUniversity(d.university || '');
      setScheme(d.scheme || '');
      setBranch(d.branch === 'General' && d.education_level === 'Engineering' ? 'Information Science and Engineering' : d.branch || 'General');
      setAcademicYear(d.academic_year || '');
      setSemester(d.semester || '');
      setSubjects(d.subjects || []);
      setSubjectsText((d.subjects || []).join(', '));
    } catch (err) {
      console.error(err);
      setLoadError(err.response?.data?.detail || err.message || 'Could not load your settings.');
    }
  };

  const handleTestGemini = async () => {
    setTestingGemini(true);
    setTestResult(null);
    try {
      const res = await settingsApi.testGemini();
      setTestResult(res.data);
      if (onGeminiStatusChange) onGeminiStatusChange(res.data);
    } catch (error) {
      const result = {
        connected: false,
        message: error.response?.data?.detail || error.message || 'Could not test the Gemini API connection.',
      };
      setTestResult(result);
      if (onGeminiStatusChange) onGeminiStatusChange(result);
    } finally {
      setTestingGemini(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaveMessage(null);
    try {
      const res = await settingsApi.update({
        student_name: studentName,
        default_response_style: defaultStyle,
        education_level: educationLevel,
        university: educationLevel === 'Engineering' ? 'VTU' : '',
        scheme,
        branch,
        academic_year: educationLevel === 'Engineering' ? academicYear : '',
        semester,
        subjects: educationLevel === 'Engineering'
          ? subjectsText.split(',').map((item) => item.trim()).filter(Boolean)
          : subjects,
        target_class: educationLevel === 'Engineering' ? academicYear : targetClass,
      });
      setSaveMessage({ type: 'success', text: 'Settings saved successfully!' });
      if (onUpdateStudentInfo) {
        onUpdateStudentInfo(res.data);
      }
    } catch (err) {
      setSaveMessage({
        type: 'error',
        text: err.response?.data?.detail || err.message || 'Failed to update settings.',
      });
    } finally {
      setSaving(false);
    }
  };

  const currentGeminiStatus = testResult || geminiStatus;
  const geminiChecking = currentGeminiStatus?.checking || currentGeminiStatus?.connected == null;

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">
          System & Profile Settings
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Customize your academic profile, Gemini AI connection, and default answer style.
        </p>
      </div>
      {loadError && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
          {loadError}
        </p>
      )}

      <form onSubmit={handleSave} className="space-y-6">
        {/* Student Profile Card */}
        <div className="premium-panel rounded-2xl p-6 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
            <BookOpen className="w-4 h-4 text-brand-600" />
            Student Academic Profile
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">Education Level</label>
              <select value={educationLevel} onChange={(e) => {
                const level = e.target.value;
                setEducationLevel(level);
                if (level === 'Engineering') {
                  setUniversity('VTU');
                  setBranch('Information Science and Engineering');
                  setAcademicYear('First Year');
                  setTargetClass('First Year');
                } else {
                  setUniversity('');
                  setScheme('');
                  setBranch('General');
                  setAcademicYear('');
                  setSemester('');
                  setTargetClass('Class 10');
                }
              }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs">
                <option>School</option>
                <option>Engineering</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Student Name
              </label>
              <input
                type="text"
                value={studentName}
                onChange={(e) => setStudentName(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
              />
            </div>

            {educationLevel === 'School' && <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                NCERT Class
              </label>
              <select
                value={targetClass}
                onChange={(e) => setTargetClass(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
              >
                {CLASSES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>}

            {educationLevel === 'Engineering' && <>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">University / Curriculum</label>
                <select value="VTU" onChange={() => setUniversity('VTU')} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"><option value="VTU">Visvesvaraya Technological University (VTU)</option></select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">VTU Scheme (from official syllabus)</label>
                <input required value={scheme} onChange={(e) => setScheme(e.target.value)} placeholder="Enter scheme exactly as shown in VTU syllabus" className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Branch</label>
                <input required value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="ISE or another verified VTU branch" className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Engineering Year</label>
                <select required value={academicYear} onChange={(e) => {
                  setAcademicYear(e.target.value);
                  setTargetClass(e.target.value);
                  const yearSemesters = { 'First Year': ['1', '2'], 'Second Year': ['3', '4'], 'Third Year': ['5', '6'], 'Fourth Year': ['7', '8'] };
                  if (!yearSemesters[e.target.value]?.includes(semester)) setSemester('');
                }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs">
                  <option value="">Select year</option>
                  {['First Year', 'Second Year', 'Third Year', 'Fourth Year'].map((value) => <option key={value}>{value}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Semester</label>
                <select required value={semester} onChange={(e) => setSemester(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs">
                  <option value="">Select semester</option>
                  {({ 'First Year': ['1', '2'], 'Second Year': ['3', '4'], 'Third Year': ['5', '6'], 'Fourth Year': ['7', '8'] }[academicYear] || []).map((value) => <option key={value} value={value}>Semester {value}</option>)}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Subjects from your verified VTU syllabus</label>
                <input value={subjectsText} onChange={(e) => setSubjectsText(e.target.value)} placeholder="Enter exact subject names, separated by commas" className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs" />
              </div>
            </>}

          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Default Answering Style Preference
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {RESPONSE_STYLES.map((st) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => setDefaultStyle(st.id)}
                  className={`p-2.5 rounded-xl text-xs font-medium border text-left transition-all ${
                    defaultStyle === st.id
                      ? 'bg-brand-50 border-brand-500 text-brand-700 shadow-xs font-semibold'
                      : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {st.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Gemini Configuration Card */}
        <div className="premium-panel rounded-2xl p-6 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
            <Cpu className="w-4 h-4 text-brand-600" />
            Google Gemini AI Configuration
          </h3>

          <p className="text-xs text-slate-500 leading-relaxed">
            ExamMate AI uses Google Gemini for tutoring and PDF-grounded quiz generation. Your API key stays in the backend environment and is never sent to this page.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <span className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">AI Provider</span>
              <span className="mt-1 block text-sm font-semibold text-slate-800">Google Gemini</span>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <span className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">Model</span>
              <span className="mt-1 block text-sm font-semibold text-slate-800">Gemini Flash</span>
              <span className="text-[11px] text-slate-500">{geminiStatus?.model || 'Configured by GEMINI_MODEL'}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${
              currentGeminiStatus?.connected
                ? 'bg-emerald-50 text-emerald-700'
                : geminiChecking
                  ? 'bg-slate-50 text-slate-600'
                  : 'bg-rose-50 text-rose-700'
            }`}>
              {geminiChecking
                ? <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                : currentGeminiStatus?.connected
                ? <CheckCircle2 className="w-3.5 h-3.5" />
                : <AlertCircle className="w-3.5 h-3.5" />}
              API status: {geminiChecking ? 'Checking...' : currentGeminiStatus?.connected ? 'Connected' : 'Disconnected'}
            </span>
            <button
              type="button"
              onClick={handleTestGemini}
              disabled={testingGemini}
              className="px-3.5 py-2 rounded-xl bg-[#303030] hover:bg-[#3A3A3A] disabled:opacity-60 text-white text-xs font-semibold transition-colors flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${testingGemini ? 'animate-spin' : ''}`} />
              {testingGemini ? 'Testing...' : 'Test Gemini Connection'}
            </button>
          </div>

          {currentGeminiStatus?.message && (
            <div
              className={`p-3 rounded-xl text-xs flex items-start gap-2.5 ${
                currentGeminiStatus.connected
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : geminiChecking
                    ? 'bg-slate-50 text-slate-700 border border-slate-200'
                    : 'bg-rose-50 text-rose-800 border border-rose-200'
              }`}
            >
              {geminiChecking ? (
                <RefreshCw className="w-4 h-4 text-slate-500 shrink-0 mt-0.5 animate-spin" />
              ) : currentGeminiStatus.connected ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              ) : (
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              )}
              <div>
                <strong className="font-semibold block">
                  {geminiChecking
                    ? 'Checking Gemini connection'
                    : currentGeminiStatus.connected
                      ? 'Gemini connection successful'
                      : 'Gemini connection unavailable'}
                </strong>
                <p className="mt-0.5 leading-relaxed">{currentGeminiStatus.message}</p>
              </div>
            </div>
          )}

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-2">
            <h4 className="font-bold text-slate-900 flex items-center gap-1.5">
              <Cpu className="w-4 h-4 text-brand-600" />
              Configure the Gemini API key on the backend
            </h4>
            <p className="text-slate-600 leading-relaxed">
              Add your Google AI Studio API key to <code>backend/.env</code>, then restart the backend. Do not paste the key here or include the file in source control.
            </p>
            <div className="bg-slate-900 text-slate-100 p-2.5 rounded-lg font-mono text-[11px]">
              GEMINI_API_KEY=your_api_key_here<br />
              GEMINI_MODEL=gemini-3.5-flash-lite
            </div>
            <p className="text-[11px] text-slate-500">
              The model is selected on the backend. The API key is never returned to the browser or stored in browser storage.
            </p>
          </div>
        </div>

        {/* Save button and feedback */}
        {saveMessage && (
          <div
            className={`p-3 rounded-xl text-xs flex items-center gap-2 ${
              saveMessage.type === 'success'
                ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                : 'bg-rose-50 text-rose-800 border border-rose-200'
            }`}
          >
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>{saveMessage.text}</span>
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="px-6 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-semibold text-xs shadow-xs transition-colors flex items-center gap-2"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
        </div>
      </form>
    </div>
  );
}
