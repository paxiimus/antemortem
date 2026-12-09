// Per-entry keys: owner and contact can both open an entry; the wrong key can't; contacts can't open
// each other's grants. Run: npm test (node --experimental-strip-types).
import { test } from "node:test";
import assert from "node:assert/strict";
import "./cjs-sodium.mjs";   // must run before ../src/index.ts loads libsodium, hence the dynamic import below
const m = await import("../src/index.ts");
const { encryptEntry, decryptEntry, wrapKey, unwrapKey, ownerWrapKey, grantKey, newEntryKey, b64 } = m;

await m.ready;
const sodium = m.sodium;   // set by ready: read it after, not in the destructuring above
const vaultKey = () => sodium.randombytes_buf(32);
const passphrase = () => b64(sodium.randombytes_buf(32));

test("owner and granted contact open the entry; others can't", () => {
  const vk = vaultKey(), ana = passphrase(), ben = passphrase();
  const dek = newEntryKey();
  const e = encryptEntry(dek, "Bank", "PIN is in the blue ledger");
  const owner = wrapKey(dek, ownerWrapKey(vk));
  const forAna = wrapKey(dek, grantKey(ana));

  assert.deepEqual(decryptEntry(unwrapKey(owner, ownerWrapKey(vk)), e), { title: "Bank", body: "PIN is in the blue ledger" });
  assert.equal(decryptEntry(unwrapKey(forAna, grantKey(ana)), e).body, "PIN is in the blue ledger");
  assert.throws(() => unwrapKey(forAna, grantKey(ben)));
  assert.throws(() => unwrapKey(owner, ownerWrapKey(vaultKey())));
});

test("grant key ignores the spaces the app shows the passphrase with", () => {
  const p = passphrase();
  const grouped = p.match(/.{1,4}/g)!.join(" ");
  assert.deepEqual(grantKey(grouped), grantKey(p));
});

test("owner wrap key is separate from the field subkeys and the vault key", () => {
  const vk = vaultKey();
  assert.notDeepEqual(ownerWrapKey(vk), vk);
  const legacy = encryptEntry(vk, "t", "b");           // entries from before per-entry keys
  assert.equal(decryptEntry(vk, legacy).body, "b");
  assert.throws(() => decryptEntry(ownerWrapKey(vk), legacy));
});
