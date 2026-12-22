"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { CameraManager } from "@/components/cctv/camera-manager";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  fetchCameras,
  fetchCollegeClassrooms,
  fetchCollegeDepartments,
  fetchColleges,
  fetchNvrDvrs,
} from "@/services/api";

export default function CamerasPage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const canEdit = hasAnyRole("super_admin", "college_admin", "network_engineer");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const departments = useQuery({
    queryKey: ["college-depts", collegeId],
    queryFn: () => fetchCollegeDepartments(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const classrooms = useQuery({
    queryKey: ["college-rooms", collegeId],
    queryFn: () => fetchCollegeClassrooms(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const nvrs = useQuery({
    queryKey: ["nvr-dvrs", collegeId],
    queryFn: () => fetchNvrDvrs(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });
  const cameras = useQuery({
    queryKey: ["cameras", collegeId],
    queryFn: () => fetchCameras(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Classroom Camera Management</h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Map multi-vendor IP and analog NVR cameras to classrooms without exposing stream URLs.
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
              Onboard a college and classrooms before registering cameras.
            </CardContent>
          </Card>
        ) : (
          <CameraManager
            token={accessToken}
            collegeId={collegeId}
            cameras={cameras.data ?? []}
            departments={departments.data ?? []}
            classrooms={classrooms.data ?? []}
            nvrs={nvrs.data ?? []}
            canEdit={canEdit}
          />
        )}
      </div>
    </AppShell>
  );
}
