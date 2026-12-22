"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Cpu, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchModelVersions, runAiBenchmarkEvaluation } from "@/services/api";
import type { AiBenchmarkResult } from "@/types/platform";

export default function SettingsPage() {
  const { accessToken, user, hasAnyRole } = useAuth();
  const [evalResult, setEvalResult] = useState<AiBenchmarkResult | null>(null);
  const canViewAi = hasAnyRole("super_admin", "college_admin", "hod");
  const canEval = hasAnyRole("super_admin", "college_admin");

  const models = useQuery({
    queryKey: ["model-versions"],
    queryFn: () => fetchModelVersions(accessToken ?? ""),
    enabled: Boolean(accessToken && canViewAi),
  });

  const evalMut = useMutation({
    mutationFn: () => runAiBenchmarkEvaluation(accessToken ?? ""),
    onSuccess: (res) => setEvalResult(res),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Platform Governance &amp; AI Pipeline Settings
          </h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Biometric privacy controls, active AI model thresholds, and eCAP submission boundaries.
          </p>
        </div>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <span>Mandatory Governance Invariants</span>
            </CardTitle>
            <Badge tone="success">Enforced Server-Side</Badge>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-[var(--text-secondary)]">
            <div className="flex items-center justify-between">
              <span>AI Direct Submission to eCAP</span>
              <Badge tone="success">Blocked (`ai_can_submit_to_ecap = false`)</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Biometric Template Enrollment</span>
              <Badge tone="success">Requires Explicit GRANTED Consent + Fernet Encryption</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Single-Frame / Uncertain Detections</span>
              <Badge tone="warning">Routed to NEEDS_REVIEW (Never Auto-Present)</Badge>
            </div>
          </CardContent>
        </Card>

        {!accessToken || !user ? (
          <Card>
            <CardContent className="space-y-3 text-sm">
              <p className="text-[var(--text-secondary)]">
                Sign in to inspect AI model versions and run evaluation benchmarks.
              </p>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : !canViewAi ? (
          <Card>
            <CardContent className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
              <Lock className="h-4 w-4" />
              <span>AI model governance settings are restricted to Admin and HOD roles.</span>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-sky-600" />
                <span>Registered AI Model Versions ({models.data?.length ?? 0})</span>
              </CardTitle>
              {canEval && (
                <Button
                  variant="outline"
                  disabled={evalMut.isPending}
                  onClick={() => evalMut.mutate()}
                >
                  {evalMut.isPending ? "Evaluating..." : "Run Temporal Benchmark"}
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="divide-y divide-[var(--border-subtle)] text-sm">
                {(models.data ?? []).map((mv) => (
                  <div key={mv.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                    <div>
                      <div className="font-medium">
                        {mv.name} ({mv.version_tag})
                      </div>
                      <div className="text-xs text-[var(--text-secondary)]">
                        Detector: {mv.detector_backend} · Recognizer: {mv.recognizer_backend} ·
                        Thresholds: {mv.present_threshold} / {mv.review_threshold}
                      </div>
                    </div>
                    <Badge tone={mv.is_active ? "success" : "neutral"}>
                      {mv.is_active ? "Active" : "Inactive"}
                    </Badge>
                  </div>
                ))}
              </div>

              {evalResult && (
                <div className="grid gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-3 text-xs sm:grid-cols-4">
                  <div>
                    <div className="text-[var(--text-secondary)]">Precision</div>
                    <div className="text-base font-semibold">{evalResult.precision}</div>
                  </div>
                  <div>
                    <div className="text-[var(--text-secondary)]">Recall</div>
                    <div className="text-base font-semibold">{evalResult.recall}</div>
                  </div>
                  <div>
                    <div className="text-[var(--text-secondary)]">False Positive Rate</div>
                    <div className="text-base font-semibold">{evalResult.false_positive_rate}</div>
                  </div>
                  <div>
                    <div className="text-[var(--text-secondary)]">Needs Review Routed</div>
                    <div className="text-base font-semibold">{evalResult.needs_review_count}</div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
