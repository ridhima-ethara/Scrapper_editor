import React, { useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { formatApiError } from "@/lib/utils";
import { Eye, EyeSlash, EnvelopeSimple, Lock, User, Sparkle } from "@phosphor-icons/react";

export default function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [isRegister, setIsRegister] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showPw, setShowPw] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (isRegister) await register(name, email, password);
      else await login(email, password);
      navigate("/");
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail) || err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#050505] relative overflow-hidden flex items-center" data-testid="login-page">
      {/* Animated colour orbs in the background — created with pure CSS so we
          don't pull in any external image dependency. */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute -top-32 -left-32 w-[28rem] h-[28rem] rounded-full bg-teal-500/[0.18] blur-[140px] orb-float" />
        <div className="absolute top-1/3 -right-40 w-[32rem] h-[32rem] rounded-full bg-indigo-500/[0.12] blur-[160px] orb-float-slow" />
        <div className="absolute -bottom-40 left-1/4 w-[26rem] h-[26rem] rounded-full bg-emerald-500/[0.10] blur-[140px] orb-float" />
        {/* subtle grid */}
        <div
          className="absolute inset-0 opacity-[0.05]"
          style={{
            backgroundImage:
              "linear-gradient(rgba(255,255,255,.6) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.6) 1px, transparent 1px)",
            backgroundSize: "56px 56px",
            maskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
            WebkitMaskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
          }}
        />
      </div>

      <div className="relative z-10 w-full grid grid-cols-1 lg:grid-cols-2 gap-12 max-w-6xl mx-auto px-6 py-12">
        {/* Brand pane */}
        <div className="hidden lg:flex flex-col justify-center">
          <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/10 border border-teal-500/20 text-teal-300 text-xs font-semibold w-fit mb-6">
            <Sparkle size={12} weight="fill" /> Ethara Internal · Dataset Platform
          </span>
          <h1
            className="text-5xl xl:text-6xl font-bold text-white tracking-tight leading-[1.05]"
            style={{ fontFamily: "'Cabinet Grotesk', 'Inter', sans-serif" }}
          >
            Curate the videos
            <br />
            that train the
            <br />
            <span className="bg-gradient-to-r from-teal-300 via-teal-400 to-emerald-300 bg-clip-text text-transparent">next models.</span>
          </h1>
          <p className="text-slate-400 text-sm mt-6 max-w-md leading-relaxed">
            A focused workspace for taskers, quality reviewers, and admins —
            built for high-throughput video discovery, trimming and dataset
            management.
          </p>
          <div className="mt-10 grid grid-cols-3 gap-4 max-w-md">
            {[
              { v: "1080p", l: "Source quality" },
              { v: "48 kHz", l: "Audio mandate" },
              { v: "8–15s", l: "Clip window" },
            ].map(s => (
              <div key={s.l} className="bg-white/[0.03] border border-white/[0.06] rounded-xl p-3 backdrop-blur-md">
                <p className="text-xl font-bold text-white">{s.v}</p>
                <p className="text-[10px] uppercase tracking-widest text-slate-500 mt-0.5">{s.l}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Auth card */}
        <div className="w-full max-w-md mx-auto lg:mx-0 lg:ml-auto" data-testid="auth-container">
          <div className="bg-white/[0.025] border border-white/[0.08] rounded-2xl p-8 shadow-2xl shadow-black/40 backdrop-blur-xl animate-in">
            <div className="mb-7">
              <h1
                className="text-3xl font-bold text-white tracking-tight"
                style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}
              >
                Ethara<span className="text-teal-400">.</span>AI
              </h1>
              <p className="text-slate-400 text-sm mt-1">Sign in to continue to your workspace.</p>
            </div>

            <div className="flex mb-6 bg-black/30 border border-white/[0.06] rounded-xl overflow-hidden p-1 gap-1">
              <button
                data-testid="login-tab"
                onClick={() => { setIsRegister(false); setError(""); }}
                className={`flex-1 py-2 rounded-lg text-sm font-semibold transition-all ${!isRegister ? "bg-teal-500 text-white shadow-lg shadow-teal-500/25" : "text-slate-400 hover:text-white"}`}
              >
                Sign In
              </button>
              <button
                data-testid="register-tab"
                onClick={() => { setIsRegister(true); setError(""); }}
                className={`flex-1 py-2 rounded-lg text-sm font-semibold transition-all ${isRegister ? "bg-teal-500 text-white shadow-lg shadow-teal-500/25" : "text-slate-400 hover:text-white"}`}
              >
                Register
              </button>
            </div>

            {error && (
              <div data-testid="auth-error" className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-red-300 text-sm animate-in">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-3">
              {isRegister && (
                <div className="relative">
                  <User className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
                  <input
                    data-testid="register-name-input"
                    type="text"
                    placeholder="Full Name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required={isRegister}
                    className="w-full bg-black/40 border border-white/[0.08] rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-teal-500 focus:border-teal-500/50 pl-10 pr-3 py-3 transition-all"
                  />
                </div>
              )}
              <div className="relative">
                <EnvelopeSimple className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
                <input
                  data-testid="email-input"
                  type="email"
                  placeholder="Email (@ethara.ai)"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="w-full bg-black/40 border border-white/[0.08] rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-teal-500 focus:border-teal-500/50 pl-10 pr-3 py-3 transition-all"
                />
              </div>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
                <input
                  data-testid="password-input"
                  type={showPw ? "text" : "password"}
                  placeholder="Password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="w-full bg-black/40 border border-white/[0.08] rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-teal-500 focus:border-teal-500/50 pl-10 pr-10 py-3 transition-all"
                />
                <button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white">
                  {showPw ? <EyeSlash size={16} /> : <Eye size={16} />}
                </button>
              </div>
              <button
                data-testid="auth-submit-button"
                type="submit"
                disabled={loading}
                className="w-full bg-teal-500 hover:bg-teal-400 text-white rounded-xl transition-all font-semibold text-sm px-4 py-3 disabled:opacity-50 shadow-lg shadow-teal-500/25 mt-2"
              >
                {loading ? "Processing..." : isRegister ? "Create Account" : "Sign In"}
              </button>
            </form>

            {isRegister && (
              <p className="text-slate-500 text-xs mt-4 text-center">
                Only @ethara.ai email addresses are allowed.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
