"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { triggerMonitoringSweep } from "@/services/api";
import type { MonitoringOverview } from "@/types/platform";

export function MonitoringDashboard({
  token,
  collegeId,
  overview,
  canRefresh,
}: {
  token: string;
  collegeId: string;
  overview: MonitoringOverview;
  canRefresh: boolean;
}) {
  const queryClient = useQueryClient();

  const sweepMut = useMutation({
    mutationFn: () => triggerMonitoringSweep(token, collegeId),
    onSuccess: (updated) => {
      queryClient.setQueryData(["monitoring-overview", collegeId], updated);
    },
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="success">
            {overview.ai_independent ? "Networking Decoupled from AI" : "Coupled"}
          </Badge>
          <Badge tone={overview.ai_subsystem_enabled ? "neutral" : "warning"}>
            AI Subsystem: {overview.ai_subsystem_enabled ? "Enabled" : "Offline / Disabled"}
          </Badge>
        </div>
        {canRefresh && (
          <Button
            variant="outline"
            disabled={sweepMut.isPending}
            onClick={() => sweepMut.mutate()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>{sweepMut.isPending ? "Running Sweep..." : "Run Network & CCTV Sweep"}</span>
          </Button>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Network Devices Online</div>
            <div className="mt-1 text-2xl font-semibold">
              {overview.network.online} / {overview.network.total_devices}
            </div>
            <div className="mt-1 text-xs text-[var(--text-secondary)]">
              Offline: {overview.network.offline} · Degraded: {overview.network.degraded}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Cameras Online</div>
            <div className="mt-1 text-2xl font-semibold">
              {overview.cctv.online_cameras} / {overview.cctv.total_cameras}
            </div>
            <div className="mt-1 text-xs text-[var(--text-secondary)]">
              Offline: {overview.cctv.offline_cameras} · NVRs: {overview.cctv.total_nvrs}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Active Proxied Streams</div>
            <div className="mt-1 text-2xl font-semibold">{overview.cctv.active_streams}</div>
            <div className="mt-1 text-xs text-[var(--text-secondary)]">
              Backend-mediated sessions
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Average Probe Latency</div>
            <div className="mt-1 text-2xl font-semibold">
              {overview.network.avg_latency_ms !== null
                ? `${overview.network.avg_latency_ms} ms`
                : "—"}
            </div>
            <div className="mt-1 text-xs text-[var(--text-secondary)]">
              Updated {new Date(overview.generated_at).toLocaleTimeString()}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Network Probe Latency (ms)</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            {overview.latency_series.length === 0 ? (
              <p className="pt-12 text-center text-sm text-[var(--text-secondary)]">
                Run a network sweep to capture live latency telemetry.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={overview.latency_series}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="hostname" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="latency_ms" stroke="#0284c7" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Cameras by Manufacturer</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            {overview.vendor_distribution.length === 0 ? (
              <p className="pt-12 text-center text-sm text-[var(--text-secondary)]">
                No cameras registered yet for this college.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={overview.vendor_distribution}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="manufacturer" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Live Infrastructure &amp; Camera Alerts ({overview.alerts.length})</CardTitle>
          {overview.alerts.length === 0 ? (
            <Badge tone="success">
              <CheckCircle2 className="mr-1 h-3 w-3" />
              All Monitored Systems Healthy
            </Badge>
          ) : (
            <Badge tone="warning">
              <AlertTriangle className="mr-1 h-3 w-3" />
              Attention Required
            </Badge>
          )}
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] text-sm">
          {overview.alerts.map((alert, idx) => (
            <div key={`${alert.code_or_host}-${idx}`} className="flex items-center justify-between py-2.5">
              <div>
                <div className="font-medium">{alert.message}</div>
                <div className="text-xs text-[var(--text-secondary)]">
                  Source: {alert.source_type} · Identifier: {alert.code_or_host}
                </div>
              </div>
              <Badge tone={alert.severity === "critical" ? "danger" : "warning"}>
                {alert.status}
              </Badge>
            </div>
          ))}
          {overview.alerts.length === 0 && (
            <p className="py-2 text-xs text-[var(--text-secondary)]">
              No offline or degraded devices detected.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
