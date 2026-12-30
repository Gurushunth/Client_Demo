import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Download, FileSpreadsheet, Upload } from "lucide-react";
import { type DragEvent, useRef, useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Card, Notice, PageHeader } from "@/components/ui/display";
import { Checkbox } from "@/components/ui/form";
import { Table, Td, Tr } from "@/components/ui/table";
import { request } from "@/lib/api";
import { cn, count, plural } from "@/lib/utils";

type Problem = { row: number; column: string; problem: string };
type UpdatePreview = {
  row: number; person_id: number; person_code: string; full_name: string; matched_by: string;
  changes: Record<string, { from: unknown; to: unknown }>;
};
type Report = {
  committed: boolean; mode: "add" | "upsert"; total: number; valid: number; updates_count: number;
  updates_preview: UpdatePreview[]; rejected: number; possible_duplicates: number;
  problem_count: number; problems: Problem[];
};

function saveProblems(problems: Problem[]) {
  const cell = (value: string | number) => {
    const text = /^\s*[=+\-@]/.test(String(value)) ? `'${value}` : String(value);
    return `"${text.replaceAll('"', '""')}"`;
  };
  const lines = [["Row", "Column", "Problem"], ...problems.map((p) => [p.row, p.column, p.problem])].map((r) => r.map(cell).join(","));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff", lines.join("\r\n")], { type: "text/csv" }));
  link.download = "import-problems.csv";
  link.click();
}

export function ImportPage() {
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [includePossible, setIncludePossible] = useState(false);
  const [mode, setMode] = useState<"add" | "upsert">("add");
  const [over, setOver] = useState(false);

  const run = useMutation({
    meta: { handlesErrors: true },
    mutationFn: async ({ source, commit, possible, importMode }: { source: File; commit: boolean; possible: boolean; importMode: "add" | "upsert" }) => {
      const form = new FormData();
      form.set("file", source);
      form.set("commit", String(commit));
      form.set("include_possible", String(possible));
      form.set("mode", importMode);
      return (await request("POST", "/imports", form)).json() as Promise<Report>;
    },
    onSuccess: (report) => {
      if (report.committed) client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    },
  });
  const report = run.data;
  const checking = run.isPending && !run.variables?.commit;
  const importing = run.isPending && !!run.variables?.commit;

  function check(source: File | undefined, possible = includePossible, importMode = mode) {
    if (!source) return;
    setFile(source);
    run.mutate({ source, commit: false, possible, importMode });
  }
  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    check(event.dataTransfer.files[0]);
  }

  return (
    <>
      <PageHeader title="Import people" description="Add many people from a CSV or Excel file. The file is checked first, and nothing is saved until you confirm.">
        <Button asChild variant="outline"><a href="/api/imports/template" download><Download />Download template</a></Button>
      </PageHeader>

      <Card className="p-5">
        <button
          type="button" onClick={() => input.current?.click()} onDrop={drop}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          className={cn("grid w-full justify-items-center gap-1 rounded-lg border-2 border-dashed border-input px-4 py-9 hover:bg-muted", over && "border-primary bg-accent")}
        >
          <FileSpreadsheet className="mb-1 size-7 text-muted-foreground" aria-hidden />
          <span className="font-semibold">{file ? file.name : "Choose a file, or drop it here"}</span>
          <span className="text-[13px] text-muted-foreground">{file ? "Click to choose another file" : "CSV or .xlsx, up to 5,000 people and 10 MB. Files exported from this portal work too."}</span>
        </button>
        <input ref={input} type="file" accept=".csv,.xlsx" className="hidden" aria-label="File to import" onChange={(e) => { check(e.target.files?.[0]); e.target.value = ""; }} />
        <div className="mt-4 flex flex-wrap items-center gap-6">
          <div className="flex items-center gap-2">
            <span className="text-[13px] font-medium text-muted-foreground">Mode:</span>
            <Button
              size="sm" variant={mode === "add" ? "default" : "outline"} disabled={run.isPending}
              onClick={() => { setMode("add"); if (file && !report?.committed) check(file, includePossible, "add"); }}
            >Add only</Button>
            <Button
              size="sm" variant={mode === "upsert" ? "default" : "outline"} disabled={run.isPending}
              onClick={() => { setMode("upsert"); if (file && !report?.committed) check(file, includePossible, "upsert"); }}
            >Add or update (Upsert)</Button>
          </div>
          <label className="flex w-fit items-center gap-2.5">
            <Checkbox checked={includePossible} disabled={run.isPending} onCheckedChange={(on) => {
              setIncludePossible(on === true);
              if (file && !report?.committed) check(file, on === true, mode);
            }} />
            Also add people who may already be in the register (they go to the duplicates list)
          </label>
        </div>
      </Card>

      <div className="mt-4 grid gap-4" aria-live="polite">
        {checking && <p className="text-muted-foreground">Checking every row…</p>}
        {run.isError && <Notice tone="bad">{run.error.message}</Notice>}
        {report?.committed ? (
          <Notice tone="good" icon={CircleCheck}>
            <b>{plural(report.valid, "person was", "people were")} added{report.updates_count > 0 ? ` and ${plural(report.updates_count, "person was", "people were")} updated` : ""}.</b>{" "}
            {report.rejected > 0 && `${plural(report.rejected, "row was", "rows were")} left out, listed below. `}
            <Link to="/people?sort=updated_at&dir=desc" className="underline">Show the newest records</Link>
          </Notice>
        ) : report && (
          <Card className="flex flex-wrap items-center justify-between gap-4 p-5">
            <p>
              <b>{count(report.valid)} to add{report.updates_count > 0 ? `, ${count(report.updates_count)} to update` : ""}</b> (of {plural(report.total, "row")}).{" "}
              {report.rejected > 0 && `${plural(report.rejected, "row has", "rows have")} problems and will be left out. `}
              {report.possible_duplicates > 0 && `${plural(report.possible_duplicates, "person", "people")} may already exist.`}
            </p>
            <Button disabled={(!report.valid && !report.updates_count) || run.isPending} onClick={() => file && run.mutate({ source: file, commit: true, possible: includePossible, importMode: mode })}>
              <Upload />Confirm import ({count(report.valid + report.updates_count)})
            </Button>
          </Card>
        )}
        {importing && <p className="text-muted-foreground">Saving the records…</p>}
        {!!report?.updates_preview?.length && (
          <Card className="overflow-hidden">
            <div className="border-b px-4 py-3">
              <p className="font-semibold">Updates preview ({count(report.updates_count)} existing records matched)</p>
            </div>
            <div className="max-h-96 overflow-y-auto">
              <Table head={["Row", "Person", "Matched by", "Changes"]}>
                {report.updates_preview.map((u) => (
                  <Tr key={u.row}>
                    <Td>{u.row}</Td>
                    <Td className="font-medium whitespace-nowrap">
                      <Link to={`/people/${u.person_id}`} className="text-primary hover:underline">{u.full_name} ({u.person_code})</Link>
                    </Td>
                    <Td className="whitespace-nowrap">{u.matched_by}</Td>
                    <Td className="text-[13px]">
                      {Object.entries(u.changes).map(([field, diff]) => (
                        <div key={field}>
                          <span className="font-medium">{field}:</span>{" "}
                          <span className="text-muted-foreground line-through">{String(diff.from ?? "–")}</span>{" "}
                          → <span>{String(diff.to ?? "–")}</span>
                        </div>
                      ))}
                    </Td>
                  </Tr>
                ))}
              </Table>
            </div>
          </Card>
        )}
        {!!report?.problems.length && (
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
              <p className="font-semibold">{plural(report.problem_count, "problem")} found{report.problem_count > report.problems.length && `, first ${count(report.problems.length)} shown`}</p>
              <Button size="sm" variant="outline" onClick={() => saveProblems(report.problems)}><Download />Download list</Button>
            </div>
            <div className="max-h-[28rem] overflow-y-auto">
              <Table head={["Row", "Column", "Problem"]}>
                {report.problems.map((p, i) => <Tr key={i}><Td>{p.row}</Td><Td className="font-medium first-letter:uppercase">{p.column}</Td><Td>{p.problem}</Td></Tr>)}
              </Table>
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
