import { Suspense } from "react";
import { connection } from "next/server";
import DokterDashboard from "./DokterDashboard";

async function DashboardContent() {
  await connection();
  const initialToday = new Date().toISOString().slice(0, 10);
  return <DokterDashboard initialToday={initialToday} />;
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<p style={{ padding: 20 }}>Memuat dashboard...</p>}>
      <DashboardContent />
    </Suspense>
  );
}
