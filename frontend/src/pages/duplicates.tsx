import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Merge, RefreshCw, UsersRound } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, Notice, PageHeader, Skeleton } from "@/components/ui/display";
import { Checkbox } from "@/components/ui/form";
import { Pager } from "@/components/ui/pager";
import { Table, Td, Tr } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";
import type { Activity, Person } from "@/lib/types";
import { cn, count, day, plural } from "@/lib/utils";

type Reasons = { name: number; phone: boolean; birth: boolean; email: boolean };
type Side = { name: string; code: string; organization: string; city: string };
type Pair = { id: number; score: number; reasons: Reasons; a: Side; b: Side };

const Reason = ({ reasons }: { reasons: Reasons }) => (
  <span className="flex flex-wrap gap-1">
    <Badge>Name {Math.round(reasons.name * 100)}% alike</Badge>
    {reasons.phone && <Badge tone="warning">Same phone</Badge>}
    {reasons.birth && <Badge tone="warning">Same birth date</Badge>}
    {reasons.email && <Badge tone="warning">Same e-mail</Badge>}
  </span>
);

export function DuplicatesPage() {
  const user = useCurrentUser();
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [strong, setStrong] = useState(false);
  const list = useQuery({
    queryKey: ["duplicates", page, strong],
    queryFn: () => api.get<{ rows: Pair[]; total: number; page_size: number }>(`/duplicates?page=${page}&strong_only=${strong}`),
    placeholderData: keepPreviousData,
  });
  const scan = useMutation({
    mutationFn: () => api.post<{ pending: number }>("/duplicates/scan"),
    onSuccess: ({ pending }) => {
      toast.success(`Scan finished: ${plural(pending, "pair")} to review`);
      return client.invalidateQueries({ queryKey: ["duplicates"] });
    },
  });
  return (
    <>
      <PageHeader title="Duplicates" description="Records that may be the same person. Compare them, then merge or keep both.">
        {user.role === "super_admin" && <Button variant="outline" busy={scan.isPending} onClick={() => scan.mutate()}>{!scan.isPending && <RefreshCw />}Scan again</Button>}
      </PageHeader>
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
          <p>{list.data ? <><b>{count(list.data.total)}</b> {list.data.total === 1 ? "pair" : "pairs"} to review</> : "Loading"}</p>
          <label className="flex items-center gap-2"><Checkbox checked={strong} onCheckedChange={(on) => { setStrong(on === true); setPage(1); }} />Strong matches only</label>
        </div>
        {list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} />
          : list.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
          : !list.data.total ? <EmptyState icon={UsersRound} title="Nothing to review">New records are checked when they are added.</EmptyState>
          : (
            <>
              <Table head={["Match", "First record", "Second record", "Why", ""]}>
                {list.data.rows.map((pair) => (
                  <Tr key={pair.id}>
                    <Td className="font-semibold">{Math.round(pair.score * 100)}%</Td>
                    {[pair.a, pair.b].map((s) => (
                      <Td key={s.code}><span className="font-medium">{s.name}</span><span className="block text-[13px] text-muted-foreground"><span className="font-mono">{s.code}</span>, {s.organization}</span></Td>
                    ))}
                    <Td><Reason reasons={pair.reasons} /></Td>
                    <Td><Button asChild size="sm" variant="outline"><Link to={`/duplicates/${pair.id}`}>Compare</Link></Button></Td>
                  </Tr>
                ))}
              </Table>
              <div className="flex justify-end border-t px-4 py-2.5"><Pager page={page} size={list.data.page_size} total={list.data.total} onPage={setPage} /></div>
            </>
          )}
      </Card>
    </>
  );
}

type Compared = { id: number; score: number; reasons: Reasons; people: (Person & { activities: Activity[] })[] };

const FIELDS: [keyof Person, string][] = [
  ["full_name", "Name"], ["email", "E-mail"], ["phone", "Phone"], ["date_of_birth", "Date of birth"], ["gender", "Gender"],
  ["address", "Address"], ["city", "City"], ["status", "Status"], ["joined_on", "Joined"],
];
const text = (value: unknown) => (Array.isArray(value) ? value.join(", ") : value === null || value === undefined ? "" : String(value));

export function ComparePage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const meta = useMeta();
  const [keepId, setKeepId] = useState<number | null>(null);
  const [take, setTake] = useState<Set<string>>(new Set());
  const pair = useQuery({ queryKey: ["duplicates", "pair", id], queryFn: () => api.get<Compared>(`/duplicates/${id}`), retry: false });

  const people = pair.data?.people;
  // Suggest the record with more history, then the more recently updated one.
  const suggested = people && [...people].sort((x, y) => y.activities.length - x.activities.length || y.updated_at.localeCompare(x.updated_at))[0];
  const keep = people?.find((p) => p.id === keepId) ?? suggested;
  const other = people?.find((p) => p.id !== keep?.id);

  const finish = async (message: string, to: string) => {
    toast.success(message);
    navigate(to);
    await client.invalidateQueries({ predicate: (q) => q.queryKey[1] !== "pair" && ["duplicates", "people", "person", "dashboard"].includes(String(q.queryKey[0])) });
  };
  const merge = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => api.post<{ survivor_id: number; activities_moved: number }>(`/duplicates/${id}/merge`, {
      survivor_id: keep?.id, take_from_other: [...take], versions: Object.fromEntries((people ?? []).map((p) => [p.id, p.version])),
    }),
    onSuccess: (r) => finish(`Records merged, ${plural(r.activities_moved, "activity", "activities")} moved`, `/people/${r.survivor_id}`),
  });
  const dismiss = useMutation({
    mutationFn: () => api.post(`/duplicates/${id}/dismiss`),
    onSuccess: () => finish("Both records kept. This pair will not be suggested again.", "/duplicates"),
  });

  const back = <Button asChild variant="ghost" size="sm" className="mb-3 -ml-2.5"><Link to="/duplicates"><ArrowLeft />All duplicates</Link></Button>;
  if (pair.isError) return <>{back}<Card><ErrorState error={pair.error} /></Card></>;
  if (!pair.data || !keep || !other) return <>{back}<Skeleton className="mb-6 h-14 max-w-md" /><Skeleton className="h-96" /></>;

  const labels = new Map(meta.data?.person_types.flatMap((t) => t.fields.map((f) => [f.key, f.label] as const)));
  const sameType = keep.person_type === other.person_type;
  const rows = [
    ...FIELDS.map(([key, label]) => ({ key: key as string, label, keep: text(keep[key]), other: text(other[key]) })),
    ...(sameType ? [...new Set([...Object.keys(keep.attributes), ...Object.keys(other.attributes)])] : [])
      .map((k) => ({ key: `attributes.${k}`, label: labels.get(k) ?? k, keep: text(keep.attributes[k]), other: text(other.attributes[k]) })),
  ];
  const print = (key: string, value: string) =>
    !value ? <span className="text-muted-foreground">Empty</span> : key === "status" ? meta.data?.statuses[value] : key === "date_of_birth" || key === "joined_on" ? day(value) : value;
  const eventKey = (a: Activity) => `${a.kind}|${a.title.toLowerCase()}|${a.event_date}`;
  const known = new Set(keep.activities.map(eventKey));

  const cell = "flex w-full items-start gap-2 rounded-md border px-3 py-1.5 text-left break-words";
  const chosen = "border-primary bg-accent text-accent-foreground";
  return (
    <>
      {back}
      <PageHeader title="Compare two records" description={<span className="flex flex-wrap items-center gap-2">{Math.round(pair.data.score * 100)}% match <Reason reasons={pair.data.reasons} /></span>}>
        <Button variant="outline" busy={dismiss.isPending} disabled={merge.isPending} onClick={() => dismiss.mutate()}>Not a duplicate</Button>
        <Button busy={merge.isPending} disabled={dismiss.isPending} onClick={() => merge.mutate()}>{!merge.isPending && <Merge />}Merge into {keep.person_code}</Button>
      </PageHeader>
      {merge.isError && <Notice tone="bad" className="mb-4">{merge.error.message}</Notice>}
      <Card className="overflow-x-auto">
        <div className="min-w-2xl p-5">
          <div className="mb-5 grid grid-cols-[9rem_1fr_1fr] gap-3">
            <p className="self-center font-medium">Record to keep</p>
            {[keep, other].sort((a, b) => a.id - b.id).map((p) => (
              <button key={p.id} type="button" aria-pressed={p.id === keep.id} className={cn("rounded-lg border-2 px-3.5 py-2.5 text-left", p.id === keep.id ? chosen : "hover:bg-muted")} onClick={() => { setKeepId(p.id); setTake(new Set()); }}>
                <span className="flex items-center justify-between gap-2 font-semibold">{p.full_name}{p.id === keep.id && <Badge tone="good"><Check />Keep</Badge>}</span>
                <span className="mt-0.5 block text-[13px]"><span className="font-mono">{p.person_code}</span>, {p.department}, {p.organization}</span>
              </button>
            ))}
          </div>
          <p className="mb-3 text-[13px] text-muted-foreground">Where the two differ, click the value you want in the final record.</p>
          <div className="grid gap-1.5">
            {rows.map((row) => {
              const fromOther = take.has(row.key) || (!row.keep && !!row.other && row.key.startsWith("attributes."));
              const sides = [{ person: keep, value: row.keep, on: !fromOther }, { person: other, value: row.other, on: fromOther }].sort((a, b) => a.person.id - b.person.id);
              return (
                <div key={row.key} className="grid grid-cols-[9rem_1fr_1fr] items-stretch gap-3">
                  <p className="py-1.5 text-muted-foreground">{row.label}</p>
                  {sides.map(({ person, value, on }) => row.keep === row.other ? (
                    <p key={person.id} className="px-3 py-1.5">{print(row.key, value)}</p>
                  ) : (
                    <button key={person.id} type="button" aria-pressed={on} className={cn(cell, on ? chosen : "hover:bg-muted")} onClick={() => {
                      const next = new Set(take);
                      person.id === other.id ? next.add(row.key) : next.delete(row.key);
                      setTake(next);
                    }}>
                      <span className="min-w-0 flex-1">{print(row.key, value)}</span>{on && <Check className="mt-0.5 size-4 shrink-0" aria-hidden />}
                    </button>
                  ))}
                </div>
              );
            })}
            <div className="mt-4 grid grid-cols-[9rem_1fr_1fr] gap-3 border-t pt-4">
              <p className="text-muted-foreground">Activities</p>
              {[keep, other].sort((a, b) => a.id - b.id).map((p) => (
                <ul key={p.id} className="grid content-start gap-2 px-3">
                  {p.activities.map((a) => (
                    <li key={a.id}>
                      {a.title} <span className="text-[13px] text-muted-foreground">{day(a.event_date)}</span>{" "}
                      {p.id === other.id && (known.has(eventKey(a)) ? <Badge>Already there</Badge> : <Badge tone="good">Will be moved</Badge>)}
                    </li>
                  ))}
                  {!p.activities.length && <li className="text-muted-foreground">None</li>}
                </ul>
              ))}
            </div>
          </div>
        </div>
      </Card>
      <p className="mt-3 text-[13px] text-muted-foreground">The other record is hidden, not erased. Its details and this decision stay in the audit log.</p>
    </>
  );
}
