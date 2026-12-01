"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAssignments } from "@/components/AssignmentProvider";
import BackButton from "@/components/BackButton";
import Button from "@/components/Button";
import { InfoBox, InfoRow } from "@/components/InfoBox";
import Modal from "@/components/Modal";
import SearchSort from "@/components/SearchSort";
import type { Exam } from "@/data/mock";
import { parseExamId, type RadiologistOption } from "@/lib/mappers";

const sorts = [
  { label: "Kasus paling sedikit", compare: (a: RadiologistOption, b: RadiologistOption) => a.pending - b.pending },
  { label: "Pengalaman terlama", compare: (a: RadiologistOption, b: RadiologistOption) => b.experience - a.experience },
  { label: "Nama A–Z", compare: (a: RadiologistOption, b: RadiologistOption) => a.name.localeCompare(b.name) },
];

const filled = "rounded-md border border-primary-300 bg-primary-100 p-[7px]";

export default function AssignView({
  exam,
  examLabel,
  detailHref,
  radiologists,
}: {
  exam: Exam;
  examLabel: string;
  detailHref: string;
  radiologists: RadiologistOption[];
}) {
  const router = useRouter();
  const { assign } = useAssignments();
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState(0);
  const [confirming, setConfirming] = useState<RadiologistOption | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const doctors = [...radiologists]
    .filter((d) => d.name.toLowerCase().includes(query.toLowerCase()))
    .sort(sorts[sort].compare);

  const handleConfirm = async () => {
    if (!confirming) return;
    setError(null);
    setSubmitting(true);
    try {
      const numericId = parseExamId(exam.id);
      const res = await fetch(`/api/backend/examinations/${numericId}/assign`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "manual", radiologist_id: confirming.id }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(typeof body.detail === "string" ? body.detail : "Gagal melakukan Manual Assignment");
      }
      assign(exam.id, confirming.name);
      setConfirming(null);
      router.push(detailHref);
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gagal menugaskan dokter");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-4">
        <BackButton />
        <h1 className="text-b1 font-bold">Manual Assignment</h1>
      </div>

      <div className="mt-5 grid grid-cols-1 items-start gap-4.5 @3xl:grid-cols-[519fr_537fr] rounded-lg border border-neutral-300 p-3">
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1">
            <span className="text-b4 font-bold">ID Rekam Medis</span>
            <span className={filled}>{exam.medicalRecordNo}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-b4 font-bold">Nama Pasien</span>
            <span className={filled}>{exam.patientName}</span>
          </div>
        </div>
        <InfoBox>
          <InfoRow label="Status">Menunggu Verifikasi</InfoRow>
          <InfoRow label="Hasil Analisis AI">
            {exam.aiPositive ? examLabel : `Bukan ${examLabel}`} | {exam.aiScore}%
          </InfoRow>
        </InfoBox>
      </div>

      <div className="mt-5">
        <SearchSort
          searchLabel="Cari nama dokter"
          query={query}
          onQuery={setQuery}
          sorts={sorts.map((s) => s.label)}
          sort={sort}
          onSort={setSort}
        />
      </div>

      <div className="grid grid-cols-1 gap-[19px] @xl:grid-cols-2 @4xl:grid-cols-3">
        {doctors.map((doctor) => (
          <div key={doctor.id} className="flex h-[192px] flex-col items-end justify-between rounded-lg border border-neutral-300 p-3">
            <div className="flex w-full flex-col gap-3">
              <span className="text-b2 font-bold">{doctor.name}</span>
              <div className="-mb-px h-px bg-neutral-300" />
              <div className="flex flex-col gap-2">
                <span className="flex gap-4">
                  <span className="w-[175px]">Pengalaman Radiologi</span>
                  {doctor.experience} Tahun
                </span>
                <span className="flex gap-4">
                  <span className="w-[175px]">Jumlah Perlu Diverifikasi</span>
                  {doctor.pending} Kasus
                </span>
              </div>
            </div>
            <Button variant="neutral" onClick={() => setConfirming(doctor)}>
              Assign
            </Button>
          </div>
        ))}
      </div>

      {confirming && (
        <Modal title="Konfirmasi Assignment" onClose={() => !submitting && setConfirming(null)}>
          <p>
            Assign kasus <span className="font-bold">#{exam.id}</span> ({exam.patientName}) ke{" "}
            <span className="font-bold">{confirming.name}</span>?
          </p>
          {error && (
            <p role="alert" className="text-b4 font-bold text-red-200">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="outline" disabled={submitting} onClick={() => setConfirming(null)}>
              Batal
            </Button>
            <Button variant="neutral" disabled={submitting} onClick={handleConfirm}>
              {submitting ? "Menugaskan..." : "Assign"}
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
