"use client";
import Link from "next/link";
import { FormEvent, ReactNode, useState, useSyncExternalStore } from "react";
import { login } from "../lib/api";
import { clearToken, getToken, subscribeToken } from "../lib/auth";
import { Tile } from "./Skeleton";

function LoginScreen() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(password);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not log in");
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 px-4">
      <form onSubmit={submit} className="flex w-full max-w-sm flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-8 shadow-sm">
        <div>
          <h1 className="text-lg font-semibold text-gray-900">BIOAI PO Generator</h1>
          <p className="mt-1 text-sm text-gray-500">Enter the team password to continue.</p>
        </div>
        <input
          type="password"
          autoFocus
          autoComplete="current-password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-sky-400"
        />
        {error && <p className="text-sm text-red-700">⚠ {error}</p>}
        <button
          type="submit"
          disabled={busy || !password}
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-600 disabled:cursor-not-allowed disabled:bg-gray-300"
        >
          {busy ? "Checking…" : "Log in"}
        </button>
      </form>
    </div>
  );
}

/** Shows the login screen until there is a valid session, then the app with its nav bar. */
export default function AuthGate({ children }: { children: ReactNode }) {
  // undefined during server render / hydration, so nothing flashes before we know
  const token = useSyncExternalStore(subscribeToken, getToken, () => undefined);

  if (token === undefined) {
    return (
      <div className="mx-auto mt-24 flex w-full max-w-sm flex-col gap-3 px-4">
        <Tile className="h-6 w-2/3" />
        <Tile className="h-10 w-full" />
        <Tile className="h-10 w-full" />
      </div>
    );
  }
  if (token === null) return <LoginScreen />;

  return (
    <>
      <nav className="flex items-center justify-end gap-5 border-b border-gray-200 bg-white px-6 py-2 text-sm">
        <Link href="/" className="mr-auto font-semibold text-gray-800">BIOAI PO Generator</Link>
        <Link href="/" className="text-gray-600 hover:text-sky-700">New PO</Link>
        <Link href="/pos" className="text-gray-600 hover:text-sky-700">All POs</Link>
        <button onClick={clearToken} className="text-gray-400 hover:text-gray-700">Log out</button>
      </nav>
      {children}
    </>
  );
}
