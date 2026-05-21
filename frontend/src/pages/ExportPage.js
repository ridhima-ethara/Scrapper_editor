import React, { useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { Export as ExportIcon, FileArrowDown, Spinner } from "@phosphor-icons/react";

export default function ExportPage() {
  const [format, setFormat] = useState("csv");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleExport = async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.post("/export", { format }, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `export.${format === "xlsx" ? "xlsx" : "csv"}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError("Export failed. Make sure there are approved tasks.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <DashboardLayout title="Export Dataset">
      <div className="max-w-md">
        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6 space-y-6">
          <div className="flex items-center gap-3">
            <FileArrowDown size={24} className="text-[#5EEAD4]" weight="duotone" />
            <h3 className="text-lg font-semibold text-[#F8FAFC]" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>Export Approved Tasks</h3>
          </div>

          <div>
            <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2 block">Format</label>
            <div className="flex gap-3">
              {["csv", "xlsx"].map(f => (
                <button
                  key={f}
                  data-testid={`format-${f}`}
                  onClick={() => setFormat(f)}
                  className={`px-4 py-2 rounded-sm text-sm font-medium border transition-colors ${format === f ? "bg-[#0D9488] text-white border-[#0D9488]" : "bg-[#141414] border-[#1A2222] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
                >
                  {f.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {error && <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}

          <button
            data-testid="export-button"
            onClick={handleExport}
            disabled={loading}
            className="w-full bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {loading ? <Spinner size={16} className="animate-spin" /> : <ExportIcon size={16} />}
            {loading ? "Exporting..." : "Download Export"}
          </button>
        </div>
      </div>
    </DashboardLayout>
  );
}
