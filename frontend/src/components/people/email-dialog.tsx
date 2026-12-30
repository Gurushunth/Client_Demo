import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Send } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/display";
import { FormField, Input, Textarea } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { ApiError, api } from "@/lib/api";
import type { Selection } from "@/lib/types";
import { count, plural } from "@/lib/utils";

type Preview = { selected: number; no_email: number; duplicates_removed: number; already_sent: number; will_send: number };

// crypto.randomUUID() is missing on plain-http addresses other than localhost.
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

export function EmailDialog({ selection, total, onClose }: { selection: Selection; total: number; onClose: () => void }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("Dear {name},\n\n\n\nRegards,\n{organisation}");
  const [preview, setPreview] = useState<Preview | null>(null);
  // One key per opened dialog: however often the request is repeated, the server creates one campaign.
  const [key] = useState(newKey);
  const message = { selection, subject, body };

  const check = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => api.post<Preview>("/campaigns/preview", message),
    onSuccess: (result) => { send.reset(); setPreview(result); },
  });
  const send = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => api.post<{ id: number }>("/campaigns", { ...message, idempotency_key: key, expected_count: preview?.will_send }),
    onSuccess: ({ id }) => {
      toast.success("Message queued. The worker is sending it now.");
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
            {!locked && <Send />}Send to {plural(preview.will_send, "address", "addresses")}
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
          <div className="rounded-lg border px-4 py-3">
            <p className="font-semibold">{subject}</p>
            <p className="mt-2 max-h-56 overflow-y-auto break-words whitespace-pre-wrap">{body}</p>
          </div>
          {!preview.will_send && <Notice>Nobody is left to send to. Everyone selected has no address or already has this message.</Notice>}
        </div>
      ) : (
        <form id="message" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); check.mutate(); }}>
          <FormField label="Subject">{(id) => <Input id={id} required maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />}</FormField>
          <FormField label="Message" hint="{name} and {organisation} are filled in for each person.">
            {(id) => <Textarea id={id} required rows={10} maxLength={20000} value={body} onChange={(e) => setBody(e.target.value)} />}
          </FormField>
        </form>
      )}
    </Dialog>
  );
}
