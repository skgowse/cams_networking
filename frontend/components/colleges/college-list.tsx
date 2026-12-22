"use client";

import { Building2, CheckCircle2, Clock } from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import type { CollegeItem, CollegeSummaryResources } from "@/types/platform";

export function CollegeList({
  colleges,
  selectedCollegeId,
  summary,
  onSelect,
  onStartNew,
  canCreateCollege,
}: {
  colleges: CollegeItem[];
  selectedCollegeId: string | null;
  summary?: CollegeSummaryResources;
  onSelect: (college: CollegeItem) => void;
  onStartNew: () => void;
  canCreateCollege: boolean;
}) {
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Registered Colleges ({colleges.length})</CardTitle>
          {canCreateCollege && (
            <Button onClick={onStartNew} className="px-3 py-1.5 text-xs">
              + Register College
            </Button>
          )}
        </CardHeader>
        <CardContent className="divide-y divide-[var(--border-subtle)] p-0">
          {colleges.length === 0 ? (
            <p className="p-5 text-sm text-[var(--text-secondary)]">
              No colleges onboarded yet. Use the registration wizard to onboard your first institution.
            </p>
          ) : (
            colleges.map((c) => {
              const selected = c.id === selectedCollegeId;
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => onSelect(c)}
                  className={`flex w-full flex-col gap-2 px-5 py-3.5 text-left transition-colors hover:bg-[var(--bg-muted)] ${
                    selected ? "bg-[var(--bg-muted)]" : ""
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-sky-600" />
                      <span className="font-mono text-xs font-semibold">{c.code}</span>
                      <span className="text-sm font-medium">{c.name}</span>
                    </div>
                    {c.onboarding_completed ? (
                      <Badge tone="success">
                        <CheckCircle2 className="mr-1 h-3 w-3" />
                        Active
                      </Badge>
                    ) : (
                      <Badge tone="warning">
                        <Clock className="mr-1 h-3 w-3" />
                        {c.progress_percent}% Setup
                      </Badge>
                    )}
                  </div>
                  <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
                    <span>{[c.city, c.state].filter(Boolean).join(", ") || "Location pending"}</span>
                    <span>eCAP: {c.ecap_portal_type}</span>
                  </div>
                </button>
              );
            })
          )}
        </CardContent>
      </Card>

      {summary && (
        <Card>
          <CardHeader>
            <CardTitle>{summary.college.code} — Provisioned Resources</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">Departments</div>
              <div className="text-lg font-semibold">{summary.departments_count}</div>
            </div>
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">Academic Years</div>
              <div className="text-lg font-semibold">{summary.academic_years_count}</div>
            </div>
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">Classrooms</div>
              <div className="text-lg font-semibold">{summary.classrooms_count}</div>
            </div>
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">Network Sites</div>
              <div className="text-lg font-semibold">{summary.network_sites_count}</div>
            </div>
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">CCTV VLANs</div>
              <div className="text-lg font-semibold">{summary.network_vlans_count}</div>
            </div>
            <div className="rounded-md border border-[var(--border-subtle)] p-2.5">
              <div className="text-xs text-[var(--text-secondary)]">Users</div>
              <div className="text-lg font-semibold">{summary.users_count}</div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
