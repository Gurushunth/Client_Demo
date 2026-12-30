import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, ScrollText } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui/display";
import { Select } from "@/components/ui/form";
import { Pager } from "@/components/ui/pager";
import { Table, Td, Tr } from "@/components/ui/table";
import { api } from "@/lib/api";
import { count, moment } from "@/lib/utils";

type Entry = {
  id: number; at: string; by: string | null; organization: string | null; action: string; entity_type: string;
  entity_id: number | null; subject: string | null; details: Record<string, unknown>;
};
type Log = { actions: string[]; rows: Entry[]; total: number; page_size: number; undone_merge_ids?: number[] };

const LABELS: Record<string, string> = {
  login: "Signed in", logout: "Signed out", create: "Added a person", update: "Changed a person", add_activity: "Added an activity",
  merge: "Merged a duplicate", undo_merge: "Undid a merge", dismiss_duplicate: "Kept both records", export: "Exported data",
  send_email: "Sent an e-mail", delivery_mark_sent: "Confirmed a delivery", delivery_send_again: "Sent a delivery again",
  import: "Imported a person", import_update: "Updated via import", import_file: "Imported a file",
  bulk_activity: "Bulk logged activity", bulk_status: "Bulk changed status",
  create_user: "Created a user", update_user: "Updated a user", create_organization: "Created organisation",
};
const label = (action: string) => LABELS[action] ?? action.replaceAll("_", " ");

function summary({ action, details: d }: Entry): string {
  switch (action) {
    case "update":
    case "import_update":
      return `Fields: ${Object.keys((d.changes as object) ?? {}).map((k) => k.replace("_id", "").replaceAll("_", " ")).join(", ")}`;
    case "add_activity": return `${d.title}, ${d.event_date}`;
    case "merge": return `${d.merged_name} (${d.merged_code}) was merged in, ${d.activities_moved} activities moved`;
    case "undo_merge": return `Restored ${d.restored_name} (${d.restored_code}), ${d.activities_restored ?? 0} activities moved back`;
    case "export": return `${String(d.format).toUpperCase()}, ${count(Number(d.rows))} rows`;
    case "send_email": return `“${d.subject}” to ${count(Number(d.will_send))} addresses, ${count(Number(d.duplicates_removed))} duplicates removed`;
    case "import_file": return `${d.file}: ${count(Number(d.added))} added${d.updated ? `, ${count(Number(d.updated))} updated` : ""}, ${count(Number(d.rejected))} left out`;
    case "import": return `From ${d.file}`;
    case "bulk_activity": return `${d.title} (${count(Number(d.added))} added across ${count(Number(d.selected))} selected)`;
    case "bulk_status": return `Set to ${d.status} (${count(Number(d.updated))} updated)`;
    case "create_user": return `${d.email} (${d.role})`;
    case "update_user": return `${d.email}`;
    case "create_organization": return `${d.name} (${d.code})`;
    default: return "";
  }
}

export function AuditPage() {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const log = useQuery({
    queryKey: ["audit", page, action], queryFn: () => api.get<Log>(`/audit?page=${page}${action && `&action=${action}`}`),
    placeholderData: keepPreviousData, staleTime: 0,
  });
  const undoMerge = useMutation({
    mutationFn: (auditId: number) => api.post<{ restored_name: string; restored_code: string }>(`/duplicates/undo/${auditId}`),
    onSuccess: (res) => {
      toast.success(`Restored ${res.restored_name} (${res.restored_code})`);
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    },
  });
  const undoneSet = new Set(log.data?.undone_merge_ids ?? []);
  return (
    <>
      <PageHeader title="Audit log" description="Who did what, and when. Entries can be added but never changed or removed.">
        <Select className="w-56" aria-label="Show one kind of entry" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
          <option value="">Every action</option>
          {log.data?.actions.map((a) => <option key={a} value={a}>{label(a)}</option>)}
        </Select>
      </PageHeader>
      <Card className="overflow-hidden">
        {log.isError ? <ErrorState error={log.error} retry={() => log.refetch()} />
          : log.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
          : !log.data.total ? <EmptyState icon={ScrollText} title="Nothing recorded yet" />
          : (
            <>
              <Table head={["When", "Who", "Action", "Record", "Details", ""]}>
                {log.data.rows.map((e) => {
                  const canUndo = e.action === "merge" && !undoneSet.has(e.id);
                  const wasUndone = e.action === "merge" && undoneSet.has(e.id);
                  return (
                    <Tr key={e.id}>
                      <Td className="whitespace-nowrap">{moment(e.at)}</Td>
                      <Td>{e.by ?? "System"}</Td>
                      <Td className="font-medium whitespace-nowrap">{label(e.action)}</Td>
                      <Td>{e.subject ? <Link to={`/people/${e.entity_id}`} className="text-primary hover:underline">{e.subject}</Link> : <span className="text-muted-foreground">{e.organization ?? "–"}</span>}</Td>
                      <Td className="max-w-lg text-muted-foreground">{summary(e)}</Td>
                      <Td className="whitespace-nowrap">
                        {canUndo && (
                          <Button
                            size="sm" variant="outline" busy={undoMerge.isPending && undoMerge.variables === e.id}
                            onClick={() => undoMerge.mutate(e.id)}
                          >
                            <RotateCcw />Undo merge
                          </Button>
                        )}
                        {wasUndone && <Badge tone="neutral">Undone</Badge>}
                      </Td>
                    </Tr>
                  );
                })}
              </Table>
              <div className="flex justify-end border-t px-4 py-2.5"><Pager page={page} size={log.data.page_size} total={log.data.total} onPage={setPage} /></div>
            </>
          )}
      </Card>
    </>
  );
}
