"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import type { Exam } from "@/data/mock";
import { mapBackendExamToUi, parseExamId, type BackendExam } from "@/lib/mappers";

type VerifyPayload = {
  decision: "accept" | "reject" | "modify";
  finalResult: boolean;
  notes: string;
};

const VerificationContext = createContext<{
  exams: Exam[];
  loading: boolean;
  refresh: () => Promise<void>;
  verify: (examId: string, payload: VerifyPayload) => Promise<void>;
}>({
  exams: [],
  loading: true,
  refresh: async () => {},
  verify: async () => {},
});

export function VerificationProvider({ children }: { children: ReactNode }) {
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const res = await fetch("/api/backend/radiologist/worklist", { cache: "no-store" });
      if (res.ok) {
        const list = (await res.json()) as BackendExam[];
        setExams(list.map(mapBackendExamToUi));
      }
    } catch {
      // Abaikan gangguan sementara
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/backend/radiologist/worklist", { cache: "no-store" })
      .then((res) => (res.ok ? (res.json() as Promise<BackendExam[]>) : null))
      .then((list) => {
        if (!cancelled && list) setExams(list.map(mapBackendExamToUi));
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const verify = useCallback(async (examId: string, payload: VerifyPayload) => {
    const numericId = parseExamId(examId);
    const res = await fetch(`/api/backend/radiologist/examinations/${numericId}/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision: payload.decision,
        final_result: payload.finalResult ? "positive" : "negative",
        notes: payload.notes,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof body.detail === "string" ? body.detail : "Gagal menyimpan hasil verifikasi");
    }
    const updated = mapBackendExamToUi(body as BackendExam);
    setExams((current) => current.map((e) => (e.id === updated.id ? updated : e)));
  }, []);

  return (
    <VerificationContext value={{ exams, loading, refresh, verify }}>
      {children}
    </VerificationContext>
  );
}

export const useVerification = () => useContext(VerificationContext);

export function useRadiologistExams() {
  return useContext(VerificationContext).exams;
}
