// Thin adapter over @antemortem/crypto for app flows. All plaintext stays here, in memory.
import {
  ready, sodium, deriveVaultKey, encryptEntry, decryptEntry, sealNote, unwrapShare, b64, unb64, utf8, unutf8,
  wrapKey, unwrapKey, ownerWrapKey, grantKey, newEntryKey,
} from "@antemortem/crypto";
import { api, ApiError } from "./api.ts";
import { decodeFinalWord, encodeFinalWord } from "./necropolis.ts";
import type { Access, Contact, Entry, User } from "./state.ts";

export { ready, deriveVaultKey, encryptEntry, decryptEntry };


export const unlock = (passphrase: string, user: User) => deriveVaultKey(passphrase, unb64(user.kdf_salt));

// Each contact's share passphrase is derived from the vault key, so re-sealing never changes
// what the owner handed them. Show it once per contact; it's theirs to keep offline.
export const contactPassphrase = (vaultKey: Uint8Array, contactId: number) =>
  b64(sodium.crypto_generichash(32, utf8(`contact:${contactId}`), vaultKey));

export function encryptOwnerCopy(vaultKey: Uint8Array, text: string) {
  const nonce = sodium.randombytes_buf(24);
  const ct = sodium.crypto_aead_xchacha20poly1305_ietf_encrypt(utf8(text), "", null, nonce, vaultKey)   // "" not null: see NO_AD in @antemortem/crypto;
  return { owner_copy_ct: b64(ct), owner_nonce: b64(nonce) };
}

/** The owner's copy of their Final Word, as text. */
export function decryptOwnerCopy(vaultKey: Uint8Array, n: { owner_copy_ct: string; owner_nonce: string }) {
  return decodeFinalWord(unutf8(sodium.crypto_aead_xchacha20poly1305_ietf_decrypt(null, unb64(n.owner_copy_ct), "", unb64(n.owner_nonce), vaultKey))).text;
}

/** Seal (or re-seal) the Final Word: fresh K, fresh tlock round, fresh k-of-k split; push note + contact shares. */
export async function publishNote(vaultKey: Uint8Array, user: User, contacts: Contact[], text: string) {
  const sealedText = encodeFinalWord(text);
  const sealed = await sealNote({
    text: sealedText, horizonDays: user.tlock_horizon_days,
    contactPassphrases: contacts.map(c => contactPassphrase(vaultKey, c.id)),
  });
  const { contactShares, ...note } = sealed;
  await api("/note", { method: "PUT", json: { ...note, ...encryptOwnerCopy(vaultKey, sealedText) } });
  await Promise.all(contacts.map((c, i) => api(`/contacts/${c.id}/`, { method: "PATCH", json: contactShares[i] })));
}

/** Seal the existing note again under a fresh key, e.g. after a cancelled release. No note: nothing to do. */
export async function resealNote(vaultKey: Uint8Array, user: User, contacts: Contact[]) {
  const n = await api<{ owner_copy_ct: string; owner_nonce: string }>("/note")
    .catch(e => { if (e instanceof ApiError && e.status === 404) return null; throw e; });
  if (n) await publishNote(vaultKey, user, contacts, decryptOwnerCopy(vaultKey, n));
}

// --- Vault entries. Each has its own key, wrapped for the owner and for each contact who may open it.
const grantsFor = (vaultKey: Uint8Array, dek: Uint8Array, contacts: Contact[], a: Access) =>
  (a.everyone ? contacts : contacts.filter(c => a.contacts.includes(c.id)))
    .map(c => ({ contact: c.id, key_ct: wrapKey(dek, grantKey(contactPassphrase(vaultKey, c.id))) }));
const accessFields = (a: Access) => ({
  everyone: a.everyone, release: a.release,
  release_on: a.release === "date" ? a.release_on : null,
  release_delay_days: a.release === "after_death" ? a.release_delay_days : null,
});

/** A new entry, ready to POST to /vault/. */
export function sealEntry(vaultKey: Uint8Array, contacts: Contact[], title: string, body: string, a: Access) {
  const dek = newEntryKey();
  return { ...encryptEntry(dek, title, body), owner_key_ct: wrapKey(dek, ownerWrapKey(vaultKey)),
           ...accessFields(a), grants: grantsFor(vaultKey, dek, contacts, a) };
}

/** The entry's own key. Entries from before per-entry keys are under the vault key itself. */
export const entryKey = (vaultKey: Uint8Array, e: Pick<Entry, "owner_key_ct">) =>
  e.owner_key_ct ? unwrapKey(e.owner_key_ct, ownerWrapKey(vaultKey)) : vaultKey;

export const readEntries = (vaultKey: Uint8Array, entries: Entry[]) => entries.map(e => ({
  id: e.id, updated_at: e.updated_at, legacy: !e.owner_key_ct,
  access: { everyone: e.everyone, contacts: e.contacts, release: e.release, release_on: e.release_on, release_delay_days: e.release_delay_days } as Access,
  ...decryptEntry(entryKey(vaultKey, e), e),
}));
export type OpenEntry = ReturnType<typeof readEntries>[number];

/** Change who can open an entry, and when. Grants are rewrapped for the new set of contacts. */
export function setAccess(vaultKey: Uint8Array, contacts: Contact[], e: Entry, a: Access) {
  const dek = entryKey(vaultKey, e);
  return api<Entry>(`/vault/${e.id}/`, { method: "PATCH", json: { ...accessFields(a), grants: grantsFor(vaultKey, dek, contacts, a) } });
}

/** A new contact gets every entry addressed to everyone. */
export async function grantEveryoneEntries(vaultKey: Uint8Array, contact: Contact) {
  const k = grantKey(contactPassphrase(vaultKey, contact.id));
  const grants = (await api<Entry[]>("/vault/")).filter(e => e.everyone && e.owner_key_ct)
    .map(e => ({ entry: e.id, key_ct: wrapKey(entryKey(vaultKey, e), k) }));
  if (grants.length) await api(`/contacts/${contact.id}/grants/`, { method: "POST", json: { grants } });
}

/** Re-encrypt entries from before per-entry keys, so contacts can open them. Addressed to everyone. */
export async function upgradeLegacy(vaultKey: Uint8Array, contacts: Contact[], entries: OpenEntry[]) {
  const all: Access = { everyone: true, contacts: [], release: "death", release_on: null, release_delay_days: null };
  return Promise.all(entries.filter(e => e.legacy).map(e =>
    api<Entry>(`/vault/${e.id}/`, { method: "PATCH", json: sealEntry(vaultKey, contacts, e.title, e.body, all) })));
}

// --- Contact side. The contact has two things: the access token (from the email link) and the share
// passphrase (from the owner, offline). The passphrase confirms a death and opens what's addressed to them.
export type GrantedEntry = { title_ct: string; body_ct: string; nonce: string; key_ct: string };
export type ContactView = {
  owner: { handle: string; display_name: string; status: User["status"] };
  contact: { name: string; attested_at: string | null; share_ct: string; share_nonce: string };
  vault?: GrantedEntry[];          // what this contact can open now
  later?: { opens_on: string }[];  // more that opens later (shown once the owner has died)
};
export const fetchContactView = (token: string) => api<ContactView>(`/c/${token}`);

export async function attestDeath(token: string, view: ContactView, sharePassphrase: string) {
  const pass = sharePassphrase.replace(/\s+/g, "");   // shown grouped in fours; base64 never contains spaces
  const share = unwrapShare(view.contact.share_ct, view.contact.share_nonce, pass); // throws on wrong passphrase
  return api<{ attested_at: string; owner_status: User["status"] }>(`/c/${token}/attest`, { method: "POST", json: { share } });
}

/** Throws if the passphrase is wrong. */
export function openContactVault(view: ContactView, sharePassphrase: string) {
  const k = grantKey(sharePassphrase);
  return (view.vault ?? []).map(e => decryptEntry(unwrapKey(e.key_ct, k), e));
}
