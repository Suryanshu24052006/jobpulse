import { useState, type FormEvent } from "react";
import { api, errorText, type User } from "../api";
import { CopyBox, Notice } from "../components/ui";

export default function SettingsPage({
  user,
  onChange,
}: {
  user: User;
  onChange: (user: User) => void;
}) {
  const [webhook, setWebhook] = useState(user.alert_webhook ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function attempt(action: () => Promise<string>) {
    setMessage("");
    setError("");
    try {
      setMessage(await action());
    } catch (problem) {
      setError(errorText(problem));
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    void attempt(async () => {
      onChange(await api<User>("/me", "PATCH", { alert_webhook: webhook || null }));
      return webhook ? "Saved." : "Alerts are off.";
    });
  }

  const sendTest = () =>
    attempt(async () => {
      await api("/me/test-alert", "POST");
      return "Sent. Check your channel.";
    });

  const statusUrl = `${window.location.origin}/status/${user.status_slug}`;

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-soft">Signed in as {user.email}</p>
      </div>

      <form onSubmit={save} className="card space-y-4 p-5">
        <div>
          <h2 className="font-semibold">Alerts</h2>
          <p className="text-sm text-soft">
            Paste a Slack or Discord webhook. We'll post there when something breaks and again when
            it's fixed.
          </p>
        </div>
        <label className="block text-sm font-medium">
          Webhook URL
          <input
            className="field"
            type="url"
            placeholder="https://discord.com/api/webhooks/…"
            value={webhook}
            onChange={(event) => setWebhook(event.target.value)}
          />
        </label>
        {error && <Notice>{error}</Notice>}
        {message && (
          <p role="status" className="text-sm text-up">
            {message}
          </p>
        )}
        <div className="flex gap-2">
          <button className="button-main">Save</button>
          <button
            type="button"
            className="button"
            disabled={!user.alert_webhook}
            onClick={sendTest}
          >
            Send a test
          </button>
        </div>
      </form>

      <section className="card space-y-3 p-5">
        <div>
          <h2 className="font-semibold">Public status page</h2>
          <p className="text-sm text-soft">
            Anyone with this link can see the monitors you chose to share. Names and uptime only,
            never addresses.
          </p>
        </div>
        <CopyBox label="Link" text={statusUrl} />
        <a href={statusUrl} target="_blank" rel="noreferrer" className="inline-block text-sm underline">
          Open the page
        </a>
      </section>
    </div>
  );
}
