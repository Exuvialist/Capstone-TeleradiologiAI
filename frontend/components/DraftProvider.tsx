"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { backendDiseaseToSlug, slugToBackendDisease, type BackendDraft, type BackendDraftFile } from "@/lib/mappers";

export type DraftForm = {
  medicalRecordNo: string;
  patientName: string;
  day: string;
  month: string;
  year: string;
  gender: string | null;
  symptoms: string;
  files: File[];
  savedFiles: BackendDraftFile[];
};

export type Draft = DraftForm & { id: string; type: string; savedAt: Date };
type OpenForm = DraftForm & { draftId: string | null };

const emptyForm: OpenForm = {
  medicalRecordNo: "",
  patientName: "",
  day: "",
  month: "",
  year: "",
  gender: null,
  symptoms: "",
  files: [],
  savedFiles: [],
  draftId: null,
};

function mapDraft(d: BackendDraft): Draft {
  return {
    id: String(d.id),
    type: backendDiseaseToSlug(d.disease_type),
    medicalRecordNo: d.medical_record_no || "",
    patientName: d.patient_name || "",
    day: d.birth_day || "",
    month: d.birth_month || "",
    year: d.birth_year || "",
    gender: d.gender ?? null,
    symptoms: d.symptoms || "",
    files: [],
    savedFiles: d.files ?? [],
    savedAt: new Date(d.saved_at),
  };
}

const DraftContext = createContext<{
  drafts: Draft[];
  loading: boolean;
  forms: Record<string, OpenForm>;
  setForms: (update: (forms: Record<string, OpenForm>) => Record<string, OpenForm>) => void;
  setDrafts: (update: (drafts: Draft[]) => Draft[]) => void;
  refreshDrafts: () => Promise<void>;
}>({
  drafts: [],
  loading: true,
  forms: {},
  setForms: () => {},
  setDrafts: () => {},
  refreshDrafts: async () => {},
});

export function DraftProvider({ children }: { children: ReactNode }) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [forms, setForms] = useState<Record<string, OpenForm>>({});

  const refreshDrafts = useCallback(async () => {
    try {
      const res = await fetch("/api/backend/drafts", { cache: "no-store" });
      if (res.ok) {
        const list = (await res.json()) as BackendDraft[];
        setDrafts(list.map(mapDraft));
      }
    } catch {
      // Abaikan jika gagal sementara
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/backend/drafts", { cache: "no-store" })
      .then((res) => (res.ok ? (res.json() as Promise<BackendDraft[]>) : null))
      .then((list) => {
        if (!cancelled && list) setDrafts(list.map(mapDraft));
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <DraftContext value={{ drafts, loading, forms, setForms, setDrafts, refreshDrafts }}>
      {children}
    </DraftContext>
  );
}

export function useDrafts(type: string) {
  const { drafts, loading, forms, setForms, setDrafts, refreshDrafts } = useContext(DraftContext);
  const form = forms[type] ?? emptyForm;
  const reset = () => setForms((all) => ({ ...all, [type]: emptyForm }));

  return {
    form,
    loading,
    drafts: drafts.filter((d) => d.type === type),
    update: (patch: Partial<DraftForm>) =>
      setForms((all) => ({ ...all, [type]: { ...(all[type] ?? emptyForm), ...patch } })),
    save: async () => {
      const fd = new FormData();
      fd.append("disease_type", slugToBackendDisease(type));
      fd.append("medical_record_no", form.medicalRecordNo);
      fd.append("patient_name", form.patientName);
      fd.append("birth_day", form.day);
      fd.append("birth_month", form.month);
      fd.append("birth_year", form.year);
      if (form.gender) fd.append("gender", form.gender);
      fd.append("symptoms", form.symptoms);
      fd.append("existing_files_json", JSON.stringify(form.savedFiles));
      for (const file of form.files) {
        fd.append("files", file);
      }

      const url = form.draftId ? `/api/backend/drafts/${form.draftId}` : "/api/backend/drafts";
      const method = form.draftId ? "PUT" : "POST";
      const res = await fetch(url, { method, body: fd });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(typeof err.detail === "string" ? err.detail : "Gagal menyimpan draft");
      }
      const saved = mapDraft((await res.json()) as BackendDraft);
      setDrafts((all) => [saved, ...all.filter((d) => d.id !== saved.id)]);
      reset();
    },
    open: (draft: Draft) => setForms((all) => ({ ...all, [type]: { ...draft, draftId: draft.id } })),
    discard: async (deleteOnServer = true) => {
      if (deleteOnServer && form.draftId) {
        await fetch(`/api/backend/drafts/${form.draftId}`, { method: "DELETE" }).catch(() => {});
        setDrafts((all) => all.filter((d) => d.id !== form.draftId));
      } else if (form.draftId) {
        setDrafts((all) => all.filter((d) => d.id !== form.draftId));
      }
      reset();
    },
    refreshDrafts,
  };
}
