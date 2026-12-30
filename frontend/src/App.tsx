import { LoaderCircle } from "lucide-react";
import { Navigate, Route, Routes } from "react-router";
import { Layout } from "./components/layout";
import { ErrorState } from "./components/ui/display";
import { SessionProvider, useSession } from "./lib/session";
import { LoginPage } from "./pages/login";
import { PeoplePage } from "./pages/people";
import { PersonPage } from "./pages/person";

export function App() {
  const session = useSession();
  if (session.isPending) {
    return <div className="grid min-h-dvh place-items-center"><LoaderCircle className="size-6 animate-spin text-muted-foreground" /></div>;
  }
  if (session.isError) return <ErrorState error={session.error} retry={() => session.refetch()} />;
  if (!session.data) return <LoginPage />;
  return (
    <SessionProvider user={session.data}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/people" element={<PeoplePage />} />
          <Route path="/people/:id" element={<PersonPage />} />
          <Route path="*" element={<Navigate to="/people" replace />} />
        </Route>
      </Routes>
    </SessionProvider>
  );
}
