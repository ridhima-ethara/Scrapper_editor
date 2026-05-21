import React, { useEffect, useRef, useState, useCallback } from "react";
import api from "@/lib/api";
import { useNavigate } from "react-router-dom";
import {
  Bell, CheckCircle, XCircle, ShieldCheck, ArrowsClockwise, ChatCircle,
  ArrowRight, Check
} from "@phosphor-icons/react";

// Map notification.kind → icon + accent colour.
const KIND_STYLES = {
  task_approved:      { icon: CheckCircle,    color: "text-emerald-400" },
  task_rejected:      { icon: XCircle,        color: "text-red-400" },
  prompt_issue:       { icon: ChatCircle,     color: "text-amber-400" },
  bypass_requested:   { icon: ShieldCheck,    color: "text-indigo-400" },
  new_submission:     { icon: ArrowRight,     color: "text-teal-400" },
  task_self_assigned: { icon: ArrowsClockwise, color: "text-teal-400" },
  default:            { icon: Bell,           color: "text-slate-400" },
};

const POLL_MS = 30_000;

export default function NotificationsBell() {
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const ref = useRef(null);
  const navigate = useNavigate();

  const fetchInbox = useCallback(async () => {
    try {
      const { data } = await api.get("/notifications");
      setItems(data.items || []);
      setUnread(data.unread || 0);
    } catch { /* silent */ }
  }, []);

  useEffect(() => {
    fetchInbox();
    const t = setInterval(fetchInbox, POLL_MS);
    return () => clearInterval(t);
  }, [fetchInbox]);

  useEffect(() => {
    if (!open) return;
    const onClick = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  const openItem = async (n) => {
    if (!n.read) {
      try { await api.post(`/notifications/${n.id}/read`); } catch { /* noop */ }
    }
    setOpen(false);
    fetchInbox();
    if (n.link) navigate(n.link);
  };

  const markAllRead = async () => {
    setLoading(true);
    try { await api.post("/notifications/read-all"); await fetchInbox(); } finally { setLoading(false); }
  };

  return (
    <div className="relative" ref={ref}>
      <button
        data-testid="notifications-btn"
        onClick={() => setOpen(v => !v)}
        className="relative w-8 h-8 rounded-lg bg-white/[0.04] flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/[0.08] transition-all"
      >
        <Bell size={16} />
        {unread > 0 && (
          <span data-testid="notifications-unread-badge" className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-teal-500 text-[10px] font-bold text-white flex items-center justify-center shadow-lg shadow-teal-500/30">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div data-testid="notifications-menu" className="absolute right-0 mt-2 w-[22rem] rounded-xl bg-[#0C0C0C] border border-[#1A2222] shadow-2xl shadow-black/50 overflow-hidden z-50 animate-in">
          <div className="flex items-center justify-between px-4 py-3 border-b border-[#151919]">
            <p className="text-sm font-semibold text-white">Notifications</p>
            {items.some(n => !n.read) && (
              <button data-testid="mark-all-read-btn" onClick={markAllRead} disabled={loading}
                className="text-[10px] uppercase tracking-widest text-teal-400 hover:text-teal-300 font-semibold disabled:opacity-50">
                Mark all read
              </button>
            )}
          </div>

          <div className="max-h-[24rem] overflow-y-auto">
            {items.length === 0 ? (
              <div className="px-4 py-10 text-center">
                <Bell size={20} className="text-slate-700 mx-auto mb-2" />
                <p className="text-xs text-slate-500">You're all caught up.</p>
              </div>
            ) : items.map(n => {
              const style = KIND_STYLES[n.kind] || KIND_STYLES.default;
              const Icon = style.icon;
              return (
                <button
                  key={n.id}
                  data-testid={`notification-item-${n.id}`}
                  onClick={() => openItem(n)}
                  className={`w-full text-left flex items-start gap-3 px-4 py-3 border-b border-[#151919] last:border-0 transition-colors ${n.read ? "hover:bg-white/[0.02]" : "bg-teal-500/[0.04] hover:bg-teal-500/[0.07]"}`}
                >
                  <div className={`w-7 h-7 rounded-lg flex-shrink-0 flex items-center justify-center bg-white/[0.04] ${style.color}`}>
                    <Icon size={14} weight="fill" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-semibold text-white truncate">{n.title}</p>
                    <p className="text-[11px] text-slate-400 mt-0.5 line-clamp-2">{n.message}</p>
                    <p className="text-[10px] text-slate-600 mt-1">{n.created_at?.replace("T", " ").slice(0, 16)}</p>
                  </div>
                  {!n.read && <span className="w-1.5 h-1.5 rounded-full bg-teal-400 mt-1.5 flex-shrink-0" />}
                </button>
              );
            })}
          </div>

          {items.length > 0 && (
            <div className="px-4 py-2 border-t border-[#151919] text-center">
              <p className="text-[10px] text-slate-600 flex items-center justify-center gap-1">
                <Check size={9} /> auto-refresh every 30s
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
