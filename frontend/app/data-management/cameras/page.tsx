import { AppShell } from "@/components/app-shell";
import { ImportStepperWizard } from "@/components/data-management/import-stepper-wizard";

export default function CameraInventoryImportPage() {
  return (
    <AppShell>
      <ImportStepperWizard
        initialCategory="cameras"
        lockCategory
        heading="Camera Inventory Import"
      />
    </AppShell>
  );
}
