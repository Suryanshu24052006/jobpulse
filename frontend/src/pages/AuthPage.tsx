import { useState, type FormEvent } from "react";
import { api, errorText, type User } from "../api";
import { Logo, Notice } from "../components/ui";

export default function AuthPage({ onSignIn }: { onSignIn: (user: User) => void }) {
  const [isNew, setIsNew] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const path = isNew ? "/auth/register" : "/auth/login";
      onSignIn(await api<User>(path, "POST", { email, password }));
    } catch (problem) {
      setError(errorText(problem));
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid min-h-screen max-w-5xl items-center gap-12 px-6 py-12 md:grid-cols-2">
      <section>
        <Logo />
        <h1 className="mt-8 text-4xl leading-tight font-semibold tracking-tight text-balance">
          Your backup job stopped three weeks ago. Did anyone notice?
        </h1>
        <p className="mt-4 max-w-md text-soft">
          Cron jobs don't complain when they break. They just go quiet. JobPulse listens for that
          silence, keeps an eye on your websites too, and messages you when something is wrong.
        </p>
        <pre className="mt-8 overflow-x-auto rounded-lg bg-ink p-4 font-mono text-xs leading-6 text-white">
          <span className="text-white/50"># one line at the end of your cron job{"\n"}</span>
          0 2 * * * ./backup.sh && curl -fsS your-ping-link
        </pre>
      </section>

      <form onSubmit={submit} className="card space-y-4 p-6">
        <h2 className="text-lg font-semibold">{isNew ? "Create an account" : "Log in"}</h2>
        <label className="block text-sm font-medium">
          Email
          <input
            className="field"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input
            className="field"
            type="password"
            autoComplete={isNew ? "new-password" : "current-password"}
            required
            minLength={8}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          {isNew && <span className="mt-1 block text-xs text-soft">At least 8 characters</span>}
        </label>
        {error && <Notice>{error}</Notice>}
        <button className="button-main w-full" disabled={busy}>
          {isNew ? "Create account" : "Log in"}
        </button>
        <button
          type="button"
          className="w-full text-sm text-soft underline"
          onClick={() => {
            setIsNew(!isNew);
            setError("");
          }}
        >
          {isNew ? "I already have an account" : "I'm new here"}
        </button>
      </form>
    </main>
  );
}
