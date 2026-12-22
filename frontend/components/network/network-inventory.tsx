"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  createNetworkDevice,
  createNetworkLink,
  createNetworkSite,
  createNetworkVlan,
  triggerNetworkProbe,
} from "@/services/api";
import { networkDeviceSchema, networkLinkSchema } from "@/services/validators";
import type { NetworkDeviceType, NetworkTopologyGraph } from "@/types/platform";

export function NetworkInventory({
  token,
  collegeId,
  topology,
  canEdit,
}: {
  token: string;
  collegeId: string;
  topology: NetworkTopologyGraph;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [siteCode, setSiteCode] = useState("");
  const [siteName, setSiteName] = useState("");
  const [vlanTag, setVlanTag] = useState(120);
  const [vlanName, setVlanName] = useState("");
  const [subnetCidr, setSubnetCidr] = useState("10.120.0.0/24");

  const [hostname, setHostname] = useState("");
  const [deviceType, setDeviceType] = useState<NetworkDeviceType>("access_switch");
  const [vendor, setVendor] = useState("");
  const [managementIp, setManagementIp] = useState("");
  const [siteId, setSiteId] = useState("");
  const [vlanId, setVlanId] = useState("");

  const [srcDevId, setSrcDevId] = useState("");
  const [dstDevId, setDstDevId] = useState("");
  const [bandwidth, setBandwidth] = useState(1000);

  const refresh = () => {
    setErrorMsg(null);
    queryClient.invalidateQueries({ queryKey: ["network-topology", collegeId] });
  };

  const addSite = useMutation({
    mutationFn: () => createNetworkSite(token, collegeId, { code: siteCode, name: siteName }),
    onSuccess: () => {
      setSiteCode("");
      setSiteName("");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const addVlan = useMutation({
    mutationFn: () =>
      createNetworkVlan(token, collegeId, {
        site_id: siteId || topology.sites[0]?.id || null,
        vlan_tag: Number(vlanTag),
        name: vlanName,
        subnet_cidr: subnetCidr,
        purpose: "cctv",
      }),
    onSuccess: () => {
      setVlanName("");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const addDevice = useMutation({
    mutationFn: () => {
      const parsed = networkDeviceSchema.safeParse({
        hostname,
        device_type: deviceType,
        vendor: vendor || undefined,
        management_ip: managementIp || undefined,
      });
      if (!parsed.success) throw new Error(parsed.error.issues[0]?.message ?? "Invalid device");
      return createNetworkDevice(token, collegeId, {
        ...parsed.data,
        site_id: siteId || topology.sites[0]?.id || null,
        vlan_id: vlanId || topology.vlans[0]?.id || null,
      });
    },
    onSuccess: () => {
      setHostname("");
      setVendor("");
      setManagementIp("");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const addLink = useMutation({
    mutationFn: () => {
      const parsed = networkLinkSchema.safeParse({
        source_device_id: srcDevId || topology.devices[0]?.id || "",
        target_device_id: dstDevId || topology.devices[1]?.id || "",
        bandwidth_mbps: Number(bandwidth),
      });
      if (!parsed.success) throw new Error(parsed.error.issues[0]?.message ?? "Invalid link");
      return createNetworkLink(token, collegeId, parsed.data);
    },
    onSuccess: () => refresh(),
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const runProbe = useMutation({
    mutationFn: () => triggerNetworkProbe(token, collegeId, {}),
    onSuccess: () => refresh(),
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Probe failed"),
  });

  return (
    <div className="space-y-4">
      {errorMsg && (
        <p className="rounded-md border border-rose-300 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
          {errorMsg}
        </p>
      )}

      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Total Devices</div>
            <div className="text-2xl font-semibold">{topology.summary.total_devices}</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Online / Offline</div>
            <div className="text-2xl font-semibold">
              {topology.summary.online_count} / {topology.summary.offline_count}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-xs text-[var(--text-secondary)]">Avg Latency</div>
            <div className="text-2xl font-semibold">
              {topology.summary.avg_latency_ms !== null
                ? `${topology.summary.avg_latency_ms} ms`
                : "—"}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex h-full items-center justify-between">
            <div>
              <div className="text-xs text-[var(--text-secondary)]">AI Independence</div>
              <Badge tone="success">
                {topology.summary.ai_independent ? "Decoupled" : "Coupled"}
              </Badge>
            </div>
            {canEdit && (
              <Button
                variant="outline"
                disabled={runProbe.isPending}
                onClick={() => runProbe.mutate()}
                className="px-2.5 py-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Probe All</span>
              </Button>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Campus Sites &amp; VLANs</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {canEdit && (
              <>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addSite.mutate();
                  }}
                  className="flex gap-2"
                >
                  <input
                    required
                    placeholder="Site Code (BLK-A)"
                    value={siteCode}
                    onChange={(e) => setSiteCode(e.target.value)}
                    className="w-32 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <input
                    required
                    placeholder="Site Name"
                    value={siteName}
                    onChange={(e) => setSiteName(e.target.value)}
                    className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <Button type="submit">Add Site</Button>
                </form>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addVlan.mutate();
                  }}
                  className="grid gap-2 sm:grid-cols-3"
                >
                  <input
                    type="number"
                    min={1}
                    max={4094}
                    value={vlanTag}
                    onChange={(e) => setVlanTag(Number(e.target.value))}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <input
                    required
                    placeholder="VLAN Name"
                    value={vlanName}
                    onChange={(e) => setVlanName(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <input
                    required
                    placeholder="10.120.0.0/24"
                    value={subnetCidr}
                    onChange={(e) => setSubnetCidr(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <Button type="submit" className="sm:col-span-3">
                    Add VLAN
                  </Button>
                </form>
              </>
            )}

            <div className="space-y-1.5 text-xs">
              {topology.vlans.map((v) => (
                <div
                  key={v.id}
                  className="flex items-center justify-between rounded border border-[var(--border-subtle)] px-3 py-1.5"
                >
                  <span>
                    VLAN {v.vlan_tag} — {v.name}
                  </span>
                  <span className="font-mono text-[var(--text-secondary)]">{v.subnet_cidr}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Network Devices &amp; Links</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {canEdit && (
              <>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addDevice.mutate();
                  }}
                  className="grid gap-2 sm:grid-cols-2"
                >
                  <input
                    required
                    placeholder="Hostname (sw-core-01)"
                    value={hostname}
                    onChange={(e) => setHostname(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <select
                    value={deviceType}
                    onChange={(e) => setDeviceType(e.target.value as NetworkDeviceType)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  >
                    <option value="core_switch">Core Switch</option>
                    <option value="access_switch">Access Switch</option>
                    <option value="router">Router</option>
                    <option value="nvr_dvr">NVR / DVR</option>
                    <option value="app_server">App Server</option>
                    <option value="ai_worker">AI Worker</option>
                    <option value="camera">Camera</option>
                  </select>
                  <input
                    placeholder="Vendor (Cisco / Hikvision)"
                    value={vendor}
                    onChange={(e) => setVendor(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <input
                    placeholder="Management IP"
                    value={managementIp}
                    onChange={(e) => setManagementIp(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  />
                  <select
                    value={siteId}
                    onChange={(e) => setSiteId(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  >
                    <option value="">Default Site</option>
                    {topology.sites.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.code}
                      </option>
                    ))}
                  </select>
                  <select
                    value={vlanId}
                    onChange={(e) => setVlanId(e.target.value)}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                  >
                    <option value="">Default VLAN</option>
                    {topology.vlans.map((v) => (
                      <option key={v.id} value={v.id}>
                        VLAN {v.vlan_tag}
                      </option>
                    ))}
                  </select>
                  <Button type="submit" className="sm:col-span-2">
                    Register Device
                  </Button>
                </form>

                {topology.devices.length >= 2 && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      addLink.mutate();
                    }}
                    className="grid gap-2 sm:grid-cols-3"
                  >
                    <select
                      value={srcDevId || topology.devices[0]?.id}
                      onChange={(e) => setSrcDevId(e.target.value)}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                    >
                      {topology.devices.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.hostname}
                        </option>
                      ))}
                    </select>
                    <select
                      value={dstDevId || topology.devices[1]?.id}
                      onChange={(e) => setDstDevId(e.target.value)}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                    >
                      {topology.devices.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.hostname}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={10}
                      value={bandwidth}
                      onChange={(e) => setBandwidth(Number(e.target.value))}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                    />
                    <Button type="submit" variant="outline" className="sm:col-span-3 text-xs">
                      Connect Topology Link
                    </Button>
                  </form>
                )}
              </>
            )}

            <div className="divide-y divide-[var(--border-subtle)] text-xs">
              {topology.devices.map((d) => (
                <div key={d.id} className="flex items-center justify-between py-2">
                  <div>
                    <span className="font-mono font-medium">{d.hostname}</span>{" "}
                    <span className="text-[var(--text-secondary)]">
                      ({d.device_type}) {d.management_ip ?? ""}
                    </span>
                  </div>
                  <Badge tone={d.status === "ONLINE" ? "success" : "warning"}>{d.status}</Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
