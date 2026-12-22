import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function ClassroomImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard
        initialCategory="classrooms"
        lockCategory
        heading="Classroom Bulk Import"
      />
    </AppShell>
  );
}
