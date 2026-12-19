import { useState } from "react";
import { Link, useNavigate } from "react-router";
import type { Monitor } from "../api";
import MonitorForm from "../components/MonitorForm";
import { CheckBars, Notice, StatusBadge } from "../components/ui";
import { ago, duration, percent } from "../format";
import { useApi, useClock } from "../hooks";

function headline(monitors: Monitor[]): string {
  const down = monitors.filter((monitor) => monitor.status === "down");
  if (down.length === 1) return `${down[0].name} is down`;
  if (down.length > 1) return `${down.length} monitors are down`;
  if (monitors.some((monitor) => monitor.status === "up")) return "Everything is running";
  return "Waiting for the first results";
}

// Problems first, then everything else in the order it was added.
const problemsFirst = (a: Monitor, b: Monitor) =>
  Number(b.status === "down") - Number(a.status === "down");

export default function Dashboard() {
  const { data: monitors, error } = useApi<Monitor[]>("/monitors", true);
  const [adding, setAdding] = useState(false);
  const navigate = useNavigate();
  useClock();

  if (error) return <Notice>{error}</Notice>;
  if (!monitors) return <p className="text-soft">Loading…</p>;

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          {monitors.length ? headline(monitors) : "Nothing to watch yet"}
        </h1>
        <button className="button-main" onClick={() => setAdding(true)}>
          Add monitor
        </button>
      </div>

      {monitors.length === 0 ? (
        <p className="card p-8 text-soft">
          Add a website and we'll visit it every few minutes. Or add a cron job and it will report
          to us whenever it finishes.
        </p>
      ) : (
        <ul className="card divide-y divide-line overflow-hidden">
          {[...monitors].sort(problemsFirst).map((monitor) => (
            <li key={monitor.id}>
              <Link
                to={`/monitors/${monitor.id}`}
                className="grid grid-cols-[1fr_auto] items-center gap-x-6 gap-y-3 px-5 py-4 hover:bg-paper md:grid-cols-[1fr_auto_4.5rem_5.5rem]"
              >
                <span className="min-w-0">
                  <span className="block truncate font-medium">{monitor.name}</span>
                  <span className="block truncate text-sm text-soft">
                    {monitor.kind === "http" ? "Website" : "Job"}, every{" "}
                    {duration(monitor.interval_seconds)}. {monitor.kind === "http" ? "Checked" : "Last ping"}{" "}
                    {ago(monitor.last_checked_at)}
                  </span>
                </span>
                <span className="order-last col-span-2 md:order-none md:col-span-1">
                  <CheckBars checks={monitor.recent} />
                </span>
                <span className="hidden text-right md:block">
                  <span className="block font-mono text-sm">{percent(monitor.uptime_24h)}</span>
                  <span className="block text-xs text-soft">24 hours</span>
                </span>
                <span className="text-right">
                  <StatusBadge status={monitor.status} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {adding && (
        <MonitorForm
          onClose={() => setAdding(false)}
          onSaved={(monitor) => navigate(`/monitors/${monitor.id}`)}
        />
      )}
    </>
  );
}
