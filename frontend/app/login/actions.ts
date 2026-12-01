"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

type Role = "faskes" | "radiologi";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const text = (value: FormDataEntryValue | null) => String(value ?? "").trim();

async function startSession(accessToken: string, role: Role, name: string, username: string) {
  const store = await cookies();
  store.set("access_token", accessToken, { httpOnly: true, sameSite: "lax", path: "/" });
  store.set("session", role, { httpOnly: true, sameSite: "lax", path: "/" });
  store.set("name", name, { sameSite: "lax", path: "/" });
  store.set("username", username, { sameSite: "lax", path: "/" });
  redirect(`/${role}/dashboard`);
}

export async function login(_state: { error: string; username: string } | undefined, formData: FormData) {
  const username = text(formData.get("username")).toLowerCase();
  const password = String(formData.get("password") ?? "");

  if (!username || !password) {
    return { error: "Username/email dan kata sandi wajib diisi", username };
  }

  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: username, password }),
      cache: "no-store",
    });
  } catch {
    return { error: "Tidak dapat terhubung ke server backend.", username };
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    return { error: typeof data.detail === "string" ? data.detail : "Username atau kata sandi salah", username };
  }

  const role: Role = data.role === "radiologist" ? "radiologi" : "faskes";
  await startSession(data.access_token, role, data.name || username, data.email || username);
}

type RegisterState = { error: string; name: string; username: string } | undefined;

export async function register(_state: RegisterState, formData: FormData): Promise<RegisterState> {
  const name = text(formData.get("name"));
  const username = text(formData.get("username")).toLowerCase();
  const role = formData.get("role");
  const password = String(formData.get("password") ?? "");
  const fail = (error: string) => ({ error, name, username });

  if (!name || !username || !password) return fail("Lengkapi semua isian");
  if (role !== "faskes" && role !== "radiologi") return fail("Pilih role");
  if (/\s/.test(username)) return fail("Username/email tidak boleh pakai spasi");
  if (password !== formData.get("confirm")) return fail("Kata sandi tidak sama");

  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/api/v1/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email: username, role, password }),
      cache: "no-store",
    });
  } catch {
    return fail("Tidak dapat terhubung ke server backend.");
  }

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    return fail(typeof data.detail === "string" ? data.detail : "Registrasi gagal");
  }

  redirect("/login");
}

export async function logout() {
  const store = await cookies();
  store.delete("access_token");
  store.delete("session");
  store.delete("name");
  store.delete("username");
  redirect("/login");
}
