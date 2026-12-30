import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/display";
import { FormField, Input, Select } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { ApiError, api } from "@/lib/api";
import { useCurrentUser } from "@/lib/session";
import type { Meta, Person } from "@/lib/types";

const BASIC = ["full_name", "email", "phone", "date_of_birth", "gender", "address", "city",
  "organization_id", "department_id", "person_type", "status", "joined_on"] as const;
const LABELS: Record<string, string> = {
  full_name: "Full name", email: "E-mail", phone: "Phone", date_of_birth: "Date of birth", gender: "Gender",
  address: "Address", city: "City", organization_id: "Organisation", department_id: "Department",
  person_type: "Person type", status: "Status", joined_on: "Joined",
};
type Values = Record<(typeof BASIC)[number], string> & { attributes: Record<string, string> };

const asText = (value: unknown) => (Array.isArray(value) ? value.join(", ") : value == null ? "" : String(value));

function toValues(person: Person | null, meta: Meta): Values {
  const org = meta.organizations.length === 1 ? meta.organizations[0] : undefined;
  const departments = meta.departments.filter((d) => d.organization_id === org?.id);
  const blank = {
    organization_id: org?.id, department_id: departments.length === 1 ? departments[0].id : "",
    person_type: org ? meta.org_types.find((t) => t.code === org.type)?.person_types[0] : "", status: "active",
  };
  const source = (person ?? blank) as Record<string, unknown>;
  return {
    ...(Object.fromEntries(BASIC.map((key) => [key, asText(source[key])])) as Record<(typeof BASIC)[number], string>),
    attributes: Object.fromEntries(Object.entries(person?.attributes ?? {}).map(([k, v]) => [k, asText(v)])),
  };
}

/** Add (person = null) or edit someone. */
export function PersonForm({ person, meta, onClose, onSaved }: {
  person: Person | null; meta: Meta; onClose: () => void; onSaved: (person: Person) => void;
}) {
  const client = useQueryClient();
  const user = useCurrentUser();
  const [values, setValues] = useState(() => toValues(person, meta));
  const [version, setVersion] = useState(person?.version);
  const [conflict, setConflict] = useState<Person | null>(null);

  const org = meta.organizations.find((o) => o.id === Number(values.organization_id));
  const types = meta.org_types.find((t) => t.code === org?.type)?.person_types;
  const type = meta.person_types.find((t) => t.code === values.person_type);
  const set = (key: keyof Values, value: string) => setValues((v) => ({ ...v, [key]: value }));

  type Match = { id: number; full_name: string; person_code: string; organization: string; department: string; score: number };
  const [matches, setMatches] = useState<Match[] | null>(null);
  const save = useMutation({
    meta: { handlesErrors: true },
    mutationFn: (confirmed: boolean) => {
      const fields = new Set(type?.fields.map((f) => f.key));
      const body = {
        ...values,
        organization_id: Number(values.organization_id), department_id: Number(values.department_id),
        attributes: Object.fromEntries(Object.entries(values.attributes).filter(([k]) => fields.has(k))),
      };
      return person
        ? api.put<Person>(`/persons/${person.id}`, { ...body, version })
        : api.post<Person>("/persons", { ...body, confirm_not_duplicate: confirmed });
    },
    onSuccess: async (saved) => {
      toast.success(person ? "Changes saved" : `${saved.full_name} was added`);
      await client.invalidateQueries({ queryKey: ["people"] });
      await client.invalidateQueries({ queryKey: ["person"] });
      onSaved(saved);
    },
    onError: (error) => {
      const detail = error instanceof ApiError ? (error.detail as { code?: string; current?: Person; matches?: Match[] }) : undefined;
      if (detail?.code === "version_conflict" && detail.current) setConflict(detail.current);
      setMatches(detail?.code === "possible_duplicates" ? (detail.matches ?? null) : null);
    },
  });

  const theirs = conflict && toValues(conflict, meta);
  const name = (key: string, value: string) =>
    (key === "organization_id" ? meta.organizations : key === "department_id" ? meta.departments : [])
      .find((o) => String(o.id) === value)?.name ?? value;
  // What this user did not touch follows the other person's version.
  function keepMyEdits() {
    if (!theirs || !conflict) return;
    const original = toValues(person, meta);
    const merged: Values = { ...theirs, attributes: { ...theirs.attributes } };
    for (const key of BASIC) if (values[key] !== original[key]) merged[key] = values[key];
    for (const [key, value] of Object.entries(values.attributes)) {
      if (value !== (original.attributes[key] ?? "")) merged.attributes[key] = value;
    }
    setValues(merged);
    setVersion(conflict.version);
    setConflict(null);
    save.reset();
  }
  const differences = theirs
    ? [
        ...BASIC.filter((k) => theirs[k] !== values[k]).map((k) => ({ label: LABELS[k], mine: name(k, values[k]), theirs: name(k, theirs[k]) })),
        ...(type?.fields ?? []).filter((f) => (theirs.attributes[f.key] ?? "") !== (values.attributes[f.key] ?? ""))
          .map((f) => ({ label: f.label, mine: values.attributes[f.key] ?? "", theirs: theirs.attributes[f.key] ?? "" })),
      ]
    : [];

  return (
    <Dialog
      open wide onClose={onClose} title={person ? `Edit ${person.full_name}` : "Add a person"}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="person-form" busy={save.isPending} disabled={!!conflict}>
            {person ? "Save changes" : "Add person"}
          </Button>
        </>
      }
    >
      {conflict && theirs ? (
        <Notice tone="warning" className="mb-4">
          <p className="font-semibold">Someone else saved this record while you were editing.</p>
          <p className="mt-0.5">Nothing was overwritten. Compare the values, then choose.</p>
          <div className="my-3 overflow-x-auto rounded-md bg-card text-foreground">
            <table className="w-full text-left text-[13px]">
              <thead className="text-muted-foreground"><tr>{["Field", "Saved by them", "Your value"].map((h) => <th key={h} className="px-3 py-1.5 font-medium">{h}</th>)}</tr></thead>
              <tbody>
                {differences.map((d) => (
                  <tr key={d.label} className="border-t"><td className="px-3 py-1.5">{d.label}</td><td className="px-3 py-1.5">{d.theirs || "–"}</td><td className="px-3 py-1.5">{d.mine || "–"}</td></tr>
                ))}
                {!differences.length && <tr className="border-t"><td colSpan={3} className="px-3 py-1.5">Both versions are the same.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap gap-2 text-foreground">
            <Button size="sm" onClick={() => { setValues(theirs); setVersion(conflict.version); setConflict(null); save.reset(); }}>Use their version</Button>
            <Button size="sm" variant="outline" onClick={keepMyEdits}>Keep my edits on top of theirs</Button>
          </div>
        </Notice>
      ) : save.isError && matches ? (
        <Notice tone="warning" className="mb-4">
          <p className="font-semibold">This person may already be in the register.</p>
          <ul className="my-2 grid gap-1">
            {matches.map((m) => (
              <li key={m.id}>
                <a href={`/people/${m.id}`} target="_blank" rel="noreferrer" className="font-medium underline">{m.full_name}</a>{" "}
                ({m.person_code}, {m.department}, {m.organization}), {Math.round(m.score * 100)}% match
              </li>
            ))}
          </ul>
          <Button size="sm" variant="outline" className="text-foreground" busy={save.isPending} onClick={() => save.mutate(true)}>Add anyway, it is someone else</Button>
        </Notice>
      ) : save.isError && <Notice tone="bad" className="mb-4">{save.error.message}</Notice>}

      <form
        id="person-form" className="grid gap-x-4 gap-y-3.5 sm:grid-cols-2 lg:grid-cols-3"
        onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(false); }}
      >
        <FormField label="Full name" className="lg:col-span-2">
          {(id) => <Input id={id} required minLength={2} maxLength={160} value={values.full_name} onChange={(e) => set("full_name", e.target.value)} />}
        </FormField>
        <FormField label="Status">
          {(id) => (
            <Select id={id} value={values.status} onChange={(e) => set("status", e.target.value)}>
              {Object.entries(meta.statuses).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="Organisation">
          {(id) => (
            <Select
              id={id} required disabled={user.role !== "super_admin"} value={values.organization_id}
              onChange={(e) => setValues((v) => ({ ...v, organization_id: e.target.value, department_id: "", person_type: "" }))}
            >
              <option value="">Choose</option>
              {meta.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="Department">
          {(id) => (
            <Select id={id} required value={values.department_id} onChange={(e) => set("department_id", e.target.value)}>
              <option value="">Choose</option>
              {meta.departments.filter((d) => d.organization_id === org?.id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="Person type">
          {(id) => (
            <Select id={id} required value={values.person_type} onChange={(e) => set("person_type", e.target.value)}>
              <option value="">Choose</option>
              {meta.person_types.filter((t) => types?.includes(t.code) || t.code === person?.person_type).map((t) => <option key={t.code} value={t.code}>{t.label}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="E-mail">
          {(id) => <Input id={id} type="email" maxLength={254} value={values.email} onChange={(e) => set("email", e.target.value)} />}
        </FormField>
        <FormField label="Phone">
          {(id) => <Input id={id} inputMode="numeric" pattern="[0-9]{7,15}" title="7 to 15 digits" value={values.phone} onChange={(e) => set("phone", e.target.value)} />}
        </FormField>
        <FormField label="Date of birth">
          {(id) => <Input id={id} type="date" max={new Date().toISOString().slice(0, 10)} value={values.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} />}
        </FormField>
        <FormField label="Gender">
          {(id) => (
            <Select id={id} value={values.gender} onChange={(e) => set("gender", e.target.value)}>
              <option value="">Not recorded</option>
              {meta.genders.map((g) => <option key={g}>{g}</option>)}
            </Select>
          )}
        </FormField>
        <FormField label="Joined">
          {(id) => <Input id={id} type="date" value={values.joined_on} onChange={(e) => set("joined_on", e.target.value)} />}
        </FormField>
        <FormField label="City">
          {(id) => (
            <>
              <Input id={id} required minLength={2} maxLength={80} list="cities" value={values.city} onChange={(e) => set("city", e.target.value)} />
              <datalist id="cities">{meta.cities.map((c) => <option key={c} value={c} />)}</datalist>
            </>
          )}
        </FormField>
        <FormField label="Address" className="sm:col-span-2 lg:col-span-3">
          {(id) => <Input id={id} maxLength={300} value={values.address} onChange={(e) => set("address", e.target.value)} />}
        </FormField>
        {type && (
          <fieldset className="contents">
            <legend className="sr-only">{type.label} details</legend>
            <p className="mt-2 border-t pt-4 font-semibold sm:col-span-2 lg:col-span-3" aria-hidden>{type.label} details</p>
            {type.fields.map((f) => (
              <FormField key={f.key} label={f.label} hint={f.type === "list" ? "Separate with commas" : undefined}>
                {(id) => (
                  <Input
                    id={id} type={f.type === "number" ? "number" : "text"} step="any" min={0} max={f.key === "cgpa" ? 10 : undefined}
                    value={values.attributes[f.key] ?? ""}
                    onChange={(e) => setValues((v) => ({ ...v, attributes: { ...v.attributes, [f.key]: e.target.value } }))}
                  />
                )}
              </FormField>
            ))}
          </fieldset>
        )}
      </form>
    </Dialog>
  );
}
