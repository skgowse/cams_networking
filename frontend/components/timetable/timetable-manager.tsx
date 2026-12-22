"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarClock } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  createPeriod,
  createTimetableEntry,
  createTimetableVersion,
  toggleTimetableEntryCancel,
} from "@/services/api";
import type {
  PeriodItem,
  TimetableEntryItem,
  TimetableSetupOptions,
  TimetableVersionItem,
} from "@/types/platform";

const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function TimetableManager({
  token,
  collegeId,
  setup,
  periods,
  versions,
  entries,
  canManage,
}: {
  token: string;
  collegeId: string;
  setup: TimetableSetupOptions;
  periods: PeriodItem[];
  versions: TimetableVersionItem[];
  entries: TimetableEntryItem[];
  canManage: boolean;
}) {
  const queryClient = useQueryClient();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [deptId, setDeptId] = useState("");
  const [periodNum, setPeriodNum] = useState(1);
  const [periodLabel, setPeriodLabel] = useState("Period 1");
  const [startTime, setStartTime] = useState("09:00:00");
  const [endTime, setEndTime] = useState("09:50:00");
  const [effectiveFrom, setEffectiveFrom] = useState("2026-07-01");

  const [dayOfWeek, setDayOfWeek] = useState(0);
  const [periodId, setPeriodId] = useState("");
  const [sectionId, setSectionId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [facultyId, setFacultyId] = useState("");
  const [classroomId, setClassroomId] = useState("");

  const resolvedDeptId = deptId || setup.departments[0]?.id || "";
  const activeVersion = versions.find((v) => v.is_active) ?? versions[0];

  const refresh = () => {
    setErrorMsg(null);
    queryClient.invalidateQueries({ queryKey: ["periods", collegeId] });
    queryClient.invalidateQueries({ queryKey: ["tt-versions", collegeId] });
    queryClient.invalidateQueries({ queryKey: ["tt-entries", collegeId] });
  };

  const addPeriod = useMutation({
    mutationFn: () =>
      createPeriod(token, collegeId, {
        department_id: resolvedDeptId,
        period_number: Number(periodNum),
        label: periodLabel,
        start_time: startTime,
        end_time: endTime,
      }),
    onSuccess: refresh,
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const addVersion = useMutation({
    mutationFn: () =>
      createTimetableVersion(token, collegeId, {
        department_id: resolvedDeptId,
        academic_year_id: setup.academic_years[0]?.id ?? "",
        effective_from: effectiveFrom,
        activate: true,
      }),
    onSuccess: refresh,
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const addEntry = useMutation({
    mutationFn: () =>
      createTimetableEntry(token, collegeId, {
        timetable_version_id: activeVersion?.id ?? "",
        day_of_week: Number(dayOfWeek),
        period_id: periodId || periods[0]?.id || "",
        section_id: sectionId || setup.sections[0]?.id || "",
        subject_id: subjectId || setup.subjects[0]?.id || "",
        faculty_id: facultyId || setup.faculty[0]?.id || "",
        classroom_id: classroomId || setup.classrooms[0]?.id || "",
      }),
    onSuccess: refresh,
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Conflict or validation error"),
  });

  const toggleCancel = useMutation({
    mutationFn: ({ id, next }: { id: string; next: boolean }) =>
      toggleTimetableEntryCancel(token, collegeId, id, next),
    onSuccess: refresh,
  });

  return (
    <div className="space-y-4">
      {errorMsg && (
        <p className="rounded-md border border-rose-300 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
          {errorMsg}
        </p>
      )}

      {canManage && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>HOD Period Timings &amp; Versioning</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <select
                  value={resolvedDeptId}
                  onChange={(e) => setDeptId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {setup.departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </select>
                <input
                  type="date"
                  value={effectiveFrom}
                  onChange={(e) => setEffectiveFrom(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                />
                <Button
                  variant="outline"
                  disabled={!resolvedDeptId || !setup.academic_years[0]}
                  onClick={() => addVersion.mutate()}
                >
                  New Timetable Version
                </Button>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  addPeriod.mutate();
                }}
                className="grid gap-2 sm:grid-cols-4"
              >
                <input
                  type="number"
                  min={1}
                  max={16}
                  value={periodNum}
                  onChange={(e) => setPeriodNum(Number(e.target.value))}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                />
                <input
                  required
                  value={periodLabel}
                  onChange={(e) => setPeriodLabel(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                />
                <input
                  type="time"
                  step="1"
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                />
                <input
                  type="time"
                  step="1"
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                />
                <Button type="submit" disabled={!resolvedDeptId} className="sm:col-span-4">
                  Add Period Slot
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Schedule Timetable Slot (Conflict Checked)</CardTitle>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  addEntry.mutate();
                }}
                className="grid gap-2 sm:grid-cols-2"
              >
                <select
                  value={dayOfWeek}
                  onChange={(e) => setDayOfWeek(Number(e.target.value))}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {DAY_NAMES.map((d, idx) => (
                    <option key={d} value={idx}>
                      {d}
                    </option>
                  ))}
                </select>
                <select
                  value={periodId || periods[0]?.id || ""}
                  onChange={(e) => setPeriodId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {periods.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label} ({p.start_time.slice(0, 5)}-{p.end_time.slice(0, 5)})
                    </option>
                  ))}
                </select>
                <select
                  value={sectionId || setup.sections[0]?.id || ""}
                  onChange={(e) => setSectionId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {setup.sections.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.code} (Sem {s.semester})
                    </option>
                  ))}
                </select>
                <select
                  value={subjectId || setup.subjects[0]?.id || ""}
                  onChange={(e) => setSubjectId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {setup.subjects.map((sub) => (
                    <option key={sub.id} value={sub.id}>
                      {sub.code} — {sub.name}
                    </option>
                  ))}
                </select>
                <select
                  value={facultyId || setup.faculty[0]?.id || ""}
                  onChange={(e) => setFacultyId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {setup.faculty.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.employee_code} — {f.full_name}
                    </option>
                  ))}
                </select>
                <select
                  value={classroomId || setup.classrooms[0]?.id || ""}
                  onChange={(e) => setClassroomId(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-sm"
                >
                  {setup.classrooms.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <Button
                  type="submit"
                  disabled={!activeVersion || periods.length === 0}
                  className="sm:col-span-2"
                >
                  Add Scheduled Period
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-sky-600" />
            <span>
              Scheduled Periods ({entries.length})
              {activeVersion ? ` · v${activeVersion.version_number}` : ""}
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] text-sm">
          {entries.map((e) => (
            <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <div>
                <div className="font-medium">
                  {DAY_NAMES[e.day_of_week]} · {e.period_label} · {e.section_code} ·{" "}
                  {e.subject_code} ({e.subject_name})
                </div>
                <div className="text-xs text-[var(--text-secondary)]">
                  Faculty: {e.faculty_name} · Room: {e.classroom_label}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Badge tone={e.is_cancelled ? "danger" : "success"}>
                  {e.is_cancelled ? "Cancelled" : "Active"}
                </Badge>
                {canManage && (
                  <Button
                    variant="outline"
                    className="px-2.5 py-1 text-xs"
                    onClick={() => toggleCancel.mutate({ id: e.id, next: !e.is_cancelled })}
                  >
                    {e.is_cancelled ? "Restore" : "Cancel Period"}
                  </Button>
                )}
              </div>
            </div>
          ))}
          {entries.length === 0 && (
            <p className="py-2 text-xs text-[var(--text-secondary)]">
              No timetable slots scheduled yet.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
