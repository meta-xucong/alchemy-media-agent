import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL("../" + path, import.meta.url), "utf8");
function english() {
  const scope = {
    localStorage: { getItem: () => "en" }, addEventListener() {},
    document: { addEventListener() {}, createTreeWalker: () => ({ nextNode() {} }),
      documentElement: { nodeType: 1, hasAttribute() {}, matches() {} } },
    Node: { ELEMENT_NODE: 1, TEXT_NODE: 3 }, NodeFilter: { SHOW_ELEMENT: 1, SHOW_TEXT: 4 },
    MutationObserver: class { disconnect() {} observe() {} },
  };
  scope.window = scope;
  for (const file of ["alchemy-locale-en.js", "alchemy-locale.js"]) {
    runInNewContext(read("src_skeleton/app/static/" + file), scope);
  }
  return scope;
}
const { AlchemyLocale: { translate }, AlchemyUiMessages, AlchemyUiEnglish } = english();
function check(source) {
  const result = translate(source);
  assert.ok(result?.trim(), source);
  assert.doesNotMatch(result, /[\p{Script=Han}。；，]|undefined|\{\d+\}/u, source + " → " + result);
}

test("V3 available and upcoming cards, template selection and live notices", () => {
  for (const label of ["通用模板", "电商模板", "摄影师模板", "新媒体模板", "私域模板", "品牌 IP 模板"]) {
    check(label);
    check(label + "已选好，写一句目标就可以创建项目。");
  }
  check("适合海报、封面、活动图和品牌视觉，先把项目风格跑通。");
  check("上传商品图、说明想要的画面并选择数量；每张图片都按本次需求单独整理。");
  check("这个方向还在规划中，当前可以先用通用模板继续做图。");
  assert.equal(translate("已载入 620 个稀有风格预设。"), "Loaded 620 rare style presets.");
  assert.equal(translate("已载入 1 个稀有风格预设。"), "Loaded 1 rare style preset.");
  check("已加载 48 / 453 个案例。");
  check("已显示 24 / 620 个匹配风格，点击加载更多。");
  check("当前模板支持 1、3 张，已切换为 1 张；请确认数量后再提交。");
  assert.equal(translate("提示词：新媒体模板"), "Prompt: 新媒体模板");
});

test("every bundled Lab style has English card copy and accessible names", () => {
  const { styles } = JSON.parse(read("src_skeleton/app/data/rare_style_library.json"));
  assert.ok(styles.length >= 620);
  for (const style of styles) {
    const name = style["中文风格名"];
    check(name);
    check(style["类别"]);
    check(style["视觉DNA / 关键词"]);
    check("查看" + name + "样张");
    check("已选 · " + name + "、液态铬金属");
  }
});

test("every structured V2 card, preview and replacement list has English copy", () => {
  const { groups } = JSON.parse(read("custom_media_agent_2_0/provider_data/structured_templates.json"));
  for (const group of groups) {
    check(group.title);
    for (const item of group.cases) {
      check(item.title);
      check("放大预览 " + item.title);
      check("选用 " + item.title);
      check(item.purpose);
      check(item.replaceable.join("、"));
    }
  }
});

test("V2 catalog titles translate across scripts without rewriting brand names", () => {
  assert.equal(translate("電子レンジ大明神キャラ設定ポスター"), "Microwave Deity Character Design Poster");
  assert.match(translate("파리 가로등 기댄 감성 전신 포즈"), /Paris Streetlamp/);
  const title = "可口可乐百事雪碧品牌 KV 对比";
  const englishTitle = "Comparing Key Visuals for 可口可乐, 百事 and 雪碧";
  assert.equal(translate(title), englishTitle);
  for (const prefix of ["模板：", "选用 ", "放大预览 "]) {
    assert.ok(translate(prefix + title).endsWith(englishTitle), prefix);
  }
  assert.equal(translate("提示词：" + title), "Prompt: " + title);
});

test("catalog translations contain no Han text or lost dynamic slots", () => {
  for (const [source, value] of Object.entries(AlchemyUiEnglish)) {
    assert.doesNotMatch(value, /\p{Script=Han}/u, source);
  }
  for (const [source, value] of Object.entries(AlchemyUiMessages)) {
    const slots = text => (text.match(/\{\d+\}/gu) || []).sort();
    assert.deepEqual(slots(source), slots(value), source);
    check(source.replace(/\{(\d+)\}/gu, (_, index) => String(37 + Number(index))));
  }
});

test("English API examples use the shared service URL and server environment without embedding keys", () => {
  const sandbox = { document: { documentElement: { lang: "en" }, getElementById: () => null } };
  runInNewContext(read("src_skeleton/app/static/developer-api.js"), sandbox);
  for (const name of ["account-access", "api-access"]) {
    assert.match(read("src_skeleton/app/static/" + name + ".js"), /AlchemyDeveloper\.apiGenerationExample\(location\.origin\)/);
  }
  const sample = sandbox.AlchemyDeveloper.apiGenerationExample("https://ui.test", "not-a-key");
  assert.match(sample, /apiKey: process\.env\.ALCHEMY_API_KEY/);
  assert.match(sample, /const BASE_URL = "https:\/\/ui.test"/);
  assert.match(sample, /Only --generate permits a billable submission/);
  assert.match(sample, /Offline by default/);
  assert.match(sample, /Download redirect blocked/);
  assert.doesNotMatch(sample, /not-a-key|\\u751f|\p{Script=Han}/u);
});
