// Who can open a vault entry, and when. Used when writing an entry and when changing one.
import { useState } from "react";
import { Pressable, TextInput, View } from "react-native";
import type { Access, Contact } from "@antemortem/core";
import { C, Chip, Eyebrow, Field, P, R, Row } from "./ui";

export const EVERYONE_AT_DEATH: Access = { everyone: true, contacts: [], release: "death", release_on: null, release_delay_days: null };

const UNITS = { days: 1, months: 30, years: 365 } as const;
type Unit = keyof typeof UNITS;
const fmtDate = (s: string) => new Date(`${s}T00:00:00Z`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
const delayText = (d: number) => d % 365 === 0 ? plural(d / 365, "year") : d % 30 === 0 ? plural(d / 30, "month") : plural(d, "day");

/** One line for an entry card: "Ana, Ben · 1 Jun 2040". */
export function describe(a: Access, contacts: Contact[]) {
  const who = a.everyone ? "Everyone" : contacts.filter(c => a.contacts.includes(c.id)).map(c => c.name.split(" ")[0]).join(", ") || "Nobody";
  const when = a.release === "date" && a.release_on ? `opens ${fmtDate(a.release_on)}`
    : a.release === "after_death" && a.release_delay_days ? `${delayText(a.release_delay_days)} after I die` : "when I die";
  return `${who} · ${when}`;
}

/** Why this access can't be saved, or null. */
export function accessProblem(a: Access): string | null {
  if (!a.everyone && a.contacts.length === 0) return "Choose who can open it.";
  if (a.release === "date") {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(a.release_on ?? "") || isNaN(Date.parse(a.release_on!))) return "Enter the date as YYYY-MM-DD.";
    if (a.release_on! <= new Date().toISOString().slice(0, 10)) return "Pick a date after today.";
  }
  if (a.release === "after_death" && !(a.release_delay_days! >= 1 && a.release_delay_days! <= 36500)) return "Between 1 day and 100 years.";
  return null;
}

const Pick = ({ on, label, onPress }: { on: boolean; label: string; onPress: () => void }) => (
  <Pressable onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: on }} hitSlop={4}>
    <Chip t={on ? "ember" : "mute"}>{label}</Chip>
  </Pressable>
);

export function AccessPicker({ contacts, value: a, onChange }: { contacts: Contact[]; value: Access; onChange: (a: Access) => void }) {
  const set = (p: Partial<Access>) => onChange({ ...a, ...p });
  const start = a.release_delay_days ?? 365;
  const [unit, setUnit] = useState<Unit>(start % 365 === 0 ? "years" : start % 30 === 0 ? "months" : "days");
  const [count, setCount] = useState(String(start / UNITS[unit]));
  const setDelay = (n: string, u: Unit) => { setCount(n); setUnit(u); set({ release_delay_days: Math.round(+n * UNITS[u]) || null }); };
  const toggle = (id: number) => {
    const cs = a.contacts.includes(id) ? a.contacts.filter(x => x !== id) : [...a.contacts, id];
    set({ everyone: cs.length === 0, contacts: cs });
  };

  return (
    <View style={{ gap: 12 }}>
      <Eyebrow>Who can open it</Eyebrow>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Pick on={a.everyone} label="Everyone" onPress={() => set({ everyone: true, contacts: [] })} />
        {contacts.map(c => <Pick key={c.id} on={!a.everyone && a.contacts.includes(c.id)} label={c.name.split(" ")[0]} onPress={() => toggle(c.id)} />)}
      </View>
      {a.everyone && <P small dim>{contacts.length ? "Every contact, including any you add later." : "No contacts yet. It goes to whoever you add."}</P>}

      <Eyebrow>When</Eyebrow>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Pick on={a.release === "death"} label="When I die" onPress={() => set({ release: "death" })} />
        <Pick on={a.release === "date"} label="On a date" onPress={() => set({ release: "date" })} />
        <Pick on={a.release === "after_death"} label="After I die" onPress={() => set({ release: "after_death", release_delay_days: Math.round(+count * UNITS[unit]) || null })} />
      </View>
      {a.release === "date" && (
        <Field label="Date (YYYY-MM-DD)" value={a.release_on ?? ""} onChangeText={v => set({ release_on: v.trim() })}
          keyboardType="numbers-and-punctuation" maxLength={10} placeholder="2040-06-01"
          hint="It opens on this date whether or not you're still alive. Change or delete it any time before." />
      )}
      {a.release === "after_death" && (
        <Row gap={8}>
          <TextInput value={count} onChangeText={n => setDelay(n.replace(/\D/g, ""), unit)} keyboardType="number-pad" maxLength={4}
            accessibilityLabel="How long after" selectionColor={C.ember}
            style={{ width: 72, backgroundColor: C.sunken, color: C.fg, borderColor: C.line, borderWidth: 1, borderRadius: R.md, paddingHorizontal: 12, paddingVertical: 10, fontSize: 17 }} />
          {(Object.keys(UNITS) as Unit[]).map(u => <Pick key={u} on={unit === u} label={u} onPress={() => setDelay(count, u)} />)}
        </Row>
      )}
    </View>
  );
}
