import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "./api";

/** Loads data from the API. With `live`, loads it again whenever the server says it changed. */
export function useApi<T>(path: string, live = false) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setData(await api<T>(path));
      setError("");
    } catch (problem) {
      setError(errorText(problem));
    }
  }, [path]);

  useEffect(() => {
    setData(null);
    void reload();
    if (!live) return;

    const events = new EventSource("/api/events");
    let timer: number | undefined;
    // Several monitors can change at the same moment, so wait and load once.
    const soon = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void reload(), 250);
    };
    events.onmessage = soon;
    events.onopen = soon; // also runs after a reconnect, to catch what we missed
    return () => {
      events.close();
      window.clearTimeout(timer);
    };
  }, [path, live, reload]);

  return { data, error, reload };
}

/** Redraws the component now and then, so "2 min ago" stays true. */
export function useClock(everyMs = 10_000) {
  const [, setTick] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setTick((tick) => tick + 1), everyMs);
    return () => window.clearInterval(timer);
  }, [everyMs]);
}
