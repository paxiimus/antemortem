import { useState } from "react";
import { Link } from "expo-router";
import { useSetAtom } from "jotai";
import { api, setToken, tokenAtom, userAtom, type User } from "@antemortem/core";
import { tokenStore } from "@/platform";
import { rememberSignIn } from "@/signin";
import { Button, C, Em, Err, Eyebrow, Field, haptic, P, Screen, Title } from "@/ui";

export default function Login() {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [err, setErr] = useState<string | null>(null); const [sent, setSent] = useState(false);
  const setTok = useSetAtom(tokenAtom); const setUser = useSetAtom(userAtom);
  const go = async () => {
    setErr(null);
    try {
      const r = await api<User & { token: string }>("/auth/login", { method: "POST", json: { email, password } });
      rememberSignIn(password);
      setToken(r.token); await tokenStore.set(r.token); setUser(r); setTok(r.token);
    } catch (e: any) { haptic.fail(); setErr(e?.status === 429 ? e.message : "Wrong email or password."); }
  };
  const forgot = async () => {
    setErr(null);
    try { await api("/auth/reset", { method: "POST", json: { email } }); setSent(true); }
    catch { setErr("Couldn't send. Try again later."); }
  };
  return (
    <Screen>
      <Eyebrow color={C.faint}>ante mortem, adj. · made before death</Eyebrow>
      <Title size={52}>Ante Mortem<Em>.</Em></Title>
      <P dim>Have the final word. Sealed on your phone, published to the Necropolis when you're gone. Sign in, then your vault passphrase unlocks everything here.</P>
      <Field label="Email" value={email} onChangeText={setEmail} keyboardType="email-address" autoComplete="email" textContentType="emailAddress" returnKeyType="next" />
      <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" textContentType="password" onSubmitEditing={go} returnKeyType="go" />
      <Err e={err} />
      {sent && <P small dim>If that email has an account, a reset link is on its way. Your vault passphrase doesn't change.</P>}
      <Button title="Sign in" onPress={go} disabled={!email || !password} />
      <Button title="Forgot password" onPress={forgot} disabled={!email} kind="ghost" small />
      <Link href="/(auth)/register" style={{ color: C.ember, fontSize: 15, paddingVertical: 8 }}>No account? Create one.</Link>
      <Link href="/necropolis" style={{ color: C.mute, fontSize: 15, paddingVertical: 8 }}>Read the Necropolis</Link>
    </Screen>
  );
}
