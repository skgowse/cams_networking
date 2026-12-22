"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { NetworkInventory } from "@/components/network/network-inventory";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges, fetchNetworkTopology } from "@/services/api";

export default function NetworkPage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const canEdit = hasAnyRole("super_admin", "college_admin", "network_engineer");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = selectedCollegeId || user?.college_id || colleges.data?.[0]?.id || "";

  const topology = useQuery({
    queryKey: ["network-topology", collegeId],
    queryFn: () => fetchNetworkTopology(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Network Management &amp; Health Probes
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Independent of AI processing. Monitor campus switches, VLANs, NVRs, and servers.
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
                  {c.code} — {c.name}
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
            <CardContent className="space-y-3 text-sm">
              <p className="text-[var(--text-secondary)]">
                Sign in to inspect or manage campus network infrastructure.
              </p>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : !collegeId ? (
          <Card>
            <CardContent className="space-y-3 text-sm text-[var(--text-secondary)]">
              <p>Onboard a college first to configure network sites, VLANs, and switches.</p>
              <Link href="/colleges">
                <Button variant="outline">Open College Onboarding</Button>
              </Link>
            </CardContent>
          </Card>
        ) : topology.data ? (
          <NetworkInventory
            token={accessToken}
            collegeId={collegeId}
            topology={topology.data}
            canEdit={canEdit}
          />
        ) : (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              {topology.isError ? "Unable to load network inventory for your role." : "Loading topology..."}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
