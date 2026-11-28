import React, { useEffect, useState } from 'react';
import { CalendarDays, Plus, CheckCircle2, Circle, RefreshCw, Trash2 } from 'lucide-react';
import { documentsApi, studyPlannerApi, timetableApi } from '../api/client';

export default function StudyPlanner({ studentInfo }) {
  const [plans, setPlans] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [form, setForm] = useState({
    title: 'My Examination Study Plan',
    subjects: '',
    daily_hours: 3,
    preferred_times: '18:00,20:00',
    difficult_subjects: '',
    remaining_topics: '',
    target_score: 80,
  });
  const [vtuSubject, setVtuSubject] = useState('');
  const [documentId, setDocumentId] = useState('');
  const isEngineering = studentInfo?.education_level === 'Engineering';
  const scopedDocuments = documents.filter((document) => {
    if (document.education_level !== studentInfo?.education_level) return false;
    if (!isEngineering) return document.class_grade === (studentInfo?.target_class || 'Class 10');
    return document.university === studentInfo?.university
      && document.scheme === studentInfo?.scheme
      && document.branch === studentInfo?.branch
      && document.academic_year === studentInfo?.academic_year
      && document.semester === studentInfo?.semester;
  });
  const vtuSubjects = [...new Set([...(studentInfo?.subjects || []), ...scopedDocuments.map((document) => document.subject)])].filter(Boolean);
  const schoolSubjects = form.subjects.split(',').map((item) => item.trim()).filter(Boolean);
  const matchingDocuments = isEngineering
    ? scopedDocuments.filter((document) => document.subject === vtuSubject)
    : scopedDocuments.filter((document) => schoolSubjects.length === 1 && document.subject === schoolSubjects[0]);

  const load = async () => {
    try {
      const res = await studyPlannerApi.list();
      setPlans(res.data);
      if (res.data.length && !selected) setSelected(res.data[0]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);
  useEffect(() => {
    documentsApi.list().then((res) => setDocuments(res.data)).catch((error) => {
      console.error('Failed to load study materials for planning.', error);
    });
  }, []);
  useEffect(() => {
    if (!isEngineering) {
      if (!form.subjects && studentInfo?.favorite_subject) {
        setForm((current) => ({ ...current, subjects: studentInfo.favorite_subject }));
      }
      return;
    }
    if (vtuSubjects.length && !vtuSubjects.includes(vtuSubject)) setVtuSubject(vtuSubjects[0]);
    if (!vtuSubjects.length) setVtuSubject('');
  }, [isEngineering, studentInfo?.favorite_subject, vtuSubjects.join('|')]);
  useEffect(() => {
    if (isEngineering && matchingDocuments.length && !matchingDocuments.some((document) => String(document.id) === documentId)) {
      setDocumentId(String(matchingDocuments[0].id));
    } else if (!isEngineering && documentId && !matchingDocuments.some((document) => String(document.id) === documentId)) {
      setDocumentId('');
    } else if (isEngineering && !matchingDocuments.length) {
      setDocumentId('');
    }
  }, [isEngineering, vtuSubject, documentId, matchingDocuments.map((document) => document.id).join('|')]);

  const generate = async (event) => {
    event.preventDefault();
    setGenerating(true);
    try {
      const subjects = isEngineering ? [vtuSubject].filter(Boolean) : form.subjects.split(',').map((item) => item.trim()).filter(Boolean);
      if (isEngineering && (!vtuSubject || !documentId || !form.remaining_topics.trim())) {
        alert('Select a VTU subject and matching material, then enter topics from that material.');
        return;
      }
      const res = await studyPlannerApi.generate({
        title: form.title,
        education_level: studentInfo?.education_level || 'School',
        class_grade: studentInfo?.target_class || 'Class 10',
        university: studentInfo?.university || '',
        scheme: studentInfo?.scheme || '',
        branch: studentInfo?.branch || 'General',
        academic_year: studentInfo?.academic_year || '',
        semester: studentInfo?.semester || '',
        document_id: documentId ? Number(documentId) : null,
        subjects,
        examination_dates: Object.fromEntries(subjects.map((subject, index) => [subject, new Date(Date.now() + (14 + index * 7) * 86400000).toISOString().slice(0, 10)])),
        daily_hours: Number(form.daily_hours),
        preferred_times: form.preferred_times.split(',').map((item) => item.trim()).filter(Boolean),
        preparation_level: 'Intermediate',
        difficult_subjects: form.difficult_subjects.split(',').map((item) => item.trim()).filter(Boolean),
        remaining_topics: form.remaining_topics.split(',').map((item) => item.trim()).filter(Boolean),
        target_score: Number(form.target_score),
      });
      setSelected(res.data);
      await load();
    } catch (error) {
      alert(error.response?.data?.detail || 'Failed to generate the study plan.');
    } finally {
      setGenerating(false);
    }
  };

  const updateTask = async (taskId, status) => {
    const res = await studyPlannerApi.updateTask(taskId, { status });
    setSelected(res.data);
    await load();
  };

  const convertToTimetable = async () => {
    if (!selected) return;
    try {
      await timetableApi.fromPlan(selected.id);
      alert('Study plan tasks added to your timetable.');
    } catch (error) {
      alert(error.response?.data?.detail || 'Failed to add study plan tasks to the timetable.');
    }
  };

  const completed = selected?.tasks?.filter((task) => task.status === 'completed').length || 0;
  const progress = selected?.tasks?.length ? Math.round(completed / selected.tasks.length * 100) : 0;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <div><h2 className="text-xl font-bold text-slate-900">AI Study Planner</h2><p className="text-xs text-slate-500 mt-1">Create and track an exam-focused plan.</p></div>
        {selected && <button onClick={convertToTimetable} className="px-4 py-2 rounded-xl bg-brand-600 text-white text-xs font-semibold">Add Plan to Timetable</button>}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form onSubmit={generate} className="bg-white rounded-2xl border p-5 space-y-3 lg:col-span-1">
          <h3 className="text-sm font-bold flex items-center gap-2"><Plus className="w-4 h-4 text-brand-600" />Create Study Plan</h3>
          <input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Plan title" />
          {isEngineering ? (
            <>
              <label className="block text-xs font-semibold text-slate-700">VTU subject</label>
              <select value={vtuSubject} onChange={(e) => setVtuSubject(e.target.value)} disabled={!vtuSubjects.length} className="w-full border rounded-xl px-3 py-2 text-xs">
                {!vtuSubjects.length && <option value="">Configure subjects or upload VTU material</option>}
                {vtuSubjects.map((subject) => <option key={subject} value={subject}>{subject}</option>)}
              </select>
              <label className="block text-xs font-semibold text-slate-700">Matching VTU syllabus / subject material</label>
              <select value={documentId} onChange={(e) => setDocumentId(e.target.value)} disabled={!matchingDocuments.length} className="w-full border rounded-xl px-3 py-2 text-xs">
                {!matchingDocuments.length && <option value="">Upload material for this exact VTU scope</option>}
                {matchingDocuments.map((document) => <option key={document.id} value={document.id}>{document.filename}</option>)}
              </select>
              <p className="text-[11px] text-slate-500">Scheme: {studentInfo?.scheme || 'Not set'} · {studentInfo?.branch} · Year {studentInfo?.academic_year} · Semester {studentInfo?.semester}. Enter topics as written in the selected material; the planner will not invent VTU syllabus topics.</p>
            </>
          ) : (
            <>
              <textarea value={form.subjects} onChange={(e) => setForm({ ...form, subjects: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs h-16" placeholder="NCERT subjects separated by commas" />
              <label className="block text-xs font-semibold text-slate-700">Optional matching NCERT material</label>
              <select value={documentId} onChange={(e) => setDocumentId(e.target.value)} disabled={!matchingDocuments.length} className="w-full border rounded-xl px-3 py-2 text-xs">
                <option value="">No selected material</option>
                {matchingDocuments.map((document) => <option key={document.id} value={document.id}>{document.filename} ({document.subject})</option>)}
              </select>
            </>
          )}
          <input type="number" min="0.5" max="16" step="0.5" value={form.daily_hours} onChange={(e) => setForm({ ...form, daily_hours: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Daily study hours" />
          <input value={form.preferred_times} onChange={(e) => setForm({ ...form, preferred_times: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Preferred times, e.g. 18:00" />
          <input value={form.difficult_subjects} onChange={(e) => setForm({ ...form, difficult_subjects: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Difficult subjects" />
          <textarea value={form.remaining_topics} onChange={(e) => setForm({ ...form, remaining_topics: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs h-16" placeholder={isEngineering ? 'Topics from the selected VTU material, comma separated' : 'Remaining topics (optional)'} />
          <button disabled={generating || (isEngineering && (!documentId || !form.remaining_topics.trim()))} className="w-full py-2.5 rounded-xl bg-brand-600 text-white text-xs font-semibold disabled:opacity-40">{generating ? 'Generating...' : 'Generate Personalized Plan'}</button>
        </form>

        <div className="lg:col-span-2 space-y-4">
          {loading ? <div className="text-xs text-slate-400">Loading plans...</div> : selected ? (
            <>
              <div className="bg-white rounded-2xl border p-5">
                <div className="flex justify-between items-center"><div><h3 className="font-bold text-sm">{selected.title}</h3><p className="text-xs text-slate-500">{selected.subjects.join(', ')}</p><p className="text-[11px] text-indigo-700 mt-1">{selected.education_level === 'Engineering' ? `VTU · ${selected.scheme} · ${selected.branch} · Year ${selected.academic_year} · Semester ${selected.semester}` : selected.class_grade}{selected.document_name ? ` · Material: ${selected.document_name}` : ''}</p></div><div className="text-right"><p className="text-2xl font-bold text-brand-600">{progress}%</p><p className="text-[10px] text-slate-400">Completed</p></div></div>
                <div className="h-2 bg-slate-100 rounded-full mt-4 overflow-hidden"><div className="h-full bg-brand-600" style={{ width: `${progress}%` }} /></div>
              </div>
              <div className="bg-white rounded-2xl border p-5">
                <h3 className="text-sm font-bold mb-3">Daily Study Tasks</h3>
                <div className="space-y-2 max-h-[480px] overflow-y-auto">
                  {selected.tasks.map((task) => (
                    <div key={task.id} className="flex items-center gap-3 p-3 rounded-xl border border-slate-100">
                      <button onClick={() => updateTask(task.id, task.status === 'completed' ? 'pending' : 'completed')} className={task.status === 'completed' ? 'text-emerald-600' : 'text-slate-300'}>
                        {task.status === 'completed' ? <CheckCircle2 className="w-5 h-5" /> : <Circle className="w-5 h-5" />}
                      </button>
                      <div className="flex-1"><p className="text-xs font-semibold text-slate-800">{task.topic}</p><p className="text-[11px] text-slate-400">{task.subject} • {task.task_type} • {task.task_date} • {task.start_time} • {task.duration_minutes} min{task.source_document_name ? ` • ${task.source_document_name}` : ''}</p></div>
                      <span className={`text-[10px] px-2 py-1 rounded-full ${task.difficulty === 'Hard' ? 'bg-purple-50 text-purple-700' : 'bg-slate-100 text-slate-600'}`}>{task.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : <div className="bg-white rounded-2xl border p-10 text-center text-xs text-slate-400">No study plan created yet.</div>}
        </div>
      </div>
    </div>
  );
}
