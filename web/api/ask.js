// Passes a question to the server that holds the graph. The server's address and key stay here, out of the page.
export const config = { maxDuration: 60 };

export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "Send a question." });
  const question = typeof req.body?.question === "string" ? req.body.question.slice(0, 401) : "";
  try {
    const reply = await fetch(`${process.env.GRAPH_URL}/api/ask`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-site-key": process.env.SITE_KEY, "x-visitor": req.headers["x-real-ip"] || "" },
      body: JSON.stringify({ question }),
      signal: AbortSignal.timeout(55000),
    });
    res.status(reply.status).json(await reply.json());
  } catch {
    res.status(503).json({ error: "Live questions are paused at the moment. The examples still work." });
  }
}
