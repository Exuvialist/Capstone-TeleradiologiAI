import { cookies } from "next/headers";
import type { Exam } from "@/data/mock";
import {
  mapBackendExamToUi,
  parseExamId,
  slugToBackendDisease,
  type BackendExam,
  type RadiologistOption,
} from "./mappers";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export async function getAccessToken(): Promise<string | null> {
  const store = await cookies();
  return store.get("access_token")?.value ?? null;
}

export async function backendServerFetch<T>(path: string, init?: RequestInit): Promise<T | null> {
  const token = await getAccessToken();
  if (!token) return null;

  const res = await fetch(`${BACKEND_URL}/api/v1${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) return null;
  return (await res.json()) as T;
}

export async function fetchFaskesExams(diseaseSlug?: string): Promise<Exam[]> {
  const qs = diseaseSlug ? `?disease_filter=${encodeURIComponent(slugToBackendDisease(diseaseSlug))}` : "";
  const data = await backendServerFetch<BackendExam[]>(`/examinations/${qs}`);
  return (data ?? []).map(mapBackendExamToUi);
}

export async function fetchRadiologistWorklist(): Promise<Exam[]> {
  const data = await backendServerFetch<BackendExam[]>("/radiologist/worklist");
  return (data ?? []).map(mapBackendExamToUi);
}

export async function fetchExamDetail(idOrCode: string): Promise<Exam | null> {
  const numericId = parseExamId(idOrCode);
  if (!Number.isFinite(numericId)) return null;
  const data = await backendServerFetch<BackendExam>(`/examinations/${numericId}`);
  return data ? mapBackendExamToUi(data) : null;
}

export async function fetchRadiologists(): Promise<RadiologistOption[]> {
  const data = await backendServerFetch<
    { id: number; name: string; email: string; experience_years: number; pending_queue_count: number }[]
  >("/auth/radiologists");

  return (data ?? []).map((r) => ({
    id: r.id,
    name: r.name,
    email: r.email,
    experience: r.experience_years ?? 1,
    pending: r.pending_queue_count ?? 0,
  }));
}
