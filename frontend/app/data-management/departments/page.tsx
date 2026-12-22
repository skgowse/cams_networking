import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function DepartmentImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard
        initialCategory="departments"
        lockCategory
        heading="Department Bulk Import"
      />
    </AppShell>
  );
}
