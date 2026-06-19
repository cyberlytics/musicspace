export const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

export async function json(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}
