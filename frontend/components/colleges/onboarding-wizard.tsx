"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  completeCollegeOnboarding,
  registerCollege,
  submitOnboardingAcademicsStep,
  submitOnboardingAdminStep,
  submitOnboardingInfrastructureStep,
} from "@/services/api";
import {
  collegeAdminStepSchema,
  collegeInfraStepSchema,
  collegeProfileSchema,
} from "@/services/validators";
import type { CollegeItem } from "@/types/platform";

const STEP_LABELS = [
  "1. College Profile",
  "2. College Admin",
  "3. Academics & Rooms",
  "4. Network & CCTV Policy",
  "5. eCAP Governance",
];

export function OnboardingWizard({
  token,
  activeCollege,
  canCreateCollege,
  onCollegeUpdated,
}: {
  token: string;
  activeCollege: CollegeItem | null;
  canCreateCollege: boolean;
  onCollegeUpdated: (college: CollegeItem) => void;
}) {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<number>(() => {
    if (!activeCollege) return 1;
    const firstPending = activeCollege.steps.find((s) => !s.is_completed);
    return firstPending ? firstPending.step_order : 5;
  });
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Step 1 form
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");

  // Step 2 form
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");

  // Step 3 form
  const [ayCode, setAyCode] = useState("2026-27");
  const [ayLabel, setAyLabel] = useState("Academic Year 2026-2027");
  const [startDate, setStartDate] = useState("2026-07-01");
  const [endDate, setEndDate] = useState("2027-05-31");
  const [deptCode, setDeptCode] = useState("CSE");
  const [deptName, setDeptName] = useState("Computer Science & Engineering");
  const [building, setBuilding] = useState("Block A");
  const [floor, setFloor] = useState("1");
  const [roomNumber, setRoomNumber] = useState("A-101");

  // Step 4 form
  const [siteCode, setSiteCode] = useState("MAIN");
  const [siteName, setSiteName] = useState("Main Academic Campus");
  const [vlanTag, setVlanTag] = useState(120);
  const [vlanName, setVlanName] = useState("VLAN_CCTV");
  const [subnetCidr, setSubnetCidr] = useState("10.120.0.0/24");
  const [vendor, setVendor] = useState("hikvision");

  // Step 5 form
  const [ecapType, setEcapType] = useState("simulated");
  const [confirmGovernance, setConfirmGovernance] = useState(true);

  const invalidate = (updated: CollegeItem) => {
    setErrorMsg(null);
    onCollegeUpdated(updated);
    queryClient.invalidateQueries({ queryKey: ["colleges"] });
    queryClient.invalidateQueries({ queryKey: ["college-summary", updated.id] });
  };

  const step1Mut = useMutation({
    mutationFn: () => {
      const parsed = collegeProfileSchema.safeParse({
        code,
        name,
        city,
        state,
        ecap_portal_type: ecapType,
      });
      if (!parsed.success) {
        throw new Error(parsed.error.issues[0]?.message ?? "Invalid college profile");
      }
      return registerCollege(token, parsed.data);
    },
    onSuccess: (c) => {
      invalidate(c);
      setSuccessMsg(`Registered ${c.code}. Proceed to Step 2.`);
      setStep(2);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const step2Mut = useMutation({
    mutationFn: () => {
      if (!activeCollege) throw new Error("Select or register a college first");
      const parsed = collegeAdminStepSchema.safeParse({
        full_name: adminName,
        email: adminEmail,
        password: adminPassword,
      });
      if (!parsed.success) {
        throw new Error(parsed.error.issues[0]?.message ?? "Invalid admin inputs");
      }
      return submitOnboardingAdminStep(token, activeCollege.id, parsed.data);
    },
    onSuccess: (c) => {
      invalidate(c);
      setAdminPassword("");
      setSuccessMsg("College Admin provisioned.");
      setStep(3);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const step3Mut = useMutation({
    mutationFn: () => {
      if (!activeCollege) throw new Error("Select a college first");
      return submitOnboardingAcademicsStep(token, activeCollege.id, {
        academic_year_code: ayCode,
        academic_year_label: ayLabel,
        start_date: startDate,
        end_date: endDate,
        departments: [{ code: deptCode, name: deptName }],
        classrooms: [
          {
            department_code: deptCode,
            building,
            floor,
            room_number: roomNumber,
            capacity: 60,
          },
        ],
      });
    },
    onSuccess: (c) => {
      invalidate(c);
      setSuccessMsg("Academic year, department, and classroom saved.");
      setStep(4);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const step4Mut = useMutation({
    mutationFn: () => {
      if (!activeCollege) throw new Error("Select a college first");
      const parsed = collegeInfraStepSchema.safeParse({
        site_code: siteCode,
        site_name: siteName,
        building,
        cctv_vlan_tag: Number(vlanTag),
        cctv_vlan_name: vlanName,
        subnet_cidr: subnetCidr,
        default_cctv_vendor: vendor,
      });
      if (!parsed.success) {
        throw new Error(parsed.error.issues[0]?.message ?? "Invalid infrastructure inputs");
      }
      return submitOnboardingInfrastructureStep(token, activeCollege.id, parsed.data);
    },
    onSuccess: (c) => {
      invalidate(c);
      setSuccessMsg("Network site, VLAN, and vendor-agnostic CCTV policy saved.");
      setStep(5);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  const step5Mut = useMutation({
    mutationFn: () => {
      if (!activeCollege) throw new Error("Select a college first");
      return completeCollegeOnboarding(token, activeCollege.id, {
        ecap_portal_type: ecapType,
        confirm_faculty_approval_governance: confirmGovernance,
      });
    },
    onSuccess: (c) => {
      invalidate(c);
      setSuccessMsg(`${c.code} onboarding completed and activated.`);
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Failed"),
  });

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>
          {activeCollege
            ? `Onboarding Wizard — ${activeCollege.code} (${activeCollege.progress_percent}%)`
            : "New College Onboarding Wizard"}
        </CardTitle>
        {activeCollege?.onboarding_completed && (
          <Badge tone="success">
            <CheckCircle2 className="mr-1 h-3 w-3" />
            Completed
          </Badge>
        )}
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="flex flex-wrap gap-1.5">
          {STEP_LABELS.map((label, idx) => {
            const num = idx + 1;
            const disabled = num === 1 ? !canCreateCollege : !activeCollege;
            return (
              <Button
                key={label}
                type="button"
                variant={step === num ? "primary" : "outline"}
                disabled={disabled}
                onClick={() => {
                  setErrorMsg(null);
                  setStep(num);
                }}
                className="px-2.5 py-1 text-xs"
              >
                {label}
              </Button>
            );
          })}
        </div>

        {errorMsg && (
          <p className="rounded-md border border-rose-300 bg-rose-50 p-2.5 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
            {errorMsg}
          </p>
        )}
        {successMsg && (
          <p className="rounded-md border border-emerald-300 bg-emerald-50 p-2.5 text-xs text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
            {successMsg}
          </p>
        )}

        {step === 1 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              step1Mut.mutate();
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <input
              required
              placeholder="College Code (e.g. NIT-A)"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Institution Full Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              placeholder="City"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              placeholder="State"
              value={state}
              onChange={(e) => setState(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <div className="sm:col-span-2">
              <Button type="submit" disabled={step1Mut.isPending || !canCreateCollege}>
                {step1Mut.isPending ? "Registering..." : "Create College & Continue"}
              </Button>
            </div>
          </form>
        )}

        {step === 2 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              step2Mut.mutate();
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <input
              required
              placeholder="College Admin Full Name"
              value={adminName}
              onChange={(e) => setAdminName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              type="email"
              placeholder="admin@institution.edu"
              value={adminEmail}
              onChange={(e) => setAdminEmail(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              type="password"
              minLength={8}
              placeholder="Initial Password (min 8 chars)"
              value={adminPassword}
              onChange={(e) => setAdminPassword(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm sm:col-span-2"
            />
            <div className="sm:col-span-2">
              <Button type="submit" disabled={step2Mut.isPending}>
                Provision College Admin
              </Button>
            </div>
          </form>
        )}

        {step === 3 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              step3Mut.mutate();
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <input
              required
              placeholder="Academic Year Code"
              value={ayCode}
              onChange={(e) => setAyCode(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Academic Year Label"
              value={ayLabel}
              onChange={(e) => setAyLabel(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              type="date"
              required
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Dept Code (e.g. CSE)"
              value={deptCode}
              onChange={(e) => setDeptCode(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Dept Name"
              value={deptName}
              onChange={(e) => setDeptName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Building"
              value={building}
              onChange={(e) => setBuilding(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <div className="flex gap-2">
              <input
                required
                placeholder="Floor"
                value={floor}
                onChange={(e) => setFloor(e.target.value)}
                className="w-20 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
              <input
                required
                placeholder="Room"
                value={roomNumber}
                onChange={(e) => setRoomNumber(e.target.value)}
                className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={step3Mut.isPending}>
                Save Academic Structure
              </Button>
            </div>
          </form>
        )}

        {step === 4 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              step4Mut.mutate();
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <input
              required
              placeholder="Site Code (e.g. MAIN)"
              value={siteCode}
              onChange={(e) => setSiteCode(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Site Name"
              value={siteName}
              onChange={(e) => setSiteName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              type="number"
              required
              min={1}
              max={4094}
              placeholder="CCTV VLAN Tag"
              value={vlanTag}
              onChange={(e) => setVlanTag(Number(e.target.value))}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="VLAN Name"
              value={vlanName}
              onChange={(e) => setVlanName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Subnet CIDR (10.120.0.0/24)"
              value={subnetCidr}
              onChange={(e) => setSubnetCidr(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            />
            <select
              value={vendor}
              onChange={(e) => setVendor(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
            >
              <option value="hikvision">Hikvision (IP / NVR)</option>
              <option value="dahua">Dahua (IP / XVR / NVR)</option>
              <option value="uniview">Uniview (UNV)</option>
              <option value="generic_onvif">Generic ONVIF</option>
              <option value="analog_dvr">Analog DVR Channel</option>
              <option value="simulated">Simulated (Dev/Test)</option>
            </select>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={step4Mut.isPending}>
                Save Network &amp; CCTV Policy
              </Button>
            </div>
          </form>
        )}

        {step === 5 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              step5Mut.mutate();
            }}
            className="space-y-4 text-sm"
          >
            <div>
              <label className="mb-1 block text-xs font-medium">eCAP Integration Mode</label>
              <select
                value={ecapType}
                onChange={(e) => setEcapType(e.target.value)}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
              >
                <option value="simulated">Simulated eCAP Adapter (Default until IT Sign-off)</option>
                <option value="rest">Official eCAP REST API</option>
                <option value="sdk">Official Institutional SDK</option>
              </select>
            </div>
            <label className="flex items-start gap-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-3 text-xs">
              <input
                type="checkbox"
                checked={confirmGovernance}
                onChange={(e) => setConfirmGovernance(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                I confirm that AI will only generate attendance candidates and will never directly
                post attendance to eCAP without explicit faculty approval.
              </span>
            </label>
            <Button type="submit" disabled={step5Mut.isPending}>
              {step5Mut.isPending ? "Activating..." : "Complete Onboarding & Activate College"}
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
