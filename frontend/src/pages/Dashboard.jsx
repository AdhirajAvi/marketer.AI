import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import api from "../api/axios";
import BrandCard from "../components/BrandCard";
import ErrorMessage from "../components/ErrorMessage";
import Spinner from "../components/Spinner";
import { useFetch } from "../hooks/useFetch";

export default function Dashboard() {
  const {
    data: brandsData,
    loading: brandsLoading,
    error: brandsError,
    refetch: refetchBrands,
  } = useFetch("/brands");

  const {
    data: campaignsData,
    loading: campaignsLoading,
    error: campaignsError,
    refetch: refetchCampaigns,
  } = useFetch("/campaigns");

  const [deletingBrandId, setDeletingBrandId] = useState(null);
  const [actionError, setActionError] = useState(null);

  const brands = brandsData?.brands || [];
  const campaigns = campaignsData?.campaigns || [];

  const handleDeleteBrand = async (brand) => {
    const confirmed = window.confirm(
      `Delete "${brand.brandName}"? All campaigns and posts under this brand will also be permanently deleted.`
    );
    if (!confirmed) return;

    setDeletingBrandId(brand._id);
    setActionError(null);
    try {
      await api.delete(`/brands/${brand._id}`);
      // Refetch both lists so cascade-deleted campaigns disappear immediately
      await Promise.all([refetchBrands(), refetchCampaigns()]);
    } catch (err) {
      setActionError({
        message: err.response?.data?.message || "Failed to delete brand",
        errors: err.response?.data?.errors || [],
      });
    } finally {
      setDeletingBrandId(null);
    }
  };

  return (
    <div className="space-y-8">
      {/* Header & quick stats */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <div className="flex items-center gap-4 mt-1 text-sm text-slate-600">
            <span>
              Total Brands: <strong className="text-slate-900">{brands.length}</strong>
            </span>
            <span>
              Total Campaigns: <strong className="text-slate-900">{campaigns.length}</strong>
            </span>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link
            to="/brands/new"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-100"
          >
            <Plus className="w-4 h-4" />
            New Brand
          </Link>
          <Link
            to="/campaigns/new"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800"
          >
            <Plus className="w-4 h-4" />
            New Campaign
          </Link>
        </div>
      </div>

      <ErrorMessage error={actionError} />

      {/* Brands Section */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Brands</h2>
        {brandsLoading ? (
          <Spinner label="Loading brands..." />
        ) : brandsError ? (
          <ErrorMessage error={brandsError} />
        ) : brands.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-lg p-6 text-sm text-slate-600">
            No brands yet.{" "}
            <Link to="/brands/new" className="font-medium text-slate-900 underline">
              Create your first brand
            </Link>{" "}
            to get started.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {brands.map((brand) => (
              <BrandCard
                key={brand._id}
                brand={brand}
                onDelete={handleDeleteBrand}
                deleting={deletingBrandId === brand._id}
              />
            ))}
          </div>
        )}
      </section>

      {/* Campaigns Section */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Campaigns</h2>
        {campaignsLoading ? (
          <Spinner label="Loading campaigns..." />
        ) : campaignsError ? (
          <ErrorMessage error={campaignsError} />
        ) : campaigns.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-lg p-6 text-sm text-slate-600">
            No campaigns yet.{" "}
            <Link to="/campaigns/new" className="font-medium text-slate-900 underline">
              Create your first campaign
            </Link>
            .
          </div>
        ) : (
          <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-200">
            {campaigns.map((campaign) => (
              <Link
                key={campaign._id}
                to={`/campaigns/${campaign._id}`}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-4 hover:bg-slate-50 transition-colors"
              >
                <div>
                  <p className="text-sm font-semibold text-slate-900">{campaign.title}</p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Brand: {campaign.brandId?.brandName || "Unknown Brand"}
                  </p>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium capitalize">
                    {campaign.status}
                  </span>
                  <span className="text-slate-500">
                    {new Date(campaign.createdAt).toLocaleDateString()}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
