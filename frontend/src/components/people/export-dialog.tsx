import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/display";
import { Dialog } from "@/components/ui/overlay";
import { request } from "@/lib/api";
import { useCurrentUser } from "@/lib/session";
import type { Selection } from "@/lib/types";
import { cn, count, plural } from "@/lib/utils";

const PDF_MAX_ROWS = 2000;
const PDF_MAX_COLUMNS = 10;
const FORMATS = [
  { code: "xlsx", label: "Excel", hint: "Opens in Excel, with filters" },
  { code: "csv", label: "CSV", hint: "Fastest for large lists" },
  { code: "json", label: "JSON", hint: "For other software" },
  { code: "pdf", label: "PDF", hint: `For printing, up to ${count(PDF_MAX_ROWS)} rows` },
] as const;

/** Read the stream piece by piece, so progress can be shown while the server is still writing. */
async function download(body: unknown, onProgress: (bytes: number) => void) {
  const response = await request("POST", "/exports", body);
  const name = /filename="(.+?)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? "people";
  const reader = response.body?.getReader();
  const parts: BlobPart[] = [];
  let bytes = 0;
  while (reader) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value as BlobPart);
    bytes += value.length;
    onProgress(bytes);
  }
  const url = URL.createObjectURL(new Blob(parts, { type: response.headers.get("Content-Type") ?? "" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
  return { name, rows: Number(response.headers.get("X-Row-Count")) };
}

export function ExportDialog({ selection, total, columns, onClose }: {
  selection: Selection; total: number; columns: string[]; onClose: () => void;
}) {
  const user = useCurrentUser();
  const [format, setFormat] = useState<string>("xlsx");
  const [all, setAll] = useState(false);
  const [bytes, setBytes] = useState(0);
  const tooLong = format === "pdf" && total > PDF_MAX_ROWS;
  const run = useMutation({
    meta: { handlesErrors: true },
    mutationFn: () => { setBytes(0); return download({ format, selection, columns: all ? null : columns }, setBytes); },
    onSuccess: ({ name, rows }) => { toast.success(`${name} is ready (${plural(rows, "row")})`); onClose(); },
  });
  const choice = "flex cursor-pointer items-start gap-3 rounded-lg border px-3.5 py-2.5 has-checked:border-primary has-checked:bg-accent has-focus-visible:outline-2 has-focus-visible:outline-primary";
  return (
    <Dialog
      open onClose={onClose} title={`Export ${plural(total, "person", "people")}`}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => run.mutate()} busy={run.isPending} disabled={tooLong}>
            {!run.isPending && <Download />}
            {run.isPending ? (bytes ? `${(bytes / 1_048_576).toFixed(1)} MB received` : "Preparing file") : "Export"}
          </Button>
        </>
      }
    >
      <div className="grid gap-5">
        {run.isError && <Notice tone="bad">{run.error.message}</Notice>}
        <fieldset className="grid gap-2 sm:grid-cols-2" disabled={run.isPending}>
          <legend className="mb-2 font-medium">Format</legend>
          {FORMATS.map((f) => (
            <label key={f.code} className={choice}>
              <input type="radio" name="format" className="mt-1 accent-primary outline-none" checked={format === f.code} onChange={() => setFormat(f.code)} />
              <span><span className="block font-medium">{f.label}</span><span className="text-[13px] text-muted-foreground">{f.hint}</span></span>
            </label>
          ))}
        </fieldset>
        {tooLong && <Notice>PDF is limited to {count(PDF_MAX_ROWS)} rows. Choose Excel or CSV, or narrow the filters.</Notice>}
        <fieldset className="grid gap-2 sm:grid-cols-2" disabled={run.isPending}>
          <legend className="mb-2 font-medium">Columns</legend>
          {[[false, "Columns on screen", plural(columns.length, "column")], [true, "Every column", "All details in the record"]].map(([value, label, hint]) => (
            <label key={String(value)} className={cn(choice)}>
              <input type="radio" name="columns" className="mt-1 accent-primary outline-none" checked={all === value} onChange={() => setAll(value as boolean)} />
              <span><span className="block font-medium">{label}</span><span className="text-[13px] text-muted-foreground">{hint}</span></span>
            </label>
          ))}
        </fieldset>
        {format === "pdf" && (all || columns.length > PDF_MAX_COLUMNS) && <p className="text-[13px] text-muted-foreground">A PDF page fits the first {PDF_MAX_COLUMNS} columns. The rest are left out.</p>}
        <p className="text-[13px] text-muted-foreground">
          {user.masked && "Phone and date of birth are masked for your role. "}Every export is recorded with your name, the filters and the number of rows.
        </p>
      </div>
    </Dialog>
  );
}
