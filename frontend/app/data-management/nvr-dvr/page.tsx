import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function NvrDvrInventoryImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard
        initialCategory="nvr_dvrs"
        lockCategory
        heading="NVR / DVR Inventory Import"
      />
    </AppShell>
  );
}
