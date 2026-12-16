import { readFile } from "node:fs/promises";
import vm from "node:vm";

// Render the same code blocks as the website for the distribution and its tests.
const html = await readFile(new URL("../src_skeleton/app/static/api-access.html", import.meta.url), "utf8");
const blocks = Object.fromEntries([...html.matchAll(/<code id="([^"]+)">([\s\S]*?)<\/code>/g)]
  .map(([, k, value]) => [k, { textContent: value.replaceAll("&amp;", "&").replaceAll("&gt;", ">").replaceAll("&lt;", "<") }]));
const sandbox = { document: { getElementById: name => blocks[name] }, URL, TextEncoder, AbortSignal,
  fetch: (...args) => globalThis.fetch(...args) };
vm.runInNewContext(await readFile(new URL("../src_skeleton/app/static/developer-api.js", import.meta.url), "utf8"), sandbox);
export const guideSource = name => blocks[name].textContent.replaceAll("\r\n", "\n");
export const loadGuideExample = name => import("data:text/javascript;base64," + Buffer.from(guideSource(name)).toString("base64"));
export const { alchemyJson, apiGenerationExample } = sandbox.AlchemyDeveloper;
