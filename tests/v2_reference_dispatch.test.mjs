import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

for (const path of ['static/app.js', 'mobile_static/mobile.js']) {
  const source = readFileSync(new URL('../src_skeleton/app/' + path, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
  function load(name, context) {
    const declaration = source.indexOf('function ' + name + '(');
    const start = source.slice(declaration - 6, declaration) === 'async ' ? declaration - 6 : declaration;
    assert.ok(start >= 0);
    const end = source.indexOf('\n}\n', start) + 2;
    vm.runInContext(source.slice(start, end), context);
  }

  function deferred() {
    let resolve, reject;
    const promise = new Promise((done, fail) => { resolve = done; reject = fail; });
    return { promise, resolve, reject };
  }

  function setup(upload) {
    const calls = [];
    const messages = [];
    const state = { pendingAssetUploads: new Set(), failedAssetUploads: new Map(),
      uploadedAssets: [], selectedTemplateId: 'chosen-case', templates: [] };
    const noop = () => {};
    const context = vm.createContext({
      simpleModeState:{v2:{}}, v2State:state, els:{ v2CountInput:{value:'1'}, v2TraceId:{}, v2SelectedTemplateLabel:{},
        v2AssetInput:{ files:upload ? [{name:'source.png'}] : [] } },
      Event, buildV2UserPrompt:() => 'A red poster', v2HasGenerationInput:() => true,
      v2RequestedImageProvider:() => 'openai_gpt_image', v2PromptTransformMode:() => 'auto',
      ensureV2FavoriteReferenceAsset:async () => null, v2FavoriteReferencePayload:() => [],
      v2AssetPayload:() => state.uploadedAssets,
      submitV2Run:async (body) => { calls.push(body); throw new Error('end fixture after submission'); },
      updateV2Notice:(message) => messages.push(message), friendlyError:(error) => error.message,
      toggleV2Loading:noop, shouldShowV2ProfessionalProgress:() => false, renderV2RunPlaceholder:noop,
      clearV2RunResult:noop, clearV2FavoriteReference:noop, renderV2Templates:noop,
      renderV2AssetPanel:noop, hydrateV2TemplateVariables:noop, renderMobileV2Summary:noop,
      updateMobileV2CaseSelectionState:noop, renderV2CaseSummary:noop, scheduleMobileSummaryUpdate:noop,
      isImageAssetFile:() => true, v2PrimaryAssetRole:() => 'subject_reference',
      v2SelectedAssetStrength:() => 'required', renderV2AssetPreview:noop, resetV2AssetPreview:noop,
      uploadV2AssetFile:() => upload?.promise,
    });
    load('runV2Creative', context);
    load('v2UploadFileKey', context);
    load('handleV2Asset', context);
    load('clearV2Asset', context);
    return { context, state, calls, messages, uploading:upload ? context.handleV2Asset() : null };
  }

  test(path + ' waits for the pending upload and retains the chosen case', async () => {
    const upload = deferred();
    const { context, calls, uploading } = setup(upload);
    const running = context.runV2Creative();
    await new Promise(setImmediate);
    const submittedEarly = calls.length;
    upload.resolve({asset_id:'uploaded'});
    await Promise.all([uploading, running]);
    assert.equal(submittedEarly, 0);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].template_case_id, 'chosen-case');
    assert.equal(calls[0].assets[0]?.asset_id, 'uploaded');
  });

  test(path + ' still blocks submission after the failed upload settles', async () => {
    const upload = deferred();
    const { context, calls, uploading } = setup(upload);
    const running = context.runV2Creative();
    upload.reject(new Error('upload failed'));
    await Promise.all([uploading, running]);
    await context.runV2Creative();
    assert.equal(calls.length, 0);
  });

  test(path + ' unblocks only when the failed file is retried or removed', async () => {
    const upload = deferred();
    const { context, state, calls, uploading } = setup(upload);
    upload.reject(new Error('upload failed'));
    await uploading;

    const input = context.els.v2AssetInput;
    context.uploadV2AssetFile = async (file) => ({asset_id:file.name});
    input.files = [{name:'other.png'}];
    await context.handleV2Asset();
    await context.runV2Creative();
    assert.equal(calls.length, 0);

    await context.handleV2Asset([...state.failedAssetUploads.values()]);
    state.editSourceAssetId = 'source.png';
    await context.runV2Creative();
    assert.equal(calls.length, 1);
    assert.equal(calls[0].edit_source_asset_id, 'source.png');
    assert.equal(state.failedAssetUploads.size, 0);

    context.uploadV2AssetFile = async () => { throw new Error('second failure'); };
    input.files = [{name:'bad.png'}];
    await context.handleV2Asset();
    context.clearV2Asset();
    await context.runV2Creative();
    assert.equal(calls.length, 2);
    assert.equal(calls[1].assets.length, 0);
    assert.equal(calls[1].edit_source_asset_id, null);
  });

  test(path + ' clearing while an upload is pending discards late results and cancels the pending submission', async () => {
    const upload = deferred();
    const { context, state, calls, uploading } = setup(upload);
    const generating = context.runV2Creative();
    context.clearV2Asset();
    upload.resolve({asset_id:'discarded'});
    await Promise.all([uploading, generating]);
    assert.equal(state.uploadedAssets.length, 0);
    assert.equal(calls.length, 0);
  });

  test(path + ' submits a manually selected case without uploaded input', async () => {
    const { context, calls } = setup();
    await context.runV2Creative();
    assert.equal(calls.length, 1);
    assert.equal(calls[0].mode_hint, 'template_customize');
    assert.equal(calls[0].template_case_id, 'chosen-case');
    assert.equal(calls[0].assets.length, 0);
    assert.equal(calls[0].edit_source_asset_id, null);
  });

  test(path + ' uses the actual asset prepared from the selected history image', async () => {
    const { context, calls } = setup();
    context.ensureV2FavoriteReferenceAsset = async () => ({asset_id:'history-asset', source_output_id:'history-output'});
    context.v2FavoriteReferencePayload = (asset) => [{asset_id:asset.asset_id, role:'composition_reference'}];
    await context.runV2Creative();
    assert.equal(calls.length, 1);
    assert.equal(calls[0].edit_source_asset_id, 'history-asset');
    assert.equal(calls[0].assets[0].asset_id, 'history-asset');
  });

  test(path + ' a clear during history source preparation invalidates the queued click', async () => {
    const history = deferred();
    const { context, calls } = setup();
    context.ensureV2FavoriteReferenceAsset = () => history.promise;
    context.v2FavoriteReferencePayload = (asset) => [{asset_id:asset.asset_id}];
    const generation = context.runV2Creative();
    context.clearV2Asset();
    history.resolve({asset_id:'history-asset'});
    await generation;
    assert.equal(calls.length, 0);
  });

  test(path + ' ignores case details that arrive after another case was chosen', async () => {
    const { context, state, messages } = setup();
    const first = deferred();
    const second = deferred();
    context.v2Request = (url) => url.endsWith('/first') ? first.promise : second.promise;
    load('selectV2Template', context);
    const previous = context.selectV2Template('first');
    const current = context.selectV2Template('second');
    second.resolve({title:'Second'});
    await current;
    first.resolve({title:'First'});
    await previous;
    assert.equal(state.selectedTemplateId, 'second');
    assert.equal(state.selectedTemplateDetail.title, 'Second');
    assert.ok(messages.every((message) => !message.includes('First')));
  });
}
