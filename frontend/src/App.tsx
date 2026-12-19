import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes } from "react-router";
import { ApiError, api, errorText, type User } from "./api";
import { Logo, Notice } from "./components/ui";
import AuthPage from "./pages/AuthPage";
import Dashboard from "./pages/Dashboard";
import MonitorPage from "./pages/MonitorPage";
import SettingsPage from "./pages/SettingsPage";
import StatusPage from "./pages/StatusPage";

export default function App() {
  return (
    <Routes>
      <Route path="/status/:slug" element={<StatusPage />} />
      <Route path="*" element={<SignedInArea />} />
    </Routes>
  );
}

function SignedInArea() {
  // undefined = still checking, null = signed out
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState("");

  useEffect(() => {
    api<User>("/me")
      .then(setUser)
      .catch((problem) => {
        if (problem instanceof ApiError && problem.status === 401) setUser(null);
        else setError(errorText(problem));
      });
  }, []);

  if (error) return <Notice className="m-8">{error}</Notice>;
  if (user === undefined) return null;
  if (user === null) return <AuthPage onSignIn={setUser} />;

  const signOut = () => api("/auth/logout", "POST").then(() => setUser(null));
  const link = ({ isActive }: { isActive: boolean }) =>
    isActive ? "font-medium" : "text-soft hover:text-ink";

  return (
    <>
      <header className="border-b border-line bg-card">
        <nav className="mx-auto flex max-w-5xl items-center gap-6 px-4 py-3 text-sm">
          <Link to="/" className="mr-auto">
            <Logo />
          </Link>
          <NavLink to="/" end className={link}>
            Monitors
          </NavLink>
          <NavLink to="/settings" className={link}>
            Settings
          </NavLink>
          <button onClick={signOut} className="text-soft hover:text-ink">
            Log out
          </button>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Routes>
          <Route index element={<Dashboard />} />
          <Route path="monitors/:id" element={<MonitorPage />} />
          <Route path="settings" element={<SettingsPage user={user} onChange={setUser} />} />
          <Route
            path="*"
            element={
              <p>
                That page doesn't exist. <Link to="/" className="underline">Go to your monitors</Link>
              </p>
            }
          />
        </Routes>
      </main>
    </>
  );
}
