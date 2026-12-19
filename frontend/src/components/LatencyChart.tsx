import { useState } from "react";
import type { Check } from "../api";
import { dateTime } from "../format";

const WIDTH = 720;
const HEIGHT = 160;

/** Response time of each check. Failed checks have no time, so the line breaks there. */
export default function LatencyChart({ checks }: { checks: Check[] }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const times = checks.flatMap((check) => check.latency_ms ?? []);
  if (times.length < 2) {
    return <p className="text-sm text-soft">The chart appears after a couple of checks.</p>;
  }

  const top = Math.max(...times) * 1.15;
  const x = (index: number) => (index / (checks.length - 1)) * WIDTH;
  const y = (ms: number) => HEIGHT - (ms / top) * HEIGHT;

  let path = "";
  let drawing = false;
  checks.forEach((check, index) => {
    if (check.latency_ms !== null) {
      path += `${drawing ? "L" : "M"}${x(index).toFixed(1)},${y(check.latency_ms).toFixed(1)}`;
    }
    drawing = check.latency_ms !== null;
  });

  const average = Math.round(times.reduce((sum, ms) => sum + ms, 0) / times.length);
  const active = hovered === null ? null : checks[hovered];

  return (
    <figure>
      <figcaption className="mb-3 flex flex-wrap justify-between gap-x-4 text-sm text-soft">
        <span>
          Average <b className="font-mono text-ink">{average} ms</b>, slowest{" "}
          <b className="font-mono text-ink">{Math.max(...times)} ms</b>
        </span>
        <span aria-live="polite">
          {active && `${dateTime(active.created_at)}: ${active.latency_ms ?? "no"} ${active.latency_ms === null ? "response" : "ms"}`}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="none"
        className="h-40 w-full overflow-visible"
        role="img"
        aria-label={`Response times of ${checks.length} checks. Average ${average} ms, slowest ${Math.max(...times)} ms, ${checks.filter((check) => !check.ok).length} failed.`}
        onMouseLeave={() => setHovered(null)}
        onMouseMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const position = (event.clientX - box.left) / box.width;
          const index = Math.round(position * (checks.length - 1));
          setHovered(Math.min(checks.length - 1, Math.max(0, index)));
        }}
      >
        {[0, 0.5, 1].map((part) => (
          <line
            key={part}
            x2={WIDTH}
            y1={part * HEIGHT}
            y2={part * HEIGHT}
            className="stroke-line"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {checks.map(
          (check, index) =>
            !check.ok && (
              <line
                key={check.created_at}
                x1={x(index)}
                x2={x(index)}
                y1={HEIGHT - 14}
                y2={HEIGHT}
                className="stroke-down"
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
              />
            ),
        )}
        <path
          d={path}
          fill="none"
          className="stroke-up"
          strokeWidth={2}
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
        {hovered !== null && (
          <line
            x1={x(hovered)}
            x2={x(hovered)}
            y2={HEIGHT}
            className="stroke-soft"
            vectorEffect="non-scaling-stroke"
          />
        )}
      </svg>
      <div className="mt-2 flex justify-between text-xs text-soft">
        <span>{dateTime(checks[0].created_at)}</span>
        <span>{dateTime(checks[checks.length - 1].created_at)}</span>
      </div>
    </figure>
  );
}
