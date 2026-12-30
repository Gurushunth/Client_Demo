import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { FormField, Input, Select } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { api } from "@/lib/api";
import { useMeta } from "@/lib/session";
import type { Selection } from "@/lib/types";
import { count, plural } from "@/lib/utils";

export function BulkActivityDialog({ selection, total, onClose }: { selection: Selection; total: number; onClose: () => void }) {
  const client = useQueryClient();
  const meta = useMeta();
  const kinds = meta.data?.activity_kinds ?? {};
  const [kind, setKind] = useState(Object.keys(kinds)[0] ?? "workshop");
  const [title, setTitle] = useState("");
  const [organiser, setOrganiser] = useState("");
  const [eventDate, setEventDate] = useState(new Date().toISOString().slice(0, 10));
  const [result, setResult] = useState("");

  const submit = useMutation({
    mutationFn: () => api.post<{ selected: number; added: number }>("/persons/bulk-activity", {
      selection,
      activity: { kind, title, organiser: organiser || null, event_date: eventDate, result: result || null },
    }),
    onSuccess: (res) => {
      toast.success(`Logged activity for ${count(res.added)} of ${plural(res.selected, "person", "people")}`);
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      onClose();
    },
  });

  return (
    <Dialog
      open onClose={onClose} title={`Log activity for ${plural(total, "person", "people")}`}
      footer={(
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="bulk-activity" busy={submit.isPending}>Log activity</Button>
        </>
      )}
    >
      <form id="bulk-activity" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); submit.mutate(); }}>
        <FormField label="Kind">
          {(id) => (
            <Select id={id} value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(kinds).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="Title">
          {(id) => <Input id={id} required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />}
        </FormField>
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Date">
            {(id) => <Input id={id} type="date" required value={eventDate} onChange={(e) => setEventDate(e.target.value)} />}
          </FormField>
          <FormField label="Organiser (optional)">
            {(id) => <Input id={id} maxLength={160} value={organiser} onChange={(e) => setOrganiser(e.target.value)} />}
          </FormField>
        </div>
        <FormField label="Result / outcome (optional)">
          {(id) => <Input id={id} maxLength={120} value={result} onChange={(e) => setResult(e.target.value)} />}
        </FormField>
      </form>
    </Dialog>
  );
}

export function BulkStatusDialog({ selection, total, onClose }: { selection: Selection; total: number; onClose: () => void }) {
  const client = useQueryClient();
  const meta = useMeta();
  const statuses = meta.data?.statuses ?? {};
  const [status, setStatus] = useState("active");

  const submit = useMutation({
    mutationFn: () => api.post<{ selected: number; updated: number; status: string }>("/persons/bulk-status", { selection, status }),
    onSuccess: (res) => {
      toast.success(`Updated status for ${plural(res.updated, "person", "people")}`);
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      onClose();
    },
  });

  return (
    <Dialog
      open onClose={onClose} title={`Change status for ${plural(total, "person", "people")}`}
      footer={(
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="bulk-status" busy={submit.isPending}>Update status</Button>
        </>
      )}
    >
      <form id="bulk-status" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); submit.mutate(); }}>
        <FormField label="New status">
          {(id) => (
            <Select id={id} value={status} onChange={(e) => setStatus(e.target.value)}>
              {Object.entries(statuses).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </Select>
          )}
        </FormField>
      </form>
    </Dialog>
  );
}
