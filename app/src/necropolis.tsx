import { useCallback, useEffect, useRef, useState } from "react";
import { FlatList, Pressable, RefreshControl, Text, View } from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import * as SecureStore from "expo-secure-store";
import { fetchNecropolis, type Grave } from "@antemortem/core";
import { C, Card, Em, Err, Eyebrow, F, Mono, P, Title } from "./ui";

export const fmt = (s: string) => new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

// Hiding is for this phone only: someone who doesn't want to see a Final Word again (App Store guideline 1.2).
// It isn't a report. Kept short because Android's secure store dislikes values over 2 KB.
const HIDDEN = "am_hidden_graves";
export const hidden = {
  get: async (): Promise<string[]> => { try { return JSON.parse((await SecureStore.getItemAsync(HIDDEN)) ?? "[]"); } catch { return []; } },
  add: async (h: string) => {
    const l = await hidden.get();
    if (!l.includes(h)) await SecureStore.setItemAsync(HIDDEN, JSON.stringify([...l, h].slice(-60)));
  },
};

/** Newest first, paged by cursor. Used by the Necropolis tab and the public /necropolis screen. */
export function NecropolisList({ tabs, header }: { tabs?: boolean; header?: React.ReactNode }) {
  const ins = useSafeAreaInsets(); const router = useRouter();
  const [items, setItems] = useState<Grave[]>([]); const [next, setNext] = useState<string | null>(null);
  const busy = useRef(false);   // onEndReached can fire again before a re-render: state would be stale here
  const [refreshing, setRefreshing] = useState(false); const [loaded, setLoaded] = useState(false);
  const [err, setErr] = useState<string | null>(null); const [hid, setHid] = useState<string[]>([]);

  const load = async (before?: string) => {
    if (busy.current) return;
    busy.current = true; setErr(null);
    if (!before) setRefreshing(loaded);
    try {
      const p = await fetchNecropolis({ before });
      setItems(i => (before ? [...i, ...p.results.filter(r => !i.some(x => x.handle === r.handle))] : p.results));
      setNext(p.next);
    } catch (e: any) { setErr(`Couldn't load the Necropolis. ${e.message ?? ""}`); }
    finally { busy.current = false; setRefreshing(false); setLoaded(true); }
  };
  useEffect(() => { load(); }, []);
  useFocusEffect(useCallback(() => { hidden.get().then(setHid); }, []));   // a Final Word hidden on its own screen

  return (
    <FlatList
      style={{ flex: 1, backgroundColor: C.bg }}
      contentContainerStyle={{ paddingHorizontal: 22, paddingTop: ins.top + 28, paddingBottom: tabs ? 32 : ins.bottom + 48 }}
      data={items.filter(i => !hid.includes(i.handle))}
      keyExtractor={i => i.handle}
      ItemSeparatorComponent={() => <View style={{ height: 14 }} />}
      ListHeaderComponent={
        <View style={{ gap: 14, marginBottom: 20 }}>
          {header}
          <Eyebrow>Published after death</Eyebrow>
          <Title>The <Em>Necropolis</Em></Title>
          <P dim>Final words from people who have died. Ante Mortem doesn't verify who wrote them, or that they died.</P>
          <Err e={err} />
        </View>
      }
      ListEmptyComponent={loaded && !err ? (
        <View style={{ alignItems: "center", paddingVertical: 40, gap: 10 }}>
          <Title size={30}><Em>Nobody here yet.</Em></Title>
          <P dim center>When someone's Final Word is released, it's published here.</P>
        </View>
      ) : undefined}
      renderItem={({ item }) => (
        <Pressable onPress={() => router.push({ pathname: "/necropolis/[handle]", params: { handle: item.handle } })}
          accessibilityRole="button" accessibilityLabel={`${item.name}'s Final Word`}>
          <Card>
            <Text style={{ fontFamily: F.display, fontSize: 26, lineHeight: 30, color: C.fg }}>{item.name}</Text>
            <Text style={{ fontFamily: F.display, fontSize: 18, lineHeight: 26, color: C.mute }} numberOfLines={4}>{item.excerpt}</Text>
            <Mono color={C.faint} size={12}>{fmt(item.released_at)}</Mono>
          </Card>
        </Pressable>
      )}
      onEndReached={() => { if (next) load(next); }}
      onEndReachedThreshold={0.5}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => load()} tintColor={C.ember} colors={[C.ember]} />}
    />
  );
}
