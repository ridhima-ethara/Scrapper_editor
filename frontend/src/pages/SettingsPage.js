import React, { useEffect, useState, useRef } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import {
  CheckCircle, XCircle, Warning, Spinner, Upload, Trash,
  Cookie, GoogleDriveLogo, Info
} from "@phosphor-icons/react";

export default function SettingsPage() {
  const [driveStatus, setDriveStatus] = useState(null);
  const [systemHealth, setSystemHealth] = useState(null);
  const [cookiesText, setCookiesText] = useState("");
  const [uploading, setUploading] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probeResult, setProbeResult] = useState(null);
  const [msg, setMsg] = useState(null);
  const fileRef = useRef(null);

  const fetchStatus = async () => {
    try {
      const { data } = await api.get("/drive/status");
      setDriveStatus(data);
    } catch { /* noop */ }
    try {
      const { data } = await api.get("/health/system");
      setSystemHealth(data);
    } catch { /* noop */ }
  };

  useEffect(() => { fetchStatus(); }, []);

  const uploadCookies = async () => {
    if (!cookiesText.trim() || cookiesText.length < 50) {
      setMsg({ type: "error", text: "Please paste valid cookies.txt content" });
      return;
    }
    setUploading(true); setMsg(null); setProbeResult(null);
    try {
      const { data } = await api.post("/cookies/upload", { content: cookiesText });
      const h = data.health || {};
      // The new content-based health check is deterministic — we know whether
      // we have YouTube auth cookies even if we can't reach youtube.com.
      if (h.status === "healthy") {
        setMsg({ type: "success", text: h.message || "Cookies uploaded and validated." });
      } else {
        setMsg({ type: "error", text: h.message || `Cookies stored but validation failed (${h.status}).` });
      }
      setCookiesText("");
      fetchStatus();
    } catch (err) {
      setMsg({ type: "error", text: err.response?.data?.detail || "Upload failed" });
    } finally { setUploading(false); }
  };

  const runDeepProbe = async () => {
    setProbing(true); setProbeResult(null);
    try {
      const { data } = await api.post("/cookies/probe");
      setProbeResult(data);
    } catch (err) {
      setProbeResult({ status: "error", message: err.response?.data?.detail || "Probe failed" });
    } finally { setProbing(false); }
  };

  const deleteCookies = async () => {
    try {
      await api.delete("/cookies");
      setMsg({ type: "success", text: "Cookies removed" });
      fetchStatus();
    } catch (err) {
      setMsg({ type: "error", text: err.response?.data?.detail || "Failed to remove cookies" });
    }
  };

  const handleFileUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => { setCookiesText(ev.target.result); };
    reader.readAsText(file);
  };

  const cs = driveStatus?.cookies;

  return (
    <DashboardLayout title="Settings">
      <div className="max-w-3xl space-y-6">

        {/* Google Drive Status */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <div className="flex items-center gap-3 mb-4">
            <GoogleDriveLogo size={20} className="text-teal-400" weight="fill" />
            <h3 className="text-base font-bold text-white">Google Drive</h3>
          </div>
          <div className="flex items-center gap-2">
            {driveStatus?.drive_configured ? (
              <><CheckCircle size={16} className="text-emerald-400" weight="fill" /><span className="text-sm text-emerald-300">Service account configured — Drive target "{driveStatus?.target_name || "T2AV Video links"}"</span></>
            ) : (
              <><XCircle size={16} className="text-red-400" weight="fill" /><span className="text-sm text-red-300">Not configured</span></>
            )}
          </div>
        </div>

        {/* Trim engine (FFmpeg) status */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <div className="flex items-center gap-3 mb-4">
            <CheckCircle size={20} className={systemHealth?.ffmpeg?.installed ? "text-emerald-400" : "text-red-400"} weight="fill" />
            <h3 className="text-base font-bold text-white">Trim Engine</h3>
          </div>
          {systemHealth?.ffmpeg?.installed ? (
            <>
              <p className="text-sm text-emerald-300">FFmpeg installed — trim &amp; cache step is healthy</p>
              {systemHealth.ffmpeg.path && (
                <p className="text-[10px] text-slate-500 mt-1 font-mono break-all">path: {systemHealth.ffmpeg.path}</p>
              )}
              {systemHealth.ffmpeg.version && (
                <p className="text-[10px] text-slate-500 mt-1 font-mono break-all">{systemHealth.ffmpeg.version}</p>
              )}
            </>
          ) : (
            <>
              <p className="text-sm text-red-300">FFmpeg binary not found — trim step will fail.</p>
              <p className="text-xs text-slate-400 mt-2">The platform attempts to auto-install on each backend start. If you keep seeing this, restart the backend or contact ops.</p>
            </>
          )}
        </div>

        {/* YouTube downloader (yt-dlp) status */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <div className="flex items-center gap-3 mb-4">
            <CheckCircle size={20} className={systemHealth?.ytdlp?.installed ? "text-emerald-400" : "text-red-400"} weight="fill" />
            <h3 className="text-base font-bold text-white">YouTube Downloader</h3>
          </div>
          {systemHealth?.ytdlp?.installed ? (
            <>
              <p className="text-sm text-emerald-300">yt-dlp installed — discovery &amp; trim downloads are healthy</p>
              {systemHealth.ytdlp.path && (
                <p className="text-[10px] text-slate-500 mt-1 font-mono break-all">path: {systemHealth.ytdlp.path}</p>
              )}
              {systemHealth.ytdlp.version && (
                <p className="text-[10px] text-slate-500 mt-1 font-mono break-all">version: {systemHealth.ytdlp.version}</p>
              )}
            </>
          ) : (
            <>
              <p className="text-sm text-red-300">yt-dlp binary not found — discovery and downloads will fail.</p>
              <p className="text-xs text-slate-400 mt-2">The platform attempts to auto-install on each backend start via pip. If you keep seeing this, restart the backend or contact ops.</p>
            </>
          )}
        </div>

        {/* YouTube Cookies */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <div className="flex items-center gap-3 mb-4">
            <Cookie size={20} className="text-amber-400" weight="fill" />
            <h3 className="text-base font-bold text-white">YouTube Cookies</h3>
          </div>

          {/* Current Status */}
          <div className="flex items-center gap-2 mb-3">
            {cs?.status === "healthy" ? (
              <><CheckCircle size={16} className="text-emerald-400" weight="fill" /><span className="text-sm text-emerald-300">Cookies active — downloads will use authenticated session</span></>
            ) : cs?.status === "invalid" ? (
              <><Warning size={16} className="text-amber-400" weight="fill" /><span className="text-sm text-amber-300">Cookies file missing YouTube auth — please re-export</span></>
            ) : cs?.status === "expired" ? (
              <><Warning size={16} className="text-amber-400" weight="fill" /><span className="text-sm text-amber-300">Cookies expired — please re-upload</span></>
            ) : (
              <><XCircle size={16} className="text-slate-400" weight="fill" /><span className="text-sm text-slate-400">No cookies configured — downloads fall back to anonymous mode</span></>
            )}
          </div>

          {cs?.message && (
            <p data-testid="cookies-message" className="text-[11px] text-slate-500 mb-3 break-words">{cs.message}</p>
          )}

          {/* Deep probe — optional, capped at 12s */}
          {cs?.status === "healthy" && (
            <div className="flex items-center gap-3 mb-5">
              <button
                data-testid="deep-probe-btn"
                onClick={runDeepProbe}
                disabled={probing}
                className="text-[11px] text-indigo-300 hover:text-indigo-200 bg-indigo-500/10 border border-indigo-500/20 rounded-lg px-3 py-1.5 font-semibold disabled:opacity-50 flex items-center gap-1.5"
              >
                {probing ? <Spinner size={11} className="animate-spin" /> : <Info size={11} />}
                {probing ? "Probing YouTube..." : "Live yt-dlp probe"}
              </button>
              {probeResult && (
                <span className={`text-[11px] ${probeResult.status === "healthy" ? "text-emerald-300" : probeResult.status === "timeout" ? "text-amber-300" : "text-red-300"}`}>
                  {probeResult.status}: {(probeResult.message || "").slice(0, 100)}
                </span>
              )}
            </div>
          )}

          {/* Instructions */}
          <div className="bg-[#080808] border border-[#1A2222] rounded-xl p-4 mb-5">
            <div className="flex items-start gap-2 mb-3">
              <Info size={16} className="text-teal-400 mt-0.5 flex-shrink-0" />
              <p className="text-xs text-slate-300 font-semibold">How to export YouTube cookies:</p>
            </div>
            <ol className="text-xs text-slate-400 space-y-1.5 ml-6 list-decimal">
              <li>Install <a href="https://chromewebstore.google.com/detail/get-cookiestxt-clean/ahmnmhfbokciafffnknlekllgcnafnie" target="_blank" rel="noreferrer" className="text-teal-400 hover:underline">"Get cookies.txt LOCALLY"</a> Chrome extension</li>
              <li>Open an <strong className="text-white">Incognito window</strong> in Chrome</li>
              <li>Log into <strong className="text-white">YouTube</strong> with any Google account</li>
              <li>While on YouTube, click the extension → <strong className="text-white">Export</strong></li>
              <li>Upload the file below or paste the contents</li>
              <li><strong className="text-amber-300">Close the incognito window</strong> immediately to keep the session alive</li>
            </ol>
            <p className="text-[10px] text-slate-500 mt-3">Cookies typically last 2-4 weeks before needing refresh.</p>
          </div>

          {/* Upload area */}
          <div className="space-y-3">
            <div className="flex gap-2">
              <button onClick={() => fileRef.current?.click()}
                className="bg-teal-600 text-white hover:bg-teal-500 rounded-lg text-xs font-semibold px-4 py-2.5 flex items-center gap-2 transition-all">
                <Upload size={14} /> Upload cookies.txt file
              </button>
              <input ref={fileRef} type="file" accept=".txt" onChange={handleFileUpload} className="hidden" />

              {cs?.status === "healthy" && (
                <button onClick={deleteCookies}
                  className="bg-red-500/10 border border-red-500/20 text-red-400 hover:bg-red-500/20 rounded-lg text-xs font-semibold px-4 py-2.5 flex items-center gap-2 transition-all">
                  <Trash size={14} /> Remove Cookies
                </button>
              )}
            </div>

            <p className="text-[10px] text-slate-500">Or paste cookies.txt content below:</p>
            <textarea
              data-testid="cookies-textarea"
              value={cookiesText}
              onChange={e => setCookiesText(e.target.value)}
              rows={6}
              placeholder="# Netscape HTTP Cookie File&#10;.youtube.com	TRUE	/	TRUE	0	SID	xxxx..."
              className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-xs font-mono text-slate-300 p-3 focus:outline-none focus:ring-1 focus:ring-teal-500 resize-none placeholder-slate-600"
            />

            {msg && (
              <div className={`p-3 rounded-lg text-sm ${msg.type === "success" ? "bg-emerald-500/10 border border-emerald-500/20 text-emerald-300" : "bg-red-500/10 border border-red-500/20 text-red-300"}`}>
                {msg.text}
              </div>
            )}

            <button data-testid="upload-cookies-btn" onClick={uploadCookies} disabled={uploading || !cookiesText.trim()}
              className="bg-teal-600 text-white hover:bg-teal-500 rounded-lg text-sm font-semibold px-6 py-2.5 disabled:opacity-40 flex items-center gap-2 transition-all">
              {uploading ? <Spinner size={14} className="animate-spin" /> : <Cookie size={14} />}
              {uploading ? "Uploading..." : "Save Cookies"}
            </button>
          </div>
        </div>

        {/* Download Config Info */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <h3 className="text-base font-bold text-white mb-3">Download Configuration</h3>
          <div className="space-y-2 text-xs text-slate-400">
            <p><span className="text-white font-semibold">Video quality:</span> 1080p (bestvideo + bestaudio merged)</p>
            <p><span className="text-white font-semibold">Format:</span> MP4 (H.264 + AAC)</p>
            <p><span className="text-white font-semibold">Audio:</span> Original YouTube audio preserved</p>
            <p><span className="text-white font-semibold">Download strategy:</span> {cs?.status === "healthy" ? "Cookies (primary) → Chrome impersonation (fallback)" : "Chrome impersonation only"}</p>
            <p><span className="text-white font-semibold">Trim tool:</span> FFmpeg (re-encode to MP4)</p>
            <p><span className="text-white font-semibold">Drive upload:</span> {driveStatus?.target_name || "T2AV Video links"} ({driveStatus?.target_kind === "shared_drive" ? "Shared Drive" : "shared folder or Shared Drive"})</p>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
