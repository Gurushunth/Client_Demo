import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, CircleHelp, Clock, type LucideIcon, Mail, Send, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, Notice, PageHeader, Skeleton, type Tone } from "@/components/ui/display";
import { Pager } from "@/components/ui/pager";
import { Table, Td, Tr } from "@/components/ui/table";
import { api } from "@/lib/api";
import type { Campaign, Delivery, DeliveryStatus, EmailTemplate } from "@/lib/types";
import { cn, count, moment, plural } from "@/lib/utils";

const STATUS: Record<DeliveryStatus, { label: string; tone: Tone; icon: LucideIcon }> = {
  sent: { label: "Sent", tone: "good", icon: Check },
  queued: { label: "Queued", tone: "neutral", icon: Clock },
  sending: { label: "Sending", tone: "info", icon: Send },
  needs_review: { label: "Needs review", tone: "warning", icon: CircleHelp },
  failed: { label: "Failed", tone: "bad", icon: TriangleAlert },
};
const ORDER = Object.keys(STATUS) as DeliveryStatus[];
const busy = (c: Campaign) => c.counts.queued + c.counts.sending > 0;

const StatusBadge = ({ status, children }: { status: DeliveryStatus; children?: React.ReactNode }) => {
  const { label, tone, icon: Icon } = STATUS[status];
  return <Badge tone={tone}><Icon aria-hidden />{children} {label}</Badge>;
};

export function EmailPage() {
  const client = useQueryClient();
  const campaigns = useQuery({
    queryKey: ["campaigns"], queryFn: () => api.get<Campaign[]>("/campaigns"),
    refetchInterval: (query) => (query.state.data?.some(busy) ? 2000 : false),
  });
  const templates = useQuery({
    queryKey: ["email-templates"],
    queryFn: () => api.get<EmailTemplate[]>("/email-templates"),
  });
  const deleteTemplate = useMutation({
    mutationFn: (id: number) => api.delete(`/email-templates/${id}`),
    onSuccess: () => {
      toast.success("Template deleted");
      client.invalidateQueries({ queryKey: ["email-templates"] });
    },
  });
  return (
    <>
      <PageHeader title="E-mail" description="Messages sent from the People page, and what happened to each one." />
      <Card className="overflow-hidden">
        {campaigns.isError ? <ErrorState error={campaigns.error} retry={() => campaigns.refetch()} />
          : campaigns.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
          : !campaigns.data.length ? (
            <EmptyState icon={Mail} title="No messages sent yet" action={<Button asChild><Link to="/people">Choose people</Link></Button>}>
              Filter or tick the people you want on the People page, then choose E-mail.
            </EmptyState>
          ) : (
            <Table head={["Subject", "Sent by", "Created", "Recipients", "Duplicates removed", "Delivery"]}>
              {campaigns.data.map((c) => (
                <Tr key={c.id}>
                  <Td>
                    <Link to={`/email/${c.id}`} className="font-medium text-primary hover:underline">{c.subject}</Link>
                    {c.scheduled_at && <p className="text-xs text-muted-foreground">Scheduled: {moment(c.scheduled_at)}</p>}
                  </Td>
                  <Td>{c.sent_by}</Td>
                  <Td className="whitespace-nowrap">{moment(c.created_at)}</Td>
                  <Td>{count(c.total)}</Td>
                  <Td>{count(c.duplicates_removed)}</Td>
                  <Td><span className="flex flex-wrap gap-1">{ORDER.filter((s) => c.counts[s]).map((s) => <StatusBadge key={s} status={s}>{count(c.counts[s])}</StatusBadge>)}</span></Td>
                </Tr>
              ))}
            </Table>
          )}
      </Card>
      {!!templates.data?.length && (
        <Card className="mt-6 overflow-hidden">
          <div className="border-b px-4 py-3">
            <h2 className="font-semibold">Saved e-mail templates</h2>
          </div>
          <Table head={["Name", "Subject", "Updated", ""]}>
            {templates.data.map((t) => (
              <Tr key={t.id}>
                <Td className="font-medium">{t.name}</Td>
                <Td className="text-muted-foreground">{t.subject}</Td>
                <Td className="whitespace-nowrap text-muted-foreground">{moment(t.updated_at)}</Td>
                <Td className="text-right">
                  <Button variant="ghost" size="icon-sm" aria-label={`Delete ${t.name}`} onClick={() => deleteTemplate.mutate(t.id)}>
                    <Trash2 />
                  </Button>
                </Td>
              </Tr>
            ))}
          </Table>
        </Card>
      )}
    </>
  );
}

export function CampaignPage() {
  const { id } = useParams();
  const client = useQueryClient();
  const [status, setStatus] = useState<DeliveryStatus | "">("");
  const [page, setPage] = useState(1);
  const detail = useQuery({
    queryKey: ["campaigns", id, status, page],
    queryFn: () => api.get<Campaign & { deliveries: Delivery[]; page_size: number }>(`/campaigns/${id}?page=${page}${status && `&status=${status}`}`),
    placeholderData: keepPreviousData,
    refetchInterval: (query) => (query.state.data && busy(query.state.data) ? 1000 : false),
  });
  const resolve = useMutation({
    mutationFn: ({ delivery, action }: { delivery: number; action: string }) =>
      api.post(`/campaigns/${id}/deliveries/${delivery}/resolve`, { action }),
    onSuccess: (_, { action }) => {
      toast.success(action === "mark_sent" ? "Marked as sent" : "Queued to send again");
      return client.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
  const back = <Button asChild variant="ghost" size="sm" className="mb-3 -ml-2.5"><Link to="/email"><ArrowLeft />All messages</Link></Button>;
  if (detail.isError) return <>{back}<Card><ErrorState error={detail.error} retry={() => detail.refetch()} /></Card></>;
  if (!detail.data) return <>{back}<Skeleton className="mb-6 h-14 max-w-md" /><Skeleton className="h-96" /></>;
  const c = detail.data;
  const done = c.counts.sent + c.counts.failed + c.counts.needs_review;
  return (
    <>
      {back}
      <PageHeader title={c.subject} description={`Sent by ${c.sent_by}, ${moment(c.created_at)}`} />
      <Card className="mb-4 p-5">
        <div className="mb-2 flex flex-wrap justify-between gap-2">
          <p className="font-semibold" aria-live="polite">{busy(c) ? `Sending: ${count(done)} of ${count(c.total)}` : `Finished: ${count(c.counts.sent)} of ${count(c.total)} sent`}</p>
          <p className="text-[13px] text-muted-foreground">
            {count(c.selected)} selected, {plural(c.duplicates_removed, "duplicate address", "duplicate addresses")} removed, {count(c.no_email)} without e-mail, {count(c.already_sent)} already had it
          </p>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-muted" role="progressbar" aria-label="Sending progress" aria-valuenow={done} aria-valuemax={c.total}>
          <div className="h-full rounded-full bg-primary transition-[width] duration-700" style={{ width: `${(done / Math.max(1, c.total)) * 100}%` }} />
        </div>
      </Card>
      {c.counts.needs_review > 0 && (
        <Notice icon={CircleHelp} className="mb-4">
          <b>{plural(c.counts.needs_review, "delivery needs", "deliveries need")} your decision.</b> Sending was interrupted, so the message may or may not have arrived. It is not sent again unless you say so.
        </Notice>
      )}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap gap-1.5 border-b px-4 py-2.5">
          {(["", ...ORDER] as const).filter((s) => !s || c.counts[s] || s === status).map((s) => (
            <Button key={s} size="sm" variant="ghost" aria-pressed={status === s} className={cn(status === s && "bg-accent text-accent-foreground")} onClick={() => { setStatus(s); setPage(1); }}>
              {s ? `${STATUS[s].label} (${count(c.counts[s])})` : `All (${count(c.total)})`}
            </Button>
          ))}
        </div>
        <Table head={["Person", "Address", "Status", "Attempts", "Details", ""]}>
          {c.deliveries.map((d) => (
            <Tr key={d.id}>
              <Td className="whitespace-nowrap"><Link to={`/people/${d.person_id}`} className="font-medium text-primary hover:underline">{d.name}</Link></Td>
              <Td>{d.email}</Td>
              <Td><StatusBadge status={d.status} /></Td>
              <Td>{d.attempts}</Td>
              <Td className="max-w-md text-[13px] text-muted-foreground">{d.error ?? (d.sent_at && moment(d.sent_at))}</Td>
              <Td className="whitespace-nowrap">
                {(d.status === "needs_review" || d.status === "failed") && (
                  <span className="flex gap-1.5">
                    {d.status === "needs_review" && <Button size="sm" variant="outline" disabled={resolve.isPending} onClick={() => resolve.mutate({ delivery: d.id, action: "mark_sent" })}>It arrived</Button>}
                    <Button size="sm" variant="outline" disabled={resolve.isPending} onClick={() => resolve.mutate({ delivery: d.id, action: "send_again" })}>Send again</Button>
                  </span>
                )}
              </Td>
            </Tr>
          ))}
        </Table>
        <div className="flex justify-end border-t px-4 py-2.5"><Pager page={page} size={c.page_size} total={status ? c.counts[status] : c.total} onPage={setPage} /></div>
      </Card>
    </>
  );
}
