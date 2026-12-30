import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Pin, ShieldAlert, Sparkles } from "lucide-react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, type TooltipContentProps, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui/display";
import { api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";
import type { Filter } from "@/lib/types";
import { count, day } from "@/lib/utils";

type Group = { key: string; label: string; count: number };
type DataQuality = {
  missing_email: number; missing_phone: number; missing_dob: number;
  stale_records: number; completeness_pct: number;
};
type PinnedCohort = { id: number; name: string; filters: Filter };
type Data = {
  people: number; active: number; organisations: number; departments: number; activities: number; pending_duplicates: number | null;
  data_quality?: DataQuality;
  pinned_cohorts?: PinnedCohort[];
  by_org_type: Group[]; by_person_type: Group[]; by_department: Group[]; department_total: number;
  monthly_activities: { month: string; count: number }[];
  recent: { id: number; person_id: number; name: string; kind: string; title: string; event_date: string; result: string | null }[];
};

const peopleLink = (filter: Filter) => `/people?filter=${encodeURIComponent(JSON.stringify(filter))}`;

/** Magnitudes of one measure: one colour, value at the tip. Each bar opens the matching list. */
function BarList({ title, note, groups, total, filter }: {
  title: string; note?: string; groups: Group[]; total: number; filter: (key: string) => Filter;
}) {
  const largest = Math.max(...groups.map((g) => g.count), 1);
  return (
    <Card className="p-5">
      <h2 className="font-semibold">{title}</h2>
      {note && <p className="text-[13px] text-muted-foreground">{note}</p>}
      <ul className="mt-3 -mx-2">
        {groups.map((g) => (
          <li key={g.key}>
            <Link to={peopleLink(filter(g.key))} className="grid grid-cols-[minmax(6rem,38%)_1fr] items-center gap-3 rounded-md px-2 py-1.5 hover:bg-muted" title={`${g.label}: ${count(g.count)} (${((g.count / total) * 100).toFixed(1)}%)`}>
              <span className="truncate">{g.label}</span>
              <span className="flex items-center gap-2">
                <span className="h-3.5 rounded-r bg-chart" style={{ width: `calc((100% - 3.5rem) * ${g.count / largest})`, minWidth: 2 }} />
                <span className="text-[13px] font-medium">{count(g.count)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const monthName = (value: string, long = false) =>
  new Date(`${value}-01T00:00:00`).toLocaleDateString("en-IN", long ? { month: "long", year: "numeric" } : { month: "short" });

function MonthTip({ active, payload }: Partial<TooltipContentProps<number, string>>) {
  const point = payload?.[0]?.payload as { month: string; count: number } | undefined;
  if (!active || !point) return null;
  return <div className="rounded-md border bg-card px-3 py-2 shadow-lg"><p className="font-semibold">{count(point.count)} activities</p><p className="text-[13px] text-muted-foreground">{monthName(point.month, true)}</p></div>;
}

export function DashboardPage() {
  const user = useCurrentUser();
  const meta = useMeta();
  const query = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Data>("/dashboard") });
  const header = <PageHeader title="Dashboard" description={user.organization ? `${user.department ? `${user.department}, ` : ""}${user.organization}` : "Every organisation in the district"} />;
  if (query.isError) return <>{header}<Card><ErrorState error={query.error} retry={() => query.refetch()} /></Card></>;
  if (!query.data) return <>{header}<Skeleton className="mb-4 h-24" /><div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-64" /><Skeleton className="h-64" /></div></>;
  const d = query.data;
  const peak = Math.max(...d.monthly_activities.map((m) => m.count));
  const tiles = [
    { label: "People", value: d.people, note: `${count(d.active)} active` },
    ...(d.organisations > 1 ? [{ label: "Organisations", value: d.organisations, note: `${count(d.departments)} departments` }] : d.departments > 1 ? [{ label: "Departments", value: d.departments, note: "" }] : []),
    { label: "Activities recorded", value: d.activities, note: "Events of every kind" },
  ];
  const byType = <BarList title="People by type" groups={d.by_person_type} total={d.people} filter={(key) => ({ person_types: [key] })} />;
  const recent = (
    <Card className="p-5">
      <h2 className="mb-3 font-semibold">Recent activity</h2>
      {!d.recent.length && <EmptyState icon={Sparkles} title="No activities yet" />}
      <ul className="divide-y">
        {d.recent.map((a) => (
          <li key={a.id} className="flex items-baseline justify-between gap-3 py-2">
            <span className="min-w-0"><Link to={`/people/${a.person_id}`} className="font-medium text-primary hover:underline">{a.name}</Link> <span className="text-muted-foreground">{a.title}{a.result && `, ${a.result.toLowerCase()}`}</span></span>
            <span className="flex shrink-0 items-center gap-2 text-[13px] text-muted-foreground"><Badge className="max-sm:hidden">{meta.data?.activity_kinds[a.kind] ?? a.kind}</Badge>{day(a.event_date)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
  // One department has nothing to break down, so the person types take the first column.
  const hasGroups = d.by_org_type.length > 1 || d.department_total > 1;
  return (
    <>
      {header}
      <div className="grid gap-4">
        <Card className="flex flex-wrap items-stretch">
          {tiles.map((t) => (
            <div key={t.label} className="min-w-40 flex-1 px-5 py-4">
              <p className="text-[13px] text-muted-foreground">{t.label}</p>
              <p className="text-[28px] leading-tight font-semibold tracking-tight">{count(t.value)}</p>
              <p className="text-[13px] text-muted-foreground">{t.note}</p>
            </div>
          ))}
          {d.pending_duplicates !== null && (
            <div className="flex min-w-60 flex-1 items-center justify-between gap-3 border-l px-5 py-4">
              <div>
                <p className="text-[13px] text-muted-foreground">Possible duplicates</p>
                <p className="text-[28px] leading-tight font-semibold tracking-tight">{count(d.pending_duplicates)}</p>
                <p className="text-[13px] text-muted-foreground">Waiting for review</p>
              </div>
              {d.pending_duplicates > 0 && <Button asChild variant="outline" size="sm"><Link to="/duplicates">Review<ArrowRight /></Link></Button>}
            </div>
          )}
        </Card>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <div className="grid gap-4">
            {!hasGroups && byType}
            {!hasGroups && recent}
            {d.by_org_type.length > 1 && <BarList title="People by organisation type" groups={d.by_org_type} total={d.people} filter={(key) => ({ org_types: [key] })} />}
            {d.department_total > 1 && <BarList title="People by department" note={d.department_total > 10 ? `The 10 largest of ${d.department_total}` : undefined} groups={d.by_department} total={d.people} filter={(key) => ({ department_codes: [key] })} />}
          </div>
          <div className="grid gap-4">
            {hasGroups && byType}
            <Card className="p-5">
              <h2 className="mb-4 font-semibold">Activities per month</h2>
              <ResponsiveContainer width="100%" height={210}>
                <BarChart data={d.monthly_activities} margin={{ top: 16, right: 0, bottom: 0, left: 0 }} accessibilityLayer>
                  <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
                  <XAxis dataKey="month" tickFormatter={(m) => monthName(m)} tickLine={false} axisLine={{ stroke: "var(--input)" }} tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} interval="preserveStartEnd" />
                  <YAxis width={54} allowDecimals={false} tickFormatter={count} tickLine={false} axisLine={false} tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} />
                  <Tooltip cursor={{ fill: "var(--muted)" }} content={<MonthTip />} />
                  <Bar dataKey="count" fill="var(--chart)" radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false}>
                    <LabelList dataKey="count" position="top" fill="var(--foreground)" fontSize={12} formatter={(v) => (v === peak && peak > 0 ? count(Number(v)) : "")} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>
            {d.data_quality && (
              <Card className="p-5">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-4 text-muted-foreground" />Data quality & completeness</h2>
                  <span className="text-lg font-semibold">{d.data_quality.completeness_pct}%</span>
                </div>
                <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted">
                  <div className="h-full rounded-full bg-primary" style={{ width: `${d.data_quality.completeness_pct}%` }} />
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-3 text-[13px]">
                  <div className="rounded-md border p-2.5">
                    <dt className="text-muted-foreground">Missing e-mail</dt>
                    <dd className="mt-0.5 text-base font-semibold">{count(d.data_quality.missing_email)}</dd>
                  </div>
                  <div className="rounded-md border p-2.5">
                    <dt className="text-muted-foreground">Missing phone</dt>
                    <dd className="mt-0.5 text-base font-semibold">{count(d.data_quality.missing_phone)}</dd>
                  </div>
                  <div className="rounded-md border p-2.5">
                    <dt className="text-muted-foreground">Missing birth date</dt>
                    <dd className="mt-0.5 text-base font-semibold">{count(d.data_quality.missing_dob)}</dd>
                  </div>
                  <div className="rounded-md border p-2.5">
                    <dt className="text-muted-foreground">Not updated &gt;1 yr</dt>
                    <dd className="mt-0.5 text-base font-semibold">{count(d.data_quality.stale_records)}</dd>
                  </div>
                </dl>
              </Card>
            )}
            {!!d.pinned_cohorts?.length && (
              <Card className="p-5">
                <h2 className="mb-3 flex items-center gap-2 font-semibold"><Pin className="size-4 text-muted-foreground" />Pinned cohorts</h2>
                <div className="flex flex-wrap gap-2">
                  {d.pinned_cohorts.map((c) => (
                    <Button key={c.id} asChild variant="outline" size="sm">
                      <Link to={peopleLink(c.filters)}>{c.name}<ArrowRight /></Link>
                    </Button>
                  ))}
                </div>
              </Card>
            )}
            {hasGroups && recent}
          </div>
        </div>
      </div>
    </>
  );
}
