import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, errorText, type MonitorDetail } from "../api";
import LatencyChart from "../components/LatencyChart";
import MonitorForm from "../components/MonitorForm";
import { CheckBars, CopyBox, Notice, StatusBadge } from "../components/ui";
import { ago, dateTime, duration, percent } from "../format";
import { useApi, useClock } from "../hooks";

export default function MonitorPage() {
  const { id } = useParams();
  const { data: monitor, error, reload } = useApi<MonitorDetail>(`/monitors/${id}`, true);
  const [editing, setEditing] = useState(false);
  const [problem, setProblem] = useState("");
  const navigate = useNavigate();
  useClock();

  if (error) return <Notice>{error}</Notice>;
  if (!monitor) return <p className="text-soft">Loading…</p>;

  const isJob = monitor.kind === "heartbeat";
  const paused = monitor.status === "paused";
  const pingUrl = `${window.location.origin}/api/ping/${monitor.ping_token}`;

  async function run(action: Promise<unknown>, after: () => unknown) {
    try {
      await action;
      setProblem("");
      after();
    } catch (failure) {
      setProblem(errorText(failure));
    }
  }

  function remove() {
    if (window.confirm(`Delete "${monitor!.name}" and all its history?`)) {
      void run(api(`/monitors/${id}`, "DELETE"), () => navigate("/"));
    }
  }

  const facts = [
    ["Uptime, 24 hours", percent(monitor.uptime_24h)],
    [isJob ? "Runs every" : "Checked every", duration(monitor.interval_seconds)],
    [isJob ? "Last ping" : "Last check", ago(monitor.last_checked_at)],
    ["Last result", monitor.recent.at(-1)?.detail ?? "None yet"],
  ];

  return (
    <div className="space-y-6">
      <div>
        <Link to="/" className="text-sm text-soft hover:text-ink">
          ← All monitors
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{monitor.name}</h1>
          <StatusBadge status={monitor.status} />
          <div className="ml-auto flex gap-2">
            <button
              className="button"
              onClick={() => run(api(`/monitors/${id}`, "PATCH", { paused: !paused }), reload)}
            >
              {paused ? "Resume" : "Pause"}
            </button>
            <button className="button" onClick={() => setEditing(true)}>
              Edit
            </button>
            <button className="button text-down" onClick={remove}>
              Delete
            </button>
          </div>
        </div>
        {monitor.url && (
          <a
            href={monitor.url}
            target="_blank"
            rel="noreferrer"
            className="text-sm break-all text-soft underline"
          >
            {monitor.url}
          </a>
        )}
      </div>

      {problem && <Notice>{problem}</Notice>}

      <dl className="card grid grid-cols-2 gap-px overflow-hidden bg-line md:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label} className="bg-card px-5 py-4">
            <dt className="text-xs text-soft">{label}</dt>
            <dd className="mt-1 font-medium">{value}</dd>
          </div>
        ))}
      </dl>

      {isJob && (
        <section className="card space-y-4 p-5">
          <div>
            <h2 className="font-semibold">Connect your job</h2>
            <p className="text-sm text-soft">
              Call this link when the job finishes. The clock starts at the first ping. If the next
              one is more than {duration(monitor.grace_seconds)} late, you'll get an alert. Keep the
              link private.
            </p>
          </div>
          <CopyBox label="When the job works" text={`curl -fsS ${pingUrl}`} />
          <CopyBox label="When it fails (optional)" text={`curl -fsS ${pingUrl}/fail`} />
        </section>
      )}

      <section className="card p-5">
        <h2 className="mb-4 font-semibold">{isJob ? "Recent pings" : "Response time"}</h2>
        {isJob ? (
          <CheckBars checks={monitor.recent} slots={60} />
        ) : (
          <LatencyChart checks={monitor.recent} />
        )}
      </section>

      <section className="card p-5">
        <h2 className="mb-3 font-semibold">Incidents</h2>
        {monitor.incidents.length === 0 ? (
          <p className="text-sm text-soft">None so far.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {monitor.incidents.map((incident) => {
              const end = incident.resolved_at ? Date.parse(incident.resolved_at) : Date.now();
              const length = duration(Math.round((end - Date.parse(incident.started_at)) / 1000));
              return (
                <li key={incident.id} className="flex flex-wrap justify-between gap-2 py-3">
                  <span>
                    <b className="font-medium">{incident.cause}</b>
                    <span className="block text-soft">Started {dateTime(incident.started_at)}</span>
                  </span>
                  {incident.resolved_at ? (
                    <span className="text-up">✓ Fixed after {length}</span>
                  ) : (
                    <span className="font-medium text-down">✕ Down for {length}</span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {editing && (
        <MonitorForm
          monitor={monitor}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            void reload();
          }}
        />
      )}
    </div>
  );
}
