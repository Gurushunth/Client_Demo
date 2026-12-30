export type User = {
  id: number; email: string; full_name: string; role: string; role_label: string;
  organization_id: number | null; organization: string | null;
  department_id: number | null; department: string | null;
  can_edit: boolean; can_email: boolean; is_admin: boolean; masked: boolean;
};

export type Field = { key: string; label: string; type: "text" | "number" | "list" };

export type Meta = {
  org_types: { code: string; label: string; person_types: string[] }[];
  person_types: { code: string; label: string; plural: string; fields: Field[] }[];
  organizations: { id: number; code: string; name: string; type: string }[];
  departments: { id: number; code: string; name: string; organization_id: number }[];
  cities: string[];
  class_years: string[];
  statuses: Record<string, string>;
  genders: string[];
  activity_kinds: Record<string, string>;
};

export type Person = {
  id: number; person_code: string; full_name: string; email: string | null; phone: string | null;
  date_of_birth: string | null; gender: string | null; address: string | null; city: string;
  organization_id: number; organization: string; org_type: string;
  department_id: number; department: string; department_code: string;
  person_type: string; status: string; joined_on: string | null;
  attributes: Record<string, string | number | string[]>;
  version: number; created_at: string; updated_at: string;
};

export type Activity = {
  id: number; kind: string; title: string; organiser: string | null; event_date: string; result: string | null;
};

export type Filter = {
  q?: string; fuzzy?: "auto" | "on" | "off";
  organization_ids?: number[]; org_types?: string[]; department_codes?: string[];
  person_types?: string[]; class_years?: string[]; cities?: string[]; statuses?: string[];
  activity_kinds?: string[];
  activity_from?: string; activity_to?: string; joined_from?: string; joined_to?: string;
  updated_from?: string; updated_to?: string; min_cgpa?: number;
};

export type SearchResult = {
  rows: Person[]; total: number; page: number; page_size: number; fuzzy_words: string[]; took_ms: number;
};

export type Selection = { ids: number[] } | { filter: Filter };

export type DeliveryStatus = "queued" | "sending" | "sent" | "failed" | "needs_review";

export type Campaign = {
  id: number; subject: string; body: string; sent_by: string; created_at: string; scheduled_at?: string | null;
  selected: number; duplicates_removed: number; no_email: number; already_sent: number; total: number;
  counts: Record<DeliveryStatus, number>;
};

export type EmailTemplate = {
  id: number; name: string; subject: string; body: string; created_at: string; updated_at: string;
};

export type Delivery = {
  id: number; person_id: number; name: string; code: string; email: string; status: DeliveryStatus;
  attempts: number; error: string | null; sent_at: string | null;
};
