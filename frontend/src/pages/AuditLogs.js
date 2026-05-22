import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { ClockCounterClockwise } from "@phosphor-icons/react";

export default function AuditLogs() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/audit-logs?limit=100").then(r => setLogs(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, []);

  return (
    <DashboardLayout title="Audit Logs">
      <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
        <div className="overflow-x-auto max-h-[70vh] overflow-y-auto">
          <table className="w-full" data-testid="audit-table">
            <thead className="sticky top-0 bg-[#0F0F0F]">
              <tr className="border-b border-[#1A2222]">
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Timestamp</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">User</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Action</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Details</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={4} className="p-6 text-center text-[#94A3B8]">Loading...</td></tr>
              ) : logs.length === 0 ? (
                <tr><td colSpan={4} className="p-6 text-center text-[#475569]">No audit logs yet</td></tr>
              ) : (
                logs.map((log, i) => (
                  <tr key={log.id || `${log.timestamp}-${i}`} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]">
                    <td className="p-3 font-mono text-xs text-[#94A3B8] whitespace-nowrap">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="p-3 text-[#94A3B8]">{log.user_email}</td>
                    <td className="p-3">
                      <span className="bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-0.5 text-xs font-mono text-[#5EEAD4]">
                        {log.action}
                      </span>
                    </td>
                    <td className="p-3 max-w-md truncate text-[#94A3B8]">{log.details}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </DashboardLayout>
  );
}
