"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BookOpen,
  Building2,
  CalendarClock,
  Camera,
  CheckSquare,
  DoorOpen,
  Download,
  FileSpreadsheet,
  FolderKanban,
  GraduationCap,
  HardDrive,
  History,
  LayoutDashboard,
  LogOut,
  Moon,
  Network,
  Radio,
  Server,
  Settings,
  Share2,
  ShieldCheck,
  Sun,
  Upload,
  Users,
  Video,
} from "lucide-react";
import React from "react";
import { useTheme } from "@/components/providers";
import { Badge, Button } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, phase: "P1" },
  { href: "/colleges", label: "Colleges", icon: Building2, phase: "P2" },
  { href: "/infrastructure", label: "Infrastructure", icon: Server, phase: "P3" },
  { href: "/network", label: "Network", icon: Network, phase: "P3" },
  { href: "/topology", label: "Topology", icon: Share2, phase: "P3" },
  { href: "/nvr-dvr", label: "NVR / DVR", icon: HardDrive, phase: "P4" },
  { href: "/cameras", label: "Cameras", icon: Camera, phase: "P4" },
  { href: "/streams", label: "Streams", icon: Radio, phase: "P5" },
  { href: "/video-testing", label: "Video Testing", icon: Video, phase: "P7" },
  { href: "/monitoring", label: "Monitoring", icon: Activity, phase: "P6" },
  { href: "/timetable", label: "Timetable", icon: CalendarClock, phase: "P8" },
  { href: "/attendance", label: "Attendance", icon: CheckSquare, phase: "P8-9" },
  { href: "/settings", label: "Settings", icon: Settings, phase: "P10" },
];

const DATA_MANAGEMENT_ITEMS = [
  { href: "/data-management/bulk-upload", label: "Bulk Upload", icon: Upload },
  { href: "/data-management/faculty", label: "Faculty Import", icon: Users },
  { href: "/data-management/students", label: "Student Import", icon: GraduationCap },
  { href: "/data-management/departments", label: "Department Import", icon: FolderKanban },
  { href: "/data-management/classrooms", label: "Classroom Import", icon: DoorOpen },
  { href: "/data-management/subjects", label: "Subject Import", icon: BookOpen },
  { href: "/data-management/timetable", label: "Timetable Import", icon: FileSpreadsheet },
  { href: "/data-management/cameras", label: "Camera Inventory Import", icon: Camera },
  { href: "/data-management/nvr-dvr", label: "NVR/DVR Inventory Import", icon: HardDrive },
  { href: "/data-management/history", label: "Import History", icon: History },
  { href: "/data-management/export", label: "Export Data", icon: Download },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const { user, logout } = useAuth();

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="w-full border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] md:w-64 md:border-r md:border-b-0">
        <div className="border-b border-[var(--border-subtle)] px-5 py-4">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <ShieldCheck className="h-4 w-4 text-sky-600 dark:text-sky-400" />
            <span>SmartAttend AI</span>
          </Link>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            Multi-College CCTV &amp; Attendance
          </p>
        </div>
        <nav className="grid grid-cols-2 gap-1 p-3 sm:grid-cols-3 md:grid-cols-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center justify-between rounded-md px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-[var(--bg-muted)] font-medium text-[var(--text-primary)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                <span className="flex items-center gap-2">
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </span>
                <span className="text-[10px] opacity-65">{item.phase}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--border-subtle)] px-4 pt-3 pb-1 text-[11px] font-semibold tracking-wider text-[var(--text-secondary)] uppercase">
          Data Management
        </div>
        <nav className="grid grid-cols-2 gap-1 px-3 pb-4 sm:grid-cols-3 md:grid-cols-1">
          {DATA_MANAGEMENT_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2 rounded-md px-3 py-1.5 text-xs transition-colors ${
                  active
                    ? "bg-[var(--bg-muted)] font-medium text-[var(--text-primary)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6 py-3">
          <div className="text-xs font-medium text-[var(--text-secondary)]">
            Vendor-Agnostic CCTV · Networking Decoupled from AI · Faculty Approval Before eCAP
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="px-2.5 py-1.5"
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </Button>
            {user ? (
              <div className="flex items-center gap-2">
                <div className="hidden text-right sm:block">
                  <div className="text-xs font-medium">{user.full_name}</div>
                  <div className="text-[11px] text-[var(--text-secondary)]">
                    {user.roles.join(", ")}
                  </div>
                </div>
                <Badge tone="success">Active</Badge>
                <Button
                  variant="outline"
                  className="px-2.5 py-1.5 text-xs"
                  onClick={() => {
                    logout();
                    router.push("/login");
                  }}
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Sign Out</span>
                </Button>
              </div>
            ) : (
              <Link href="/login">
                <Button variant="primary" className="px-3 py-1.5 text-xs">
                  Sign In
                </Button>
              </Link>
            )}
          </div>
        </header>
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
