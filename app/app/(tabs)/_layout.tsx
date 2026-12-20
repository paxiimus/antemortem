import { Tabs } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import type { ColorValue } from "react-native";
import { C, F } from "@/ui";

type Icon = keyof typeof Ionicons.glyphMap;
const tab = (title: string, icon: Icon) => ({
  title,
  tabBarIcon: ({ color, focused }: { color: ColorValue; focused: boolean }) =>
    <Ionicons name={(focused ? icon.replace("-outline", "") : icon) as Icon} size={22} color={color as string} />,
});

export default function Layout() {
  return (
    <Tabs screenOptions={{
      headerShown: false,
      sceneStyle: { backgroundColor: C.bg },
      tabBarStyle: { backgroundColor: C.bg, borderTopColor: C.line },
      tabBarActiveTintColor: C.ember,
      tabBarInactiveTintColor: C.faint,
      tabBarLabelStyle: { fontFamily: F.monoMed, fontSize: 9.5, letterSpacing: 0.9, textTransform: "uppercase" },
    }}>
      <Tabs.Screen name="index" options={tab("Home", "pulse-outline")} />
      <Tabs.Screen name="note" options={tab("Final Word", "reader-outline")} />
      <Tabs.Screen name="vault" options={tab("Vault", "lock-closed-outline")} />
      <Tabs.Screen name="contacts" options={tab("Contacts", "people-outline")} />
      <Tabs.Screen name="necropolis-tab" options={tab("Necropolis", "flame-outline")} />
      <Tabs.Screen name="settings" options={{ href: null }} />{/* five tabs max: opened from Home */}
    </Tabs>
  );
}
