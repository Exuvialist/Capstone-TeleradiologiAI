import { Suspense } from "react";
import ExamTable from "@/components/ExamTable";
import PageShell from "@/components/PageShell";
import { fetchFaskesExams } from "@/lib/api";

async function RiwayatContent() {
  const exams = await fetchFaskesExams();
  return <ExamTable rows={exams.filter((e) => e.verifiedAt)} pageSize={13} typeBar tools="filters" />;
}

export default function FaskesRiwayatPage() {
  return (
    <PageShell crumbs={["Riwayat"]}>
      <h1 className="text-b1 font-bold">Riwayat Kasus Terverifikasi</h1>
      <hr className="mt-2.5 mb-[11px] border-neutral-300" />
      <Suspense fallback={<p className="py-6 text-neutral-400">Memuat riwayat...</p>}>
        <RiwayatContent />
      </Suspense>
    </PageShell>
  );
}
