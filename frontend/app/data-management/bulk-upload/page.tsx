import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function BulkUploadPage() {
  return (
    <AppShell>
      <ImportStepperWizard initialCategory="departments" heading="Bulk Data Upload" />
    </AppShell>
  );
}
