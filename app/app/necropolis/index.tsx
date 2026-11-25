// Public: no account or unlock needed. Reached from the sign-in screen and https://<api>/necropolis links.
import { useRouter } from "expo-router";
import { NecropolisList } from "@/necropolis";
import { Button } from "@/ui";

export default function Necropolis() {
  const router = useRouter();
  return <NecropolisList header={router.canGoBack() ? <Button small kind="quiet" title="← Back" onPress={() => router.back()} /> : null} />;
}
