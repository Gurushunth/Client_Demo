import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/display";
import { FormField, Input } from "@/components/ui/form";
import { api } from "@/lib/api";
import { replaceSession } from "@/lib/session";
import type { User } from "@/lib/types";

export function LoginPage() {
  const client = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const passwordBox = useRef<HTMLInputElement>(null);
  const demo = useQuery({
    queryKey: ["demo-accounts"],
    queryFn: () => api.get<{ email: string; role: string }[]>("/auth/demo-accounts"),
    retry: false,
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = await api.post<User>("/auth/login", { email, password });
      replaceSession(client, user);
    } catch (e) {
      setError((e as Error).message);
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center bg-rail p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3 text-white">
          <img src="/icon.svg" alt="" className="size-10 rounded-lg ring-1 ring-white/20" />
          <div>
            <p className="text-lg leading-tight font-semibold">People Data Portal</p>
            <p className="text-rail-foreground">One register for every organisation</p>
          </div>
        </div>
        <form onSubmit={submit} className="grid gap-4 rounded-xl bg-card p-6 shadow-2xl">
          <h1 className="text-base font-semibold">Sign in</h1>
          {error && <Notice tone="bad">{error}</Notice>}
          <FormField label="E-mail">
            {(id) => (
              <Input id={id} type="email" autoComplete="username" required autoFocus
                value={email} onChange={(e) => setEmail(e.target.value)} />
            )}
          </FormField>
          <FormField label="Password">
            {(id) => (
              <Input id={id} ref={passwordBox} type="password" autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} />
            )}
          </FormField>
          <Button type="submit" busy={busy}>Sign in</Button>
          {!!demo.data?.length && (
            <div className="border-t pt-4">
              <p className="mb-2 text-[13px] text-muted-foreground">Demo accounts (passwords are in your .env file)</p>
              <div className="grid gap-1">
                {demo.data.map((account) => (
                  <button
                    key={account.email} type="button"
                    className="flex justify-between gap-3 rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-muted"
                    onClick={() => { setEmail(account.email); passwordBox.current?.focus(); }}
                  >
                    <span className="font-medium">{account.role}</span>
                    <span className="truncate text-muted-foreground">{account.email}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </form>
      </div>
    </main>
  );
}
