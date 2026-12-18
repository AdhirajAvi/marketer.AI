import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../api/axios";
import ErrorMessage from "../components/ErrorMessage";
import Spinner from "../components/Spinner";
import { useFetch } from "../hooks/useFetch";
import { formatApiError, formatGenerateError } from "../utils/apiErrors";

export default function CampaignCreate() {
  const navigate = useNavigate();
  const formRef = useRef(null);
  const { data: brandsData, loading: brandsLoading, error: brandsError } = useFetch("/brands");
  const brands = brandsData?.brands || [];

  const [brandId, setBrandId] = useState("");
  const [title, setTitle] = useState("");
  const [blogContent, setBlogContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);

  // Preselect the first brand once loaded
  useEffect(() => {
    if (!brandId && brands.length > 0) {
      setBrandId(brands[0]._id);
    }
  }, [brands, brandId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError(null);

    try {
      const res = await api.post("/campaigns", { brandId, title, blogContent });
      const created = res.data.data.campaign;
      navigate(`/campaigns/${created._id}`);
    } catch (err) {
      setError(formatApiError(err, "Failed to create campaign"));
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndGenerate = async () => {
    if (formRef.current && !formRef.current.reportValidity()) {
      return;
    }

    setGenerating(true);
    setError(null);

    let created;
    try {
      const res = await api.post("/campaigns", { brandId, title, blogContent });
      created = res.data.data.campaign;
    } catch (err) {
      setError(formatApiError(err, "Failed to create campaign"));
      setGenerating(false);
      return;
    }

    try {
      await api.post(`/campaigns/${created._id}/generate`);
      navigate(`/campaigns/${created._id}`);
    } catch (genErr) {
      // Campaign exists as "failed", so open its detail page and show the error there
      navigate(`/campaigns/${created._id}`, {
        state: { generateError: formatGenerateError(genErr) },
      });
    } finally {
      setGenerating(false);
    }
  };

  if (brandsLoading) {
    return <Spinner label="Loading brands..." />;
  }

  return (
    <div className="max-w-2xl mx-auto bg-white border border-slate-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-semibold text-slate-900">New Campaign</h1>
        <Link to="/dashboard" className="text-sm text-slate-600 hover:text-slate-900">
          Back to Dashboard
        </Link>
      </div>

      {brandsError ? (
        <ErrorMessage error={brandsError} />
      ) : brands.length === 0 ? (
        <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
          You need at least one brand before creating a campaign.{" "}
          <Link to="/brands/new" className="font-medium text-slate-900 underline">
            Create a Brand
          </Link>
        </div>
      ) : (
        <form ref={formRef} onSubmit={handleSubmit} className="space-y-4">
          <ErrorMessage error={error} />

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Brand</label>
            <select
              required
              value={brandId}
              onChange={(e) => setBrandId(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            >
              {brands.map((brand) => (
                <option key={brand._id} value={brand._id}>
                  {brand.brandName} ({brand.industry})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Campaign / Blog Title
            </label>
            <input
              type="text"
              required
              maxLength={200}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="10 Ways AI Is Transforming Healthcare"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-sm font-medium text-slate-700">Blog Content</label>
              <span className="text-xs text-slate-500">{blogContent.length} characters</span>
            </div>
            <textarea
              required
              rows={10}
              value={blogContent}
              onChange={(e) => setBlogContent(e.target.value)}
              placeholder="Paste your blog article here..."
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          {generating && (
            <Spinner label="Generating 10 social posts... This can take up to a minute." />
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <button
              type="button"
              disabled={saving || generating}
              onClick={handleSaveAndGenerate}
              className="px-4 py-2 rounded-md bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
            >
              {generating ? "Generating..." : "Save & Generate Posts"}
            </button>

            <div className="flex items-center gap-2">
              <Link
                to="/dashboard"
                className="px-4 py-2 rounded-md border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Cancel
              </Link>
              <button
                type="submit"
                disabled={saving || generating}
                className="px-5 py-2 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
              >
                {saving ? "Saving..." : "Save Draft"}
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
