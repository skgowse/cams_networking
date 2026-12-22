"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { TimetableManager } from "@/components/timetable/timetable-manager";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  fetchColleges,
  fetchPeriods,
  fetchTimetableEntries,
  fetchTimetableSetup,
  fetchTimetableVersions,
} from "@/services/api";

export default function TimetablePage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const canManage = hasAnyRole("super_admin", "college_admin", "hod");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const setup = useQuery({
    queryKey: ["tt-setup", collegeId],
    queryFn: () => fetchTimetableSetup(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const periods = useQuery({
    queryKey: ["periods", collegeId],
    queryFn: () => fetchPeriods(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const versions = useQuery({
    queryKey: ["tt-versions", collegeId],
    queryFn: () => fetchTimetableVersions(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const entries = useQuery({
    queryKey: ["tt-entries", collegeId],
    queryFn: () => fetchTimetableEntries(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Dynamic Timetable Engine</h1>
            <p className="text-sm text-[var(--text-secondary)]">
              HOD-scoped period timings, versioned timetables, and double-booking conflict checks.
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
        ) : !setup.data ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              {setup.isError ? "Unable to load timetable setup options." : "Loading timetable..."}
            </CardContent>
          </Card>
        ) : (
          <TimetableManager
            token={accessToken}
            collegeId={collegeId}
            setup={setup.data}
            periods={periods.data ?? []}
            versions={versions.data ?? []}
            entries={entries.data ?? []}
            canManage={canManage}
          />
        )}
      </div>
    </AppShell>
  );
}
