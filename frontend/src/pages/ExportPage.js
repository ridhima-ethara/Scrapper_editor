import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { DownloadSimple, Export as ExportIcon, FileArrowDown, Spinner } from "@phosphor-icons/react";

const DISCOVERY_STATUSES = ["ALL", "NEW", "IN_REVIEW", "APPROVED", "REJECTED", "BLACKLISTED"];
const DISCOVERY_SAMPLING = [
  { value: "all", label: "All matching rows" },
  { value: "balanced", label: "Balanced sample" },
];

function triggerDownload(response, fallbackName) {
  const blob = new Blob([response.data]);
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  const disposition = response.headers?.["content-disposition"] || "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  link.href = url;
  link.setAttribute("download", match?.[1] || fallbackName);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export default function ExportPage() {
  const [dataset, setDataset] = useState("approved");
  const [format, setFormat] = useState("xlsx");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [status, setStatus] = useState("ALL");
  const [sampling, setSampling] = useState("all");
  const [limit, setLimit] = useState("");

  useEffect(() => {
    api.get("/videos/categories").then(r => setCategories(r.data)).catch(() => {});
  }, []);

  const categoryNames = [...new Set(categories.map(c => c.category))];
  const subcategories = categories.filter(c => c.category === category);

  const handleCategoryChange = (nextCategory) => {
    setCategory(nextCategory);
    setSubcategory("");
  };

  const handleExport = async () => {
    setLoading(true);
    setError("");
    try {
      if (dataset === "approved") {
        const response = await api.post("/export", { format }, { responseType: "blob" });
        triggerDownload(response, `approved_tasks.${format === "xlsx" ? "xlsx" : "csv"}`);
      } else {
        const params = { format, sampling, status };
        if (category) params.category = category;
        if (subcategory) params.subcategory = subcategory;
        if (limit !== "") {
          const parsed = Number.parseInt(limit, 10);
          if (Number.isFinite(parsed) && parsed > 0) params.limit = parsed;
        }
        const response = await api.get("/export/candidate-videos", {
          params,
          responseType: "blob",
        });
        triggerDownload(response, `candidate_videos.${format === "xlsx" ? "xlsx" : "csv"}`);
      }
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally {
      setLoading(false);
    }
  };

  return (
    <DashboardLayout title="Exports">
      <div className="max-w-4xl space-y-6">
        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6 space-y-6">
          <div className="flex items-center gap-3">
            <FileArrowDown size={24} className="text-[#5EEAD4]" weight="duotone" />
            <div>
              <h3 className="text-lg font-semibold text-[#F8FAFC]" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
                Export Platform Data
              </h3>
              <p className="text-sm text-[#94A3B8] mt-1">
                Download approved tasks or the discovered YouTube candidate pool.
              </p>
            </div>
          </div>

          <div>
            <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2 block">Dataset</label>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <button
                type="button"
                data-testid="dataset-approved"
                onClick={() => setDataset("approved")}
                className={`text-left rounded-sm border p-4 transition-colors ${dataset === "approved" ? "border-[#0D9488] bg-[#0D9488]/10" : "border-[#1A2222] bg-[#141414] hover:border-[#0D9488]/40"}`}
              >
                <p className="text-sm font-semibold text-[#F8FAFC]">Approved Tasks</p>
                <p className="text-xs text-[#94A3B8] mt-1">Exports the final approved dataset with prompts, metadata, and Drive links.</p>
              </button>
              <button
                type="button"
                data-testid="dataset-candidates"
                onClick={() => setDataset("candidates")}
                className={`text-left rounded-sm border p-4 transition-colors ${dataset === "candidates" ? "border-[#0D9488] bg-[#0D9488]/10" : "border-[#1A2222] bg-[#141414] hover:border-[#0D9488]/40"}`}
              >
                <p className="text-sm font-semibold text-[#F8FAFC]">Discovered Videos</p>
                <p className="text-xs text-[#94A3B8] mt-1">Exports discovered candidate videos, including category, channel, technical metadata, and source links.</p>
              </button>
            </div>
          </div>

          <div>
            <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2 block">Format</label>
            <div className="flex gap-3">
              {["csv", "xlsx"].map(f => (
                <button
                  key={f}
                  type="button"
                  data-testid={`format-${f}`}
                  onClick={() => setFormat(f)}
                  className={`px-4 py-2 rounded-sm text-sm font-medium border transition-colors ${format === f ? "bg-[#0D9488] text-white border-[#0D9488]" : "bg-[#141414] border-[#1A2222] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
                >
                  {f.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {dataset === "candidates" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Category</label>
                <select
                  value={category}
                  onChange={e => handleCategoryChange(e.target.value)}
                  className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2.5"
                >
                  <option value="">All Categories</option>
                  {categoryNames.map(name => (
                    <option key={name} value={name}>{name.replace(/_/g, " ")}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Sub Category</label>
                <select
                  value={subcategory}
                  onChange={e => setSubcategory(e.target.value)}
                  disabled={!category}
                  className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2.5 disabled:opacity-50"
                >
                  <option value="">All Sub Categories</option>
                  {subcategories.map(item => (
                    <option key={item.subcategory} value={item.subcategory}>{item.subcategory}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Status</label>
                <select
                  value={status}
                  onChange={e => setStatus(e.target.value)}
                  className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2.5"
                >
                  {DISCOVERY_STATUSES.map(item => (
                    <option key={item} value={item}>{item.replace(/_/g, " ")}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Sampling</label>
                <select
                  value={sampling}
                  onChange={e => setSampling(e.target.value)}
                  className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2.5"
                >
                  {DISCOVERY_SAMPLING.map(item => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-2">
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Limit</label>
                <input
                  data-testid="candidate-export-limit"
                  type="number"
                  min={0}
                  max={25000}
                  value={limit}
                  onChange={e => setLimit(e.target.value)}
                  placeholder="Leave blank to export all matching rows"
                  className="w-full md:w-72 bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2.5"
                />
                <div className="flex flex-wrap gap-2 mt-2">
                  {[500, 1000, 2500].map(value => (
                    <button
                      key={value}
                      type="button"
                      onClick={() => setLimit(String(value))}
                      className="px-2.5 py-1 rounded-sm text-xs border border-[#1A2222] bg-[#141414] text-[#94A3B8] hover:text-[#F8FAFC]"
                    >
                      {value}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setLimit("")}
                    className="px-2.5 py-1 rounded-sm text-xs border border-[#1A2222] bg-[#141414] text-[#94A3B8] hover:text-[#F8FAFC]"
                  >
                    All
                  </button>
                </div>
                <p className="text-xs text-[#64748B] mt-2">
                  Use a blank limit for the full matching export. Use balanced sampling when you want category/subcategory coverage rather than the latest rows only.
                </p>
              </div>
            </div>
          )}

          {error && (
            <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">
              {error}
            </div>
          )}

          <button
            data-testid="export-button"
            onClick={handleExport}
            disabled={loading}
            className="w-full md:w-auto bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-5 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {loading ? <Spinner size={16} className="animate-spin" /> : <DownloadSimple size={16} />}
            {loading ? "Exporting..." : `Download ${dataset === "approved" ? "Approved Tasks" : "Discovered Videos"}`}
          </button>

          <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-4 flex items-start gap-3">
            <ExportIcon size={18} className="text-[#5EEAD4] mt-0.5" />
            <p className="text-sm text-[#94A3B8]">
              Large discovery requests can now queue 1000+ candidates in one run. After they land in the candidate pool, come here to export the discovered videos for review or offline analysis.
            </p>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
