// Biometric unlock. The vault key goes into the Keychain / Android Keystore behind Face ID or a
// fingerprint, on this device only. The passphrase is still asked every 14 days: it can't be
// recovered, and contacts need it after release, so it must not be forgotten.
import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import { b64, unb64 } from "@antemortem/crypto";

const KEY = "am_vault_key", TYPED = "am_pass_typed_at";
const PASS_EVERY_MS = 14 * 86_400_000;
const opts: SecureStore.SecureStoreOptions = {
  requireAuthentication: true,
  authenticationPrompt: "Unlock your vault",
  keychainAccessible: SecureStore.WHEN_PASSCODE_SET_THIS_DEVICE_ONLY,
};

export const bioLabel = Platform.OS === "ios" ? "Face ID or Touch ID" : "fingerprint or face unlock";
export const BioLabel = bioLabel[0].toUpperCase() + bioLabel.slice(1);

export const bio = {
  available: () => { try { return SecureStore.canUseBiometricAuthentication(); } catch { return false; } },
  enabled: async () => (await SecureStore.getItemAsync(TYPED)) !== null,
  /** True when the passphrase hasn't been typed for 14 days. */
  passDue: async () => Date.now() - Number((await SecureStore.getItemAsync(TYPED)) ?? 0) > PASS_EVERY_MS,
  /** Prompts for biometrics (Android asks when storing, too). Throws if cancelled. */
  enable: async (key: Uint8Array) => {
    await SecureStore.deleteItemAsync(KEY).catch(() => {});   // iOS prompts when overwriting; a fresh write doesn't
    await SecureStore.setItemAsync(KEY, b64(key), opts);
    await SecureStore.setItemAsync(TYPED, String(Date.now()));
  },
  passTyped: () => SecureStore.setItemAsync(TYPED, String(Date.now())),
  /** Prompts for biometrics. Throws if cancelled; null if enrolled biometrics changed (the OS drops the key). */
  read: async () => { const v = await SecureStore.getItemAsync(KEY, opts); return v ? unb64(v) : null; },
  disable: async () => { await SecureStore.deleteItemAsync(KEY).catch(() => {}); await SecureStore.deleteItemAsync(TYPED).catch(() => {}); },
};
