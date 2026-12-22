"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { StreamProxyConsole } from "@/components/streams/stream-proxy-console";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchCameras, fetchColleges, fetchStreamSessions } from "@/services/api";

export default function StreamsPage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const canStream = hasAnyRole("super_admin", "college_admin", "network_engineer");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const cameras = useQuery({
    queryKey: ["cameras", collegeId],
    queryFn: () => fetchCameras(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId && canStream),
  });

  const sessions = useQuery({
    queryKey: ["stream-sessions", collegeId],
    queryFn: () => fetchStreamSessions(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId && canStream),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              RTSP, ONVIF &amp; Backend Video Streaming
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Controlled server-side camera stream sessions and ONVIF capability discovery.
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
        ) : !canStream ? (
          <Card>
            <CardHeader>
              <CardTitle>Restricted Stream Access</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              Camera stream proxy controls are restricted to Super Admin, College Admin, and
              Network Engineer roles.
            </CardContent>
          </Card>
        ) : !collegeId ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              Onboard a college and register cameras first.
            </CardContent>
          </Card>
        ) : (
          <StreamProxyConsole
            token={accessToken}
            collegeId={collegeId}
            cameras={cameras.data ?? []}
            sessions={sessions.data ?? []}
          />
        )}
      </div>
    </AppShell>
  );
}
