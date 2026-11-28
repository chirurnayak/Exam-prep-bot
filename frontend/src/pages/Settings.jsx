import React, { useState, useEffect } from 'react';
import {
  Settings as SettingsIcon,
  Cpu,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Save,
  BookOpen,
  Terminal,
  HelpCircle,
  Sparkles
} from 'lucide-react';
import { settingsApi } from '../api/client';

const CLASSES = ['Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10', 'Class 11', 'Class 12'];
const SUBJECTS = ['Science', 'Mathematics', 'Social Science', 'English', 'Physics', 'Chemistry', 'Biology', 'Data Structures and Algorithms', 'Database Management Systems', 'Operating Systems', 'Computer Networks', 'Artificial Intelligence', 'Machine Learning', 'General'];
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

export default function Settings({ onUpdateStudentInfo, ollamaStatus, onRefreshStatus }) {
  const [studentName, setStudentName] = useState('Student');
  const [targetClass, setTargetClass] = useState('Class 10');
  const [favoriteSubject, setFavoriteSubject] = useState('Science');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [selectedModel, setSelectedModel] = useState('qwen2.5:3b');
  const [defaultStyle, setDefaultStyle] = useState('detailed');
  const [educationLevel, setEducationLevel] = useState('School');
  const [university, setUniversity] = useState('');
  const [scheme, setScheme] = useState('');
  const [branch, setBranch] = useState('General');
  const [academicYear, setAcademicYear] = useState('');
  const [semester, setSemester] = useState('');
  const [subjects, setSubjects] = useState([]);
  const [subjectsText, setSubjectsText] = useState('');

  const [testingOllama, setTestingOllama] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [availableModels, setAvailableModels] = useState([]);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState(null);

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    try {
      const res = await settingsApi.get();
      const d = res.data;
      setStudentName(d.student_name);
      setTargetClass(d.target_class);
      setFavoriteSubject(d.favorite_subject);
      setOllamaUrl(d.ollama_url);
      setSelectedModel(d.selected_model || 'qwen2.5:3b');
      setDefaultStyle(d.default_response_style);
      setEducationLevel(d.education_level || 'School');
      setUniversity(d.university || '');
      setScheme(d.scheme || '');
      setBranch(d.branch === 'General' && d.education_level === 'Engineering' ? 'Information Science and Engineering' : d.branch || 'General');
      setAcademicYear(d.academic_year || '');
      setSemester(d.semester || '');
      setSubjects(d.subjects || []);
      setSubjectsText((d.subjects || []).join(', '));
      if (d.ollama_status?.models) {
        setAvailableModels(d.ollama_status.models);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleTestOllama = async () => {
    setTestingOllama(true);
    setTestResult(null);
    try {
      const res = await settingsApi.testOllama(ollamaUrl);
      setTestResult(res.data);
      if (res.data.models && res.data.models.length > 0) {
        setAvailableModels(res.data.models);
        if (!res.data.models.includes(selectedModel)) {
          setSelectedModel(res.data.models[0]);
        }
      }
      if (onRefreshStatus) onRefreshStatus();
    } catch (err) {
      setTestResult({
        connected: false,
        message: 'Could not connect to Ollama server at this address.',
      });
    } finally {
      setTestingOllama(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaveMessage(null);
    try {
      const res = await settingsApi.update({
        student_name: studentName,
        favorite_subject: favoriteSubject,
        ollama_url: ollamaUrl,
        selected_model: selectedModel,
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
      setSaveMessage({ type: 'error', text: 'Failed to update settings.' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">
          System & Profile Settings
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Customize your school grade, subjects, default answering style, and local Ollama model connection.
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Student Profile Card */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6 space-y-4">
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
                  setFavoriteSubject('');
                } else {
                  setUniversity('');
                  setScheme('');
                  setBranch('General');
                  setAcademicYear('');
                  setSemester('');
                  setTargetClass('Class 10');
                  setFavoriteSubject('Science');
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

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                {educationLevel === 'Engineering' ? 'Primary VTU Subject' : 'Primary NCERT Subject'}
              </label>
              {educationLevel === 'School' ? <select
                value={favoriteSubject}
                onChange={(e) => setFavoriteSubject(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
              >
                {SUBJECTS.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select> : <select required value={favoriteSubject} onChange={(e) => setFavoriteSubject(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs">
                <option value="">Select an entered subject</option>
                {subjectsText.split(',').map((item) => item.trim()).filter(Boolean).map((value) => <option key={value}>{value}</option>)}
              </select>}
            </div>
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

        {/* Ollama Configuration Card */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-3">
            <Cpu className="w-4 h-4 text-purpleBrand-600" />
            Local Ollama AI Engine Configuration
          </h3>

          <p className="text-xs text-slate-500 leading-relaxed">
            All AI responses run 100% locally and privately through open-source models in Ollama. No student data, questions, or PDFs are sent to external services.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Ollama Server Endpoint URL
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={ollamaUrl}
                  onChange={(e) => setOllamaUrl(e.target.value)}
                  placeholder="http://localhost:11434"
                  className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-mono text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
                />
                <button
                  type="button"
                  onClick={handleTestOllama}
                  disabled={testingOllama}
                  className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors flex items-center gap-1.5 shrink-0"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${testingOllama ? 'animate-spin' : ''}`} />
                  Test
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Select Local Model
              </label>
              {availableModels.length > 0 ? (
                <select
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
                >
                  {availableModels.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              ) : (
                <input
                  type="text"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  placeholder="qwen2.5:3b"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 focus:bg-white focus:ring-1 focus:ring-brand-500"
                />
              )}
            </div>
          </div>

          {/* Test connection status result */}
          {testResult && (
            <div
              className={`p-3 rounded-xl text-xs flex items-start gap-2.5 ${
                testResult.connected
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : 'bg-amber-50 text-amber-800 border border-amber-200'
              }`}
            >
              {testResult.connected ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              ) : (
                <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              )}
              <div>
                <strong className="font-semibold block">
                  {testResult.connected ? 'Ollama Connection Successful!' : 'Connection Warning'}
                </strong>
                <p className="mt-0.5 leading-relaxed">{testResult.message}</p>
                {testResult.models && testResult.models.length > 0 && (
                  <p className="mt-1 font-mono text-[11px]">
                    Available models: {testResult.models.join(', ')}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* How to run Ollama locally guide */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-2">
            <h4 className="font-bold text-slate-900 flex items-center gap-1.5">
              <Terminal className="w-4 h-4 text-brand-600" />
              How to install and run Ollama locally:
            </h4>
            <ol className="list-decimal pl-5 space-y-1 text-slate-600 leading-relaxed">
              <li>
                Download and install Ollama from{' '}
                <a
                  href="https://ollama.com"
                  target="_blank"
                  rel="noreferrer"
                  className="text-brand-600 font-semibold underline"
                >
                  ollama.com
                </a>
              </li>
              <li>Open your terminal and pull a fast open-source model:</li>
            </ol>
            <div className="bg-slate-900 text-slate-100 p-2.5 rounded-lg font-mono text-[11px] select-all">
              ollama run qwen2.5:3b
            </div>
            <p className="text-[11px] text-slate-500">
              Recommended model: <code>qwen2.5:3b</code> (about 2 GB; first startup downloads it).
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
