export type JsonObject = Record<string, unknown>;
export interface ProfileCreated { profile_id: string; display_name: string | null; access_token: string; created_at: string }
export interface Profile { profile_id: string; display_name: string | null; created_at?: string; updated_at?: string }
export interface Skill { skill_id: string; [key: string]: unknown }
export interface Assessment { profile_id: string; skills: Record<string, number | null>; assessed_skill_count?: number }
export interface CareerList { items: string[] }
export interface ItemList<T = JsonObject> { items: T[]; [key: string]: unknown }
export interface ApiProblem { error?: { code?: string; message?: string; request_id?: string } }
