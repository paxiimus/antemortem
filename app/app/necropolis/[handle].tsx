// One Final Word. Public, like the list. Report and Hide are here for App Store guideline 1.2 and the Online Safety Act.
import { useEffect, useState } from "react";
import { ActivityIndicator, Alert, Platform, Pressable, Share, Text, View } from "react-native";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ApiError, fetchFinalWord, REPORT_REASONS, reportFinalWord, type FinalWordPage, type ReportReason } from "@antemortem/core";
import { fmt, hidden } from "@/necropolis";
import { Button, C, Card, Chip, Err, Eyebrow, F, Field, haptic, P, R, Row, Screen, Title } from "@/ui";

export default function FinalWord() {
  const { handle } = useLocalSearchParams<{ handle: string }>(); const router = useRouter();
  const [g, setG] = useState<FinalWordPage | null>(null); const [err, setErr] = useState<string | null>(null);
  const [reporting, setReporting] = useState(false); const [reason, setReason] = useState<ReportReason | null>(null);
  const [detail, setDetail] = useState(""); const [sent, setSent] = useState(false);

  useEffect(() => {
    fetchFinalWord(handle).then(setG, e => setErr(e instanceof ApiError && e.status === 404
      ? "This Final Word isn't published, or it was removed." : `Couldn't load it. ${e.message ?? ""}`));
  }, [handle]);

  const back = () => (router.canGoBack() ? router.back() : router.replace("/necropolis"));
  // iOS shares message and url separately (and shows both); Android only uses message.
  const share = () => {
    if (!g) return;
    const title = `${g.name}'s Final Word`;
    Share.share(Platform.OS === "ios" ? { message: title, url: g.url } : { message: `${title}: ${g.url}` }).catch(() => {});
  };
  const hide = () => Alert.alert("Hide this Final Word?", "It won't show in the Necropolis on this phone. To have it taken down, report it.", [
    { text: "Cancel", style: "cancel" },
    { text: "Hide", onPress: async () => { await hidden.add(handle); haptic.ok(); back(); } },
  ]);
  const send = async () => {
    setErr(null);
    try { await reportFinalWord(handle, reason!, detail.trim()); setSent(true); haptic.ok(); }
    catch (e: any) { haptic.fail(); setErr(`Couldn't send the report. ${e.message ?? ""}`); }
  };

  return (
    <Screen>
      <Button small kind="quiet" title="← Necropolis" onPress={back} />
      {!g ? (err ? <Err e={err} /> : <ActivityIndicator color={C.ember} style={{ marginTop: 40 }} />) : <>
        <Eyebrow>Final Word · {fmt(g.released_at)}</Eyebrow>
        <Title>{g.name}</Title>
        <View style={{ backgroundColor: C.raised, borderRadius: R.lg, borderWidth: 1, borderColor: C.line, borderLeftWidth: 2, borderLeftColor: C.ember, padding: 20 }}>
          <Text selectable style={{ fontFamily: F.display, fontSize: 22, lineHeight: 31, color: C.fg }}>{g.text}</Text>
        </View>
        <P small dim>
          {g.released_via === "timelock" ? "Published when their time lock opened." : "Published after every trusted contact confirmed their death."}
          {" "}Ante Mortem doesn't verify who wrote this, or that they died.
        </P>
        <Row gap={10}>
          <Button small kind="ghost" title="Share" onPress={share} />
          <Button small kind="ghost" title="Hide" onPress={hide} />
          <Button small kind="danger" title="Report" onPress={() => setReporting(true)} disabled={reporting} />
        </Row>
        {reporting && (sent ? (
          <Card label="Reported"><P dim>Thanks. We look at reports within 2 working days, and take down anything illegal as soon as we know.</P></Card>
        ) : (
          <Card label="Report this Final Word" accent="danger">
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {REPORT_REASONS.map(([k, label]) => (
                <Pressable key={k} onPress={() => setReason(k)} accessibilityRole="radio" accessibilityState={{ selected: reason === k }}>
                  <Chip t={reason === k ? "danger" : "mute"}>{label}</Chip>
                </Pressable>
              ))}
            </View>
            <Field label="Anything we should know (optional)" value={detail} onChangeText={setDetail} multiline autoCapitalize="sentences" maxLength={2000} />
            <Err e={err} />
            <Button title="Send report" kind="danger" onPress={send} disabled={!reason} />
          </Card>
        ))}
      </>}
    </Screen>
  );
}
