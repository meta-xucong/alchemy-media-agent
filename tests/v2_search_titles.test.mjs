import test from "node:test";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

test("the V2 index uses the same English titles as the website and workbench", () => {
  execFileSync(process.execPath, [
    fileURLToPath(new URL("../scripts/build_v2_search_titles.mjs", import.meta.url)), "--check",
  ]);
});
