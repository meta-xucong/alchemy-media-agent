// Export just the public gallery translations. V2 must not read the web app
// or load a JavaScript runtime when building its browsing index.
import { readFileSync, writeFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const data = new URL("../custom_media_agent_2_0/provider_data/", import.meta.url);
const read = name => JSON.parse(readFileSync(new URL(name, data), "utf8"));
const window = {};
runInNewContext(readFileSync(new URL("../src_skeleton/app/static/alchemy-locale-en.js", import.meta.url), "utf8"), {window});
const translations = {...window.AlchemyV2CaseTitles};
const lookup = title => window.AlchemyV2CaseTitles[title] || window.AlchemyUiEnglish[title];
for (const group of read("structured_templates.json").groups) {
  if (lookup(group.title)) translations[group.title] = lookup(group.title);
  for (const card of group.cases) {
    if (card.rights !== "alchemy_original_layout") continue;
    const english = lookup(card.title);
    if (!english) throw Error("Missing English V2 title for " + card.upstream_id);
    translations[card.title] = english;
  }
}
for (const {title} of read("structured_case_references.json").cases) {
  if (lookup(title)) translations[title] = lookup(title);
}
const file = new URL("search_titles_en.json", data);
const next = JSON.stringify(translations, Object.keys(translations).sort(), 2) + "\n";
if (process.argv.includes("--check")) {
  if (readFileSync(file, "utf8").replaceAll("\r\n", "\n") !== next) {
    throw Error("Refresh V2 title aliases with node scripts/build_v2_search_titles.mjs");
  }
} else writeFileSync(file, next);
