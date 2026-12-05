import { useCallback, useEffect, useRef, useState } from "react";

import { fetchStats } from "../services/stats";
import type { StatsResponse } from "../types/repository";

interface StatsState {
  stats: StatsResponse | null;
  error: string | null;
  loading: boolean;
  refresh: () => Promise<void>;
}

export function useStats(): StatsState {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const requestId = useRef(0);

  const refresh = useCallback(async () => {
    const id = requestId.current + 1;
    requestId.current = id;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchStats();
      if (requestId.current !== id) {
        return;
      }
      setStats(data);
    } catch (caught) {
      if (requestId.current !== id) {
        return;
      }
      setStats(null);
      setError(caught instanceof Error ? caught.message : "Unable to load repository stats.");
    } finally {
      if (requestId.current === id) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { stats, error, loading, refresh };
}
