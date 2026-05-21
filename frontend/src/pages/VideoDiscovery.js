import React, { useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { MagnifyingGlass, VideoCamera, Spinner } from "@phosphor-icons/react";

export default function VideoDiscovery() {
  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [description, setDescription] = useState("");
  const [maxResults, setMaxResults] = useState(20);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  const handleDiscover = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const { data } = await api.post("/videos/discover", {
        category, subcategory, description, max_results: maxResults
      });
      setResult(data);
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
              <input
                data-testid="discovery-category"
                value={category}
                onChange={e => setCategory(e.target.value)}
                required
                placeholder="e.g., Sports, Cooking, Technology"
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2"
              />
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Subcategory</label>
              <input
                data-testid="discovery-subcategory"
                value={subcategory}
                onChange={e => setSubcategory(e.target.value)}
                required
                placeholder="e.g., Football, Baking, AI"
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2"
              />
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Description</label>
              <textarea
                data-testid="discovery-description"
                value={description}
                onChange={e => setDescription(e.target.value)}
                required
                rows={3}
                placeholder="Describe what kind of videos you're looking for..."
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2 resize-none"
              />
            </div>
            <div>
              <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Max Results</label>
              <input
                data-testid="discovery-max-results"
                type="number"
                value={maxResults}
                onChange={e => setMaxResults(parseInt(e.target.value))}
                min={5} max={50}
                className="w-32 bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]"
              />
            </div>
            {error && <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}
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

        {result && (
          <div data-testid="discovery-result" className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6">
            <div className="flex items-center gap-3 mb-4">
              <VideoCamera size={20} className="text-[#5EEAD4]" weight="duotone" />
              <span className="text-[#F8FAFC] font-medium">{result.discovered_count} videos discovered</span>
            </div>
            <div>
              <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2">Queries Used</p>
              <div className="flex flex-wrap gap-2">
                {result.queries_used?.map((q, i) => (
                  <span key={i} className="bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-1 text-xs text-[#94A3B8]">{q}</span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
