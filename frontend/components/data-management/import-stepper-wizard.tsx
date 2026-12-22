"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  RotateCcw,
  Save,
  Upload,
} from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/use-auth";
import {
  confirmImportJob,
  downloadImportErrorReport,
  downloadImportTemplate,
  fetchCollegeMappings,
  fetchColleges,
  fetchImportCategories,
  fetchImportJobStatus,
  rollbackImportJob,
  uploadImportFile,
  validateImportJob,
} from "@/services/api";
import type {
  CollegeItem,
  DuplicateStrategy,
  ImportCategory,
  ImportCategoryMetadata,
  ImportJobItem,
  ImportMappingItem,
  ImportValidationResponse,
} from "@/types/platform";

const STEPPER_STAGES = [
  { id: 1, title: "Category & Template" },
  { id: 2, title: "Upload File" },
  { id: 3, title: "Column Mapping & Preview" },
  { id: 4, title: "Validation & Errors" },
  { id: 5, title: "Confirm Import" },
  { id: 6, title: "Summary & Rollback" },
];

export function ImportStepperWizard({
  initialCategory = "faculty",
  lockCategory = false,
  heading,
}: {
  initialCategory?: ImportCategory;
  lockCategory?: boolean;
  heading?: string;
}) {
  const { accessToken: token, user, isLoading } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [step, setStep] = useState<number>(1);
  const [colleges, setColleges] = useState<CollegeItem[]>([]);
  const [selectedCollegeId, setSelectedCollegeId] = useState<string>("");
  const [categories, setCategories] = useState<ImportCategoryMetadata[]>([]);
  const [category, setCategory] = useState<ImportCategory>(initialCategory);
  const [mappings, setMappings] = useState<ImportMappingItem[]>([]);
  const [selectedMappingId, setSelectedMappingId] = useState<string>("");

  const [duplicateStrategy, setDuplicateStrategy] = useState<DuplicateStrategy>("skip");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);

  const [job, setJob] = useState<ImportJobItem | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [saveProfileName, setSaveProfileName] = useState<string>("");
  const [setAsDefault, setSetAsDefault] = useState<boolean>(false);

  const [validation, setValidation] = useState<ImportValidationResponse | null>(null);
  const [confirmChecked, setConfirmChecked] = useState<boolean>(false);

  const [busy, setBusy] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);

  useEffect(() => {
    setCategory(initialCategory);
  }, [initialCategory]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    Promise.all([fetchColleges(token), fetchImportCategories(token)])
      .then(([colList, catList]) => {
        if (!active) return;
        setColleges(colList);
        setCategories(catList);
        const preferredCollege = user?.college_id || colList[0]?.id || "";
        setSelectedCollegeId(preferredCollege);
      })
      .catch((err) => {
        if (active) setErrorMsg(err instanceof Error ? err.message : "Failed to initialize wizard");
      });
    return () => {
      active = false;
    };
  }, [token, user?.college_id]);

  useEffect(() => {
    if (!token || !selectedCollegeId) return;
    let active = true;
    fetchCollegeMappings(token, selectedCollegeId, category)
      .then((list) => {
        if (!active) return;
        setMappings(list);
        const def = list.find((m) => m.is_default);
        setSelectedMappingId(def?.id || "");
      })
      .catch(() => {
        if (active) setMappings([]);
      });
    return () => {
      active = false;
    };
  }, [token, selectedCollegeId, category]);

  useEffect(() => {
    if (!token || !selectedCollegeId || !job || job.status !== "PROCESSING") return;
    const timer = setInterval(() => {
      fetchImportJobStatus(token, selectedCollegeId, job.id)
        .then((updated) => {
          setJob(updated);
          if (updated.status !== "PROCESSING") {
            clearInterval(timer);
          }
        })
        .catch(() => clearInterval(timer));
    }, 1500);
    return () => clearInterval(timer);
  }, [token, selectedCollegeId, job]);

  const activeCategoryMeta = useMemo(
    () => categories.find((c) => c.category === category) || null,
    [categories, category]
  );

  const handleTemplateDownload = async (fmt: "csv" | "xlsx") => {
    if (!token) return;
    setErrorMsg(null);
    try {
      await downloadImportTemplate(token, category, fmt);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Template download failed");
    }
  };

  const handleFileSelect = (file: File | null) => {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx") && !lower.endsWith(".xls")) {
      setErrorMsg("Unsupported file extension. Please upload a .xlsx, .xls, or .csv file.");
      return;
    }
    setErrorMsg(null);
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!token || !selectedCollegeId || !selectedFile) return;
    setBusy(true);
    setErrorMsg(null);
    setNoticeMsg(null);
    setUploadProgress(0);
    try {
      const createdJob = await uploadImportFile(token, selectedCollegeId, {
        category,
        file: selectedFile,
        duplicateStrategy,
        mappingProfileId: selectedMappingId || undefined,
        onProgress: setUploadProgress,
      });
      setJob(createdJob);
      setColumnMapping(createdJob.column_mapping_json || {});
      setValidation(null);
      setConfirmChecked(false);
      setStep(3);
      setNoticeMsg(
        `Parsed ${createdJob.total_rows} rows and ${createdJob.detected_headers.length} columns.`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "File upload failed");
    } finally {
      setBusy(false);
    }
  };

  const handleValidate = async () => {
    if (!token || !selectedCollegeId || !job) return;
    setBusy(true);
    setErrorMsg(null);
    setNoticeMsg(null);
    try {
      const result = await validateImportJob(token, selectedCollegeId, job.id, {
        column_mapping: columnMapping,
        duplicate_strategy: duplicateStrategy,
        save_profile_name: saveProfileName.trim() || undefined,
        set_as_default: setAsDefault,
      });
      setValidation(result);
      setStep(4);
      if (saveProfileName.trim()) {
        const updatedMappings = await fetchCollegeMappings(token, selectedCollegeId, category);
        setMappings(updatedMappings);
        setSaveProfileName("");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Validation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleErrorDownload = async (fmt: "csv" | "xlsx") => {
    if (!token || !selectedCollegeId || !job) return;
    try {
      await downloadImportErrorReport(token, selectedCollegeId, job.id, fmt);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error report download failed");
    }
  };

  const handleConfirmImport = async () => {
    if (!token || !selectedCollegeId || !job || !confirmChecked) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const executed = await confirmImportJob(token, selectedCollegeId, job.id, duplicateStrategy);
      setJob(executed);
      setStep(6);
      setNoticeMsg(
        executed.status === "PROCESSING"
          ? "Large file accepted for background worker execution."
          : "Import transaction completed successfully."
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Import execution failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async () => {
    if (!token || !selectedCollegeId || !job) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const rb = await rollbackImportJob(token, selectedCollegeId, job.id);
      const refreshed = await fetchImportJobStatus(token, selectedCollegeId, job.id);
      setJob(refreshed);
      setNoticeMsg(rb.message);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Rollback blocked");
    } finally {
      setBusy(false);
    }
  };

  const resetWizard = () => {
    setStep(1);
    setSelectedFile(null);
    setUploadProgress(0);
    setJob(null);
    setColumnMapping({});
    setValidation(null);
    setConfirmChecked(false);
    setErrorMsg(null);
    setNoticeMsg(null);
  };

  if (isLoading) {
    return <div className="text-sm text-[var(--text-secondary)]">Loading workspace...</div>;
  }

  if (!token) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Authentication Required</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <p className="text-[var(--text-secondary)]">
            Sign in with a College Admin, HOD, Network Engineer, or Super Admin account to manage
            bulk institutional data imports.
          </p>
          <Link href="/login">
            <Button variant="primary">Go to Sign In</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            {heading || activeCategoryMeta?.label || "Bulk Institutional Upload"}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            {activeCategoryMeta?.description ||
              "Upload Excel (.xlsx/.xls) or CSV spreadsheets with configurable column mappings, validation, transactions, and rollback."}
          </p>
        </div>
        {job && (
          <Button variant="outline" onClick={resetWizard} className="text-xs">
            Start New Import
          </Button>
        )}
      </div>

      {/* Stepper Header */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {STEPPER_STAGES.map((s) => {
          const active = step === s.id;
          const completed = step > s.id;
          return (
            <button
              key={s.id}
              type="button"
              disabled={s.id > step && !(s.id === 2 && selectedCollegeId)}
              onClick={() => {
                if (s.id <= step) setStep(s.id);
              }}
              className={`rounded-md border px-3 py-2 text-left text-xs transition-colors ${
                active
                  ? "border-sky-500 bg-sky-50/70 font-semibold text-sky-800 dark:bg-sky-950/40 dark:text-sky-200"
                  : completed
                    ? "border-emerald-300 bg-emerald-50/60 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200"
                    : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
              }`}
            >
              <div className="text-[10px] opacity-75">Step {s.id}</div>
              <div className="truncate">{s.title}</div>
            </button>
          );
        })}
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

      {/* Step 1: Select Category & Download Template */}
      {step === 1 && (
        <Card>
          <CardHeader>
            <CardTitle>Step 1 &amp; 2: Select Target College, Category, and Template</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Registered College</label>
                <select
                  value={selectedCollegeId}
                  onChange={(e) => setSelectedCollegeId(e.target.value)}
                  className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                >
                  {colleges.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.code})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium">Data Category</label>
                <select
                  value={category}
                  disabled={lockCategory}
                  onChange={(e) => setCategory(e.target.value as ImportCategory)}
                  className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm disabled:opacity-70"
                >
                  {categories.map((cat) => (
                    <option key={cat.category} value={cat.category}>
                      {cat.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {activeCategoryMeta && (
              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 p-4">
                <div className="mb-2 text-xs font-semibold">
                  Expected System Fields ({activeCategoryMeta.fields.length})
                </div>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {activeCategoryMeta.fields.map((f) => (
                    <div
                      key={f.key}
                      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-1 font-medium">
                        <span>{f.label}</span>
                        <Badge tone={f.required ? "warning" : "neutral"}>
                          {f.required ? "Required" : "Optional"}
                        </Badge>
                      </div>
                      <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        Column key: <code>{f.key}</code> · Example: <code>{f.example}</code>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" onClick={() => handleTemplateDownload("xlsx")}>
                  <FileSpreadsheet className="h-4 w-4" />
                  <span>Download Excel Template (.xlsx)</span>
                </Button>
                <Button variant="outline" onClick={() => handleTemplateDownload("csv")}>
                  <Download className="h-4 w-4" />
                  <span>Download CSV Template (.csv)</span>
                </Button>
              </div>
              <Button
                variant="primary"
                disabled={!selectedCollegeId}
                onClick={() => setStep(2)}
              >
                <span>Continue to Upload</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 2: Upload File */}
      {step === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Step 3 &amp; 4: Upload Spreadsheet (.xlsx, .xls, .csv)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Duplicate Handling Policy</label>
                <select
                  value={duplicateStrategy}
                  onChange={(e) => setDuplicateStrategy(e.target.value as DuplicateStrategy)}
                  className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                >
                  <option value="skip">Skip existing records (default — safest)</option>
                  <option value="update">Update matching existing records</option>
                  <option value="reject">Reject duplicate records as errors</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium">Saved College Mapping Profile</label>
                <select
                  value={selectedMappingId}
                  onChange={(e) => setSelectedMappingId(e.target.value)}
                  className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                >
                  <option value="">Auto-detect institutional column aliases</option>
                  {mappings.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.profile_name} {m.is_default ? "(Default)" : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>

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
              className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
                dragActive
                  ? "border-sky-500 bg-sky-50/50 dark:bg-sky-950/30"
                  : "border-[var(--border-subtle)] bg-[var(--bg-muted)]/30"
              }`}
            >
              <Upload className="mb-2 h-7 w-7 text-sky-600 dark:text-sky-400" />
              <p className="text-sm font-medium">
                {selectedFile ? selectedFile.name : "Drag & drop Excel (.xlsx, .xls) or CSV file here"}
              </p>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Max 10 MB · Formulas &amp; VBA macros are blocked automatically
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                className="hidden"
                onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
              />
              <Button
                variant="outline"
                className="mt-4"
                onClick={() => fileInputRef.current?.click()}
              >
                Browse Computer
              </Button>
            </div>

            {uploadProgress > 0 && (
              <div className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span>Upload Progress</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                  <div
                    className="h-full bg-sky-600 transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}

            <div className="flex justify-between">
              <Button variant="outline" onClick={() => setStep(1)}>
                Back
              </Button>
              <Button
                variant="primary"
                disabled={!selectedFile || busy}
                onClick={handleUpload}
              >
                <span>{busy ? "Uploading & Parsing..." : "Upload & Parse File"}</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 3: Column Mapping & Raw Data Preview */}
      {step === 3 && job && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Step 5–7: Automatic &amp; Manual Column Mapping</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {job.detected_headers.map((header) => (
                  <div
                    key={header}
                    className="rounded border border-[var(--border-subtle)] p-3 text-xs"
                  >
                    <div className="mb-1.5 font-medium">
                      Uploaded Column: <code>{header}</code>
                    </div>
                    <select
                      value={columnMapping[header] || ""}
                      onChange={(e) => {
                        const val = e.target.value;
                        setColumnMapping((prev) => {
                          const next = { ...prev };
                          if (val) next[header] = val;
                          else delete next[header];
                          return next;
                        });
                      }}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
                    >
                      <option value="">-- Ignore Column --</option>
                      {activeCategoryMeta?.fields.map((f) => (
                        <option key={f.key} value={f.key}>
                          {f.label} ({f.key}){f.required ? " *" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <div className="grid gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)]/30 p-3 md:grid-cols-2">
                <div className="space-y-1">
                  <label className="text-xs font-medium">
                    Save Mapping Profile for Future College Uploads (Optional)
                  </label>
                  <input
                    type="text"
                    value={saveProfileName}
                    onChange={(e) => setSaveProfileName(e.target.value)}
                    placeholder="e.g., ERP Export Format v2"
                    className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs"
                  />
                </div>
                <label className="flex items-center gap-2 self-end pb-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={setAsDefault}
                    onChange={(e) => setSetAsDefault(e.target.checked)}
                  />
                  <span>Set as default mapping for this college &amp; category</span>
                </label>
              </div>

              {job.preview_raw_rows.length > 0 && (
                <div>
                  <div className="mb-2 text-xs font-semibold">
                    Raw Uploaded Records Preview (First {job.preview_raw_rows.length} rows)
                  </div>
                  <div className="overflow-x-auto rounded border border-[var(--border-subtle)]">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--bg-muted)]">
                        <tr>
                          {job.detected_headers.map((h) => (
                            <th key={h} className="px-3 py-2 font-medium">
                              {h}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {job.preview_raw_rows.slice(0, 8).map((row, idx) => (
                          <tr key={idx} className="border-t border-[var(--border-subtle)]">
                            {job.detected_headers.map((h) => (
                              <td key={h} className="px-3 py-1.5 whitespace-nowrap">
                                {String(row[h] ?? "")}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="flex justify-between">
                <Button variant="outline" onClick={() => setStep(2)}>
                  Back
                </Button>
                <Button variant="primary" disabled={busy} onClick={handleValidate}>
                  <span>{busy ? "Validating..." : "Run Database & Conflict Validation"}</span>
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Step 4: Validation Results */}
      {step === 4 && validation && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Total Rows</div>
                <div className="mt-1 text-xl font-semibold">{validation.total_rows}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">New Creates</div>
                <div className="mt-1 text-xl font-semibold text-emerald-600">
                  {validation.create_count}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Planned Updates</div>
                <div className="mt-1 text-xl font-semibold text-sky-600">
                  {validation.update_count}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Duplicates Skipped</div>
                <div className="mt-1 text-xl font-semibold text-amber-600">
                  {validation.skip_count}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-[var(--text-secondary)]">Invalid Rows</div>
                <div className="mt-1 text-xl font-semibold text-rose-600">
                  {validation.invalid_rows}
                </div>
              </CardContent>
            </Card>
          </div>

          {validation.errors.length > 0 && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <CardTitle>Validation Errors &amp; Conflicts ({validation.errors.length})</CardTitle>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    className="text-xs"
                    onClick={() => handleErrorDownload("csv")}
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Error Report (.csv)</span>
                  </Button>
                  <Button
                    variant="outline"
                    className="text-xs"
                    onClick={() => handleErrorDownload("xlsx")}
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" />
                    <span>Error Report (.xlsx)</span>
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[var(--bg-muted)]">
                    <tr>
                      <th className="px-3 py-2">Row #</th>
                      <th className="px-3 py-2">Field</th>
                      <th className="px-3 py-2">Type</th>
                      <th className="px-3 py-2">Error Message</th>
                    </tr>
                  </thead>
                  <tbody>
                    {validation.errors.map((err) => (
                      <tr key={err.id} className="border-t border-[var(--border-subtle)]">
                        <td className="px-3 py-2 font-medium">{err.row_number}</td>
                        <td className="px-3 py-2">
                          <code>{err.field_name || "-"}</code>
                        </td>
                        <td className="px-3 py-2">
                          <Badge tone="danger">{err.error_code}</Badge>
                        </td>
                        <td className="px-3 py-2">{err.error_message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Step 8–13: Validated Row Preview</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[var(--bg-muted)]">
                  <tr>
                    <th className="px-3 py-2">Row #</th>
                    <th className="px-3 py-2">Action</th>
                    <th className="px-3 py-2">Mapped Summary</th>
                    <th className="px-3 py-2">Issues</th>
                  </tr>
                </thead>
                <tbody>
                  {validation.preview_rows.map((r) => (
                    <tr key={r.row_number} className="border-t border-[var(--border-subtle)]">
                      <td className="px-3 py-2">{r.row_number}</td>
                      <td className="px-3 py-2">
                        <Badge
                          tone={
                            r.planned_action === "error"
                              ? "danger"
                              : r.planned_action === "skip"
                                ? "warning"
                                : "success"
                          }
                        >
                          {r.planned_action.toUpperCase()}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px]">
                        {JSON.stringify(r.mapped_data)}
                      </td>
                      <td className="px-3 py-2 text-rose-600 dark:text-rose-400">
                        {r.errors.join("; ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="mt-4 flex justify-between">
                <Button variant="outline" onClick={() => setStep(3)}>
                  Adjust Mapping
                </Button>
                <Button
                  variant="primary"
                  disabled={validation.create_count + validation.update_count === 0}
                  onClick={() => setStep(5)}
                >
                  <span>Proceed to Confirmation</span>
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Step 5: Administrator Confirmation */}
      {step === 5 && validation && job && (
        <Card>
          <CardHeader>
            <CardTitle>Step 14–15: Administrator Confirmation Before Transaction</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 p-4 text-xs">
              <div>
                <strong>File:</strong> {job.original_filename}
              </div>
              <div>
                <strong>Category:</strong> {job.category} · <strong>Duplicate Policy:</strong>{" "}
                {duplicateStrategy}
              </div>
              <div className="mt-2">
                <strong>Planned Database Changes:</strong> {validation.create_count} records created,{" "}
                {validation.update_count} records updated, {validation.skip_count} skipped,{" "}
                {validation.invalid_rows} invalid rows excluded.
              </div>
            </div>

            <label className="flex items-start gap-2 text-xs">
              <input
                type="checkbox"
                checked={confirmChecked}
                onChange={(e) => setConfirmChecked(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                I confirm that I have reviewed the validation results and approve committing the valid
                records inside a college-scoped database transaction.
              </span>
            </label>

            <div className="flex justify-between">
              <Button variant="outline" onClick={() => setStep(4)}>
                Back to Validation
              </Button>
              <Button
                variant="primary"
                disabled={!confirmChecked || busy}
                onClick={handleConfirmImport}
              >
                <Save className="h-4 w-4" />
                <span>{busy ? "Committing Transaction..." : "Confirm & Import Valid Records"}</span>
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 6: Detailed Summary & Rollback */}
      {step === 6 && job && (
        <Card>
          <CardHeader>
            <CardTitle>Step 16: Import Execution Summary &amp; Safe Rollback</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <Badge
                tone={
                  job.status === "COMPLETED"
                    ? "success"
                    : job.status === "ROLLED_BACK"
                      ? "warning"
                      : "neutral"
                }
              >
                {job.status}
              </Badge>
              <span className="text-xs text-[var(--text-secondary)]">Job ID: {job.id}</span>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded border border-[var(--border-subtle)] p-3">
                <div className="text-xs text-[var(--text-secondary)]">Created</div>
                <div className="text-lg font-semibold text-emerald-600">{job.created_count}</div>
              </div>
              <div className="rounded border border-[var(--border-subtle)] p-3">
                <div className="text-xs text-[var(--text-secondary)]">Updated</div>
                <div className="text-lg font-semibold text-sky-600">{job.updated_count}</div>
              </div>
              <div className="rounded border border-[var(--border-subtle)] p-3">
                <div className="text-xs text-[var(--text-secondary)]">Skipped</div>
                <div className="text-lg font-semibold text-amber-600">{job.skipped_count}</div>
              </div>
              <div className="rounded border border-[var(--border-subtle)] p-3">
                <div className="text-xs text-[var(--text-secondary)]">Excluded Invalid</div>
                <div className="text-lg font-semibold text-rose-600">{job.failed_count}</div>
              </div>
            </div>

            <div className="flex flex-wrap justify-between gap-2 pt-2">
              <div className="flex gap-2">
                <Link href="/data-management/history">
                  <Button variant="outline">View Full Import History</Button>
                </Link>
                <Button variant="outline" onClick={resetWizard}>
                  Upload Another File
                </Button>
              </div>
              {job.rollback_available && job.status === "COMPLETED" && (
                <Button
                  variant="outline"
                  disabled={busy}
                  className="border-rose-300 text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300 dark:hover:bg-rose-950/40"
                  onClick={handleRollback}
                >
                  <RotateCcw className="h-4 w-4" />
                  <span>{busy ? "Rolling Back..." : "Rollback This Import Job"}</span>
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
