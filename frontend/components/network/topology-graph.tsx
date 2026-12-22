"use client";

import { useState } from "react";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import type { NetworkDeviceItem, NetworkLinkItem } from "@/types/platform";

const TIER_MAP: Record<string, number> = {
  router: 0,
  core_switch: 0,
  access_switch: 1,
  app_server: 2,
  ai_worker: 2,
  nvr_dvr: 2,
  camera: 3,
};

const TIER_LABELS = [
  "Core / Routers",
  "Distribution & Access Switches",
  "Servers, AI Workers & NVRs",
  "Edge Cameras",
];

function statusStroke(status: string): string {
  if (status === "ONLINE") return "#10b981";
  if (status === "OFFLINE") return "#f43f5e";
  if (status === "DEGRADED") return "#f59e0b";
  return "#94a3b8";
}

export function TopologyGraph({
  devices,
  links,
}: {
  devices: NetworkDeviceItem[];
  links: NetworkLinkItem[];
}) {
  const [selectedDevice, setSelectedDevice] = useState<NetworkDeviceItem | null>(null);

  const buckets: NetworkDeviceItem[][] = [[], [], [], []];
  for (const dev of devices) {
    const tier = TIER_MAP[dev.device_type] ?? 2;
    buckets[tier].push(dev);
  }

  const width = 920;
  const height = 460;
  const coords = new Map<string, { x: number; y: number }>();
  buckets.forEach((tierDevices, tierIdx) => {
    const y = 70 + tierIdx * 110;
    const count = tierDevices.length;
    tierDevices.forEach((dev, idx) => {
      const x = ((idx + 1) / (count + 1)) * width;
      coords.set(dev.id, { x, y });
    });
  });

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Campus Network Topology Graph</CardTitle>
          <span className="text-xs text-[var(--text-secondary)]">
            {devices.length} nodes · {links.length} links
          </span>
        </CardHeader>
        <CardContent>
          {devices.length === 0 ? (
            <p className="text-sm text-[var(--text-secondary)]">
              Add switches, NVRs, servers, or cameras to visualize the campus topology.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <svg
                viewBox={`0 0 ${width} ${height}`}
                className="w-full min-w-[680px] rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
              >
                {TIER_LABELS.map((label, idx) => (
                  <text
                    key={label}
                    x={16}
                    y={32 + idx * 110}
                    fontSize={11}
                    fill="currentColor"
                    opacity={0.5}
                  >
                    {label}
                  </text>
                ))}

                {links.map((lnk) => {
                  const p1 = coords.get(lnk.source_device_id);
                  const p2 = coords.get(lnk.target_device_id);
                  if (!p1 || !p2) return null;
                  return (
                    <g key={lnk.id}>
                      <line
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke={statusStroke(lnk.status)}
                        strokeWidth={2}
                        strokeDasharray={lnk.status === "DEGRADED" ? "5 4" : undefined}
                      />
                    </g>
                  );
                })}

                {devices.map((dev) => {
                  const pos = coords.get(dev.id);
                  if (!pos) return null;
                  const active = selectedDevice?.id === dev.id;
                  return (
                    <g
                      key={dev.id}
                      onClick={() => setSelectedDevice(dev)}
                      className="cursor-pointer"
                    >
                      <rect
                        x={pos.x - 68}
                        y={pos.y - 22}
                        width={136}
                        height={44}
                        rx={8}
                        fill="var(--bg-surface)"
                        stroke={active ? "#0284c7" : statusStroke(dev.status)}
                        strokeWidth={active ? 2.5 : 1.75}
                      />
                      <text
                        x={pos.x}
                        y={pos.y - 2}
                        textAnchor="middle"
                        fontSize={11}
                        fontWeight={600}
                        fill="currentColor"
                      >
                        {dev.hostname}
                      </text>
                      <text
                        x={pos.x}
                        y={pos.y + 13}
                        textAnchor="middle"
                        fontSize={10}
                        fill="currentColor"
                        opacity={0.65}
                      >
                        {dev.device_type} ·{" "}
                        {dev.latest_latency_ms !== null ? `${dev.latest_latency_ms}ms` : dev.status}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          )}
        </CardContent>
      </Card>

      {selectedDevice && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Selected Node: {selectedDevice.hostname}</CardTitle>
            <Badge tone={selectedDevice.status === "ONLINE" ? "success" : "warning"}>
              {selectedDevice.status}
            </Badge>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm sm:grid-cols-4">
            <div>
              <span className="text-xs text-[var(--text-secondary)]">Type</span>
              <div className="font-medium">{selectedDevice.device_type}</div>
            </div>
            <div>
              <span className="text-xs text-[var(--text-secondary)]">Vendor</span>
              <div className="font-medium">{selectedDevice.vendor ?? "—"}</div>
            </div>
            <div>
              <span className="text-xs text-[var(--text-secondary)]">Management IP</span>
              <div className="font-mono text-xs">{selectedDevice.management_ip ?? "—"}</div>
            </div>
            <div>
              <span className="text-xs text-[var(--text-secondary)]">Latency</span>
              <div className="font-mono text-xs">
                {selectedDevice.latest_latency_ms !== null
                  ? `${selectedDevice.latest_latency_ms} ms`
                  : "No probe yet"}
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
