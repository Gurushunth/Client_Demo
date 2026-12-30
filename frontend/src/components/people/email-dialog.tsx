import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookmarkPlus, Clock, Send } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/display";
import { FormField, Input, Select, Textarea } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { ApiError, api } from "@/lib/api";
import type { EmailTemplate, Selection } from "@/lib/types";
import { count, plural } from "@/lib/utils";

type Preview = { selected: number; no_email: number; duplicates_removed: number; already_sent: number; will_send: number };

const MERGE_TAGS = ["{{full_name}}", "{{organisation}}", "{{department}}", "{{city}}", "{{person_type}}", "{{person_code}}"];

// crypto.randomUUID() is missing on plain-http addresses other than localhost.
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

export function EmailDialog({ selection, total, onClose }: { selection: Selection; total: number; onClose: () => void }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("Dear {{full_name}},\n\n\n\nRegards,\n{{organisation}}");
  const [scheduledAt, setScheduledAt] = useState("");
  const [savingTpl, setSavingTpl] = useState(false);
  const [tplName, setTplName] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  // One key per opened dialog: however often the request is repeated, the server creates one campaign.
  const [key] = useState(newKey);
  const message = { selection, subject, body };

  const templates = useQuery({
    queryKey: ["email-templates"],
    queryFn: () => api.get<EmailTemplate[]>("/email-templates"),
  });

  const saveTemplate = useMutation({
    mutationFn: () => api.post<EmailTemplate>("/email-templates", { name: tplName, subject, body }),
    onSuccess: (t) => {
      toast.success(`Saved template “${t.name}”`);
      setSavingTpl(false);
      setTplName("");
      client.invalidateQueries({ queryKey: ["email-templates"] });
    },
  });

  const check = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => api.post<Preview>("/campaigns/preview", message),
    onSuccess: (result) => { send.reset(); setPreview(result); },
  });
  const send = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => api.post<{ id: number }>("/campaigns", {
      ...message,
      idempotency_key: key,
      expected_count: preview?.will_send,
      scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null,
    }),
    onSuccess: ({ id }) => {
      toast.success(scheduledAt ? "Message scheduled." : "Message queued. The worker is sending it now.");
      client.invalidateQueries({ queryKey: ["campaigns"] });
      navigate(`/email/${id}`);
    },
    onError: (error) => {
      const detail = error instanceof ApiError ? (error.detail as { preview?: Preview }) : undefined;
      if (detail?.preview) setPreview(detail.preview);
    },
  });
  const locked = send.isPending || send.isSuccess;
  const failure = send.error ?? check.error;

  return (
    <Dialog
      open onClose={() => !locked && onClose()} title={preview ? "Check before sending" : `E-mail ${plural(total, "person", "people")}`}
      footer={preview ? (
        <>
          <Button variant="outline" onClick={() => setPreview(null)} disabled={locked}><ArrowLeft />Edit message</Button>
          <Button onClick={() => send.mutate()} busy={locked} disabled={!preview.will_send}>
            {!locked && (scheduledAt ? <Clock /> : <Send />)}
            {scheduledAt ? `Schedule for ${plural(preview.will_send, "address", "addresses")}` : `Send to ${plural(preview.will_send, "address", "addresses")}`}
          </Button>
        </>
      ) : (
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="message" busy={check.isPending}>Preview</Button>
        </>
      )}
    >
      {failure && <Notice tone={failure instanceof ApiError && failure.status === 409 ? "warning" : "bad"} className="mb-4">{failure.message}</Notice>}
      {preview ? (
        <div className="grid gap-5">
          <dl className="grid gap-px overflow-hidden rounded-lg border bg-border">
            {([
              ["Selected", preview.selected],
              ["No e-mail address", -preview.no_email],
              ["Duplicate addresses removed", -preview.duplicates_removed],
              ["Already received this message", -preview.already_sent],
            ] as const).map(([label, n]) => (
              <div key={label} className="flex justify-between bg-card px-4 py-2"><dt>{label}</dt><dd className="font-medium">{n < 0 ? `−${count(-n)}` : count(Math.abs(n))}</dd></div>
            ))}
            <div className="flex justify-between bg-accent px-4 py-2.5 font-semibold text-accent-foreground"><dt>Will send</dt><dd>{count(preview.will_send)}</dd></div>
          </dl>
          {scheduledAt && (
            <Notice icon={Clock}>Scheduled to send at <b>{new Date(scheduledAt).toLocaleString()}</b>.</Notice>
          )}
          <div className="rounded-lg border px-4 py-3">
            <p className="font-semibold">{subject}</p>
            <p className="mt-2 max-h-56 overflow-y-auto break-words whitespace-pre-wrap">{body}</p>
          </div>
          {!preview.will_send && <Notice>Nobody is left to send to. Everyone selected has no address or already has this message.</Notice>}
        </div>
      ) : (
        <form id="message" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); check.mutate(); }}>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-48 flex-1">
              <FormField label="Use template (optional)">
                {(id) => (
                  <Select
                    id={id} value=""
                    onChange={(e) => {
                      const found = templates.data?.find((t) => String(t.id) === e.target.value);
                      if (found) { setSubject(found.subject); setBody(found.body); }
                    }}
                  >
                    <option value="">Choose a saved template…</option>
                    {templates.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                  </Select>
                )}
              </FormField>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={() => setSavingTpl((v) => !v)} disabled={!subject.trim() || !body.trim()}>
              <BookmarkPlus />Save as template
            </Button>
          </div>

          {savingTpl && (
            <div className="flex items-center gap-2 rounded-md border bg-muted/40 p-2.5">
              <Input placeholder="Template name" maxLength={100} value={tplName} onChange={(e) => setTplName(e.target.value)} />
              <Button type="button" size="sm" disabled={!tplName.trim()} busy={saveTemplate.isPending} onClick={() => saveTemplate.mutate()}>Save</Button>
            </div>
          )}

          <FormField label="Subject">{(id) => <Input id={id} required maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />}</FormField>
          <FormField label="Message" hint="Click a merge tag below to insert it for each recipient.">
            {(id) => (
              <div className="grid gap-2">
                <div className="flex flex-wrap gap-1">
                  {MERGE_TAGS.map((tag) => (
                    <button
                      key={tag} type="button"
                      className="rounded border bg-muted px-2 py-0.5 font-mono text-xs hover:bg-accent"
                      onClick={() => setBody((b) => `${b}${b.endsWith(" ") || b.endsWith("\n") || !b ? "" : " "}${tag}`)}
                    >
                      {tag}
                    </button>
                  ))}
                </div>
                <Textarea id={id} required rows={8} maxLength={20000} value={body} onChange={(e) => setBody(e.target.value)} />
              </div>
            )}
          </FormField>
          <FormField label="Schedule send (optional)" hint="Leave blank to send immediately.">
            {(id) => <Input id={id} type="datetime-local" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} />}
          </FormField>
        </form>
      )}
    </Dialog>
  );
}
