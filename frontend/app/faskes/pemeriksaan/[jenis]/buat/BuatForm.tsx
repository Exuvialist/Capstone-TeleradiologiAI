"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Download, Image as ImageIcon, Info, Trash2, UploadCloud } from "react-feather";
import Button from "@/components/Button";
import { useDrafts } from "@/components/DraftProvider";
import { field, label } from "@/components/fieldStyles";
import Modal from "@/components/Modal";
import { formatExamId, type BackendExam } from "@/lib/mappers";

const panel = "rounded-lg border border-neutral-300 p-3";

type Props = { type: string; draftsHref: string };

function AnalysisModal({ progress, error, onClose }: { progress: number; error: string | null; onClose: () => void }) {
  return (
    <Modal title={error ? "Analisis Gagal" : "Menganalisis Citra"} onClose={error ? onClose : undefined}>
      {error ? (
        <>
          <p className="text-red-200">{error}</p>
          <div className="flex justify-end">
            <Button variant="neutral" onClick={onClose}>
              Tutup
            </Button>
          </div>
        </>
      ) : (
        <>
          <p>AI sedang menganalisis citra pasien. Mohon tunggu.</p>
          <div className="flex items-center gap-3">
            <div role="progressbar" aria-valuenow={progress} aria-label="Progres analisis" className="h-2 flex-1 overflow-hidden rounded-full bg-neutral-200">
              <div className="h-full rounded-full bg-neutral-800 transition-all duration-200" style={{ width: `${progress}%` }} />
            </div>
            <span className="w-10 text-right">{progress}%</span>
          </div>
        </>
      )}
    </Modal>
  );
}

export default function BuatForm({ type, draftsHref }: Props) {
  const router = useRouter();
  const { form, update, save, discard } = useDrafts(type);
  const { files, savedFiles } = form;
  const picker = useRef<HTMLInputElement>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [modalError, setModalError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);

  const addFiles = (list: FileList | null) => {
    const picked = Array.from(list ?? []);
    update({ files: [...files, ...picked] });
    setFormError(null);
  };

  const handleSaveDraft = async () => {
    setFormError(null);
    setSavingDraft(true);
    try {
      await save();
      router.push(draftsHref);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Gagal menyimpan draft");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleDiscardDraft = async () => {
    setFormError(null);
    await discard(true);
    router.push(draftsHref);
  };

  const handleAnalyze = async () => {
    setFormError(null);
    const totalFiles = files.length + savedFiles.length;
    if (totalFiles === 0) {
      setFormError("Unggah minimal 1 berkas citra medis terlebih dahulu.");
      return;
    }
    if (!form.medicalRecordNo.trim() || !form.patientName.trim()) {
      setFormError("ID Rekam Medis dan Nama Pasien wajib diisi.");
      return;
    }

    const day = form.day.trim().padStart(2, "0") || "01";
    const month = form.month.trim().padStart(2, "0") || "01";
    const year = form.year.trim().padStart(4, "20") || "2000";
    const birthDate = `${year}-${month}-${day}`;

    setModalError(null);
    setProgress(25);
    setAnalyzing(true);

    try {
      const fd = new FormData();
      const diseaseMap: Record<string, string> = {
        pneumonia: "pneumonia",
        "kanker-tulang": "bone_cancer",
        "tumor-otak": "brain_tumor",
      };
      fd.append("disease_type", diseaseMap[type] ?? "pneumonia");
      fd.append("medical_record_no", form.medicalRecordNo.trim());
      fd.append("patient_name", form.patientName.trim());
      fd.append("birth_date", birthDate);
      fd.append("gender", form.gender ?? "Laki-Laki");
      fd.append("symptoms", form.symptoms.trim() || "-");
      if (form.draftId) fd.append("draft_id", form.draftId);
      if (savedFiles.length > 0) {
        fd.append("existing_paths_json", JSON.stringify(savedFiles.map((s) => s.path)));
      }
      for (const file of files) {
        fd.append("files", file);
      }

      const uploadRes = await fetch("/api/backend/examinations/upload", { method: "POST", body: fd });
      const uploadBody = await uploadRes.json().catch(() => ({}));
      if (!uploadRes.ok) {
        throw new Error(typeof uploadBody.detail === "string" ? uploadBody.detail : "Gagal mengunggah citra medis");
      }

      setProgress(65);
      const created = uploadBody as BackendExam;

      const analyzeRes = await fetch(`/api/backend/examinations/${created.id}/analyze`, { method: "POST" });
      const analyzeBody = await analyzeRes.json().catch(() => ({}));
      if (!analyzeRes.ok) {
        throw new Error(typeof analyzeBody.detail === "string" ? analyzeBody.detail : "Gagal menjalankan analisis AI");
      }

      setProgress(100);
      await discard(false);
      setAnalyzing(false);
      const code = formatExamId(created.id, type);
      router.push(`/faskes/pemeriksaan/${type}/${code}`);
      router.refresh();
    } catch (e) {
      setModalError(e instanceof Error ? e.message : "Terjadi kesalahan saat menganalisis citra");
    }
  };

  const hasAnyFile = files.length > 0 || savedFiles.length > 0;

  return (
    <>
      <div className="mt-2 grid grid-cols-1 gap-4.5 @2xl:grid-cols-2">
        <section className="flex flex-col gap-1.5">
          <h2 className="font-bold">Data Pasien</h2>
          <div className={`${panel} flex flex-col gap-3`}>
            <label className="flex flex-col gap-1">
              <span className={label}>ID Rekam Medis</span>
              <input
                placeholder="ID Rekam Medis"
                value={form.medicalRecordNo}
                onChange={(e) => update({ medicalRecordNo: e.target.value })}
                className={field}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className={label}>Nama Pasien</span>
              <input placeholder="Nama Pasien" value={form.patientName} onChange={(e) => update({ patientName: e.target.value })} className={field} />
            </label>
            <div className="flex flex-col gap-1">
              <span className={label}>Tanggal Lahir</span>
              <div className="flex items-center gap-1">
                <input
                  aria-label="Tanggal"
                  placeholder="01"
                  maxLength={2}
                  inputMode="numeric"
                  value={form.day}
                  onChange={(e) => update({ day: e.target.value })}
                  className={`${field} w-[37px] text-center`}
                />
                <span className="w-[7px] text-center">/</span>
                <input
                  aria-label="Bulan"
                  placeholder="05"
                  maxLength={2}
                  inputMode="numeric"
                  value={form.month}
                  onChange={(e) => update({ month: e.target.value })}
                  className={`${field} w-[37px] text-center`}
                />
                <span className="w-[7px] text-center">/</span>
                <input
                  aria-label="Tahun"
                  placeholder="2000"
                  maxLength={4}
                  inputMode="numeric"
                  value={form.year}
                  onChange={(e) => update({ year: e.target.value })}
                  className={`${field} w-[53px] text-center`}
                />
              </div>
            </div>
            <div className="flex flex-col gap-1">
              <span className={label}>Jenis Kelamin</span>
              <div className="flex gap-2">
                {["Laki-Laki", "Perempuan"].map((option) => (
                  <Button
                    key={option}
                    variant={form.gender === option ? "neutral" : "outline"}
                    aria-pressed={form.gender === option}
                    onClick={() => update({ gender: option })}
                  >
                    {option}
                  </Button>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <h2 className="font-bold">Upload Citra</h2>
            <Info className="size-5" />
          </div>
          <input
            ref={picker}
            type="file"
            multiple
            accept=".txt,.docx,.pdf,.jpeg,.jpg,.png,.bmp,.xlsx"
            hidden
            onChange={(e) => {
              addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          {!hasAnyFile ? (
            <div className={`${panel} flex flex-1`}>
              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  addFiles(e.dataTransfer.files);
                }}
                className="flex flex-1 flex-col items-center justify-center gap-2 rounded-md border border-dashed border-neutral-300 bg-neutral-200/30 text-center"
              >
                <UploadCloud className="size-7" />
                <div>
                  <p className="font-bold">Pilih file atau tarik &amp; lepas di sini</p>
                  <p className="-mt-0.5">txt, docx, pdf, jpeg, png, xlsx - Max. 50MB</p>
                </div>
                <Button variant="outline" onClick={() => picker.current?.click()}>
                  Cari File
                </Button>
              </div>
            </div>
          ) : (
            <div className={`${panel} flex flex-1 flex-col items-end justify-between gap-3`}>
              <ul className="flex w-full flex-col gap-3">
                {savedFiles.map((sf, i) => (
                  <li key={`saved-${i}`} className="flex items-center gap-3">
                    <div className="flex min-w-0 flex-1 items-center justify-between gap-2.5 rounded-md border border-neutral-400 p-[7px]">
                      <span className="flex min-w-0 items-center gap-2">
                        <ImageIcon className="size-5 shrink-0" />
                        <span className="truncate">{sf.name}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2.5 text-b4">
                        {Math.round(sf.size / 1024)} KB
                        {sf.url && (
                          <a href={sf.url} download={sf.name} aria-label={`Unduh ${sf.name}`}>
                            <Download className="size-5" />
                          </a>
                        )}
                      </span>
                    </div>
                    <button
                      type="button"
                      aria-label={`Hapus ${sf.name}`}
                      onClick={() => update({ savedFiles: savedFiles.filter((_, j) => j !== i) })}
                      className="cursor-pointer rounded-md border border-red-alpha-10 bg-red-alpha-10 p-[7px] text-red-100"
                    >
                      <Trash2 className="size-5" />
                    </button>
                  </li>
                ))}
                {files.map((file, i) => (
                  <li key={`new-${i}`} className="flex items-center gap-3">
                    <div className="flex min-w-0 flex-1 items-center justify-between gap-2.5 rounded-md border border-neutral-400 p-[7px]">
                      <span className="flex min-w-0 items-center gap-2">
                        <ImageIcon className="size-5 shrink-0" />
                        <span className="truncate">{file.name}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2.5 text-b4">
                        {Math.round(file.size / 1024)} KB
                        <Download className="size-5" />
                      </span>
                    </div>
                    <button
                      type="button"
                      aria-label={`Hapus ${file.name}`}
                      onClick={() => update({ files: files.filter((_, j) => j !== i) })}
                      className="cursor-pointer rounded-md border border-red-alpha-10 bg-red-alpha-10 p-[7px] text-red-100"
                    >
                      <Trash2 className="size-5" />
                    </button>
                  </li>
                ))}
              </ul>
              <Button variant="outline" onClick={() => picker.current?.click()}>
                Cari File Tambahan
              </Button>
            </div>
          )}
        </section>
      </div>

      <label className="mt-4.5 mb-4 flex flex-col gap-1">
        <span className={label}>Gejala Klinis</span>
        <textarea
          placeholder="Gejala Klinis"
          value={form.symptoms}
          onChange={(e) => update({ symptoms: e.target.value })}
          className={`${field} h-40 resize-none`}
        />
      </label>

      {formError && (
        <p role="alert" className="mb-3 text-b4 font-bold text-red-200">
          {formError}
        </p>
      )}

      <div className="sticky bottom-5 mt-auto flex justify-end gap-[9px]">
        {form.draftId && (
          <Button
            variant="outline"
            onClick={handleDiscardDraft}
            className="flex-1 justify-center text-red-200! @md:w-[188px] @md:flex-none"
          >
            Hapus Draft
          </Button>
        )}
        <Button
          variant="outline"
          disabled={savingDraft}
          onClick={handleSaveDraft}
          className="flex-1 justify-center @md:w-[188px] @md:flex-none"
        >
          {savingDraft ? "Menyimpan..." : "Simpan Draft"}
        </Button>
        <Button
          variant="neutral"
          disabled={analyzing}
          onClick={handleAnalyze}
          className="flex-1 justify-center @md:w-[188px] @md:flex-none"
        >
          Mulai Analisis
        </Button>
      </div>

      {analyzing && (
        <AnalysisModal
          progress={progress}
          error={modalError}
          onClose={() => {
            setAnalyzing(false);
            setModalError(null);
          }}
        />
      )}
    </>
  );
}
