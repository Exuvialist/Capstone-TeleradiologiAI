import { Suspense } from "react";
import { notFound } from "next/navigation";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchExamDetail } from "@/lib/api";
import Report from "./Report";

export const instant = false;

async function LaporanContent({ jenis, id, examLabel }: { jenis: string; id: string; examLabel: string }) {
  const exam = await fetchExamDetail(id);
  if (!exam || exam.type !== jenis || !exam.verifiedAt) notFound();
  return <Report exam={exam} examLabel={examLabel} />;
}

export default async function LaporanPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/[id]/laporan">) {
  const { jenis, id } = await params;
  const type = examTypes.find((t) => t.slug === jenis);
  if (!type) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", type.label, `#${id}`, "Laporan"]}>
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat laporan...</p>}>
        <LaporanContent jenis={jenis} id={id} examLabel={type.label} />
      </Suspense>
    </PageShell>
  );
}
