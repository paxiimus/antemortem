// libsodium-wrappers-sumo's ESM build imports ./libsodium-sumo.mjs, which the package doesn't ship, so
// importing it in Node fails. Its CommonJS build is complete: send the import there instead. Tests only;
// the app uses react-native-libsodium, and the server's tlock CLI doesn't load libsodium.
import { createRequire, register } from "node:module";
import { pathToFileURL } from "node:url";

const cjs = pathToFileURL(createRequire(import.meta.url).resolve("libsodium-wrappers-sumo")).href;
register("data:text/javascript," + encodeURIComponent(
  `export async function resolve(s, c, next) {
     return s === "libsodium-wrappers-sumo" ? { url: ${JSON.stringify(cjs)}, shortCircuit: true } : next(s, c);
   }`));
