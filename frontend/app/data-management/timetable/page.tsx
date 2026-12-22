import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function TimetableImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard
        initialCategory="timetable"
        lockCategory
        heading="Timetable Bulk Import"
      />
    </AppShell>
  );
}
