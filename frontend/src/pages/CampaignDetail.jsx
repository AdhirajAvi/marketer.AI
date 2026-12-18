import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { RefreshCw, Sparkles, Trash2 } from "lucide-react";
import api from "../api/axios";
import ErrorMessage from "../components/ErrorMessage";
import PostTabs from "../components/PostTabs";
import Spinner from "../components/Spinner";
import { useFetch } from "../hooks/useFetch";
import { formatApiError, formatGenerateError } from "../utils/apiErrors";

export default function CampaignDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const {
    data,
    loading,
    error,
    refetch: refetchCampaign,
  } = useFetch(`/campaigns/${id}`);
  const campaign = data?.campaign;

  const {
    data: postsData,
    loading: postsLoading,
    error: postsError,
    refetch: refetchPosts,
  } = useFetch(campaign?.status === "completed" ? `/campaigns/${id}/posts` : null);
  const posts = postsData?.posts || [];

  const [deleting, setDeleting] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [actionError, setActionError] = useState(
    location.state?.generateError || null
  );

  const handleDelete = async () => {
    const confirmed = window.confirm(
      `Delete campaign "${campaign.title}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    setDeleting(true);
    setActionError(null);
    try {
      await api.delete(`/campaigns/${id}`);
      navigate("/dashboard");
    } catch (err) {
      setActionError(formatApiError(err, "Failed to delete campaign"));
      setDeleting(false);
    }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    setActionError(null);
    try {
      await api.post(`/campaigns/${id}/generate`);
      await refetchCampaign();
      await refetchPosts();
    } catch (err) {
      setActionError(formatGenerateError(err));
      await refetchCampaign();
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return <Spinner label="Loading campaign..." />;
  }

  if (error) {
    return (
      <div className="max-w-2xl mx-auto space-y-4">
        <ErrorMessage error={error} />
        <Link to="/dashboard" className="inline-block text-sm text-slate-700 underline">
          Back to Dashboard
        </Link>
      </div>
    );
  }

  if (!campaign) return null;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <Link to="/dashboard" className="text-sm text-slate-600 hover:text-slate-900">
          ← Back to Dashboard
        </Link>
        <button
          type="button"
          disabled={deleting}
          onClick={handleDelete}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50 cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
          {deleting ? "Deleting..." : "Delete Campaign"}
        </button>
      </div>

      <ErrorMessage error={actionError} />

      <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">{campaign.title}</h1>
            <p className="text-sm text-slate-500 mt-1">
              Brand:{" "}
              <span className="font-medium text-slate-700">
                {campaign.brandId?.brandName || "Unknown Brand"}
              </span>
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 text-xs font-medium capitalize">
            {campaign.status}
          </span>
        </div>

        <div className="pt-4 border-t border-slate-200">
          <h2 className="text-sm font-semibold text-slate-700 mb-2">Source Blog Content</h2>
          <div className="whitespace-pre-wrap text-sm text-slate-700 bg-slate-50 border border-slate-200 rounded-md p-4">
            {campaign.blogContent}
          </div>
        </div>
      </div>

      {(campaign.status === "draft" || campaign.status === "failed") && (
        <div className="bg-white border border-slate-200 rounded-lg p-6 text-center space-y-3">
          <p className="text-sm text-slate-600">
            {campaign.status === "failed"
              ? "Previous generation failed. Retry to generate 10 platform-specific posts."
              : "This campaign is a draft. Generate 10 platform-specific social posts from your blog."}
          </p>
          {generating ? (
            <Spinner label="Generating 10 social posts... This can take up to a minute." />
          ) : (
            <button
              type="button"
              disabled={generating || deleting}
              onClick={handleGenerate}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              {campaign.status === "failed" ? "Retry Generation" : "Generate Posts"}
            </button>
          )}
        </div>
      )}

      {campaign.status === "processing" && (
        <div className="bg-white border border-slate-200 rounded-lg p-6 text-center space-y-3">
          <p className="text-sm text-slate-600">
            Posts are currently being generated for this campaign. Click Refresh to check for updates.
          </p>
          <button
            type="button"
            onClick={refetchCampaign}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
      )}

      {campaign.status === "completed" && (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">
            Generated Posts ({posts.length})
          </h2>
          {postsLoading ? (
            <Spinner label="Loading generated posts..." />
          ) : postsError ? (
            <ErrorMessage error={postsError} />
          ) : (
            <PostTabs posts={posts} onPostUpdated={refetchPosts} />
          )}
        </section>
      )}
    </div>
  );
}
