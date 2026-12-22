"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Lock, Play, Radio, Square } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  discoverCameraOnvif,
  fetchProxiedPreviewFrame,
  startStreamSession,
  stopStreamSession,
} from "@/services/api";
import type {
  CameraItem,
  OnvifCapabilityItem,
  PreviewFrameItem,
  StreamSessionItem,
} from "@/types/platform";

export function StreamProxyConsole({
  token,
  collegeId,
  cameras,
  sessions,
}: {
  token: string;
  collegeId: string;
  cameras: CameraItem[];
  sessions: StreamSessionItem[];
}) {
  const queryClient = useQueryClient();
  const [selectedCameraId, setSelectedCameraId] = useState("");
  const [capability, setCapability] = useState<OnvifCapabilityItem | null>(null);
  const [preview, setPreview] = useState<PreviewFrameItem | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const cameraId = selectedCameraId || cameras[0]?.id || "";

  const discoverMut = useMutation({
    mutationFn: () => discoverCameraOnvif(token, collegeId, cameraId),
    onSuccess: (res) => {
      setErrorMsg(null);
      setCapability(res);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Discovery failed"),
  });

  const startMut = useMutation({
    mutationFn: () => startStreamSession(token, collegeId, cameraId),
    onSuccess: async (sess) => {
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["stream-sessions", collegeId] });
      const frame = await fetchProxiedPreviewFrame(token, collegeId, sess.id);
      setPreview(frame);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed to start stream"),
  });

  const stopMut = useMutation({
    mutationFn: (sessionId: string) => stopStreamSession(token, collegeId, sessionId),
    onSuccess: (stopped) => {
      if (preview?.session_id === stopped.id) setPreview(null);
      queryClient.invalidateQueries({ queryKey: ["stream-sessions", collegeId] });
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed to stop stream"),
  });

  const frameMut = useMutation({
    mutationFn: (sessionId: string) => fetchProxiedPreviewFrame(token, collegeId, sessionId),
    onSuccess: (frame) => {
      setErrorMsg(null);
      setPreview(frame);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Frame fetch failed"),
  });

  return (
    <div className="space-y-4">
      {errorMsg && (
        <p className="rounded-md border border-rose-300 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
          {errorMsg}
        </p>
      )}

      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>ONVIF Capability Probe &amp; Backend Proxy Control</CardTitle>
          <Badge tone="success">
            <Lock className="mr-1 h-3 w-3" />
            Direct Browser-to-Camera Blocked
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={cameraId}
              onChange={(e) => setSelectedCameraId(e.target.value)}
              className="min-w-60 flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            >
              {cameras.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.camera_code} — {c.name} ({c.manufacturer})
                </option>
              ))}
            </select>
            <Button
              variant="outline"
              disabled={!cameraId || discoverMut.isPending}
              onClick={() => discoverMut.mutate()}
            >
              Discover ONVIF / RTSP
            </Button>
            <Button
              disabled={!cameraId || startMut.isPending}
              onClick={() => startMut.mutate()}
            >
              <Play className="h-3.5 w-3.5" />
              <span>Open Proxied Stream</span>
            </Button>
          </div>

          {capability && (
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 font-medium">
                <span>
                  {capability.camera_code} ({capability.manufacturer})
                </span>
                <Badge tone={capability.onvif_supported ? "success" : "warning"}>
                  {capability.onvif_supported
                    ? `ONVIF: ${capability.detected_profiles.join(", ")}`
                    : `RTSP Fallback (${capability.resolved_transport})`}
                </Badge>
              </div>
              <p className="mt-1 text-[var(--text-secondary)]">{capability.notes}</p>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Backend-Proxied Preview Frame</CardTitle>
            {preview && <Badge tone="success">Proxied by Backend</Badge>}
          </CardHeader>
          <CardContent>
            {preview ? (
              <div className="space-y-2">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={preview.frame_data_uri}
                  alt={`Proxied preview for ${preview.camera_code}`}
                  className="w-full rounded-md border border-[var(--border-subtle)]"
                />
                <div className="flex justify-between text-xs text-[var(--text-secondary)]">
                  <span>Session {preview.session_id.slice(0, 8)}</span>
                  <span>Captured: {new Date(preview.captured_at).toLocaleTimeString()}</span>
                </div>
              </div>
            ) : (
              <p className="py-10 text-center text-sm text-[var(--text-secondary)]">
                Open a controlled stream session or click &quot;Preview&quot; on an active session.
              </p>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Stream Sessions ({sessions.length})</CardTitle>
          </CardHeader>
          <CardContent className="divide-y divide-[var(--border-subtle)] text-xs">
            {sessions.map((s) => (
              <div key={s.id} className="flex items-center justify-between gap-2 py-2.5">
                <div>
                  <div className="flex items-center gap-1.5 font-medium">
                    <Radio className="h-3.5 w-3.5 text-sky-600" />
                    <span>{s.camera_code}</span>
                    <Badge tone={s.is_active ? "success" : "neutral"}>
                      {s.is_active ? "ACTIVE" : "CLOSED"}
                    </Badge>
                  </div>
                  <div className="text-[var(--text-secondary)]">
                    Consumer: {s.consumer_type} · {s.manufacturer}
                  </div>
                </div>
                {s.is_active && (
                  <div className="flex gap-1.5">
                    <Button
                      variant="outline"
                      className="px-2 py-1 text-xs"
                      onClick={() => frameMut.mutate(s.id)}
                    >
                      Preview
                    </Button>
                    <Button
                      variant="outline"
                      className="px-2 py-1 text-xs"
                      onClick={() => stopMut.mutate(s.id)}
                    >
                      <Square className="h-3 w-3" />
                    </Button>
                  </div>
                )}
              </div>
            ))}
            {sessions.length === 0 && (
              <p className="py-4 text-[var(--text-secondary)]">No stream sessions opened yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
