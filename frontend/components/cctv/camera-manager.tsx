"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Camera, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { registerCamera, triggerCameraHealthCheck } from "@/services/api";
import { cameraRegisterSchema } from "@/services/validators";
import type {
  CameraItem,
  CameraManufacturer,
  ClassroomOption,
  DepartmentOption,
  NvrDvrItem,
  StreamProtocol,
} from "@/types/platform";

export function CameraManager({
  token,
  collegeId,
  cameras,
  departments,
  classrooms,
  nvrs,
  canEdit,
}: {
  token: string;
  collegeId: string;
  cameras: CameraItem[];
  departments: DepartmentOption[];
  classrooms: ClassroomOption[];
  nvrs: NvrDvrItem[];
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [departmentId, setDepartmentId] = useState("");
  const [classroomId, setClassroomId] = useState("");
  const [nvrId, setNvrId] = useState("");
  const [nvrChannel, setNvrChannel] = useState(1);
  const [cameraCode, setCameraCode] = useState("");
  const [name, setName] = useState("");
  const [manufacturer, setManufacturer] = useState<CameraManufacturer>("hikvision");
  const [protocol, setProtocol] = useState<StreamProtocol>("rtsp");
  const [supportsOnvif, setSupportsOnvif] = useState(true);
  const [onvifProfile, setOnvifProfile] = useState("Profile S");
  const [streamHost, setStreamHost] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const resolvedDeptId = departmentId || departments[0]?.id || "";
  const filteredRooms = classrooms.filter((r) => !resolvedDeptId || r.department_id === resolvedDeptId);
  const resolvedRoomId = classroomId || filteredRooms[0]?.id || classrooms[0]?.id || "";

  const refresh = () => {
    setErrorMsg(null);
    queryClient.invalidateQueries({ queryKey: ["cameras", collegeId] });
  };

  const addCamera = useMutation({
    mutationFn: () => {
      const parsed = cameraRegisterSchema.safeParse({
        department_id: resolvedDeptId,
        classroom_id: resolvedRoomId,
        camera_code: cameraCode,
        name,
        manufacturer,
        protocol,
        sample_interval_sec: 8,
      });
      if (!parsed.success) {
        throw new Error(parsed.error.issues[0]?.message ?? "Invalid camera input");
      }
      return registerCamera(token, collegeId, {
        ...parsed.data,
        nvr_dvr_id: nvrId || null,
        nvr_channel_number: nvrId ? Number(nvrChannel) : null,
        supports_onvif: supportsOnvif,
        onvif_profile: supportsOnvif ? onvifProfile : undefined,
        stream_host: streamHost || undefined,
        username: username || undefined,
        password: password || undefined,
      });
    },
    onSuccess: () => {
      setCameraCode("");
      setName("");
      setStreamHost("");
      setUsername("");
      setPassword("");
      refresh();
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const healthCheck = useMutation({
    mutationFn: () => triggerCameraHealthCheck(token, collegeId, {}),
    onSuccess: refresh,
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Health check failed"),
  });

  const roomMap = new Map(classrooms.map((r) => [r.id, `${r.building} / ${r.room_number}`]));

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
            <CardTitle>Register Classroom CCTV Camera</CardTitle>
            <Badge tone="neutral">No Direct Browser Connections</Badge>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                addCamera.mutate();
              }}
              className="grid gap-3 sm:grid-cols-3"
            >
              <select
                value={resolvedDeptId}
                onChange={(e) => {
                  setDepartmentId(e.target.value);
                  setClassroomId("");
                }}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </select>
              <select
                value={resolvedRoomId}
                onChange={(e) => setClassroomId(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                {filteredRooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.building} / {r.room_number}
                  </option>
                ))}
              </select>
              <input
                required
                placeholder="Camera Code (CAM-A101)"
                value={cameraCode}
                onChange={(e) => setCameraCode(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                required
                placeholder="Camera Name"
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
                <option value="generic_onvif">Generic ONVIF</option>
                <option value="analog_dvr">Analog DVR Channel</option>
                <option value="simulated">Simulated Camera</option>
              </select>
              <select
                value={protocol}
                onChange={(e) => setProtocol(e.target.value as StreamProtocol)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                <option value="rtsp">RTSP</option>
                <option value="onvif_rtsp">ONVIF + RTSP</option>
                <option value="http_snapshot">HTTP Snapshot</option>
                <option value="simulated">Simulated</option>
              </select>
              <select
                value={nvrId}
                onChange={(e) => setNvrId(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                <option value="">Direct IP Camera (No NVR)</option>
                {nvrs.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.code} ({n.manufacturer})
                  </option>
                ))}
              </select>
              {nvrId && (
                <input
                  type="number"
                  min={1}
                  max={128}
                  value={nvrChannel}
                  onChange={(e) => setNvrChannel(Number(e.target.value))}
                  placeholder="NVR Channel #"
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
                />
              )}
              <input
                placeholder="Internal Camera Host (Encrypted)"
                value={streamHost}
                onChange={(e) => setStreamHost(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                placeholder="Username (Encrypted)"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                type="password"
                placeholder="Password (Encrypted)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <div className="flex items-center gap-2 text-xs">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={supportsOnvif}
                    onChange={(e) => setSupportsOnvif(e.target.checked)}
                  />
                  ONVIF
                </label>
                {supportsOnvif && (
                  <select
                    value={onvifProfile}
                    onChange={(e) => setOnvifProfile(e.target.value)}
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
                  >
                    <option value="Profile S">Profile S</option>
                    <option value="Profile T">Profile T</option>
                  </select>
                )}
              </div>
              <Button
                type="submit"
                disabled={addCamera.isPending || !resolvedDeptId || !resolvedRoomId}
              >
                Register Camera
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Mapped Classroom Cameras ({cameras.length})</CardTitle>
          {canEdit && cameras.length > 0 && (
            <Button
              variant="outline"
              onClick={() => healthCheck.mutate()}
              disabled={healthCheck.isPending}
              className="px-3 py-1.5 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Run Health Check</span>
            </Button>
          )}
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] text-sm">
          {cameras.map((cam) => (
            <div key={cam.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="flex items-center gap-2.5">
                <Camera className="h-4 w-4 text-sky-600" />
                <div>
                  <div className="font-medium">
                    <span className="font-mono text-xs">{cam.camera_code}</span> — {cam.name}
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    Room: {roomMap.get(cam.classroom_id) ?? cam.classroom_id} · {cam.manufacturer} (
                    {cam.protocol})
                    {cam.nvr_channel_number ? ` · NVR Ch ${cam.nvr_channel_number}` : ""} ·{" "}
                    {cam.has_stream_credentials ? "Credentials Encrypted" : "No Secrets"}
                  </div>
                </div>
              </div>
              <Badge
                tone={
                  cam.status === "ONLINE"
                    ? "success"
                    : cam.status === "OFFLINE"
                      ? "danger"
                      : "neutral"
                }
              >
                {cam.status}
              </Badge>
            </div>
          ))}
          {cameras.length === 0 && (
            <p className="py-2 text-xs text-[var(--text-secondary)]">
              No classroom cameras registered yet.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
