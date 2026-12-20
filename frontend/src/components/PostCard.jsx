import { useState } from "react";
import { Check, Copy, Pencil, RefreshCw, ThumbsDown, ThumbsUp, X } from "lucide-react";
import api from "../api/axios";
import ErrorMessage from "./ErrorMessage";
import { formatApiError, formatGenerateError } from "../utils/apiErrors";

const MAX_REGENERATIONS = 3;

const STATUS_STYLES = {
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  approved: "bg-emerald-50 text-emerald-800 border-emerald-200",
  rejected: "bg-red-50 text-red-700 border-red-200",
};

export default function PostCard({ post, onPostUpdated }) {
  const [editing, setEditing] = useState(false);
  const [content, setContent] = useState(post.content);
  const [hashtagsText, setHashtagsText] = useState(
    Array.isArray(post.hashtags) ? post.hashtags.join(", ") : ""
  );
  const [cta, setCta] = useState(post.cta);

  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [copied, setCopied] = useState(false);
  const [cardError, setCardError] = useState(null);

  const attemptsLeft = Math.max(
    0,
    MAX_REGENERATIONS - (post.regenerationCount || 0)
  );
  const busy = saving || regenerating || updatingStatus;
  const statusStyle =
    STATUS_STYLES[post.status] || "bg-slate-100 text-slate-700 border-slate-200";

  const startEdit = () => {
    setContent(post.content);
    setHashtagsText(Array.isArray(post.hashtags) ? post.hashtags.join(", ") : "");
    setCta(post.cta);
    setCardError(null);
    setEditing(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setCardError(null);

    const hashtags = hashtagsText
      .split(",")
      .map((tag) => tag.trim().replace(/^#/, ""))
      .filter(Boolean);

    try {
      await api.put(`/posts/${post._id}`, { content, hashtags, cta });
      setEditing(false);
      await onPostUpdated?.();
    } catch (err) {
      setCardError(formatApiError(err, "Failed to update post"));
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (newStatus) => {
    setUpdatingStatus(true);
    setCardError(null);
    try {
      await api.patch(`/posts/${post._id}/status`, { status: newStatus });
      await onPostUpdated?.();
    } catch (err) {
      setCardError(formatApiError(err, "Failed to update post status"));
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleRegenerate = async () => {
    setRegenerating(true);
    setCardError(null);
    try {
      await api.post(`/posts/${post._id}/regenerate`, {});
      await onPostUpdated?.();
    } catch (err) {
      if (err.response?.status === 429) {
        setCardError(formatApiError(err, "Maximum regeneration limit reached"));
      } else {
        setCardError(formatGenerateError(err));
      }
    } finally {
      setRegenerating(false);
    }
  };

  const handleCopy = async () => {
    const hashtagsLine =
      Array.isArray(post.hashtags) && post.hashtags.length > 0
        ? "\n\n" + post.hashtags.map((tag) => `#${tag.replace(/^#/, "")}`).join(" ")
        : "";
    try {
      await navigator.clipboard.writeText(`${post.content}${hashtagsLine}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCardError({ message: "Could not copy to clipboard", errors: [] });
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="px-2.5 py-0.5 rounded-md bg-slate-900 text-white text-xs font-medium">
            {post.platform}
          </span>
          <span
            className={`px-2.5 py-0.5 rounded-full border text-xs font-medium capitalize ${statusStyle}`}
          >
            {post.status}
          </span>
        </div>

        <span className="text-xs text-slate-500">
          {attemptsLeft} {attemptsLeft === 1 ? "attempt" : "attempts"} left
        </span>
      </div>

      <ErrorMessage error={cardError} />

      {editing ? (
        <form onSubmit={handleSaveEdit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Content
            </label>
            <textarea
              rows={5}
              required
              value={content}
              onChange={(e) => setContent(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Hashtags (comma-separated)
            </label>
            <input
              type="text"
              value={hashtagsText}
              onChange={(e) => setHashtagsText(e.target.value)}
              placeholder="AI, Healthcare, Innovation"
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              CTA
            </label>
            <input
              type="text"
              required
              value={cta}
              onChange={(e) => setCta(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
            >
              <Check className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setEditing(false);
                setCardError(null);
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="whitespace-pre-wrap text-sm text-slate-800 leading-relaxed">
            {post.content}
          </p>

          {Array.isArray(post.hashtags) && post.hashtags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {post.hashtags.map((tag, idx) => (
                <span
                  key={`${post._id}-tag-${idx}`}
                  className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-xs"
                >
                  #{tag.replace(/^#/, "")}
                </span>
              ))}
            </div>
          )}

          <div className="pt-2 border-t border-slate-100 text-xs text-slate-600">
            <span className="font-medium text-slate-700">CTA:</span> {post.cta}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-2">
            <button
              type="button"
              disabled={busy}
              onClick={startEdit}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 cursor-pointer"
            >
              <Pencil className="w-3.5 h-3.5" />
              Edit
            </button>

            <button
              type="button"
              disabled={busy || attemptsLeft === 0}
              onClick={handleRegenerate}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${regenerating ? "animate-spin" : ""}`}
              />
              {regenerating ? "Regenerating..." : "Regenerate"}
            </button>

            <button
              type="button"
              disabled={busy || post.status === "approved"}
              onClick={() => handleStatusChange("approved")}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-emerald-200 bg-emerald-50 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-50 cursor-pointer"
            >
              <ThumbsUp className="w-3.5 h-3.5" />
              Approve
            </button>

            <button
              type="button"
              disabled={busy || post.status === "rejected"}
              onClick={() => handleStatusChange("rejected")}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-red-200 bg-red-50 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50 cursor-pointer"
            >
              <ThumbsDown className="w-3.5 h-3.5" />
              Reject
            </button>

            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 cursor-pointer ml-auto"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  Copy
                </>
              )}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
