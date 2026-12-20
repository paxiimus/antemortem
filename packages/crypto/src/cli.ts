#!/usr/bin/env node
// Called by the Django worker: `cli.js tlock-decrypt <chainHash> <b64 tlock ciphertext>` → b64 key.
import { mainnetClient, timelockDecrypt } from "tlock-js";

// stdout carries the key and nothing else. tlock-js logs "beacon received: …" with console.log while
// decrypting, which would land in front of the key and make the backend's time-lock release fail.
console.log = console.error;

const [cmd, chain, b64ct] = process.argv.slice(2);
if (cmd !== "tlock-decrypt") { console.error("usage: tlock-decrypt <chain> <b64>"); process.exit(2); }
const client = mainnetClient();
// The note records the chain it was sealed to. If tlock-js ever changes its default chain, fail loudly
// rather than wait on rounds from the wrong network. (A non-hash argument, e.g. in a manual test, skips this.)
if (/^[0-9a-f]{64}$/.test(chain)) {
  const { hash } = await client.chain().info();
  if (hash !== chain) { console.error(`chain mismatch: sealed to ${chain}, client is ${hash}`); process.exit(3); }
}
const key = await timelockDecrypt(Buffer.from(b64ct, "base64").toString(), client);
process.stdout.write(Buffer.from(key).toString("base64"));
