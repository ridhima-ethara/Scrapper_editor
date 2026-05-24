import React, { useState, useEffect } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { Link } from "react-router-dom";
import { MagnifyingGlass, VideoCamera, Spinner, DownloadSimple, ClockCounterClockwise } from "@phosphor-icons/react";

export default function VideoDiscovery() {
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [description, setDescription] = useState("");
  const [maxResults, setMaxResults] = useState(20);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/videos/categories").then(r => setCategories(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!job?.job_id || !["queued", "running"].includes(job.status)) return undefined;
    const interval = setInterval(async () => {
      try {
        const { data } = await api.get(`/videos/discover/jobs/${job.job_id}`);
        setJob(data);
        if (data.status === "completed") {
          setResult({
            discovered_count: data.discovered_count,
            queries_used: data.queries_used,
            requested_results: data.requested_results,
            processed_candidates: data.processed_candidates,
            raw_candidates: data.raw_candidates,
            mode: "async",
          });
        }
        if (data.status === "failed") {
          setError(data.error || "Large discovery job failed.");
        }
      } catch (err) {
        setError(formatApiError(err.response?.data?.detail));
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [job?.job_id, job?.status]);

  // Get unique category names
  const categoryNames = [...new Set(categories.map(c => c.category))];
  // Get subcategories for selected category
  const subcategories = categories.filter(c => c.category === category);

  const handleCategoryChange = (val) => {
    setCategory(val);
    setSubcategory("");
    setDescription("");
  };

  const handleSubcategoryChange = (val) => {
    setSubcategory(val);
    const match = categories.find(c => c.category === category && c.subcategory === val);
    if (match) setDescription(match.description);
  };

  const handleDiscover = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    setJob(null);
    try {
      const requestedResults = Number.parseInt(maxResults, 10);
      const { data } = await api.post("/videos/discover", {
        category, subcategory, description, max_results: Number.isFinite(requestedResults) ? requestedResults : 0
      });
      if (data.mode === "async") {
        setJob(data);
      } else {
        setResult(data);
      }
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally {
      setLoading(false);
    }
  };

  return (
    <DashboardLayout title="Video Discovery">
      <div className="max-w-2xl space-y-6">
        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6">
          <h3 className="text-lg font-semibold text-[#F8FAFC] mb-4" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
            Discover Videos from YouTube
          </h3>
          <form onSubmit={handleDiscover} className="space-y-4">
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Category</label>
              <select
                data-testid="discovery-category"
                value={category}
                onChange={e => handleCategoryChange(e.target.value)}
                required
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2.5 appearance-none"
              >
                <option value="">Select Category</option>
                {categoryNames.map(c => (
                  <option key={c} value={c}>{c.replace(/_/g, " ")}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Sub Category</label>
              <select
                data-testid="discovery-subcategory"
                value={subcategory}
                onChange={e => handleSubcategoryChange(e.target.value)}
                required
                disabled={!category}
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2.5 appearance-none disabled:opacity-50"
              >
                <option value="">Select Sub Category</option>
                {subcategories.map(s => (
                  <option key={s.subcategory} value={s.subcategory}>{s.subcategory}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Description</label>
              <textarea
                data-testid="discovery-description"
                value={description}
                onChange={e => setDescription(e.target.value)}
                required
                rows={3}
                placeholder="Description will auto-fill when you select a subcategory..."
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2 resize-none"
              />
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Max Results</label>
              <div className="space-y-2">
                <input
                  data-testid="discovery-max-results"
                  type="number"
                  value={maxResults}
                  onChange={e => {
                    const next = Number.parseInt(e.target.value, 10);
                    setMaxResults(Number.isFinite(next) ? next : "");
                  }}
                  min={1}
                  max={5000}
                  className="w-40 bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]"
                />
                <div className="flex flex-wrap gap-2">
                  {[50, 250, 1000, 2500].map(value => (
                    <button
                      key={value}
                      type="button"
                      onClick={() => setMaxResults(value)}
                      className={`px-2.5 py-1 rounded-sm text-xs border transition-colors ${maxResults === value ? "bg-[#0D9488] border-[#0D9488] text-white" : "bg-[#141414] border-[#1A2222] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
                    >
                      {value}
                    </button>
                  ))}
                </div>
                <p className="text-xs text-[#64748B]">
                  Requests above 200 run as a background job automatically so you can ask for 1000+ videos without holding the page open.
                </p>
              </div>
            </div>
            {error && <div data-testid="discovery-error" className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}
            <button
              data-testid="discover-button"
              type="submit"
              disabled={loading}
              className="bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-6 py-2.5 disabled:opacity-50 flex items-center gap-2"
            >
              {loading ? <Spinner size={16} className="animate-spin" /> : <MagnifyingGlass size={16} />}
              {loading ? "Discovering..." : "Discover Videos"}
            </button>
          </form>
        </div>

        {job && ["queued", "running"].includes(job.status) && (
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6 space-y-4" data-testid="discovery-job-status">
            <div className="flex items-center gap-3">
              <ClockCounterClockwise size={20} className="text-[#5EEAD4]" weight="duotone" />
              <div>
                <p className="text-[#F8FAFC] font-medium">Large discovery job is running</p>
                <p className="text-xs text-[#94A3B8]">
                  Job {job.job_id} · {job.status}
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-3">
                <p className="text-[10px] uppercase tracking-[0.1em] text-[#64748B]">Requested</p>
                <p className="text-lg font-semibold text-white">{job.requested_results || job.target_results || maxResults}</p>
              </div>
              <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-3">
                <p className="text-[10px] uppercase tracking-[0.1em] text-[#64748B]">Discovered</p>
                <p className="text-lg font-semibold text-white">{job.discovered_count || 0}</p>
              </div>
              <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-3">
                <p className="text-[10px] uppercase tracking-[0.1em] text-[#64748B]">Processed</p>
                <p className="text-lg font-semibold text-white">{job.processed_candidates || 0}</p>
              </div>
            </div>
            {job.queries_used?.length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2">Queries Planned</p>
                <div className="flex flex-wrap gap-2">
                  {job.queries_used.map((query, index) => (
                    <span key={`${query}-${index}`} className="bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-1 text-xs text-[#94A3B8]">
                      {query}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {result && (
          <div data-testid="discovery-result" className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6">
            <div className="flex items-center gap-3 mb-4">
              <VideoCamera size={20} className="text-[#5EEAD4]" weight="duotone" />
              <span className="text-[#F8FAFC] font-medium">{result.discovered_count} videos discovered</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
              <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-3">
                <p className="text-[10px] uppercase tracking-[0.1em] text-[#64748B]">Requested</p>
                <p className="text-[#F8FAFC] font-semibold">{result.requested_results || maxResults}</p>
              </div>
              <div className="bg-[#141414] border border-[#1A2222] rounded-sm p-3">
                <p className="text-[10px] uppercase tracking-[0.1em] text-[#64748B]">Candidate Pool Checked</p>
                <p className="text-[#F8FAFC] font-semibold">{result.processed_candidates || 0}</p>
              </div>
            </div>
            <div>
              <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2">Queries Used</p>
              <div className="flex flex-wrap gap-2">
                {result.queries_used?.map((q, i) => (
                  <span key={i} className="bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-1 text-xs text-[#94A3B8]">{q}</span>
                ))}
              </div>
            </div>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link
                to="/exports"
                className="inline-flex items-center gap-2 bg-[#141414] border border-[#1A2222] hover:border-[#0D9488] text-[#F8FAFC] rounded-sm px-4 py-2 text-sm transition-colors"
              >
                <DownloadSimple size={16} />
                Export Discovered Videos
              </Link>
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
