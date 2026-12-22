"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, History, RotateCcw } from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  downloadImportErrorReport,
  fetchColleges,
  fetchImportHistory,
  fetchJobMutations,
  rollbackImportJob,
} from "@/services/api";
import type { CollegeItem, ImportCategory, ImportHistoryItem, ImportJobItem } from "@/types/platform";

export function ImportHistoryPanel() {
  const { accessToken: token, user, isLoading } = useAuth();
  const [colleges, setColleges] = useState<CollegeItem[]>([]);
  const [collegeId, setCollegeId] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [jobs, setJobs] = useState<ImportJobItem[]>([]);
  const [expandedJobId, setExpandedJobId] = useState<string | null>(null);
  const [mutations, setMutations] = useState<ImportHistoryItem[]>([]);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    fetchColleges(token)
      .then((list) => {
        setColleges(list);
        setCollegeId(user?.college_id || list[0]?.id || "");
      })
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load colleges"));
  }, [token, user?.college_id]);

  const loadHistory = useCallback(() => {
    if (!token || !collegeId) return;
    fetchImportHistory(token, collegeId, (categoryFilter as ImportCategory) || undefined)
      .then(setJobs)
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load history"));
  }, [token, collegeId, categoryFilter]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const toggleMutations = async (jobId: string) => {
    if (!token || !collegeId) return;
    if (expandedJobId === jobId) {
      setExpandedJobId(null);
      return;
    }
    try {
      const items = await fetchJobMutations(token, collegeId, jobId);
      setMutations(items);
      setExpandedJobId(jobId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load job audit trail");
    }
  };

  const handleRollback = async (jobId: string) => {
    if (!token || !collegeId) return;
    setBusyJobId(jobId);
    setErrorMsg(null);
    setNoticeMsg(null);
    try {
      const res = await rollbackImportJob(token, collegeId, jobId);
      setNoticeMsg(res.message);
      loadHistory();
      if (expandedJobId === jobId) {
        const items = await fetchJobMutations(token, collegeId, jobId);
        setMutations(items);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Rollback failed");
    } finally {
      setBusyJobId(null);
    }
  };

  if (isLoading) return <div className="text-sm text-[var(--text-secondary)]">Loading...</div>;
  if (!token) {
    return (
      <Card>
        <CardContent className="space-y-3 p-6 text-sm">
          <p>Sign in to view institutional bulk import history and rollback audit logs.</p>
          <Link href="/login">
            <Button variant="primary">Sign In</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Import History &amp; Rollback</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Immutable audit log of uploaded spreadsheets, record mutations, error reports, and safe rollbacks.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            value={collegeId}
            onChange={(e) => setCollegeId(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs"
          >
            {colleges.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs"
          >
            <option value="">All Categories</option>
            <option value="departments">Departments</option>
            <option value="faculty">Faculty</option>
            <option value="students">Students</option>
            <option value="classrooms">Classrooms</option>
            <option value="subjects">Subjects</option>
            <option value="timetable">Timetable</option>
            <option value="cameras">Cameras</option>
            <option value="nvr_dvrs">NVR / DVRs</option>
          </select>
        </div>
      </div>

      {errorMsg && (
        <div className="flex items-start gap-2 rounded-md border border-rose-300 bg-rose-50 px-4 py-3 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}
      {noticeMsg && (
        <div className="flex items-start gap-2 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{noticeMsg}</span>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <History className="h-4 w-4" />
            <span>Import Jobs ({jobs.length})</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {jobs.length === 0 ? (
            <p className="text-xs text-[var(--text-secondary)]">
              No bulk import jobs recorded yet for this college.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="bg-[var(--bg-muted)]">
                <tr>
                  <th className="px-3 py-2">File</th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Created / Updated / Skipped / Errors</th>
                  <th className="px-3 py-2">Timestamp</th>
                  <th className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <React.Fragment key={j.id}>
                    <tr className="border-t border-[var(--border-subtle)]">
                      <td className="px-3 py-2 font-medium">{j.original_filename || j.id}</td>
                      <td className="px-3 py-2">{j.category}</td>
                      <td className="px-3 py-2">
                        <Badge
                          tone={
                            j.status === "COMPLETED"
                              ? "success"
                              : j.status === "ROLLED_BACK"
                                ? "warning"
                                : j.status === "FAILED"
                                  ? "danger"
                                  : "neutral"
                          }
                        >
                          {j.status}
                        </Badge>
                      </td>
                      <td className="px-3 py-2">
                        +{j.created_count} / ~{j.updated_count} / ↷{j.skipped_count} / ✕
                        {j.invalid_rows}
                      </td>
                      <td className="px-3 py-2 text-[var(--text-secondary)]">
                        {new Date(j.created_at).toLocaleString()}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap gap-1.5">
                          <Button
                            variant="outline"
                            className="px-2 py-1 text-[11px]"
                            onClick={() => toggleMutations(j.id)}
                          >
                            {expandedJobId === j.id ? "Hide Trail" : "Audit Trail"}
                          </Button>
                          {j.invalid_rows > 0 && (
                            <Button
                              variant="outline"
                              className="px-2 py-1 text-[11px]"
                              onClick={() => downloadImportErrorReport(token, collegeId, j.id, "csv")}
                            >
                              <Download className="h-3 w-3" />
                              <span>Errors</span>
                            </Button>
                          )}
                          {j.rollback_available && j.status === "COMPLETED" && (
                            <Button
                              variant="outline"
                              disabled={busyJobId === j.id}
                              className="border-rose-300 px-2 py-1 text-[11px] text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300 dark:hover:bg-rose-950/40"
                              onClick={() => handleRollback(j.id)}
                            >
                              <RotateCcw className="h-3 w-3" />
                              <span>{busyJobId === j.id ? "..." : "Rollback"}</span>
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {expandedJobId === j.id && (
                      <tr className="border-t border-[var(--border-subtle)] bg-[var(--bg-muted)]/30">
                        <td colSpan={6} className="p-3">
                          <div className="space-y-1 text-[11px]">
                            <div className="font-semibold">
                              Mutation &amp; Event History ({mutations.length})
                            </div>
                            {mutations.map((m) => (
                              <div
                                key={m.id}
                                className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5"
                              >
                                <span>
                                  <strong>{m.event_type}</strong> · {m.target_table || "-"} (
                                  <code>{m.target_record_id || "-"}</code>) · action:{" "}
                                  <code>{m.action}</code>
                                </span>
                                <span className="text-[var(--text-secondary)]">
                                  {m.rolled_back ? "Rolled Back · " : ""}
                                  {new Date(m.created_at).toLocaleString()}
                                </span>
                              </div>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
