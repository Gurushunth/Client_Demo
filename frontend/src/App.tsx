import { LoaderCircle } from "lucide-react";
import { Navigate, Route, Routes } from "react-router";
import { Layout } from "./components/layout";
import { ErrorState } from "./components/ui/display";
import { SessionProvider, useSession } from "./lib/session";
import { AdminPage } from "./pages/admin";
import { AuditPage } from "./pages/audit";
import { DashboardPage } from "./pages/dashboard";
import { ComparePage, DuplicatesPage } from "./pages/duplicates";
import { CampaignPage, EmailPage } from "./pages/email";
import { ExportsPage } from "./pages/exports";
import { ImportPage } from "./pages/import";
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
          <Route path="/" element={<DashboardPage />} />
          <Route path="/people" element={<PeoplePage />} />
          <Route path="/people/:id" element={<PersonPage />} />
          {session.data.can_email && <Route path="/email" element={<EmailPage />} />}
          {session.data.can_email && <Route path="/email/:id" element={<CampaignPage />} />}
          {session.data.is_admin && <Route path="/duplicates" element={<DuplicatesPage />} />}
          {session.data.is_admin && <Route path="/duplicates/:id" element={<ComparePage />} />}
          {session.data.is_admin && <Route path="/import" element={<ImportPage />} />}
          {session.data.is_admin && <Route path="/audit" element={<AuditPage />} />}
          {session.data.is_admin && <Route path="/admin" element={<AdminPage />} />}
          <Route path="/exports" element={<ExportsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </SessionProvider>
  );
}
