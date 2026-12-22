"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { MonitoringDashboard } from "@/components/monitoring/monitoring-dashboard";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges, fetchMonitoringOverview } from "@/services/api";

export default function MonitoringPage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const canRefresh = hasAnyRole("super_admin", "college_admin", "network_engineer");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const overview = useQuery({
    queryKey: ["monitoring-overview", collegeId],
    queryFn: () => fetchMonitoringOverview(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
    refetchInterval: 30000,
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Operational Infrastructure &amp; CCTV Monitoring
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Live Recharts telemetry across switches, NVRs, cameras, and active streams.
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
              Onboard a college first to monitor infrastructure and camera health.
            </CardContent>
          </Card>
        ) : overview.data ? (
          <MonitoringDashboard
            token={accessToken}
            collegeId={collegeId}
            overview={overview.data}
            canRefresh={canRefresh}
          />
        ) : (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              {overview.isError
                ? "Your role does not have permission to view infrastructure monitoring."
                : "Loading monitoring overview..."}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
