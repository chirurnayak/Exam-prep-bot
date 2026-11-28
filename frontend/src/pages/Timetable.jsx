import React, { useEffect, useState } from 'react';
import { CalendarDays, Plus, Trash2, CheckCircle2, Circle, Printer } from 'lucide-react';
import { timetableApi } from '../api/client';

export default function Timetable() {
  const [sessions, setSessions] = useState([]);
  const [form, setForm] = useState({
    title: '',
    subject: '',
    session_date: new Date().toISOString().slice(0, 10),
    start_time: '18:00',
    end_time: '19:00',
  });

  const load = async () => {
    const res = await timetableApi.list();
    setSessions(res.data);
  };

  useEffect(() => { load(); }, []);

  const create = async (event) => {
    event.preventDefault();
    try {
      await timetableApi.create({ ...form, session_type: 'Personal Study', color: '#3366ff' });
      setForm({ ...form, title: '', subject: '' });
      await load();
    } catch (error) {
      alert(error.response?.data?.detail || 'Failed to create timetable session.');
    }
  };

  const updateStatus = async (session) => {
    await timetableApi.update(session.id, { status: session.status === 'completed' ? 'pending' : 'completed' });
    await load();
  };

  const remove = async (id) => {
    await timetableApi.delete(id);
    await load();
  };

  const dates = [...new Set(sessions.map((session) => session.session_date))].sort();

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <div><h2 className="text-xl font-bold text-slate-900">Weekly Timetable</h2><p className="text-xs text-slate-500 mt-1">Manage your study sessions and avoid schedule conflicts.</p></div>
        <button onClick={() => window.print()} className="px-4 py-2 rounded-xl border text-xs font-semibold flex items-center gap-2"><Printer className="w-4 h-4" />Print / Export</button>
      </div>

      <form onSubmit={create} className="bg-white rounded-2xl border p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3 items-end">
        <div className="lg:col-span-2"><label className="block text-xs font-semibold mb-1">Session title</label><input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" placeholder="Revision session" /></div>
        <div><label className="block text-xs font-semibold mb-1">Subject</label><input required value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" /></div>
        <div><label className="block text-xs font-semibold mb-1">Date</label><input type="date" value={form.session_date} onChange={(e) => setForm({ ...form, session_date: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" /></div>
        <div><label className="block text-xs font-semibold mb-1">Start</label><input type="time" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" /></div>
        <div><label className="block text-xs font-semibold mb-1">End</label><input type="time" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} className="w-full border rounded-xl px-3 py-2 text-xs" /></div>
        <button type="submit" className="h-[34px] rounded-xl bg-brand-600 text-white text-xs font-semibold flex items-center justify-center gap-2"><Plus className="w-4 h-4" />Add</button>
      </form>

      {dates.length === 0 ? (
        <div className="bg-white rounded-2xl border p-12 text-center"><CalendarDays className="w-9 h-9 mx-auto text-slate-300" /><p className="text-xs text-slate-500 mt-2">No timetable sessions yet. Convert a study plan or add a session above.</p></div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {dates.map((date) => (
            <div key={date} className="bg-white rounded-2xl border p-4">
              <h3 className="text-sm font-bold mb-3">{new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}</h3>
              <div className="space-y-2">
                {sessions.filter((session) => session.session_date === date).map((session) => (
                  <div key={session.id} className="p-3 rounded-xl border-l-4 bg-slate-50" style={{ borderLeftColor: session.color }}>
                    <div className="flex items-start gap-2">
                      <button onClick={() => updateStatus(session)} className={session.status === 'completed' ? 'text-emerald-600' : 'text-slate-300'}>{session.status === 'completed' ? <CheckCircle2 className="w-5 h-5" /> : <Circle className="w-5 h-5" />}</button>
                      <div className="flex-1 min-w-0"><p className="text-xs font-semibold truncate">{session.title}</p><p className="text-[11px] text-slate-500">{session.start_time}–{session.end_time} • {session.subject}</p>{session.education_level === 'Engineering' && <p className="text-[10px] text-indigo-700 mt-1">VTU · {session.scheme} · {session.branch} · Year {session.academic_year} · Semester {session.semester}{session.document_name ? ` · ${session.document_name}` : ''}</p>}{session.education_level === 'School' && session.class_grade && <p className="text-[10px] text-emerald-700 mt-1">NCERT · {session.class_grade}{session.document_name ? ` · ${session.document_name}` : ''}</p>}</div>
                      <button onClick={() => remove(session.id)} className="text-rose-500"><Trash2 className="w-4 h-4" /></button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
