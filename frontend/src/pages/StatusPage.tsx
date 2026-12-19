import { useEffect } from "react";
import { useParams } from "react-router";
import type { PublicMonitor } from "../api";
import { Logo, Notice, StatusBadge } from "../components/ui";
import { ago, percent } from "../format";
import { useApi } from "../hooks";

export default function StatusPage() {
  const { slug } = useParams();
  const { data: monitors, error, reload } = useApi<PublicMonitor[]>(`/status/${slug}`);

  // Visitors aren't logged in, so there are no live updates. Ask every 30 seconds.
  useEffect(() => {
    const timer = window.setInterval(() => void reload(), 30_000);
    return () => window.clearInterval(timer);
  }, [reload]);

  const down = monitors?.filter((monitor) => monitor.status === "down").length ?? 0;

  return (
    <main className="mx-auto max-w-2xl px-4 py-12">
      {error && <Notice>{error}</Notice>}
      {monitors && (
        <>
          <h1
            className={`rounded-xl px-6 py-5 text-xl font-semibold text-white ${down ? "bg-down" : "bg-up"}`}
          >
            {down
              ? `✕ ${down} ${down === 1 ? "service is" : "services are"} down`
              : "✓ No known problems"}
          </h1>
          <ul className="card mt-6 divide-y divide-line">
            {monitors.length === 0 && (
              <li className="p-5 text-soft">Nothing has been shared here yet.</li>
            )}
            {monitors.map((monitor, index) => (
              <li key={index} className="flex items-center justify-between gap-4 px-5 py-4">
                <span>
                  <span className="block font-medium">{monitor.name}</span>
                  <span className="text-sm text-soft">
                    {percent(monitor.uptime_7d)} over 7 days. Updated {ago(monitor.last_checked_at)}
                  </span>
                </span>
                <StatusBadge status={monitor.status} />
              </li>
            ))}
          </ul>
        </>
      )}
      <footer className="mt-10 flex justify-center opacity-70">
        <Logo />
      </footer>
    </main>
  );
}
