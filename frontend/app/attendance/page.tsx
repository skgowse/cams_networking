"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { AttendanceOverview } from "@/components/attendance/attendance-overview";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  fetchAttendanceSessions,
  fetchColleges,
  fetchMyAttendance,
} from "@/services/api";

export default function AttendancePage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const isStudentOnly =
    hasAnyRole("student") &&
    !hasAnyRole("super_admin", "college_admin", "principal", "hod", "faculty");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const sessions = useQuery({
    queryKey: ["attendance-sessions", collegeId],
    queryFn: () => fetchAttendanceSessions(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId && !isStudentOnly),
  });

  const myAttendance = useQuery({
    queryKey: ["my-attendance", collegeId],
    queryFn: () => fetchMyAttendance(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId && isStudentOnly),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Period-Wise Attendance &amp; Roster Overview
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Role-scoped attendance sessions separating AI predictions from faculty decisions.
            </p>
          </div>
          {colleges.data && colleges.data.length > 1 && (
            <select
              value={collegeId}
              onChange={(e) => setSelectedCollegeId(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
            >
              {colleges.data.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code}
                </option>
              ))}
            </select>
          )}
        </div>

        {isLoading ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">Loading...</CardContent>
          </Card>
        ) : !accessToken || !user ? (
          <Card>
            <CardHeader>
              <CardTitle>Sign In Required</CardTitle>
            </CardHeader>
            <CardContent>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : !collegeId ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              No college assigned to your session yet.
            </CardContent>
          </Card>
        ) : (
          <AttendanceOverview
            token={accessToken}
            collegeId={collegeId}
            sessions={sessions.data ?? []}
            studentSummary={myAttendance.data}
            isStudent={isStudentOnly}
            isFaculty={hasAnyRole("faculty")}
          />
        )}
      </div>
    </AppShell>
  );
}
