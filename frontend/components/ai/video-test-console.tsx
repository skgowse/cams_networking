"use client";

import Link from "next/link";
import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Film, Upload, Video } from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  fetchCameras,
  fetchColleges,
  fetchTimetableEntries,
  uploadCctvTestVideo,
} from "@/services/api";
import type {
  CameraItem,
  CollegeItem,
  TimetableEntryItem,
  VideoTestResultRead,
} from "@/types/platform";

export function VideoTestConsole() {
  const { accessToken: token, user, isLoading } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [colleges, setColleges] = useState<CollegeItem[]>([]);
  const [collegeId, setCollegeId] = useState<string>("");
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [entries, setEntries] = useState<TimetableEntryItem[]>([]);

  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [sampleCount, setSampleCount] = useState<number>(5);
  const [tileGrid, setTileGrid] = useState<"1x1" | "2x2" | "3x2">("2x2");
  const [roiTopPct, setRoiTopPct] = useState<number>(28);
  const [minDetScore, setMinDetScore] = useState<number>(0.40);
  const [dryRun, setDryRun] = useState<boolean>(true);
  const [cameraId, setCameraId] = useState<string>("");
  const [timetableEntryId, setTimetableEntryId] = useState<string>("");
  const [sessionDate, setSessionDate] = useState<string>(
    new Date().toISOString().slice(0, 10)
  );

  const [progress, setProgress] = useState<number>(0);
  const [busy, setBusy] = useState<boolean>(false);
  const [result, setResult] = useState<VideoTestResultRead | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    fetchColleges(token)
      .then((list) => {
        setColleges(list);
        setCollegeId(user?.college_id || list[0]?.id || "");
      })
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load colleges"));
  }, [token, user?.college_id]);

  useEffect(() => {
    if (!token || !collegeId) return;
    Promise.all([fetchCameras(token, collegeId), fetchTimetableEntries(token, collegeId)])
      .then(([camList, ttList]) => {
        setCameras(camList);
        setEntries(ttList);
        setCameraId(camList[0]?.id || "");
        setTimetableEntryId(ttList[0]?.id || "");
      })
      .catch(() => {
        setCameras([]);
        setEntries([]);
      });
  }, [token, collegeId]);

  const handleFileSelect = (file: File | null) => {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (![".mp4", ".avi", ".mov", ".mkv", ".webm"].some((ext) => lower.endsWith(ext))) {
      setErrorMsg("Unsupported video format. Allowed: .mp4, .avi, .mov, .mkv, .webm");
      return;
    }
    setErrorMsg(null);
    setVideoFile(file);
  };

  const handleRunTest = async () => {
    if (!token || !collegeId || !videoFile) return;
    setBusy(true);
    setErrorMsg(null);
    setProgress(0);
    setResult(null);
    try {
      const res = await uploadCctvTestVideo(token, collegeId, {
        file: videoFile,
        sampleCount,
        dryRun,
        tileGrid,
        roiTopPct: roiTopPct / 100,
        minDetScore,
        cameraId: dryRun ? undefined : cameraId || undefined,
        timetableEntryId: dryRun ? undefined : timetableEntryId || undefined,
        sessionDate: dryRun ? undefined : sessionDate || undefined,
        onProgress: setProgress,
      });
      setResult(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Video test failed");
    } finally {
      setBusy(false);
    }
  };

  if (isLoading) return <div className="text-sm text-[var(--text-secondary)]">Loading...</div>;
  if (!token) {
    return (
      <Card>
        <CardContent className="space-y-3 p-6 text-sm">
          <p>Sign in to upload recorded CCTV sample videos for AI pipeline testing.</p>
          <Link href="/login">
            <Button variant="primary">Sign In</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Recorded CCTV Video Testing</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Upload authorised sample classroom videos (.mp4, .avi, .mov, .mkv, .webm) to test
            frame sampling, brightness/blur quality gates, face detection, and attendance candidate
            generation. Videos are deleted immediately after processing.
          </p>
        </div>
        <select
          value={collegeId}
          onChange={(e) => setCollegeId(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs"
        >
          {colleges.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.code})
            </option>
          ))}
        </select>
      </div>

      {errorMsg && (
        <div className="flex items-start gap-2 rounded-md border border-rose-300 bg-rose-50 px-4 py-3 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Video className="h-4 w-4" />
            <span>Upload Sample CCTV Recording</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              handleFileSelect(e.dataTransfer.files?.[0] || null);
            }}
            className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-7 text-center transition-colors ${
              dragActive
                ? "border-sky-500 bg-sky-50/50 dark:bg-sky-950/30"
                : "border-[var(--border-subtle)] bg-[var(--bg-muted)]/30"
            }`}
          >
            <Film className="mb-2 h-7 w-7 text-sky-600 dark:text-sky-400" />
            <p className="text-sm font-medium">
              {videoFile
                ? `${videoFile.name} (${(videoFile.size / (1024 * 1024)).toFixed(2)} MB)`
                : "Drag & drop recorded classroom video here"}
            </p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Max 250 MB · Supported: .mp4, .avi, .mov, .mkv, .webm
            </p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.avi,.mov,.mkv,.webm"
              className="hidden"
              onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
            />
            <Button
              variant="outline"
              className="mt-4"
              onClick={() => fileInputRef.current?.click()}
            >
              Browse Video File
            </Button>
          </div>

          <div className="grid gap-4 md:grid-cols-4">
            <div className="space-y-1">
              <label className="text-xs font-medium">Sampled Frames (1–20)</label>
              <input
                type="number"
                min={1}
                max={20}
                value={sampleCount}
                onChange={(e) => setSampleCount(Math.max(1, Math.min(20, Number(e.target.value) || 5)))}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Tiled Zoom Grid</label>
              <select
                value={tileGrid}
                onChange={(e) => setTileGrid(e.target.value as "1x1" | "2x2" | "3x2")}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
              >
                <option value="2x2">2×2 Tiled Zoom (Recommended)</option>
                <option value="3x2">3×2 Deep Classroom Zoom</option>
                <option value="1x1">1×1 Full Frame</option>
              </select>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Exclude Top Wall / Posters (%)</label>
              <input
                type="number"
                min={0}
                max={75}
                value={roiTopPct}
                onChange={(e) => setRoiTopPct(Math.max(0, Math.min(75, Number(e.target.value) || 0)))}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Min Detection Score (0.1–0.9)</label>
              <input
                type="number"
                step="0.05"
                min={0.1}
                max={0.95}
                value={minDetScore}
                onChange={(e) => setMinDetScore(Math.max(0.1, Math.min(0.95, Number(e.target.value) || 0.4)))}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
              />
            </div>
          </div>

          <div className="flex items-center pb-1">
            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
              />
              <span>
                Dry-Run Inspection Only (blue box = active seating ROI; uncheck to generate a
                PENDING_VERIFICATION attendance session)
              </span>
            </label>
          </div>

          {!dryRun && (
            <div className="grid gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)]/30 p-3 md:grid-cols-3">
              <div className="space-y-1">
                <label className="text-xs font-medium">Camera</label>
                <select
                  value={cameraId}
                  onChange={(e) => setCameraId(e.target.value)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
                >
                  {cameras.map((cam) => (
                    <option key={cam.id} value={cam.id}>
                      {cam.camera_code} — {cam.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium">Timetable Slot</label>
                <select
                  value={timetableEntryId}
                  onChange={(e) => setTimetableEntryId(e.target.value)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
                >
                  {entries.map((entry) => (
                    <option key={entry.id} value={entry.id}>
                      {entry.section_code} · {entry.subject_code} · {entry.period_label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium">Session Date</label>
                <input
                  type="date"
                  value={sessionDate}
                  onChange={(e) => setSessionDate(e.target.value)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
                />
              </div>
            </div>
          )}

          {progress > 0 && busy && (
            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span>
                  {progress < 100
                    ? "Uploading Video..."
                    : "Upload Complete (100%). Sampling Frames & Detecting Faces..."}
                </span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                <div className="h-full bg-sky-600 transition-all" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <Button
              variant="primary"
              disabled={!videoFile || busy || (!dryRun && (!cameraId || !timetableEntryId))}
              onClick={handleRunTest}
            >
              <Upload className="h-4 w-4" />
              <span>{busy ? "Processing Video..." : "Run Video Test"}</span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Resolution &amp; FPS</div>
                <div className="mt-1 text-lg font-semibold">
                  {result.width}×{result.height} · {result.fps}fps
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Duration</div>
                <div className="mt-1 text-lg font-semibold">{result.duration_sec}s</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Faces Detected</div>
                <div className="mt-1 text-lg font-semibold text-emerald-600">
                  {result.total_faces_detected}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Detector Backend</div>
                <div className="mt-1 truncate text-sm font-semibold">{result.detector_backend}</div>
              </CardContent>
            </Card>
          </div>

          {result.generated_session && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>
                  Generated attendance session <code>{result.generated_session.session_id}</code>{" "}
                  (Status: <strong>{result.generated_session.status}</strong>, AI auto-submit to
                  eCAP: <strong>false</strong>).
                </span>
              </div>
              <Link href="/attendance">
                <Button variant="outline" className="text-xs">
                  Open Faculty Verification
                </Button>
              </Link>
            </div>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Sampled Frame Analysis ({result.sampled_frames.length} frames)</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {result.sampled_frames.map((frame) => (
                <div
                  key={frame.frame_index}
                  className="overflow-hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-xs"
                >
                  {frame.preview_data_url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={frame.preview_data_url}
                      alt={`Sampled frame ${frame.frame_index}`}
                      className="h-36 w-full object-cover"
                    />
                  )}
                  <div className="space-y-1 p-3">
                    <div className="flex items-center justify-between font-medium">
                      <span>
                        Frame #{frame.frame_index} ({frame.timestamp_sec}s)
                      </span>
                      <Badge tone={frame.quality_passed ? "success" : "warning"}>
                        {frame.quality_passed ? "Quality OK" : "Low Quality"}
                      </Badge>
                    </div>
                    <div className="text-[11px] text-[var(--text-secondary)]">
                      Brightness: {(frame.brightness_score * 100).toFixed(0)}% · Blur Score:{" "}
                      {(frame.blur_score * 100).toFixed(0)}%
                    </div>
                    <div className="font-medium">Faces detected: {frame.faces_detected}</div>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
