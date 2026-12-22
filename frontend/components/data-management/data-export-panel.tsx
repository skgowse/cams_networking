"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet } from "lucide-react";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import { exportCollegeData, fetchColleges, fetchImportCategories } from "@/services/api";
import type { CollegeItem, ImportCategory, ImportCategoryMetadata } from "@/types/platform";

export function DataExportPanel() {
  const { accessToken: token, user, isLoading } = useAuth();
  const [colleges, setColleges] = useState<CollegeItem[]>([]);
  const [collegeId, setCollegeId] = useState<string>("");
  const [categories, setCategories] = useState<ImportCategoryMetadata[]>([]);
  const [busyCategory, setBusyCategory] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    Promise.all([fetchColleges(token), fetchImportCategories(token)])
      .then(([colList, catList]) => {
        setColleges(colList);
        setCategories(catList);
        setCollegeId(user?.college_id || colList[0]?.id || "");
      })
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load export options"));
  }, [token, user?.college_id]);

  const handleExport = async (category: ImportCategory, fmt: "csv" | "xlsx") => {
    if (!token || !collegeId) return;
    setBusyCategory(`${category}:${fmt}`);
    setErrorMsg(null);
    setNoticeMsg(null);
    try {
      await exportCollegeData(token, collegeId, category, fmt);
      setNoticeMsg(`Exported ${category} dataset as ${fmt.toUpperCase()}.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusyCategory(null);
    }
  };

  if (isLoading) return <div className="text-sm text-[var(--text-secondary)]">Loading...</div>;
  if (!token) {
    return (
      <Card>
        <CardContent className="space-y-3 p-6 text-sm">
          <p>Sign in to export institutional data safely.</p>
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
          <h1 className="text-xl font-semibold tracking-tight">Export Institutional Data</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Download sanitized CSV or Excel (.xlsx) datasets scoped strictly to your college. Password hashes and NVR/camera secrets are never exported.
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
      {noticeMsg && (
        <div className="flex items-start gap-2 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{noticeMsg}</span>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {categories.map((cat) => (
          <Card key={cat.category}>
            <CardHeader>
              <CardTitle>{cat.label.replace(" Import", "")}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-[var(--text-secondary)]">{cat.description}</p>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  disabled={!collegeId || busyCategory === `${cat.category}:xlsx`}
                  onClick={() => handleExport(cat.category, "xlsx")}
                  className="text-xs"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  <span>Export .xlsx</span>
                </Button>
                <Button
                  variant="outline"
                  disabled={!collegeId || busyCategory === `${cat.category}:csv`}
                  onClick={() => handleExport(cat.category, "csv")}
                  className="text-xs"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Export .csv</span>
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
