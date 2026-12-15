export default function ErrorMessage({ error }) {
  if (!error) return null;

  const message = typeof error === "string" ? error : error.message;
  const errors = typeof error === "object" && Array.isArray(error.errors) ? error.errors : [];

  if (!message && errors.length === 0) return null;

  return (
    <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      {message && <p className="font-medium">{message}</p>}
      {errors.length > 0 && (
        <ul className="mt-1 list-disc list-inside space-y-0.5">
          {errors.map((err, idx) => (
            <li key={`${err.field || "err"}-${idx}`}>
              {err.field ? <span className="font-medium">{err.field}: </span> : null}
              {err.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
