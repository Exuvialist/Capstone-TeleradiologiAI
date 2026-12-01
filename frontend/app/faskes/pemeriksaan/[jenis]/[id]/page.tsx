import { Suspense } from "react";
import { notFound } from "next/navigation";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchExamDetail } from "@/lib/api";
import DetailView from "./DetailView";

export const instant = false;

async function DetailContent({ jenis, id, examLabel }: { jenis: string; id: string; examLabel: string }) {
  const exam = await fetchExamDetail(id);
  if (!exam || exam.type !== jenis) notFound();
  return <DetailView exam={exam} examLabel={examLabel} href={`/faskes/pemeriksaan/${jenis}/${exam.id}`} />;
}

export default async function DetailPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/[id]">) {
  const { jenis, id } = await params;
  const type = examTypes.find((t) => t.slug === jenis);
  if (!type) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", type.label, `#${id}`]}>
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat detail pemeriksaan...</p>}>
        <DetailContent jenis={jenis} id={id} examLabel={type.label} />
      </Suspense>
    </PageShell>
  );
}
