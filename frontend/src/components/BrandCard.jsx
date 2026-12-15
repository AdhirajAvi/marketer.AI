import { Link } from "react-router-dom";
import { Pencil, Trash2 } from "lucide-react";

export default function BrandCard({ brand, onDelete, deleting }) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col justify-between gap-3">
      <div>
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-base font-semibold text-slate-900">{brand.brandName}</h3>
          <span className="text-xs font-medium text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
            {brand.industry}
          </span>
        </div>
        <p className="text-sm text-slate-600 mt-1 line-clamp-2">{brand.description}</p>
        {brand.tone?.length > 0 && (
          <div className="flex flex-wrap gap-1 mt-2">
            {brand.tone.map((t) => (
              <span
                key={t}
                className="text-xs bg-slate-100 text-slate-700 px-2 py-0.5 rounded-full"
              >
                {t}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center gap-2 pt-2 border-t border-slate-100">
        <Link
          to={`/brands/${brand._id}/edit`}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100"
        >
          <Pencil className="w-3.5 h-3.5" />
          Edit
        </Link>
        <button
          type="button"
          disabled={deleting}
          onClick={() => onDelete(brand)}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50 cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
          {deleting ? "Deleting..." : "Delete"}
        </button>
      </div>
    </div>
  );
}
