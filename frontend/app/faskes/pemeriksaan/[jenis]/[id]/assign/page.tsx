import { Suspense } from "react";
import { notFound } from "next/navigation";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import { fetchExamDetail, fetchRadiologists } from "@/lib/api";
import AssignView from "./AssignView";

export const instant = false;

async function AssignContent({ jenis, id, examLabel }: { jenis: string; id: string; examLabel: string }) {
  const [exam, radiologists] = await Promise.all([fetchExamDetail(id), fetchRadiologists()]);
  if (!exam || exam.type !== jenis) notFound();
  return <AssignView exam={exam} examLabel={examLabel} detailHref={`/faskes/pemeriksaan/${jenis}/${exam.id}`} radiologists={radiologists} />;
}

export default async function AssignPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/[id]/assign">) {
  const { jenis, id } = await params;
  const type = examTypes.find((t) => t.slug === jenis);
  if (!type) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", type.label, `#${id}`]}>
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat daftar dokter radiologi...</p>}>
        <AssignContent jenis={jenis} id={id} examLabel={type.label} />
      </Suspense>
    </PageShell>
  );
}
