import React from 'react';
import { Menu, Cpu, CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';

export default function Header({ title, subtitle, onToggleMobile, ollamaStatus, onRefreshStatus }) {
  const isConnected = ollamaStatus?.connected;

  return (
    <header className="h-16 bg-white/80 backdrop-blur-md border-b border-slate-200/80 px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-3">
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

      {/* Ollama Connection Indicator */}
      <div className="flex items-center gap-3">
        <div
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border transition-all ${
            isConnected
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : 'bg-light-gold text-deep-teal border-champagne'
          }`}
          title={ollamaStatus?.message || 'Ollama connection status'}
        >
          <Cpu className="w-3.5 h-3.5" />
          <span className="hidden md:inline">
            {isConnected ? (
              <>Ollama: <strong className="font-semibold">{ollamaStatus?.models?.[0] || 'Connected'}</strong></>
            ) : (
              'Local Tutor Mode (Ollama Offline)'
            )}
          </span>
          <span className="md:hidden">
            {isConnected ? 'Ollama Online' : 'Local Mode'}
          </span>
          {isConnected ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
          ) : (
            <AlertCircle className="w-3.5 h-3.5 text-deep-teal" />
          )}
        </div>

        {onRefreshStatus && (
          <button
            onClick={onRefreshStatus}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
            title="Refresh Ollama status"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        )}
      </div>
    </header>
  );
}
