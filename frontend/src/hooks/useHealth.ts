import { useCallback, useEffect, useRef, useState } from "react";

import { fetchHealth } from "../services/health";
import type { HealthResponse } from "../types/health";

interface HealthState {
  health: HealthResponse | null;
  error: string | null;
  loading: boolean;
  refresh: () => Promise<void>;
}

export function useHealth(): HealthState {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const requestId = useRef(0);

  const refresh = useCallback(async () => {
    const id = requestId.current + 1;
    requestId.current = id;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealth();
      if (requestId.current !== id) {
        return;
      }
      setHealth(data);
    } catch (caught) {
      if (requestId.current !== id) {
        return;
      }
      setHealth(null);
      setError(caught instanceof Error ? caught.message : "Unable to reach the API.");
    } finally {
      if (requestId.current === id) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { health, error, loading, refresh };
}
