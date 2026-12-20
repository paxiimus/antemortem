import { Fragment, useEffect, useMemo, useState } from "react";
import { Alert, Pressable, Text, View } from "react-native";
import { useAtomValue } from "jotai";
import {
  api, contactsAtom, readEntries, sealEntry, setAccess, unlockedAtom, upgradeLegacy, vaultKeyAtom,
  type Access, type Entry,
} from "@antemortem/core";
import { AccessPicker, accessProblem, describe, EVERYONE_AT_DEATH } from "@/access";
import { useGate, useNoCapture } from "@/gate";
import { Button, C, Card, Em, Err, Eyebrow, F, Field, haptic, Mono, P, Row, Screen, Title } from "@/ui";

const fmt = (s: string) => new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export default function Vault() {
  const key = useAtomValue(vaultKeyAtom)!; const preloaded = useAtomValue(unlockedAtom); const contacts = useAtomValue(contactsAtom);
  const [raw, setRaw] = useState<Entry[]>([]);   // ciphertext: changing access needs each entry's wrapped key
  // One entry that won't decrypt mustn't take the whole tab down: show the rest and say so.
  const [entries, unreadable] = useMemo(() => {
    const ok: ReturnType<typeof readEntries> = []; let bad = 0;
    for (const r of raw) { try { ok.push(...readEntries(key, [r])); } catch { bad++; } }
    return [ok, bad] as const;
  }, [key, raw]);
  const [title, setTitle] = useState(""); const [body, setBody] = useState(""); const [access, setAccessDraft] = useState<Access>(EVERYONE_AT_DEATH);
  const [err, setErr] = useState<string | null>(null);
  const [composing, setComposing] = useState(false); const [open, setOpen] = useState<number | null>(null);
  const [editing, setEditing] = useState<{ id: number; a: Access } | null>(null);
  const run = (f: () => Promise<void>) => async () => { setErr(null); try { await f(); } catch (e: any) { haptic.fail(); setErr(e.message ?? String(e)); } };
  const replace = (e: Entry) => setRaw(rs => rs.map(r => (r.id === e.id ? e : r)));

  useEffect(() => { run(async () => {
    const rs = preloaded?.entries ?? await api<Entry[]>("/vault/");
    setRaw(rs);   // show them first: a failed upgrade below mustn't hide the vault
    // Entries from before per-entry keys can't be opened by contacts: re-encrypt them, addressed to everyone.
    const legacy = rs.filter(r => !r.owner_key_ct);
    if (legacy.length) {
      try { await upgradeLegacy(key, contacts, readEntries(key, legacy)); setRaw(await api<Entry[]>("/vault/")); }
      catch (e: any) { throw new Error(`Couldn't update older entries so your contacts can open them. Reopen the vault to try again. ${e.message ?? ""}`); }
    }
  })(); }, []);

  const add = run(async () => {
    const created = await api<Entry>("/vault/", { method: "POST", json: sealEntry(key, contacts, title, body, access) });
    setRaw(rs => [...rs, created]);
    setTitle(""); setBody(""); setAccessDraft(EVERYONE_AT_DEATH); setComposing(false); haptic.ok();
  });
  const saveAccess = run(async () => {
    const e = raw.find(r => r.id === editing!.id)!;
    replace(await setAccess(key, contacts, e, editing!.a)); setEditing(null); haptic.ok();
  });
  const del = (id: number) => run(async () => {
    await api(`/vault/${id}/`, { method: "DELETE" });
    setRaw(rs => rs.filter(r => r.id !== id));
  })();
  const confirmDel = (id: number, t: string) => Alert.alert("Delete this entry?", `"${t}" will be gone for good.`, [
    { text: "Cancel", style: "cancel" }, { text: "Delete", style: "destructive", onPress: () => del(id) },
  ]);
  const composeProblem = accessProblem(access);
  const gate = useGate(); useNoCapture(composing, "compose"); const [want, setWant] = useState<number | "all" | null>(null);   // where the gate prompt shows
  const shown = gate.revealed;

  return (
    <Screen tabs>
      <Eyebrow>Opens for the people you choose</Eyebrow>
      <Title>The <Em>vault</Em></Title>

      {composing ? (
        <Card label="New entry" right={<Button small kind="quiet" title="Cancel" onPress={() => setComposing(false)} />}>
          <Field label="Title" value={title} onChangeText={setTitle} autoCapitalize="sentences" placeholder="Bank, will, the dog" maxLength={200} />
          <Field label="Contents" value={body} onChangeText={setBody} multiline autoCapitalize="sentences" maxLength={20000} style={{ minHeight: 130, textAlignVertical: "top" }} />
          <AccessPicker contacts={contacts} value={access} onChange={setAccessDraft} />
          {composeProblem && <P small dim>{composeProblem}</P>}
          <Button title="Encrypt and save" onPress={add} disabled={!title || !body || !!composeProblem} />
        </Card>
      ) : <Row>
          <Button title="New entry" kind="ghost" onPress={() => setComposing(true)} />
          {entries.length > 0 && (shown
            ? <Button title="Hide contents" kind="quiet" onPress={() => { gate.hide(); setOpen(null); setEditing(null); }} />
            : <Button title="Show contents" kind="quiet" onPress={() => { setWant("all"); gate.reveal(); }} />)}
        </Row>}
      {want === "all" && gate.prompt}
      <Err e={err} />
      {unreadable > 0 && <Err e={`${unreadable} ${unreadable === 1 ? "entry" : "entries"} couldn't be decrypted on this phone.`} />}

      {entries.length === 0 && !composing && (
        <View style={{ alignItems: "center", paddingVertical: 40, gap: 10 }}>
          <Title size={30}><Em>Nothing here yet.</Em></Title>
          <P dim center>Passwords, where the will is kept, who gets the dog. Or a letter for one person, opened on a date you choose.</P>
        </View>
      )}

      {entries.map(e => (
        <Fragment key={e.id}>
        <Pressable onPress={() => { setWant(e.id); gate.reveal(() => setOpen(open === e.id ? null : e.id)); }} accessibilityRole="button" accessibilityHint="Shows the whole entry">
          <Card>
            <Text style={{ fontFamily: F.display, fontSize: 24, lineHeight: 28, color: C.fg }}>{e.title}</Text>
            {shown
              ? <Text style={{ color: C.mute, fontSize: 15, lineHeight: 22 }} numberOfLines={open === e.id ? undefined : 2} selectable={open === e.id}>{e.body}</Text>
              : <Mono color={C.faint} size={13}>•••• hidden</Mono>}
            <Mono color={C.ember} size={12}>{describe(e.access, contacts)}</Mono>
            {editing?.id === e.id ? (
              <View style={{ gap: 12 }}>
                <AccessPicker contacts={contacts} value={editing.a} onChange={a => setEditing({ id: e.id, a })} />
                {accessProblem(editing.a) && <P small dim>{accessProblem(editing.a)}</P>}
                <Row>
                  <Button small title="Save" onPress={saveAccess} disabled={!!accessProblem(editing.a)} />
                  <Button small kind="quiet" title="Cancel" onPress={() => setEditing(null)} />
                </Row>
              </View>
            ) : (
              <Row between>
                <Mono color={C.faint} size={12}>{fmt(e.updated_at)}</Mono>
                {shown && open === e.id && (
                  <Row>
                    <Button small kind="ghost" title="Who and when" onPress={() => setEditing({ id: e.id, a: e.access })} />
                    <Button small kind="danger" title="Delete" onPress={() => confirmDel(e.id, e.title)} />
                  </Row>
                )}
              </Row>
            )}
          </Card>
        </Pressable>
        {want === e.id && gate.prompt}
        </Fragment>
      ))}
    </Screen>
  );
}
