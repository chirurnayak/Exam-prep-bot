import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Eye,
  EyeOff,
  GraduationCap,
  LoaderCircle,
  LockKeyhole,
  Mail,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-react';
import { authApi } from '../api/client';

const fieldClass = 'mt-2 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-[#C65D21] focus:ring-4 focus:ring-orange-100';

export default function AuthPage({ onAuthenticated }) {
  const location = useLocation();
  const navigate = useNavigate();
  const pathname = location.pathname;
  const isRegister = pathname === '/register';
  const isForgot = pathname === '/forgot-password';
  const isReset = pathname === '/reset-password';
  const isRecovery = isForgot || isReset;
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(location.state?.message || '');
  const [submitting, setSubmitting] = useState(false);

  const heading = isRegister
    ? 'Create your account'
    : isForgot
      ? 'Reset your password'
      : isReset
        ? 'Choose a new password'
        : 'Welcome back';

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');

    if (isRegister && password !== confirmPassword) {
      setError('Your passwords do not match.');
      return;
    }
    if (isReset && password !== confirmPassword) {
      setError('Your passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      if (isRegister) {
        await authApi.signUp({ full_name: fullName.trim(), email: email.trim(), password });
        navigate('/login', {
          replace: true,
          state: { message: 'Your account is ready. Sign in to continue.' },
        });
      } else if (isForgot) {
        const response = await authApi.forgotPassword({ email: email.trim() });
        setSuccess(response.data.message);
      } else if (isReset) {
        const token = new URLSearchParams(location.search).get('token');
        if (!token) {
          setError('This password reset link is invalid or incomplete. Request a new link.');
          return;
        }
        const response = await authApi.resetPassword({ token, password });
        navigate('/login', {
          replace: true,
          state: { message: response.data.message },
        });
      } else {
        const response = await authApi.signIn({
          email: email.trim(),
          password,
          remember_me: rememberMe,
        });
        onAuthenticated(response.data);
        navigate('/', { replace: true });
      }
    } catch (requestError) {
      const detail = requestError.response?.data?.detail;
      setError(
        typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
            ? detail.map((item) => item.msg).join(' ')
            : requestError.message || 'Could not reach the service. Check your connection and try again.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#F1F1F1] px-4 py-6 sm:px-8 sm:py-10">
      <div className="mx-auto grid min-h-[min(780px,calc(100vh-3rem))] w-full max-w-6xl overflow-hidden rounded-[2rem] border border-white bg-white shadow-[0_24px_80px_rgba(23,23,23,0.12)] lg:grid-cols-[0.95fr_1.05fr]">
        <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#171717] p-10 text-white lg:flex xl:p-14">
          <div className="absolute -right-28 -top-20 h-80 w-80 rounded-full border border-white/10" />
          <div className="absolute -right-12 -top-4 h-48 w-48 rounded-full border border-[#E58A28]/25" />
          <div className="absolute -bottom-36 -left-20 h-96 w-96 rounded-full bg-[#C65D21]/15 blur-3xl" />

          <div className="relative z-10 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#C65D21] shadow-lg shadow-black/20">
              <GraduationCap className="h-7 w-7" />
            </div>
            <div>
              <p className="text-xl font-bold tracking-tight">ExamMate <span className="text-[#E58A28]">AI</span></p>
              <p className="text-xs text-white/55">Your personal study workspace</p>
            </div>
          </div>

          <div className="relative z-10 max-w-md py-12">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-[#F2C18D]">
              <Sparkles className="h-3.5 w-3.5" />
              Made for your next big step
            </div>
            <h1 className="text-4xl font-semibold leading-tight tracking-tight xl:text-5xl">
              Learn with focus.<br />
              <span className="text-[#E58A28]">Prepare with confidence.</span>
            </h1>
            <p className="mt-5 max-w-sm text-base leading-7 text-white/65">
              Your AI tutor, study materials, quizzes, and exam progress come together in one private workspace.
            </p>
            <div className="mt-10 space-y-4">
              {[
                [BookOpenCheck, 'Study from your own learning materials'],
                [ShieldCheck, 'Keep your progress private to your account'],
              ].map(([Icon, text]) => (
                <div key={text} className="flex items-center gap-3 text-sm text-white/80">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/10 text-[#E58A28]">
                    <Icon className="h-4 w-4" />
                  </span>
                  {text}
                </div>
              ))}
            </div>
          </div>

          <p className="relative z-10 text-xs text-white/40">A calmer way to get exam-ready.</p>
        </aside>

        <section className="flex items-center justify-center px-5 py-10 sm:px-10 lg:px-12 xl:px-16">
          <div className="w-full max-w-md">
            <Link to="/" className="mb-8 inline-flex items-center gap-2 text-sm font-medium text-slate-500 transition hover:text-[#A94B18] lg:hidden">
              <GraduationCap className="h-5 w-5 text-[#C65D21]" />
              ExamMate <span className="text-[#C65D21]">AI</span>
            </Link>

            {isRecovery && (
              <Link to="/login" className="mb-7 inline-flex items-center gap-2 text-sm font-medium text-slate-500 transition hover:text-slate-900">
                <ArrowLeft className="h-4 w-4" />
                Back to sign in
              </Link>
            )}

            <div className="mb-8">
              <p className="mb-2 text-sm font-semibold uppercase tracking-[0.16em] text-[#A94B18]">
                {isRegister ? 'Get started' : isRecovery ? 'Account recovery' : 'Your study space'}
              </p>
              <h2 className="text-3xl font-bold tracking-tight text-slate-900">{heading}</h2>
              <p className="mt-2 text-sm leading-6 text-slate-500">
                {isRegister
                  ? 'Create an account to keep your study workspace and progress together.'
                  : isForgot
                    ? 'Enter your account email and we’ll send a secure reset link if it matches an account.'
                    : isReset
                      ? 'Choose a strong password you have not used here before.'
                      : 'Sign in to pick up where your preparation left off.'}
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-5">
              {isRegister && (
                <label className="block text-sm font-semibold text-slate-700">
                  Full name
                  <span className="relative block">
                    <UserRound className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="text"
                      autoComplete="name"
                      required
                      maxLength={100}
                      value={fullName}
                      onChange={(event) => setFullName(event.target.value)}
                      className={`${fieldClass} pl-11`}
                      placeholder="Your name"
                    />
                  </span>
                </label>
              )}

              {!isReset && (
                <label className="block text-sm font-semibold text-slate-700">
                  Email address
                  <span className="relative block">
                    <Mail className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="email"
                      autoComplete="email"
                      required
                      maxLength={254}
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      className={`${fieldClass} pl-11`}
                      placeholder="you@example.com"
                    />
                  </span>
                </label>
              )}

              {!isForgot && (
                <label className="block text-sm font-semibold text-slate-700">
                  {isReset ? 'New password' : 'Password'}
                  <span className="relative block">
                    <LockKeyhole className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      autoComplete={isRegister || isReset ? 'new-password' : 'current-password'}
                      required
                      minLength={12}
                      maxLength={128}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      className={`${fieldClass} pl-11 pr-12`}
                      placeholder="At least 12 characters"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((value) => !value)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:text-slate-700"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </span>
                  {(isRegister || isReset) && (
                    <span className="mt-2 block text-xs font-normal text-slate-500">
                      Use 12–128 characters for a stronger password.
                    </span>
                  )}
                </label>
              )}

              {(isRegister || isReset) && (
                <label className="block text-sm font-semibold text-slate-700">
                  Confirm password
                  <span className="relative block">
                    <LockKeyhole className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type={showConfirmPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      required
                      minLength={12}
                      maxLength={128}
                      value={confirmPassword}
                      onChange={(event) => setConfirmPassword(event.target.value)}
                      className={`${fieldClass} pl-11 pr-12`}
                      placeholder="Enter your password again"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((value) => !value)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:text-slate-700"
                      aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                    >
                      {showConfirmPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </span>
                </label>
              )}

              {!isRecovery && !isRegister && (
                <div className="flex items-center justify-between gap-3 text-sm">
                  <label className="flex items-center gap-2 text-slate-600">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(event) => setRememberMe(event.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-[#C65D21] focus:ring-[#C65D21]"
                    />
                    Remember me
                  </label>
                  <Link to="/forgot-password" className="font-semibold text-[#A94B18] hover:underline">
                    Forgot password?
                  </Link>
                </div>
              )}

              {error && (
                <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm leading-5 text-red-700">
                  {error}
                </p>
              )}
              {success && (
                <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm leading-5 text-emerald-800">
                  {success}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#C65D21] px-4 py-3.5 font-semibold text-white shadow-lg shadow-orange-900/10 transition duration-200 hover:-translate-y-0.5 hover:bg-[#A94B18] hover:shadow-xl disabled:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <LoaderCircle className="h-4 w-4 animate-spin" />
                    {isForgot ? 'Requesting link...' : isRegister ? 'Creating account...' : 'Please wait...'}
                  </>
                ) : (
                  <>
                    {isForgot
                      ? 'Send reset link'
                      : isReset
                        ? 'Update password'
                        : isRegister
                          ? 'Create account'
                          : 'Sign in'}
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </form>

            {!isRecovery && (
              <p className="mt-7 text-center text-sm text-slate-500">
                {isRegister ? 'Already have an account?' : 'New to ExamMate AI?'}{' '}
                <Link
                  to={isRegister ? '/login' : '/register'}
                  className="font-semibold text-[#A94B18] hover:underline"
                >
                  {isRegister ? 'Sign in' : 'Create an account'}
                </Link>
              </p>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
