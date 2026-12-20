// Vault contents and share passphrases stay hidden until the owner proves it's them again: biometrics if
// they're on, otherwise the vault passphrase. Shown until the app leaves the foreground or the vault locks,
// so the app-switcher preview never has them either.
import { useEffect, useState } from "react";
import { allowScreenCaptureAsync, preventScreenCaptureAsync } from "expo-screen-capture";
import { atom, useAtom, useAtomValue } from "jotai";
import { unlock, userAtom, vaultKeyAtom } from "@antemortem/core";
import { bio, BioLabel } from "./biometric";
import { Button, Card, Err, Field, haptic, P, Row } from "./ui";

export const revealedAtom = atom(false);

/** No screenshots or recordings while `on` (Android also blanks the app-switcher preview). */
export function useNoCapture(on: boolean, tag: string) {
  useEffect(() => {
    if (!on) return;
    preventScreenCaptureAsync(tag).catch(() => {});
    return () => { allowScreenCaptureAsync(tag).catch(() => {}); };
  }, [on]);
}

const same = (a: Uint8Array, b: Uint8Array) => a.length === b.length && a.reduce((d, x, i) => d | (x ^ b[i]), 0) === 0;

export function useGate() {
  const [revealed, setRevealed] = useAtom(revealedAtom);
  const key = useAtomValue(vaultKeyAtom); const user = useAtomValue(userAtom);
  const [asking, setAsking] = useState<(() => void) | null>(null);   // what to do once confirmed
  const [pass, setPass] = useState(""); const [err, setErr] = useState<string | null>(null);

  const done = (then?: () => void) => { setRevealed(true); setAsking(null); setPass(""); setErr(null); haptic.ok(); then?.(); };

  /** Runs `then` once it's confirmed to be the owner. Straight away if already shown. */
  const reveal = async (then?: () => void) => {
    if (revealed) return then?.();
    if (await bio.enabled().catch(() => false)) {
      const k = await bio.read().catch(() => null);
      if (k && key && same(k, key)) return done(then);
    }
    setAsking(() => then ?? (() => {}));   // no biometrics, or they failed: ask for the passphrase
  };

  const check = () => {
    if (key && user && same(unlock(pass, user), key)) return done(asking ?? undefined);
    haptic.fail(); setErr("That isn't your vault passphrase.");
  };

  const prompt = asking && (
    <Card label="Confirm it's you" accent="ember">
      <P small dim>Type your vault passphrase to show this.{bio.available() ? ` Turn on ${BioLabel} in Settings to skip this.` : ""}</P>
      <Field label="Vault passphrase" value={pass} onChangeText={setPass} secureTextEntry autoComplete="off" onSubmitEditing={check} returnKeyType="go" />
      <Err e={err} />
      <Row>
        <Button small title="Show" onPress={check} disabled={pass.length < 8} />
        <Button small kind="quiet" title="Cancel" onPress={() => { setAsking(null); setPass(""); setErr(null); }} />
      </Row>
    </Card>
  );

  return { revealed, reveal, hide: () => setRevealed(false), prompt };
}
