import { Suspense } from "react";
import Analytics from "@/components/Analytics";
import PageShell from "@/components/PageShell";
import { fetchFaskesExams } from "@/lib/api";

async function FaskesDashboardContent() {
  const exams = await fetchFaskesExams();
  const initialTo = new Date().toISOString().slice(0, 10);
  return <Analytics variant="faskes" exams={exams} initialTo={initialTo} />;
}

export default function FaskesDashboardPage() {
  return (
    <PageShell crumbs={["Dashboard"]}>
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat data analitik...</p>}>
        <FaskesDashboardContent />
      </Suspense>
    </PageShell>
  );
}
