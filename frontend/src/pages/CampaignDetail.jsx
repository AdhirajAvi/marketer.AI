import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Trash2 } from "lucide-react";
import api from "../api/axios";
import ErrorMessage from "../components/ErrorMessage";
import Spinner from "../components/Spinner";
import { useFetch } from "../hooks/useFetch";

export default function CampaignDetail() {
  const { id } = useParams();
  const navigate = useNavigate();

  const { data, loading, error } = useFetch(`/campaigns/${id}`);
  const campaign = data?.campaign;

  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);

  const handleDelete = async () => {
    const confirmed = window.confirm(
      `Delete campaign "${campaign.title}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    setDeleting(true);
    setDeleteError(null);
    try {
      await api.delete(`/campaigns/${id}`);
      navigate("/dashboard");
    } catch (err) {
      setDeleteError({
        message: err.response?.data?.message || "Failed to delete campaign",
        errors: err.response?.data?.errors || [],
      });
      setDeleting(false);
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

      <ErrorMessage error={deleteError} />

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

      <div className="bg-white border border-dashed border-slate-300 rounded-lg p-6 text-center text-sm text-slate-500">
        Generated posts will appear here (Phase 3)
      </div>
    </div>
  );
}
