import { useState, type ReactNode } from "react";
import type { Check, Status } from "../api";
import { dateTime } from "../format";

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2 text-base font-semibold tracking-tight">
      <img src="/favicon.svg" alt="" className="size-7" /> JobPulse
    </span>
  );
}

export function Notice({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <p role="alert" className={`rounded-lg bg-down/10 px-3 py-2 text-sm text-down ${className}`}>
      {children}
    </p>
  );
}

// Each status has its own symbol and word, so it never depends on colour alone.
const BADGES: Record<Status, { symbol: string; label: string; look: string }> = {
  up: { symbol: "✓", label: "Up", look: "bg-up/10 text-up" },
  down: { symbol: "✕", label: "Down", look: "bg-down text-paper" },
  pending: { symbol: "…", label: "Waiting", look: "bg-wait/10 text-wait" },
  paused: { symbol: "Ⅱ", label: "Paused", look: "bg-soft/10 text-soft" },
};

export function StatusBadge({ status }: { status: Status }) {
  const { symbol, label, look } = BADGES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${look}`}
    >
      <span aria-hidden>{symbol}</span> {label}
    </span>
  );
}

/** One bar per recent check. Failed checks are short as well as red. */
export function CheckBars({ checks, slots = 30 }: { checks: Check[]; slots?: number }) {
  const shown = checks.slice(-slots);
  const failed = shown.filter((check) => !check.ok).length;
  return (
    <div
      role="img"
      aria-label={`Last ${shown.length} checks, ${failed} failed`}
      className="flex h-7 items-end gap-[3px]"
    >
      {Array.from({ length: slots - shown.length }, (_, index) => (
        <span key={`empty-${index}`} className="h-full w-1 rounded-sm bg-line/70" />
      ))}
      {shown.map((check) => (
        <span
          key={check.created_at}
          title={`${dateTime(check.created_at)}: ${check.detail}`}
          className={`w-1 rounded-sm ${check.ok ? "h-full bg-up" : "h-1/2 bg-down"}`}
        />
      ))}
    </div>
  );
}

export function CopyBox({ label, text }: { label: string; text: string }) {
  const [button, setButton] = useState("Copy");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setButton("Copied");
    } catch {
      setButton("Copy it by hand"); // browsers only allow copying on HTTPS or localhost
    }
    window.setTimeout(() => setButton("Copy"), 2000);
  }

  return (
    <div>
      <p className="text-sm font-medium">{label}</p>
      <div className="mt-1 flex items-center gap-2 rounded-lg bg-ink py-1.5 pr-1.5 pl-3 text-paper">
        <code className="min-w-0 flex-1 overflow-x-auto font-mono text-xs whitespace-nowrap">
          {text}
        </code>
        <button onClick={copy} className="rounded-md bg-paper/15 px-2.5 py-1 text-xs hover:bg-paper/25">
          {button}
        </button>
      </div>
    </div>
  );
}
