import { Link } from "react-router";
import { Badge, type Tone } from "@/components/ui/display";
import type { Meta, Person } from "@/lib/types";
import { day } from "@/lib/utils";

export const STATUS_TONES: Record<string, Tone> = {
  active: "good", inactive: "neutral", on_leave: "warning", alumni: "info",
};

const attribute = (key: string) => (p: Person) => {
  const value = p.attributes[key];
  return Array.isArray(value) ? value.join(", ") : value;
};

export type Column = {
  id: string; label: string; sort?: string; nowrap?: boolean;
  cell: (person: Person, meta: Meta | undefined) => React.ReactNode;
};

/** The ids match the export column names on the server. */
export const COLUMNS: Column[] = [
  {
    id: "full_name", label: "Name", sort: "full_name", nowrap: true,
    cell: (p) => <Link to={`/people/${p.id}`} className="font-medium text-primary hover:underline">{p.full_name}</Link>,
  },
  { id: "person_code", label: "Code", sort: "person_code", nowrap: true, cell: (p) => <span className="font-mono text-[13px]">{p.person_code}</span> },
  {
    id: "person_type", label: "Type", sort: "person_type", nowrap: true,
    cell: (p, meta) => meta?.person_types.find((t) => t.code === p.person_type)?.label ?? p.person_type,
  },
  { id: "organization", label: "Organisation", sort: "organization", cell: (p) => <span className="block max-w-52 truncate" title={p.organization}>{p.organization}</span> },
  { id: "department", label: "Department", sort: "department", cell: (p) => <span title={p.department}>{p.department_code}</span> },
  { id: "city", label: "City", sort: "city", nowrap: true, cell: (p) => p.city },
  {
    id: "status", label: "Status", sort: "status", nowrap: true,
    cell: (p, meta) => <Badge tone={STATUS_TONES[p.status]}>{meta?.statuses[p.status] ?? p.status}</Badge>,
  },
  { id: "email", label: "E-mail", cell: (p) => <span className="block max-w-52 truncate" title={p.email ?? undefined}>{p.email}</span> },
  { id: "phone", label: "Phone", nowrap: true, cell: (p) => <span className="font-mono text-[13px]">{p.phone}</span> },
  { id: "date_of_birth", label: "Date of birth", nowrap: true, cell: (p) => day(p.date_of_birth) },
  { id: "gender", label: "Gender", cell: (p) => p.gender },
  { id: "address", label: "Address", cell: (p) => p.address },
  { id: "joined_on", label: "Joined", sort: "joined_on", nowrap: true, cell: (p) => day(p.joined_on) },
  { id: "updated_at", label: "Updated", sort: "updated_at", nowrap: true, cell: (p) => day(p.updated_at) },
  { id: "class_year", label: "Class / year", nowrap: true, cell: attribute("class_year") },
  { id: "roll_number", label: "Roll number", nowrap: true, cell: attribute("roll_number") },
  { id: "programme", label: "Programme", nowrap: true, cell: attribute("programme") },
  { id: "cgpa", label: "CGPA", cell: attribute("cgpa") },
  { id: "employee_id", label: "Employee ID", nowrap: true, cell: attribute("employee_id") },
  { id: "designation", label: "Designation", nowrap: true, cell: attribute("designation") },
  { id: "skills", label: "Skills", cell: attribute("skills") },
  { id: "experience_years", label: "Experience (years)", cell: attribute("experience_years") },
  { id: "vehicle_number", label: "Vehicle number", nowrap: true, cell: attribute("vehicle_number") },
];

export const DEFAULT_COLUMNS = [
  "full_name", "person_code", "person_type", "organization", "department", "city", "status", "email", "phone",
];
