import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  MessageSquare,
  HelpCircle,
  History,
  ClipboardList,
  Settings,
  GraduationCap,
  Sparkles,
  BookOpen,
  LogOut,
} from 'lucide-react';

export default function Sidebar({
  mobileOpen,
  setMobileOpen,
  user,
  studentInfo,
  onSignOut,
  signOutError,
}) {
  const authenticatedName = user?.full_name?.trim();
  const settingsName = studentInfo?.student_name?.trim();
  const displayName = authenticatedName && authenticatedName.toLowerCase() !== 'student'
    ? authenticatedName
    : settingsName || 'Student';
  const academicYear = studentInfo?.academic_year?.trim();
  const yearLabels = {
    'first year': '1st Year',
    'second year': '2nd Year',
    'third year': '3rd Year',
    'fourth year': '4th Year',
  };
  const academicYearLabel = academicYear
    ? yearLabels[academicYear.toLowerCase()] || academicYear
    : 'Academic year not set';

  const navItems = [
    { name: 'Dashboard', path: '/', icon: LayoutDashboard },
    { name: 'AI Chatbot', path: '/chat', icon: MessageSquare, highlight: true },
    { name: 'Quiz Generator', path: '/quiz-generator', icon: HelpCircle },
    { name: 'Quiz History', path: '/quiz-history', icon: History },
    { name: 'Examinations', path: '/examinations', icon: ClipboardList },
    { name: 'Settings', path: '/settings', icon: Settings },
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-[#171717]/50 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar container */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-50 w-64 bg-[#171717] border-r border-white/10 flex flex-col transition-transform duration-300 ease-in-out lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0 shadow-2xl' : '-translate-x-full'
        }`}
      >
        {/* Brand Header */}
        <div className="h-16 flex items-center px-6 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#C65D21] flex items-center justify-center text-white shadow-md shadow-black/15">
              <GraduationCap className="w-6 h-6" />
            </div>
            <div>
              <span className="font-bold text-lg text-white tracking-tight flex items-center gap-1.5">
                ExamMate <span className="text-[#E58A28]">AI</span>
              </span>
              <span className="block text-[11px] font-medium text-white/60 -mt-0.5">
                School Exam Tutor
              </span>
            </div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 px-4 py-5 space-y-1.5 overflow-y-auto">
          <div className="px-3 pb-2 text-[11px] font-bold uppercase tracking-wider text-white/50">
            Study Workspace
          </div>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === '/'}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl font-medium text-sm transition-all duration-150 ${
                    isActive
                      ? 'bg-[#303030] text-white font-semibold shadow-xs border-l-2 border-l-[#C65D21]'
                      : 'text-white/75 hover:text-white hover:bg-white/10'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      className={`w-5 h-5 transition-colors ${
                        isActive ? 'text-champagne' : 'text-white/50 group-hover:text-white'
                      }`}
                    />
                    <span>{item.name}</span>
                    {item.highlight && (
                      <span className="ml-auto flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-light-gold text-deep-teal">
                        <Sparkles className="w-2.5 h-2.5" />
                        AI
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Student Status Badge at Bottom */}
        <div className="p-4 border-t border-white/10 bg-black/10">
          <div className="rounded-xl border border-white/10 bg-white/5 p-2.5 shadow-xs">
            <div className="flex min-w-0 items-center gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-500/20 text-sm font-bold text-white">
                {displayName.charAt(0).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1">
                <p className="break-words text-xs font-semibold leading-4 text-white">
                  {displayName}
                </p>
                <p className="mt-0.5 flex items-center gap-1 text-[11px] leading-4 text-white/55">
                  <BookOpen className="h-3 w-3 shrink-0 text-white/50" />
                  <span className="break-words">{academicYearLabel}</span>
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onSignOut}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-white/70 transition hover:bg-white/10 hover:text-white"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
            {signOutError && (
              <p role="alert" className="mt-2 text-center text-xs text-red-300">
                {signOutError}
              </p>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
