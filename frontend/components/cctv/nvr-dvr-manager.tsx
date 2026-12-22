"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { HardDrive, Lock } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { registerNvrDvr } from "@/services/api";
import { nvrRegisterSchema } from "@/services/validators";
import type { CameraManufacturer, NvrDvrItem } from "@/types/platform";

export function NvrDvrManager({
  token,
  collegeId,
  nvrs,
  canEdit,
}: {
  token: string;
  collegeId: string;
  nvrs: NvrDvrItem[];
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [manufacturer, setManufacturer] = useState<CameraManufacturer>("hikvision");
  const [channelCount, setChannelCount] = useState(16);
  const [host, setHost] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const addNvr = useMutation({
    mutationFn: () => {
      const parsed = nvrRegisterSchema.safeParse({
        code,
        name,
        manufacturer,
        channel_count: Number(channelCount),
      });
      if (!parsed.success) throw new Error(parsed.error.issues[0]?.message ?? "Invalid NVR input");
      return registerNvrDvr(token, collegeId, {
        ...parsed.data,
        host: host || undefined,
        username: username || undefined,
        password: password || undefined,
      });
    },
    onSuccess: () => {
      setCode("");
      setName("");
      setHost("");
      setUsername("");
      setPassword("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["nvr-dvrs", collegeId] });
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  return (
    <div className="space-y-4">
      {errorMsg && (
        <p className="rounded-md border border-rose-300 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
          {errorMsg}
        </p>
      )}

      {canEdit && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Register Multi-Vendor NVR / DVR</CardTitle>
            <Badge tone="success">
              <Lock className="mr-1 h-3 w-3" />
              Credentials Encrypted Server-Side
            </Badge>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                addNvr.mutate();
              }}
              className="grid gap-3 sm:grid-cols-3"
            >
              <input
                required
                placeholder="Recorder Code (NVR-BLK-A)"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                required
                placeholder="Recorder Name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <select
                value={manufacturer}
                onChange={(e) => setManufacturer(e.target.value as CameraManufacturer)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                <option value="hikvision">Hikvision</option>
                <option value="dahua">Dahua</option>
                <option value="uniview">Uniview</option>
                <option value="analog_dvr">Analog DVR</option>
                <option value="generic_onvif">Generic ONVIF NVR</option>
                <option value="simulated">Simulated NVR</option>
              </select>
              <input
                type="number"
                min={1}
                max={128}
                placeholder="Channels"
                value={channelCount}
                onChange={(e) => setChannelCount(Number(e.target.value))}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                placeholder="Internal Host/IP (Optional)"
                value={host}
                onChange={(e) => setHost(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                placeholder="Service Username (Optional)"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                type="password"
                placeholder="Password (Encrypted at Rest)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm sm:col-span-2"
              />
              <Button type="submit" disabled={addNvr.isPending}>
                {addNvr.isPending ? "Saving..." : "Register NVR/DVR"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Configured NVR / DVR Recorders ({nvrs.length})</CardTitle>
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] text-sm">
          {nvrs.map((nvr) => (
            <div key={nvr.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="flex items-center gap-2.5">
                <HardDrive className="h-4 w-4 text-sky-600" />
                <div>
                  <div className="font-medium">
                    <span className="font-mono text-xs">{nvr.code}</span> — {nvr.name}
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    Vendor: {nvr.manufacturer} · Channels: {nvr.channel_count} · Credentials:{" "}
                    {nvr.has_credentials_configured ? "Encrypted" : "Not Set"}
                  </div>
                </div>
              </div>
              <Badge tone={nvr.status === "ONLINE" ? "success" : "neutral"}>{nvr.status}</Badge>
            </div>
          ))}
          {nvrs.length === 0 && (
            <p className="py-2 text-xs text-[var(--text-secondary)]">
              No NVR/DVR recorders registered for this college yet.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
