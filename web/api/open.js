// Opens one section, or one Act's changes, from the graph. No model is called and the law held does not change, so replies are cached.
export const config = { maxDuration: 30 };

export default async function handler(req, res) {
  const wanted = new URLSearchParams();
  for (const key of ["section", "act", "on"]) if (typeof req.query[key] === "string") wanted.set(key, req.query[key].slice(0, 300));
  try {
    const reply = await fetch(`${process.env.GRAPH_URL}/api/open?${wanted}`, { headers: { "x-site-key": process.env.SITE_KEY }, signal: AbortSignal.timeout(25000) });
    if (reply.ok) res.setHeader("Cache-Control", "public, s-maxage=3600, stale-while-revalidate=86400");
    res.status(reply.status).json(await reply.json());
  } catch {
    res.status(503).json({ error: "The graph does not answer at the moment. The examples still work." });
  }
}
