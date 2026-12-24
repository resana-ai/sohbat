import "server-only";
import { cookies } from "next/headers";
import { api } from "./api/client";
import { SESSION_COOKIE } from "./constants";

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}

export interface Me {
  user_id: string;
  org_id: string | null;
  orgs: string[];
  role: string | null;
  level: number;
  scopes: string[];
  name: string | null;
}

/** The signed-in user with the active organisation and role, or null if the session is gone. */
export async function getMe(): Promise<Me | null> {
  const { data, response } = await (await api()).GET<Me>("/v1/me");
  if (response.status === 401) return null;
  if (!data) throw new Error(`Could not load the current user (${response.status})`);
  return data;
}

/** Roles of the organisation: staff ≥ 2 (interviewer), reports ≥ 3, kits and rounds ≥ 4. */
export const LEVEL = { interviewer: 2, hiring_manager: 3, recruiter: 4, admin: 5 } as const;
