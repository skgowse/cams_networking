"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { CollegeList } from "@/components/colleges/college-list";
import { OnboardingWizard } from "@/components/colleges/onboarding-wizard";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges, fetchCollegeSummary } from "@/services/api";
import type { CollegeItem } from "@/types/platform";

export default function CollegesPage() {
  const { accessToken, user, isLoading, hasAnyRole } = useAuth();
  const [selectedCollege, setSelectedCollege] = useState<CollegeItem | null>(null);
  const [creatingNew, setCreatingNew] = useState(false);

  const isSuperAdmin = hasAnyRole("super_admin");
  const canManageOnboarding = hasAnyRole("super_admin", "college_admin");

  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });

  const activeCollege = creatingNew
    ? null
    : selectedCollege ?? colleges.data?.[0] ?? null;

  const summary = useQuery({
    queryKey: ["college-summary", activeCollege?.id],
    queryFn: () => fetchCollegeSummary(accessToken ?? "", activeCollege?.id ?? ""),
    enabled: Boolean(accessToken && activeCollege?.id),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Multi-College Registration &amp; Onboarding
          </h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Guided multi-tenant onboarding isolating academic structure, CCTV policies, and network
            sites per college.
          </p>
        </div>

        {isLoading ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              Loading session...
            </CardContent>
          </Card>
        ) : !accessToken || !user ? (
          <Card>
            <CardHeader>
              <CardTitle>Authentication Required</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="text-[var(--text-secondary)]">
                Sign in as Super Admin or College Admin to manage college onboarding.
              </p>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <CollegeList
                colleges={colleges.data ?? []}
                selectedCollegeId={activeCollege?.id ?? null}
                summary={summary.data}
                canCreateCollege={isSuperAdmin}
                onSelect={(c) => {
                  setCreatingNew(false);
                  setSelectedCollege(c);
                }}
                onStartNew={() => {
                  setCreatingNew(true);
                  setSelectedCollege(null);
                }}
              />
            </div>
            <div className="lg:col-span-7">
              {canManageOnboarding ? (
                <OnboardingWizard
                  key={activeCollege?.id ?? "new-college"}
                  token={accessToken}
                  activeCollege={activeCollege}
                  canCreateCollege={isSuperAdmin}
                  onCollegeUpdated={(updated) => {
                    setCreatingNew(false);
                    setSelectedCollege(updated);
                  }}
                />
              ) : (
                <Card>
                  <CardHeader>
                    <CardTitle>Read-Only College Scope</CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm text-[var(--text-secondary)]">
                    Onboarding wizard edits are restricted to Super Admin and College Admin roles.
                  </CardContent>
                </Card>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
