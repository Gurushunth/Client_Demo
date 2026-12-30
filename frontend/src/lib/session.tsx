import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect } from "react";
import { ApiError, api } from "./api";
import type { Meta, User } from "./types";

const SessionContext = createContext<User | null>(null);

export function useCurrentUser() {
  const user = useContext(SessionContext);
  if (!user) throw new Error("useCurrentUser needs a signed-in user");
  return user;
}

export const useSession = () =>
  useQuery<User | null, Error>({
    queryKey: ["me"],
    queryFn: () =>
      api.get<User>("/auth/me").catch((error) => {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }),
    staleTime: Number.POSITIVE_INFINITY,
  });

export const useMeta = () =>
  useQuery({ queryKey: ["meta"], queryFn: () => api.get<Meta>("/meta"), staleTime: 5 * 60_000 });

/** Switch user (or sign out) and drop every record cached for the previous one. */
export function replaceSession(client: QueryClient, user: User | null) {
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
  client.setQueryData(["me"], user);
}

export function SessionProvider({ user, children }: { user: User; children: ReactNode }) {
  const client = useQueryClient();
  useEffect(() => {
    const signedOut = () => replaceSession(client, null);
    window.addEventListener("portal:signed-out", signedOut);
    return () => window.removeEventListener("portal:signed-out", signedOut);
  }, [client]);
  return <SessionContext.Provider value={user}>{children}</SessionContext.Provider>;
}
