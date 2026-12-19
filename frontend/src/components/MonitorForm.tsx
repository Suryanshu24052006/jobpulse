import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, errorText, type Monitor } from "../api";
import { duration } from "../format";
import { Notice } from "./ui";

const INTERVALS = {
  http: [30, 60, 300, 900, 3600],
  heartbeat: [300, 900, 3600, 21600, 86400, 604800],
};
const GRACES = [60, 300, 900, 3600, 21600];

interface Props {
  monitor?: Monitor; // given when editing
  onClose: () => void;
  onSaved: (monitor: Monitor) => void;
}

export default function MonitorForm({ monitor, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [kind, setKind] = useState(monitor?.kind ?? "http");
  const [name, setName] = useState(monitor?.name ?? "");
  const [url, setUrl] = useState(monitor?.url ?? "");
  const [interval, setInterval] = useState(monitor?.interval_seconds ?? 300);
  const [grace, setGrace] = useState(monitor?.grace_seconds ?? 300);
  const [isPublic, setIsPublic] = useState(monitor?.is_public ?? false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => dialog.current?.showModal(), []);

  function chooseKind(next: Monitor["kind"]) {
    setKind(next);
    setInterval(next === "http" ? 300 : 86400);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    const body = {
      name,
      interval_seconds: interval,
      grace_seconds: grace,
      is_public: isPublic,
      ...(kind === "http" && { url }),
    };
    try {
      onSaved(
        monitor
          ? await api<Monitor>(`/monitors/${monitor.id}`, "PATCH", body)
          : await api<Monitor>("/monitors", "POST", { ...body, kind }),
      );
    } catch (problem) {
      setError(errorText(problem));
      setSaving(false);
    }
  }

  const choices = (list: number[], current: number) =>
    [...new Set([...list, current])]
      .sort((a, b) => a - b)
      .map((seconds) => (
        <option key={seconds} value={seconds}>
          {duration(seconds)}
        </option>
      ));

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="form-title"
      className="m-auto w-full max-w-md rounded-xl p-6 bg-card text-ink backdrop:bg-black/50"
    >
      <form onSubmit={save} className="space-y-4">
        <h2 id="form-title" className="text-lg font-semibold">
          {monitor ? "Edit monitor" : "Add a monitor"}
        </h2>

        {!monitor && (
          <fieldset className="grid grid-cols-2 gap-2">
            <legend className="mb-1 text-sm font-medium">What do you want to watch?</legend>
            {(["http", "heartbeat"] as const).map((option) => (
              <label
                key={option}
                className="rounded-lg border border-line p-3 text-sm has-checked:border-up has-checked:bg-up/5"
              >
                <input
                  type="radio"
                  name="kind"
                  className="mr-2 accent-up"
                  checked={kind === option}
                  onChange={() => chooseKind(option)}
                />
                <b className="font-medium">{option === "http" ? "A website" : "A scheduled job"}</b>
                <span className="mt-1 block text-xs text-soft">
                  {option === "http" ? "We visit it for you" : "It calls us when it's done"}
                </span>
              </label>
            ))}
          </fieldset>
        )}

        <label className="block text-sm font-medium">
          Name
          <input
            className="field"
            required
            maxLength={80}
            placeholder={kind === "http" ? "My website" : "Nightly backup"}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>

        {kind === "http" && (
          <label className="block text-sm font-medium">
            Address
            <input
              className="field"
              type="url"
              required
              placeholder="https://example.com"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
          </label>
        )}

        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm font-medium">
            {kind === "http" ? "Check every" : "Job runs every"}
            <select
              className="field"
              value={interval}
              onChange={(event) => setInterval(Number(event.target.value))}
            >
              {choices(INTERVALS[kind], interval)}
            </select>
          </label>
          {kind === "heartbeat" && (
            <label className="block text-sm font-medium">
              Can be late by
              <select
                className="field"
                value={grace}
                onChange={(event) => setGrace(Number(event.target.value))}
              >
                {choices(GRACES, grace)}
              </select>
            </label>
          )}
        </div>

        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="accent-up"
            checked={isPublic}
            onChange={(event) => setIsPublic(event.target.checked)}
          />
          Show on my public status page
        </label>

        {error && <Notice>{error}</Notice>}

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button-main" disabled={saving}>
            {monitor ? "Save changes" : "Add monitor"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
