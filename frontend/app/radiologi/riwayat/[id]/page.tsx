import { Suspense } from "react";
import { notFound } from "next/navigation";
import PageShell from "@/components/PageShell";
import VerifyView from "@/components/VerifyView";
import { examTypes } from "@/data/mock";
import { fetchExamDetail } from "@/lib/api";

export const instant = false;

async function RiwayatDetailContent({ id }: { id: string }) {
  const exam = await fetchExamDetail(id);
  if (!exam) notFound();
  const { label } = examTypes.find((t) => t.slug === exam.type)!;
  return (
    <PageShell crumbs={["Riwayat", `${label} - #${exam.id}`]}>
      <VerifyView id={exam.id} />
    </PageShell>
  );
}

export default async function RiwayatDetailPage({ params }: PageProps<"/radiologi/riwayat/[id]">) {
  const { id } = await params;
  return (
    <Suspense fallback={<p className="p-5">Memuat detail riwayat...</p>}>
      <RiwayatDetailContent id={id} />
    </Suspense>
  );
}
