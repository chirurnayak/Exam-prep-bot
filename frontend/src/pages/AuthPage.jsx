import React, { useState } from 'react';
import { GraduationCap, LoaderCircle } from 'lucide-react';
import { authApi } from '../api/client';

export default function AuthPage({ onAuthenticated }) {
  const [isSignUp, setIsSignUp] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const response = await (isSignUp ? authApi.signUp : authApi.signIn)({
        email,
        password,
      });
      onAuthenticated(response.data);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
        'Could not reach the service. Check your connection and try again.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#F1F1F1] flex items-center justify-center px-4 py-10">
      <section className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl border border-slate-200">
        <div className="flex items-center gap-3 mb-8">
          <div className="w-12 h-12 rounded-xl bg-[#C65D21] flex items-center justify-center text-white">
            <GraduationCap className="w-7 h-7" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">
              ExamMate <span className="text-[#C65D21]">AI</span>
            </h1>
            <p className="text-sm text-slate-500">Your personal study workspace</p>
          </div>
        </div>

        <h2 className="text-2xl font-bold text-slate-900">
          {isSignUp ? 'Create your account' : 'Welcome back'}
        </h2>
        <p className="mt-1 mb-6 text-sm text-slate-600">
          Your study materials and progress are private to your account.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <label className="block text-sm font-medium text-slate-700">
            Email
            <input
              type="email"
              autoComplete="email"
              required
              maxLength={254}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5 text-slate-900 outline-none focus:border-[#C65D21] focus:ring-2 focus:ring-orange-100"
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Password
            <input
              type="password"
              autoComplete={isSignUp ? 'new-password' : 'current-password'}
              required
              minLength={12}
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5 text-slate-900 outline-none focus:border-[#C65D21] focus:ring-2 focus:ring-orange-100"
            />
            {isSignUp && (
              <span className="mt-1 block text-xs font-normal text-slate-500">
                Use at least 12 characters.
              </span>
            )}
          </label>

          {error && (
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#C65D21] px-4 py-2.5 font-semibold text-white transition hover:bg-[#A94B18] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting && <LoaderCircle className="h-4 w-4 animate-spin" />}
            {submitting ? 'Please wait...' : isSignUp ? 'Create account' : 'Sign in'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-slate-600">
          {isSignUp ? 'Already have an account?' : 'New to ExamMate AI?'}{' '}
          <button
            type="button"
            onClick={() => {
              setError('');
              setIsSignUp((value) => !value);
            }}
            className="font-semibold text-[#A94B18] hover:underline"
          >
            {isSignUp ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </section>
    </main>
  );
}
