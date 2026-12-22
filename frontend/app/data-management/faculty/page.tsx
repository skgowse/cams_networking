import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function FacultyImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard initialCategory="faculty" lockCategory heading="Faculty Bulk Import" />
    </AppShell>
  );
}
