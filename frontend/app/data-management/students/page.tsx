import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function StudentImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard initialCategory="students" lockCategory heading="Student Bulk Import" />
    </AppShell>
  );
}
