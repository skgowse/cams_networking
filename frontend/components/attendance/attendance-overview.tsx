"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { FacultyVerificationConsole } from "@/components/attendance/faculty-verification-console";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { fetchAttendanceSessionDetail } from "@/services/api";
import type { AttendanceSessionSummary, StudentAttendanceSummary } from "@/types/platform";

export function AttendanceOverview({
  token,
  collegeId,
  sessions,
  studentSummary,
  isStudent,
  isFaculty,
}: {
  token: string;
  collegeId: string;
  sessions: AttendanceSessionSummary[];
  studentSummary?: StudentAttendanceSummary;
  isStudent: boolean;
  isFaculty: boolean;
}) {
  const [selectedSessionId, setSelectedSessionId] = useState("");
  const activeSessionId = selectedSessionId || sessions[0]?.id || "";

  const detail = useQuery({
    queryKey: ["attendance-session-detail", collegeId, activeSessionId],
    queryFn: () => fetchAttendanceSessionDetail(token, collegeId, activeSessionId),
    enabled: Boolean(token && collegeId && activeSessionId && !isStudent),
  });

  if (isStudent && studentSummary) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-4">
          <Card>
            <CardContent>
              <div className="text-xs text-[var(--text-secondary)]">Attendance %</div>
              <div className="text-2xl font-semibold">{studentSummary.attendance_percentage}%</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent>
              <div className="text-xs text-[var(--text-secondary)]">Present</div>
              <div className="text-2xl font-semibold">{studentSummary.present_count}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent>
              <div className="text-xs text-[var(--text-secondary)]">Absent</div>
              <div className="text-2xl font-semibold">{studentSummary.absent_count}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent>
              <div className="text-xs text-[var(--text-secondary)]">Pending Review</div>
              <div className="text-2xl font-semibold">{studentSummary.pending_count}</div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Personal Period Attendance History ({studentSummary.roll_number})</CardTitle>
          </CardHeader>
          <CardContent className="divide-y divide-[var(--border-subtle)] text-sm">
            {studentSummary.history.map((item) => (
              <div key={item.session_id} className="flex items-center justify-between py-2.5">
                <div>
                  <div className="font-medium">
                    {item.subject_code} — {item.subject_name}
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    Date: {item.session_date} · Session State: {item.session_status}
                  </div>
                </div>
                <Badge tone={item.faculty_status === "PRESENT" ? "success" : "neutral"}>
                  {item.effective_status}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <Card className="lg:col-span-4">
        <CardHeader>
          <CardTitle>Period Sessions ({sessions.length})</CardTitle>
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] p-0">
          {sessions.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setSelectedSessionId(s.id)}
              className={`flex w-full flex-col gap-1.5 px-5 py-3 text-left text-sm transition-colors hover:bg-[var(--bg-muted)] ${
                s.id === activeSessionId ? "bg-[var(--bg-muted)]" : ""
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium">
                  {s.section_code} · {s.subject_code}
                </span>
                <Badge
                  tone={
                    s.status === "POSTED_SUCCESSFULLY"
                      ? "success"
                      : s.status === "NEEDS_REVIEW" || s.status === "SUBMISSION_FAILED"
                        ? "warning"
                        : "neutral"
                  }
                >
                  {s.status}
                </Badge>
              </div>
              <div className="text-xs text-[var(--text-secondary)]">
                {s.session_date} · {s.classroom_label} · {s.faculty_name}
              </div>
            </button>
          ))}
          {sessions.length === 0 && (
            <p className="p-5 text-xs text-[var(--text-secondary)]">
              No period attendance sessions generated yet.
            </p>
          )}
        </CardContent>
      </Card>

      <div className="lg:col-span-8">
        {detail.data ? (
          <FacultyVerificationConsole
            key={detail.data.session.id}
            token={token}
            collegeId={collegeId}
            detail={detail.data}
            isFaculty={isFaculty}
          />
        ) : (
          <Card>
            <CardContent className="py-10 text-center text-sm text-[var(--text-secondary)]">
              Select an attendance session to review AI predictions, approve, and submit to eCAP.
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
