import { examTypes, type Exam } from "@/data/mock";

export type RadiologistOption = {
  id: number;
  name: string;
  email: string;
  experience: number;
  pending: number;
};

export type BackendDraftFile = {
  name: string;
  size: number;
  path: string;
  url?: string | null;
};

export type BackendDraft = {
  id: number;
  created_by: number;
  disease_type: string;
  medical_record_no: string;
  patient_name: string;
  birth_day: string;
  birth_month: string;
  birth_year: string;
  gender: string | null;
  symptoms: string;
  files: BackendDraftFile[];
  saved_at: string;
};

export type BackendExam = {
  id: number;
  disease_type: "pneumonia" | "bone_cancer" | "brain_tumor";
  medical_record_no?: string;
  patient_name?: string;
  birth_date?: string;
  gender?: string;
  symptoms?: string;
  assignment_mode?: string | null;
  image_path: string;
  images?: string[];
  status: "uploaded" | "analyzed" | "verified" | "finalized";
  uploaded_by: number;
  uploader_name?: string | null;
  assigned_radiologist_id?: number | null;
  assigned_radiologist_name?: string | null;
  created_at: string;
  assigned_at?: string | null;
  // Field rata pada ExaminationListItem
  predicted_result?: "positive" | "negative" | null;
  ai_probability?: number | null;
  ai_inference_ms?: number | null;
  final_result?: "positive" | "negative" | null;
  decision?: "accept" | "reject" | "modify" | null;
  notes?: string | null;
  verified_at?: string | null;
  // Field bersarang pada ExaminationDetailOut
  ai_prediction?: {
    predicted_result: "positive" | "negative";
    probability: number;
    inference_ms: number;
    model_version: string;
  } | null;
  verification?: {
    decision: "accept" | "reject" | "modify";
    final_result: "positive" | "negative";
    notes: string;
    verified_at: string;
    radiologist_name?: string | null;
  } | null;
};

const SLUG_TO_BACKEND: Record<string, BackendExam["disease_type"]> = {
  pneumonia: "pneumonia",
  "kanker-tulang": "bone_cancer",
  "tumor-otak": "brain_tumor",
};

const BACKEND_TO_SLUG: Record<string, string> = {
  pneumonia: "pneumonia",
  bone_cancer: "kanker-tulang",
  brain_tumor: "tumor-otak",
};

export function slugToBackendDisease(slug: string): BackendExam["disease_type"] {
  return SLUG_TO_BACKEND[slug] ?? "pneumonia";
}

export function backendDiseaseToSlug(disease: string): string {
  return BACKEND_TO_SLUG[disease] ?? disease;
}

export function formatExamId(numericId: number, diseaseOrSlug: string): string {
  const slug = backendDiseaseToSlug(diseaseOrSlug);
  const prefix = examTypes.find((t) => t.slug === slug)?.prefix ?? "EX";
  return `${prefix}-${String(numericId).padStart(4, "0")}`;
}

export function parseExamId(idOrCode: string): number {
  const cleaned = decodeURIComponent(idOrCode).trim();
  const match = cleaned.match(/(\d+)$/);
  return match ? Number.parseInt(match[1], 10) : Number.NaN;
}

export function mapBackendExamToUi(raw: BackendExam): Exam {
  const slug = backendDiseaseToSlug(raw.disease_type);
  const predicted = raw.ai_prediction?.predicted_result ?? raw.predicted_result ?? "negative";
  const probability = raw.ai_prediction?.probability ?? raw.ai_probability ?? 0;
  const verifResult = raw.verification?.final_result ?? raw.final_result ?? null;
  const verifAt = raw.verification?.verified_at ?? raw.verified_at ?? null;
  const verifNote = raw.verification?.notes ?? raw.notes ?? null;
  const radiologistName = raw.verification?.radiologist_name ?? raw.assigned_radiologist_name ?? null;
  const isVerified = verifAt !== null || raw.status === "verified" || raw.status === "finalized";
  const autoAssigned = raw.assignment_mode === "automatic";

  const images =
    raw.images && raw.images.length > 0
      ? raw.images
      : raw.image_path
        ? [raw.image_path]
        : ["/sample/xray.jpg"];

  return {
    id: formatExamId(raw.id, slug),
    medicalRecordNo: raw.medical_record_no || "-",
    patientName: raw.patient_name || "-",
    faskes: raw.uploader_name || "Faskes 3T",
    type: slug,
    aiPositive: predicted === "positive",
    aiScore: Math.round(probability * 100),
    // Aturan Figma Desktop-6: jika auto-assigned dan belum diverifikasi, faskes tidak melihat nama dokter
    radiologist: autoAssigned && !isVerified ? null : radiologistName,
    autoAssigned,
    submittedAt: raw.created_at.slice(0, 10),
    verifiedAt: verifAt ? verifAt.slice(0, 10) : null,
    verdictPositive: verifResult ? verifResult === "positive" : null,
    note: verifNote,
    birthDate: raw.birth_date || "2000-01-01",
    gender: raw.gender === "Perempuan" ? "Perempuan" : "Laki-Laki",
    symptoms: raw.symptoms || "-",
    images,
  };
}
