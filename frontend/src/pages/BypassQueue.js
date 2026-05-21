import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { ShieldCheck, CheckCircle, XCircle, Spinner, Clock } from "@phosphor-icons/react";

export default function BypassQueue() {
  const [bypasses, setBypasses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [msg, setMsg] = useState("");

  const fetchBypasses = () => {
    setLoading(true);
    api.get("/bypass/pending").then(r => setBypasses(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => { fetchBypasses(); }, []);

  const reviewBypass = async (bypassId, action) => {
    setActionLoading(true); setMsg("");
    try {
      await api.post(`/bypass/${bypassId}/review?action=${action}&remarks=`);
      setMsg(`Bypass ${action}d`);
      fetchBypasses();
    } catch (err) {
      setMsg(formatApiError(err.response?.data?.detail));
    } finally { setActionLoading(false); }
  };

  return (
    <DashboardLayout title="Bypass Requests">
      <div className="space-y-4">
        {msg && <div className="p-3 bg-[#0D9488]/10 border border-[#0D9488]/30 rounded-sm text-[#5EEAD4] text-sm">{msg}</div>}
        <div className="text-sm text-[#94A3B8]">{bypasses.length} pending bypass request(s)</div>

        {loading ? (
          <div className="flex items-center justify-center h-32 text-[#94A3B8]">Loading...</div>
        ) : bypasses.length === 0 ? (
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-12 text-center">
            <ShieldCheck size={32} className="text-[#475569] mx-auto mb-3" />
            <p className="text-[#475569]">No pending bypass requests</p>
          </div>
        ) : (
          <div className="space-y-3">
            {bypasses.map(bp => (
              <div key={bp.id} data-testid={`bypass-${bp.id}`} className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4">
                <div className="flex items-start justify-between">
                  <div className="space-y-2">
                    <div className="flex items-center gap-2">
                      <Clock size={14} className="text-[#F59E0B]" />
                      <span className="text-sm text-[#F8FAFC] font-medium">Task: {bp.task_id?.slice(0, 8)}</span>
                    </div>
                    <p className="text-xs text-[#94A3B8]">By: {bp.tasker_email}</p>
                    <p className="text-sm text-[#F8FAFC]"><span className="text-[#94A3B8]">Reason:</span> {bp.reason}</p>
                    {bp.comments && <p className="text-sm text-[#94A3B8]">Comments: {bp.comments}</p>}
                    <p className="text-xs text-[#475569]">{new Date(bp.created_at).toLocaleString()}</p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      data-testid={`approve-bypass-${bp.id}`}
                      onClick={() => reviewBypass(bp.id, "approve")}
                      disabled={actionLoading}
                      className="bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm text-sm px-3 py-1.5 disabled:opacity-50 flex items-center gap-1"
                    >
                      <CheckCircle size={14} /> Approve
                    </button>
                    <button
                      data-testid={`reject-bypass-${bp.id}`}
                      onClick={() => reviewBypass(bp.id, "reject")}
                      disabled={actionLoading}
                      className="bg-[#141414] border border-[#EF4444]/30 text-[#FCA5A5] hover:bg-[#EF4444]/10 rounded-sm text-sm px-3 py-1.5 disabled:opacity-50 flex items-center gap-1"
                    >
                      <XCircle size={14} /> Reject
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
