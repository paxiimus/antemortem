// The sign-in password reaches the server; the vault passphrase must not. Keep a hash of the password typed
// this session, so a new vault can refuse the same string. Memory only.
import { b64, sodium, utf8 } from "@antemortem/crypto";

let seen: string | null = null;
const h = (p: string) => b64(sodium.crypto_generichash(32, utf8(p), utf8("antemortem/signin-check")));
export const rememberSignIn = (password: string) => { seen = h(password); };
export const isSignInPassword = (p: string) => seen !== null && h(p) === seen;
