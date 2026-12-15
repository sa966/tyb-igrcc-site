import { DashboardDataProvider } from "@/contexts/dashboard-data-context";
import { DashboardClient } from "./DashboardClient";

export default function DashboardPage() {
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Africa/Lagos" }).format(new Date());
  return (
    <DashboardDataProvider>
      <DashboardClient today={today} />
    </DashboardDataProvider>
  );
}
