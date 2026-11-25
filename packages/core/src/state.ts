import { atom } from "jotai";

export type User = {
  id: number; email: string; handle: string; display_name: string; kdf_salt: string;
  status: "alive" | "lapsed" | "pending" | "released";
  checkin_interval_days: number; tlock_horizon_days: number; last_checkin: string;
  reseal_needed?: boolean;   // a release was cancelled since the note was sealed: seal again under a fresh key
};
export type Contact = { id: number; name: string; email: string; share_ct: string; share_nonce: string; attested_at: string | null };
export type Entry = { id: number; title_ct: string; body_ct: string; nonce: string; updated_at: string };
export type NoteCt = { owner_copy_ct: string; owner_nonce: string; tlock_round: number };

export const tokenAtom = atom<string | null>(null);
export const userAtom = atom<User | null>(null);
export const vaultKeyAtom = atom<Uint8Array | null>(null);   // memory only, never persisted
export const contactsAtom = atom<Contact[]>([]);
/** Ciphertext fetched at unlock, read once by the Vault and Final Word tabs on mount. */
export const unlockedAtom = atom<{ note: NoteCt | null; entries: Entry[] } | null>(null);
