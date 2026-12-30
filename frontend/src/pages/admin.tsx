import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, KeyRound, Plus, ShieldCheck, UserPlus } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card, ErrorState, PageHeader, Skeleton } from "@/components/ui/display";
import { FormField, Input, Select } from "@/components/ui/form";
import { Dialog } from "@/components/ui/overlay";
import { Table, Td, Tr } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useCurrentUser, useMeta } from "@/lib/session";

type AdminUser = {
  id: number; email: string; full_name: string; role: string; role_label: string;
  organization_id: number | null; organization: string | null;
  department_id: number | null; department: string | null;
  is_active: boolean; created_at: string;
};

type AdminOrg = {
  id: number; parent_id: number | null; kind: "district" | "organisation" | "department";
  type: string | null; type_label: string | null; code: string; name: string; city: string | null;
};

export function AdminPage() {
  const me = useCurrentUser();
  const meta = useMeta();
  const client = useQueryClient();
  const [tab, setTab] = useState<"users" | "orgs">("users");
  const [addingUser, setAddingUser] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminUser | null>(null);
  const [addingOrg, setAddingOrg] = useState(false);

  const users = useQuery({ queryKey: ["admin-users"], queryFn: () => api.get<AdminUser[]>("/admin/users") });
  const orgs = useQuery({ queryKey: ["admin-orgs"], queryFn: () => api.get<AdminOrg[]>("/admin/organizations") });

  const toggleActive = useMutation({
    mutationFn: (u: AdminUser) => api.patch<AdminUser>(`/admin/users/${u.id}`, { is_active: !u.is_active }),
    onSuccess: (u) => {
      toast.success(`${u.email} ${u.is_active ? "activated" : "deactivated"}`);
      client.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });

  return (
    <>
      <PageHeader title="Admin console" description="Manage user accounts, roles, and organisations in your scope.">
        <div className="flex gap-2">
          <Button variant={tab === "users" ? "default" : "outline"} size="sm" onClick={() => setTab("users")}>
            <ShieldCheck />Users
          </Button>
          <Button variant={tab === "orgs" ? "default" : "outline"} size="sm" onClick={() => setTab("orgs")}>
            <Building2 />Organisations
          </Button>
        </div>
      </PageHeader>

      {tab === "users" && (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <h2 className="font-semibold">User accounts</h2>
            <Button size="sm" onClick={() => setAddingUser(true)}><UserPlus />New user</Button>
          </div>
          {users.isError ? <ErrorState error={users.error} retry={() => users.refetch()} />
            : users.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
            : (
              <Table head={["Name", "E-mail", "Role", "Scope", "Status", ""]}>
                {users.data.map((u) => (
                  <Tr key={u.id}>
                    <Td className="font-medium whitespace-nowrap">{u.full_name}</Td>
                    <Td>{u.email}</Td>
                    <Td className="whitespace-nowrap">{u.role_label}</Td>
                    <Td className="text-muted-foreground">
                      {u.department ? `${u.department}, ` : ""}{u.organization ?? "Whole district"}
                    </Td>
                    <Td>
                      <Badge tone={u.is_active ? "good" : "neutral"}>{u.is_active ? "Active" : "Inactive"}</Badge>
                    </Td>
                    <Td className="whitespace-nowrap text-right">
                      <span className="inline-flex gap-1.5">
                        <Button size="sm" variant="outline" onClick={() => setResetTarget(u)}><KeyRound />Password</Button>
                        {u.id !== me.id && (
                          <Button
                            size="sm" variant="outline"
                            busy={toggleActive.isPending && toggleActive.variables?.id === u.id}
                            onClick={() => toggleActive.mutate(u)}
                          >
                            {u.is_active ? "Deactivate" : "Activate"}
                          </Button>
                        )}
                      </span>
                    </Td>
                  </Tr>
                ))}
              </Table>
            )}
        </Card>
      )}

      {tab === "orgs" && (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <h2 className="font-semibold">Organisations & departments</h2>
            <Button size="sm" onClick={() => setAddingOrg(true)}>
              <Plus />{me.role === "super_admin" ? "Add organisation / dept" : "Add department"}
            </Button>
          </div>
          {orgs.isError ? <ErrorState error={orgs.error} retry={() => orgs.refetch()} />
            : orgs.isPending ? <div className="grid gap-3 p-4"><Skeleton className="h-5" /><Skeleton className="h-5" /></div>
            : (
              <Table head={["Code", "Name", "Kind", "Type", "City"]}>
                {orgs.data.map((o) => (
                  <Tr key={o.id}>
                    <Td className="font-mono text-xs">{o.code}</Td>
                    <Td className="font-medium">{o.name}</Td>
                    <Td className="capitalize">{o.kind}</Td>
                    <Td className="text-muted-foreground">{o.type_label ?? "–"}</Td>
                    <Td className="text-muted-foreground">{o.city ?? "–"}</Td>
                  </Tr>
                ))}
              </Table>
            )}
        </Card>
      )}

      {addingUser && orgs.data && (
        <CreateUserDialog
          isSuperAdmin={me.role === "super_admin"}
          defaultOrgId={me.organization_id}
          orgs={orgs.data}
          onClose={() => setAddingUser(false)}
          onCreated={() => {
            setAddingUser(false);
            client.invalidateQueries({ queryKey: ["admin-users"] });
          }}
        />
      )}

      {resetTarget && (
        <ResetPasswordDialog
          target={resetTarget}
          onClose={() => setResetTarget(null)}
        />
      )}

      {addingOrg && orgs.data && meta.data && (
        <CreateOrgDialog
          isSuperAdmin={me.role === "super_admin"}
          defaultOrgId={me.organization_id}
          orgs={orgs.data}
          orgTypes={meta.data.org_types}
          onClose={() => setAddingOrg(false)}
          onCreated={() => {
            setAddingOrg(false);
            client.invalidateQueries({ queryKey: ["admin-orgs"] });
            client.invalidateQueries({ queryKey: ["meta"] });
          }}
        />
      )}
    </>
  );
}

function CreateUserDialog({
  isSuperAdmin, defaultOrgId, orgs, onClose, onCreated,
}: {
  isSuperAdmin: boolean; defaultOrgId: number | null; orgs: AdminOrg[]; onClose: () => void; onCreated: () => void;
}) {
  const organisations = orgs.filter((o) => o.kind === "organisation");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("dept_staff");
  const [orgId, setOrgId] = useState<number>(defaultOrgId ?? organisations[0]?.id ?? 0);
  const departments = orgs.filter((o) => o.kind === "department" && o.parent_id === orgId);
  const [deptId, setDeptId] = useState<number>(departments[0]?.id ?? 0);

  const create = useMutation({
    mutationFn: () => api.post("/admin/users", {
      email,
      full_name: fullName,
      password,
      role,
      organization_id: role === "super_admin" ? null : orgId,
      department_id: role === "dept_staff" ? (deptId || departments[0]?.id || null) : null,
    }),
    onSuccess: () => { toast.success("User created"); onCreated(); },
  });

  return (
    <Dialog
      open onClose={onClose} title="New user account"
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="new-user" busy={create.isPending}>Create user</Button></>}
    >
      <form id="new-user" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
        <FormField label="Full name">{(id) => <Input id={id} required minLength={2} value={fullName} onChange={(e) => setFullName(e.target.value)} />}</FormField>
        <FormField label="E-mail">{(id) => <Input id={id} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</FormField>
        <FormField label="Temporary password">{(id) => <Input id={id} type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />}</FormField>
        <FormField label="Role">
          {(id) => (
            <Select id={id} value={role} onChange={(e) => setRole(e.target.value)}>
              {isSuperAdmin && <option value="super_admin">Super admin</option>}
              <option value="org_admin">Organisation admin</option>
              <option value="dept_staff">Department staff</option>
              <option value="viewer">Viewer</option>
            </Select>
          )}
        </FormField>
        {role !== "super_admin" && isSuperAdmin && (
          <FormField label="Organisation">
            {(id) => (
              <Select id={id} value={orgId} onChange={(e) => { const next = Number(e.target.value); setOrgId(next); setDeptId(0); }}>
                {organisations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
              </Select>
            )}
          </FormField>
        )}
        {role === "dept_staff" && (
          <FormField label="Department">
            {(id) => (
              <Select id={id} value={deptId || departments[0]?.id || ""} onChange={(e) => setDeptId(Number(e.target.value))}>
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </Select>
            )}
          </FormField>
        )}
      </form>
    </Dialog>
  );
}

function ResetPasswordDialog({ target, onClose }: { target: AdminUser; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/users/${target.id}`, { password }),
    onSuccess: () => { toast.success(`Password updated for ${target.email}`); onClose(); },
  });
  return (
    <Dialog
      open onClose={onClose} title={`Reset password: ${target.email}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="reset-pw" busy={save.isPending}>Save password</Button></>}
    >
      <form id="reset-pw" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
        <FormField label="New password (min 8 characters)">
          {(id) => <Input id={id} type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />}
        </FormField>
      </form>
    </Dialog>
  );
}

function CreateOrgDialog({
  isSuperAdmin, defaultOrgId, orgs, orgTypes, onClose, onCreated,
}: {
  isSuperAdmin: boolean; defaultOrgId: number | null; orgs: AdminOrg[];
  orgTypes: { code: string; label: string }[]; onClose: () => void; onCreated: () => void;
}) {
  const organisations = orgs.filter((o) => o.kind === "organisation");
  const [kind, setKind] = useState<"organisation" | "department">(isSuperAdmin ? "organisation" : "department");
  const [parentId, setParentId] = useState<number>(defaultOrgId ?? organisations[0]?.id ?? 0);
  const [type, setType] = useState(orgTypes[0]?.code ?? "college");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");

  const create = useMutation({
    mutationFn: () => api.post("/admin/organizations", {
      kind,
      parent_id: kind === "department" ? parentId : null,
      type: kind === "organisation" ? type : null,
      code,
      name,
      city: city || null,
    }),
    onSuccess: () => { toast.success(`${kind === "organisation" ? "Organisation" : "Department"} created`); onCreated(); },
  });

  return (
    <Dialog
      open onClose={onClose} title={kind === "organisation" ? "New organisation" : "New department"}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="new-org" busy={create.isPending}>Create</Button></>}
    >
      <form id="new-org" className="grid gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
        {isSuperAdmin && (
          <FormField label="Kind">
            {(id) => (
              <Select id={id} value={kind} onChange={(e) => setKind(e.target.value as "organisation" | "department")}>
                <option value="organisation">Organisation</option>
                <option value="department">Department</option>
              </Select>
            )}
          </FormField>
        )}
        {kind === "organisation" ? (
          <FormField label="Organisation type">
            {(id) => (
              <Select id={id} value={type} onChange={(e) => setType(e.target.value)}>
                {orgTypes.map((t) => <option key={t.code} value={t.code}>{t.label}</option>)}
              </Select>
            )}
          </FormField>
        ) : (
          isSuperAdmin && (
            <FormField label="Parent organisation">
              {(id) => (
                <Select id={id} value={parentId} onChange={(e) => setParentId(Number(e.target.value))}>
                  {organisations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                </Select>
              )}
            </FormField>
          )
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Short code">{(id) => <Input id={id} required minLength={2} maxLength={20} placeholder="e.g. KCT or AI" value={code} onChange={(e) => setCode(e.target.value)} />}</FormField>
          <FormField label="City (optional)">{(id) => <Input id={id} maxLength={80} value={city} onChange={(e) => setCity(e.target.value)} />}</FormField>
        </div>
        <FormField label="Full name">{(id) => <Input id={id} required minLength={2} maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />}</FormField>
      </form>
    </Dialog>
  );
}
