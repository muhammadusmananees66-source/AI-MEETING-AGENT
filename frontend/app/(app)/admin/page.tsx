"use client";

import { useEffect, useState } from "react";
import {
  AuditLogEntry,
  OrgUser,
  deactivateUser,
  getAuditLog,
  getCurrentUser,
  listOrgUsers,
  updateUserRole,
} from "@/lib/api";
import {
  Alert,
  Card,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  SectionTitle,
  Skeleton,
  cx,
  inputClass,
} from "../../components/ui";

const ROLES: OrgUser["role"][] = ["owner", "admin", "member"];

const ROLE_BADGES: Record<string, string> = {
  owner: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  admin: "bg-sky-50 text-sky-700 ring-sky-200",
  member: "bg-slate-100 text-slate-700 ring-slate-200",
};

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join("") || "?"
  );
}

export default function AdminPage() {
  const [currentUser, setCurrentUser] = useState<OrgUser | null>(null);
  const [users, setUsers] = useState<OrgUser[]>([]);
  const [auditLog, setAuditLog] = useState<AuditLogEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingUserId, setPendingUserId] = useState<string | null>(null);
  const [deactivateTarget, setDeactivateTarget] = useState<OrgUser | null>(null);

  async function loadAll() {
    setError(null);
    try {
      const [me, userList, log] = await Promise.all([
        getCurrentUser(),
        listOrgUsers(),
        getAuditLog(),
      ]);
      setCurrentUser(me);
      setUsers(userList);
      setAuditLog(log);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load admin data. You may not have permission to view this page."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleDeactivate() {
    if (!deactivateTarget) return;
    const userId = deactivateTarget.id;
    setActionError(null);
    setPendingUserId(userId);
    try {
      await deactivateUser(userId);
      setDeactivateTarget(null);
      await loadAll();
    } catch (err) {
      setDeactivateTarget(null);
      setActionError(err instanceof Error ? err.message : "Failed to deactivate user.");
    } finally {
      setPendingUserId(null);
    }
  }

  async function handleRoleChange(userId: string, role: OrgUser["role"]) {
    setActionError(null);
    setPendingUserId(userId);
    try {
      await updateUserRole(userId, role);
      await loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update role.");
    } finally {
      setPendingUserId(null);
    }
  }

  if (loading) {
    return (
      <div>
        <PageHeader title="Admin" description="Manage users in your organization." />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }
  if (error) {
    return (
      <div>
        <PageHeader title="Admin" description="Manage users in your organization." />
        <Alert variant="error" title="Couldn't load admin data">
          {error}
        </Alert>
      </div>
    );
  }

  const isOwner = currentUser?.role === "owner";

  return (
    <div className="animate-fade-in-up space-y-8">
      <PageHeader
        title="Admin"
        description={`Manage users in your organization. ${isOwner ? "" : "Role changes require owner access."}`}
      />

      {actionError && (
        <Alert variant="error" onDismiss={() => setActionError(null)}>
          {actionError}
        </Alert>
      )}

      <section>
        <div className="mb-3">
          <SectionTitle icon="users" count={users.length}>
            Users
          </SectionTitle>
        </div>
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50/70 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Name</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((user) => (
                  <tr key={user.id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
                          {initials(user.full_name)}
                        </span>
                        <span className="font-medium text-slate-900">{user.full_name}</span>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-slate-500">{user.email}</td>
                    <td className="px-5 py-3.5">
                      {isOwner ? (
                        <select
                          value={user.role}
                          disabled={pendingUserId === user.id || user.id === currentUser?.id}
                          onChange={(e) =>
                            handleRoleChange(user.id, e.target.value as OrgUser["role"])
                          }
                          aria-label={`Role for ${user.full_name}`}
                          className={cx(inputClass, "w-auto py-1.5 pr-8 text-xs")}
                        >
                          {ROLES.map((r) => (
                            <option key={r} value={r}>
                              {r}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span
                          className={cx(
                            "rounded-full px-2.5 py-1 text-xs font-medium capitalize ring-1 ring-inset",
                            ROLE_BADGES[user.role] ?? ROLE_BADGES.member
                          )}
                        >
                          {user.role}
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {user.id !== currentUser?.id && (
                        <button
                          type="button"
                          onClick={() => setDeactivateTarget(user)}
                          disabled={pendingUserId === user.id}
                          className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-red-600 transition-colors hover:bg-red-50 disabled:opacity-50"
                        >
                          Deactivate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </section>

      <section>
        <div className="mb-3">
          <SectionTitle icon="shield" count={auditLog.length}>
            Audit log
          </SectionTitle>
        </div>
        <Card className="overflow-hidden">
          {auditLog.length === 0 ? (
            <EmptyState icon="shield" title="No audit events yet" />
          ) : (
            <ul className="divide-y divide-slate-100">
              {auditLog.map((entry) => (
                <li key={entry.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-3 text-sm">
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
                    {entry.action}
                  </span>
                  <span className="text-slate-700">{entry.detail}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>

      <ConfirmDialog
        open={deactivateTarget !== null}
        title="Deactivate this user?"
        description={
          <>
            <span className="font-medium text-slate-700">{deactivateTarget?.full_name}</span> (
            {deactivateTarget?.email}) will no longer be able to sign in.
          </>
        }
        confirmLabel="Deactivate"
        busy={pendingUserId !== null && pendingUserId === deactivateTarget?.id}
        onConfirm={handleDeactivate}
        onCancel={() => setDeactivateTarget(null)}
      />
    </div>
  );
}
