import { Suspense } from "react";
import { notFound } from "next/navigation";
import ExamTable from "@/components/ExamTable";
import ExamTabs from "@/components/ExamTabs";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchFaskesExams } from "@/lib/api";

export const instant = false;

async function TerverifikasiContent({ slug }: { slug: string }) {
  const exams = await fetchFaskesExams(slug);
  return <ExamTable rows={exams.filter((e) => e.verifiedAt)} pageSize={10} tools="sort" />;
}

export default async function TerverifikasiPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/terverifikasi">) {
  const { jenis } = await params;
  const exam = examTypes.find((e) => e.slug === jenis);
  if (!exam) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", `${exam.label} - Terverifikasi`]}>
      <ExamTabs exam={exam} active="terverifikasi" />
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat daftar terverifikasi...</p>}>
        <TerverifikasiContent slug={exam.slug} />
      </Suspense>
    </PageShell>
  );
}
