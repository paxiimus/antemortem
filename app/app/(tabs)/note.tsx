import { useEffect, useState } from "react";
import { TextInput, View } from "react-native";
import { useRouter } from "expo-router";
import { useAtomValue } from "jotai";
import { api, contactsAtom, decryptOwnerCopy, publishNote, unlockedAtom, userAtom, vaultKeyAtom, type NoteCt } from "@antemortem/core";
import { useGate, useNoCapture } from "@/gate";
import type { Tone } from "@/theme";
import { Button, C, Card, Chip, Em, Err, Eyebrow, F, haptic, Mono, P, R, Row, Screen, Title } from "@/ui";

const words = (t: string) => (t.trim() ? t.trim().split(/\s+/).length : 0);

export default function Note() {
  const key = useAtomValue(vaultKeyAtom)!; const user = useAtomValue(userAtom)!; const contacts = useAtomValue(contactsAtom);
  const [text, setText] = useState(""); const [saved, setSaved] = useState<string | null>(null); const [err, setErr] = useState<string | null>(null);
  const router = useRouter();
  const preloaded = useAtomValue(unlockedAtom);
  useEffect(() => {
    const show = (n: NoteCt) => { const t = decryptOwnerCopy(key, n); setText(t); setSaved(t); };
    if (preloaded?.note) show(preloaded.note);
    else api<NoteCt>("/note").then(show).catch(() => {});   // none yet (404), or re-sealed at unlock
  }, []);
  const save = async () => {
    setErr(null);
    try { await publishNote(key, user, contacts, text); setSaved(text); haptic.ok(); }
    catch (e: any) { haptic.fail(); setErr(e.message); }
  };
  const gate = useGate();
  const hidden = !gate.revealed && (saved !== null || !!text);   // nothing written yet: nothing to hide
  useNoCapture(!hidden && !!text, "note");   // a first draft, before there's anything to gate
  const n = words(text);
  const state: { t: Tone; label: string } =
    saved === null ? { t: "warn", label: "Not sealed yet" } : text === saved ? { t: "ok", label: "Sealed" } : { t: "ember", label: "Unsealed changes" };

  return (
    <Screen tabs>
      <Row between><Eyebrow>Into the Necropolis when you're gone</Eyebrow><Chip t={state.t}>{state.label}</Chip></Row>
      <Title>Final <Em>Word</Em></Title>

      {hidden ? (
        <Card>
          <Mono color={C.faint} size={13}>•••• hidden · {n} {n === 1 ? "word" : "words"}</Mono>
          <Button title="Show" kind="ghost" onPress={() => gate.reveal()} />
          {gate.prompt}
        </Card>
      ) : <>
      <View style={{ backgroundColor: C.raised, borderRadius: R.lg, borderWidth: 1, borderColor: C.line, borderLeftWidth: 2, borderLeftColor: C.ember, padding: 20, gap: 14 }}>
        <TextInput
          value={text} onChangeText={setText} multiline placeholder="Have the final word." placeholderTextColor={C.faint}
          selectionColor={C.ember} cursorColor={C.ember} autoCapitalize="sentences" maxLength={20000}
          style={{ fontFamily: F.display, fontSize: 23, lineHeight: 32, color: C.fg, minHeight: 300, textAlignVertical: "top", padding: 0 }}
        />
        <Row between>
          <Mono color={C.faint} size={12}>{n} {n === 1 ? "word" : "words"}</Mono>
          <Mono color={C.faint} size={12}>encrypted on this phone</Mono>
        </Row>
      </View>

      </>}
      {hidden ? null : contacts.length === 0 ? (
        <Card accent="warn" label="Needs a contact">
          <P dim>Sealing splits the key between your trusted contacts, so add at least one first.</P>
          <Button title="Add a contact" kind="ghost" onPress={() => router.navigate("/contacts")} />
        </Card>
      ) : (
        <Button title={saved === null ? "Seal" : "Re-seal"} onPress={save} disabled={!text || text === saved} />
      )}
      <Err e={err} />
      <P small dim>Until then it's locked to a future round of the drand network and split across your contacts. Nobody can read it, including us, as long as you open the app at least once every {user.tlock_horizon_days} days.</P>
    </Screen>
  );
}
