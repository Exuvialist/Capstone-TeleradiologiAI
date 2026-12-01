import { Suspense } from "react";
import { notFound } from "next/navigation";
import Analytics from "@/components/Analytics";
import ExamTabs from "@/components/ExamTabs";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchFaskesExams } from "@/lib/api";

export const instant = false;

async function StatistikaContent({ jenis }: { jenis: string }) {
  const exams = await fetchFaskesExams(jenis);
  const initialTo = new Date().toISOString().slice(0, 10);
  return <Analytics variant="statistika" jenis={jenis} exams={exams} initialTo={initialTo} />;
}

export default async function StatistikaPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/statistika">) {
  const { jenis } = await params;
  const exam = examTypes.find((e) => e.slug === jenis);
  if (!exam) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", `${exam.label} - Statistika`]}>
      <ExamTabs exam={exam} active="statistika" />
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat statistika...</p>}>
        <StatistikaContent jenis={exam.slug} />
      </Suspense>
    </PageShell>
  );
}
