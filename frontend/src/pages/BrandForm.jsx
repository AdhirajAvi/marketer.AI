import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import api from "../api/axios";
import ErrorMessage from "../components/ErrorMessage";
import Spinner from "../components/Spinner";
import TagInput from "../components/TagInput";

const PLATFORMS = ["LinkedIn", "Instagram", "X", "Facebook"];

const INITIAL_FORM = {
  brandName: "",
  description: "",
  industry: "",
  targetAudience: "",
  writingStyle: "",
  guidelines: "",
  tone: [],
  preferredCTA: [],
  avoidWords: [],
  previousPosts: [],
};

export default function BrandForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();

  const [form, setForm] = useState(INITIAL_FORM);
  const [fetching, setFetching] = useState(isEdit);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!isEdit) return;

    const loadBrand = async () => {
      setFetching(true);
      setError(null);
      try {
        const res = await api.get(`/brands/${id}`);
        const b = res.data.data.brand;
        setForm({
          brandName: b.brandName || "",
          description: b.description || "",
          industry: b.industry || "",
          targetAudience: b.targetAudience || "",
          writingStyle: b.writingStyle || "",
          guidelines: b.guidelines || "",
          tone: b.tone || [],
          preferredCTA: b.preferredCTA || [],
          avoidWords: b.avoidWords || [],
          previousPosts: b.previousPosts || [],
        });
      } catch (err) {
        setError({
          message: err.response?.data?.message || "Failed to load brand",
          errors: err.response?.data?.errors || [],
        });
      } finally {
        setFetching(false);
      }
    };

    loadBrand();
  }, [id, isEdit]);

  const updateField = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const addPreviousPost = () => {
    setForm((prev) => ({
      ...prev,
      previousPosts: [...prev.previousPosts, { platform: "LinkedIn", content: "" }],
    }));
  };

  const updatePreviousPost = (index, field, value) => {
    setForm((prev) => ({
      ...prev,
      previousPosts: prev.previousPosts.map((post, i) =>
        i === index ? { ...post, [field]: value } : post
      ),
    }));
  };

  const removePreviousPost = (index) => {
    setForm((prev) => ({
      ...prev,
      previousPosts: prev.previousPosts.filter((_, i) => i !== index),
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError(null);

    try {
      if (isEdit) {
        await api.put(`/brands/${id}`, form);
      } else {
        await api.post("/brands", form);
      }
      navigate("/dashboard");
    } catch (err) {
      setError({
        message: err.response?.data?.message || "Failed to save brand",
        errors: err.response?.data?.errors || [],
      });
    } finally {
      setSaving(false);
    }
  };

  if (fetching) {
    return <Spinner label="Loading brand..." />;
  }

  return (
    <div className="max-w-2xl mx-auto bg-white border border-slate-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-semibold text-slate-900">
          {isEdit ? "Edit Brand" : "Create Brand"}
        </h1>
        <Link to="/dashboard" className="text-sm text-slate-600 hover:text-slate-900">
          Back to Dashboard
        </Link>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <ErrorMessage error={error} />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Brand Name</label>
            <input
              type="text"
              required
              value={form.brandName}
              onChange={(e) => updateField("brandName", e.target.value)}
              placeholder="MediCare AI"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Industry</label>
            <input
              type="text"
              required
              value={form.industry}
              onChange={(e) => updateField("industry", e.target.value)}
              placeholder="Healthcare Technology"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Description</label>
          <textarea
            required
            rows={3}
            value={form.description}
            onChange={(e) => updateField("description", e.target.value)}
            placeholder="An AI-powered healthcare technology company."
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Target Audience</label>
            <input
              type="text"
              required
              value={form.targetAudience}
              onChange={(e) => updateField("targetAudience", e.target.value)}
              placeholder="Healthcare professionals and patients"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Writing Style</label>
            <input
              type="text"
              required
              value={form.writingStyle}
              onChange={(e) => updateField("writingStyle", e.target.value)}
              placeholder="Simple English with short sentences"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>
        </div>

        <TagInput
          label="Tone (add at least one)"
          values={form.tone}
          onChange={(vals) => updateField("tone", vals)}
          placeholder="e.g. Professional"
        />

        <TagInput
          label="Preferred CTAs (add at least one)"
          values={form.preferredCTA}
          onChange={(vals) => updateField("preferredCTA", vals)}
          placeholder="e.g. Learn More"
        />

        <TagInput
          label="Words to Avoid (optional)"
          values={form.avoidWords}
          onChange={(vals) => updateField("avoidWords", vals)}
          placeholder="e.g. Miracle"
        />

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Brand Guidelines (optional)
          </label>
          <textarea
            rows={3}
            value={form.guidelines}
            onChange={(e) => updateField("guidelines", e.target.value)}
            placeholder="Keep medical claims evidence-grounded."
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>

        {/* Previous social media posts */}
        <div className="pt-2 border-t border-slate-200 space-y-3">
          <div className="flex items-center justify-between">
            <label className="text-sm font-medium text-slate-700">
              Previous Social Media Posts (optional)
            </label>
            <button
              type="button"
              onClick={addPreviousPost}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Post
            </button>
          </div>

          {form.previousPosts.map((post, idx) => (
            <div key={idx} className="border border-slate-200 rounded-md p-3 space-y-2 bg-slate-50">
              <div className="flex items-center justify-between gap-2">
                <select
                  value={post.platform}
                  onChange={(e) => updatePreviousPost(idx, "platform", e.target.value)}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                >
                  {PLATFORMS.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => removePreviousPost(idx)}
                  className="inline-flex items-center gap-1 text-xs text-red-600 hover:text-red-800 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Remove
                </button>
              </div>
              <textarea
                rows={2}
                required
                value={post.content}
                onChange={(e) => updatePreviousPost(idx, "content", e.target.value)}
                placeholder="Paste a previous post example..."
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
          ))}
        </div>

        <div className="flex items-center justify-end gap-3 pt-2">
          <Link
            to="/dashboard"
            className="px-4 py-2 rounded-md border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
          >
            {saving ? "Saving..." : isEdit ? "Update Brand" : "Create Brand"}
          </button>
        </div>
      </form>
    </div>
  );
}
