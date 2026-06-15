import { SPOTIFY_BASE62 } from "./config.js";

export const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

export async function json(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

export function spotifyId(id) {
  const s = String(id ?? "").trim();
  const hex = s.replace(/^0x/i, "");

  if (!/^[0-9a-fA-F]{32}$/.test(hex)) return s;

  let n = BigInt(`0x${hex}`);
  let out = "";

  while (n > 0n) {
    out = SPOTIFY_BASE62[Number(n % 62n)] + out;
    n /= 62n;
  }

  return out.padStart(22, "0");
}
