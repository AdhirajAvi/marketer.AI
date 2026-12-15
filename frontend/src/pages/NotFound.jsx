import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="max-w-md mx-auto mt-16 bg-white border border-slate-200 rounded-lg p-8 text-center">
      <p className="text-sm font-medium text-slate-500">404</p>
      <h1 className="text-xl font-semibold text-slate-900 mt-1">Page not found</h1>
      <p className="text-sm text-slate-600 mt-2">
        The page you are looking for does not exist.
      </p>
      <Link
        to="/"
        className="inline-block mt-5 px-4 py-2 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800"
      >
        Go to Home
      </Link>
    </div>
  );
}
