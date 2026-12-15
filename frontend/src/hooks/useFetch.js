import { useCallback, useEffect, useState } from "react";
import api from "../api/axios";

/**
 * Fetch data from a backend endpoint and return { data, loading, error, refetch }.
 */
export function useFetch(url) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(Boolean(url));
  const [error, setError] = useState(null);

  const fetchData = useCallback(async () => {
    if (!url) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await api.get(url);
      setData(res.data.data);
    } catch (err) {
      setError({
        message: err.response?.data?.message || "Failed to load data",
        errors: err.response?.data?.errors || [],
      });
    } finally {
      setLoading(false);
    }
  }, [url]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { data, loading, error, refetch: fetchData };
}
