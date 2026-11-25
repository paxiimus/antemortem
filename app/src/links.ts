import { Linking } from "react-native";

// Legal and help pages live on the landing site (site/ in the repo).
export const SITE = (process.env.EXPO_PUBLIC_SITE_URL ?? "https://antemortem.fyi").replace(/\/$/, "");
export const open = (path: string) => () => { Linking.openURL(`${SITE}${path}`).catch(() => {}); };
