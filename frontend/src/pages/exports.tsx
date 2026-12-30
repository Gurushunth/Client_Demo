import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { useState } from "react";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui/display";
import { Pager } from "@/components/ui/pager";
import { Table, Td, Tr } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";
import type { Filter, Meta } from "@/lib/types";
import { count, moment, plural } from "@/lib/utils";

type Log = {
  id: number; at: string; by: string; organization: string | null; format: string; columns: number; masked: boolean;
  filters: { ids?: number[]; filter?: Filter }; status: string; rows: number | null;
};

function describe({ ids, filter }: Log["filters"], meta?: Meta) {
  if (ids) return `${plural(ids.length, "person", "people")} picked by hand`;
  const parts = Object.entries(filter ?? {}).filter(([key]) => key !== "fuzzy").map(([key, value]) => {
    const names = key === "organization_ids" ? (value as number[]).map((id) => meta?.organizations.find((o) => o.id === id)?.name ?? id) : value;
    return `${key.replace(/_ids$|_codes$|s$/, "").replaceAll("_", " ")}: ${Array.isArray(names) ? names.join(", ") : names}`;
  });
  return parts.length ? parts.join("; ") : "Everyone in scope";
}

export function ExportsPage() {
  const user = useCurrentUser();
  const meta = useMeta();
  const [page, setPage] = useState(1);
  const log = useQuery({
    queryKey: ["exports", page], queryFn: () => api.get<{ rows: Log[]; total: number; page_size: number }>(`/exports?page=${page}`),
    placeholderData: keepPreviousData, staleTime: 0,
  });
  return (
    <>
      <PageHeader title="Export log" description={user.is_admin ? "Who took data out, when, and what it contained." : "The exports you made."} />
      <Card className="overflow-hidden">
        {log.isError ? <ErrorState error={log.error} retry={() => log.refetch()} />
          : log.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
          : !log.data.total ? <EmptyState icon={FileDown} title="No exports yet">Exports made on the People page are listed here.</EmptyState>
          : (
            <>
              <Table head={["When", "By", "Format", "Rows", "Columns", "What", "Status"]}>
                {log.data.rows.map((r) => (
                  <Tr key={r.id}>
                    <Td className="whitespace-nowrap">{moment(r.at)}</Td>
                    <Td>{r.by}{r.organization && <span className="block text-[13px] text-muted-foreground">{r.organization}</span>}</Td>
                    <Td className="uppercase">{r.format}</Td>
                    <Td>{r.rows === null ? "–" : count(r.rows)}</Td>
                    <Td>{r.columns}</Td>
                    <Td className="max-w-md">{describe(r.filters, meta.data)}{r.masked && <Badge className="ml-2">Masked</Badge>}</Td>
                    <Td><Badge tone={r.status === "completed" ? "good" : "warning"} className="capitalize">{r.status}</Badge></Td>
                  </Tr>
                ))}
              </Table>
              <div className="flex justify-end border-t px-4 py-2.5"><Pager page={page} size={log.data.page_size} total={log.data.total} onPage={setPage} /></div>
            </>
          )}
      </Card>
    </>
  );
}
