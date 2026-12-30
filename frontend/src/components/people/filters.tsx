import { ChevronDown, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox, FormField, Input } from "@/components/ui/form";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlay";
import type { Filter, Meta } from "@/lib/types";
import { cn, day } from "@/lib/utils";

type ListKey =
  | "org_types" | "organization_ids" | "department_codes" | "person_types" | "class_years"
  | "cities" | "statuses" | "activity_kinds";
type Option = { value: string | number; label: string };

const pairs = (record: Record<string, string>): Option[] =>
  Object.entries(record).map(([value, label]) => ({ value, label }));
const plain = (values: string[]): Option[] => values.map((value) => ({ value, label: value }));

export function facets(meta: Meta, filter: Filter): { key: ListKey; label: string; options: Option[] }[] {
  const orgs = meta.organizations.filter((o) => !filter.org_types?.length || filter.org_types.includes(o.type));
  const orgIds = new Set(filter.organization_ids?.length ? filter.organization_ids : orgs.map((o) => o.id));
  const departments = new Map(
    meta.departments.filter((d) => orgIds.has(d.organization_id)).map((d) => [d.code, `${d.code} – ${d.name}`]));
  return [
    { key: "org_types", label: "Organisation type", options: meta.org_types.map((t) => ({ value: t.code, label: t.label })) },
    { key: "organization_ids", label: "Organisation", options: orgs.map((o) => ({ value: o.id, label: o.name })) },
    { key: "department_codes", label: "Department", options: [...departments].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label)) },
    { key: "person_types", label: "Person type", options: meta.person_types.map((t) => ({ value: t.code, label: t.label })) },
    { key: "class_years", label: "Class / year", options: plain(meta.class_years) },
    { key: "cities", label: "City", options: plain(meta.cities) },
    { key: "statuses", label: "Status", options: pairs(meta.statuses) },
    { key: "activity_kinds", label: "Activity", options: pairs(meta.activity_kinds) },
  ];
}

function MultiSelect({ label, options, value, onChange }: {
  label: string; options: Option[]; value: (string | number)[]; onChange: (value: (string | number)[]) => void;
}) {
  const [text, setText] = useState("");
  const shown = useMemo(() => {
    const words = text.toLowerCase();
    return options.filter((o) => o.label.toLowerCase().includes(words));
  }, [options, text]);
  return (
    <Popover onOpenChange={() => setText("")}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className={cn(value.length > 0 && "border-primary bg-accent text-accent-foreground")}>
          {label}{value.length > 0 && <span className="font-semibold">{value.length}</span>}
          <ChevronDown className="text-muted-foreground" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="p-0">
        {options.length > 8 && (
          <div className="border-b p-2">
            <Input placeholder={`Find ${label.toLowerCase()}`} aria-label={`Find ${label.toLowerCase()}`} value={text} onChange={(e) => setText(e.target.value)} />
          </div>
        )}
        <div className="max-h-72 overflow-y-auto p-1.5">
          {shown.map((option) => (
            <label key={option.value} className="flex items-center gap-2.5 rounded-md px-2 py-1.5 hover:bg-muted">
              <Checkbox
                checked={value.includes(option.value)}
                onCheckedChange={(on) => onChange(on ? [...value, option.value] : value.filter((v) => v !== option.value))}
              />
              <span className="min-w-0">{option.label}</span>
            </label>
          ))}
          {!shown.length && <p className="px-2 py-3 text-muted-foreground">Nothing matches.</p>}
        </div>
      </PopoverContent>
    </Popover>
  );
}

const RANGES = [["activity", "Activity date"], ["joined", "Joined"], ["updated", "Record updated"]] as const;

export function FilterBar({ meta, filter, onChange }: {
  meta: Meta; filter: Filter; onChange: (filter: Filter) => void;
}) {
  const more = RANGES.flatMap(([k]) => [filter[`${k}_from`], filter[`${k}_to`]]).filter(Boolean).length
    + (filter.min_cgpa !== undefined ? 1 : 0);
  const set = (change: Partial<Filter>) => onChange({ ...filter, ...change });
  return (
    <div className="flex flex-wrap gap-1.5">
      {facets(meta, filter).filter((f) => f.options.length > 1 || filter[f.key]?.length).map((f) => (
        <MultiSelect
          key={f.key} label={f.label} options={f.options} value={filter[f.key] ?? []}
          onChange={(value) => set({ [f.key]: value })}
        />
      ))}
      <Popover>
        <PopoverTrigger asChild>
          <Button variant="outline" size="sm" className={cn(more > 0 && "border-primary bg-accent text-accent-foreground")}>
            Dates and CGPA{more > 0 && <span className="font-semibold">{more}</span>}<ChevronDown className="text-muted-foreground" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="grid w-80 gap-4">
          {RANGES.map(([key, label]) => (
            <fieldset key={key} className="grid grid-cols-2 gap-2">
              <legend className="mb-1.5 text-[13px] font-medium">{label}</legend>
              {(["from", "to"] as const).map((end) => (
                <Input
                  key={end} type="date" className="px-2" aria-label={`${label} ${end}`} value={filter[`${key}_${end}`] ?? ""}
                  onChange={(e) => set({ [`${key}_${end}`]: e.target.value || undefined })}
                />
              ))}
            </fieldset>
          ))}
          <FormField label="CGPA at least">
            {(id) => (
              <Input
                id={id} type="number" min={0} max={10} step={0.1} value={filter.min_cgpa ?? ""}
                onChange={(e) => {
                  const value = e.target.value === "" ? undefined : Math.min(10, Math.max(0, Number(e.target.value)));
                  set({ min_cgpa: value });
                }}
              />
            )}
          </FormField>
        </PopoverContent>
      </Popover>
    </div>
  );
}

/** Remove empty values so that equal filters are equal objects. */
export function compact(filter: Filter): Filter {
  return Object.fromEntries(
    Object.entries(filter).filter(([key, v]) =>
      v !== undefined && v !== "" && !(Array.isArray(v) && !v.length) && !(key === "fuzzy" && (v === "auto" || !filter.q))),
  );
}

export function FilterChips({ meta, filter, onChange }: {
  meta: Meta; filter: Filter; onChange: (filter: Filter) => void;
}) {
  const chips: { key: string; label: string; without: Filter }[] = [];
  if (filter.q) chips.push({ key: "q", label: `Keyword: ${filter.q}`, without: { ...filter, q: undefined } });
  for (const facet of facets(meta, {})) {
    for (const value of filter[facet.key] ?? []) {
      const option = facet.options.find((o) => o.value === value);
      chips.push({
        key: `${facet.key}:${value}`, label: `${facet.label}: ${option?.label ?? value}`,
        without: { ...filter, [facet.key]: (filter[facet.key] as (string | number)[]).filter((v) => v !== value) },
      });
    }
  }
  for (const [key, label] of RANGES) {
    const from = filter[`${key}_from`];
    const to = filter[`${key}_to`];
    if (from || to) {
      chips.push({
        key, label: `${label}: ${from && to ? `${day(from)} to ${day(to)}` : from ? `from ${day(from)}` : `until ${day(to)}`}`,
        without: { ...filter, [`${key}_from`]: undefined, [`${key}_to`]: undefined },
      });
    }
  }
  if (filter.min_cgpa !== undefined) {
    chips.push({ key: "cgpa", label: `CGPA: ${filter.min_cgpa} or more`, without: { ...filter, min_cgpa: undefined } });
  }
  if (!chips.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {chips.map((chip) => (
        <span key={chip.key} className="inline-flex max-w-full items-center gap-1 rounded-full bg-accent py-1 pr-1 pl-3 text-[13px] font-medium text-accent-foreground">
          <span className="truncate">{chip.label}</span>
          <button type="button" className="rounded-full p-0.5 hover:bg-primary/15" aria-label={`Remove ${chip.label}`} onClick={() => onChange(chip.without)}>
            <X className="size-3.5" />
          </button>
        </span>
      ))}
      <Button variant="link" size="sm" className="ml-1.5" onClick={() => onChange({})}>Clear all</Button>
    </div>
  );
}
