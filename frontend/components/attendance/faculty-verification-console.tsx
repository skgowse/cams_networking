"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Send } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  approveFacultyAttendance,
  fetchEcapSubmissions,
  saveFacultyDraft,
  submitApprovedToEcap,
} from "@/services/api";
import type {
  AttendanceSessionDetail,
  FacultyDecisionStatus,
} from "@/types/platform";

export function FacultyVerificationConsole({
  token,
  collegeId,
  detail,
  isFaculty,
}: {
  token: string;
  collegeId: string;
  detail: AttendanceSessionDetail;
  isFaculty: boolean;
}) {
  const queryClient = useQueryClient();
  const [decisions, setDecisions] = useState<Record<string, FacultyDecisionStatus>>({});
  const [confirmModalOpen, setConfirmModalOpen] = useState(false);
  const [confirmationNote, setConfirmationNote] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const session = detail.session;
  const ecapHistory = useQuery({
    queryKey: ["ecap-submissions", collegeId, session.id],
    queryFn: () => fetchEcapSubmissions(token, collegeId, session.id),
    enabled: Boolean(token && session.id),
  });

  const resolvedStatus = (studentId: string, aiStatus: string, facStatus: FacultyDecisionStatus | null): FacultyDecisionStatus => {
    if (decisions[studentId]) return decisions[studentId];
    if (facStatus) return facStatus;
    if (aiStatus === "PRESENT") return "PRESENT";
    if (aiStatus === "ABSENT") return "ABSENT";
    return "NEEDS_REVIEW";
  };

  const rowsWithDecision = detail.records.map((r) => ({
    ...r,
    effectiveDecision: resolvedStatus(r.student_id, r.ai_status, r.faculty_status),
  }));

  const presentTotal = rowsWithDecision.filter(
    (r) => r.effectiveDecision === "PRESENT" || r.effectiveDecision === "EXCUSED"
  ).length;
  const absentTotal = rowsWithDecision.filter((r) => r.effectiveDecision === "ABSENT").length;
  const reviewTotal = rowsWithDecision.filter((r) => r.effectiveDecision === "NEEDS_REVIEW").length;

  const isEditable = [
    "GENERATED",
    "PENDING_VERIFICATION",
    "NEEDS_REVIEW",
    "FACULTY_REVIEW",
    "DRAFT_SAVED",
  ].includes(session.status);

  const canSubmitEcap = [
    "APPROVED_BY_FACULTY",
    "READY_FOR_ECAP",
    "SUBMISSION_FAILED",
  ].includes(session.status);

  const refresh = () => {
    setErrorMsg(null);
    queryClient.invalidateQueries({ queryKey: ["attendance-sessions", collegeId] });
    queryClient.invalidateQueries({
      queryKey: ["attendance-session-detail", collegeId, session.id],
    });
    queryClient.invalidateQueries({ queryKey: ["ecap-submissions", collegeId, session.id] });
  };

  const draftMut = useMutation({
    mutationFn: () =>
      saveFacultyDraft(
        token,
        collegeId,
        session.id,
        rowsWithDecision.map((r) => ({
          student_id: r.student_id,
          faculty_status: r.effectiveDecision,
        }))
      ),
    onSuccess: () => {
      setInfoMsg("Faculty verification draft saved.");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed to save draft"),
  });

  const approveMut = useMutation({
    mutationFn: async () => {
      await saveFacultyDraft(
        token,
        collegeId,
        session.id,
        rowsWithDecision.map((r) => ({
          student_id: r.student_id,
          faculty_status: r.effectiveDecision,
        }))
      );
      return approveFacultyAttendance(token, collegeId, session.id, confirmationNote || undefined);
    },
    onSuccess: () => {
      setConfirmModalOpen(false);
      setInfoMsg("Attendance explicitly approved by faculty and ready for eCAP submission.");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Approval failed"),
  });

  const ecapMut = useMutation({
    mutationFn: (simulateFailure: boolean) =>
      submitApprovedToEcap(token, collegeId, session.id, simulateFailure),
    onSuccess: (sub) => {
      setInfoMsg(
        sub.status === "SUCCESS"
          ? `Submitted via ${sub.adapter_mode} adapter (Ref: ${sub.external_reference_id}).`
          : `Submission failed: ${sub.error_message}`
      );
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "eCAP submission failed"),
  });

  return (
    <div className="space-y-4">
      {errorMsg && (
        <p className="rounded-md border border-rose-300 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
          {errorMsg}
        </p>
      )}
      {infoMsg && (
        <p className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
          {infoMsg}
        </p>
      )}

      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>
              {session.section_code} · {session.subject_code} ({session.session_date})
            </CardTitle>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
              Room: {session.classroom_label} · Assigned: {session.faculty_name}
            </p>
          </div>
          <Badge
            tone={
              session.status === "POSTED_SUCCESSFULLY"
                ? "success"
                : session.status === "SUBMISSION_FAILED" || session.status === "NEEDS_REVIEW"
                  ? "warning"
                  : "neutral"
            }
          >
            {session.status}
          </Badge>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)] px-3 py-2 text-xs">
            <span>
              Totals: <strong>{presentTotal} Present</strong> ·{" "}
              <strong>{absentTotal} Absent</strong> ·{" "}
              <strong>{reviewTotal} Needs Review</strong>
            </span>
            {reviewTotal > 0 && (
              <span className="flex items-center gap-1 font-medium text-amber-700 dark:text-amber-300">
                <AlertTriangle className="h-3.5 w-3.5" />
                Resolve all NEEDS_REVIEW rows before approving
              </span>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2">Roll #</th>
                  <th className="py-2">Student</th>
                  <th className="py-2">AI Prediction</th>
                  <th className="py-2">Confidence</th>
                  <th className="py-2">Faculty Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {rowsWithDecision.map((rec) => (
                  <tr key={rec.id}>
                    <td className="py-2 font-mono">{rec.roll_number}</td>
                    <td className="py-2">{rec.student_name}</td>
                    <td className="py-2">
                      <Badge
                        tone={
                          rec.ai_status === "PRESENT"
                            ? "success"
                            : rec.ai_status === "NEEDS_REVIEW"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {rec.ai_status}
                      </Badge>
                    </td>
                    <td className="py-2 font-mono">
                      {rec.ai_confidence !== null
                        ? `${Math.round(rec.ai_confidence * 100)}% (${rec.ai_frames_matched}f)`
                        : "—"}
                    </td>
                    <td className="py-2">
                      {isFaculty && isEditable ? (
                        <select
                          value={rec.effectiveDecision}
                          onChange={(e) =>
                            setDecisions({
                              ...decisions,
                              [rec.student_id]: e.target.value as FacultyDecisionStatus,
                            })
                          }
                          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
                        >
                          <option value="PRESENT">Present</option>
                          <option value="ABSENT">Absent</option>
                          <option value="EXCUSED">Excused</option>
                          <option value="NEEDS_REVIEW">Needs Review</option>
                        </select>
                      ) : (
                        <Badge tone={rec.effectiveDecision === "PRESENT" ? "success" : "neutral"}>
                          {rec.faculty_status ?? rec.effectiveDecision}
                        </Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {isFaculty && isEditable && (
            <div className="flex flex-wrap gap-2 pt-2">
              <Button
                variant="outline"
                disabled={draftMut.isPending}
                onClick={() => draftMut.mutate()}
              >
                {draftMut.isPending ? "Saving..." : "Save Draft"}
              </Button>
              <Button
                disabled={reviewTotal > 0 || approveMut.isPending}
                onClick={() => setConfirmModalOpen(true)}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Approve Attendance</span>
              </Button>
            </div>
          )}

          {confirmModalOpen && (
            <div className="space-y-3 rounded-md border border-sky-300 bg-sky-50/70 p-4 text-xs dark:border-sky-800 dark:bg-sky-950/40">
              <div className="font-semibold">Confirm Final Faculty Approval</div>
              <p className="text-[var(--text-secondary)]">
                You are approving {presentTotal} Present and {absentTotal} Absent records for{" "}
                {session.section_code} ({session.subject_code}). Only after this approval can the
                list be submitted to eCAP.
              </p>
              <input
                placeholder="Optional confirmation note"
                value={confirmationNote}
                onChange={(e) => setConfirmationNote(e.target.value)}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5"
              />
              <div className="flex gap-2">
                <Button disabled={approveMut.isPending} onClick={() => approveMut.mutate()}>
                  {approveMut.isPending ? "Approving..." : "Confirm & Approve"}
                </Button>
                <Button variant="outline" onClick={() => setConfirmModalOpen(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Authorised eCAP Submission</CardTitle>
          <Badge tone="warning">Simulated eCAP Adapter</Badge>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {isFaculty && canSubmitEcap && (
            <div className="flex flex-wrap gap-2">
              <Button disabled={ecapMut.isPending} onClick={() => ecapMut.mutate(false)}>
                <Send className="h-3.5 w-3.5" />
                <span>
                  {session.status === "SUBMISSION_FAILED"
                    ? "Retry eCAP Submission"
                    : "Submit Approved Attendance to eCAP"}
                </span>
              </Button>
            </div>
          )}
          {!canSubmitEcap && session.status !== "POSTED_SUCCESSFULLY" && (
            <p className="text-[var(--text-secondary)]">
              Explicit faculty approval is mandatory before eCAP submission is unlocked.
            </p>
          )}

          <div className="divide-y divide-[var(--border-subtle)]">
            {(ecapHistory.data ?? []).map((sub) => (
              <div key={sub.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div>
                  <div className="font-medium">
                    {sub.external_reference_id ?? "Pending Confirmation"} (Attempts:{" "}
                    {sub.attempt_count})
                  </div>
                  <div className="text-[var(--text-secondary)]">
                    Adapter: {sub.adapter_mode} {sub.simulated ? "(Simulated)" : ""} ·{" "}
                    {sub.confirmed_at
                      ? `Confirmed ${new Date(sub.confirmed_at).toLocaleString()}`
                      : sub.error_message ?? "In Progress"}
                  </div>
                </div>
                <Badge
                  tone={
                    sub.status === "SUCCESS"
                      ? "success"
                      : sub.status === "FAILED"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {sub.status}
                </Badge>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
