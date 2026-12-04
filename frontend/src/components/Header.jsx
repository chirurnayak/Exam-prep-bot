import React, { useState } from 'react';
import { Menu, Cpu, CheckCircle2, AlertCircle, RefreshCw, ChevronDown, LogOut, UserRound } from 'lucide-react';

export default function Header({ title, subtitle, onToggleMobile, geminiStatus, onRefreshStatus, user, onSignOut }) {
  const [profileOpen, setProfileOpen] = useState(false);
  const isConnected = geminiStatus?.connected;
  const isChecking = geminiStatus?.checking || isConnected == null;

  return (
    <header className="h-16 bg-white/90 backdrop-blur-md border-b border-[#D6D6D6] px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-2 sm:gap-3">
        <button
          onClick={onToggleMobile}
          className="p-2 -ml-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 lg:hidden"
          aria-label="Toggle menu"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div>
          <h1 className="text-lg font-bold text-slate-900 leading-tight">{title}</h1>
          {subtitle && <p className="text-xs text-slate-500 hidden sm:block">{subtitle}</p>}
        </div>
      </div>

      {/* Gemini Connection Indicator */}
      <div className="flex items-center gap-3">
        <div
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border transition-all ${
            isConnected
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : isChecking
                ? 'bg-slate-50 text-slate-600 border-slate-200'
                : 'bg-light-gold text-deep-teal border-champagne'
          }`}
          title={geminiStatus?.message || 'Gemini API connection status'}
        >
          <Cpu className="w-3.5 h-3.5" />
          <span className="hidden md:inline">
            {isChecking ? (
              'Checking Gemini connection...'
            ) : isConnected ? (
              <>Gemini AI Mode <strong className="font-semibold">Connected</strong></>
            ) : (
              'Gemini AI Disconnected'
            )}
          </span>
          <span className="md:hidden">
            {isChecking ? 'Checking Gemini...' : isConnected ? 'Gemini Connected' : 'Gemini Disconnected'}
          </span>
          {isChecking ? (
            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
          ) : isConnected ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
          ) : (
            <AlertCircle className="w-3.5 h-3.5 text-deep-teal" />
          )}
        </div>

        {onRefreshStatus && (
          <button
            onClick={onRefreshStatus}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
            title="Refresh Gemini connection status"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        )}
        {user && (
          <div className="relative ml-1">
            <button
              type="button"
              onClick={() => setProfileOpen((open) => !open)}
              aria-expanded={profileOpen}
              aria-haspopup="menu"
              className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-2 py-1.5 text-left transition hover:border-[#C65D21]/40 hover:bg-orange-50/40 sm:px-3"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#C65D21] text-xs font-bold text-white">
                {(user.full_name || user.email || 'S').trim()[0].toUpperCase()}
              </span>
              <span className="hidden max-w-36 sm:block">
                <span className="block truncate text-xs font-semibold text-slate-800">
                  {user.full_name || 'Student'}
                </span>
                <span className="block truncate text-[11px] text-slate-500">{user.email}</span>
              </span>
              <ChevronDown className={`hidden h-4 w-4 text-slate-400 transition sm:block ${profileOpen ? 'rotate-180' : ''}`} />
            </button>
            {profileOpen && (
              <>
                <button
                  type="button"
                  aria-label="Close profile menu"
                  className="fixed inset-0 z-30 cursor-default"
                  onClick={() => setProfileOpen(false)}
                />
                <div role="menu" className="absolute right-0 top-full z-40 mt-2 w-64 rounded-2xl border border-slate-200 bg-white p-2 shadow-xl">
                  <div className="border-b border-slate-100 px-3 py-3">
                    <p className="truncate text-sm font-semibold text-slate-900">{user.full_name || 'Student'}</p>
                    <p className="mt-0.5 truncate text-xs text-slate-500">{user.email}</p>
                  </div>
                  <div className="px-3 py-2 text-xs text-slate-500">
                    <UserRound className="mr-1.5 inline h-3.5 w-3.5" />
                    Personal study workspace
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileOpen(false);
                      onSignOut();
                    }}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-red-50 hover:text-red-700"
                  >
                    <LogOut className="h-4 w-4" />
                    Sign out
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
