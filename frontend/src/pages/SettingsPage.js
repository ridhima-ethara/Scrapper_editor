import React, { useEffect, useState, useRef } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import {
  CheckCircle, XCircle, Warning, Spinner, Upload, Trash,
  Cookie, GoogleDriveLogo, Info
} from "@phosphor-icons/react";

export default function SettingsPage() {
  const [driveStatus, setDriveStatus] = useState(null);
  const [cookiesText, setCookiesText] = useState("");
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState(null);
  const fileRef = useRef(null);

  const fetchStatus = async () => {
    try {
      const { data } = await api.get("/drive/status");
      setDriveStatus(data);
    } catch {}
  };

  useEffect(() => { fetchStatus(); }, []);

  const uploadCookies = async () => {
    if (!cookiesText.trim() || cookiesText.length < 50) {
      setMsg({ type: "error", text: "Please paste valid cookies.txt content" });
      return;
    }
    setUploading(true); setMsg(null);
    try {
      const { data } = await api.post("/cookies/upload", { content: cookiesText });
      setMsg({ type: "success", text: `Cookies uploaded! Status: ${data.health?.status}` });
      setCookiesText("");
      fetchStatus();
    } catch (err) {
      setMsg({ type: "error", text: err.response?.data?.detail || "Upload failed" });
    } finally { setUploading(false); }
  };

  const deleteCookies = async () => {
    try {
      await api.delete("/cookies");
      setMsg({ type: "success", text: "Cookies removed" });
      fetchStatus();
    } catch {}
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
              <><CheckCircle size={16} className="text-emerald-400" weight="fill" /><span className="text-sm text-emerald-300">Service account configured — Shared Drive "T2AV Video links"</span></>
            ) : (
              <><XCircle size={16} className="text-red-400" weight="fill" /><span className="text-sm text-red-300">Not configured</span></>
            )}
          </div>
        </div>

        {/* YouTube Cookies */}
        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 animate-in">
          <div className="flex items-center gap-3 mb-4">
            <Cookie size={20} className="text-amber-400" weight="fill" />
            <h3 className="text-base font-bold text-white">YouTube Cookies</h3>
          </div>

          {/* Current Status */}
          <div className="flex items-center gap-2 mb-5">
            {cs?.status === "healthy" ? (
              <><CheckCircle size={16} className="text-emerald-400" weight="fill" /><span className="text-sm text-emerald-300">Cookies active — downloads will use authenticated session</span></>
            ) : cs?.status === "expired" ? (
              <><Warning size={16} className="text-amber-400" weight="fill" /><span className="text-sm text-amber-300">Cookies expired — please re-upload</span></>
            ) : (
              <><XCircle size={16} className="text-slate-400" weight="fill" /><span className="text-sm text-slate-400">No cookies configured — downloads may fail with 403 errors</span></>
            )}
          </div>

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
            <p><span className="text-white font-semibold">Drive upload:</span> T2AV Video links (Shared Drive)</p>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
