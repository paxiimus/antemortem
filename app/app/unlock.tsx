import { useEffect, useState } from "react";
import { useAtomValue, useSetAtom } from "jotai";
import { api, ApiError } from "@antemortem/core";
import { decryptOwnerCopy, publishNote, readEntries, unlock } from "@antemortem/core";
import { contactsAtom, unlockedAtom, userAtom, vaultKeyAtom, type Contact, type Entry, type NoteCt } from "@antemortem/core";
import { View } from "react-native";
import { bio, bioLabel, BioLabel } from "@/biometric";
import { isSignInPassword } from "@/signin";
import { Button, C, Em, Err, Eyebrow, Field, haptic, P, Row, Screen, Title } from "@/ui";

const QUICKNET_GENESIS = 1692803367, PERIOD = 3;
const roundAt = (ms: number) => Math.floor((ms / 1000 - QUICKNET_GENESIS) / PERIOD) + 1;
const NEW_MIN = 12;   // a new vault passphrase guards ciphertext an attacker can attack offline
// Rough guidance, not a guarantee: length matters most, and a few random words beat symbols.
const STRENGTH = ["Too short", "Weak", "Fair", "Strong", "Very strong"];
const strength = (p: string) => {
  if (p.length < NEW_MIN) return 0;
  let n = 1 + (p.length >= 16 ? 1 : 0) + (p.length >= 22 ? 1 : 0);
  if ((/[a-z]/.test(p) && /[A-Z]/.test(p) && /\d/.test(p)) || (/\s/.test(p) && p.length >= 18)) n++;
  return Math.min(n, 4);
};
const BAR = [C.line, C.danger, C.warn, C.ok, C.ok];

const orNull = <T,>(p: Promise<T>) => p.catch(e => { if (e instanceof ApiError && e.status === 404) return null; throw e; });

export default function Unlock() {
  const user = useAtomValue(userAtom)!;
  const setKey = useSetAtom(vaultKeyAtom); const setContacts = useSetAtom(contactsAtom); const setUnlocked = useSetAtom(unlockedAtom);
  const [pass, setPass] = useState(""); const [again, setAgain] = useState("");
  const [fresh, setFresh] = useState(false);   // nothing is encrypted yet, so this passphrase is being chosen
  const [err, setErr] = useState<string | null>(null);
  const [canBio] = useState(bio.available);
  const [bioOn, setBioOn] = useState(false); const [passDue, setPassDue] = useState(false);
  const [bioFailed, setBioFailed] = useState(false);   // enrolled biometrics changed and the OS dropped the key

  useEffect(() => { (async () => {
    if (!canBio || !(await bio.enabled())) return;
    const due = await bio.passDue();
    setBioOn(true); setPassDue(due);
    if (!due) withBio();
  })().catch(() => {}); }, []);

  // typed: the key comes from the passphrase (and a new vault may be starting). Otherwise it came from biometrics.
  const open = async (getKey: () => Uint8Array, typed: boolean) => {
    setErr(null);
    if (typed && fresh && pass !== again) return setErr("The two passphrases don't match.");
    if (typed && fresh && isSignInPassword(pass)) return setErr("Use something different from your sign-in password. The server sees that one; it must never see this.");
    const loaded = await Promise.all([
      api<Contact[]>("/contacts/"), orNull(api<NoteCt>("/note")), api<Entry[]>("/vault/"),
    ]).catch((e: any) => { setErr(`Couldn't reach the server. ${e?.message ?? ""}`); return null; });
    if (!loaded) return;
    const [contacts, note, entries] = loaded;

    const key = getKey();
    // Check the passphrase against something already encrypted under it. With nothing to check
    // against, a typo would silently become the vault key, so a new vault asks for it twice.
    let text: string | null = null;
    try {
      if (note) text = decryptOwnerCopy(key, note);
      else if (entries.length) readEntries(key, entries.slice(0, 1));
      else if (typed && !fresh) { setFresh(true); return; }
    } catch {
      haptic.fail();
      if (!typed) { await bio.disable(); setBioOn(false); return setErr("The saved key no longer opens this vault. Use your passphrase."); }
      return setErr("That passphrase doesn't open this vault.");
    }

    // Re-seal when the lock is past half its horizon, so the round never arrives while we're alive.
    const halfway = roundAt(Date.now() + user.tlock_horizon_days * 43_200_000);
    // A released note can't be changed (the server answers 409), so never try: it would lock the owner out.
    const resealed = !!note && text !== null && user.status !== "released" && (note.tlock_round < halfway || !!user.reseal_needed);
    if (resealed) {
      try { await publishNote(key, user, contacts, text!); }
      catch (e: any) { return setErr(`Couldn't re-seal your note, so the vault stays locked. Try again. ${e.message ?? ""}`); }
    }
    if (typed && bioOn) await (bioFailed ? bio.enable(key) : bio.passTyped()).catch(() => {});
    haptic.ok(); setContacts(contacts); setUnlocked({ note: resealed ? null : note, entries }); setKey(key);
  };

  const go = () => open(() => {
    const t0 = Date.now();
    const key = unlock(pass, user);   // Argon2id, 256 MiB, synchronous on the JS thread
    if (__DEV__) console.log(`[perf] Argon2id unlock: ${Date.now() - t0} ms`);
    return key;
  }, true);

  const withBio = async () => {
    setErr(null);
    let key: Uint8Array | null;
    try { key = await bio.read(); }
    catch { return setErr(`${BioLabel} didn't unlock it. Try again, or use your passphrase.`); }   // cancelled or failed
    // null: the OS dropped the key because the phone's enrolled biometrics changed. Typing the passphrase stores it again.
    if (!key) { setBioFailed(true); setPassDue(true); return setErr(`This phone's biometrics changed, so type your passphrase. ${BioLabel} turns back on after.`); }
    await open(() => key!, false);
  };

  const score = strength(pass);
  return (
    <Screen>
      <Eyebrow>{fresh ? "New vault" : "Vault locked"}</Eyebrow>
      <Title>{fresh ? <>Choose a <Em>passphrase</Em></> : <>Unlock</>}</Title>
      <P dim>{fresh
        ? `Nothing is encrypted yet, so this becomes your vault key. At least ${NEW_MIN} characters. Nobody can reset it, including us.`
        : "Your passphrase is stretched with Argon2id here on the phone. The server only ever sees ciphertext."}</P>
      {bioOn && !fresh && !bioFailed && (passDue
        ? <P small dim>It's been two weeks, so type your passphrase this time. Nobody can recover it if you forget it. {BioLabel} works again after.</P>
        : <Button title={`Unlock with ${bioLabel}`} kind="ghost" onPress={withBio} />)}
      <Field label="Vault passphrase" value={pass} onChangeText={setPass} secureTextEntry autoComplete="off" onSubmitEditing={fresh ? undefined : go} returnKeyType={fresh ? "next" : "go"} />
      {fresh && (
        <View style={{ gap: 8 }}>
          <Row gap={6}>{[1, 2, 3, 4].map(i => <View key={i} style={{ flex: 1, height: 4, borderRadius: 2, backgroundColor: score >= i ? BAR[score] : C.line }} />)}</Row>
          <Eyebrow color={score ? BAR[score] : C.faint}>{STRENGTH[score]}</Eyebrow>
          <P small dim>Four or five random words, like "harbour violin cobalt marrow", beat a short password full of symbols.</P>
        </View>
      )}
      {fresh && <Field label="Same passphrase again" value={again} onChangeText={setAgain} secureTextEntry autoComplete="off" onSubmitEditing={go} returnKeyType="go" />}
      <Err e={err} />
      <Button title={fresh ? "Create vault" : "Unlock"} onPress={go} disabled={pass.length < (fresh ? NEW_MIN : 8) || (fresh && !again)} />
    </Screen>
  );
}
