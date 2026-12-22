"use client";

import { useQuery } from "@tanstack/react-query";
import { Lock, Network, Server, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { fetchArchitectureStatus, fetchReadiness } from "@/services/api";

export default function HomePage() {
  const readiness = useQuery({ queryKey: ["health-ready"], queryFn: fetchReadiness });
  const arch = useQuery({ queryKey: ["arch-status"], queryFn: fetchArchitectureStatus });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Phase 1: Platform Architecture &amp; Core Services
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Live status reported directly by the FastAPI backend.
            </p>
          </div>
          {readiness.isSuccess ? (
            <Badge tone="success">Backend Ready ({readiness.data.database})</Badge>
          ) : readiness.isError ? (
            <Badge tone="danger">Backend Unreachable</Badge>
          ) : (
            <Badge tone="neutral">Checking Backend...</Badge>
          )}
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Camera Isolation</CardTitle>
              <Lock className="h-4 w-4 text-emerald-600" />
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Frontend Direct CCTV</span>
                <Badge tone="success">
                  {arch.data?.architectural_invariants.frontend_direct_camera_access === false
                    ? "Disabled (Backend Proxy)"
                    : "—"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">CCTV Adapter Mode</span>
                <Badge tone="warning">{arch.data?.adapters.cctv_adapter_mode ?? "—"}</Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Independent Networking</CardTitle>
              <Network className="h-4 w-4 text-sky-600" />
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Decoupled from AI</span>
                <Badge tone="success">
                  {arch.data?.architectural_invariants.networking_decoupled_from_ai
                    ? "Enforced"
                    : "—"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Network Probe Mode</span>
                <Badge tone="neutral">{arch.data?.adapters.network_monitor_mode ?? "—"}</Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>eCAP Governance</CardTitle>
              <ShieldAlert className="h-4 w-4 text-amber-600" />
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">AI Direct Submit</span>
                <Badge tone="success">
                  {arch.data?.architectural_invariants.ai_can_submit_to_ecap === false
                    ? "Blocked"
                    : "—"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">eCAP Adapter Mode</span>
                <Badge tone="warning">{arch.data?.adapters.ecap_adapter_mode ?? "—"}</Badge>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Supported Vendor-Agnostic CCTV Integrations</CardTitle>
            <Server className="h-4 w-4 text-[var(--text-secondary)]" />
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-3">
            {(arch.data?.supported_cctv_vendors ?? []).map((vendor) => (
              <div
                key={vendor.manufacturer}
                className="rounded-md border border-[var(--border-subtle)] p-3 text-sm"
              >
                <div className="font-medium">{vendor.display_name}</div>
                <div className="mt-1 text-xs text-[var(--text-secondary)]">
                  ONVIF: {vendor.supports_onvif_profiles.join(", ") || "N/A"} · RTSP Port:{" "}
                  {vendor.default_rtsp_port || "Simulated"}
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">{vendor.notes}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
