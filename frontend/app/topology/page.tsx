"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { TopologyGraph } from "@/components/network/topology-graph";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges, fetchNetworkTopology } from "@/services/api";

export default function TopologyPage() {
  const { accessToken, user, isLoading } = useAuth();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");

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
              Interactive Campus Network Topology
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Click any node to inspect IP, vendor, status, and latest probe latency.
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
            <CardContent className="space-y-3 text-sm">
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : topology.data ? (
          <TopologyGraph devices={topology.data.devices} links={topology.data.links} />
        ) : (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              No topology data available yet. Configure devices under Network Management.
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
