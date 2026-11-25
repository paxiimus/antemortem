// Public: no account or unlock needed. Reached from the sign-in screen and https://<api>/necropolis links.
import { useRouter } from "expo-router";
import { NecropolisList } from "@/necropolis";
import { Button } from "@/ui";

export default function Necropolis() {
  const router = useRouter();
  // Opened cold from a link there's nothing to go back to: "/" lands on sign-in, unlock or Home, whichever applies.
  const back = router.canGoBack() ? () => router.back() : () => router.replace("/");
  return <NecropolisList header={<Button small kind="quiet" title={router.canGoBack() ? "← Back" : "← Ante Mortem"} onPress={back} />} />;
}
