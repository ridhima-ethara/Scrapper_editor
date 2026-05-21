import React, { useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { formatApiError } from "@/lib/utils";
import { Eye, EyeSlash, EnvelopeSimple, Lock, User } from "@phosphor-icons/react";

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
      if (isRegister) {
        await register(name, email, password);
      } else {
        await login(email, password);
      }
      navigate("/");
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail) || err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#050505] flex items-center justify-center relative overflow-hidden">
      <img
        src="https://static.prod-images.emergentagent.com/jobs/db0e1e3f-91f4-4172-877f-5d8e920bfd3f/images/600a410c3d3e818f9d37b6ea5c8eabebd6b23ba6d9268a429136e431614d046e.png"
        alt=""
        className="absolute inset-0 w-full h-full object-cover"
      />
      <div className="absolute inset-0 bg-black/80" />

      <div className="relative z-10 w-full max-w-md mx-4" data-testid="auth-container">
        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-8">
          <div className="mb-8 text-center">
            <h1 className="text-3xl font-bold text-[#F8FAFC] tracking-tight" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
              Ethara<span className="text-[#0D9488]">.</span>AI
            </h1>
            <p className="text-[#94A3B8] text-sm mt-2">Video Curation & Dataset Management Platform</p>
          </div>

          <div className="flex mb-6 border border-[#1A2222] rounded-sm overflow-hidden">
            <button
              data-testid="login-tab"
              onClick={() => { setIsRegister(false); setError(""); }}
              className={`flex-1 py-2.5 text-sm font-medium transition-colors ${!isRegister ? "bg-[#0D9488] text-white" : "bg-[#141414] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
            >
              Sign In
            </button>
            <button
              data-testid="register-tab"
              onClick={() => { setIsRegister(true); setError(""); }}
              className={`flex-1 py-2.5 text-sm font-medium transition-colors ${isRegister ? "bg-[#0D9488] text-white" : "bg-[#141414] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
            >
              Register
            </button>
          </div>

          {error && (
            <div data-testid="auth-error" className="mb-4 p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {isRegister && (
              <div className="relative">
                <User className="absolute left-3 top-1/2 -translate-y-1/2 text-[#475569]" size={18} />
                <input
                  data-testid="register-name-input"
                  type="text"
                  placeholder="Full Name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required={isRegister}
                  className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] focus:border-[#14B8A6] pl-10 pr-3 py-2.5 transition-all"
                />
              </div>
            )}
            <div className="relative">
              <EnvelopeSimple className="absolute left-3 top-1/2 -translate-y-1/2 text-[#475569]" size={18} />
              <input
                data-testid="email-input"
                type="email"
                placeholder="Email (@ethara.ai)"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] focus:border-[#14B8A6] pl-10 pr-3 py-2.5 transition-all"
              />
            </div>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 -translate-y-1/2 text-[#475569]" size={18} />
              <input
                data-testid="password-input"
                type={showPw ? "text" : "password"}
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] focus:border-[#14B8A6] pl-10 pr-10 py-2.5 transition-all"
              />
              <button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-3 top-1/2 -translate-y-1/2 text-[#475569] hover:text-[#F8FAFC]">
                {showPw ? <EyeSlash size={18} /> : <Eye size={18} />}
              </button>
            </div>
            <button
              data-testid="auth-submit-button"
              type="submit"
              disabled={loading}
              className="w-full bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50"
            >
              {loading ? "Processing..." : isRegister ? "Create Account" : "Sign In"}
            </button>
          </form>

          {isRegister && (
            <p className="text-[#475569] text-xs mt-4 text-center">
              Only @ethara.ai email addresses are allowed
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
