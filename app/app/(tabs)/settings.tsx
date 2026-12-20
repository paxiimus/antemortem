import { useEffect, useState } from "react";
import { Alert } from "react-native";
import { useAtom, useSetAtom } from "jotai";
import { api, setToken, tokenAtom, userAtom, vaultKeyAtom, type User } from "@antemortem/core";
import { useRouter } from "expo-router";
import { bio, bioLabel } from "@/biometric";
import { open } from "@/links";
import { tokenStore } from "@/platform";
import { Button, C, Card, Em, Err, Eyebrow, Field, haptic, Mono, P, Screen, Title } from "@/ui";

export default function Settings() {
  const [user, setUser] = useAtom(userAtom); const setTok = useSetAtom(tokenAtom); const [key, setKey] = useAtom(vaultKeyAtom);
  const [f, setF] = useState({ display_name: user!.display_name, checkin_interval_days: String(user!.checkin_interval_days), tlock_horizon_days: String(user!.tlock_horizon_days) });
  const [err, setErr] = useState<string | null>(null); const [saved, setSaved] = useState(false);
  const interval = +f.checkin_interval_days, horizon = +f.tlock_horizon_days;
  const problem =
    !(interval >= 30 && interval <= 365) ? "Check in every 30 to 365 days." :
    !(horizon >= 2 * interval) ? `The time lock must be at least twice the check-in interval (${2 * interval || 60} days or more).` : null;

  const save = async () => {
    setErr(null); setSaved(false);
    try {
      setUser(await api<User>("/me", { method: "PATCH", json: { display_name: f.display_name, checkin_interval_days: interval, tlock_horizon_days: horizon } }));
      setSaved(true); haptic.ok();
    } catch (e: any) { haptic.fail(); setErr(e.message); }
  };
  const signOut = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});   // revoke the token on the server too
    await bio.disable();
    setKey(null); setToken(null); await tokenStore.clear(); setTok(null); setUser(null);
  };
  const [canBio] = useState(bio.available); const [bioOn, setBioOn] = useState<boolean | null>(null);
  useEffect(() => { bio.enabled().then(setBioOn, () => setBioOn(false)); }, []);
  const toggleBio = async () => {
    try {
      if (bioOn) { await bio.disable(); setBioOn(false); }
      else { await bio.enable(key!); setBioOn(true); }
      haptic.ok();
    } catch { haptic.fail(); }
  };
  const memorial = `${(process.env.EXPO_PUBLIC_API_URL ?? "").replace(/\/$/, "")}/necropolis/${user!.handle}`;
  const router = useRouter();
  const set = (k: keyof typeof f) => (v: string) => { setSaved(false); setF({ ...f, [k]: v }); };

  const [delPass, setDelPass] = useState(""); const [delErr, setDelErr] = useState<string | null>(null);
  const deleteAccount = async () => {
    setDelErr(null);
    try { await api("/me", { method: "DELETE", json: { password: delPass } }); haptic.ok(); await signOut(); }
    catch (e: any) { haptic.fail(); setDelErr(e.status === 403 ? "That password isn't right." : `Couldn't delete your account. ${e.message ?? ""}`); }
  };
  const confirmDelete = () => Alert.alert("Delete your account?", "Your vault, Final Word, contacts and check-ins are erased from the server. This can't be undone.", [
    { text: "Cancel", style: "cancel" }, { text: "Delete everything", style: "destructive", onPress: deleteAccount },
  ]);

  return (
    <Screen tabs>
      <Button small kind="quiet" title="← Home" onPress={() => router.navigate("/")} />
      <Eyebrow>{user!.email}</Eyebrow>
      <Title><Em>Settings</Em></Title>

      <Card label="Profile">
        <Field label="Display name" value={f.display_name} onChangeText={set("display_name")} autoCapitalize="words" hint="Shown on your memorial page." />
      </Card>

      <Card label="Timing">
        <Field label="Check in every (days)" value={f.checkin_interval_days} onChangeText={set("checkin_interval_days")} keyboardType="number-pad" hint="30 to 365. Longer than your longest trip." />
        <Field label="Time lock (days)" value={f.tlock_horizon_days} onChangeText={set("tlock_horizon_days")} keyboardType="number-pad" hint="Opens your note if your contacts never act. Pushed back each time you open the app. Checking in by email doesn't." />
        {problem && <P small dim>{problem}</P>}
        <Err e={err} />
        <Button title={saved ? "Saved" : "Save"} onPress={save} disabled={!!problem || saved} />
      </Card>

      <Card label="Your place in the Necropolis">
        <Mono color={C.mute} size={13}>{memorial}</Mono>
        <P small dim>Your Final Word appears here after release, for anyone to read.</P>
      </Card>

      <Card label="This phone">
        {canBio && bioOn !== null && <>
          <Button title={bioOn ? `Turn off ${bioLabel}` : `Unlock with ${bioLabel}`} kind="ghost" onPress={toggleBio} />
          <P small dim>The vault key is kept in this phone's secure hardware. Your passphrase is still asked every two weeks.</P>
        </>}
        <Button title="Lock vault" kind="ghost" onPress={() => setKey(null)} />
        <Button title="Sign out" kind="ghost" onPress={signOut} />
        <P small dim>The vault locks itself after five minutes in the background.</P>
      </Card>

      <Card label="About">
        <Button small kind="quiet" title="Privacy policy" onPress={open("/privacy.html")} />
        <Button small kind="quiet" title="Terms of use" onPress={open("/terms.html")} />
        <Button small kind="quiet" title="Help and contact" onPress={open("/support.html")} />
      </Card>

      <Card label="Delete account" accent="danger">
        <P small dim>Erases your account and everything in it from the server: vault, Final Word, contacts and check-ins. Server backups are gone within 30 days.</P>
        <Field label="Account password" value={delPass} onChangeText={setDelPass} secureTextEntry autoComplete="password" />
        <Err e={delErr} />
        <Button title="Delete account" kind="danger" onPress={confirmDelete} disabled={!delPass} />
      </Card>
    </Screen>
  );
}
