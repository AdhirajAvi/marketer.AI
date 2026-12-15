import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Home() {
  const { user } = useAuth();
  const navigate = useNavigate();

  // Redirect logged-in users directly to the dashboard
  useEffect(() => {
    if (user) {
      navigate("/dashboard", { replace: true });
    }
  }, [user, navigate]);

  return (
    <div className="max-w-3xl mx-auto py-12">
      <div className="bg-white border border-slate-200 rounded-lg p-8 text-center">
        <h1 className="text-3xl font-bold text-slate-900 tracking-tight">
          BrandForge AI
        </h1>
        <p className="text-base text-slate-600 mt-3 max-w-xl mx-auto">
          Turn one blog into 10 social posts that sound like your brand.
        </p>

        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          <Link
            to="/register"
            className="px-5 py-2.5 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800"
          >
            Get Started
          </Link>
          <Link
            to="/login"
            className="px-5 py-2.5 rounded-md border border-slate-300 bg-white text-slate-700 text-sm font-medium hover:bg-slate-100"
          >
            Login
          </Link>
        </div>
      </div>

      <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <p className="text-xs font-semibold text-slate-500 uppercase">Step 1</p>
          <p className="text-sm font-medium text-slate-900 mt-1">1. Create a brand</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <p className="text-xs font-semibold text-slate-500 uppercase">Step 2</p>
          <p className="text-sm font-medium text-slate-900 mt-1">2. Paste a blog</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <p className="text-xs font-semibold text-slate-500 uppercase">Step 3</p>
          <p className="text-sm font-medium text-slate-900 mt-1">3. Review 10 posts</p>
        </div>
      </div>
    </div>
  );
}
