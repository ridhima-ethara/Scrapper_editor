import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { CheckCircle, XCircle, Prohibit, FileArrowDown, Spinner } from "@phosphor-icons/react";

export default function Submissions() {
  const [tab, setTab] = useState("APPROVED");
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportFmt, setExportFmt] = useState("csv");

  useEffect(() => {
    setLoading(true);
    api.get(`/admin/submissions?status=${tab}`).then(r => setItems(r.data)).catch(() => setItems([])).finally(() => setLoading(false));
  }, [tab]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const response = await api.post("/export", { format: exportFmt }, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `export.${exportFmt === "xlsx" ? "xlsx" : "csv"}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (err) {
      console.error("Export failed:", err);
    }
    setExporting(false);
  };

  const tabs = [
    { key: "APPROVED", label: "Approved", icon: CheckCircle, color: "text-emerald-400" },
    { key: "REJECTED", label: "Rejected", icon: XCircle, color: "text-red-400" },
    { key: "BLACKLISTED", label: "Blacklisted", icon: Prohibit, color: "text-amber-400" },
  ];

  return (
    <DashboardLayout title="Submissions">
      <div className="space-y-5 max-w-7xl">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div className="flex gap-2">
            {tabs.map(t => (
              <button key={t.key} data-testid={`tab-${t.key.toLowerCase()}`} onClick={() => setTab(t.key)}
                className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all border ${
                  tab === t.key ? "bg-white/[0.06] border-teal-500/30 text-white shadow-sm" : "border-[#161A1A] text-slate-400 hover:text-white hover:bg-white/[0.03]"
                }`}>
                <t.icon size={14} className={t.color} weight="fill" /> {t.label}
              </button>
            ))}
          </div>

          {/* Export button - only in Submissions */}
          {tab === "APPROVED" && (
            <div className="flex items-center gap-2">
              <select value={exportFmt} onChange={e => setExportFmt(e.target.value)}
                className="bg-[#0C0C0C] border border-[#161A1A] rounded-lg text-xs text-white px-2 py-2 focus:outline-none focus:ring-1 focus:ring-teal-500">
                <option value="csv">CSV</option>
                <option value="xlsx">Excel</option>
              </select>
              <button data-testid="export-button" onClick={handleExport} disabled={exporting}
                className="bg-teal-500/10 text-teal-400 hover:bg-teal-500/20 border border-teal-500/20 rounded-lg text-xs font-semibold px-4 py-2 disabled:opacity-50 flex items-center gap-2 transition-all">
                {exporting ? <Spinner size={12} className="animate-spin" /> : <FileArrowDown size={14} />}
                Export
              </button>
            </div>
          )}
        </div>

        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="submissions-table">
              <thead>
                <tr className="border-b border-[#161A1A]">
                  {tab === "BLACKLISTED" ? (
                    <>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Video</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Reason</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Rejected By</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Date</th>
                    </>
                  ) : (
                    <>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Task ID</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Video</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Tasker</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Category</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Prompt</th>
                      <th className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">Drive</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={6} className="p-8 text-center text-slate-500">Loading...</td></tr>
                ) : items.length === 0 ? (
                  <tr><td colSpan={6} className="p-8 text-center text-slate-600">No items found</td></tr>
                ) : (
                  items.map((item, i) => (
                    <tr key={item.id || item.video_id || `sub-${i}`} className="border-b border-[#161A1A]/50 hover:bg-white/[0.02] transition-colors text-sm text-white">
                      {tab === "BLACKLISTED" ? (
                        <>
                          <td className="p-4">{item.title || item.video_id}</td>
                          <td className="p-4 text-red-300">{item.reason}</td>
                          <td className="p-4 text-slate-400">{item.rejected_by}</td>
                          <td className="p-4 text-slate-500 text-xs">{item.rejected_at?.split("T")[0]}</td>
                        </>
                      ) : (
                        <>
                          <td className="p-4 font-mono text-xs text-slate-500">{item.id?.slice(0, 8)}</td>
                          <td className="p-4">{item.title || item.video_id}</td>
                          <td className="p-4 text-slate-400">{item.tasker_email}</td>
                          <td className="p-4 text-xs">{item.category}/{item.subcategory}</td>
                          <td className="p-4 max-w-xs truncate text-slate-400 text-xs">{item.prompt}</td>
                          <td className="p-4">{item.drive_link ? <a href={item.drive_link} target="_blank" rel="noreferrer" className="text-teal-400 hover:underline text-xs">View</a> : <span className="text-slate-600 text-xs">—</span>}</td>
                        </>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
