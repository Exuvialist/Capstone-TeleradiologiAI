import { notFound } from "next/navigation";
import ExamTabs from "@/components/ExamTabs";
import PageShell from "@/components/PageShell";
import { examTypes } from "@/data/mock";
import BuatForm from "./BuatForm";

export const instant = false;

export default async function BuatPage({ params }: PageProps<"/faskes/pemeriksaan/[jenis]/buat">) {
  const { jenis } = await params;
  const exam = examTypes.find((e) => e.slug === jenis);
  if (!exam) notFound();

  return (
    <PageShell crumbs={["Detail Pemeriksaan", `${exam.label} - Buat Pemeriksaan`]}>
      <div className="flex min-h-[calc(100vh-104px)] flex-col">
        <ExamTabs exam={exam} active="buat" />
        <BuatForm type={exam.slug} draftsHref={`/faskes/pemeriksaan/${exam.slug}/drafts`} />
      </div>
    </PageShell>
  );
}
