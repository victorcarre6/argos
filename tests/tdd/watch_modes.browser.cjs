// Vérification navigateur sans Ollama ni Telegram : docs/wiki/concepts/watch-modes.md.
// Après le build : node tests/tdd/watch_modes.browser.cjs (playwright-core requis).
const assert = require("node:assert/strict");
const { createServer } = require("node:http");
const { readFile } = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");

const dist = path.resolve(__dirname, "../../web/dist");
const requests = [];
const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  if (url.pathname.startsWith("/api/")) {
    const mode = url.pathname.startsWith("/api/cyber/") ? "cyber" : "ai";
    const endpoint = url.pathname.replace(/^\/api(?:\/cyber)?/, "");
    requests.push({ mode, endpoint, method: request.method });
    const article = {
      id: "same-id", title: `Signal ${mode}`, summary: `Résumé ${mode}`,
      source: "Fixture", category: "Sécurité", url: "https://example.test/article",
      published_at: "2026-09-11T08:00:00Z", collected_at: "2026-09-11T08:00:00Z",
      score: 75, tags: ["securite"], keys: ["Cybersécurité"], priorité: 1, view: true,
    };
    let payload = {};
    if (endpoint.startsWith("/articles")) payload = { articles: [article] };
    else if (endpoint === "/sources") payload = {
      tags: { securite: ["security"] },
      categories: [{ name: "Sécurité", color: "#dc2626", sources: [{ name: "Fixture", url: "https://example.test/feed", keys: ["Cybersécurité"], priorité: 1 }] }],
    };
    else if (endpoint === "/stats") payload = {
      total: 1, sources: 1, collected_sources: 1, new_signals: 1,
      priority_one_recent: 1, priority_zero_recent: 0, last_collection: null,
    };
    else if (endpoint === "/summary") payload = {
      content: `# Rapport ${mode}`, updated_at: "2026-09-11T08:00:00Z", filename: `${mode}.md`,
    };
    else if (endpoint === "/refresh") payload = { running: false };
    else if (endpoint === "/health/app") payload = null;
    else if (endpoint === "/health/sources") payload = { sources: [] };
    else if (endpoint === "/collection/runs") payload = { runs: [] };
    else if (endpoint === "/views") payload = [];
    else if (endpoint.startsWith("/config/")) payload = { content: `name: ${mode}\n` };
    else if (endpoint === "/assistant") payload = { answer: `Réponse ${mode}`, sources: [], model: "fixture" };
    response.setHeader("Content-Type", "application/json");
    response.end(JSON.stringify(payload));
    return;
  }

  const relative = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
  const file = path.join(dist, relative);
  const mime = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml" };
  try {
    const content = await readFile(file);
    response.setHeader("Content-Type", mime[path.extname(file)] || "application/octet-stream");
    response.end(content);
  } catch {
    response.writeHead(404);
    response.end();
  }
});

(async () => {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.getByRole("heading", { name: "Rapport ai", exact: true }).waitFor();
    assert.equal(await page.getByRole("link", { name: /Télécharger/ }).getAttribute("href"), "/api/summary/download");
    await page.evaluate(() => {
      localStorage.setItem("argos-assistant-messages", JSON.stringify([
        { id: "legacy", role: "user", content: "Historique IA conservé" },
      ]));
      localStorage.setItem("argos-assistant-session", "legacy-ai-session");
    });

    // Le changement de page abandonne les requêtes et les états du mode précédent.
    requests.length = 0;
    await page.getByRole("button", { name: "Cybersécurité", exact: true }).click();
    await page.waitForURL("**/?mode=cyber");
    await page.getByRole("heading", { name: "Rapport cyber", exact: true }).waitFor();
    assert(requests.length > 0);
    assert(requests.every((request) => request.mode === "cyber"));
    assert.equal(await page.getByRole("link", { name: /Télécharger/ }).getAttribute("href"), "/api/cyber/summary/download");

    await page.getByRole("button", { name: "Assistants", exact: true }).click();
    assert.equal(await page.getByText("Historique IA conservé").count(), 0);
    const sessions = await page.evaluate(() => ({
      ai: localStorage.getItem("argos-assistant-session"),
      cyber: localStorage.getItem("argos-cyber-assistant-session"),
    }));
    assert.equal(sessions.ai, "legacy-ai-session");
    assert(sessions.cyber);
    assert.notEqual(sessions.ai, sessions.cyber);

    await page.getByRole("button", { name: "Config", exact: true }).click();
    await page.getByRole("button", { name: "YAML", exact: true }).click();
    await page.getByRole("textbox").waitFor();
    await page.waitForFunction(() => document.querySelector("textarea")?.value === "name: cyber\n");
    assert(requests.every((request) => request.mode === "cyber"));

    await page.getByRole("button", { name: "IA", exact: true }).click();
    await page.waitForURL(`http://127.0.0.1:${server.address().port}/`);
    await page.getByRole("heading", { name: "Rapport ai", exact: true }).waitFor();
    await page.getByRole("button", { name: "Assistants", exact: true }).click();
    await page.getByText("Historique IA conservé").waitFor();

    // Le sélecteur reste aligné avec le titre, y compris sur petit écran.
    for (const width of [1280, 375, 320]) {
      await page.setViewportSize({ width, height: 900 });
      const title = await page.getByRole("heading", { name: "Argos", exact: true }).boundingBox();
      const toggle = await page.getByRole("button", { name: "Cybersécurité", exact: true }).boundingBox();
      assert(Math.abs(title.y - toggle.y) < 35, `Alignement du header à ${width}px`);
      assert(toggle.x + toggle.width <= width, `Débordement du switch à ${width}px`);
    }
    if (process.env.ARGOS_SCREENSHOT) await page.screenshot({ path: process.env.ARGOS_SCREENSHOT });
    assert.deepEqual(errors, []);
    console.log("OK : modes, requêtes, téléchargements, YAML, sessions et header responsive");
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
