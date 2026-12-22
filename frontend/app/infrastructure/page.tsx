"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Server } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges, fetchNetworkTopology } from "@/services/api";

export default function InfrastructurePage() {
  const { accessToken, user } = useAuth();
  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
  const collegeId = user?.college_id || colleges.data?.[0]?.id || "";
  const topology = useQuery({
    queryKey: ["network-topology", collegeId],
    queryFn: () => fetchNetworkTopology(accessToken ?? "", collegeId),
    enabled: Boolean(accessToken && collegeId),
  });

  const serversAndNvrs = (topology.data?.devices ?? []).filter((d) =>
    ["app_server", "ai_worker", "nvr_dvr", "core_switch"].includes(d.device_type)
  );

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Campus Infrastructure &amp; Compute Nodes
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Sites, core switching, application servers, AI worker hosts, and NVR/DVR appliances.
            </p>
          </div>
          <Link href="/network">
            <Button variant="outline">Manage Devices</Button>
          </Link>
        </div>

        {!accessToken ? (
          <Card>
            <CardContent className="space-y-3 text-sm">
              <p className="text-[var(--text-secondary)]">Sign in to inspect campus infrastructure.</p>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {serversAndNvrs.map((node) => (
              <Card key={node.id}>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle className="flex items-center gap-2">
                    <Server className="h-4 w-4 text-sky-600" />
                    <span>{node.hostname}</span>
                  </CardTitle>
                  <Badge tone={node.status === "ONLINE" ? "success" : "warning"}>
                    {node.status}
                  </Badge>
                </CardHeader>
                <CardContent className="space-y-1 text-xs text-[var(--text-secondary)]">
                  <div>Role: {node.device_type}</div>
                  <div>Vendor: {node.vendor ?? "Unspecified"}</div>
                  <div>IP: {node.management_ip ?? "Unassigned"}</div>
                  <div>
                    Latency:{" "}
                    {node.latest_latency_ms !== null ? `${node.latest_latency_ms} ms` : "Not probed"}
                  </div>
                </CardContent>
              </Card>
            ))}
            {serversAndNvrs.length === 0 && (
              <Card className="md:col-span-2">
                <CardContent className="text-sm text-[var(--text-secondary)]">
                  No core switches, servers, or NVR devices registered yet. Add them in Network
                  Management.
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
