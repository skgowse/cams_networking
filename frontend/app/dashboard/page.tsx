"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Building2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { fetchColleges } from "@/services/api";

export default function DashboardPage() {
  const { accessToken, user, isLoading } = useAuth();
  const colleges = useQuery({
    queryKey: ["colleges"],
    queryFn: () => fetchColleges(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-5">
        {isLoading ? (
          <Card>
            <CardContent className="text-sm text-[var(--text-secondary)]">
              Validating session...
            </CardContent>
          </Card>
        ) : !user ? (
          <Card>
            <CardHeader>
              <CardTitle>Authentication Required</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="text-[var(--text-secondary)]">
                Sign in with your institutional account to access your college workspace.
              </p>
              <Link href="/login">
                <Button>Sign In</Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Authenticated Workspace — {user.full_name}</CardTitle>
                <div className="flex gap-1.5">
                  {user.roles.map((r) => (
                    <Badge key={r} tone="neutral">
                      {r}
                    </Badge>
                  ))}
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-sm text-[var(--text-secondary)]">
                <p>Email: {user.email}</p>
                <p>College Scope: {user.college_id ?? "Platform Root (All Colleges)"}</p>
                <p>Department Scope: {user.department_id ?? "All Departments"}</p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Multi-College Onboarding Status</CardTitle>
                <Building2 className="h-4 w-4 text-sky-600" />
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-secondary)]">Accessible Colleges</span>
                  <span className="font-semibold">{colleges.data?.length ?? 0}</span>
                </div>
                <Link href="/colleges">
                  <Button variant="outline">Open Multi-College Onboarding Wizard</Button>
                </Link>
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}
