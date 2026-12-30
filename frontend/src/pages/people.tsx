import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type ColumnDef, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, CalendarPlus, Columns3, Download, Mail, RefreshCw, Search, SearchX, UserPlus } from "lucide-react";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { BulkActivityDialog, BulkStatusDialog } from "@/components/people/bulk-dialogs";
import { COLUMNS, DEFAULT_COLUMNS } from "@/components/people/columns";
import { EmailDialog } from "@/components/people/email-dialog";
import { ExportDialog } from "@/components/people/export-dialog";
import { compact, FilterBar, FilterChips } from "@/components/people/filters";
import { PersonForm } from "@/components/people/person-form";
import { SavedFilters } from "@/components/people/saved-filters";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui/display";
import { Checkbox, Input, Select } from "@/components/ui/form";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlay";
import { Pager } from "@/components/ui/pager";
import { api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";
import type { Filter, Person, SearchResult, Selection } from "@/lib/types";
import { cn, count, plural } from "@/lib/utils";

/** Filters, sorting and page live in the address bar, so Back and shared links work. */
function useSearchState() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("filter");
  const filter = useMemo<Filter>(() => {
    try { return raw ? JSON.parse(raw) : {}; } catch { return {}; }
  }, [raw]);
  const state = {
    filter, page: Math.max(1, Number(params.get("page")) || 1), size: Number(params.get("size")) || 25,
    sort: params.get("sort"), descending: params.get("dir") === "desc",
  };
  const update = (changes: Record<string, string | null>) =>
    setParams((old) => {
      const next = new URLSearchParams(old);
      for (const [key, value] of Object.entries(changes)) value ? next.set(key, value) : next.delete(key);
      return next;
    });
  return { ...state, update };
}

function useColumnChoice() {
  const [ids, setIds] = useState<string[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("columns") ?? "null");
      return Array.isArray(saved) && saved.length ? saved : DEFAULT_COLUMNS;
    } catch { return DEFAULT_COLUMNS; }
  });
  useEffect(() => localStorage.setItem("columns", JSON.stringify(ids)), [ids]);
  return [ids, setIds] as const;
}

export function PeoplePage() {
  const user = useCurrentUser();
  const meta = useMeta();
  const navigate = useNavigate();
  const { filter, page, size, sort, descending, update } = useSearchState();
  const [text, setText] = useState("");
  const [thinking, setThinking] = useState(false);
  const [columnIds, setColumnIds] = useColumnChoice();
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [allMatching, setAllMatching] = useState(false);
  const [adding, setAdding] = useState(false);
  const [action, setAction] = useState<"export" | "email" | "bulk_activity" | "bulk_status" | null>(null);

  const result = useQuery({
    queryKey: ["people", filter, page, size, sort, descending],
    queryFn: () => api.post<SearchResult>("/persons/search", { filter, page, page_size: size, sort, descending }),
    placeholderData: keepPreviousData,
  });
  const rows = result.data?.rows ?? [];
  const total = result.data?.total ?? 0;

  const clearSelection = () => { setPicked(new Set()); setAllMatching(false); };
  const setFilter = (next: Filter) => {
    const clean = compact(next);
    clearSelection();
    update({ filter: Object.keys(clean).length ? JSON.stringify(clean) : null, page: null, ...(clean.q !== filter.q ? { sort: null, dir: null } : {}) });
  };

  async function smartSearch(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    setThinking(true);
    try {
      const answer = await api.post<{ filter: Filter }>("/smart-search", { text });
      setFilter(answer.filter);
      setText("");
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setThinking(false);
    }
  }

  const pageIds = rows.map((r) => r.id);
  const pageChecked = allMatching || (pageIds.length > 0 && pageIds.every((id) => picked.has(id)));
  const selectedCount = allMatching ? total : picked.size;
  // Nothing ticked means: everyone who matches the filters.
  const selection: Selection = picked.size && !allMatching ? { ids: [...picked] } : { filter };
  const targetCount = selectedCount || total;
  function togglePerson(id: number, on: boolean) {
    const next = new Set(allMatching ? pageIds : picked);
    on ? next.add(id) : next.delete(id);
    setAllMatching(false);
    setPicked(next);
  }
  function togglePage(on: boolean) {
    const next = new Set(allMatching ? [] : picked);
    for (const id of pageIds) on ? next.add(id) : next.delete(id);
    setAllMatching(false);
    setPicked(next);
  }

  const columns = useMemo<ColumnDef<Person>[]>(
    () => COLUMNS.filter((c) => columnIds.includes(c.id)).map((c) => ({
      id: c.id, header: c.label, cell: ({ row }) => c.cell(row.original, meta.data) ?? null,
      meta: { sort: c.sort, nowrap: c.nowrap },
    })),
    [columnIds, meta.data],
  );
  const table = useReactTable({
    data: rows, columns, getCoreRowModel: getCoreRowModel(), getRowId: (r) => String(r.id),
    manualPagination: true, manualSorting: true,
  });
  const extra = (def: ColumnDef<Person>) => def.meta as { sort?: string; nowrap?: boolean };
  const fuzzy = result.data?.fuzzy_words ?? [];

  return (
    <>
      <PageHeader
        title="People"
        description={user.organization ? `${user.department ? `${user.department}, ` : ""}${user.organization}` : "Every organisation in the district"}
      >
        {user.can_edit && <Button onClick={() => setAdding(true)} disabled={!meta.data}><UserPlus />Add person</Button>}
      </PageHeader>

      <form onSubmit={smartSearch} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-3.5 left-3.5 size-4.5 text-muted-foreground" aria-hidden />
          <Input
            className="h-11.5 rounded-lg pl-10.5 text-[15px]" aria-label="Search people"
            placeholder={user.department ? "Try: 3rd year Coimbatore hackathon" : "Try: CSE students Coimbatore hackathon"}
            value={text} maxLength={200} onChange={(e) => setText(e.target.value)}
          />
        </div>
        <Button type="submit" className="h-11.5 rounded-lg px-5" busy={thinking}>Search</Button>
      </form>

      <div className="mt-3 grid gap-3">
        {meta.data ? (
          <>
            <FilterBar meta={meta.data} filter={filter} onChange={setFilter} />
            <FilterChips meta={meta.data} filter={filter} onChange={setFilter} />
          </>
        ) : <Skeleton className="h-8 w-full max-w-3xl" />}
        {filter.q && !!result.data && (
          <p className="text-[13px] text-muted-foreground">
            {fuzzy.length > 0
              ? <>{filter.fuzzy === "on" ? "Including similar spellings of" : "No exact match, so showing similar spellings of"} <b>{fuzzy.join(", ")}</b>. {filter.fuzzy === "on" && <Button variant="link" size="sm" onClick={() => setFilter({ ...filter, fuzzy: undefined })}>Exact matches only</Button>}</>
              : <>Showing exact matches. <Button variant="link" size="sm" onClick={() => setFilter({ ...filter, fuzzy: "on" })}>Include similar spellings</Button></>}
          </p>
        )}
      </div>

      <Card className="mt-4 overflow-hidden">
        <div className="flex min-h-13 flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-2">
          {selectedCount > 0 ? (
            <>
              <p className="font-medium">{plural(selectedCount, "person", "people")} selected</p>
              {!allMatching && pageChecked && total > picked.size && (
                <Button variant="link" size="sm" onClick={() => setAllMatching(true)}>Select all {count(total)} matching</Button>
              )}
              <Button variant="link" size="sm" onClick={clearSelection}>Clear selection</Button>
            </>
          ) : (
            <p aria-live="polite">
              {result.data ? <><b>{count(total)}</b> {total === 1 ? "person" : "people"} <span className="text-muted-foreground">in {result.data.took_ms} ms</span></> : "Searching"}
            </p>
          )}
          <div className="ml-auto flex flex-wrap gap-1.5">
            {user.can_edit && (
              <>
                <Button variant="outline" size="sm" disabled={!targetCount} onClick={() => setAction("bulk_activity")}><CalendarPlus />Log activity</Button>
                <Button variant="outline" size="sm" disabled={!targetCount} onClick={() => setAction("bulk_status")}><RefreshCw />Status</Button>
              </>
            )}
            <Button variant="outline" size="sm" disabled={!targetCount} onClick={() => setAction("export")}><Download />Export</Button>
            {user.can_email && <Button variant="outline" size="sm" disabled={!targetCount} onClick={() => setAction("email")}><Mail />E-mail</Button>}
            <SavedFilters filter={filter} onApply={setFilter} />
            <Popover>
              <PopoverTrigger asChild><Button variant="outline" size="sm"><Columns3 />Columns</Button></PopoverTrigger>
              <PopoverContent align="end" className="p-0">
                <div className="max-h-80 overflow-y-auto p-1.5">
                  {COLUMNS.map((c) => (
                    <label key={c.id} className="flex items-center gap-2.5 rounded-md px-2 py-1.5 hover:bg-muted">
                      <Checkbox
                        checked={columnIds.includes(c.id)} disabled={c.id === "full_name"}
                        onCheckedChange={(on) => setColumnIds(on ? [...columnIds, c.id] : columnIds.filter((id) => id !== c.id))}
                      />
                      {c.label}
                    </label>
                  ))}
                </div>
                <div className="border-t p-2"><Button variant="ghost" size="sm" onClick={() => setColumnIds(DEFAULT_COLUMNS)}>Reset to default</Button></div>
              </PopoverContent>
            </Popover>
          </div>
        </div>

        {result.isError ? <ErrorState error={result.error} retry={() => result.refetch()} /> : (
          <div className="overflow-x-auto">
            <table className={cn("w-full text-left transition-opacity", result.isPlaceholderData && "opacity-50")} aria-busy={result.isFetching}>
              <thead>
                {table.getHeaderGroups().map((group) => (
                  <tr key={group.id} className="border-b bg-muted/60 text-[13px] text-muted-foreground">
                    <th className="w-10 py-2 pr-1 pl-4">
                      <Checkbox aria-label="Select this page" checked={pageChecked ? true : pageIds.some((id) => picked.has(id)) ? "indeterminate" : false} onCheckedChange={(on) => togglePage(on === true)} />
                    </th>
                    {group.headers.map((header) => {
                      const key = extra(header.column.columnDef).sort;
                      const active = key && sort === key;
                      const label = flexRender(header.column.columnDef.header, header.getContext());
                      return (
                        <th key={header.id} className="px-3 py-2 font-medium whitespace-nowrap" aria-sort={active ? (descending ? "descending" : "ascending") : undefined}>
                          {key ? (
                            <button
                              type="button" className={cn("inline-flex items-center gap-1 hover:text-foreground", active && "text-foreground")}
                              onClick={() => update({ sort: active && descending ? null : key, dir: active && !descending ? "desc" : null, page: null })}
                            >
                              {label}{active && (descending ? <ArrowDown className="size-3.5" /> : <ArrowUp className="size-3.5" />)}
                            </button>
                          ) : label}
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {result.isPending && Array.from({ length: 10 }, (_, i) => (
                  <tr key={i} className="border-b"><td colSpan={columns.length + 1} className="px-4 py-3"><Skeleton className="h-4" /></td></tr>
                ))}
                {table.getRowModel().rows.map((row) => {
                  const checked = allMatching || picked.has(row.original.id);
                  return (
                    <tr key={row.id} className={cn("border-b last:border-0 hover:bg-muted/50", checked && "bg-accent/50")}>
                      <td className="py-2.5 pr-1 pl-4 align-top">
                        <Checkbox className="mt-0.5" aria-label={`Select ${row.original.full_name}`} checked={checked} onCheckedChange={(on) => togglePerson(row.original.id, on === true)} />
                      </td>
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className={cn("max-w-80 px-3 py-2.5 align-top", extra(cell.column.columnDef).nowrap && "whitespace-nowrap")}>
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {result.data && !rows.length && (
              <EmptyState
                icon={SearchX} title="Nobody matches these filters"
                action={page > 1 && total > 0
                  ? <Button variant="outline" onClick={() => update({ page: null })}>Go to the first page</Button>
                  : <Button variant="outline" onClick={() => setFilter({})}>Clear all filters</Button>}
              >
                Remove a filter above, or check the spelling of the keyword.
              </EmptyState>
            )}
          </div>
        )}

        {total > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 py-2.5 text-[13px]">
            <label className="flex items-center gap-2 text-muted-foreground">
              Rows
              <Select className="w-20" value={size} onChange={(e) => update({ size: e.target.value, page: null })}>
                {[25, 50, 100].map((n) => <option key={n}>{n}</option>)}
              </Select>
            </label>
            <Pager page={page} size={size} total={total} onPage={(n) => update({ page: String(n) })} />
          </div>
        )}
      </Card>

      {action === "export" && <ExportDialog selection={selection} total={targetCount} columns={COLUMNS.filter((c) => columnIds.includes(c.id)).map((c) => c.id)} onClose={() => setAction(null)} />}
      {action === "email" && <EmailDialog selection={selection} total={targetCount} onClose={() => setAction(null)} />}
      {action === "bulk_activity" && <BulkActivityDialog selection={selection} total={targetCount} onClose={() => setAction(null)} />}
      {action === "bulk_status" && <BulkStatusDialog selection={selection} total={targetCount} onClose={() => setAction(null)} />}
      {adding && meta.data && (
        <PersonForm person={null} meta={meta.data} onClose={() => setAdding(false)} onSaved={(p) => navigate(`/people/${p.id}`)} />
      )}
    </>
  );
}
