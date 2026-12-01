import { Suspense } from "react";
import { notFound } from "next/navigation";
import ExamTable from "@/components/ExamTable";
import ExamTabs from "@/components/ExamTabs";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchFaskesExams } from "@/lib/api";

export const instant = false;

async function DalamProsesContent({ slug }: { slug: string }) {
  const exams = await fetchFaskesExams(slug);
  return <ExamTable rows={exams.filter((e) => !e.verifiedAt)} pageSize={10} tools="sort" />;
}

export default async function DalamProsesPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/dalam-proses">) {
  const { jenis } = await params;
  const exam = examTypes.find((e) => e.slug === jenis);
  if (!exam) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", `${exam.label} - Dalam Proses`]}>
      <ExamTabs exam={exam} active="dalam-proses" />
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat daftar pemeriksaan...</p>}>
        <DalamProsesContent slug={exam.slug} />
      </Suspense>
    </PageShell>
  );
}
