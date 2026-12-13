import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const path = file => new URL("../src_skeleton/app/" + file, import.meta.url);
const read = file => readFileSync(path(file), "utf8");
const file = { name: "reference.png", type: "image/png", size: 12 };
for (const [folder, script] of [["static", "app.js"], ["mobile_static", "mobile.js"]]) {
  const source = read(folder + "/" + script);
  function fixture() {
    const ctx = {
      messages: [], posts: [], granted: false, roles: ["style_reference"],
      document: { documentElement: { lang: "zh-CN" } },
      state: { assets: [], assetIds: [], selectedAssetRoles: ["style_reference"] },
      labState: { referenceAssets: [], referenceRole: "subject_reference" },
      simpleModeState: { v1: { files: [file] } },
      els: { assetInput: { files: [file] }, assetState: {} },
      confirm: message => { ctx.messages.push(message); return ctx.granted; },
      selectedAssetRolesFromDom: () => ctx.roles,
      simplePromptOrFallback: () => "logo", inferSimpleAssetRoles: () => ["logo_reference"],
      request: async (url, { body }) => {
        if (url.endsWith("/complete")) return { status: "ready", id: "a" + ctx.posts.length };
        if (!url.endsWith("/content")) ctx.posts.push(body);
        return { upload_url: "/test-upload", asset_id: "a" + ctx.posts.length };
      },
      uploadBinaryFile: async () => {}, fileToBase64: async () => "mock",
      isImageAssetFile: () => true, assetRolePriority: () => 50,
    };
    ctx.window = ctx;
    for (const name of ["renderAssetPanel", "renderAssetPreview", "scheduleMobileSummaryUpdate", "addEvent",
        "setLabBusy", "setLabReferenceOpen", "renderLabReferenceState", "updateLabNotice", "updateLabCountLabel",
        "validateLabReferenceFile", "showNotice", "updateSimpleNotice"]) ctx[name] = () => {};
    const code = ["handleAsset", "uploadV1AssetFile", "primaryAssetRole", "assetConsentPayload",
      "imageAssetPayload", "advancedAssetIntentPayload", "handleLabReferenceFiles", "uploadLabReferenceFile",
      "runV1SimpleMode", "mapV2RoleToV1Role"].map(name => {
        const start = source.search(new RegExp("^(async )?function " + name + "\\(", "m"));
        return start < 0 ? "" : source.slice(start, source.indexOf("\n}", start) + 2);
      });
    if (existsSync(path("static/asset-consent.js"))) code.unshift(read("static/asset-consent.js"));
    vm.runInNewContext(code.join("\n"), ctx);
    return ctx;
  }

  test(folder + " cancel V1 advanced, simple and Lab before sending the file, preserve prior assets", async () => {
    const ui = fixture();
    ui.state.assets.push({ asset_id: "old" });
    ui.labState.referenceAssets.push({ asset_id: "old" });
    await ui.handleAsset();
    await ui.handleLabReferenceFiles({ target: { files: [file] } });
    await ui.runV1SimpleMode();
    assert.equal(ui.posts.length, 0);
    assert.equal(ui.messages.length, 3);
    assert.match(ui.messages[2], /Logo/);
    assert.equal(ui.state.assets.length, 1);
    assert.equal(ui.labState.referenceAssets.length, 1);
  });

  test(folder + " grants only the active scope, asks again on escalation and on new uploads", async () => {
    const ui = fixture();
    ui.granted = true;
    ui.els.assetInput.files = [file, { ...file, name: "second.png" }];
    await ui.handleAsset();
    assert.equal(ui.posts.length, 2);
    for (const { consent } of ui.posts) {
      assert.equal(consent.user_confirmed_rights, true);
      assert.ok(!consent.commercial_use_allowed && !consent.portrait_identity_allowed && !consent.logo_or_trademark_allowed);
    }
    assert.equal(ui.imageAssetPayload().asset_intents.length, 2);
    assert.equal(ui.messages.length, 1);
    ui.roles = ["portrait_identity"];
    ui.granted = false;
    assert.throws(() => ui.imageAssetPayload(), /授权/);
    ui.granted = true;
    const portrait = ui.imageAssetPayload().asset_intents[0].consent;
    assert.ok(portrait.portrait_identity_allowed && !portrait.logo_or_trademark_allowed && !portrait.commercial_use_allowed);
    assert.equal(ui.messages.length, 3);
    ui.roles = ["logo_overlay", "style_reference"];
    const [logo, style] = ui.imageAssetPayload().asset_intents;
    assert.equal(logo.consent.logo_or_trademark_allowed, true);
    assert.ok(!logo.consent.portrait_identity_allowed && !style.consent.logo_or_trademark_allowed);
    assert.equal(ui.messages.length, 4);
    ui.granted = false;
    await ui.handleAsset();
    assert.equal(ui.posts.length, 2);
    assert.equal(ui.messages.length, 5);
  });

  test(folder + " Lab confirms a batch once and freezes its actual role, including in English", async () => {
    const ui = fixture();
    ui.granted = true;
    ui.document.documentElement.lang = "en";
    ui.labState.referenceRole = "logo_reference";
    const pending = ui.handleLabReferenceFiles({ target: { files: [file, file] } });
    ui.labState.referenceRole = "subject_reference";
    await pending;
    assert.equal(ui.messages.length, 1);
    assert.match(ui.messages[0], /trademark/i);
    assert.equal(ui.posts.length, 2);
    for (const { consent, role } of ui.posts) {
      assert.equal(role, "logo_reference");
      assert.equal(consent.logo_or_trademark_allowed, true);
      assert.ok(!consent.generated_or_owned && !consent.commercial_use_allowed && !consent.portrait_identity_allowed);
    }
    assert.ok(read(folder + "/index.html").includes("/static/asset-consent.js"));
  });
}
