import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function SubjectImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard initialCategory="subjects" lockCategory heading="Subject Bulk Import" />
    </AppShell>
  );
}
