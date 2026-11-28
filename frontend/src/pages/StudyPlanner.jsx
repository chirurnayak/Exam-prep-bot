import React, { useEffect, useState } from 'react';
import { CalendarDays, Plus, CheckCircle2, Circle, RefreshCw, Trash2 } from 'lucide-react';
import { studyPlannerApi, timetableApi } from '../api/client';

export default function StudyPlanner({ studentInfo }) {
  const [plans, setPlans] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [form, setForm] = useState({
    title: 'My Examination Study Plan',
    subjects: 'Data Structures and Algorithms, Database Management Systems',
    daily_hours: 3,
    preferred_times: '18:00,20:00',
    difficult_subjects: 'Database Management Systems',
    remaining_topics: 'Arrays and Linked Lists, SQL Queries, Normalization',
    target_score: 80,
  });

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

  const generate = async (event) => {
    event.preventDefault();
    setGenerating(true);
    try {
      const subjects = form.subjects.split(',').map((item) => item.trim()).filter(Boolean);
      const res = await studyPlannerApi.generate({
        title: form.title,
        education_level: studentInfo?.education_level || 'School',
        branch: studentInfo?.branch || 'General',
        semester: studentInfo?.semester || '',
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
    await timetableApi.fromPlan(selected.id);
    alert('Study plan tasks added to your timetable.');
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
          <textarea value={form.subjects} onChange={(e) => setForm({ ...form, subjects: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs h-16" placeholder="Subjects separated by commas" />
          <input type="number" min="0.5" max="16" step="0.5" value={form.daily_hours} onChange={(e) => setForm({ ...form, daily_hours: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Daily study hours" />
          <input value={form.preferred_times} onChange={(e) => setForm({ ...form, preferred_times: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Preferred times, e.g. 18:00" />
          <input value={form.difficult_subjects} onChange={(e) => setForm({ ...form, difficult_subjects: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Difficult subjects" />
          <textarea value={form.remaining_topics} onChange={(e) => setForm({ ...form, remaining_topics: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs h-16" placeholder="Remaining topics" />
          <button disabled={generating} className="w-full py-2.5 rounded-xl bg-brand-600 text-white text-xs font-semibold">{generating ? 'Generating...' : 'Generate Personalized Plan'}</button>
        </form>

        <div className="lg:col-span-2 space-y-4">
          {loading ? <div className="text-xs text-slate-400">Loading plans...</div> : selected ? (
            <>
              <div className="bg-white rounded-2xl border p-5">
                <div className="flex justify-between items-center"><div><h3 className="font-bold text-sm">{selected.title}</h3><p className="text-xs text-slate-500">{selected.subjects.join(', ')}</p></div><div className="text-right"><p className="text-2xl font-bold text-brand-600">{progress}%</p><p className="text-[10px] text-slate-400">Completed</p></div></div>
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
                      <div className="flex-1"><p className="text-xs font-semibold text-slate-800">{task.topic}</p><p className="text-[11px] text-slate-400">{task.subject} • {task.task_type} • {task.task_date} • {task.start_time} • {task.duration_minutes} min</p></div>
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
