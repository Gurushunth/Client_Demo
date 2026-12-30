import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarPlus, EyeOff, History, Pencil, Sparkles } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import { STATUS_TONES } from "@/components/people/columns";
import { PersonForm } from "@/components/people/person-form";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, Notice, PageHeader, Skeleton } from "@/components/ui/display";
import { FormField, Input, Select } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { ApiError, api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";
import type { Activity, Meta, Person } from "@/lib/types";
import { day, moment } from "@/lib/utils";

type HistoryEntry = {
  at: string; by: string | null; action: string;
  details: { changes?: Record<string, { from: unknown; to: unknown }>; title?: string; merged_code?: string; merged_name?: string };
};
type Detail = { person: Person; activities: Activity[]; history: HistoryEntry[] };

function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3.5 sm:grid-cols-2">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-[13px] text-muted-foreground">{label}</dt>
          <dd className="mt-0.5 break-words">{value === null || value === undefined || value === "" ? "–" : value}</dd>
        </div>
      ))}
    </dl>
  );
}

function AddActivity({ personId, meta, onClose }: { personId: number; meta: Meta; onClose: () => void }) {
  const client = useQueryClient();
  const add = useMutation({
    meta: { handlesErrors: true },
    mutationFn: (body: unknown) => api.post(`/persons/${personId}/activities`, body),
    onSuccess: async () => {
      toast.success("Activity added");
      await client.invalidateQueries({ queryKey: ["person"] });
      onClose();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    add.mutate({ ...values, organiser: values.organiser || null, result: values.result || null });
  }
  return (
    <Dialog
      open onClose={onClose} title="Add an activity" description="It is added to the timeline. Earlier entries stay as they are."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="activity" busy={add.isPending}>Add activity</Button></>}
    >
      {add.isError && <Notice tone="bad" className="mb-4">{add.error.message}</Notice>}
      <form id="activity" onSubmit={submit} className="grid gap-3.5 sm:grid-cols-2">
        <FormField label="Kind">{(id) => <Select id={id} name="kind">{Object.entries(meta.activity_kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</FormField>
        <FormField label="Date">{(id) => <Input id={id} name="event_date" type="date" required />}</FormField>
        <FormField label="Title" className="sm:col-span-2">{(id) => <Input id={id} name="title" required minLength={2} maxLength={200} />}</FormField>
        <FormField label="Organiser">{(id) => <Input id={id} name="organiser" maxLength={160} />}</FormField>
        <FormField label="Result">{(id) => <Input id={id} name="result" maxLength={120} placeholder="Winner, Completed…" />}</FormField>
      </form>
    </Dialog>
  );
}

const ACTIONS: Record<string, string> = {
  create: "Added the record", update: "Changed", add_activity: "Added an activity", merge: "Merged a duplicate", import: "Imported the record",
};
const show = (value: unknown): string =>
  value === null || value === undefined || value === "" ? "empty" : Array.isArray(value) ? value.join(", ") : String(value);

function changeLines(entry: HistoryEntry, meta?: Meta): string[] {
  if (entry.details.title) return [entry.details.title];
  if (entry.details.merged_code) return [`${entry.details.merged_name} (${entry.details.merged_code})`];
  const place = (id: unknown) => [...(meta?.organizations ?? []), ...(meta?.departments ?? [])].find((o) => o.id === id)?.name ?? show(id);
  return Object.entries(entry.details.changes ?? {}).flatMap(([key, { from, to }]) => {
    if (key === "attributes") {
      const [a, b] = [from, to].map((v) => (v ?? {}) as Record<string, unknown>);
      return [...new Set([...Object.keys(a), ...Object.keys(b)])]
        .filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]))
        .map((k) => `${k.replaceAll("_", " ")}: ${show(a[k])} → ${show(b[k])}`);
    }
    const text = key.endsWith("_id") ? place : show;
    return [`${key.replace("_id", "").replaceAll("_", " ")}: ${text(from)} → ${text(to)}`];
  });
}

export function PersonPage() {
  const { id } = useParams();
  const user = useCurrentUser();
  const navigate = useNavigate();
  const meta = useMeta();
  const [editing, setEditing] = useState(false);
  const [adding, setAdding] = useState(false);
  const detail = useQuery({ queryKey: ["person", id], queryFn: () => api.get<Detail>(`/persons/${id}`) });

  const merged = detail.error instanceof ApiError ? (detail.error.detail as { code?: string; into?: number } | undefined) : undefined;
  if (merged?.code === "merged") return <Navigate to={`/people/${merged.into}`} replace />;

  const back = <Button variant="ghost" size="sm" className="mb-3 -ml-2.5" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/people"))}><ArrowLeft />Back</Button>;
  if (detail.isError) return <>{back}<Card><ErrorState error={detail.error} retry={() => detail.refetch()} /></Card></>;
  if (!detail.data) return <>{back}<Skeleton className="mb-6 h-14 max-w-md" /><div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-96" /><Skeleton className="h-96" /></div></>;

  const { person, activities, history } = detail.data;
  const type = meta.data?.person_types.find((t) => t.code === person.person_type);
  const years = [...new Set(activities.map((a) => a.event_date.slice(0, 4)))];
  return (
    <>
      {back}
      <PageHeader
        title={<span className="flex flex-wrap items-center gap-2.5">{person.full_name}<Badge tone={STATUS_TONES[person.status]}>{meta.data?.statuses[person.status]}</Badge></span>}
        description={<><span className="font-mono text-[13px]">{person.person_code}</span> · {type?.label} · {person.department}, {person.organization}</>}
      >
        {user.can_edit && meta.data && (
          <>
            <Button variant="outline" onClick={() => setAdding(true)}><CalendarPlus />Add activity</Button>
            <Button onClick={() => setEditing(true)}><Pencil />Edit</Button>
          </>
        )}
      </PageHeader>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="grid gap-4">
          <Card className="p-5">
            <h2 className="mb-4 font-semibold">Personal details</h2>
            <Facts items={[
              ["E-mail", person.email && <>{person.email.split("@")[0]}<wbr />@{person.email.split("@")[1]}</>], ["Phone", person.phone], ["Date of birth", day(person.date_of_birth)], ["Gender", person.gender],
              ["City", person.city], ["Address", person.address], ["Joined", day(person.joined_on)], ["Last updated", moment(person.updated_at)],
            ]} />
            {user.masked && <p className="mt-4 flex items-center gap-2 text-[13px] text-muted-foreground"><EyeOff className="size-4" />Phone and date of birth are masked for your role.</p>}
          </Card>
          <Card className="p-5">
            <h2 className="mb-4 font-semibold">{type?.label} details</h2>
            <Facts items={(type?.fields ?? []).filter((f) => person.attributes[f.key] !== undefined).map((f) => {
              const value = person.attributes[f.key];
              return [f.label, Array.isArray(value) ? <span className="flex flex-wrap gap-1">{value.map((v) => <Badge key={v}>{v}</Badge>)}</span> : value];
            })} />
          </Card>
        </div>
        <div className="grid gap-4">
          <Card className="p-5">
            <h2 className="mb-4 font-semibold">Activity timeline {activities.length > 0 && <span className="font-normal text-muted-foreground">({activities.length})</span>}</h2>
            {!activities.length && <EmptyState icon={Sparkles} title="No activities yet">Hackathons, internships, certifications and training will appear here.</EmptyState>}
            {years.map((year) => (
              <section key={year} className="mb-5 last:mb-0">
                <h3 className="mb-2 text-[13px] font-semibold text-muted-foreground">{year}</h3>
                <ol className="grid gap-4 border-l pl-4">
                  {activities.filter((a) => a.event_date.startsWith(year)).map((a) => (
                    <li key={a.id} className="relative before:absolute before:top-1.5 before:-left-[21px] before:size-2 before:rounded-full before:bg-primary before:ring-3 before:ring-card">
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                        <p className="font-medium">{a.title}</p>
                        <time className="text-[13px] text-muted-foreground" dateTime={a.event_date}>{day(a.event_date)}</time>
                      </div>
                      <p className="mt-0.5 text-[13px] text-muted-foreground">
                        {[meta.data?.activity_kinds[a.kind], a.organiser, a.result].filter(Boolean).join(" · ")}
                      </p>
                    </li>
                  ))}
                </ol>
              </section>
            ))}
          </Card>
          {user.can_edit && (
            <Card className="p-5">
              <h2 className="mb-4 flex items-center gap-2 font-semibold"><History className="size-4 text-muted-foreground" />Change history</h2>
              {!history.length && <p className="text-muted-foreground">No changes since the record was loaded.</p>}
              <ul className="grid gap-3.5">
                {history.map((entry) => (
                  <li key={entry.at + entry.action}>
                    <p>{ACTIONS[entry.action] ?? entry.action} <span className="text-[13px] text-muted-foreground">by {entry.by ?? "system"}, {moment(entry.at)}</span></p>
                    {changeLines(entry, meta.data).map((line) => <p key={line} className="text-[13px] break-words text-muted-foreground first-letter:uppercase">{line}</p>)}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
      {editing && meta.data && <PersonForm person={person} meta={meta.data} onClose={() => setEditing(false)} onSaved={() => setEditing(false)} />}
      {adding && meta.data && <AddActivity personId={person.id} meta={meta.data} onClose={() => setAdding(false)} />}
    </>
  );
}
