const intensityMap = {
  swift: { label: "快速" },
  balanced: { label: "均衡" },
  studio: { label: "精修" },
  atelier: { label: "臻选" },
};

const qualityMap = {
  auto: "自动",
  low: "低",
  medium: "中",
  high: "高",
};

const geminiImageGenerationTemporarilyDisabled = true;
const geminiImageUnavailableReason = "Gemini 生图暂不可用，恢复后会重新开放。";
const geminiImageUnavailableShortLabel = "暂不可用";
const heroCopyByTab = {
  image: "AI 自动优化创作表达，快速生成高质感视觉内容。",
  v2: "智能中枢统筹创意策略，案例体系赋能品牌视觉升级。",
  lab: "探索各种创意玩法",
  v3: "场景特调、共享能力与中枢大脑协同，把简单需求变成可用的商业图片。",
  account: "账户资金、生成历史与消耗记录集中查看。",
};
const coffeeSamplePrompt = "生成 4 张日系清爽风格的咖啡产品海报，适配手机竖屏的";
const defaultImageCount = "1";
const coffeeSampleCount = "4";
const heroCarouselIntervalMs = 5000;
const historyPageSize = 24;
const historyFetchPageSize = 24;
const historyWindowSize = 72;
const accountV1HistoryWindow = 48;
const accountV2HistoryWindow = 72;
const heroHistoryPageSize = 8;
const v3ProjectHomePageSize = 9;
const v3ProjectFetchLimit = v3ProjectHomePageSize;
const v3HomePreviewRequestTimeoutMs = 30000;
const v3HomePreviewCacheMaxAgeMs = 5 * 60_000;
const v3ProjectCacheLimit = 80;
const v2TemplatePageSize = 16;
let v2StructuredLibrary = null;
const v2TemplateEagerImageCount = 6;
const v2HistoryPageSize = 24;
const v2HistoryFetchPageSize = 24;
const labStylePageSize = 16;
const labStyleEagerImageCount = 6;
const labPollIntervalMs = 3000;
const labPollMaxAttempts = 360;
const labDefaultGenerationIntervalSeconds = 8;
const labReferenceMaxBytes = 12 * 1024 * 1024;
const labReferenceMimeTypes = ["image/png", "image/jpeg", "image/webp"];
const labReferenceRoleLabels = {
  subject_reference: "主体参考",
  product_reference: "产品参考",
  style_material_reference: "风格/材质参考",
  composition_reference: "构图参考",
  logo_reference: "Logo/标识",
};
const labReferenceStrengthLabels = {
  required: "必须保留",
  strong: "强约束",
  soft: "轻参考",
};
const v2RunLongWaitAttempt = 120;
const localPortalHomeUrl = "http://127.0.0.1:18080/";
const productionPortalHomeUrl = "https://aiself.vip/";
const v2ApiBase = window.ALCHEMY_V2_API_BASE || `${window.location.origin}/api/v2`;
const v2MediaDisplayBase = window.ALCHEMY_V2_MEDIA_BASE || (isLocalAlchemyHost() ? "http://127.0.0.1:8020/api/v2" : v2ApiBase);
const v3ApiBase = window.ALCHEMY_V3_API_BASE || `${window.location.origin}/api/v3/creative-agent`;
const v3CanonicalVariationModes = Object.freeze([
  "auto",
  "selection_candidates",
  "delivery_suite",
  "creative_exploration",
  "format_layout_adaptation",
]);
const v3VariationModeAliases = Object.freeze({
  similar_options: "selection_candidates",
  suite_expansion: "delivery_suite",
  creative_explore: "creative_exploration",
  layout_adaptation: "format_layout_adaptation",
  format_adaptation: "format_layout_adaptation",
});
const v3ProjectStorageKey = "alchemy_v3_project_history_v1";
const v3HistoryStorageKey = "alchemy_v3_job_history_v1";
const veyraTokenStorageKey = "alchemy_veyra_access_token";
const veyraAccountStorageKey = "alchemy_veyra_account";
const pendingModuleRouteStorageKey = "alchemy_pending_module_route_v1";
const defaultVeyraLoginBaseUrl = "https://aiself.vip";

function isLocalAlchemyHost() {
  return ["127.0.0.1", "localhost", "::1", "[::1]"].includes(window.location.hostname);
}

const v2ProgressStages = [
  { key: "queued", label: "任务排队", short: "排队中", percent: 8 },
  { key: "planning", label: "中枢规划", short: "规划中", percent: 22 },
  { key: "retrieving_cases", label: "案例匹配", short: "匹配中", percent: 38 },
  { key: "composing_prompt", label: "提示词组合", short: "组词中", percent: 54 },
  { key: "safety_checking", label: "安全检查", short: "检查中", percent: 64 },
  { key: "generating", label: "图像生成", short: "出图中", percent: 76 },
  { key: "reviewing", label: "质量复检", short: "复检中", percent: 90 },
  { key: "completed", label: "完成", short: "已完成", percent: 100 },
  { key: "failed", label: "已停止", short: "已停止", percent: 100 },
];
const v2ProgressByKey = Object.fromEntries(v2ProgressStages.map((stage) => [stage.key, stage]));
const v2StatusStageMap = {
  queued: "queued",
  planning: "planning",
  retrieving_cases: "retrieving_cases",
  composing_prompt: "composing_prompt",
  safety_checking: "safety_checking",
  generating: "generating",
  reviewing: "reviewing",
  completed: "completed",
  failed: "failed",
  cancelled: "failed",
  blocked_by_policy: "failed",
  waiting_for_user: "reviewing",
};
const v1ProgressStages = [
  { key: "preparing", label: "准备需求", short: "准备中", percent: 8 },
  { key: "assets", label: "处理素材", short: "传图中", percent: 20 },
  { key: "submitting", label: "提交任务", short: "提交中", percent: 34 },
  { key: "queued", label: "任务排队", short: "排队中", percent: 46 },
  { key: "generating", label: "模型生成", short: "出图中", percent: 70 },
  { key: "postprocessing", label: "整理结果", short: "整理中", percent: 88 },
  { key: "ready", label: "完成", short: "已完成", percent: 100 },
  { key: "failed", label: "已停止", short: "已停止", percent: 100 },
];
const v1ProgressByKey = Object.fromEntries(v1ProgressStages.map((stage) => [stage.key, stage]));
const v1JobStatusStageMap = {
  created: "queued",
  queued: "queued",
  submitted: "queued",
  planning: "generating",
  safety_check: "postprocessing",
  generating: "generating",
  processing: "generating",
  postprocessing: "postprocessing",
  evaluating: "postprocessing",
  ready: "ready",
  failed: "failed",
  provider_not_configured: "failed",
  rejected: "failed",
  canceled: "failed",
};
const v2CategoryLabels = {
  "ad-creative": "广告创意",
  ecommerce: "电商主图",
  ui: "界面设计",
  poster: "海报",
  portrait: "人像",
  "brand-visual": "品牌视觉",
  "social-media": "社媒",
};
const v2TagLabels = {
  premium: "高级质感",
  luxury: "奢华",
  cinematic: "电影感",
  "studio-lighting": "棚拍布光",
  minimal: "极简",
  clean: "干净",
  commercial: "商业",
  product: "产品",
  typography: "文字版式",
  photorealistic: "写实",
  editorial: "杂志感",
  ecommerce: "电商",
  poster: "海报",
  portrait: "人像",
  ui: "UI",
  "brand-visual": "品牌视觉",
  "social-media": "社媒",
  "brand-safe": "品牌安全",
  "raw_image_not_final_asset": "参考图不可直用",
  "avoid_real_brand_copying": "避免真实品牌",
  "requires_portrait_authorization": "需肖像授权",
};
const v2PromptTransformModes = {
  auto: { label: "自动", hint: "系统按 V2 场景自动选择：手选模板走原样保框架；智能增强、修图和批量走增强保约束；不会自动进入探索。" },
  stable: { label: "原样", hint: "弱介入：保留 AI 输出的最终提示词，不额外包增强规则，适合做基准对比或看自然稳定效果。" },
  enhanced: { label: "增强", hint: "中介入：让 AI 优化创意提示词，并在生成前加保真守护，适合文字、Logo、尺寸或素材用途必须稳住的任务。" },
  exploration: { label: "探索", hint: "强创意介入：让 AI 主动换一种创意路径，例如角度、姿态、光影、背景层次或色彩氛围；适合找灵感和更大胆的备选方向。" },
};

const state = {
  sessionId: null,
  assetIds: [],
  assets: [],
  assetMode: "basic",
  selectedAssetRoles: ["style_reference"],
  currentJob: null,
  selectedOutputId: null,
  selectedRevisionSource: null,
  selectedSize: "",
  selectedFormat: "png",
  selectedQuality: "high",
  selectedIntensity: "balanced",
  selectedProvider: "openai_gpt_image",
  selectedLlmProvider: "openai",
  imageProviderReady: false,
  imageProviderCapabilities: {},
  providerSettings: null,
  heroHistoryItems: [],
  heroHistorySource: "v1",
  historyItems: [],
  historyTotal: 0,
  historyLoadingMore: false,
  historyFavoritesOnly: false,
  historyRenderLimit: historyPageSize,
  imageProgressStartedAt: null,
  imageProgressTimer: null,
  imageProgressLabel: "生成中",
  imageProgressStageKey: "preparing",
  imageProgressDetail: "",
  imageProgressType: "info",
  imageProgressNoticeKey: "",
};

const simpleModeState = {
  v1: { mode: "professional", files: [], running: false, progressStartedAt: null, progressTimer: null, progressStageKey: "preparing", progressDetail: "" },
  v2: { mode: "professional", files: [], running: false, progressStartedAt: null, progressTimer: null, progressStageKey: "queued", progressDetail: "" },
};

const v2State = {
  loaded: false,
  loading: false,
  health: null,
  providers: [],
  imageProviderCapabilities: [],
  orchestratorStatus: null,
  modelSettings: null,
  templateIndex: null,
  templateTotal: 0,
  templateNextCursor: null,
  templateHasMore: false,
  templateLoadingMore: false,
  templatePrefetchKey: "",
  templatePrefetchPromise: null,
  templatePrefetchPage: null,
  templateDetailCache: {},
  templates: [],
  visibleTemplates: [],
  history: [],
  historyTotal: 0,
  historyLoadEpoch: 0,
  historyLoadingMore: false,
  historyFavoritesOnly: false,
  selectedTemplateId: null,
  selectedTemplateDetail: null,
  favoriteReferenceItem: null,
  favoriteReferenceAsset: null,
  templateAutoFields: { subject: "", style: "", useCase: "" },
  activeCaseFacet: "all",
  caseSearchQuery: "",
  caseSearchFacets: [],
  caseSearchTotal: 0,
  templatePageSequence: 0,
  templateRenderLimit: v2TemplatePageSize,
  historyRenderLimit: v2HistoryPageSize,
  selectedRatio: "",
  uploadedAssets: [],
  pendingAssetUploads: new Set(),
  failedAssetUploads: new Map(),
  editSourceAssetId: null,
  currentRun: null,
  progressStartedAt: null,
  progressStageKey: "queued",
  progressDetail: "",
  progressType: "info",
  progressNoticeKey: "",
  progressTimer: null,
  promptTransformMode: "auto",
};

const labState = {
  loaded: false,
  loading: false,
  styles: [],
  limits: { maxSelectedStyles: 8, maxImagesPerStyle: 2, maxTotalImages: 12, maxConcurrentGenerations: 1, defaultGenerationIntervalSeconds: 8 },
  selectedStyleIds: [],
  activeModule: "",
  targetCount: 4,
  imagesPerStyle: 1,
  generationIntervalSeconds: labDefaultGenerationIntervalSeconds,
  mode: "minimal",
  styleFamily: "",
  freshness: "high",
  intentDirector: "auto",
  qualityEnhancement: "auto",
  seed: "",
  search: "",
  semanticSearchQuery: "",
  semanticSearchResults: [],
  semanticSearchSource: "",
  semanticSearchLoading: false,
  styleRenderLimit: labStylePageSize,
  styleLibraryOpen: true,
  referenceOpen: true,
  referenceAssets: [],
  referenceRole: "subject_reference",
  referenceStrength: "strong",
  referenceNotes: "",
  referenceUploading: false,
  aspectRatio: "square",
  history: [],
  historyLoaded: false,
  historyLoading: false,
  historyNextOffset: null,
  historyPageFailed: false,
  historyRefreshPending: false,
  currentSession: null,
  currentBoard: null,
  pollTimer: null,
  pollAttempt: 0,
  navOpen: false,
};

const v3State = {
  loaded: false,
  loading: false,
  view: "home",
  // A workspace is a browser/product surface, not a generation template or
  // runtime mode.  Only Professional projects may expose asset binding UI.
  workspaceMode: "standard",
  scenarios: [],
  templates: [],
  templateCatalogStatus: "idle",
  templateCatalogError: "",
  projects: [],
  projectsLoaded: false,
  projectsLoading: false,
  projectsLoadingMore: false,
  projectsNextCursor: null,
  projectsHasMore: false,
  projectsTotal: null,
  projectsLoadError: "",
  projectRenderLimit: v3ProjectHomePageSize,
  currentProject: null,
  projectCreationPending: false,
  projectDetailEpoch: 0,
  projectDetailProjectId: "",
  projectDetailAbortController: null,
  projectTimeline: [],
  selectedTemplate: "general_template",
  // Visual Assets belong to the user/workspace library.  Projects remain
  // template-led and may explicitly bind zero or more active asset versions.
  visualAssets: [],
  visualAssetsLoaded: false,
  visualAssetsLoading: false,
  visualAssetBusy: false,
  visualAssetsError: "",
  visualAssetSourceFiles: [],
  visualAssetSourcePreviewUrls: [],
  visualAssetPrimarySourceIndex: 0,
  visualAssetSourceFeedback: "",
  visualAssetCreateFeedback: "",
  visualAssetCreateAttempted: false,
  visualAssetWorkflowAssetId: "",
  visualAssetWorkflowStage: "idle",
  visualAssetWorkflowStartedAt: null,
  visualAssetWorkflowTimer: null,
  visualAssetLibraryExistingOpen: true,
  visualAssetLibraryCreateOpen: false,
  visualAssetLibraryExpandedAssetId: "",
  characterCardRunAll: false,
  characterCardBusyModule: "",
  characterCardBodySource: "brain_inferred",
  characterCardGenerationChannel: "provider",
  projectVisualAssetBindings: [],
  projectVisualAssetBindingState: "empty",
  projectVisualAssetBindingsLoading: false,
  selectedVisualAssetId: "",
  createVisualAssetBindingId: "",
  selectedBrandMemory: null,
  selectedScenario: "general_creative",
  selectedPreset: "campaign_poster",
  selectedVariationMode: "auto",
  photographerProfiles: [],
  photographerProfilesLoaded: false,
  selectedPhotographerProfileId: "general_photography",
  confirmedPhotographerProfileId: "",
  confirmedPhotographerProfileVersion: "",
  photographerProfilesError: "",
  selectedPhotographyScene: "portrait",
  selectedPhotographyReferenceRole: "face_reference",
  generationCount: 2,
  selectedSize: "",
  activeProjectStep: "compose",
  files: [],
  uploadedAssets: [],
  currentJob: null,
  ecommerceSubmissionReceipt: null,
  ecommerceSubmissionDiagnostic: "",
  ecommerceSubmissionErrorProjectId: "",
  projectOutputItems: [],
  projectOutputs: [],
  projectOutputsSurface: "none",
  projectReviewOutputs: [],
  resultItems: [],
  selectedResult: null,
  pendingNegativeFeedbackOutputId: "",
  brandMemoryProposal: null,
  history: [],
  historyLoaded: false,
  historyLoading: false,
  imageHistory: [],
  imageHistoryLoaded: false,
  imageHistorySurface: "none",
  imageHistoryLoading: false,
  imageHistoryError: "",
  projectOutputsRequest: null,
  projectOutputsRequestOwner: null,
  projectOutputsRequestKey: "",
  activeHistoryProjectId: "",
  historyModalEpoch: 0,
  uploadFingerprints: {},
  progressStartedAt: null,
  progressStageKey: "queued",
  progressDetail: "",
  progressType: "info",
  progressTimer: null,
  recoverPollTimer: null,
  recoverPollAttempt: 0,
  ecommerceGenerationEpoch: 0,
  ecommerceGenerationSession: null,
  projectRecoveryKey: "",
  longRunNoticeKey: "",
  presetByScenario: {
    general_creative: "campaign_poster",
  },
};

const veyraState = {
  account: null,
  history: [],
  usage: [],
  usedTemplates: [],
  loading: false,
  authPolicy: null,
};

function isGeminiImageTemporarilyDisabled(provider) {
  return geminiImageGenerationTemporarilyDisabled && provider === "gemini_image";
}

function safeImageProviderPreference(provider, fallback = "openai_gpt_image") {
  const allowed = ["auto", "openai_gpt_image", "doubao_image", "gemini_image", "mock_image"];
  if (!allowed.includes(provider)) return fallback;
  return isGeminiImageTemporarilyDisabled(provider) ? fallback : provider;
}

let providerSaveTimer = null;
let providerChangeVersion = 0;
let heroCarouselTimer = null;
let heroCarouselIndex = 0;
let activeTabName = "image";
let accountReturnTabName = "image";
let activeLightboxActions = [];

const els = {
  brandHomeLink: document.querySelector("#brandHomeLink"),
  headerAdminSettingsLink: document.querySelector("#headerAdminSettingsLink"),
  sessionLabel: document.querySelector("#sessionLabel"),
  tabs: document.querySelectorAll("[data-tab]"),
  panels: document.querySelectorAll("[data-panel]"),
  labNavMenu: document.querySelector(".lab-nav-menu"),
  labNavTab: document.querySelector(".lab-nav-menu [data-tab='lab']"),
  labNavDropdown: document.querySelector(".lab-nav-dropdown"),
  heroLine: document.querySelector(".hero-line"),
  providerList: document.querySelector("#providerList"),
  v2HealthState: document.querySelector("#v2HealthState"),
  v2ProviderState: document.querySelector("#v2ProviderState"),
  v2ProviderMeta: document.querySelector("#v2ProviderMeta"),
  v2IndexState: document.querySelector("#v2IndexState"),
  v2SyncMeta: document.querySelector("#v2SyncMeta"),
  v2InheritedProviderState: document.querySelector("#v2InheritedProviderState"),
  v2InheritedModelMeta: document.querySelector("#v2InheritedModelMeta"),
  v2ProviderModelState: document.querySelector("#v2ProviderModelState"),
  v2ModelSummary: document.querySelector("#v2ModelSummary"),
  v2ImageActiveLabel: document.querySelector("#v2ImageActiveLabel"),
  v2OpenaiImageState: document.querySelector("#v2OpenaiImageState"),
  v2DoubaoImageState: document.querySelector("#v2DoubaoImageState"),
  v2GeminiImageState: document.querySelector("#v2GeminiImageState"),
  v2BrainActiveLabel: document.querySelector("#v2BrainActiveLabel"),
  v2BrainModelState: document.querySelector("#v2BrainModelState"),
  v2ImageProviderInput: document.querySelector("#v2ImageProviderInput"),
  v2AgentModelInput: document.querySelector("#v2AgentModelInput"),
  v2ClaudeModelInput: document.querySelector("#v2ClaudeModelInput"),
  v2ClaudeFallbackModelInput: document.querySelector("#v2ClaudeFallbackModelInput"),
  v2CaseIntelligenceProviderInput: document.querySelector("#v2CaseIntelligenceProviderInput"),
  v2CaseIntelligenceModelInput: document.querySelector("#v2CaseIntelligenceModelInput"),
  v2ReviewModelInput: document.querySelector("#v2ReviewModelInput"),
  v2ModelApplyBtn: document.querySelector("#v2ModelApplyBtn"),
  v2RefreshBtn: document.querySelector("#v2RefreshBtn"),
  v2SeedSyncBtn: document.querySelector("#v2SeedSyncBtn"),
  v2RemoteSyncBtn: document.querySelector("#v2RemoteSyncBtn"),
  v2TemplateCount: document.querySelector("#v2TemplateCount"),
  v2TemplateSearch: document.querySelector("#v2TemplateSearch"),
  v2TemplateSearchBtn: document.querySelector("#v2TemplateSearchBtn"),
  v2SearchThinking: document.querySelector("#v2SearchThinking"),
  v2CaseFacetBar: document.querySelector("#v2CaseFacetBar"),
  v2TemplateGrid: document.querySelector("#v2TemplateGrid"),
  v2PromptInput: document.querySelector("#v2PromptInput"),
  v2PromptTransformState: document.querySelector("#v2PromptTransformState"),
  v2PromptTransformHint: document.querySelector("#v2PromptTransformHint"),
  v2NoticeBar: document.querySelector("#v2NoticeBar"),
  v2ProgressPanel: document.querySelector("#v2ProgressPanel"),
  v2ProgressTitle: document.querySelector("#v2ProgressTitle"),
  v2ProgressElapsed: document.querySelector("#v2ProgressElapsed"),
  v2ProgressFill: document.querySelector("#v2ProgressFill"),
  v2ProgressSteps: document.querySelector("#v2ProgressSteps"),
  v2ProgressDetail: document.querySelector("#v2ProgressDetail"),
  v1ProgressPanel: document.querySelector("#v1ProgressPanel"),
  v1ProgressTitle: document.querySelector("#v1ProgressTitle"),
  v1ProgressElapsed: document.querySelector("#v1ProgressElapsed"),
  v1ProgressFill: document.querySelector("#v1ProgressFill"),
  v1ProgressSteps: document.querySelector("#v1ProgressSteps"),
  v1ProgressDetail: document.querySelector("#v1ProgressDetail"),
  v2RunBtn: document.querySelector("#v2RunBtn"),
  v2SelectedTemplateLabel: document.querySelector("#v2SelectedTemplateLabel"),
  v2PickFavoriteReferenceBtn: document.querySelector("#v2PickFavoriteReferenceBtn"),
  v2ClearFavoriteReferenceBtn: document.querySelector("#v2ClearFavoriteReferenceBtn"),
  v2FavoriteReferenceCard: document.querySelector("#v2FavoriteReferenceCard"),
  v2FavoriteReferenceLabel: document.querySelector("#v2FavoriteReferenceLabel"),
  v2FavoriteReferenceState: document.querySelector("#v2FavoriteReferenceState"),
  v2FavoriteReferenceHint: document.querySelector("#v2FavoriteReferenceHint"),
  v2CountInput: document.querySelector("#v2CountInput"),
  v2CountValue: document.querySelector("#v2CountValue"),
  v2AssetInput: document.querySelector("#v2AssetInput"),
  v2AssetName: document.querySelector("#v2AssetName"),
  v2AssetPreview: document.querySelector("#v2AssetPreview"),
  v2AssetPreviewLabel: document.querySelector("#v2AssetPreviewLabel"),
  v2AssetState: document.querySelector("#v2AssetState"),
  v2AssetStrengthInput: document.querySelector("#v2AssetStrengthInput"),
  v2AssetNotesInput: document.querySelector("#v2AssetNotesInput"),
  v2AssetList: document.querySelector("#v2AssetList"),
  v2ClearAssetBtn: document.querySelector("#v2ClearAssetBtn"),
  v2AssetLockHint: document.querySelector("#v2AssetLockHint"),
  v2ClearTemplateBtn: document.querySelector("#v2ClearTemplateBtn"),
  v2SubjectInput: document.querySelector("#v2SubjectInput"),
  v2StyleInput: document.querySelector("#v2StyleInput"),
  v2UseCaseInput: document.querySelector("#v2UseCaseInput"),
  v2SelectedCases: document.querySelector("#v2SelectedCases"),
  v2BrainPanel: document.querySelector("#v2BrainPanel"),
  v2PromptPlan: document.querySelector("#v2PromptPlan"),
  v2Outputs: document.querySelector("#v2Outputs"),
  v2TraceId: document.querySelector("#v2TraceId"),
  v2HistoryCount: document.querySelector("#v2HistoryCount"),
  v2HistoryFavoritesOnly: document.querySelector("#v2HistoryFavoritesOnly"),
  v2RefreshHistoryBtn: document.querySelector("#v2RefreshHistoryBtn"),
  v2HistoryGrid: document.querySelector("#v2HistoryGrid"),
  labStyleCount: document.querySelector("#labStyleCount"),
  labLimitsLabel: document.querySelector("#labLimitsLabel"),
  labHomePanel: document.querySelector("#labHomePanel"),
  rareStyleExplorerPanel: document.querySelector("#rareStyleExplorerPanel"),
  labIdeaInput: document.querySelector("#labIdeaInput"),
  labNoticeBar: document.querySelector("#labNoticeBar"),
  labIntentSummary: document.querySelector("#labIntentSummary"),
  labIntentSummaryTitle: document.querySelector("#labIntentSummaryTitle"),
  labIntentSummaryText: document.querySelector("#labIntentSummaryText"),
  labTargetCountInput: document.querySelector("#labTargetCountInput"),
  labTargetCountValue: document.querySelector("#labTargetCountValue"),
  labImagesPerStyleInput: document.querySelector("#labImagesPerStyleInput"),
  labImagesPerStyleValue: document.querySelector("#labImagesPerStyleValue"),
  labIntervalInput: document.querySelector("#labIntervalInput"),
  labIntervalValue: document.querySelector("#labIntervalValue"),
  labModeInput: document.querySelector("#labModeInput"),
  labFamilyInput: document.querySelector("#labFamilyInput"),
  labFreshnessInput: document.querySelector("#labFreshnessInput"),
  labIntentDirectorInput: document.querySelector("#labIntentDirectorInput"),
  labQualityEnhancementInput: document.querySelector("#labQualityEnhancementInput"),
  labSeedInput: document.querySelector("#labSeedInput"),
  labStyleSearchInput: document.querySelector("#labStyleSearchInput"),
  labStyleSearchBtn: document.querySelector("#labStyleSearchBtn"),
  labStyleSearchThinking: document.querySelector("#labStyleSearchThinking"),
  labClearStylesBtn: document.querySelector("#labClearStylesBtn"),
  labStyleLibraryToggleBtn: document.querySelector("#labStyleLibraryToggleBtn"),
  labStyleLibraryPanel: document.querySelector("#labStyleLibraryPanel"),
  labReferenceToggleBtn: document.querySelector("#labReferenceToggleBtn"),
  labReferencePanel: document.querySelector("#labReferencePanel"),
  labReferenceCountLabel: document.querySelector("#labReferenceCountLabel"),
  labReferenceInput: document.querySelector("#labReferenceInput"),
  labReferenceRoleInput: document.querySelector("#labReferenceRoleInput"),
  labReferenceStrengthInput: document.querySelector("#labReferenceStrengthInput"),
  labReferenceNotesInput: document.querySelector("#labReferenceNotesInput"),
  labReferenceState: document.querySelector("#labReferenceState"),
  labReferenceList: document.querySelector("#labReferenceList"),
  labImageCountLabel: document.querySelector("#labImageCountLabel"),
  labGenerateBtn: document.querySelector("#labGenerateBtn"),
  labResetBtn: document.querySelector("#labResetBtn"),
  labStyleGrid: document.querySelector("#labStyleGrid"),
  labSessionState: document.querySelector("#labSessionState"),
  labProgress: document.querySelector("#labProgress"),
  labComparisonGrid: document.querySelector("#labComparisonGrid"),
  labHistoryCount: document.querySelector("#labHistoryCount"),
  labRefreshHistoryBtn: document.querySelector("#labRefreshHistoryBtn"),
  labLoadMoreHistoryBtn: document.querySelector("#labLoadMoreHistoryBtn"),
  labHistoryGrid: document.querySelector("#labHistoryGrid"),
  v3HomeView: document.querySelector("#v3HomeView"),
  v3StandardHomeSurface: document.querySelector("#v3StandardHomeSurface"),
  v3ProfessionalHomeSurface: document.querySelector("#v3ProfessionalHomeSurface"),
  v3ProjectHub: document.querySelector("#v3ProjectHub"),
  v3ProfessionalProjectHubSlot: document.querySelector("#v3ProfessionalProjectHubSlot"),
  v3HomeEyebrow: document.querySelector("#v3HomeEyebrow"),
  v3HomeTitle: document.querySelector("#v3HomeTitle"),
  v3HomeIntro: document.querySelector("#v3HomeIntro"),
  v3HistoryEyebrow: document.querySelector("#v3HistoryEyebrow"),
  v3HistoryTitle: document.querySelector("#v3HistoryTitle"),
  v3HistoryIntro: document.querySelector("#v3HistoryIntro"),
  v3WorkspaceView: document.querySelector("#v3WorkspaceView"),
  v3ScenarioGrid: document.querySelector("#v3ScenarioGrid"),
  v3TemplateChooser: document.querySelector("#v3TemplateChooser"),
  v3OpenVisualAssetLibraryBtn: document.querySelector("#v3OpenVisualAssetLibraryBtn"),
  v3CreateVisualAssetShortcutBtn: document.querySelector("#v3CreateVisualAssetShortcutBtn"),
  v3VisualAssetLibrarySummary: document.querySelector("#v3VisualAssetLibrarySummary"),
  v3VisualAssetLibraryDialog: document.querySelector("#v3VisualAssetLibraryDialog"),
  v3CloseVisualAssetLibraryDialogBtn: document.querySelector("#v3CloseVisualAssetLibraryDialogBtn"),
  v3RefreshVisualAssetsBtn: document.querySelector("#v3RefreshVisualAssetsBtn"),
  v3VisualAssetLibraryStatus: document.querySelector("#v3VisualAssetLibraryStatus"),
  v3VisualAssetLibraryCards: document.querySelector("#v3VisualAssetLibraryCards"),
  v3VisualAssetLibraryList: document.querySelector("#v3VisualAssetLibraryList"),
  v3VisualAssetLibraryPanel: document.querySelector("#v3VisualAssetLibraryPanel"),
  v3VisualAssetCreateToggle: document.querySelector("[data-v3-visual-asset-action=\"toggle-create-asset\"]"),
  v3VisualAssetCreateForm: document.querySelector("#v3VisualAssetCreateForm"),
  v3VisualAssetNameInput: document.querySelector("#v3VisualAssetNameInput"),
  v3VisualAssetRootInput: document.querySelector("#v3VisualAssetRootInput"),
  v3VisualAssetSourceSummary: document.querySelector("#v3VisualAssetSourceSummary"),
  v3VisualAssetSourceList: document.querySelector("#v3VisualAssetSourceList"),
  v3VisualAssetSourceFeedback: document.querySelector("#v3VisualAssetSourceFeedback"),
  v3VisualAssetCreateFeedback: document.querySelector("#v3VisualAssetCreateFeedback"),
  v3VisualAssetIntentInput: document.querySelector("#v3VisualAssetIntentInput"),
  v3CharacterCardGenerationChannelInput: document.querySelector("#v3CharacterCardGenerationChannelInput"),
  v3VisualAssetConsentInput: document.querySelector("#v3VisualAssetConsentInput"),
  v3VisualAssetCreateBtn: document.querySelector("#v3VisualAssetCreateBtn"),
  v3VisualAssetWorkflowPanel: document.querySelector("#v3VisualAssetWorkflowPanel"),
  v3VisualAssetWorkflowTitle: document.querySelector("#v3VisualAssetWorkflowTitle"),
  v3VisualAssetWorkflowDetail: document.querySelector("#v3VisualAssetWorkflowDetail"),
  v3VisualAssetWorkflowProgress: document.querySelector("#v3VisualAssetWorkflowProgress"),
  v3VisualAssetWorkflowSteps: document.querySelector("#v3VisualAssetWorkflowSteps"),
  v3VisualAssetWorkflowActivateBtn: document.querySelector("#v3VisualAssetWorkflowActivateBtn"),
  v3VisualAssetWorkflowRetryBtn: document.querySelector("#v3VisualAssetWorkflowRetryBtn"),
  v3CharacterCardWorkspace: document.querySelector("#v3CharacterCardWorkspace"),
  v3CharacterCardTitle: document.querySelector("#v3CharacterCardTitle"),
  v3CharacterCardDetail: document.querySelector("#v3CharacterCardDetail"),
  v3CharacterCardStatus: document.querySelector("#v3CharacterCardStatus"),
  v3CharacterCardProgressFill: document.querySelector("#v3CharacterCardProgressFill"),
  v3CharacterCardProgressText: document.querySelector("#v3CharacterCardProgressText"),
  v3CharacterCardModules: document.querySelector("#v3CharacterCardModules"),
  v3CharacterCardBodyControls: document.querySelector("#v3CharacterCardBodyControls"),
  v3CharacterCardBodyFacts: document.querySelector("#v3CharacterCardBodyFacts"),
  v3CharacterCardRunAllBtn: document.querySelector("#v3CharacterCardRunAllBtn"),
  v3CloseCharacterCardBtn: document.querySelector("#v3CloseCharacterCardBtn"),
  v3SelectedBrandMemoryBar: document.querySelector("#v3SelectedBrandMemoryBar"),
  v3CreateVisualAssetBindingPanel: document.querySelector("#v3CreateVisualAssetBindingPanel"),
  v3CreateVisualAssetBindingChoices: document.querySelector("#v3CreateVisualAssetBindingChoices"),
  v3NewProjectGoalLabel: document.querySelector("#v3NewProjectGoalLabel"),
  v3NewProjectGoalHint: document.querySelector("#v3NewProjectGoalHint"),
  v3NewProjectGoalInput: document.querySelector("#v3NewProjectGoalInput"),
  v3NewProjectBtn: document.querySelector("#v3NewProjectBtn"),
  v3ProjectList: document.querySelector("#v3ProjectList"),
  v3ProjectCount: document.querySelector("#v3ProjectCount"),
  v3RefreshProjectsBtn: document.querySelector("#v3RefreshProjectsBtn"),
  v3ProjectDetailPanel: document.querySelector("#v3ProjectDetailPanel"),
  v3ProjectTitle: document.querySelector("#v3ProjectTitle"),
  v3ProjectGoal: document.querySelector("#v3ProjectGoal"),
  v3ProjectStyleChips: document.querySelector("#v3ProjectStyleChips"),
  v3ProjectSnapshot: document.querySelector("#v3ProjectSnapshot"),
  v3ProjectVisualAssetPanel: document.querySelector("#v3ProjectVisualAssetPanel"),
  v3ProjectVisualAssetSummary: document.querySelector("#v3ProjectVisualAssetSummary"),
  v3ContinueProfessionalProjectBtn: document.querySelector("#v3ContinueProfessionalProjectBtn"),
  v3ManageVisualAssetsFromBindingBtn: document.querySelector("#v3ManageVisualAssetsFromBindingBtn"),
  v3OpenProjectVisualAssetDialogBtn: document.querySelector("#v3OpenProjectVisualAssetDialogBtn"),
  v3VisualAssetBindingDialog: document.querySelector("#v3VisualAssetBindingDialog"),
  v3CloseVisualAssetBindingDialogBtn: document.querySelector("#v3CloseVisualAssetBindingDialogBtn"),
  v3VisualAssetBindingChoices: document.querySelector("#v3VisualAssetBindingChoices"),
  v3VisualAssetBindingDialogHint: document.querySelector("#v3VisualAssetBindingDialogHint"),
  v3ConfirmVisualAssetBindingBtn: document.querySelector("#v3ConfirmVisualAssetBindingBtn"),
  v3ClearProjectVisualAssetBindingBtn: document.querySelector("#v3ClearProjectVisualAssetBindingBtn"),
  v3ProjectOutputBoard: document.querySelector("#v3ProjectOutputBoard"),
  v3PhotographyRoleBoard: document.querySelector("#v3PhotographyRoleBoard"),
  v3UsefulReferenceBoard: document.querySelector("#v3UsefulReferenceBoard"),
  v3ProjectWorkflow: document.querySelector("#v3ProjectWorkflow"),
  v3WorkflowArtifacts: document.querySelector("#v3WorkflowArtifacts"),
  v3ProjectNextActions: document.querySelector("#v3ProjectNextActions"),
  v3BrandMemoryPanel: document.querySelector("#v3BrandMemoryPanel"),
  v3ProjectDeleteBtn: document.querySelector("#v3ProjectDeleteBtn"),
  v3PersistentDisplayRegion: document.querySelector("#v3PersistentDisplayRegion"),
  v3StepCards: document.querySelector("#v3StepCards"),
  v3ProjectSubpage: document.querySelector("#v3ProjectSubpage"),
  v3SubpageTitle: document.querySelector("#v3SubpageTitle"),
  v3SubpageIntro: document.querySelector("#v3SubpageIntro"),
  v3SubpageBody: document.querySelector("#v3SubpageBody"),
  v3CloseSubpageBtn: document.querySelector("#v3CloseSubpageBtn"),
  v3ProjectTimeline: document.querySelector("#v3ProjectTimeline"),
  v3HistoryCount: document.querySelector("#v3HistoryCount"),
  v3RefreshHistoryBtn: document.querySelector("#v3RefreshHistoryBtn"),
  v3HistoryList: document.querySelector("#v3HistoryList"),
  v3ProjectHistoryModal: document.querySelector("#v3ProjectHistoryModal"),
  v3ProjectHistoryCloseBtn: document.querySelector("#v3ProjectHistoryCloseBtn"),
  v3ProjectHistoryTitle: document.querySelector("#v3ProjectHistoryTitle"),
  v3ProjectHistorySummary: document.querySelector("#v3ProjectHistorySummary"),
  v3ProjectHistoryCount: document.querySelector("#v3ProjectHistoryCount"),
  v3ProjectHistoryOpenProjectBtn: document.querySelector("#v3ProjectHistoryOpenProjectBtn"),
  v3ProjectHistoryGrid: document.querySelector("#v3ProjectHistoryGrid"),
  v3BackHomeBtn: document.querySelector("#v3BackHomeBtn"),
  v3VariationModeRow: document.querySelector("#v3VariationModeRow"),
  v3GeneralPresetRow: document.querySelector("#v3GeneralPresetRow"),
  v3EcommercePresetRow: document.querySelector("#v3EcommercePresetRow"),
  v3PhotographyPresetRow: document.querySelector("#v3PhotographyPresetRow"),
  v3PhotographySceneRow: document.querySelector("#v3PhotographySceneRow"),
  v3PromptLabel: document.querySelector("#v3PromptLabel"),
  v3PromptHint: document.querySelector("#v3PromptHint"),
  v3PromptInput: document.querySelector("#v3PromptInput"),
  v3CountInput: document.querySelector("#v3CountInput"),
  v3CountHint: document.querySelector("#v3CountHint"),
  v3GenerationModeDetails: document.querySelector("#v3GenerationModeDetails"),
  v3VariationModeSummary: document.querySelector("#v3VariationModeSummary"),
  v3ProgressPanel: document.querySelector("#v3ProgressPanel"),
  v3AssetInput: document.querySelector("#v3AssetInput"),
  v3AssetTitle: document.querySelector("#v3AssetTitle"),
  v3AssetSummary: document.querySelector("#v3AssetSummary"),
  v3AssetList: document.querySelector("#v3AssetList"),
  v3PhotographyReferenceFields: document.querySelector("#v3PhotographyReferenceFields"),
  v3PhotographyReferenceRoleInput: document.querySelector("#v3PhotographyReferenceRoleInput"),
  v3PhotographyReferenceRoleHint: document.querySelector("#v3PhotographyReferenceRoleHint"),
  v3AdvancedReferenceControls: document.querySelector("#v3AdvancedReferenceControls"),
  v3GeneralAdvancedFieldsSlot: document.querySelector("#v3GeneralAdvancedFieldsSlot"),
  v3EcommerceAdvancedFieldsSlot: document.querySelector("#v3EcommerceAdvancedFieldsSlot"),
  v3SharedBrandFields: document.querySelector("#v3SharedBrandFields"),
  v3ReferencePriorityStatus: document.querySelector("#v3ReferencePriorityStatus"),
  v3PreservePersonIdentityInput: document.querySelector("#v3PreservePersonIdentityInput"),
  v3PreserveProductAppearanceInput: document.querySelector("#v3PreserveProductAppearanceInput"),
  v3PreserveSceneConsistencyInput: document.querySelector("#v3PreserveSceneConsistencyInput"),
  v3EcommerceReferencePriorityStatus: document.querySelector("#v3EcommerceReferencePriorityStatus"),
  v3EcommercePreservePersonIdentityInput: document.querySelector("#v3EcommercePreservePersonIdentityInput"),
  v3EcommercePreserveProductAppearanceInput: document.querySelector("#v3EcommercePreserveProductAppearanceInput"),
  v3EcommercePreserveSceneConsistencyInput: document.querySelector("#v3EcommercePreserveSceneConsistencyInput"),
  v3BrandNameLabel: document.querySelector("#v3BrandNameLabel"),
  v3BrandNameInput: document.querySelector("#v3BrandNameInput"),
  v3BrandToneLabel: document.querySelector("#v3BrandToneLabel"),
  v3BrandToneInput: document.querySelector("#v3BrandToneInput"),
  v3EcommerceFields: document.querySelector("#v3EcommerceFields"),
  v3PhotographerProfileFields: document.querySelector("#v3PhotographerProfileFields"),
  v3PhotographerProfileInput: document.querySelector("#v3PhotographerProfileInput"),
  v3ConfirmPhotographerProfileBtn: document.querySelector("#v3ConfirmPhotographerProfileBtn"),
  v3PhotographerProfileHint: document.querySelector("#v3PhotographerProfileHint"),
  v3PhotographerProfileConfirmation: document.querySelector("#v3PhotographerProfileConfirmation"),
  v3EcommerceAdvanced: document.querySelector("#v3EcommerceAdvanced"),
  v3EcommercePlatformInput: document.querySelector("#v3EcommercePlatformInput"),
  v3EcommerceCategoryInput: document.querySelector("#v3EcommerceCategoryInput"),
  v3EcommerceMarketInput: document.querySelector("#v3EcommerceMarketInput"),
  v3EcommerceSpecsInput: document.querySelector("#v3EcommerceSpecsInput"),
  v3EcommerceSellingPointsInput: document.querySelector("#v3EcommerceSellingPointsInput"),
  v3EcommerceAudienceInput: document.querySelector("#v3EcommerceAudienceInput"),
  v3EcommerceCopyLocaleInput: document.querySelector("#v3EcommerceCopyLocaleInput"),
  v3EcommerceApprovedCopyInput: document.querySelector("#v3EcommerceApprovedCopyInput"),
  v3EcommerceKeywordsInput: document.querySelector("#v3EcommerceKeywordsInput"),
  v3EcommerceCompetitorInput: document.querySelector("#v3EcommerceCompetitorInput"),
  v3EcommerceClaimsInput: document.querySelector("#v3EcommerceClaimsInput"),
  v3EcommercePlanList: document.querySelector("#v3EcommercePlanList"),
  v3EcommerceExportList: document.querySelector("#v3EcommerceExportList"),
  v3NoticeBar: document.querySelector("#v3NoticeBar"),
  v3CreateJobBtn: document.querySelector("#v3CreateJobBtn"),
  v3GenerateBtn: document.querySelector("#v3GenerateBtn"),
  v3SelectBtn: document.querySelector("#v3SelectBtn"),
  v3ResetBtn: document.querySelector("#v3ResetBtn"),
  v3JobStatus: document.querySelector("#v3JobStatus"),
  v3JobId: document.querySelector("#v3JobId"),
  v3ResultTitle: document.querySelector("#v3ResultTitle"),
  v3ResultBoard: document.querySelector("#v3ResultBoard"),
  v3SummaryTitle: document.querySelector("#v3SummaryTitle"),
  v3SummaryPill: document.querySelector("#v3SummaryPill"),
  v3ProgressFill: document.querySelector("#v3ProgressFill"),
  v3SummaryIntro: document.querySelector("#v3SummaryIntro"),
  v3SummaryFootnote: document.querySelector("#v3SummaryFootnote"),
  v3CapabilityList: document.querySelector("#v3CapabilityList"),
  v3ClosureList: document.querySelector("#v3ClosureList"),
  v3WarningList: document.querySelector("#v3WarningList"),
  v3CommercePanel: document.querySelector("#v3CommercePanel"),
  v3CommerceIntro: document.querySelector("#v3CommerceIntro"),
  v3BrandMemoryModal: document.querySelector("#v3BrandMemoryModal"),
  closeV3BrandMemoryBtn: document.querySelector("#closeV3BrandMemoryBtn"),
  v3BrandMemoryForm: document.querySelector("#v3BrandMemoryForm"),
  v3BrandMemoryBrandNameInput: document.querySelector("#v3BrandMemoryBrandNameInput"),
  v3BrandMemoryStyleSummaryInput: document.querySelector("#v3BrandMemoryStyleSummaryInput"),
  v3BrandMemoryKeepNotesInput: document.querySelector("#v3BrandMemoryKeepNotesInput"),
  v3BrandMemoryAvoidNotesInput: document.querySelector("#v3BrandMemoryAvoidNotesInput"),
  v3BrandMemoryUsageScenesInput: document.querySelector("#v3BrandMemoryUsageScenesInput"),
  v3BrandMemoryReferenceSummary: document.querySelector("#v3BrandMemoryReferenceSummary"),
  v3BrandMemoryCancelBtn: document.querySelector("#v3BrandMemoryCancelBtn"),
  v3BrandMemoryConfirmBtn: document.querySelector("#v3BrandMemoryConfirmBtn"),
  veyraAccountState: document.querySelector("#veyraAccountState"),
  veyraAccountEmail: document.querySelector("#veyraAccountEmail"),
  veyraAccountBalance: document.querySelector("#veyraAccountBalance"),
  veyraAccountStatus: document.querySelector("#veyraAccountStatus"),
  veyraAccountUserId: document.querySelector("#veyraAccountUserId"),
  veyraAccountHistoryCount: document.querySelector("#veyraAccountHistoryCount"),
  veyraAccountHistoryScope: document.querySelector("#veyraAccountHistoryScope"),
  veyraAccountHistoryTitle: document.querySelector("#veyraAccountHistoryTitle"),
  veyraAccountUsageTotal: document.querySelector("#veyraAccountUsageTotal"),
  veyraRefreshAccountBtn: document.querySelector("#veyraRefreshAccountBtn"),
  veyraAccountHistoryGrid: document.querySelector("#veyraAccountHistoryGrid"),
  veyraTemplateHistoryList: document.querySelector("#veyraTemplateHistoryList"),
  veyraUsageList: document.querySelector("#veyraUsageList"),
  veyraAccountLoadNotice: document.querySelector("#veyraAccountLoadNotice"),
  closeAccountCenterBtn: document.querySelector("#closeAccountCenterBtn"),
  providerState: document.querySelector("#providerState"),
  llmGatewayApiKeyInput: document.querySelector("#llmGatewayApiKeyInput"),
  llmGatewayBaseUrlInput: document.querySelector("#llmGatewayBaseUrlInput"),
  openaiApiKeyInput: document.querySelector("#openaiApiKeyInput"),
  openaiBaseUrlInput: document.querySelector("#openaiBaseUrlInput"),
  openaiImageModelInput: document.querySelector("#openaiImageModelInput"),
  doubaoImageModelInput: document.querySelector("#doubaoImageModelInput"),
  doubaoImageBaseUrlInput: document.querySelector("#doubaoImageBaseUrlInput"),
  doubaoImageApiKeyInput: document.querySelector("#doubaoImageApiKeyInput"),
  geminiImageModelInput: document.querySelector("#geminiImageModelInput"),
  geminiImageBaseUrlInput: document.querySelector("#geminiImageBaseUrlInput"),
  geminiImageApiKeyInput: document.querySelector("#geminiImageApiKeyInput"),
  openaiLlmModelInput: document.querySelector("#openaiLlmModelInput"),
  agentLlmModelInput: document.querySelector("#agentLlmModelInput"),
  imageActiveLabel: document.querySelector("#imageActiveLabel"),
  thinkingActiveLabel: document.querySelector("#thinkingActiveLabel"),
  openaiImageState: document.querySelector("#openaiImageState"),
  doubaoImageState: document.querySelector("#doubaoImageState"),
  geminiImageState: document.querySelector("#geminiImageState"),
  openaiThinkingState: document.querySelector("#openaiThinkingState"),
  agentThinkingState: document.querySelector("#agentThinkingState"),
  deepseekThinkingState: document.querySelector("#deepseekThinkingState"),
  intensityValue: document.querySelector("#intensityValue"),
  assetInput: document.querySelector("#assetInput"),
  assetName: document.querySelector("#assetName"),
  assetPreview: document.querySelector("#assetPreview"),
  assetPreviewLabel: document.querySelector("#assetPreviewLabel"),
  assetState: document.querySelector("#assetState"),
  clearAssetBtn: document.querySelector("#clearAssetBtn"),
  assetList: document.querySelector("#assetList"),
  advancedAssetPanel: document.querySelector("#advancedAssetPanel"),
  assetStrengthInput: document.querySelector("#assetStrengthInput"),
  assetStrengthValue: document.querySelector("#assetStrengthValue"),
  assetPreservationInput: document.querySelector("#assetPreservationInput"),
  assetPlacementField: document.querySelector("#assetPlacementField"),
  assetPlacementInput: document.querySelector("#assetPlacementInput"),
  assetIntentNotesInput: document.querySelector("#assetIntentNotesInput"),
  promptInput: document.querySelector("#promptInput"),
  v1SimplePromptInput: document.querySelector("#v1SimplePromptInput"),
  v1SimpleAssetInput: document.querySelector("#v1SimpleAssetInput"),
  v1SimpleAssetSummary: document.querySelector("#v1SimpleAssetSummary"),
  v1SimpleFileList: document.querySelector("#v1SimpleFileList"),
  v1SimpleProgressPanel: document.querySelector("#v1SimpleProgressPanel"),
  v1SimpleProgressTitle: document.querySelector("#v1SimpleProgressTitle"),
  v1SimpleProgressElapsed: document.querySelector("#v1SimpleProgressElapsed"),
  v1SimpleProgressFill: document.querySelector("#v1SimpleProgressFill"),
  v1SimpleProgressSteps: document.querySelector("#v1SimpleProgressSteps"),
  v1SimpleProgressDetail: document.querySelector("#v1SimpleProgressDetail"),
  v1SimpleNotice: document.querySelector("#v1SimpleNotice"),
  v1SimpleRunBtn: document.querySelector("#v1SimpleRunBtn"),
  v1SimpleClearBtn: document.querySelector("#v1SimpleClearBtn"),
  v2SimplePromptInput: document.querySelector("#v2SimplePromptInput"),
  v2SimpleAssetInput: document.querySelector("#v2SimpleAssetInput"),
  v2SimpleAssetSummary: document.querySelector("#v2SimpleAssetSummary"),
  v2SimpleFileList: document.querySelector("#v2SimpleFileList"),
  v2SimpleCaseSummary: document.querySelector("#v2SimpleCaseSummary"),
  v2SimpleProgressPanel: document.querySelector("#v2SimpleProgressPanel"),
  v2SimpleProgressTitle: document.querySelector("#v2SimpleProgressTitle"),
  v2SimpleProgressElapsed: document.querySelector("#v2SimpleProgressElapsed"),
  v2SimpleProgressFill: document.querySelector("#v2SimpleProgressFill"),
  v2SimpleProgressSteps: document.querySelector("#v2SimpleProgressSteps"),
  v2SimpleProgressDetail: document.querySelector("#v2SimpleProgressDetail"),
  v2SimpleNotice: document.querySelector("#v2SimpleNotice"),
  v2SimpleRunBtn: document.querySelector("#v2SimpleRunBtn"),
  v2SimpleClearBtn: document.querySelector("#v2SimpleClearBtn"),
  generateBtn: document.querySelector("#generateBtn"),
  smokeBtn: document.querySelector("#smokeBtn"),
  newSessionBtn: document.querySelector("#newSessionBtn"),
  countInput: document.querySelector("#countInput"),
  countValue: document.querySelector("#countValue"),
  qualityValue: document.querySelector("#qualityValue"),
  jobStatus: document.querySelector("#jobStatus"),
  outputCount: document.querySelector("#outputCount"),
  traceId: document.querySelector("#traceId"),
  gallery: document.querySelector("#gallery"),
  historyGallery: document.querySelector("#historyGallery"),
  historyCount: document.querySelector("#historyCount"),
  historyFavoritesOnly: document.querySelector("#historyFavoritesOnly"),
  refreshHistoryBtn: document.querySelector("#refreshHistoryBtn"),
  heroHistoryCarousel: document.querySelector("#heroHistoryCarousel"),
  caseReferenceCarousel: document.querySelector(".case-showcase .case-carousel"),
  outputTemplate: document.querySelector("#outputTemplate"),
  revisionInput: document.querySelector("#revisionInput"),
  reviseBtn: document.querySelector("#reviseBtn"),
  pickFavoriteRevisionBtn: document.querySelector("#pickFavoriteRevisionBtn"),
  clearRevisionSelectionBtn: document.querySelector("#clearRevisionSelectionBtn"),
  selectedOutputLabel: document.querySelector("#selectedOutputLabel"),
  revisionSelectedCard: document.querySelector("#revisionSelectedCard"),
  revisionSelectedTitle: document.querySelector("#revisionSelectedTitle"),
  revisionSelectedMeta: document.querySelector("#revisionSelectedMeta"),
  eventList: document.querySelector("#eventList"),
  eventCount: document.querySelector("#eventCount"),
  noticeBar: document.querySelector("#noticeBar"),
  globalToast: document.querySelector("#globalToast"),
  galleryWrap: document.querySelector(".gallery-wrap"),
  sampleGuideModal: document.querySelector("#sampleGuideModal"),
  closeSampleGuideBtn: document.querySelector("#closeSampleGuideBtn"),
  applySampleBtn: document.querySelector("#applySampleBtn"),
  applyAndGenerateSampleBtn: document.querySelector("#applyAndGenerateSampleBtn"),
  samplePromptPreview: document.querySelector("#samplePromptPreview"),
  favoritePickerModal: document.querySelector("#favoritePickerModal"),
  favoritePickerGrid: document.querySelector("#favoritePickerGrid"),
  favoritePickerCount: document.querySelector("#favoritePickerCount"),
  closeFavoritePickerBtn: document.querySelector("#closeFavoritePickerBtn"),
  v2FavoriteReferenceModal: document.querySelector("#v2FavoriteReferenceModal"),
  v2FavoriteReferenceGrid: document.querySelector("#v2FavoriteReferenceGrid"),
  v2FavoriteReferenceCount: document.querySelector("#v2FavoriteReferenceCount"),
  closeV2FavoriteReferenceBtn: document.querySelector("#closeV2FavoriteReferenceBtn"),
  imageLightbox: document.querySelector("#imageLightbox"),
  lightboxStage: document.querySelector(".lightbox-stage"),
  lightboxImage: document.querySelector("#lightboxImage"),
  lightboxTitle: document.querySelector("#lightboxTitle"),
  lightboxMeta: document.querySelector("#lightboxMeta"),
  lightboxInfo: document.querySelector(".lightbox-info"),
  lightboxV2Review: document.querySelector("#lightboxV2Review"),
  lightboxV2ReviewStatus: document.querySelector("#lightboxV2ReviewStatus"),
  lightboxV2ReviewDetails: document.querySelector("#lightboxV2ReviewDetails"),
  lightboxV2ReviewReason: document.querySelector("#lightboxV2ReviewReason"),
  lightboxPromptBtn: document.querySelector("#lightboxPromptBtn"),
  lightboxPromptPanel: document.querySelector("#lightboxPromptPanel"),
  lightboxPromptText: document.querySelector("#lightboxPromptText"),
  copyPromptBtn: document.querySelector("#copyPromptBtn"),
  closePromptPanelBtn: document.querySelector("#closePromptPanelBtn"),
  lightboxDownload: document.querySelector("#lightboxDownload"),
  lightboxActionBar: document.querySelector("#lightboxActionBar"),
  closeImageLightboxBtn: document.querySelector("#closeImageLightboxBtn"),
};

document.addEventListener("click", handleV3ProjectVisualAssetPanelClick);
window.openV3ProfessionalProjectContinuation = (event) => handleV3ProjectVisualAssetPanelClick(event);

document.addEventListener("DOMContentLoaded", async () => {
  hydratePortalHomeLink();
  hydrateCachedVeyraAccount();
  globalThis.AlchemyReceipts?.bind(v3CacheOwnerId(), getVeyraToken);
  bindControls();
  const hadVeyraTicket = new URLSearchParams(window.location.search).has("ticket");
  try {
    const ticketAccepted = await handleVeyraTicketFromUrl();
    if (hadVeyraTicket && !ticketAccepted) return;
    if (await enforceVeyraUiAuth({ target: "alchemy" })) return;
    await syncVeyraSessionCookie();
    // Do not start a protected V3 bootstrap before the session cookie is
    // synchronized.  This also prevents a direct V3 route from racing the
    // auth gate with an avoidable catalog request.
    restoreInitialModuleRoute();
    updateAdminSettingsEntry();
    if (historyDemandVisible("v1")) await ensureV1Module();
    scheduleInitialBackgroundLoads({ hadVeyraTicket });
  } catch (error) {
    showNotice(`初始化失败：${friendlyError(error)}`, "error");
  }
});

window.addEventListener("unhandledrejection", (event) => {
  showNotice(`请求异常：${friendlyError(event.reason)}`, "error");
});

window.addEventListener("error", (event) => {
  showNotice(`界面异常：${event.message}`, "error");
});

function scheduleIdleTask(task, { timeout = 1200 } = {}) {
  if ("requestIdleCallback" in window) {
    window.requestIdleCallback(task, { timeout });
    return;
  }
  window.setTimeout(task, Math.min(timeout, 800));
}

function scheduleInitialBackgroundLoads({ hadVeyraTicket = false } = {}) {
  scheduleIdleTask(() => {
    if (getVeyraToken() && !hadVeyraTicket) {
      refreshVeyraAccount().catch(() => {
        setVeyraAccount(null);
      });
    }
  }, { timeout: 1800 });
}

function historyDemandState(moduleName) {
  const model = moduleName === "v2" ? v2State : state;
  if (!model.historyDemand) {
    model.historyDemand = { epoch: 0, loaded: false, dirty: false, start: 0, offset: 0, mode: "all",
      positions: { all: 0, favorites: 0 }, exhausted: false, promise: null };
  }
  return model.historyDemand;
}

function historyDemandVisible(moduleName) {
  if (activePanelName() !== (moduleName === "v2" ? "v2" : "image")) return false;
  const surface = document.body.dataset.mobileActiveSurface;
  return !surface || surface === `${moduleName}-history` || historyPickerVisible(moduleName);
}

function historyPickerVisible(moduleName) {
  const picker = moduleName === "v2" ? els.v2FavoriteReferenceModal : els.favoritePickerModal;
  return Boolean(picker && !picker.hidden);
}

function historyFavoritesDemanded(moduleName) {
  const model = moduleName === "v2" ? v2State : state;
  return historyDemandVisible(moduleName) && (model.historyFavoritesOnly || historyPickerVisible(moduleName));
}

function invalidateHistoryDemand(moduleName, { refreshHero = true } = {}) {
  const demand = historyDemandState(moduleName);
  demand.epoch += 1;
  demand.dirty = true;
  demand.positions = { all: 0, favorites: 0 };
  if (refreshHero) (moduleName === "v2" ? v2State : state).historyHeroDirty = true;
}

function clearHistoryDemandCaches() {
  state.historyAuthEpoch = (state.historyAuthEpoch || 0) + 1;
  if (typeof v2StructuredLibrary !== "undefined") v2StructuredLibrary?.clearTileCache?.();
  for (const moduleName of ["v1", "v2"]) {
    invalidateHistoryDemand(moduleName);
    const model = moduleName === "v2" ? v2State : state;
    const demand = historyDemandState(moduleName);
    demand.loaded = false;
    demand.start = 0;
    demand.offset = 0;
    demand.mode = "all";
    demand.positions = { all: 0, favorites: 0 };
    model.historyHeroItems = [];
    model.historyHeroReady = false;
    model.historyHeroDirty = true;
    demand.exhausted = false;
    model[moduleName === "v2" ? "history" : "historyItems"] = [];
    model.historyTotal = 0;
  }
  Object.assign(labState, {
    history: [], historyLoaded: false, historyLoading: false, historyNextOffset: null,
    historyPageFailed: false, historyRefreshPending: false,
  });
  if (els.labHistoryCount) els.labHistoryCount.textContent = "0";
  if (els.labLoadMoreHistoryBtn) els.labLoadMoreHistoryBtn.hidden = true;
  if (els.labRefreshHistoryBtn) els.labRefreshHistoryBtn.disabled = false;
  state.sessionId = null;
  state.v1ModuleReady = false;
  state.providerSettingsReady = false;
  state.heroHistoryItems = [];
  veyraState.overviewEpoch = (veyraState.overviewEpoch || 0) + 1;
  veyraState.overviewLoaded = false;
  veyraState.overviewDirty = true;
  veyraState.history = [];
  veyraState.usage = [];
  veyraState.usedTemplates = [];
  veyraState.templateHistoryItems = [];
  veyraState.templateHistoryReady = false;
  veyraState.sectionObserver?.disconnect();
  if (veyraState.sectionScrollListener) document.removeEventListener("scroll", veyraState.sectionScrollListener, true);
  veyraState.sectionScrollListener = null;
  for (const node of [els.historyGallery, els.v2HistoryGrid, els.labHistoryGrid, els.heroHistoryCarousel,
    els.favoritePickerGrid, els.v2FavoriteReferenceGrid, els.veyraAccountHistoryGrid,
    els.veyraTemplateHistoryList, els.veyraUsageList]) {
    clearHistoryMedia(node);
  }
}

function sharedProviderSettingsDemanded() {
  const moduleName = activePanelName();
  if (moduleName !== "image" && moduleName !== "lab") return false;
  const surface = document.body.dataset.mobileActiveSurface;
  return !surface || surface.startsWith(moduleName === "lab" ? "lab-" : "v1-");
}

async function ensureSharedProviderSettings({ explicit = false } = {}) {
  if (!explicit && !sharedProviderSettingsDemanded()) return false;
  if (state.providerSettingsReady) return true;
  const requestEpoch = state.historyAuthEpoch || 0;
  const requestToken = getVeyraToken();
  if (!state.providerSettingsPromise) {
    const authEpoch = state.historyAuthEpoch || 0;
    const token = getVeyraToken();
    state.providerSettingsPromise = loadProviders().then(() => {
      if (authEpoch === (state.historyAuthEpoch || 0) && token === getVeyraToken()) state.providerSettingsReady = true;
    }).finally(() => { state.providerSettingsPromise = null; });
  }
  await state.providerSettingsPromise;
  if (explicit && (requestEpoch !== (state.historyAuthEpoch || 0) || requestToken !== getVeyraToken())) return false;
  if (!state.providerSettingsReady && (explicit || sharedProviderSettingsDemanded())) return ensureSharedProviderSettings({ explicit });
  return Boolean(state.providerSettingsReady);
}

async function ensureV1Module() {
  if (!historyDemandVisible("v1")) return;
  if (!state.v1ModulePromise && !state.v1ModuleReady) {
    const epoch = state.historyAuthEpoch || 0;
    const token = getVeyraToken();
    state.v1ModulePromise = Promise.all([
      state.sessionId ? Promise.resolve() : createSession({ announce: false }),
      ensureSharedProviderSettings(),
    ]).then(() => {
      if (epoch === (state.historyAuthEpoch || 0) && token === getVeyraToken()) state.v1ModuleReady = true;
    }).finally(() => { state.v1ModulePromise = null; });
  }
  await state.v1ModulePromise;
  if (!state.v1ModuleReady && historyDemandVisible("v1")) return ensureV1Module();
  if (historyDemandVisible("v1")) await ensureHistoryDemand("v1");
}

async function ensureHistoryDemand(moduleName) {
  if (!historyDemandVisible(moduleName)) return;
  const demand = historyDemandState(moduleName);
  const mode = historyFavoritesDemanded(moduleName) ? "favorites" : "all";
  let loaded = true;
  if (!demand.loaded || demand.dirty) {
    if (moduleName === "v2") loaded = await loadV2History({ silent: true });
    else loaded = await refreshHistory({ silent: true });
  } else if (demand.mode !== mode) {
    try {
      await readHistoryDemand(moduleName);
    } catch (error) {
      loaded = false;
      if (historyDemandVisible(moduleName)) showGlobalToast(`历史加载失败：${friendlyError(error)}`, "error");
    }
  } else {
    renderHistoryDemand(moduleName);
  }
  if (loaded && demand.loaded && !demand.dirty && demand.mode === mode
    && mode === (historyFavoritesDemanded(moduleName) ? "favorites" : "all")) await ensureHistoryHero(moduleName);
}

function renderHistoryDemand(moduleName) {
  if (!historyDemandVisible(moduleName)) return;
  const items = moduleName === "v2" ? v2State.history : state.historyItems;
  if (moduleName === "v2") renderV2History(items);
  else renderHistory(items);
  if (!document.body.dataset.mobileActiveSurface) renderHeroHistory(items, { source: moduleName });
  if (historyPickerVisible(moduleName)) {
    if (moduleName === "v2") renderV2FavoriteReferencePicker();
    else renderFavoritePicker();
  }
}

function clearHistoryMedia(root) {
  if (!root) return;
  for (const image of root.querySelectorAll("img")) {
    // Invalidate a detached image's pending resolver as well as its current Blob.
    image.dataset.mediaLoadToken = "";
    authenticatedImageLoadControllers.get(image)?.abort();
    authenticatedImageLoadControllers.delete(image);
    cancelV3DeferredImageLoad(image);
    releaseImageObjectUrl(image);
    image.onload = null;
    image.onerror = null;
  }
  root.innerHTML = "";
}

function historyWindowLabel(moduleName, renderedCount) {
  const model = moduleName === "v2" ? v2State : state;
  const demand = historyDemandState(moduleName);
  if (!demand.loaded || demand.mode !== (historyFavoritesDemanded(moduleName) ? "favorites" : "all")) return model.historyLoadingMore ? "正在加载历史" : "历史尚未加载，请重试";
  const range = demand.offset > demand.start ? `${demand.start + 1}–${demand.offset}` : "0";
  return `${demand.mode === "favorites" ? "星标" : "历史"}记录 ${range} / ${model.historyTotal} · 本窗口显示 ${renderedCount} 张`;
}

function renderHistoryWindowNavigation(moduleName, root, visibleCount, renderedCount) {
  const model = moduleName === "v2" ? v2State : state;
  const demand = historyDemandState(moduleName);
  const navigation = document.createElement("article");
  navigation.className = "history-load-more v2-template-load-more v2-history-load-more";
  const text = document.createElement("span");
  text.textContent = historyWindowLabel(moduleName, renderedCount);
  navigation.append(text);
  const addButton = (label, action) => {
    const button = document.createElement("button");
    button.className = "button secondary";
    button.type = "button";
    button.disabled = model.historyLoadingMore;
    button.textContent = model.historyLoadingMore ? "加载中" : label;
    button.addEventListener("click", action);
    navigation.append(button);
  };
  const ready = demand.loaded && !demand.dirty
    && demand.mode === (historyFavoritesDemanded(moduleName) ? "favorites" : "all");
  if (!ready) {
    addButton("重试加载历史", () => ensureHistoryDemand(moduleName));
    root.appendChild(navigation);
    return;
  }
  if (demand.start > 0) addButton("上一组历史", () => loadPreviousHistoryWindow(moduleName));
  const hasMore = !demand.exhausted && demand.offset < model.historyTotal;
  if (renderedCount < visibleCount || hasMore) {
    const label = demand.offset - demand.start >= historyWindowSize && renderedCount >= visibleCount
      ? "下一组历史（可返回）" : "加载更多历史";
    addButton(label, () => moduleName === "v2" ? loadMoreV2History() : loadMoreV1History());
  }
  root.appendChild(navigation);
}

async function loadPreviousHistoryWindow(moduleName) {
  const model = moduleName === "v2" ? v2State : state;
  const demand = historyDemandState(moduleName);
  if (!historyDemandVisible(moduleName) || model.historyLoadingMore || demand.start <= 0) return;
  try {
    await readHistoryDemand(moduleName, { startOffset: Math.max(0, demand.start - historyWindowSize) });
  } catch (error) {
    if (historyDemandVisible(moduleName)) showGlobalToast(`历史加载失败：${friendlyError(error)}`, "error");
  }
}

function changeHistoryBrowseMode(moduleName) {
  const demand = historyDemandState(moduleName);
  demand.epoch += 1;
  renderHistoryDemand(moduleName);
  return ensureHistoryDemand(moduleName);
}

function historyHeroVisible(moduleName) {
  return historyDemandVisible(moduleName) && !document.body.dataset.mobileActiveSurface
    && !historyPickerVisible(moduleName);
}

async function ensureHistoryHero(moduleName) {
  const model = moduleName === "v2" ? v2State : state;
  if (!historyHeroVisible(moduleName) || (model.historyHeroReady && !model.historyHeroDirty)) return;
  if (model.historyHeroPromise) {
    try { await model.historyHeroPromise; } catch { return; }
    if (historyHeroVisible(moduleName) && (!model.historyHeroReady || model.historyHeroDirty)) return ensureHistoryHero(moduleName);
    return;
  }
  const token = getVeyraToken();
  const epoch = historyDemandState(moduleName).epoch;
  const current = () => token === getVeyraToken() && epoch === historyDemandState(moduleName).epoch;
  model.historyHeroPromise = (async () => {
    let items = [];
    let offset = 0;
    for (let page = 0; page < 3 && historyHeroVisible(moduleName); page += 1) {
      const response = moduleName === "v2"
        ? await loadV2HistoryResponse({ limit: historyFetchPageSize, offset })
        : await readWithTimeout(request, `/v1/image/history?limit=${historyFetchPageSize}&offset=${offset}`, { retry: true });
      if (!current()) return;
      const incoming = Array.isArray(response.items) ? response.items : [];
      if (incoming.length > historyFetchPageSize) throw new Error("History page exceeds the requested limit");
      const idKey = moduleName === "v2" ? "output_id" : "id";
      const ids = new Set(items.map((item) => item[idKey]));
      for (const item of incoming) {
        if (items.length < historyPageSize && item[idKey] && !ids.has(item[idKey])
          && (moduleName !== "v2" || isRenderableV2HistoryImage(item))) {
          items.push(item);
          ids.add(item[idKey]);
        }
      }
      offset += incoming.length;
      if (!incoming.length || offset >= response.total || items.length >= heroHistoryPageSize) break;
    }
    if (!current()) return;
    model.historyHeroItems = items;
    model.historyHeroReady = true;
    model.historyHeroDirty = false;
    if (historyHeroVisible(moduleName)) renderHeroHistory(items, { source: moduleName });
  })();
  try {
    await model.historyHeroPromise;
  } catch (error) {
    if (current() && historyHeroVisible(moduleName)) showGlobalToast(`最新历史预览加载失败：${friendlyError(error)}`, "error");
  } finally {
    model.historyHeroPromise = null;
  }
}

function historyMediaDemand(moduleName, node = null, picker = false) {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  return () => token === getVeyraToken() && authEpoch === (state.historyAuthEpoch || 0) && historyDemandVisible(moduleName)
    && (!node || !node.closest("[hidden]")) && (!picker || historyPickerVisible(moduleName));
}

function accountMediaDemand(node) {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  return () => token === getVeyraToken() && authEpoch === (state.historyAuthEpoch || 0) && accountSectionVisible(node);
}

async function readHistoryDemand(moduleName, { reset = false, allFavorites = false, startOffset = null } = {}) {
  const model = moduleName === "v2" ? v2State : state;
  const demand = historyDemandState(moduleName);
  const favoritesDemand = historyFavoritesDemanded(moduleName);
  const mode = favoritesDemand ? "favorites" : "all";
  const demanded = () => historyDemandVisible(moduleName)
    && historyFavoritesDemanded(moduleName) === favoritesDemand;
  if (!demanded() || (allFavorites && !favoritesDemand)) return;
  if (demand.promise) {
    await demand.promise;
    if (demanded() && (demand.dirty || demand.mode !== mode)) {
      return readHistoryDemand(moduleName, { reset: demand.dirty, allFavorites, startOffset });
    }
    return;
  }
  const changingMode = demand.mode !== mode;
  if (allFavorites && !reset && !demand.dirty && demand.loaded && !changingMode) return;
  if (changingMode && demand.loaded) demand.positions[demand.mode] = demand.start;
  const fresh = reset || demand.dirty || !demand.loaded;
  const replacing = fresh || changingMode || startOffset !== null
    || demand.offset - demand.start >= historyWindowSize;
  if (!replacing && demand.exhausted) return;
  const start = startOffset !== null ? Math.max(0, startOffset)
    : fresh ? 0 : changingMode ? demand.positions[mode] : replacing ? demand.offset : demand.start;
  const key = moduleName === "v2" ? "history" : "historyItems";
  const epoch = demand.epoch;
  const token = getVeyraToken();
  const visible = (item) => (moduleName !== "v2" || isRenderableV2HistoryImage(item))
    && (!favoritesDemand || item.favorite);
  const visibleCountBefore = model[key].filter(visible).length;
  const renderLimit = replacing ? historyPageSize
    : Math.min(historyWindowSize, Math.min(model.historyRenderLimit, visibleCountBefore) + historyPageSize);
  const current = () => epoch === demand.epoch && token === getVeyraToken()
    && (!historyDemandVisible(moduleName) || historyFavoritesDemanded(moduleName) === favoritesDemand);
  model.historyLoadingMore = true;
  demand.promise = (async () => {
    let items = replacing ? [] : model[key].slice();
    let offset = replacing ? start : demand.offset;
    let pages = 0;
    while (current() && demanded() && pages < 3 && offset < start + historyWindowSize) {
      const limit = Math.min(historyFetchPageSize, start + historyWindowSize - offset);
      const response = moduleName === "v2"
        ? await loadV2HistoryPage({ limit, offset, favorite: favoritesDemand }, () => current() && demanded())
        : await readWithTimeout(request, `/v1/image/history?limit=${limit}&offset=${offset}${favoritesDemand ? "&favorite=true" : ""}`, { retry: true });
      if (!current()) return;
      const incoming = Array.isArray(response.items) ? response.items : [];
      if (incoming.length > limit) throw new Error("History page exceeds the requested limit");
      const idKey = moduleName === "v2" ? "output_id" : "id";
      const ids = new Set(items.map((item) => item[idKey]));
      for (const item of incoming) {
        if (item[idKey] && !ids.has(item[idKey])) {
          ids.add(item[idKey]);
          items.push(item);
        }
      }
      offset += incoming.length;
      pages += 1;
      model[key] = items;
      model.historyTotal = Number.isFinite(response.total) ? response.total : offset;
      model.historyRenderLimit = renderLimit;
      demand.start = start;
      demand.mode = mode;
      demand.positions[mode] = start;
      demand.offset = offset;
      demand.exhausted = !incoming.length || offset >= model.historyTotal;
      demand.loaded = true;
      demand.dirty = false;
      // Keep the latest Hero independent of whichever old/favorite window is open.
      if (mode === "all" && start === 0) {
        model.historyHeroItems = items.filter(visible).slice(0, historyPageSize);
        model.historyHeroReady = true;
        model.historyHeroDirty = false;
      }
      if (demand.exhausted || items.filter(visible).length >= renderLimit) break;
    }
  })();
  try {
    await demand.promise;
  } finally {
    demand.promise = null;
    model.historyLoadingMore = false;
    if (current()) renderHistoryDemand(moduleName);
  }
}

function handleHistoryStorageChange(event) {
  if (event.key !== null && event.key !== veyraTokenStorageKey) return;
  if (event.key !== null && event.newValue === event.oldValue) return;
  clearHistoryDemandCaches();
  veyraState.account = null;
  if (!getVeyraToken()) {
    renderVeyraSignedOut();
    return;
  }
  refreshVeyraAccount().then(() => {
    if (historyDemandVisible("v1")) return ensureV1Module();
    if (historyDemandVisible("v2")) return ensureHistoryDemand("v2");
    if (accountOverviewDemanded()) return loadVeyraAccountPanel({ silent: true });
    const surface = document.body.dataset.mobileActiveSurface;
    if (activePanelName() === "lab" && (!surface || surface === "lab-history")) return loadLabHistory();
  }).catch((error) => console.warn("Account changed; refresh unavailable", error));
}

function bindControls() {
  document.addEventListener("alchemy:account-view", () => {
    if (accountOverviewDemanded()) loadVeyraAccountPanel({ silent: true }).catch((error) => console.warn("Account overview unavailable", error));
    else {
      veyraState.sectionObserver?.disconnect();
      if (veyraState.sectionScrollListener) document.removeEventListener("scroll", veyraState.sectionScrollListener, true);
    }
  });
  window.addEventListener("storage", handleHistoryStorageChange);
  if (els.headerAdminSettingsLink) {
    els.headerAdminSettingsLink.addEventListener("click", openBillingAdmin);
  }

  els.tabs.forEach((button) => {
    button.addEventListener("click", (event) => {
      const tabName = button.dataset.tab;
      if (tabName === "lab") {
        event.preventDefault();
        const shouldOpenLabMenu = !labState.navOpen;
        labState.activeModule = "";
        switchTab("lab");
        setLabNavOpen(canUseLabDropdown() && shouldOpenLabMenu);
        return;
      }
      if (tabName === "v3") {
        event.preventDefault();
        switchTab("v3");
        openV3Home({ silent: true });
        setLabNavOpen(false);
        return;
      }
      switchTab(tabName);
      setLabNavOpen(false);
    });
  });

  els.countInput.addEventListener("input", () => {
    els.countValue.textContent = els.countInput.value;
  });

  document.querySelectorAll("[data-size]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-size]");
      state.selectedSize = button.dataset.size || "";
    });
  });

  document.querySelectorAll("[data-format]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-format]");
      state.selectedFormat = button.dataset.format;
    });
  });

  document.querySelectorAll("[data-quality]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-quality]");
      state.selectedQuality = button.dataset.quality;
      els.qualityValue.textContent = qualityMap[state.selectedQuality];
    });
  });

  document.querySelectorAll("[data-intensity]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-intensity]");
      state.selectedIntensity = button.dataset.intensity;
      els.intensityValue.textContent = intensityMap[state.selectedIntensity].label;
      scheduleProviderSettingsSync({ immediate: true });
    });
  });

  document.querySelectorAll("[data-image-provider]").forEach((button) => {
    button.addEventListener("click", () => setImageProvider(button.dataset.imageProvider, { persist: true }));
  });

  document.querySelectorAll("[data-asset-role]").forEach((button) => {
    button.addEventListener("change", syncAdvancedAssetRoles);
  });

  if (els.assetStrengthInput) {
    els.assetStrengthInput.addEventListener("input", () => {
      els.assetStrengthValue.textContent = `${els.assetStrengthInput.value}%`;
    });
  }

  document.querySelectorAll("[data-llm-provider]").forEach((button) => {
    button.addEventListener("click", () => setThinkingProvider(button.dataset.llmProvider, { persist: true }));
  });

  document.querySelectorAll("[data-v2-image-provider]").forEach((button) => {
    button.addEventListener("click", () => setV2ImageProvider(button.dataset.v2ImageProvider, { persist: true }));
  });

  els.assetInput.addEventListener("change", handleAsset);
  if (els.clearAssetBtn) els.clearAssetBtn.addEventListener("click", clearV1Asset);
  els.generateBtn.addEventListener("click", generateImage);
  els.reviseBtn.addEventListener("click", reviseSelectedOutput);
  els.revisionInput.addEventListener("input", updateRevisionState);
  if (els.pickFavoriteRevisionBtn) els.pickFavoriteRevisionBtn.addEventListener("click", openFavoritePicker);
  if (els.clearRevisionSelectionBtn) els.clearRevisionSelectionBtn.addEventListener("click", clearRevisionSelection);
  els.refreshHistoryBtn.addEventListener("click", () => refreshHistory({ silent: false }));
  if (els.historyFavoritesOnly) {
    els.historyFavoritesOnly.addEventListener("change", () => {
      state.historyFavoritesOnly = els.historyFavoritesOnly.checked;
      changeHistoryBrowseMode("v1");
    });
  }
  els.heroHistoryCarousel.addEventListener("click", openActiveHeroHistorySlide);
  if (els.v2RefreshBtn) els.v2RefreshBtn.addEventListener("click", () => initV2({ silent: false, force: true }));
  if (els.v2ModelApplyBtn) els.v2ModelApplyBtn.addEventListener("click", applyV2ModelSettings);
  if (els.v2CaseIntelligenceProviderInput) {
    els.v2CaseIntelligenceProviderInput.addEventListener("change", hydrateV2CaseIntelligenceModelHint);
  }
  if (els.v2SeedSyncBtn) els.v2SeedSyncBtn.addEventListener("click", () => syncV2Provider("seed"));
  if (els.v2RemoteSyncBtn) els.v2RemoteSyncBtn.addEventListener("click", () => syncV2Provider("remote"));
  v2StructuredLibrary = globalThis.mountV2StructuredLibrary?.(document.querySelector("[data-v2-library]"), {
    searchPage: (body, signal, headers) => v2Request("/prompt-cases/search", { method: "POST", body, signal, headers }),
    thumbnailEndpoint: v2CaseThumbnailEndpoint,
    load: () => loadV2RequestWithTimeout("/structured-templates", v2TemplateBootstrapTimeoutMs),
    loadReferences: () => loadV2RequestWithTimeout("/structured-templates/references", v2TemplateBootstrapTimeoutMs),
    resolveMedia: (path, options) => resolveAuthenticatedMediaSource(v2MediaUrl(path), options),
    mediaEpoch: () => state.historyAuthEpoch || 0,
    onSearchDemand: reserveV2SearchSlot,
    select: (item) => selectV2Template(item.case_id, item),
    getSelected: () => v2State.selectedTemplateId,
    onLegacy: () => renderV2Templates(v2State.visibleTemplates),
    onLeaveLegacy: () => {
      v2State.templatePageController?.abort();
      clearV2TemplatePrefetch();
    },
  });
  if (els.v2TemplateSearchBtn) els.v2TemplateSearchBtn.addEventListener("click", searchV2Templates);
  if (els.v2TemplateSearch) {
    els.v2TemplateSearch.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.isComposing) searchV2Templates();
    });
  }
  if (els.v2CountInput) {
    els.v2CountInput.addEventListener("input", () => {
      els.v2CountValue.textContent = els.v2CountInput.value;
    });
  }
  if (els.v2AssetInput) els.v2AssetInput.addEventListener("change", handleV2Asset);
  document.querySelectorAll("[data-v2-asset-role]").forEach((input) => {
    input.addEventListener("change", renderV2AssetPanel);
  });
  if (els.v2AssetStrengthInput) els.v2AssetStrengthInput.addEventListener("change", renderV2AssetPanel);
  if (els.v2AssetNotesInput) els.v2AssetNotesInput.addEventListener("input", renderV2AssetPanel);
  if (els.v2ClearAssetBtn) els.v2ClearAssetBtn.addEventListener("click", clearV2Asset);
  document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-v2-ratio]");
      v2State.selectedRatio = button.dataset.v2Ratio || "";
    });
  });
  document.querySelectorAll("[data-v2-prompt-transform]").forEach((button) => {
    button.addEventListener("click", () => setV2PromptTransformMode(button.dataset.v2PromptTransform || "auto"));
  });
  hydrateV2PromptTransformButtons();
  hydrateV2AspectButtons();
  setV2PromptTransformMode(v2State.promptTransformMode);
  if (els.v2ClearTemplateBtn) els.v2ClearTemplateBtn.addEventListener("click", clearV2Template);
  if (els.v2PickFavoriteReferenceBtn) els.v2PickFavoriteReferenceBtn.addEventListener("click", openV2FavoriteReferencePicker);
  if (els.v2ClearFavoriteReferenceBtn) els.v2ClearFavoriteReferenceBtn.addEventListener("click", () => clearV2FavoriteReference());
  if (els.v2RefreshHistoryBtn) els.v2RefreshHistoryBtn.addEventListener("click", () => loadV2History({ silent: false }));
  if (els.v2HistoryFavoritesOnly) {
    els.v2HistoryFavoritesOnly.addEventListener("change", () => {
      v2State.historyFavoritesOnly = els.v2HistoryFavoritesOnly.checked;
      changeHistoryBrowseMode("v2");
    });
  }
  if (els.veyraRefreshAccountBtn) els.veyraRefreshAccountBtn.addEventListener("click", () => loadVeyraAccountPanel({ silent: false, force: true }));
  if (els.closeAccountCenterBtn) els.closeAccountCenterBtn.addEventListener("click", closeAccountCenter);
  document.querySelectorAll("[data-account-close]").forEach((node) => node.addEventListener("click", closeAccountCenter));
  if (els.v2RunBtn) els.v2RunBtn.addEventListener("click", runV2Creative);
  bindSimpleModeControls();
  if (els.labImagesPerStyleInput) {
    els.labImagesPerStyleInput.addEventListener("input", () => {
      labState.imagesPerStyle = Number(els.labImagesPerStyleInput.value || 1);
      updateLabCountLabel("perStyle");
    });
  }
  if (els.labIdeaInput) els.labIdeaInput.addEventListener("input", updateLabCountLabel);
  if (els.labTargetCountInput) {
    els.labTargetCountInput.addEventListener("input", () => {
      labState.targetCount = Number(els.labTargetCountInput.value || 4);
      updateLabCountLabel();
    });
  }
  if (els.labIntervalInput) {
    els.labIntervalInput.addEventListener("input", () => {
      labState.generationIntervalSeconds = Number(els.labIntervalInput.value || 0);
      updateLabCountLabel();
    });
  }
  if (els.labModeInput) els.labModeInput.addEventListener("change", () => { labState.mode = els.labModeInput.value || "minimal"; });
  if (els.labFamilyInput) {
    els.labFamilyInput.addEventListener("change", () => {
      labState.styleFamily = els.labFamilyInput.value || "";
      clearLabSemanticStyleSearch({ keepQuery: true });
      labState.styleRenderLimit = labStylePageSize;
      renderLabStyles();
      updateLabCountLabel();
    });
  }
  if (els.labFreshnessInput) els.labFreshnessInput.addEventListener("change", () => { labState.freshness = els.labFreshnessInput.value || "high"; });
  if (els.labIntentDirectorInput) {
    els.labIntentDirectorInput.addEventListener("change", () => {
      labState.intentDirector = els.labIntentDirectorInput.value || "auto";
      renderLabIntentSummary(null);
    });
  }
  if (els.labQualityEnhancementInput) {
    els.labQualityEnhancementInput.addEventListener("change", () => {
      labState.qualityEnhancement = els.labQualityEnhancementInput.value || "auto";
    });
  }
  if (els.labSeedInput) els.labSeedInput.addEventListener("input", () => { labState.seed = els.labSeedInput.value || ""; });
  if (els.labStyleSearchInput) {
    els.labStyleSearchInput.addEventListener("input", () => {
      labState.search = els.labStyleSearchInput.value || "";
      if (!labState.search.trim()) {
        clearLabSemanticStyleSearch();
      }
      labState.styleRenderLimit = labStylePageSize;
      renderLabStyles();
      renderLabSearchEmptyNotice();
    });
    els.labStyleSearchInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") searchLabStyles();
    });
  }
  if (els.labStyleSearchBtn) els.labStyleSearchBtn.addEventListener("click", searchLabStyles);
  if (els.labClearStylesBtn) {
    els.labClearStylesBtn.addEventListener("click", () => {
      labState.selectedStyleIds = [];
      clearLabStyleSearchInput();
      renderLabStyles();
      updateLabCountLabel();
      updateLabNotice("已清空选择和搜索条件。", "success");
    });
  }
  if (els.labStyleLibraryToggleBtn) {
    els.labStyleLibraryToggleBtn.addEventListener("click", () => {
      setLabStyleLibraryOpen(!labState.styleLibraryOpen);
    });
  }
  if (els.labReferenceToggleBtn) {
    els.labReferenceToggleBtn.addEventListener("click", () => {
      setLabReferenceOpen(!labState.referenceOpen);
    });
  }
  if (els.labReferenceInput) els.labReferenceInput.addEventListener("change", handleLabReferenceFiles);
  if (els.labReferenceRoleInput) {
    els.labReferenceRoleInput.addEventListener("change", () => {
      labState.referenceRole = els.labReferenceRoleInput.value || "subject_reference";
    });
  }
  if (els.labReferenceStrengthInput) {
    els.labReferenceStrengthInput.addEventListener("change", () => {
      labState.referenceStrength = els.labReferenceStrengthInput.value || "strong";
    });
  }
  if (els.labReferenceNotesInput) {
    els.labReferenceNotesInput.addEventListener("input", () => {
      labState.referenceNotes = els.labReferenceNotesInput.value || "";
    });
  }
  if (els.labReferenceList) els.labReferenceList.addEventListener("click", handleLabReferenceListClick);
  document.querySelectorAll("[data-lab-module-open]").forEach((button) => {
    button.addEventListener("click", () => {
      openLabModule(button.dataset.labModuleOpen || "rare-style-explorer");
      setLabNavOpen(false);
    });
  });
  document.querySelectorAll("[data-lab-home-open]").forEach((button) => {
    button.addEventListener("click", openLabHome);
  });
  document.querySelectorAll("[data-lab-aspect]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-lab-aspect]");
      labState.aspectRatio = button.dataset.labAspect || "square";
    });
  });
  if (els.labStyleGrid) {
    els.labStyleGrid.addEventListener("click", handleLabStyleGridClick);
  }
  if (els.labComparisonGrid) {
    els.labComparisonGrid.addEventListener("click", handleLabComparisonClick);
  }
  els.labRefreshHistoryBtn?.addEventListener("click", () => loadLabHistory({ silent: false, force: true }));
  els.labLoadMoreHistoryBtn?.addEventListener("click", () => loadLabHistory({ more: true }));
  els.labHistoryGrid?.addEventListener("scroll", handleLabHistoryScroll, { passive: true });
  if (els.labHistoryGrid) els.labHistoryGrid.addEventListener("click", handleLabHistoryClick);
  if (els.labGenerateBtn) els.labGenerateBtn.addEventListener("click", runLabExploration);
  if (els.labResetBtn) els.labResetBtn.addEventListener("click", resetLabExplorer);
  document.querySelectorAll("[data-v3-scenario]").forEach((button) => {
    button.addEventListener("click", () => handleV3ScenarioClick(button));
  });
  document.querySelectorAll("[data-v3-preset]").forEach((button) => {
    button.addEventListener("click", () => setV3Preset(button.dataset.v3Preset || "campaign_poster"));
  });
  document.querySelectorAll("[data-v3-photography-scene]").forEach((button) => {
    button.addEventListener("click", () => setV3PhotographyScene(button.dataset.v3PhotographyScene || "portrait", { resetReferenceRole: true }));
  });
  document.querySelectorAll("[data-v3-variation-mode]").forEach((button) => {
    button.addEventListener("click", () => setV3VariationMode(button.dataset.v3VariationMode || "auto"));
  });
  if (els.v3TemplateChooser) els.v3TemplateChooser.addEventListener("click", handleV3HomeTemplateChoice);
  if (els.v3OpenVisualAssetLibraryBtn) els.v3OpenVisualAssetLibraryBtn.addEventListener("click", () => openV3VisualAssetLibraryDialog());
  if (els.v3CreateVisualAssetShortcutBtn) els.v3CreateVisualAssetShortcutBtn.addEventListener("click", () => openV3VisualAssetLibraryDialog({ focusBuilder: true }));
  if (els.v3CloseVisualAssetLibraryDialogBtn) els.v3CloseVisualAssetLibraryDialogBtn.addEventListener("click", closeV3VisualAssetLibraryDialog);
  if (els.v3RefreshVisualAssetsBtn) els.v3RefreshVisualAssetsBtn.addEventListener("click", () => loadV3VisualAssets({ silent: false, force: true }));
  if (els.v3VisualAssetLibraryDialog) els.v3VisualAssetLibraryDialog.addEventListener("click", handleV3VisualAssetAction);
  if (els.v3CharacterCardModules) els.v3CharacterCardModules.addEventListener("click", handleV3CharacterCardAction);
  if (els.v3CharacterCardRunAllBtn) els.v3CharacterCardRunAllBtn.addEventListener("click", startV3CharacterCardRunAll);
  if (els.v3CloseCharacterCardBtn) els.v3CloseCharacterCardBtn.addEventListener("click", closeV3CharacterCard);
  document.querySelectorAll("input[name=\"v3CharacterCardBodySource\"]").forEach((input) => {
    input.addEventListener("change", () => {
      v3State.characterCardBodySource = input.value || "brain_inferred";
      if (els.v3CharacterCardBodyFacts) els.v3CharacterCardBodyFacts.hidden = v3State.characterCardBodySource !== "user_described";
      renderV3CharacterCardWorkspace();
    });
  });
  if (els.v3VisualAssetRootInput) els.v3VisualAssetRootInput.addEventListener("change", handleV3VisualAssetSourceFiles);
  if (els.v3VisualAssetSourceList) els.v3VisualAssetSourceList.addEventListener("click", handleV3VisualAssetSourceListClick);
  if (els.v3VisualAssetNameInput) els.v3VisualAssetNameInput.addEventListener("input", clearV3VisualAssetCreateFeedback);
  if (els.v3VisualAssetIntentInput) els.v3VisualAssetIntentInput.addEventListener("input", clearV3VisualAssetCreateFeedback);
  if (els.v3CharacterCardGenerationChannelInput) {
    els.v3CharacterCardGenerationChannelInput.addEventListener("change", (event) => {
      const value = event.target.value === "mcp" ? "mcp" : "provider";
      v3State.characterCardGenerationChannel = value;
    });
  }
  if (els.v3VisualAssetConsentInput) els.v3VisualAssetConsentInput.addEventListener("change", clearV3VisualAssetCreateFeedback);
  if (els.v3VisualAssetCreateForm) els.v3VisualAssetCreateForm.addEventListener("submit", createV3VisualAsset);
  if (els.v3VisualAssetWorkflowActivateBtn) els.v3VisualAssetWorkflowActivateBtn.addEventListener("click", () => {
    void activateV3VisualAsset(v3State.visualAssetWorkflowAssetId);
  });
  if (els.v3VisualAssetWorkflowRetryBtn) els.v3VisualAssetWorkflowRetryBtn.addEventListener("click", () => {
    void prepareV3VisualAsset(v3State.visualAssetWorkflowAssetId, { fromWorkflow: true });
  });
  if (els.v3CreateVisualAssetBindingChoices) els.v3CreateVisualAssetBindingChoices.addEventListener("change", handleV3CreateVisualAssetChoiceChange);
  if (els.v3SelectedBrandMemoryBar) els.v3SelectedBrandMemoryBar.addEventListener("click", handleV3SelectedBrandMemoryBarClick);
  if (els.v3NewProjectBtn) els.v3NewProjectBtn.addEventListener("click", createV3Project);
  if (els.v3RefreshProjectsBtn) els.v3RefreshProjectsBtn.addEventListener("click", () => loadV3Projects({ silent: false, force: true }));
  if (els.v3ProjectList) els.v3ProjectList.addEventListener("click", handleV3ProjectClick);
  if (els.v3StepCards) els.v3StepCards.addEventListener("click", handleV3StepCardClick);
  if (els.v3ProjectOutputBoard) els.v3ProjectOutputBoard.addEventListener("click", handleV3ProjectOutputBoardClick);
  if (els.v3ResultBoard) els.v3ResultBoard.addEventListener("click", (event) => {
    const downloadButton = event.target.closest("[data-v3-download-url]");
    if (!downloadButton) return;
    event.preventDefault();
    void downloadV3Output(downloadButton.dataset.v3DownloadUrl, downloadButton);
  });
  if (els.v3ProjectNextActions) els.v3ProjectNextActions.addEventListener("click", handleV3ProjectActionClick);
  if (els.v3CloseSubpageBtn) els.v3CloseSubpageBtn.addEventListener("click", closeV3ProjectSubpage);
  if (els.v3UsefulReferenceBoard) els.v3UsefulReferenceBoard.addEventListener("click", handleV3ReferenceBoardClick);
  bindV3ContinueProfessionalProjectButton();
  if (els.v3ProjectDeleteBtn) els.v3ProjectDeleteBtn.addEventListener("click", () => deleteV3Project(v3State.currentProject?.project_id));
  if (els.v3OpenProjectVisualAssetDialogBtn) els.v3OpenProjectVisualAssetDialogBtn.addEventListener("click", openV3VisualAssetBindingDialog);
  if (els.v3ManageVisualAssetsFromBindingBtn) els.v3ManageVisualAssetsFromBindingBtn.addEventListener("click", openV3VisualAssetLibraryFromBindingDialog);
  if (els.v3ConfirmVisualAssetBindingBtn) els.v3ConfirmVisualAssetBindingBtn.addEventListener("click", confirmV3VisualAssetBinding);
  if (els.v3ClearProjectVisualAssetBindingBtn) els.v3ClearProjectVisualAssetBindingBtn.addEventListener("click", clearV3ProjectVisualAssetBinding);
  if (els.v3VisualAssetBindingDialog) {
    els.v3VisualAssetBindingDialog.addEventListener("close", handleV3VisualAssetBindingDialogClose);
  }
  if (els.v3VisualAssetLibraryDialog) {
    els.v3VisualAssetLibraryDialog.addEventListener("close", handleV3VisualAssetLibraryDialogClose);
  }
  if (els.v3BrandMemoryPanel) els.v3BrandMemoryPanel.addEventListener("click", handleV3BrandMemoryPanelClick);
  if (els.closeV3BrandMemoryBtn) els.closeV3BrandMemoryBtn.addEventListener("click", closeV3BrandMemoryModal);
  if (els.v3BrandMemoryCancelBtn) els.v3BrandMemoryCancelBtn.addEventListener("click", closeV3BrandMemoryModal);
  if (els.v3BrandMemoryForm) els.v3BrandMemoryForm.addEventListener("submit", confirmV3BrandMemoryProposal);
  if (els.v3BackHomeBtn) els.v3BackHomeBtn.addEventListener("click", (event) => {
    event.preventDefault();
    openV3Home();
  });
  if (els.v3RefreshHistoryBtn) els.v3RefreshHistoryBtn.addEventListener("click", () => loadV3History({ silent: false, force: true, limit: 80 }));
  if (els.v3HistoryList) els.v3HistoryList.addEventListener("click", handleV3HistoryClick);
  if (els.v3ProjectHistoryCloseBtn) els.v3ProjectHistoryCloseBtn.addEventListener("click", closeV3ProjectHistoryModal);
  if (els.v3ProjectHistoryModal) els.v3ProjectHistoryModal.addEventListener("click", handleV3ProjectHistoryModalClick);
  if (els.v3ProjectHistoryGrid) els.v3ProjectHistoryGrid.addEventListener("click", handleV3ProjectHistoryGridClick);
  if (els.v3ProjectHistoryOpenProjectBtn) {
    els.v3ProjectHistoryOpenProjectBtn.addEventListener("click", () => {
      const projectId = els.v3ProjectHistoryOpenProjectBtn.dataset.v3HistoryProject || "";
      closeV3ProjectHistoryModal();
      releaseV3ScrollLockIfNoModal();
      if (v3State.projectOpening) return;
      if (projectId) openV3Project(projectId);
    });
  }
  if (els.v3AssetInput) els.v3AssetInput.addEventListener("change", handleV3AssetFiles);
  if (els.v3AssetList) els.v3AssetList.addEventListener("click", handleV3AssetListClick);
  [
    els.v3PreservePersonIdentityInput,
    els.v3PreserveProductAppearanceInput,
    els.v3PreserveSceneConsistencyInput,
    els.v3EcommercePreservePersonIdentityInput,
    els.v3EcommercePreserveProductAppearanceInput,
    els.v3EcommercePreserveSceneConsistencyInput,
  ].forEach((input) => {
    if (input) input.addEventListener("change", updateV3ReferencePriorityStatuses);
  });
  if (els.v3CountInput) {
    const syncCount = () => {
      v3State.generationCount = v3BoundedGenerationCount(els.v3CountInput.value);
      syncV3GenerationCountControl();
    };
    els.v3CountInput.addEventListener("change", syncCount);
    els.v3CountInput.addEventListener("input", syncCount);
  }
  document.querySelectorAll("[data-v3-size]").forEach((button) => {
    button.addEventListener("click", () => {
      v3State.selectedSize = button.dataset.v3Size || "";
      document.querySelectorAll("[data-v3-size]").forEach((item) => {
        const active = item === button;
        item.classList.toggle("active", active);
        item.setAttribute("aria-pressed", String(active));
      });
    });
  });
  if (els.v3CreateJobBtn) els.v3CreateJobBtn.addEventListener("click", createV3Job);
  document.getElementById("v3BridgeTrialBtn")?.addEventListener("click", () => {
    const project = v3State.currentProject;
    window.AlchemyBridgeTrial?.open({
      projectId: project?.project_id || "",
      title: project ? v3ProjectDisplayTitle(project) : "",
      eligible: v3State.view === "workspace" && project?.status === "active"
        && project?.primary_template_id === "general_template"
        && v3ProjectWorkspace(project) === "standard",
      prompt: els.v3PromptInput?.value || "",
    });
  });
  if (els.v3PhotographerProfileInput) els.v3PhotographerProfileInput.addEventListener("change", selectV3PhotographerProfile);
  if (els.v3ConfirmPhotographerProfileBtn) els.v3ConfirmPhotographerProfileBtn.addEventListener("click", confirmV3PhotographerProfile);
  if (els.v3PhotographyReferenceRoleInput) {
    els.v3PhotographyReferenceRoleInput.addEventListener("change", () => {
      v3State.selectedPhotographyReferenceRole = els.v3PhotographyReferenceRoleInput.value || "face_reference";
      renderV3PhotographyReferenceRole();
    });
  }
  if (els.v3GenerateBtn) els.v3GenerateBtn.addEventListener("click", generateV3Job);
  if (els.v3SelectBtn) els.v3SelectBtn.addEventListener("click", selectV3Job);
  if (els.v3ResetBtn) els.v3ResetBtn.addEventListener("click", resetV3Workspace);
  bindProviderAutosave();
  els.newSessionBtn.addEventListener("click", startNewSession);
  els.smokeBtn.addEventListener("click", openSampleGuide);
  els.closeSampleGuideBtn.addEventListener("click", closeSampleGuide);
  els.closeImageLightboxBtn.addEventListener("click", closeImageLightbox);
  els.lightboxImage.addEventListener("click", (event) => {
    event.stopPropagation();
    toggleLightboxZoom();
  });
  if (els.lightboxStage) {
    els.lightboxStage.addEventListener("click", (event) => {
      if (event.target === els.lightboxStage) toggleLightboxZoom();
    });
  }
  els.lightboxPromptBtn.addEventListener("click", toggleLightboxPrompt);
  els.copyPromptBtn.addEventListener("click", copyLightboxPrompt);
  els.closePromptPanelBtn.addEventListener("click", closeLightboxPrompt);
  els.applySampleBtn.addEventListener("click", () => applyCoffeeSample({ generate: false }));
  els.applyAndGenerateSampleBtn.addEventListener("click", () => applyCoffeeSample({ generate: true }));
  els.sampleGuideModal.addEventListener("click", (event) => {
    if (event.target === els.sampleGuideModal) closeSampleGuide();
  });
  if (els.closeFavoritePickerBtn) els.closeFavoritePickerBtn.addEventListener("click", closeFavoritePicker);
  if (els.closeV2FavoriteReferenceBtn) els.closeV2FavoriteReferenceBtn.addEventListener("click", closeV2FavoriteReferencePicker);
  if (els.favoritePickerModal) {
    els.favoritePickerModal.addEventListener("click", (event) => {
      if (event.target.hasAttribute("data-close-favorite-picker")) closeFavoritePicker();
    });
  }
  if (els.v2FavoriteReferenceModal) {
    els.v2FavoriteReferenceModal.addEventListener("click", (event) => {
      if (event.target.hasAttribute("data-close-v2-favorite-reference")) closeV2FavoriteReferencePicker();
    });
  }
  els.imageLightbox.addEventListener("click", (event) => {
    if (event.target.hasAttribute("data-close-lightbox")) closeImageLightbox();
  });
  els.imageLightbox.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeImageLightbox();
  });
  window.addEventListener("keydown", (event) => {
    const review = event.key === "Escape" && event.target.closest?.(".v3-card-review[open]");
    if (review) {
      review.open = false;
      review.querySelector("summary").focus({ preventScroll: true });
      return;
    }
    if (event.key === "Escape") setLabNavOpen(false);
    if (event.key === "Escape" && !els.sampleGuideModal.hidden) closeSampleGuide();
    if (event.key === "Escape" && els.favoritePickerModal && !els.favoritePickerModal.hidden) closeFavoritePicker();
    if (event.key === "Escape" && els.v2FavoriteReferenceModal && !els.v2FavoriteReferenceModal.hidden) closeV2FavoriteReferencePicker();
    if (event.key === "Escape" && !els.imageLightbox.hidden) closeImageLightbox();
    if (event.key === "Escape" && els.v3ProjectHistoryModal && !els.v3ProjectHistoryModal.hidden) closeV3ProjectHistoryModal();
    if (event.key === "Escape" && activeTabName === "account") closeAccountCenter();
  });
  document.addEventListener("click", (event) => {
    if (labState.navOpen && !els.labNavMenu?.contains(event.target)) setLabNavOpen(false);
  });
}

function openAccountCenter(view = "overview") {
  if (activeTabName !== "account") accountReturnTabName = activeTabName || "image";
  window.AlchemyAccountAccess?.setView(view);
  switchTab("account");
}

function closeAccountCenter() {
  if (activeTabName !== "account") return;
  switchTab(accountReturnTabName || "image");
}

window.openAccountCenter = openAccountCenter;

function switchTab(tabName) {
  const leavingCatalog = activeTabName === "v2" && tabName !== "v2";
  if (tabName === "account" && activeTabName !== "account") accountReturnTabName = activeTabName || "image";
  activeTabName = tabName || "image";
  document.body.classList.toggle("account-center-open", activeTabName === "account");
  updateHeroCopy(activeTabName);
  document.body.dataset.activeModule = activeTabName;
  els.tabs.forEach((button) => {
    const active = button.dataset.tab === tabName;
    button.classList.toggle("active", active);
    if (button.getAttribute("role") === "tab") {
      button.setAttribute("aria-selected", String(active));
    } else {
      button.setAttribute("aria-pressed", String(active));
    }
  });
  els.panels.forEach((panel) => {
    const active = panel.dataset.panel === tabName;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
  if (leavingCatalog) v2StructuredLibrary?.suspend?.();
  if (tabName === "image") ensureV1Module().catch((error) => showNotice(`初始化失败：${friendlyError(error)}`, "error"));
  if (tabName === "v2" && v2State.loaded) ensureHistoryDemand("v2").catch((error) => updateV2Notice(friendlyError(error), "error"));
  if (tabName === "v2" && !v2State.loaded && !v2State.loading) {
    initV2({ silent: false }).catch((error) => {
      updateV2Notice(`2.0 API 未连接：${friendlyError(error)}`, "warning");
    });
  } else if (tabName === "v2") {
    renderV2Templates(v2State.visibleTemplates);
    renderHeroHistory(v2State.history, { source: "v2" });
  } else if (tabName === "lab") {
    ensureSharedProviderSettings().catch((error) => updateLabNotice(`Provider settings unavailable: ${friendlyError(error)}`, "error"));
    renderLabModuleState();
    renderHeroHistory(labState.history, { source: "lab" });
    loadLabHistory({ silent: true }).catch((error) => updateLabNotice(`Lab 历史加载失败：${friendlyError(error)}`, "warning"));
  } else if (tabName === "v3") {
    initV3Shell()
      .catch((error) => updateV3Notice(`V3 场景加载失败：${friendlyError(error)}`, "warning"));
    renderV3HeroHistory();
  } else if (tabName === "account") {
    renderHeroHistory(v2State.history, { source: "v2" });
    loadVeyraAccountPanel({ silent: true }).catch((error) => {
      showGlobalToast(`账户加载失败：${friendlyError(error)}`, "error");
    });
  } else {
    renderHeroHistory(state.historyItems, { source: "v1" });
  }
}

function updateHeroCopy(tabName) {
  if (!els.heroLine) return;
  const moduleName = Object.prototype.hasOwnProperty.call(heroCopyByTab, tabName) ? tabName : "image";
  els.heroLine.textContent = heroCopyByTab[moduleName];
}

async function loadLabStyles({ force = false } = {}) {
  if (labState.loading || (labState.loaded && !force)) return;
  labState.loading = true;
  updateLabNotice("正在载入稀有风格预设。", "info");
  try {
    const payload = await request("/api/lab/rare-style-explorer/styles");
    labState.styles = Array.isArray(payload.styles) ? payload.styles : [];
    labState.limits = payload.limits || labState.limits;
    hydrateLabControlLimits();
    labState.loaded = true;
    renderLabStyles();
    updateLabCountLabel();
    updateLabNotice(`已载入 ${labState.styles.length} 个稀有风格预设。`, "success");
  } finally {
    labState.loading = false;
    updateLabCountLabel();
  }
}

async function loadLabHistory({ silent = true, force = false, more = false } = {}) {
  if (labState.historyLoading) {
    if (force) labState.historyRefreshPending = true;
    return;
  }
  if (more ? labState.historyNextOffset === null : labState.historyLoaded && !force) return;
  const offset = more ? labState.historyNextOffset : 0;
  const epoch = state.historyAuthEpoch;
  const token = getVeyraToken();
  const current = () => epoch === state.historyAuthEpoch && token === getVeyraToken();
  labState.historyLoading = true;
  if (els.labRefreshHistoryBtn) els.labRefreshHistoryBtn.disabled = true;
  updateLabHistoryMoreButton();
  if (!labState.history?.length) renderLabHistoryLoading();
  try {
    const payload = await readWithTimeout(request, `/api/lab/history?limit=${historyPageSize}&offset=${offset}`, { retry: true });
    if (!current()) return;
    const previous = more ? labState.history : [];
    const known = new Set(previous.map((item) => item.id));
    const items = (Array.isArray(payload.items) ? payload.items : []).filter((item) => !known.has(item.id));
    labState.history = previous.concat(items);
    const total = Math.max(Number(payload.total) || 0, labState.history.length);
    const nextOffset = offset + historyPageSize;
    labState.historyNextOffset = nextOffset < total ? nextOffset : null;
    labState.historyPageFailed = false;
    labState.historyLoaded = true;
    renderLabHistory(items, { append: more, startIndex: previous.length });
    if (els.labHistoryCount) {
      els.labHistoryCount.textContent = labState.history.length < total ? `${labState.history.length} / ${total}` : String(total);
    }
    if (!more && activePanelName() === "lab") renderHeroHistory(labState.history, { source: "lab" });
    if (!silent) {
      updateLabNotice(`已加载 ${labState.history.length} 条 Lab 历史。`, "success");
      showGlobalToast("Alchemy Lab 历史已刷新。");
    }
  } catch (error) {
    if (!current()) return;
    if (more) {
      labState.historyPageFailed = true;
    } else {
      if (!labState.history?.length) renderLabHistoryError(error);
      updateLabNotice("Alchemy Lab 历史加载失败，请刷新重试。", "error");
      if (!silent) showGlobalToast("Alchemy Lab 历史加载失败。", "error");
    }
  } finally {
    if (current()) {
      labState.historyLoading = false;
      if (els.labRefreshHistoryBtn) els.labRefreshHistoryBtn.disabled = false;
      updateLabHistoryMoreButton();
      if (labState.historyRefreshPending) {
        labState.historyRefreshPending = false;
        await loadLabHistory({ force: true });
      }
    }
  }
}

function updateLabHistoryMoreButton() {
  const button = els.labLoadMoreHistoryBtn;
  if (!button) return;
  button.hidden = labState.historyNextOffset === null;
  button.disabled = labState.historyLoading;
  button.textContent = labState.historyLoading ? "加载中…" : labState.historyPageFailed ? "加载失败，点击重试" : "加载更多";
}

function handleLabHistoryScroll() {
  const grid = els.labHistoryGrid;
  if (grid.clientHeight && !labState.historyPageFailed && grid.scrollHeight - grid.scrollTop - grid.clientHeight <= 160) {
    return loadLabHistory({ more: true });
  }
}

function renderLabHistoryLoading() {
  if (!els.labHistoryGrid || labState.historyLoaded || labState.history.length) return;
  els.labHistoryGrid.innerHTML = "正在加载 Alchemy Lab 历史。";
  els.labHistoryGrid.classList.add("empty-v2-list");
  if (els.labHistoryCount) els.labHistoryCount.textContent = "0";
}

function renderLabHistoryError(error) {
  if (!els.labHistoryGrid) return;
  console.warn("Failed to load Alchemy Lab history", error);
  els.labHistoryGrid.innerHTML = "Alchemy Lab 历史加载失败，请刷新重试。";
  els.labHistoryGrid.classList.add("empty-v2-list");
  if (els.labHistoryCount) els.labHistoryCount.textContent = "0";
}

function renderLabHistory(items, { append = false, startIndex = 0 } = {}) {
  if (!els.labHistoryGrid) return;
  if (!append) clearHistoryMedia(els.labHistoryGrid);
  els.labHistoryGrid.classList.toggle("empty-v2-list", labState.history.length === 0);
  if (!labState.history.length) {
    els.labHistoryGrid.textContent = "暂无 Alchemy Lab 历史。";
    return;
  }
  items.forEach((item, position) => {
    const index = startIndex + position;
    const article = document.createElement("article");
    article.className = "v2-history-card lab-history-card";
    article.dataset.labHistoryCard = String(index);
    article.title = `点击展开 ${item.title || item.style_name || "Alchemy Lab 历史"}`;
    const metaText = labHistoryMetaText(item);
    const referenceText = labReferenceSummaryText(item.reference_summary ? { summary: item.reference_summary } : null);
    const title = item.title || item.style_name || "Rare Style Explorer";
    const idea = item.idea || "未记录画面方向";
    const footerText = historyDetailText(item.module_label || "Rare Style Explorer", item.style_family || item.style_category || "");
    const thumbnailUrl = item.thumbnail_url === item.url ? "" : item.thumbnail_url;
    const previewUrl = item.preview_url === item.url ? "" : item.preview_url;
    article.innerHTML = `
      <button class="v2-live-preview lab-history-preview" type="button" data-lab-history-preview="${escapeHtml(item.url || "")}" data-lab-history-index="${index}" aria-label="展开图片">
        <img alt="${escapeHtml(title)}" loading="lazy" decoding="async" />
      </button>
      <div class="v2-history-meta lab-history-meta">
        <strong>${escapeHtml(title)}</strong>
        <span><span${item.idea ? " data-alchemy-preserve" : ""}>${escapeHtml(idea)}</span>${metaText ? " · " + escapeHtml(metaText) : ""}</span>
        ${referenceText ? `<span>${escapeHtml(referenceText)}</span>` : ""}
      </div>
      <div class="output-meta v2-history-footer lab-history-footer">
        <span class="output-id">${escapeHtml(footerText || `#${index + 1}`)}</span>
        <div class="history-card-actions">
          <button class="download-link lab-text-link" data-lab-history-prompt="${index}" type="button">提示词</button>
          <a class="download-link" href="${escapeHtml(item.url || "#")}" data-lab-download="${escapeHtml(item.url || "")}" data-lab-filename="${escapeHtml(`alchemy-lab-${item.id || index}.png`)}">下载原图</a>
        </div>
      </div>
    `;
    bindProgressiveGridImage(article.querySelector(".lab-history-preview img"), {
      thumbnailUrl,
      previewUrl,
      emptyAlt: title,
    });
    els.labHistoryGrid.appendChild(article);
  });
}

function handleLabHistoryClick(event) {
  const preview = event.target.closest("[data-lab-history-preview]");
  if (preview) {
    const item = labState.history[Number(preview.dataset.labHistoryIndex || 0)];
    if (item) openLabHistoryPreview(item);
    return;
  }
  const promptButton = event.target.closest("[data-lab-history-prompt]");
  if (promptButton) {
    const item = labState.history[Number(promptButton.dataset.labHistoryPrompt || 0)];
    if (item) openLabHistoryPreview(item, { promptOnly: true });
    return;
  }
  const downloadLink = event.target.closest("[data-lab-download]");
  if (downloadLink) {
    event.preventDefault();
    downloadImageFile(downloadLink.dataset.labDownload || downloadLink.href, downloadLink.dataset.labFilename || "alchemy-lab.png", downloadLink);
    return;
  }
  const card = event.target.closest("[data-lab-history-card]");
  if (card) {
    const item = labState.history[Number(card.dataset.labHistoryCard || 0)];
    if (item) openLabHistoryPreview(item);
  }
}

function openLabHistoryPreview(item, { promptOnly = false } = {}) {
  if (!item?.url) return;
  openImageLightbox({
    id: item.id || "alchemy-lab-history",
    title: item.title || "Rare Style Explorer",
    url: item.url,
    thumbnailUrl: item.thumbnail_url || item.url,
    previewUrl: item.preview_url || item.thumbnail_url || item.url,
    format: item.format || "png",
    meta: labHistoryMetaText(item),
    promptText: item.final_prompt || item.prompt || "",
  });
  if (promptOnly && els.lightboxPromptPanel?.hidden) toggleLightboxPrompt();
}

function labHistoryMetaText(item) {
  const parts = [
    item.mode_label || item.mode,
    item.style_category || item.style_family,
    item.aspect_ratio ? `画幅 ${item.aspect_ratio}` : "",
    item.target_count ? `${item.target_count} 张` : "",
    item.generation_interval_seconds ? `间隔 ${item.generation_interval_seconds}s` : "",
    item.provider || item.model,
  ].filter(Boolean);
  return parts.join(" · ") || "Alchemy Lab";
}

function labHistoryTags(item) {
  return [
    item.style_name,
    item.style_family,
    ...(Array.isArray(item.keywords) ? item.keywords : []),
  ].filter(Boolean).slice(0, 6);
}

function labHistoryQualityText(item) {
  if (!item) return "";
  const quality = {
    quality_enhancement_mode: item.quality_enhancement_mode,
    quality_enhancement_strategy: item.quality_enhancement_strategy,
    quality_enhancement_applied: item.quality_enhancement_applied,
    text_hierarchy_applied: item.text_hierarchy_applied,
    text_hierarchy_summary: item.text_hierarchy_summary,
    art_direction_summary: item.art_direction_summary,
  };
  return [labQualityMetaText(quality), labQualityDetailsText(quality)].filter(Boolean).join(" · ");
}

function openLabModule(moduleId = "rare-style-explorer") {
  if (moduleId !== "rare-style-explorer") return;
  labState.activeModule = moduleId;
  if (document.body.dataset.activeModule !== "lab") switchTab("lab");
  renderLabModuleState();
  if (!labState.loaded && !labState.loading) {
    loadLabStyles().catch((error) => updateLabNotice(`风格加载失败：${friendlyError(error)}`, "error"));
  }
  if (!labState.historyLoaded && !labState.historyLoading) {
    loadLabHistory({ silent: true }).catch((error) => updateLabNotice(`Lab 历史加载失败：${friendlyError(error)}`, "warning"));
  }
}

function openLabHome() {
  labState.activeModule = "";
  if (document.body.dataset.activeModule !== "lab") switchTab("lab");
  renderLabModuleState();
}

function renderLabModuleState() {
  const active = labState.activeModule === "rare-style-explorer";
  if (els.labHomePanel) els.labHomePanel.hidden = active;
  if (els.rareStyleExplorerPanel) els.rareStyleExplorerPanel.hidden = !active;
}

function canUseLabDropdown() {
  return Boolean(els.labNavMenu && els.labNavDropdown && window.matchMedia("(min-width: 761px)").matches);
}

function normalizeModuleRouteToken(value) {
  const token = decodeURIComponent(String(value || ""))
    .replace(/^#/, "")
    .replace(/^\/+/, "")
    .trim()
    .toLowerCase();
  if (["rare-style-explorer", "rare_style_explorer"].includes(token)) return "rare-style-explorer";
  if (["lab", "alchemy-lab", "alchemy_lab"].includes(token)) return "lab";
  if (["v3", "3.0", "creative-agent-v3", "creative_agent_v3"].includes(token)) return "v3";
  if (["image", "v1", "v2", "account"].includes(token)) return token === "v1" ? "image" : token;
  return "";
}

function initialModuleRoute() {
  const pathToken = window.location.pathname.replace(/^\/+/, "").replace(/\/+$/, "").toLowerCase();
  if (pathToken === "creative-agent-v3" || pathToken.startsWith("creative-agent-v3/")) return "v3";
  const params = new URLSearchParams(window.location.search);
  const directRoute = normalizeModuleRouteToken(params.get("module") || params.get("tab") || window.location.hash);
  if (directRoute) return directRoute;
  try {
    return normalizeModuleRouteToken(window.sessionStorage.getItem(pendingModuleRouteStorageKey));
  } catch {
    return "";
  }
}

function initialV3ScenarioFromPath() {
  const pathToken = window.location.pathname.replace(/^\/+/, "").replace(/\/+$/, "").toLowerCase();
  if (!pathToken.startsWith("creative-agent-v3/")) return "";
  const scenarioToken = pathToken.split("/")[1] || "";
  const scenarioMap = {
    general: "general_creative",
    ecommerce: "ecommerce",
    "new-media": "new_media",
    "private-domain": "private_domain",
    "brand-ip": "brand_ip",
  };
  return scenarioMap[scenarioToken] || "";
}

function v3ProjectIdFromRoute() {
  const params = new URLSearchParams(window.location.search);
  return String(params.get("project_id") || params.get("project") || "").trim();
}

function v3ProjectUsesProfessionalWorkspace(project) {
  return v3ProjectWorkspace(project) === "professional";
}

function v3ProjectWorkspace(project) {
  const projectMetadata = project?.metadata && typeof project.metadata === "object" ? project.metadata : {};
  const summaryMetadata = project?.memory_summary?.metadata && typeof project.memory_summary.metadata === "object"
    ? project.memory_summary.metadata
    : {};
  const workspace = String(projectMetadata.v3_workspace ?? summaryMetadata.v3_workspace ?? "").trim().toLowerCase();
  return workspace === "professional" ? "professional" : "standard";
}

function syncV3WorkspaceRoute() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (!path.startsWith("/creative-agent-v3")) return;
  const url = new URL(window.location.href);
  if (v3State.workspaceMode === "professional") url.searchParams.set("workspace", "professional");
  else url.searchParams.delete("workspace");
  if (v3State.currentProject?.project_id) {
    url.searchParams.set("project_id", v3State.currentProject.project_id);
    url.searchParams.delete("home");
  } else {
    url.searchParams.delete("project_id");
    url.searchParams.delete("project");
    url.searchParams.set("home", "1");
  }
  window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
}

function renderV3WorkspaceMode() {
  globalThis.AlchemyReceipts?.renderOriginals?.();
  const professional = v3State.workspaceMode === "professional";
  const v3HomeHref = "/creative-agent-v3?home=1";
  document.body.dataset.v3Workspace = professional ? "professional" : "standard";
  document.querySelectorAll("[data-v3-route-link]").forEach((link) => {
    link.setAttribute("href", v3HomeHref);
  });
  if (els.v3StandardHomeSurface) els.v3StandardHomeSurface.hidden = professional;
  if (els.v3ProfessionalHomeSurface) els.v3ProfessionalHomeSurface.hidden = !professional;
  if (els.v3VisualAssetLibraryPanel) els.v3VisualAssetLibraryPanel.hidden = !professional;
  const hubTarget = professional ? els.v3ProfessionalProjectHubSlot : els.v3StandardHomeSurface;
  if (hubTarget && els.v3ProjectHub && els.v3ProjectHub.parentElement !== hubTarget) hubTarget.appendChild(els.v3ProjectHub);
  if (els.v3HomeEyebrow) els.v3HomeEyebrow.textContent = professional ? "Professional Mode · Projects" : "Alchemy Creative Agent 3.0";
  if (els.v3HomeTitle) els.v3HomeTitle.textContent = professional ? "专业项目工作区" : "V3 项目工作台";
  if (els.v3HomeIntro) {
    els.v3HomeIntro.textContent = professional
      ? "选择项目模板并创建专业项目。进入项目后可明确选择已启用视觉资产；资产只保护其负责的真实信息。"
      : "先选要做的项目类型，再创建项目。后续每次继续创作都会读取本项目已确认的风格和结果。";
  }
  if (els.v3HistoryEyebrow) els.v3HistoryEyebrow.textContent = professional ? "Professional Projects" : "V3 Projects";
  if (els.v3HistoryTitle) els.v3HistoryTitle.textContent = professional ? "最近专业项目" : "最近项目";
  if (els.v3HistoryIntro) {
    els.v3HistoryIntro.textContent = professional
      ? "这里显示从专业版建立的项目。打开项目后，可以在项目概览选择或管理本项目使用的视觉资产。"
      : "按项目展示最近生成的图片。点图片看整组产物，点“继续项目”回到工作页继续做。";
  }
}

function setV3WorkspaceMode(mode, { openHome = false, updateRoute = true } = {}) {
  v3State.workspaceMode = mode === "professional" ? "professional" : "standard";
  if (openHome) openV3Home({ silent: true });
  else {
    renderV3ViewState();
    renderV3HomeTemplateChooser();
    renderV3Projects();
  }
  if (v3State.workspaceMode === "professional" && !v3State.visualAssetsLoaded && !v3State.visualAssetsLoading) {
    void loadV3VisualAssets({ silent: true, force: true });
  }
  if (updateRoute) syncV3WorkspaceRoute();
}

function panelExists(tabName) {
  return Array.from(els.panels).some((panel) => panel.dataset.panel === tabName);
}

function restoreInitialModuleRoute() {
  const route = initialModuleRoute();
  try {
    window.sessionStorage.removeItem(pendingModuleRouteStorageKey);
  } catch {
    // Ignore storage failures; direct URL routing remains available.
  }
  if (route === "rare-style-explorer") {
    openLabModule("rare-style-explorer");
    setLabNavOpen(false);
    return;
  }
  if (route === "lab") {
    openLabHome();
    setLabNavOpen(false);
    return;
  }
  if (route === "v3") {
    switchTab("v3");
    const scenarioFromPath = initialV3ScenarioFromPath();
    const projectId = v3ProjectIdFromRoute();
    if (projectId && !scenarioFromPath && new URLSearchParams(window.location.search).get("home") !== "1") {
      void openV3Project(projectId);
      return;
    }
    openV3Home({ silent: true, updateRoute: !scenarioFromPath });
    if (scenarioFromPath && scenarioFromPath !== "general_creative") {
      updateV3Notice("这个模板入口已经并入项目页，请先打开或新建一个 V3 项目。", "info");
    }
    return;
  }
  if (route && panelExists(route)) {
    switchTab(route);
  }
}

async function initV3Shell({ force = false } = {}) {
  if (v3State.projectsLoading || (v3State.loaded && !force)) {
    renderV3ViewState();
    renderV3ScenarioState();
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    renderV3Job(v3State.currentJob);
    return;
  }
  v3State.projectsLoading = true;
  v3State.templateCatalogStatus = "loading";
  v3State.templateCatalogError = "";
  renderV3ViewState();
  const localProjects = readV3LocalProjects();
  if (localProjects.length) {
    v3State.projects = mergeV3ProjectItems(localProjects, v3State.projects || []).slice(0, v3ProjectHomePageSize);
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
  }
  if (v3State.view === "home" && !v3State.projectOpening) {
    updateV3Notice("正在读取 V3 项目。", "info");
  }
  try {
    await waitForV3Paint();
    const payload = await readWithTimeout(request, `${v3ApiBase}/projects?limit=${v3ProjectFetchLimit}&view=summary`, { retry: true });
    v3State.templates = Array.isArray(payload.templates) ? payload.templates : [];
    v3State.templateCatalogStatus = v3State.templates.length ? "ready" : "empty";
    const apiProjects = Array.isArray(payload.projects) ? payload.projects : [];
    v3State.projects = mergeV3HomeProjectPage(apiProjects, localProjects);
    v3State.projectsNextCursor = payload.next_cursor || null;
    v3State.projectsHasMore = Boolean(payload.has_more && v3State.projectsNextCursor);
    const serverTotal = Number(payload.total);
    v3State.projectsTotal = Number.isFinite(serverTotal) && serverTotal >= 0
      ? Math.floor(serverTotal)
      : v3State.projects.length;
    v3State.projectsLoadError = "";
    v3State.projectRenderLimit = v3ProjectHomePageSize;
    v3State.projectsLoaded = true;
    writeV3LocalProjects(v3State.projects, { keepOtherPages: true });
    v3State.loaded = true;
    renderV3ViewState();
    renderV3ScenarioState();
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    renderV3HeroHistory();
    renderV3ProjectDetail();
    renderV3Job(v3State.currentJob);
    if (v3State.view === "home" && !v3State.projectOpening) {
      updateV3Notice("V3 项目工作台已就绪。", "success");
    }
    const firstPageProjectIds = v3State.projects
      .slice(0, v3ProjectHomePageSize)
      .map((project) => String(project?.project_id || "").trim())
      .filter(Boolean);
    void loadV3HomePreviews(firstPageProjectIds);
  } catch (error) {
    if (error.name === "TimeoutError" && v3State.projects?.length) {
      v3State.templateCatalogStatus = v3State.templates?.length ? "ready" : "failed";
      v3State.projectsLoadError = "项目同步超时，已保留当前项目。";
      updateV3Notice(v3State.projectsLoadError, "warning");
      return;
    }
    v3State.templates = [];
    v3State.templateCatalogStatus = "failed";
    v3State.templateCatalogError = "项目类型暂时无法读取";
    v3State.projects = [];
    v3State.projectsNextCursor = null;
    v3State.projectsHasMore = false;
    v3State.projectsTotal = null;
    v3State.projectsLoadError = friendlyError(error);
    clearV3LocalCaches();
    v3State.templates = [];
    v3State.projectsLoaded = true;
    v3State.loaded = true;
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    if (v3State.view === "home" && !v3State.projectOpening) {
      updateV3Notice(`V3 项目加载失败：${friendlyError(error)}`, "warning");
    }
  } finally {
    v3State.projectsLoading = false;
    // The initial catalog render deliberately shows a loading placeholder.
    // Re-render after the request settles so a refresh cannot leave the
    // available template catalog permanently hidden behind that placeholder.
    renderV3HomeTemplateChooser();
    renderV3ScenarioState();
  }
}

function clearV3PendingUploads({ render = false } = {}) {
  v3State.files = [];
  v3State.uploadedAssets = [];
  v3State.uploadFingerprints = {};
  if (els.v3AssetInput) els.v3AssetInput.value = "";
  if (render) renderV3Assets();
}

function handleV3ScenarioClick(button) {
  const scenarioId = button.dataset.v3Scenario || "general_creative";
  if (button.dataset.v3Placeholder === "true" || !v3ScenarioCanCreate(scenarioId)) {
    setV3Scenario(scenarioId);
    openV3Home({ silent: true });
    showGlobalToast(`${v3ScenarioLabel(scenarioId)} 已并入项目页，请先打开或新建一个 V3 项目。`, "warning");
    return;
  }
  openV3ScenarioWorkspace(scenarioId);
}

function openV3Home({ silent = false, updateRoute = true } = {}) {
  window.AlchemyBridgeTrial?.close();
  const cancelledProjectOpening = Boolean(v3State.projectOpening);
  invalidateV3ProjectDetail("");
  if (v3State.followingGeneration) {
    v3State.followingGeneration = null;
    clearV3Progress();
  }
  if (cancelledProjectOpening) {
    v3State.projectOpening = false;
    if (els.v3WorkspaceView) delete els.v3WorkspaceView.dataset.v3Opening;
    setV3PageLoading(false);
  }
  v3State.workspaceMode = "standard";
  v3State.view = "home";
  closeV3ProjectSubpage({ silent: true });
  v3State.currentProject = null;
  v3State.currentJob = null;
  v3State.ecommerceSubmissionReceipt = null;
  v3State.ecommerceSubmissionErrorProjectId = "";
  v3State.selectedResult = null;
  v3State.pendingNegativeFeedbackOutputId = "";
  v3State.projectTimeline = [];
  v3State.activeProjectStep = "compose";
  if (v3State.loading && !v3State.projectCreationPending) setV3Busy(false);
  clearV3PendingUploads();
  renderV3ViewState();
  renderV3ScenarioState();
  renderV3HomeTemplateChooser();
  renderV3Projects();
  renderV3History();
  renderV3ProjectDetail();
  renderV3Job(null);
  if (updateRoute) syncV3WorkspaceRoute();
  window.setTimeout(() => window.scrollTo({ top: 0, behavior: "smooth" }), 0);
  const shouldLoadProjects = !v3State.projectsLoaded && !v3State.projectsLoading && !v3State.loading;
  if (!shouldLoadProjects) {
    const visibleIds = v3ProjectImageGroups().slice(0, v3State.projectRenderLimit)
      .map((group) => group.projectId);
    if (visibleIds.length) void loadV3HomePreviews(visibleIds);
  }
  if (shouldLoadProjects) {
    updateV3Notice("正在后台同步最近项目。", "info");
    window.setTimeout(() => {
      void loadV3Projects({ silent: true }).catch((error) => {
        if (!silent) showGlobalToast(`V3 项目加载失败：${friendlyError(error)}`, "warning");
      });
    }, 40);
  }
}

function openV3ScenarioWorkspace(scenarioId = "general_creative", { fromRoute = false, fromHistory = false } = {}) {
  let requested = scenarioId || "general_creative";
  if (!v3State.currentProject?.project_id) {
    openV3Home({ silent: true });
    showGlobalToast("请先新建或打开一个 V3 项目，再继续生成。", "warning");
    return;
  }
  const projectScenario = v3ScenarioForTemplate(v3State.currentProject.primary_template_id || "general_template");
  if (requested !== projectScenario) {
    requested = projectScenario;
    if (!fromHistory) {
      showGlobalToast(`这个项目属于${v3TemplatePlainLabel(v3State.currentProject.primary_template_id || "general_template")}，已回到对应工作区。`, "info");
    }
  }
  v3State.selectedTemplate = v3TemplateIdForScenario(requested);
  if (!v3ScenarioCanCreate(requested)) {
    setV3Scenario(requested, { fromRoute });
    renderV3ProjectDetail();
    showGlobalToast(`${v3ScenarioLabel(requested)} 当前暂不可用，可以先使用已开放的模板继续。`, "warning");
    return;
  }
  v3State.view = "workspace";
  closeV3ProjectSubpage({ silent: true });
  setV3Scenario(requested, { fromRoute });
  renderV3ViewState();
  renderV3ProjectDetail();
  renderV3Job(v3State.currentJob);
  if (!fromHistory) {
    updateV3Notice(v3ScenarioNotice(requested), "info");
  }
}

function renderV3ViewState() {
  const isWorkspace = v3State.view === "workspace";
  if (els.v3HomeView) els.v3HomeView.hidden = isWorkspace;
  if (els.v3WorkspaceView) els.v3WorkspaceView.hidden = !isWorkspace;
  renderV3WorkspaceMode();
  // A project switch clears currentProject before the network response. Keep
  // the asset panel fail-closed during that transition so a previous
  // Professional project cannot bleed into a Standard project entry.
  renderV3ProjectVisualAssetPanel();
}

function v3ScenarioCanCreate(scenarioId) {
  const templateId = v3TemplateIdForScenario(scenarioId);
  return Boolean(v3State.currentProject?.project_id && v3TemplateCanCreate(templateId));
}

function v3TemplateIdForScenario(scenarioId) {
  if (scenarioId === "ecommerce") return "ecommerce_template";
  if (scenarioId === "photography") return "photographer_template";
  return "general_template";
}

function v3ScenarioForTemplate(templateId) {
  if (templateId === "ecommerce_template") return "ecommerce";
  if (templateId === "photographer_template") return "photography";
  return "general_creative";
}

function v3TemplateCanCreate(templateId) {
  if (v3State.templateCatalogStatus !== "ready") return false;
  const templates = Array.isArray(v3State.templates) ? v3State.templates : [];
  const template = templates.find((item) => item.template_id === templateId);
  return Boolean(template?.project_can_create_jobs);
}

function v3DefaultPresetForScenario(scenarioId) {
  if (scenarioId === "ecommerce") return null;
  const defaults = {
    general_creative: "campaign_poster",
    photography: "single_hero",
  };
  return defaults[scenarioId] || "campaign_poster";
}

function v3AvailableTemplates() {
  if (v3State.templateCatalogStatus !== "ready") return [];
  const fromApi = Array.isArray(v3State.templates) ? v3State.templates : [];
  const seen = new Set();
  return fromApi
    .filter((template) => template?.template_id && !seen.has(template.template_id) && seen.add(template.template_id))
    .sort((a, b) => {
      const order = { general_template: 0, ecommerce_template: 1, photographer_template: 2 };
      const aOrder = Object.prototype.hasOwnProperty.call(order, a.template_id) ? order[a.template_id] : 9;
      const bOrder = Object.prototype.hasOwnProperty.call(order, b.template_id) ? order[b.template_id] : 9;
      if (aOrder !== bOrder) return aOrder - bOrder;
      return String(a.display_name || "").localeCompare(String(b.display_name || ""), "zh-Hans-CN");
    });
}

function v3TemplateById(templateId) {
  return v3AvailableTemplates().find((template) => template.template_id === templateId) || null;
}

function v3TemplatePlainLabel(templateId) {
  const stableLabels = {
    general_template: "通用模板",
    ecommerce_template: "电商模板",
    photographer_template: "摄影师模板",
  };
  if (stableLabels[templateId]) return stableLabels[templateId];
  const template = v3TemplateById(templateId);
  return template?.display_name || "项目类型";
}

function v3TemplateDisplayDescription(template) {
  if (template?.template_id === "ecommerce_template") {
    return "上传商品图、说明想要的画面并选择数量；每张图片都按本次需求单独整理。";
  }
  return template?.description || v3HomeTemplateCopy(template?.template_id).intro;
}

function v3ProjectTemplateId(project) {
  const canonicalId = String(project?.primary_template_id || project?.template_id || "").trim();
  if (canonicalId) return canonicalId;
  // Read-compatible adapter for summaries persisted before the canonical field
  // was projected.  It accepts only the exact historic public labels; it does
  // not infer a specialized template from the user's goal or image content.
  const legacyLabels = {
    "通用模板": "general_template",
    "电商模板": "ecommerce_template",
    "摄影师模板": "photographer_template",
  };
  return legacyLabels[String(project?.active_template_label || "").trim()] || "";
}

function v3ProjectTemplateLabel(project) {
  const templateId = v3ProjectTemplateId(project);
  return templateId ? v3TemplatePlainLabel(templateId) : "项目类型待确认";
}

function v3LatestConfirmedBrandMemory(project = v3State.currentProject) {
  const proposals = Array.isArray(project?.brand_memory_proposals) ? project.brand_memory_proposals : [];
  return proposals
    .filter((item) => item?.status === "confirmed")
    .sort((a, b) => Date.parse(b.confirmed_at || b.created_at || 0) - Date.parse(a.confirmed_at || a.created_at || 0))[0] || null;
}

function v3BrandMemoryIdLabel(brandId) {
  const raw = String(brandId || "").trim();
  if (!raw) return "";
  return raw.length > 18 ? `${raw.slice(0, 10)}...${raw.slice(-5)}` : raw;
}

function v3BrandMemoryStatus(project = v3State.currentProject) {
  const proposal = v3LatestConfirmedBrandMemory(project);
  const brandId = project?.linked_brand_id || proposal?.target_brand_id || "";
  const selectedRefs = v3UsefulReferenceItems(project);
  const proposalRefCount = (proposal?.reference_output_ids || []).length + (proposal?.reference_asset_ids || []).length;
  const referenceCount = Math.max(selectedRefs.length, proposalRefCount);
  const saved = Boolean(brandId || proposal);
  return {
    saved,
    brandId,
    brandIdLabel: v3BrandMemoryIdLabel(brandId),
    brandName: proposal?.brand_name_suggestion || project?.title || "当前项目风格",
    confirmedAt: proposal?.confirmed_at || "",
    styleSummary: proposal?.style_summary || project?.confirmed_style_summary || project?.short_summary || project?.user_goal || "",
    keepNotes: Array.isArray(proposal?.keep_notes) ? proposal.keep_notes : [],
    avoidNotes: Array.isArray(proposal?.avoid_notes) ? proposal.avoid_notes : [],
    referenceCount,
    canSave: Boolean(project?.project_id && selectedRefs.length),
  };
}

function v3BrandMemoryConsistencyCopy(status = v3BrandMemoryStatus()) {
  if (status.saved && status.referenceCount > 0) {
    return "一致性强：后续项目会读取这组风格笔记和已确认图片，但仍会受新需求、参考图和模型随机性影响";
  }
  if (status.canSave) {
    return "一致性较强：当前已有确认方向，保存后可以被新项目继续读取";
  }
  return "一致性一般：先选中满意图片，再保存长期风格会更稳定";
}

function v3SetBrandMemoryForNextProject(status = v3BrandMemoryStatus()) {
  if (!status.saved || !status.brandId) {
    showGlobalToast("这个项目还没有可复用的长期风格。", "warning");
    return;
  }
  v3State.selectedBrandMemory = {
    brand_id: status.brandId,
    brand_name: status.brandName,
    source_project_id: v3State.currentProject?.project_id || "",
  };
  openV3Home({ silent: true });
  renderV3HomeTemplateChooser();
  updateV3Notice(`新项目将沿用「${status.brandName}」的长期风格。`, "success");
  if (els.v3NewProjectGoalInput?.focus) window.setTimeout(() => els.v3NewProjectGoalInput.focus(), 120);
}

function clearV3SelectedBrandMemory() {
  v3State.selectedBrandMemory = null;
  renderV3HomeTemplateChooser();
  updateV3Notice("已取消沿用长期风格，新项目会按新需求重新开始。", "info");
}

function v3HomeTemplateCopy(templateId) {
  if (templateId === "photographer_template") {
    return {
      title: "摄影创作项目",
      intro: "适合人像、风景、静物和动物摄影。先说明主体、场景与希望的摄影感，进入项目后再选单张、参考重拍或三张专业套图。",
      goalLabel: "这组摄影想拍什么",
      goalHint: "先写一句拍摄目标即可。参考图、拍摄方式与具名摄影师档案都在项目里明确确认。",
      button: "创建摄影创作项目",
      placeholder: "例如：在清晨山谷里拍一组安静、有空气感的自然风景摄影作品",
    };
  }
  if (templateId === "ecommerce_template") {
    return {
      title: "电商创意项目",
      intro: "上传商品参考图、说清想要的画面，再选择数量。系统会为每张图整理完整画面方向，并优先保持实物一致。",
      goalLabel: "这次商品想呈现什么效果",
      goalHint: "先写一句目标即可。平台、市场和已确认的商品事实可在项目里作为补充信息填写。",
      button: "创建电商创意项目",
      placeholder: "例如：参考这款饮品，做明亮清爽、有夏日感的上架商品图片",
    };
  }
  return {
    title: "通用创意项目",
    intro: "适合海报、社媒封面、活动主视觉和通用商业图片。V3 会沿着本项目已确认结果继续生成。",
    goalLabel: "这个项目想做什么",
    goalHint: "写一句自然语言就行，上传参考图和继续生成都可以进项目后再做。",
    button: "创建通用创意项目",
    placeholder: "例如：做一组清爽高级的新饮品宣传图，适合小红书封面和店铺活动页",
  };
}

function selectV3HomeTemplate(templateId, { silent = false } = {}) {
  const template = v3TemplateById(templateId);
  if (!template || !v3TemplateCanCreate(template.template_id)) {
    renderV3HomeTemplateChooser();
    if (!silent) updateV3Notice("这个项目类型暂时无法创建。请重新读取可用状态后再试。", "warning");
    return;
  }
  v3State.selectedTemplate = template.template_id;
  const scenarioId = v3ScenarioForTemplate(template.template_id);
  v3State.selectedScenario = scenarioId;
  v3State.selectedPreset = v3State.presetByScenario[scenarioId] || v3DefaultPresetForScenario(scenarioId);
  renderV3HomeTemplateChooser();
  renderV3ScenarioState();
  if (!silent) {
    updateV3Notice(`${v3TemplatePlainLabel(template.template_id)}已选好，写一句目标就可以创建项目。`, "info");
  }
}

function renderV3HomeTemplateChooser() {
  if (!els.v3TemplateChooser) return;
  const catalogStatus = v3State.templateCatalogStatus;
  if (catalogStatus === "idle" || catalogStatus === "loading") {
    renderV3TemplateUnavailableCopy();
    els.v3TemplateChooser.innerHTML = "<span class=\"v3-template-catalog-loading\">正在读取可用项目类型，读取完成前不能创建项目…</span>";
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = true;
    return;
  }
  if (catalogStatus === "failed") {
    renderV3TemplateUnavailableCopy();
    els.v3TemplateChooser.innerHTML = "<span class=\"v3-template-catalog-error\">项目类型暂时无法读取，未显示可创建模板。</span><button class=\"button compact ghost\" type=\"button\" data-v3-template-retry>重新加载</button>";
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = true;
    return;
  }
  if (catalogStatus === "empty") {
    renderV3TemplateUnavailableCopy();
    els.v3TemplateChooser.innerHTML = "<span class=\"v3-template-catalog-error\">当前没有可创建的项目类型，请稍后重新加载。</span><button class=\"button compact ghost\" type=\"button\" data-v3-template-retry>重新加载</button>";
  }
  const templates = v3AvailableTemplates();
  if (!templates.some((template) => template.project_can_create_jobs)) {
    renderV3TemplateUnavailableCopy();
    els.v3TemplateChooser.innerHTML = "<span class=\"v3-template-catalog-error\">当前没有可创建的项目类型，请稍后重新加载。</span><button class=\"button compact ghost\" type=\"button\" data-v3-template-retry>重新加载</button>";
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = true;
    return;
  }
  if (!templates.some((template) => template.template_id === v3State.selectedTemplate && template.project_can_create_jobs)) {
    v3State.selectedTemplate = templates.find((template) => template.project_can_create_jobs)?.template_id || "";
  }
  if (!v3State.selectedTemplate) {
    renderV3TemplateUnavailableCopy();
    els.v3TemplateChooser.innerHTML = "<span class=\"v3-template-catalog-error\">当前没有可创建的项目类型，请稍后重新加载。</span>";
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = true;
    return;
  }
  const copy = v3HomeTemplateCopy(v3State.selectedTemplate);
  if (els.v3NewProjectGoalLabel) els.v3NewProjectGoalLabel.textContent = copy.goalLabel;
  if (els.v3NewProjectGoalHint) els.v3NewProjectGoalHint.textContent = copy.goalHint;
  if (els.v3NewProjectGoalInput) els.v3NewProjectGoalInput.placeholder = copy.placeholder;
  if (els.v3NewProjectBtn) els.v3NewProjectBtn.textContent = copy.button;
  if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = !v3TemplateCanCreate(v3State.selectedTemplate) || v3State.loading;
  renderV3SelectedBrandMemoryBar();
  renderV3CreateVisualAssetBindingPanel();
  els.v3TemplateChooser.innerHTML = "";
  templates.forEach((template) => {
    const canCreate = Boolean(template.project_can_create_jobs);
    const isSelected = template.template_id === v3State.selectedTemplate;
    const scenarioId = template.scenario_id || v3ScenarioForTemplate(template.template_id);
    const card = document.createElement("button");
    card.type = "button";
    card.className = `v3-template-choice${isSelected ? " active" : ""}${canCreate ? "" : " locked"}`;
    card.dataset.v3TemplateChoice = template.template_id;
    card.dataset.v3TemplateScenario = scenarioId;
    card.disabled = !canCreate;
    card.setAttribute("aria-pressed", String(isSelected && canCreate));
    card.innerHTML = `
      <strong>${escapeHtml(template.display_name || "项目模板")}</strong>
      ${canCreate ? "" : "<span>稍后开放</span>"}
      <small>${escapeHtml(v3TemplateDisplayDescription(template))}</small>
    `;
    els.v3TemplateChooser.appendChild(card);
  });
}

function v3ActiveVisualAssetsForProjectCreate() {
  return (Array.isArray(v3State.visualAssets) ? v3State.visualAssets : [])
    .filter((asset) => asset?.lifecycle_status !== "archived" && v3VisualAssetIsActive(asset));
}

function v3SelectedCreateVisualAsset() {
  const assetId = String(v3State.createVisualAssetBindingId || "").trim();
  if (!assetId) return null;
  return v3ActiveVisualAssetsForProjectCreate().find((asset) => asset.visual_asset_id === assetId) || null;
}

function renderV3CreateVisualAssetBindingPanel() {
  const panel = els.v3CreateVisualAssetBindingPanel;
  if (!panel) return;
  const professional = v3State.workspaceMode === "professional";
  panel.hidden = !professional;
  if (!professional) {
    v3State.createVisualAssetBindingId = "";
    return;
  }
  if (!els.v3CreateVisualAssetBindingChoices) return;
  const activeAssets = v3ActiveVisualAssetsForProjectCreate();
  if (v3State.createVisualAssetBindingId && !activeAssets.some((asset) => asset.visual_asset_id === v3State.createVisualAssetBindingId)) {
    v3State.createVisualAssetBindingId = "";
  }
  if (v3State.visualAssetsLoading || !v3State.visualAssetsLoaded) {
    els.v3CreateVisualAssetBindingChoices.innerHTML = "<div class=\"v3-create-visual-asset-empty\">正在读取可用人物资产。</div>";
    return;
  }
  if (v3State.visualAssetsError) {
    els.v3CreateVisualAssetBindingChoices.innerHTML = "<div class=\"v3-create-visual-asset-empty\">暂时无法读取人物资产；仍可先创建项目，稍后在项目内选择。</div>";
    return;
  }
  if (!activeAssets.length) {
    els.v3CreateVisualAssetBindingChoices.innerHTML = "<div class=\"v3-create-visual-asset-empty\">还没有已启用人物资产；本项目将按普通专业项目创建。</div>";
    return;
  }
  const noneChecked = v3State.createVisualAssetBindingId ? "" : "checked";
  const assetChoices = activeAssets.map((asset) => `
    <label class="v3-create-visual-asset-choice">
      <input type="radio" name="v3CreateVisualAssetBinding" value="${escapeHtml(asset.visual_asset_id)}" ${asset.visual_asset_id === v3State.createVisualAssetBindingId ? "checked" : ""} />
      <span><strong>${escapeHtml(asset.display_name || "人物资产")}</strong><small>创建后立即绑定当前启用版本</small></span>
    </label>
  `).join("");
  els.v3CreateVisualAssetBindingChoices.innerHTML = `
    <label class="v3-create-visual-asset-choice">
      <input type="radio" name="v3CreateVisualAssetBinding" value="" ${noneChecked} />
      <span><strong>不使用人物资产</strong><small>之后仍可在项目概览中选择</small></span>
    </label>
    ${assetChoices}
  `;
}

function handleV3CreateVisualAssetChoiceChange(event) {
  const input = event.target instanceof HTMLInputElement ? event.target : null;
  if (!input || input.name !== "v3CreateVisualAssetBinding") return;
  v3State.createVisualAssetBindingId = input.value || "";
  renderV3CreateVisualAssetBindingPanel();
}

function renderV3SelectedBrandMemoryBar() {
  if (!els.v3SelectedBrandMemoryBar) return;
  const memory = v3State.selectedBrandMemory;
  els.v3SelectedBrandMemoryBar.hidden = !memory?.brand_id;
  if (!memory?.brand_id) {
    els.v3SelectedBrandMemoryBar.innerHTML = "";
    return;
  }
  els.v3SelectedBrandMemoryBar.innerHTML = `
    <div>
      <span>将沿用长期风格</span>
      <strong>${escapeHtml(memory.brand_name || "已保存风格")}</strong>
      <p>新项目创建后会读取这组风格笔记和已确认图片，帮助后续生成保持同一套视觉感觉。</p>
    </div>
    <button class="button compact ghost" type="button" data-v3-selected-memory-action="clear">取消沿用</button>
  `;
}

function handleV3SelectedBrandMemoryBarClick(event) {
  const button = event.target.closest("[data-v3-selected-memory-action]");
  if (!button) return;
  if (button.dataset.v3SelectedMemoryAction === "clear") {
    clearV3SelectedBrandMemory();
  }
}

function handleV3HomeTemplateChoice(event) {
  const retry = event.target.closest("[data-v3-template-retry]");
  if (retry) {
    void loadV3Projects({ silent: false, force: true });
    return;
  }
  const card = event.target.closest("[data-v3-template-choice]");
  if (!card) return;
  const templateId = card.dataset.v3TemplateChoice || "general_template";
  if (card.disabled || !v3TemplateCanCreate(templateId)) {
    showGlobalToast("这个项目类型还在准备中，当前不能创建项目。", "warning");
    return;
  }
  selectV3HomeTemplate(templateId);
}

function renderV3TemplateUnavailableCopy() {
  if (els.v3NewProjectGoalLabel) els.v3NewProjectGoalLabel.textContent = "项目目标";
  if (els.v3NewProjectGoalHint) els.v3NewProjectGoalHint.textContent = "项目类型读取成功后，才能创建新项目。";
  if (els.v3NewProjectBtn) els.v3NewProjectBtn.textContent = "等待项目类型";
}

function v3ScenarioNotice(scenarioId) {
  if (scenarioId === "ecommerce") {
    return "电商创意已就绪：上传商品图、写一句需求并选择数量；平台信息可按需补充。";
  }
  if (scenarioId === "photography") {
    return "摄影师工作区会在你明确确认具名档案后，才将其固定到本次任务。";
  }
  return "通用创意已就绪：写一句需求，可选上传参考图，就能生成一组图片。";
}

function v3ScenarioWorkspaceCopy(scenarioId = "general_creative") {
  if (scenarioId === "photography") {
    return {
      eyebrow: "摄影创作",
      title: "摄影师 Agent",
      intro: "选择通用摄影，或手动确认一个可用的具名摄影师档案。",
      promptLabel: "这次想拍什么？",
      promptPlaceholder: "例如：在自然窗光下为同一人物拍一组安静克制的肖像",
      promptHint: "场景、光线和构图由本次需求决定；不会因具名档案自动锁定素材风格。",
      assetTitle: "上传主体或参考图",
      assetEmpty: "还没有参考图",
      assetSummaryEmpty: "可选上传人物、动物或场景参考图。",
      assetSummaryWithCount: (count) => `${count} 张参考图已加入`,
      brandNameLabel: "项目名称",
      brandToneLabel: "希望的画面感觉",
      resultTitle: "本次拍摄结果",
      emptyResult: "生成的摄影作品会显示在这里，并同步到项目主页。",
      pendingResult: "摄影任务正在准备，稍后会显示图片。",
      createLabel: "生成摄影作品",
      generateLabel: "继续生成",
      selectLabel: "设为延续方向",
      busyLabel: "生成摄影作品中…",
      readyNotice: "当前是摄影师工作区。",
      planningNotice: "V3 正在规划拍摄方向。",
      generatedNotice: "摄影作品已生成，可选择满意结果继续创作。",
      summaryIntro: "V3 会整理主体、场景和拍摄方向。",
      summaryFootnote: "具名摄影师档案只在明确确认后才会进入任务绑定。",
      summaryPill: "摄影师工作区",
    };
  }
  const ecommerce = scenarioId === "ecommerce";
  if (ecommerce) {
    return {
      eyebrow: "电商特调",
      title: "电商特调 Agent",
      intro: "上传商品参考图、写一句想要的画面并选择数量。每张图都会由本次需求决定，不预设固定图组。",
      promptLabel: "这次商品图想呈现什么效果",
      promptPlaceholder: "例如：参考商品图，做一张自然明亮、适合夏季上架的饮品图片",
      promptHint: "一句自然语言即可；平台、市场和商品事实可在补充信息中按需填写。",
      assetTitle: "上传商品图",
      assetEmpty: "上传商品参考图后更容易保持实物一致",
      assetSummaryEmpty: "建议上传清晰、可确认的商品实拍图；其他参考图可作为补充。",
      assetSummaryWithCount: (count) => `${count} 张商品/参考图已加入`,
      brandNameLabel: "品牌或店铺名",
      brandToneLabel: "店铺希望的感觉",
      resultTitle: "本次生成",
      emptyResult: "生成的电商图会显示在这里，并同步到项目主页。",
      pendingResult: "图片正在准备，稍后会显示最终交付。",
      createLabel: "生成新电商图",
      generateLabel: "继续生成",
      selectLabel: "设为延续方向",
      busyLabel: "正在准备生成...",
      readyNotice: "当前是电商特调 Agent。",
      planningNotice: "V3 正在沿用项目风格生成电商图。",
      generatedNotice: "电商图片已生成，可以查看并继续使用满意的结果。",
      summaryIntro: "V3 会整理商品图、画面方向和出图结果。",
      summaryFootnote: "重点看图片是否能直接上架或做详情页。",
      summaryPill: "电商专属",
    };
  }
  return {
    eyebrow: "通用创意",
    title: "通用创意 Agent",
    intro: "写一句需求，可选参考图，生成同项目风格图片。",
    promptLabel: "这次想继续做什么",
    promptPlaceholder: "例如：沿用这个项目清爽高级的感觉，再做一组夏季饮料宣传图，适合社媒封面",
    promptHint: "一句话即可，V3 会沿用本项目参考。",
    assetTitle: "上传参考图",
    assetEmpty: "还没有参考图",
    assetSummaryEmpty: "可选，风格、构图、Logo、产品或参考画面都可以放这里",
    assetSummaryWithCount: (count) => `${count} 张参考图已加入`,
    brandNameLabel: "品牌或项目名",
    brandToneLabel: "希望的感觉",
    resultTitle: "本次生成",
    emptyResult: "生成图片会显示在这里，并同步到项目主页。",
    pendingResult: "图片正在准备，稍后会显示结果。",
    createLabel: "生成新图片",
    generateLabel: "继续生成",
    selectLabel: "设为延续方向",
    busyLabel: "生成图片中...",
    readyNotice: "当前是通用创意 Agent。",
    planningNotice: "V3 正在沿用项目风格生成图片。",
    generatedNotice: "一组图片已生成，可以挑选满意方向。",
    summaryIntro: "V3 会把你的需求整理成清晰的画面方向。",
    summaryFootnote: "重点看图片是否符合你想要的感觉。",
    summaryPill: "自动完成",
  };
}

function setV3Scenario(scenarioId, { fromRoute = false } = {}) {
  const requested = scenarioId || "general_creative";
  v3State.selectedScenario = requested;
  v3State.selectedPreset = v3State.presetByScenario[requested] || v3DefaultPresetForScenario(requested);
  renderV3ScenarioState();
  if (requested === "general_creative") {
    updateV3Notice(v3ScenarioWorkspaceCopy(requested).readyNotice, "info");
    return;
  }
  if (requested === "ecommerce") {
    updateV3Notice(v3ScenarioWorkspaceCopy(requested).readyNotice, "info");
    return;
  }
  if (requested === "photography") {
    updateV3Notice(v3ScenarioWorkspaceCopy(requested).readyNotice, "info");
    return;
  }
  const label = v3ScenarioLabel(requested);
  updateV3Notice(`${label} 还未开放；当前只展示入口，不会创建任务。`, fromRoute ? "warning" : "info");
}

function renderV3ScenarioState() {
  const selected = v3State.selectedScenario || "general_creative";
  const copy = v3ScenarioWorkspaceCopy(selected);
  const root = document.querySelector(".v3-workbench");
  if (root) root.dataset.v3ActiveScenario = selected;
  document.querySelectorAll("[data-v3-scenario]").forEach((button) => {
    const active = button.dataset.v3Scenario === selected;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  const canCreate = v3ScenarioCanCreate(selected);
  if (els.v3CreateJobBtn) els.v3CreateJobBtn.disabled = !canCreate || v3State.loading;
  if (els.v3GenerateBtn) {
    els.v3GenerateBtn.hidden = true;
    els.v3GenerateBtn.disabled = true;
  }
  if (els.v3SelectBtn) {
    els.v3SelectBtn.hidden = true;
    els.v3SelectBtn.disabled = true;
  }
  if (els.v3ResetBtn) {
    els.v3ResetBtn.hidden = true;
    els.v3ResetBtn.disabled = true;
  }
  if (els.v3PromptLabel) els.v3PromptLabel.textContent = copy.promptLabel;
  if (els.v3PromptInput) els.v3PromptInput.placeholder = copy.promptPlaceholder;
  if (els.v3PromptHint) els.v3PromptHint.textContent = copy.promptHint;
  if (els.v3AssetTitle) els.v3AssetTitle.textContent = copy.assetTitle;
  if (els.v3BrandNameLabel) els.v3BrandNameLabel.textContent = copy.brandNameLabel;
  if (els.v3BrandToneLabel) els.v3BrandToneLabel.textContent = copy.brandToneLabel;
  if (els.v3ResultTitle) els.v3ResultTitle.textContent = copy.resultTitle;
  if (!v3State.currentJob) {
    if (els.v3SummaryIntro) els.v3SummaryIntro.textContent = copy.summaryIntro;
    if (els.v3SummaryFootnote) els.v3SummaryFootnote.textContent = copy.summaryFootnote;
    if (els.v3SummaryPill) els.v3SummaryPill.textContent = copy.summaryPill;
    if (els.v3ProgressFill) els.v3ProgressFill.style.width = "12%";
  }
  if (els.v3EcommerceFields) els.v3EcommerceFields.hidden = selected !== "ecommerce";
  if (els.v3PhotographerProfileFields) els.v3PhotographerProfileFields.hidden = selected !== "photography";
  if (selected === "photography") loadV3PhotographerProfiles();
  if (els.v3EcommerceAdvanced && selected !== "ecommerce") els.v3EcommerceAdvanced.open = false;
  if (els.v3CommercePanel) els.v3CommercePanel.hidden = selected !== "ecommerce";
  syncV3SharedAdvancedFieldPlacement(selected);
  if (els.v3AdvancedReferenceControls) {
    els.v3AdvancedReferenceControls.hidden = selected !== "general_creative";
    if (selected !== "general_creative") els.v3AdvancedReferenceControls.open = false;
  }
  if (els.v3GenerationModeDetails) els.v3GenerationModeDetails.hidden = selected === "ecommerce";
  if (els.v3VariationModeRow) els.v3VariationModeRow.hidden = selected !== "general_creative";
  if (els.v3GeneralPresetRow) els.v3GeneralPresetRow.hidden = selected !== "general_creative";
  if (els.v3PhotographyPresetRow) els.v3PhotographyPresetRow.hidden = selected !== "photography";
  if (els.v3PhotographySceneRow) els.v3PhotographySceneRow.hidden = selected !== "photography";
  if (els.v3PhotographyReferenceFields) els.v3PhotographyReferenceFields.hidden = selected !== "photography";
  if (selected === "photography") {
    setV3PhotographyScene(v3State.selectedPhotographyScene);
  }
  if (els.v3CreateJobBtn && !v3State.loading) {
    els.v3CreateJobBtn.textContent = v3IsActiveEcommerceTerminalReceipt() ? "再次尝试" : copy.createLabel;
  }
  if (els.v3GenerateBtn) els.v3GenerateBtn.textContent = copy.generateLabel;
  if (els.v3SelectBtn) els.v3SelectBtn.textContent = copy.selectLabel;
  document.querySelectorAll("[data-v3-preset-scope]").forEach((button) => {
    button.hidden = button.dataset.v3PresetScope !== selected;
  });
  renderV3Assets();
  updateV3ReferencePriorityStatuses();
  renderV3ProjectDetail();
  if (!v3State.currentJob) {
    if (selected === "ecommerce") {
      renderV3EcommerceSummary(null);
    } else {
      renderV3GeneralSummary(null);
    }
  }
  // Reapply the restored canonical mode after scenario rendering.  Restoring
  // state alone is insufficient: the button projection otherwise keeps the
  // initial "auto" visual even while the payload uses another mode.
  setV3VariationMode(v3State.selectedVariationMode || "auto");
  if (els.v3CountInput && Number.isFinite(Number(v3State.generationCount))) {
    // setV3Preset() synchronizes the count control too; populate the DOM with the
    // project value first so stale HTML cannot overwrite a restored count.
    els.v3CountInput.value = String(v3State.generationCount);
  }
  setV3Preset(v3State.selectedPreset);
  syncV3GenerationCountControl();
}

async function loadV3PhotographerProfiles() {
  if (v3State.photographerProfilesLoaded) {
    renderV3PhotographerProfiles();
    return;
  }
  try {
    const payload = await request(`${v3ApiBase}/scenarios/photography/photographer-profiles`);
    v3State.photographerProfiles = Array.isArray(payload?.profiles) ? payload.profiles : [];
    v3State.photographerProfilesLoaded = true;
    v3State.photographerProfilesError = "";
  } catch (_error) {
    v3State.photographerProfiles = [];
    v3State.photographerProfilesLoaded = false;
    v3State.photographerProfilesError = "摄影师档案暂时无法读取";
  }
  renderV3PhotographerProfiles();
}

function renderV3PhotographerProfiles() {
  if (!els.v3PhotographerProfileInput) return;
  if (v3State.photographerProfilesError) {
    els.v3PhotographerProfileInput.innerHTML = '<option value="">档案暂时无法读取</option>';
    els.v3PhotographerProfileInput.disabled = true;
    if (els.v3ConfirmPhotographerProfileBtn) els.v3ConfirmPhotographerProfileBtn.hidden = true;
    if (els.v3PhotographerProfileHint) els.v3PhotographerProfileHint.textContent = "为避免误用通用摄影，当前不能创建摄影任务。请刷新后重试。";
    if (els.v3PhotographerProfileConfirmation) els.v3PhotographerProfileConfirmation.textContent = "档案目录未确认，未选择任何档案。";
    return;
  }
  const profiles = v3State.photographerProfiles.length
    ? v3State.photographerProfiles
    : [{ profile_id: "general_photography", display_name: "通用摄影", binding_mode: "general" }];
  const selectedId = profiles.some((profile) => profile.profile_id === v3State.selectedPhotographerProfileId)
    ? v3State.selectedPhotographerProfileId
    : "general_photography";
  v3State.selectedPhotographerProfileId = selectedId;
  els.v3PhotographerProfileInput.disabled = false;
  els.v3PhotographerProfileInput.innerHTML = profiles.map((profile) => (
    `<option value="${escapeHtml(profile.profile_id)}">${escapeHtml(profile.display_name || profile.profile_id)}${profile.profile_version ? ` · 版本 ${escapeHtml(profile.profile_version)}` : ""}</option>`
  )).join("");
  els.v3PhotographerProfileInput.value = selectedId;
  const current = profiles.find((profile) => profile.profile_id === selectedId) || profiles[0];
  const named = current?.binding_mode === "named";
  if (els.v3ConfirmPhotographerProfileBtn) {
    els.v3ConfirmPhotographerProfileBtn.hidden = !named;
    els.v3ConfirmPhotographerProfileBtn.disabled = !named;
  }
  if (els.v3PhotographerProfileHint) {
    els.v3PhotographerProfileHint.textContent = named
      ? `具名档案版本 ${current.profile_version || "待确认"}；需点击确认后才会创建任务，并会固定到本次任务。`
      : "通用摄影不会自动选择或模仿具名摄影师。";
  }
  if (els.v3PhotographerProfileConfirmation) {
    els.v3PhotographerProfileConfirmation.textContent = named && v3State.confirmedPhotographerProfileId === selectedId && v3State.confirmedPhotographerProfileVersion === (current.profile_version || "")
      ? `已手动确认：版本 ${current.profile_version || "待确认"} 将只固定到本次新任务。`
      : (named ? "尚未确认：请确认使用此档案，或改选通用摄影。" : "当前使用通用摄影。");
  }
}

function selectV3PhotographerProfile() {
  const profileId = els.v3PhotographerProfileInput?.value || "general_photography";
  v3State.selectedPhotographerProfileId = profileId;
  if (v3State.confirmedPhotographerProfileId !== profileId) {
    v3State.confirmedPhotographerProfileId = "";
    v3State.confirmedPhotographerProfileVersion = "";
  }
  renderV3PhotographerProfiles();
}

function confirmV3PhotographerProfile() {
  const profileId = v3State.selectedPhotographerProfileId;
  const profile = (v3State.photographerProfiles || []).find((item) => item.profile_id === profileId);
  if (!profile || profile.binding_mode !== "named") return;
  v3State.confirmedPhotographerProfileId = profileId;
  v3State.confirmedPhotographerProfileVersion = profile.profile_version || "";
  renderV3PhotographerProfiles();
}

function v3PhotographySceneLabel(sceneId = v3State.selectedPhotographyScene) {
  return {
    portrait: "人像摄影",
    landscape: "风景摄影",
    still_life: "静物摄影",
    animal: "动物摄影",
  }[sceneId] || "摄影";
}

function v3PhotographyReferenceRoleHint(role = v3State.selectedPhotographyReferenceRole) {
  return {
    face_reference: "人物参考会优先保留同一个人的长相；造型、场景和光线仍由本次需求决定。",
    nonhuman_identity_reference: "动物/宠物身份参考需要清晰、可识别的原图；不支持高保真参考时本次会停止，不会改成纯文字生成。",
    background_reference: "风景/场景参考用于延续地点、环境或氛围。",
    subject_reference: "静物/物品参考用于保持同一个物品的外观。",
  }[role] || "请先说明这张参考图用于什么。";
}

function renderV3PhotographyReferenceRole() {
  if (els.v3PhotographyReferenceRoleInput) {
    els.v3PhotographyReferenceRoleInput.value = v3State.selectedPhotographyReferenceRole;
  }
  if (els.v3PhotographyReferenceRoleHint) {
    els.v3PhotographyReferenceRoleHint.textContent = v3PhotographyReferenceRoleHint();
  }
}

function setV3PhotographyScene(sceneId, { resetReferenceRole = false } = {}) {
  const allowed = new Set(["portrait", "landscape", "still_life", "animal"]);
  v3State.selectedPhotographyScene = allowed.has(sceneId) ? sceneId : "portrait";
  const defaultRole = {
    portrait: "face_reference",
    landscape: "background_reference",
    still_life: "subject_reference",
    animal: "nonhuman_identity_reference",
  }[v3State.selectedPhotographyScene];
  if (resetReferenceRole || !v3State.selectedPhotographyReferenceRole) {
    v3State.selectedPhotographyReferenceRole = defaultRole;
  }
  document.querySelectorAll("[data-v3-photography-scene]").forEach((button) => {
    const active = button.dataset.v3PhotographyScene === v3State.selectedPhotographyScene;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  renderV3PhotographyReferenceRole();
}

function setV3Preset(presetId) {
  const scenarioId = v3State.selectedScenario || "general_creative";
  v3State.selectedPreset = presetId || v3DefaultPresetForScenario(scenarioId);
  if (v3State.selectedPreset) {
    v3State.presetByScenario[scenarioId] = v3State.selectedPreset;
  } else {
    delete v3State.presetByScenario[scenarioId];
  }
  document.querySelectorAll("[data-v3-preset]").forEach((button) => {
    const active = button.dataset.v3Preset === v3State.selectedPreset;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  syncV3GenerationCountControl();
}

function setV3VariationMode(mode) {
  v3State.selectedVariationMode = v3CanonicalVariationMode(mode);
  if (els.v3VariationModeSummary) {
    els.v3VariationModeSummary.hidden = v3State.selectedScenario !== "general_creative";
    els.v3VariationModeSummary.textContent = v3VariationModeLabel(v3State.selectedVariationMode);
  }
  document.querySelectorAll("[data-v3-variation-mode]").forEach((button) => {
    const active = button.dataset.v3VariationMode === v3State.selectedVariationMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

function v3CanonicalVariationMode(mode) {
  const value = String(mode || "").trim().toLowerCase();
  const canonical = v3VariationModeAliases[value] || value;
  return v3CanonicalVariationModes.includes(canonical) ? canonical : "auto";
}

function inferV3VariationMode(text, { requestedCount = null, hasReference = false, selectedSize = "" } = {}) {
  return alchemyGeneralVariationMode(text, {
    requestedCount: requestedCount ?? v3State.generationCount, hasReference, selectedSize,
  });
}

function v3VariationModeLabel(mode) {
  const labels = {
    auto: "智能选择",
    selection_candidates: "相似备选模式",
    delivery_suite: "套图扩展模式",
    creative_exploration: "创意探索模式",
    format_layout_adaptation: "尺寸/版式适配模式",
  };
  return labels[v3CanonicalVariationMode(mode)] || labels.auto;
}

function v3ProjectWithResponsePreferences(project, payload = null) {
  if (!project || typeof project !== "object") return project;
  const responseMetadata = payload?.metadata && typeof payload.metadata === "object" ? payload.metadata : {};
  const preferences = payload?.generation_preferences && typeof payload.generation_preferences === "object"
    ? payload.generation_preferences
    : responseMetadata.generation_preferences;
  return preferences && typeof preferences === "object" && !Array.isArray(preferences)
    ? { ...project, generation_preferences: preferences }
    : project;
}

function applyV3GenerationPreferences(project = v3State.currentProject) {
  const metadata = project?.metadata && typeof project.metadata === "object" ? project.metadata : {};
  const metadataPreferences = metadata.generation_preferences && typeof metadata.generation_preferences === "object"
    ? metadata.generation_preferences
    : {};
  const projectPreferences = project?.generation_preferences && typeof project.generation_preferences === "object"
    ? project.generation_preferences
    : {};
  const stored = {
    ...metadataPreferences,
    ...projectPreferences,
    general: {
      ...(metadataPreferences.general || {}),
      ...(projectPreferences.general || {}),
    },
    photography: {
      ...(metadataPreferences.photography || {}),
      ...(projectPreferences.photography || {}),
    },
  };
  const general = stored.general && typeof stored.general === "object" ? stored.general : {};
  const photography = stored.photography && typeof stored.photography === "object" ? stored.photography : {};
  const scenarioId = v3ScenarioForTemplate(project?.primary_template_id || project?.template_id || "general_template");
  v3State.selectedVariationMode = "auto";
  v3State.selectedSize = "";
  const legacyVariationMode = metadata.variation_mode || metadata.effective_variation_mode || "auto";
  const generalVariationMode = v3CanonicalVariationMode(
    general.general_variation_mode
      || stored.general_variation_mode
      || general.variation_mode
      || stored.variation_mode
      || legacyVariationMode,
  );
  if (scenarioId === "general_creative") {
    v3State.selectedVariationMode = generalVariationMode;
  }

  const presetCandidates = [
    photography.photography_selected_mode,
    stored.photography_selected_mode,
    photography.photography_preset,
    stored.photography_preset,
    photography.selected_mode_id,
    stored.selected_mode_id,
    photography.selected_preset_id,
    stored.selected_preset_id,
    metadata.selected_mode_id,
    metadata.selected_preset_id,
  ];
  const validPhotographyPresets = new Set(["single_hero", "reference_reshoot", "professional_set"]);
  const restoredPreset = presetCandidates.find((value) => validPhotographyPresets.has(String(value || "").trim()));
  if (scenarioId === "photography") {
    const preset = restoredPreset || "single_hero";
    v3State.selectedPreset = preset;
    v3State.presetByScenario.photography = preset;
    const allowedScenes = new Set(["portrait", "landscape", "still_life", "animal"]);
    const scene = String(
      photography.photography_scene
        || stored.photography_scene
        || photography.scene_domain
        || stored.scene_domain
        || metadata.scene_domain
        || "portrait",
    ).trim();
    v3State.selectedPhotographyScene = allowedScenes.has(scene) ? scene : "portrait";
    const roleCandidates = [
      photography.photography_reference_role,
      stored.photography_reference_role,
      photography.reference_role,
      stored.reference_role,
      metadata.photography_reference_role,
    ];
    const allowedRoles = new Set([
      "face_reference",
      "nonhuman_identity_reference",
      "background_reference",
      "subject_reference",
    ]);
    const role = roleCandidates.find((value) => allowedRoles.has(String(value || "").trim()));
    v3State.selectedPhotographyReferenceRole = role || {
      portrait: "face_reference",
      landscape: "background_reference",
      still_life: "subject_reference",
      animal: "nonhuman_identity_reference",
    }[v3State.selectedPhotographyScene];
  }

  const countCandidates = [
    stored.requested_count,
    stored.requested_image_count,
    general.requested_count,
    general.requested_image_count,
    photography.requested_count,
    photography.requested_image_count,
    metadata.requested_image_count,
  ];
  const restoredCount = countCandidates
    .map((value) => Number.parseInt(String(value ?? ""), 10))
    .find((value) => Number.isFinite(value) && value > 0);
  v3State.generationCount = restoredCount || (scenarioId === "photography"
    ? (v3State.selectedPreset === "professional_set" ? 3 : 1)
    : 2);
  const allowedSizes = new Set(["1024x1536", "1024x1024", "1536x1024"]);
  const restoredSize = [
    stored.requested_image_size,
    general.requested_image_size,
    photography.requested_image_size,
    metadata.requested_image_size,
  ].find((value) => allowedSizes.has(String(value || "").trim()));
  v3State.selectedSize = restoredSize ? String(restoredSize).trim() : "";
}

function v3GenerationPreferencesPayload(scenarioId, count, { hasReference = false, selectedSize = v3State.selectedSize } = {}) {
  if (scenarioId === "general_creative") {
    const variationMode = v3CanonicalVariationMode(v3State.selectedVariationMode || "auto");
    const inferredMode = inferV3VariationMode(els.v3PromptInput?.value || "", {
      requestedCount: count,
      hasReference,
      selectedSize,
    });
    return {
      variation_mode: variationMode,
      variation_mode_override: variationMode !== "auto" ? variationMode : null,
      inferred_variation_mode: inferredMode,
      effective_variation_mode: variationMode !== "auto" ? variationMode : inferredMode,
      variation_mode_source: variationMode === "auto" ? "auto" : "manual",
      requested_image_count: count,
      requested_image_size: selectedSize || null,
    };
  }
  if (scenarioId === "photography") {
    return {
      selected_mode_id: v3State.selectedPreset,
      selected_preset_id: v3State.selectedPreset,
      scene_domain: v3State.selectedPhotographyScene,
      reference_role: v3State.selectedPhotographyReferenceRole,
      requested_image_count: count,
      requested_image_size: selectedSize || null,
    };
  }
  return undefined;
}

async function loadV3Projects({ silent = false, force = false, loadMore = false } = {}) {
  const requestingMore = Boolean(loadMore && !force);
  if (requestingMore && !v3State.projectsLoadingMore && expandV3ProjectRenderWindow()) return;
  if (v3State.projectsLoading || v3State.projectsLoadingMore) {
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    if (requestingMore && !silent) showGlobalToast("项目仍在同步，请稍后再加载更多。", "warning");
    return;
  }
  if (requestingMore && (!v3State.projectsHasMore || !v3State.projectsNextCursor)) {
    if (!silent) showGlobalToast("没有更多项目可以加载了。", "warning");
    return;
  }
  if (!requestingMore && v3State.projectsLoaded && !force) {
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    return;
  }
  if (requestingMore) {
    v3State.projectsLoadingMore = true;
    renderV3Projects();
    renderV3History();
  } else {
    v3State.projectsLoading = true;
    v3State.templateCatalogStatus = "loading";
    v3State.templateCatalogError = "";
    v3State.projectsLoadError = "";
    if (force) {
      v3State.projectsNextCursor = null;
      v3State.projectsHasMore = false;
      v3State.projectsTotal = null;
      v3State.projectRenderLimit = v3ProjectHomePageSize;
    }
  }
  if (els.v3RefreshProjectsBtn) els.v3RefreshProjectsBtn.disabled = true;
  const localItems = readV3LocalProjects();
  try {
    const cursor = requestingMore ? `&cursor=${encodeURIComponent(v3State.projectsNextCursor)}` : "";
    const payload = await readWithTimeout(request, `${v3ApiBase}/projects?limit=${v3ProjectFetchLimit}&view=summary${cursor}`, { retry: true });
    const apiItems = Array.isArray(payload.projects) ? payload.projects : [];
    const pageItems = mergeV3HomeProjectPage(apiItems, localItems);
    if (!requestingMore) {
      v3State.templates = Array.isArray(payload.templates) ? payload.templates : [];
      v3State.templateCatalogStatus = v3State.templates.length ? "ready" : "empty";
      v3State.projects = pageItems;
    } else {
      v3State.projects = appendV3ProjectItems(v3State.projects, pageItems);
      v3State.projectRenderLimit = Math.max(v3State.projectRenderLimit, v3State.projects.length);
    }
    const previewProjectIds = (requestingMore ? apiItems : v3State.projects.slice(0, v3ProjectHomePageSize))
      .map((project) => String(project?.project_id || "").trim())
      .filter(Boolean);
    v3State.projectsNextCursor = payload.next_cursor || null;
    v3State.projectsHasMore = Boolean(payload.has_more && v3State.projectsNextCursor);
    const serverTotal = Number(payload.total);
    v3State.projectsTotal = Number.isFinite(serverTotal) && serverTotal >= 0
      ? Math.floor(serverTotal)
      : v3State.projects.length;
    v3State.projectsLoadError = "";
    v3State.projectsLoaded = true;
    writeV3LocalProjects(v3State.projects, { keepOtherPages: true });
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    renderV3HeroHistory();
    void loadV3HomePreviews(previewProjectIds, { force });
  } catch (error) {
    if (!requestingMore && error.name !== "TimeoutError") {
      v3State.templates = [];
      v3State.templateCatalogStatus = "failed";
      v3State.templateCatalogError = "项目类型暂时无法读取";
      v3State.projects = [];
      v3State.projectsNextCursor = null;
      v3State.projectsHasMore = false;
      v3State.projectsTotal = null;
      v3State.projectsLoadError = friendlyError(error);
      v3State.projectsLoaded = true;
      clearV3LocalCaches();
    } else {
      v3State.projectsLoadError = friendlyError(error);
    }
    renderV3HomeTemplateChooser();
    renderV3Projects();
    renderV3History();
    if (!silent) showGlobalToast(`V3 项目加载失败：${friendlyError(error)}`, "warning");
  } finally {
    v3State.projectsLoading = false;
    v3State.projectsLoadingMore = false;
    if (els.v3RefreshProjectsBtn) els.v3RefreshProjectsBtn.disabled = false;
    renderV3Projects();
    renderV3History();
    renderV3HeroHistory();
  }
}

const v3HomePreviewsPending = new Set();
let v3HomeCountReads = Promise.resolve();

function queueV3HomeProjectCounts(projectIds, token) {
  scheduleIdleTask(() => {
    v3HomeCountReads = v3HomeCountReads.then(async () => {
      for (let start = 0; start < projectIds.length; start += 2) {
        if (token !== getVeyraToken() || activePanelName() !== "v3") return;
        const batch = projectIds.slice(start, start + 2);
        const projects = v3State.projects.filter((project) => batch.includes(project.project_id)
          && !v3HomePreviewsPending.has(project.project_id)
          && !(v3ProjectVisibleOutputCountKnown(project) && v3ProjectHistoryOutputCountKnown(project)
            && v3ProjectReviewOutputCountKnown(project)));
        if (!projects.length) continue;
        const ids = projects.map((project) => project.project_id);
        const path = `${v3ApiBase}/project-outputs?limit=${ids.length}&compact=true&surface=home_preview&project_ids=${encodeURIComponent(ids.join(","))}`;
        const payload = await withRequestDeadline((signal) => request(path, { signal, priority: "low" })).catch(() => null);
        if (!payload || token !== getVeyraToken()) continue;
        const unchanged = new Set(v3State.projects.filter((project) => projects.includes(project)).map((project) => project.project_id));
        const scopedCounts = (counts) => Object.fromEntries(Object.entries(counts || {}).filter(([id]) => unchanged.has(id)));
        syncV3HomeProjectCounts(scopedCounts(payload.project_output_counts));
        syncV3HomeProjectHistoryCounts(scopedCounts(payload.project_history_counts));
        syncV3HomeProjectReviewCounts(scopedCounts(payload.project_review_counts));

        const groups = new Map(v3ProjectImageGroups().map((group) => [group.projectId, group]));
        for (const card of els.v3HistoryList?.querySelectorAll("article[data-v3-history-project-group]") || []) {
          const id = card.dataset.v3HistoryProjectGroup;
          const label = card.querySelector("[data-v3-home-image-count]");
          if (label && unchanged.has(id) && groups.has(id)) label.textContent = v3ProjectImageCountLabel(groups.get(id));
        }
        for (const card of els.v3ProjectList?.querySelectorAll("article[data-v3-project-id]") || []) {
          const id = card.dataset.v3ProjectId;
          const label = card.querySelector("[data-v3-home-image-count]");
          const project = groups.get(id)?.project;
          if (label && project && unchanged.has(id)) {
            label.textContent = `${v3ProjectImageCountText(project)} · ${Number(project.job_count || 0)} 次生成 · ${Number(project.selected_asset_count || 0)} 个已选`;
          }
        }
      }
    }).catch(() => {});
  });
}

async function loadV3HomePreviews(projectIds, { force = false } = {}) {
  const projectsById = new Map(v3State.projects.map((project) => [project.project_id, project]));
  const freshSince = Date.now() - v3HomePreviewCacheMaxAgeMs;
  const requested = [...new Set(projectIds)].filter((id) => projectsById.has(id));
  const ids = requested.filter((id) => {
    const project = projectsById.get(id);
    return project && !v3HomePreviewsPending.has(id) && (
      force || project.home_preview_stale === true
      || !(project.home_preview_checked_at >= freshSince)
      || !v3ProjectHomeThumbnailUrls(project).length
    );
  });
  const token = getVeyraToken();
  if (!ids.length) {
    const ready = requested.filter((id) => !v3HomePreviewsPending.has(id));
    if (ready.length) queueV3HomeProjectCounts(ready, token);
    return;
  }
  const ownsRead = () => token === getVeyraToken();
  ids.forEach((id) => v3HomePreviewsPending.add(id));
  const readBatch = async (batch) => {
    try {
      await loadV3ProjectOutputs({
        silent: true,
        force: true,
        limit: batch.length,
        surface: "home_preview",
        projectIds: batch,
        appendHomePreview: true,
        shouldContinue: ownsRead,
        throwOnError: true,
        preserveOnError: true,
      });
    } catch (error) {
      if (!ownsRead()) return;
      if (batch.length > 1 && v3TransientReadError(error)) {
        for (const id of batch) {
          if (ownsRead()) await readBatch([id]);
        }
      } else {
        markV3HomePreviewStale(batch);
      }
    }
  };
  let next = 0;
  const readNext = async () => {
    while (ownsRead() && next < ids.length) {
      const start = next;
      next += 2;
      await readBatch(ids.slice(start, next));
    }
  };
  try {
    await Promise.all([readNext(), readNext()]);
  } finally {
    ids.forEach((id) => v3HomePreviewsPending.delete(id));
  }
  if (ownsRead()) queueV3HomeProjectCounts(requested, token);
}

async function loadV3History(options = {}) {
  return loadV3ProjectOutputs(options);
}

async function loadV3ProjectOutputs({
  silent = false,
  force = false,
  limit = 24,
  projectId = "",
  surface = "",
  projectIds = null,
  appendHomePreview = false,
  detailEpoch = null,
  shouldContinue = null,
  sessionReceipt = null,
  throwOnError = false,
  preserveOnError = false,
} = {}) {
  const requestOwner = sessionReceipt || null;
  const normalizedSurface = String(surface || "").trim().toLowerCase();
  const homePreview = normalizedSurface === "home_preview";
  const scopedProjectId = homePreview ? "" : projectId || v3State.currentProject?.project_id || "";
  const minimumLimit = normalizedSurface === "home_preview" ? 1 : 12;
  const boundedLimit = Math.max(minimumLimit, Math.min(Number(limit || 24), scopedProjectId ? 160 : 80));
  const requestedHomeProjectIds = normalizedSurface === "home_preview" && Array.isArray(projectIds)
    ? [...new Set(projectIds.map((project) => String(project || "").trim()).filter(Boolean))]
    : null;
  if (requestedHomeProjectIds && !requestedHomeProjectIds.length) return [];
  // A global home preview and a project-scoped full history may overlap. Only
  // coalesce requests with the same semantic scope/surface/limit; otherwise a
  // home preview can swallow the full history request opened by the user.
  const requestKey = [
    String(scopedProjectId || ""),
    normalizedSurface || "full",
    String(boundedLimit),
    requestedHomeProjectIds ? requestedHomeProjectIds.join(",") : "global",
    appendHomePreview ? "append" : "replace",
  ].join("\u0001");
  if (!v3ProjectDetailRequestIsCurrent(scopedProjectId, detailEpoch, shouldContinue)) return [];
  if (
    v3State.imageHistoryLoading
    && v3State.projectOutputsRequest
    && v3State.projectOutputsRequestOwner === requestOwner
    && v3State.projectOutputsRequestKey === requestKey
  ) {
    if (throwOnError) await v3State.projectOutputsRequest;
    else await v3State.projectOutputsRequest.catch(() => {});
    return [];
  }
  const completeImageHistoryLoaded = v3State.imageHistoryLoaded
    && v3State.imageHistorySurface !== "home_preview";
  if (completeImageHistoryLoaded && !force) {
    if (!v3ProjectDetailRequestIsCurrent(scopedProjectId, detailEpoch, shouldContinue)) return [];
    if (scopedProjectId && Array.isArray(v3State.imageHistory)) {
      syncV3ProjectOutputsFromList(v3State.imageHistory, v3State.currentProject.project_id);
    }
    if (!v3ProjectDetailRequestIsCurrent(scopedProjectId, detailEpoch, shouldContinue)) return [];
    renderV3History();
    renderV3HeroHistory();
    renderV3ProjectOutputBoard();
    renderV3ProjectSnapshot();
    renderV3StepCards();
    renderV3ProjectNextActions();
    return Array.isArray(v3State.imageHistory) ? v3State.imageHistory : [];
  }
  const galleryEpoch = v3State.projectDetailEpoch;
  const galleryToken = scopedProjectId ? getVeyraToken() : null;
  const galleryJobId = v3State.currentJob?.job_id;
  const galleryGeneration = v3State.followingGeneration;
  const modal = requestOwner?.kind === "project_history_modal";
  const galleryReads = v3State.projectGalleryReads ||= new Map();
  const galleryKey = `${modal ? "modal" : "project"}:${scopedProjectId}`;
  const galleryReceipt = {};
  if (scopedProjectId) galleryReads.set(galleryKey, galleryReceipt);
  const isLatestGalleryRead = () => galleryReads.get(galleryKey) === galleryReceipt
    && getVeyraToken() === galleryToken;
  const ownsGallery = () => isLatestGalleryRead()
    && (modal ? v3HistoryModalRequestIsCurrent(requestOwner, scopedProjectId) : (
      v3State.currentProject?.project_id === scopedProjectId
      && v3State.projectDetailEpoch === galleryEpoch
      && (!galleryJobId || v3State.currentJob?.job_id === galleryJobId)
      && (!v3State.followingGeneration || v3State.followingGeneration === galleryGeneration)
    ));
  const finishGalleryRead = () => {
    if (galleryReads.get(galleryKey) === galleryReceipt) galleryReads.delete(galleryKey);
  };
  const cacheBust = force ? `&t=${Date.now()}` : "";
  const scoped = scopedProjectId ? `&project_id=${encodeURIComponent(scopedProjectId)}` : "";
  const surfaceQuery = normalizedSurface ? `&surface=${encodeURIComponent(normalizedSurface)}` : "";
  const projectIdsQuery = requestedHomeProjectIds
    ? `&project_ids=${encodeURIComponent(requestedHomeProjectIds.join(","))}`
    : "";
  const coverQuery = homePreview ? "&cover_only=true" : "";
  const outputRequestPath = `${v3ApiBase}/project-outputs?limit=${boundedLimit}&compact=true${scoped}${surfaceQuery}${projectIdsQuery}${coverQuery}${cacheBust}`;
  const applyPayload = (payload) => {
    const items = Array.isArray(payload.items) ? payload.items : [];
    const reviewItems = Array.isArray(payload.review_items) ? payload.review_items : [];
    const historyItems = Array.isArray(payload.history_items) ? payload.history_items : [];
    const displayItems = [...items, ...historyItems];
    if (!scopedProjectId) {
      const appendPreviewItems = normalizedSurface === "home_preview"
        && appendHomePreview
        && v3State.imageHistorySurface === "home_preview";
      const previousItems = appendPreviewItems && requestedHomeProjectIds
        ? (v3State.imageHistory || []).filter((item) => !requestedHomeProjectIds.includes(item?.project_id || item?.metadata?.project_id))
        : v3State.imageHistory;
      v3State.imageHistory = appendPreviewItems
        ? mergeV3HomePreviewItems(previousItems, displayItems)
        : displayItems;
      if (!homePreview) v3State.projectReviewOutputs = reviewItems;
      v3State.imageHistorySurface = normalizedSurface || "full";
      v3State.imageHistoryLoaded = normalizedSurface !== "home_preview";
      if (normalizedSurface === "home_preview") {
        syncV3HomeProjectProjection({
          projectIds: requestedHomeProjectIds,
          formalCounts: payload.project_output_counts,
          historyCounts: payload.project_history_counts,
          reviewCounts: payload.project_review_counts,
          displayItems,
          reviewPreviewItems: payload.project_review_preview_items,
        });
        renderV3Projects();
      }
    }
    v3State.imageHistoryError = "";
    if (scopedProjectId) {
      syncV3ProjectOutputsFromList(items, scopedProjectId, reviewItems, historyItems);
    }
    renderV3History();
    renderV3HeroHistory();
    renderV3ProjectOutputBoard();
    renderV3ProjectSnapshot();
    renderV3StepCards();
    renderV3ProjectNextActions();
    return items;
  };
  v3State.imageHistoryLoading = true;
  if (els.v3RefreshHistoryBtn) els.v3RefreshHistoryBtn.disabled = true;
  let requestPromise = null;
  let background = false;
  try {
    requestPromise = normalizedSurface === "home_preview"
      ? v3RequestWithTimeout(
        outputRequestPath,
        v3HomePreviewRequestTimeoutMs,
        v3ProjectDetailSignal(scopedProjectId, detailEpoch),
      )
      : readWithTimeout(request, outputRequestPath, { retry: true, signal: v3ProjectDetailSignal(scopedProjectId, detailEpoch) });
    v3State.projectOutputsRequest = requestPromise;
    v3State.projectOutputsRequestOwner = requestOwner;
    v3State.projectOutputsRequestKey = requestKey;
    const payload = await requestPromise;
    if (!v3ProjectDetailRequestIsCurrent(scopedProjectId, detailEpoch, shouldContinue)) return [];
    if (!v3HistoryModalRequestIsCurrent(requestOwner, scopedProjectId)) return [];
    if (scopedProjectId && !isLatestGalleryRead()) return [];
    return applyPayload(payload);
  } catch (error) {
    if (!v3ProjectDetailRequestIsCurrent(scopedProjectId, detailEpoch, shouldContinue)) return [];
    if (!v3HistoryModalRequestIsCurrent(requestOwner, scopedProjectId)) return [];
    if (scopedProjectId && !isLatestGalleryRead()) return [];
    if (scopedProjectId && v3TransientReadError(error) && ownsGallery()) {
      background = true;
      const signal = modal ? null : v3ProjectDetailSignal(scopedProjectId, galleryEpoch);
      void retryV3Read(() => readWithTimeout(request, outputRequestPath, { signal }), ownsGallery, { delayFirst: true })
        .then((payload) => {
          if (!payload || !ownsGallery()) return;
          applyPayload(payload);
          if (modal) renderV3ProjectHistoryResults(scopedProjectId);
          else renderV3ResultBoard(v3State.currentJob);
        })
        .catch((retryError) => { if (ownsGallery()) v3State.imageHistoryError = friendlyError(retryError); })
        .finally(finishGalleryRead);
      return [];
    }
    if (!preserveOnError) {
      v3State.imageHistoryLoaded = false;
      if (!scopedProjectId && !homePreview) v3State.imageHistorySurface = "none";
      if (!scopedProjectId && normalizedSurface === "home_preview") {
        markV3HomePreviewStale(requestedHomeProjectIds);
      }
      v3State.imageHistoryError = friendlyError(error);
      if (!homePreview && error.name !== "TimeoutError") {
        v3State.projectOutputs = [];
        v3State.projectOutputsSurface = "none";
        v3State.projectOutputItems = [];
        v3State.projectReviewOutputs = [];
      }
      renderV3History();
      renderV3HeroHistory();
      renderV3ProjectOutputBoard();
      renderV3ProjectSnapshot();
    }
    if (!silent) showGlobalToast(`V3 最近项目加载失败：${friendlyError(error)}`, "warning");
    if (throwOnError) throw error;
    return [];
  } finally {
    if (!background) finishGalleryRead();
    if (
      v3State.projectOutputsRequest === requestPromise
      && v3State.projectOutputsRequestOwner === requestOwner
      && v3State.projectOutputsRequestKey === requestKey
    ) {
      v3State.imageHistoryLoading = false;
      v3State.projectOutputsRequest = null;
      v3State.projectOutputsRequestOwner = null;
      v3State.projectOutputsRequestKey = "";
      if (els.v3RefreshHistoryBtn) els.v3RefreshHistoryBtn.disabled = false;
    }
  }
}

function v3CacheOwnerId(account = veyraState.account) {
  const user = veyraAccountUser(account);
  const value = Number(user?.user_id ?? user?.id);
  return Number.isInteger(value) && value > 0 ? String(value) : "";
}

function v3CacheStorageKey(baseKey) {
  const ownerId = v3CacheOwnerId();
  if (ownerId) return `${baseKey}:account:${ownerId}`;
  if (getVeyraToken()) return "";
  return baseKey;
}

function clearV3LocalCaches() {
  try {
    const keys = [];
    for (let index = 0; index < localStorage.length; index += 1) {
      const key = localStorage.key(index);
      if (!key) continue;
      if (
        key === v3ProjectStorageKey
        || key === v3HistoryStorageKey
        || key.startsWith(`${v3ProjectStorageKey}:account:`)
        || key.startsWith(`${v3HistoryStorageKey}:account:`)
      ) {
        keys.push(key);
      }
    }
    keys.forEach((key) => localStorage.removeItem(key));
  } catch {
    // V3 still treats the server response as authoritative when storage is unavailable.
  }
}

function readV3LocalProjects() {
  try {
    const projectKey = v3CacheStorageKey(v3ProjectStorageKey);
    const historyKey = v3CacheStorageKey(v3HistoryStorageKey);
    if (!projectKey && !historyKey) return [];
    const raw = localStorage.getItem(projectKey) || localStorage.getItem(historyKey);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((item) => item && item.project_id) : [];
  } catch {
    return [];
  }
}

function writeV3LocalProjects(items, { keepOtherPages = false } = {}) {
  try {
    const key = v3CacheStorageKey(v3ProjectStorageKey);
    if (!key) return;
    const cached = keepOtherPages ? appendV3ProjectItems(items, readV3LocalProjects()) : items;
    localStorage.setItem(key, JSON.stringify(cached.slice(0, v3ProjectCacheLimit)));
  } catch {
    // Local project cache is only for quick reopening; V3 must still work without it.
  }
}

function syncV3ProjectResponseMetadata(payload) {
  if (!v3State.currentProject || !payload?.metadata || typeof payload.metadata !== "object") return;
  const metadata = payload.metadata;
  const hasEcommerceView = metadata.ecommerce_project_view && typeof metadata.ecommerce_project_view === "object";
  const hasCurrentOperation = Object.prototype.hasOwnProperty.call(metadata, "current_operation");
  if (!hasEcommerceView && !hasCurrentOperation) return;
  const nextMetadata = { ...(v3State.currentProject.metadata || {}) };
  if (hasEcommerceView) {
    nextMetadata.ecommerce_project_view = metadata.ecommerce_project_view;
  }
  if (hasCurrentOperation && metadata.current_operation && typeof metadata.current_operation === "object") {
    nextMetadata.current_operation = metadata.current_operation;
  } else if (hasCurrentOperation || hasEcommerceView) {
    delete nextMetadata.current_operation;
  }
  v3State.currentProject = {
    ...v3State.currentProject,
    metadata: nextMetadata,
  };
}

function syncV3ProjectOutputsFromPayload(payload) {
  const items = payload?.metadata?.project_outputs;
  const summaryView = payload?.metadata?.project_detail_view === "summary";
  if (summaryView) {
    if (!["preview", "full"].includes(v3State.projectOutputsSurface)) {
      v3State.projectOutputsSurface = "summary";
    }
  } else if (Array.isArray(items)) {
    v3State.projectOutputs = items;
    v3State.projectOutputsSurface = "full";
  }
  const reviewItems = payload?.metadata?.review_items;
  if (Array.isArray(reviewItems) && !summaryView) v3State.projectReviewOutputs = reviewItems;
  syncV3ProjectResponseMetadata(payload);
}

function syncV3ProjectOutputsFromList(
  items,
  projectId = v3State.currentProject?.project_id,
  reviewItems = null,
  historyItems = null,
  surface = "full",
) {
  if (!projectId || !Array.isArray(items)) return;
  const normalizedSurface = String(surface || "full").trim().toLowerCase();
  if (normalizedSurface === "delivery_preview" && v3State.projectOutputsSurface === "full") return;
  const displayItems = [
    ...items,
    ...(Array.isArray(historyItems) ? historyItems : []),
  ];
  v3State.projectOutputs = displayItems.filter(
    (item) => String(item?.project_id || item?.metadata?.project_id || "") === String(projectId),
  );
  if (Array.isArray(reviewItems)) {
    v3State.projectReviewOutputs = reviewItems.filter(
      (item) => String(item?.project_id || item?.metadata?.project_id || "") === String(projectId),
    );
  }
  v3State.projectOutputsSurface = normalizedSurface === "delivery_preview" ? "preview" : "full";
}

function syncV3HomeProjectCovers(items) {
  if (!Array.isArray(items) || !Array.isArray(v3State.projects)) return;
  const covers = new Map();
  items.forEach((item) => {
    const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
    const thumbnail = item?.thumbnail_url || item?.metadata?.thumbnail_url
      || item?.preview_url || item?.metadata?.preview_url || "";
    if (!projectId || !thumbnail || covers.has(projectId)) return;
    covers.set(projectId, thumbnail);
  });
  if (!covers.size) return;
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    const thumbnail = covers.get(projectId);
    if (!thumbnail) return project;
    return { ...project, latest_thumbnail_urls: [thumbnail] };
  });
  writeV3LocalProjects(v3State.projects);
}

function syncV3HomeProjectCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(v3State.projects)) return;
  let changed = false;
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || !Object.prototype.hasOwnProperty.call(counts, projectId)) return project;
    const value = Number(counts[projectId]);
    if (!Number.isFinite(value) || value < 0) return project;
    changed = true;
    return {
      ...project,
      visible_output_count: Math.floor(value),
      visible_output_count_known: true,
    };
  });
  if (changed) writeV3LocalProjects(v3State.projects);
}

function syncV3HomeProjectHistoryCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(v3State.projects)) return;
  let changed = false;
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || !Object.prototype.hasOwnProperty.call(counts, projectId)) return project;
    const value = Number(counts[projectId]);
    if (!Number.isFinite(value) || value < 0) return project;
    changed = true;
    return {
      ...project,
      history_output_count: Math.floor(value),
      history_output_count_known: true,
    };
  });
  if (changed) writeV3LocalProjects(v3State.projects);
}

function syncV3HomeProjectReviewCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(v3State.projects)) return;
  let changed = false;
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || !Object.prototype.hasOwnProperty.call(counts, projectId)) return project;
    const value = Number(counts[projectId]);
    if (!Number.isFinite(value) || value < 0) return project;
    changed = true;
    return {
      ...project,
      review_output_count: Math.floor(value),
      review_output_count_known: true,
      // The response evaluated this project.  Do not retain a review cover
      // from an older home response when the current projection has no safe
      // review pixel (the cover sync below may add the new one back).
      latest_review_thumbnail_urls: [],
    };
  });
  if (changed) writeV3LocalProjects(v3State.projects);
}

function syncV3HomeProjectReviewCovers(items) {
  if (!Array.isArray(items) || !Array.isArray(v3State.projects)) return;
  const covers = new Map();
  items.forEach((item) => {
    const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
    const thumbnail = item?.thumbnail_url || item?.metadata?.thumbnail_url
      || item?.preview_url || item?.metadata?.preview_url || "";
    if (!projectId || !thumbnail || covers.has(projectId)) return;
    covers.set(projectId, thumbnail);
  });
  if (!covers.size) return;
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    const thumbnail = covers.get(projectId);
    if (!thumbnail) return project;
    return { ...project, latest_review_thumbnail_urls: [thumbnail] };
  });
  writeV3LocalProjects(v3State.projects);
}

function syncV3HomeProjectProjection({
  projectIds = null,
  formalCounts = null,
  historyCounts = null,
  reviewCounts = null,
  displayItems = [],
  reviewPreviewItems = [],
} = {}) {
  if (!Array.isArray(v3State.projects)) return;
  const displayCovers = new Map();
  const reviewCovers = new Map();
  const collectCovers = (items, target) => {
    (Array.isArray(items) ? items : []).forEach((item) => {
      const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
      const thumbnail = item?.thumbnail_url || item?.metadata?.thumbnail_url
        || item?.preview_url || item?.metadata?.preview_url || "";
      if (projectId && thumbnail && !target.has(projectId)) {
        target.set(projectId, {
          thumbnail_url: thumbnail,
          created_at: item.created_at || item.updated_at || item.metadata?.created_at || "",
          route: generatedImageRoute(item),
          home_cover: item.home_cover,
        });
      }
    });
  };
  collectCovers(displayItems, displayCovers);
  collectCovers(reviewPreviewItems, reviewCovers);
  const targetIds = new Set(
    Array.isArray(projectIds)
      ? projectIds.map((value) => String(value || "").trim()).filter(Boolean)
      : [
          ...Object.keys(formalCounts || {}),
          ...Object.keys(historyCounts || {}),
          ...Object.keys(reviewCounts || {}),
          ...displayCovers.keys(),
          ...reviewCovers.keys(),
        ],
  );
  if (!targetIds.size) return;
  const checkedAt = Date.now();
  const readCount = (map, projectId) => {
    if (!map || typeof map !== "object" || !Object.prototype.hasOwnProperty.call(map, projectId)) {
      return { known: false, value: 0 };
    }
    const value = Number(map[projectId]);
    return Number.isFinite(value) && value >= 0
      ? { known: true, value: Math.floor(value) }
      : { known: false, value: 0 };
  };
  v3State.projects = v3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || !targetIds.has(projectId)) return project;
    const formal = readCount(formalCounts, projectId);
    const history = readCount(historyCounts, projectId);
    const review = readCount(reviewCounts, projectId);
    const displayCover = displayCovers.get(projectId);
    const reviewCover = reviewCovers.get(projectId);
    return {
      ...project,
      visible_output_count: formal.value,
      visible_output_count_known: formal.known,
      history_output_count: history.value,
      history_output_count_known: history.known,
      review_output_count: review.value,
      review_output_count_known: review.known,
      latest_thumbnail_urls: displayCover ? [displayCover.thumbnail_url] : [],
      latest_review_thumbnail_urls: reviewCover ? [reviewCover.thumbnail_url] : [],
      home_preview_cover: displayCover || reviewCover || null,
      home_cover: (displayCover || reviewCover)?.home_cover || null,
      home_preview_checked_at: checkedAt,
      home_preview_stale: false,
    };
  });
  writeV3LocalProjects(v3State.projects, { keepOtherPages: true });
}

function markV3HomePreviewStale(projectIds = null) {
  if (!Array.isArray(v3State.projects)) return;
  const targetIds = new Set(
    Array.isArray(projectIds)
      ? projectIds.map((value) => String(value || "").trim()).filter(Boolean)
      : v3State.projects.map((project) => String(project?.project_id || "").trim()).filter(Boolean),
  );
  if (!targetIds.size) return;
  v3State.projects = v3State.projects.map((project) => (
    targetIds.has(String(project?.project_id || "").trim())
      ? { ...project, home_preview_stale: true }
      : project
  ));
  writeV3LocalProjects(v3State.projects, { keepOtherPages: true });
}

function mergeV3HomePreviewItems(existingItems, incomingItems) {
  const byProject = new Map();
  [...(Array.isArray(existingItems) ? existingItems : []), ...(Array.isArray(incomingItems) ? incomingItems : [])]
    .forEach((item) => {
      const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
      const identity = projectId || String(item?.output_id || item?.id || "").trim();
      if (!identity) return;
      byProject.set(identity, item);
    });
  return Array.from(byProject.values()).sort((a, b) => v3OutputItemTime(b) - v3OutputItemTime(a));
}

function mergeV3ProjectItems(primaryItems, fallbackItems) {
  const byId = new Map();
  [...fallbackItems, ...primaryItems].forEach((item) => {
    if (!item?.project_id) return;
    const existing = byId.get(item.project_id) || {};
    const merged = { ...existing, ...item };
    const cachedThumbnails = Array.isArray(existing.latest_thumbnail_urls)
      ? existing.latest_thumbnail_urls.filter(Boolean)
      : [];
    const incomingThumbnails = Array.isArray(item.latest_thumbnail_urls)
      ? item.latest_thumbnail_urls.filter(Boolean)
      : [];
    if (!incomingThumbnails.length && cachedThumbnails.length) {
      merged.latest_thumbnail_urls = cachedThumbnails;
    }
    if (existing.visible_output_count_known === true && item.visible_output_count_known !== true) {
      merged.visible_output_count = existing.visible_output_count;
      merged.visible_output_count_known = true;
    }
    if (existing.history_output_count_known === true && item.history_output_count_known !== true) {
      merged.history_output_count = existing.history_output_count;
      merged.history_output_count_known = true;
    }
    if (existing.review_output_count_known === true && item.review_output_count_known !== true) {
      merged.review_output_count = existing.review_output_count;
      merged.review_output_count_known = true;
    }
    const cachedReviewThumbnails = Array.isArray(existing.latest_review_thumbnail_urls)
      ? existing.latest_review_thumbnail_urls.filter(Boolean)
      : [];
    const incomingReviewThumbnails = Array.isArray(item.latest_review_thumbnail_urls)
      ? item.latest_review_thumbnail_urls.filter(Boolean)
      : [];
    if (!incomingReviewThumbnails.length && cachedReviewThumbnails.length) {
      merged.latest_review_thumbnail_urls = cachedReviewThumbnails;
    }
    byId.set(item.project_id, merged);
  });
  return Array.from(byId.values()).sort((a, b) => v3ProjectTime(b) - v3ProjectTime(a));
}

function mergeV3HomeProjectPage(projects, cachedProjects) {
  const versions = new Map(projects.map((project) => [project?.project_id, project?.updated_at]));
  const matches = cachedProjects.filter((project) => (
    project.updated_at && versions.get(project.project_id) === project.updated_at
  ));
  return mergeV3ProjectItems(projects, matches);
}

function appendV3ProjectItems(existingItems, incomingItems) {
  const seen = new Set();
  const result = [];
  [...(Array.isArray(existingItems) ? existingItems : []), ...(Array.isArray(incomingItems) ? incomingItems : [])]
    .forEach((item) => {
      const projectId = String(item?.project_id || "").trim();
      if (!projectId || seen.has(projectId)) return;
      seen.add(projectId);
      result.push(item);
    });
  return result;
}

function expandV3ProjectRenderWindow() {
  const currentLimit = Math.max(1, Number(v3State.projectRenderLimit) || v3ProjectHomePageSize);
  const loadedProjectCount = Array.isArray(v3State.projects) ? v3State.projects.length : 0;
  const groups = v3ProjectImageGroups();
  const loadedHistoryCount = groups.length;
  const availableCount = Math.max(loadedProjectCount, loadedHistoryCount);
  if (availableCount <= currentLimit) return false;
  v3State.projectRenderLimit = Math.min(availableCount, currentLimit + v3ProjectHomePageSize);
  renderV3Projects();
  renderV3History();
  renderV3HeroHistory();
  void loadV3HomePreviews(groups.slice(currentLimit, v3State.projectRenderLimit).map((group) => group.projectId));
  return true;
}

function v3ProjectTime(item) {
  return Date.parse(item?.updated_at || item?.created_at || "") || 0;
}

function saveV3ProjectSnapshot(project) {
  const summary = v3ProjectSummaryFromProject(project || v3State.currentProject);
  if (!summary) return;
  v3State.projects = mergeV3ProjectItems([summary], v3State.projects);
  v3State.projectsLoaded = true;
  writeV3LocalProjects(v3State.projects);
  renderV3Projects();
}

function v3ProjectSummaryFromProject(project) {
  if (!project?.project_id) return null;
  if (project.memory_summary?.project_id) {
    return {
      ...project.memory_summary,
      // Keep the list projection limited to the one safe routing fact.  Old
      // cached summaries may not have it, so normalize them fail-closed here.
      metadata: { v3_workspace: v3ProjectWorkspace(project) },
    };
  }
  const templateId = v3ProjectTemplateId(project);
  const referenceGroups = v3ProjectReferenceGroups(project);
  const selectedRefs = v3SelectedOutputRefs(project);
  const continuationThumbs = referenceGroups.continuation_outputs
    .map((ref) => ref.preview_url || ref.thumbnail_url || ref.download_url)
    .filter(Boolean)
    .slice(0, 3);
  return {
    project_id: project.project_id,
    title: v3ProjectDisplayTitle(project),
    goal: v3ProjectDisplayGoal(project),
    primary_template_id: templateId || null,
    scenario_id: templateId ? v3ScenarioForTemplate(templateId) : null,
    active_template_label: v3ProjectTemplateLabel(project),
    latest_thumbnail_urls: continuationThumbs.length
      ? continuationThumbs
      : selectedRefs.map((ref) => ref.thumbnail_url || ref.preview_url).filter(Boolean).slice(0, 3),
    confirmed_style_chips: project.confirmed_style_summary
      ? [project.confirmed_style_summary]
      : [v3ProjectTemplateLabel(project)],
    selected_asset_count: referenceGroups.continuation_outputs.length || selectedRefs.length,
    visible_output_count: 0,
    visible_output_count_known: false,
    job_count: Array.isArray(project.job_ids) ? project.job_ids.length : 0,
    latest_job_status: project.latest_job_status
      || (v3State.currentJob?.project_id === project.project_id ? v3State.currentJob.status : null),
    last_action_label: "项目已创建",
    updated_at: project.updated_at || new Date().toISOString(),
    next_suggested_actions: ["继续同风格生成", "上传新参考图继续", "挑选满意结果"],
    metadata: { v3_workspace: v3ProjectWorkspace(project) },
  };
}

function v3ProjectEmptyImageLabel(project) {
  if (project?.home_preview_stale === true) {
    return "图片暂时无法读取";
  }
  if (v3ProjectReviewOutputCountKnown(project) && v3ProjectReviewOutputCount(project) > 0) {
    return "待复核图片已找到";
  }
  if (v3ProjectHistoryOutputCountKnown(project) && v3ProjectHistoryOutputCount(project) > 0) {
    return "历史图片已找到";
  }
  const status = String(project?.latest_job_status || "").trim().toLowerCase();
  if (["blocked", "failed"].includes(status)) return "本次未生成图片";
  if (["generating", "finalizing", "planned"].includes(status)) return "图片准备中";
  if (Number(project?.job_count || 0) > 0) return "等待生成结果";
  return "尚未生成图片";
}

function v3ProjectImageCountLabel(group) {
  const cover = v3State.imageHistorySurface === "home_preview" ? group?.project?.home_cover : null;
  const formalKnown = v3ProjectVisibleOutputCountKnown(group?.project);
  const formalCount = v3ProjectVisibleOutputCount(group?.project);
  const historyCount = v3ProjectHistoryOutputCount(group?.project);
  const historyKnown = v3ProjectHistoryOutputCountKnown(group?.project);
  const reviewKnown = v3ProjectReviewOutputCountKnown(group?.project);
  const reviewCount = v3ProjectReviewOutputCount(group?.project);
  const fullSurface = v3State.imageHistorySurface === "full" && v3State.imageHistoryLoaded;
  const observedFormalCount = fullSurface
    ? Math.max(Number(group?.formalCount || 0), formalCount)
    : (formalKnown ? formalCount : 0);
  const observedHistoryCount = fullSurface
    ? Math.max(Number(group?.historyCount || 0), historyCount)
    : (historyKnown ? historyCount : 0);
  const observedReviewCount = fullSurface
    ? Math.max(Number(group?.reviewCount || 0), reviewCount)
    : (reviewKnown ? reviewCount : 0);
  const hasKnownCount = formalKnown || historyKnown || reviewKnown;
  if (group?.project?.home_preview_stale === true && !group.latestItem) {
    return "图片暂时无法读取";
  }
  if (v3State.imageHistoryError && !hasKnownCount) {
    return "图片暂时无法读取";
  }
  const parts = [];
  if (v3State.imageHistorySurface === "full" && v3State.imageHistoryLoaded) {
    // A full response can still be page-limited.  Group counts are only the
    // number currently loaded, not an exact project total, so use them only
    // when the corresponding server-side count is explicitly known.
    if (formalKnown && formalCount > 0) parts.push(`${formalCount} 张图片`);
    if (historyKnown && historyCount > 0) parts.push(`${historyCount} 张历史`);
    if (reviewKnown && reviewCount > 0) parts.push(`${reviewCount} 张待复核`);
    const completeCountSet = formalKnown && historyKnown && reviewKnown;
    if (!completeCountSet) {
      return parts.length ? `${parts.join(" · ")} · 数量未同步` : "图片数量未同步";
    }
    if (parts.length) return parts.join(" · ");
    return `${formalCount} 张图片`;
  } else {
    if (observedFormalCount > 0 || (!cover && formalKnown && observedHistoryCount === 0 && observedReviewCount === 0)) {
      parts.push(`${formalCount || observedFormalCount} 张图片`);
    }
    if (observedHistoryCount > 0) parts.push(`${observedHistoryCount} 张历史图片`);
    if (observedReviewCount > 0) {
      parts.push(parts.length ? `${observedReviewCount} 张待复核` : `${observedReviewCount} 张待复核图片`);
    }
    if (parts.length) return parts.join(" · ");
    if (cover) {
      if (cover.kind === "review") return "待复核图片";
      if (cover.kind === "history") return "历史图片";
      return "项目图片";
    }
    if (formalKnown) return `${formalCount} 张图片`;
  }
  if (v3State.imageHistorySurface === "home_preview" && group?.items?.length) {
    return "封面预览 · 数量同步中";
  }
  return Number(group?.project?.job_count || 0) > 0 ? "图片数量未同步" : "尚未出图";
}

function v3ProjectVisibleOutputCount(project) {
  const raw = project?.visible_output_count ?? project?.memory_summary?.visible_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function v3ProjectVisibleOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "visible_output_count_known"),
  );
  return hasDirectValue
    ? project.visible_output_count_known === true
    : project?.memory_summary?.visible_output_count_known === true;
}

function v3ProjectHistoryOutputCount(project) {
  const raw = project?.history_output_count ?? project?.memory_summary?.history_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function v3ProjectHistoryOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "history_output_count_known"),
  );
  return hasDirectValue
    ? project.history_output_count_known === true
    : project?.memory_summary?.history_output_count_known === true;
}

function v3ProjectReviewOutputCount(project) {
  const raw = project?.review_output_count ?? project?.memory_summary?.review_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function v3ProjectReviewOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "review_output_count_known"),
  );
  return hasDirectValue
    ? project.review_output_count_known === true
    : project?.memory_summary?.review_output_count_known === true;
}

function v3ProjectImageCountText(project) {
  if (project?.home_preview_stale === true) {
    return "图片暂时无法读取";
  }
  const formalKnown = v3ProjectVisibleOutputCountKnown(project);
  const formalCount = v3ProjectVisibleOutputCount(project);
  const historyKnown = v3ProjectHistoryOutputCountKnown(project);
  const historyCount = v3ProjectHistoryOutputCount(project);
  const reviewKnown = v3ProjectReviewOutputCountKnown(project);
  const reviewCount = v3ProjectReviewOutputCount(project);
  const parts = [];
  if (formalCount > 0 || (formalKnown && historyCount === 0 && reviewCount === 0)) {
    parts.push(`${formalCount} 张图片`);
  }
  if (historyCount > 0) parts.push(`${historyCount} 张历史`);
  if (reviewCount > 0) parts.push(parts.length ? `${reviewCount} 张待复核` : `${reviewCount} 张待复核图片`);
  if (parts.length) return parts.join(" · ");
  if (formalKnown) return `${formalCount} 张图片`;
  if (historyKnown || reviewKnown) return "图片数量未同步";
  return Number(project?.job_count || 0) > 0 ? "图片数量未同步" : "尚未出图";
}

async function createV3Project() {
  const userGoal = (els.v3NewProjectGoalInput?.value || "").trim();
  const templateId = v3State.selectedTemplate;
  const scenarioId = v3ScenarioForTemplate(templateId);
  if (!userGoal) {
    showGlobalToast("先写一句这个项目想做什么。", "warning");
    if (els.v3NewProjectGoalInput) els.v3NewProjectGoalInput.focus();
    return;
  }
  if (v3State.templateCatalogStatus !== "ready") {
    showGlobalToast("项目类型还没有读取成功，暂时不能创建项目。请先重新加载。", "warning");
    return;
  }
  if (!v3TemplateCanCreate(templateId)) {
    showGlobalToast("请先选择一个可以创建项目的类型。", "warning");
    return;
  }
  const createVisualAsset = v3State.workspaceMode === "professional" ? v3SelectedCreateVisualAsset() : null;
  if (v3State.workspaceMode === "professional" && v3State.createVisualAssetBindingId && !createVisualAsset) {
    showGlobalToast("选择的人物资产暂时不可用，请刷新资产库或先不使用人物资产。", "warning");
    return;
  }
  try {
    v3State.loading = true;
    v3State.projectCreationPending = true;
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = true;
    updateV3Notice("正在创建 V3 项目。", "info");
    const payload = await request(`${v3ApiBase}/projects`, {
      method: "POST",
      body: {
        user_goal: userGoal,
        primary_template_id: templateId,
        linked_brand_id: v3State.selectedBrandMemory?.brand_id || null,
        metadata: {
          frontend_surface: "commercial_v3_project_mode",
          // Workspace choice is UI provenance only.  It is not a template,
          // a creative mode, or an authority to inject asset evidence.
          v3_workspace: v3State.workspaceMode === "professional" ? "professional" : "standard",
          template_first_create: true,
          selected_template_id: templateId,
          selected_scenario_id: scenarioId,
          selected_brand_memory_id: v3State.selectedBrandMemory?.brand_id || null,
          selected_brand_memory_name: v3State.selectedBrandMemory?.brand_name || null,
        },
      },
    });
    v3State.currentProject = v3ProjectWithResponsePreferences(payload.project || null, payload);
    syncV3WorkspaceRoute();
    applyV3GenerationPreferences(v3State.currentProject);
    syncV3ProjectOutputsFromPayload(payload);
    if (Array.isArray(payload.templates) && payload.templates.length) {
      v3State.templates = payload.templates;
      v3State.templateCatalogStatus = "ready";
    }
    v3State.currentJob = null;
    v3State.selectedResult = null;
    v3State.activeProjectStep = "compose";
    v3State.projectTimeline = [];
    v3State.selectedBrandMemory = null;
    if (els.v3PromptInput) els.v3PromptInput.value = userGoal;
    if (els.v3NewProjectGoalInput) els.v3NewProjectGoalInput.value = "";
    saveV3ProjectSnapshot(v3State.currentProject);
    let createBindingApplied = false;
    let createBindingError = "";
    if (createVisualAsset && v3State.currentProject?.project_id) {
      try {
        await bindV3CreateVisualAssetToProject(v3State.currentProject.project_id, createVisualAsset);
        createBindingApplied = true;
      } catch (error) {
        createBindingError = v3VisualAssetErrorMessage(error);
      }
    }
    await loadV3ProjectTimeline(v3State.currentProject?.project_id, { silent: true });
    if (v3State.workspaceMode === "professional") {
      await loadV3ProjectVisualAssetBindings({ silent: true, force: true });
    }
    if (createBindingApplied) {
      await refreshV3CurrentProject({ silent: true });
    }
    openV3ScenarioWorkspace(scenarioId);
    openV3ProjectSubpage("compose");
    updateV3Notice(
      createBindingApplied
        ? "专业项目已创建，并已绑定你选择的人物资产。后续新任务会冻结当前启用版本。"
        : createBindingError
          ? `专业项目已创建，但人物资产暂时未绑定：${createBindingError}`
          : v3State.workspaceMode === "professional"
        ? "专业项目已创建。可在项目概览中选择已启用视觉资产；后续新任务会冻结你确认的版本。"
        : "项目已创建。现在可以继续上传参考图或开始生成。",
      createBindingError ? "warning" : "success",
    );
  } catch (error) {
    updateV3Notice(`项目创建失败：${friendlyError(error)}`, "error");
  } finally {
    v3State.loading = false;
    v3State.projectCreationPending = false;
    if (els.v3NewProjectBtn) els.v3NewProjectBtn.disabled = false;
    renderV3ScenarioState();
  }
}

async function bindV3CreateVisualAssetToProject(projectId, asset) {
  if (!projectId || !asset?.visual_asset_id || !asset?.active_version_id) {
    throw new Error("visual_asset_binding_incomplete");
  }
  await request(v3ProjectVisualAssetBindingsPath(projectId), {
    method: "POST",
    body: {
      visual_asset_id: asset.visual_asset_id,
      selected_version_id: asset.active_version_id,
      confirm_binding: true,
    },
  });
}

function renderV3Projects() {
  if (!els.v3ProjectList) return;
  const items = [...v3State.projects]
    .filter((item) => item?.status !== "archived");
  if (els.v3ProjectCount) {
    const loadedCount = Array.isArray(v3State.projects) ? v3State.projects.length : 0;
    const serverTotal = Number(v3State.projectsTotal);
    const paginationHint = v3State.projectsHasMore
      ? (Number.isFinite(serverTotal) && serverTotal > loadedCount
        ? ` · 已载入 ${loadedCount}/${Math.floor(serverTotal)}`
        : " · 还有更多")
      : "";
    els.v3ProjectCount.textContent = `${items.length} 个项目${paginationHint}`;
  }
  releaseV3ImageBindingsWithin(els.v3ProjectList);
  els.v3ProjectList.innerHTML = "";
  els.v3ProjectList.classList.toggle("empty-v3-list", items.length === 0 && !v3State.projectsHasMore);
  if (!items.length && !v3State.projectsHasMore) {
    els.v3ProjectList.textContent = "还没有 V3 项目";
    return;
  }
  if (!items.length) {
    els.v3ProjectList.textContent = "当前页暂时没有项目，继续加载查看更多。";
  }
  items.slice(0, v3State.projectRenderLimit).forEach((item) => {
    const card = document.createElement("article");
    const thumbnails = v3ProjectHomeThumbnailUrls(item).slice(0, 1);
    const projectGoal = v3ProjectDisplayGoal(item);
    card.className = "v3-project-card";
    card.dataset.v3ProjectId = item.project_id;
    card.innerHTML = `
      <div class="v3-project-thumb-wrap">
        ${thumbnails.length ? `<img class="v3-project-thumb" alt="" loading="lazy" decoding="async" />` : `<span class="v3-project-thumb-placeholder" aria-hidden="true"></span>`}
      </div>
      <div class="v3-project-goal-slot" title="${escapeHtml(projectGoal)}"${item.project_goal || item.goal || item.user_goal ? " data-alchemy-preserve" : ""}>
        <p>${escapeHtml(projectGoal)}</p>
      </div>
      <div class="v3-history-meta">
        <span>${escapeHtml(v3ProjectTemplateLabel(item))}</span>
        <span data-v3-home-image-count>${escapeHtml(v3ProjectImageCountText(item))} · ${Number(item.job_count || 0)} 次生成 · ${Number(item.selected_asset_count || 0)} 个已选</span>
      </div>
      <div class="v3-project-card-actions">
        <button type="button" class="button compact secondary" data-v3-project-action="open_project" data-v3-project-id="${escapeHtml(item.project_id)}">继续项目</button>
        <button type="button" class="button compact ghost" data-v3-project-action="archive_project" data-v3-project-id="${escapeHtml(item.project_id)}">归档</button>
        <button type="button" class="button compact danger" data-v3-project-action="delete_project" data-v3-project-id="${escapeHtml(item.project_id)}">删除</button>
      </div>
    `;
    els.v3ProjectList.appendChild(card);
    const projectImage = card.querySelector(".v3-project-thumb");
    if (projectImage) bindV3ImageWithFallback(projectImage, [v3MediaUrl(thumbnails[0])], { emptyAlt: "项目封面暂不可用" });
  });
  if (v3State.projectsHasMore || items.length > v3State.projectRenderLimit) {
    const loadMore = document.createElement("article");
    loadMore.className = "v3-project-card v3-project-load-more-card";
    loadMore.innerHTML = `
      <div class="v3-project-thumb-wrap v3-project-load-more-thumb">
        <span>${v3State.projectsHasMore ? "…" : Math.max(0, items.length - v3State.projectRenderLimit)}</span>
      </div>
      <div class="v3-project-goal-slot">
        <p>还有更多项目可以查看</p>
      </div>
      <div class="v3-history-meta">
        <span>首页先显示两排，继续加载不会一次拉大图</span>
      </div>
      <div class="v3-project-card-actions">
        <button type="button" class="button compact secondary" data-v3-project-action="load_more_projects"${v3State.projectsLoadingMore ? " disabled" : ""}>${v3State.projectsLoadingMore ? "加载中..." : "加载更多项目"}</button>
      </div>
    `;
    els.v3ProjectList.appendChild(loadMore);
  }
}

function renderV3History() {
  if (!els.v3HistoryList) return;
  const groups = v3ProjectImageGroups();
  const visibleGroups = groups.slice(0, v3State.projectRenderLimit);
  if (els.v3HistoryCount) els.v3HistoryCount.textContent = `${groups.length} 个项目`;
  const previousImages = new Map([...els.v3HistoryList.querySelectorAll("article[data-v3-history-project-group] img[data-cover-url]")]
    .map((image) => [image.closest("article").dataset.v3HistoryProjectGroup, image]));
  els.v3HistoryList.innerHTML = "";
  els.v3HistoryList.classList.toggle("empty-v3-list", groups.length === 0 && !v3State.projectsHasMore);
  if (!groups.length) {
    els.v3HistoryList.textContent = v3State.projectsLoading
      ? "正在读取最近项目..."
      : v3State.imageHistoryError
        ? "项目图片暂时无法读取，请重试。"
        : v3State.projectsHasMore
          ? "当前页暂时没有这个工作区的项目，继续加载查看更多。"
          : "还没有项目";
  }
  visibleGroups.forEach((group) => {
    const previewUrl = v3OutputStrictThumbImageUrl(group.latestItem || v3ProjectThumbnailItem(group.project));
    const stackCount = previewUrl
      ? Math.min(Math.max(0, group.count - 1, group.project?.home_cover?.has_stack ? 1 : 0), 5)
      : 0;
    const stack = stackCount
      ? `<span class="v3-history-stack" aria-hidden="true">${"<span></span>".repeat(stackCount)}</span>`
      : "";
    const emptyImageLabel = v3ProjectEmptyImageLabel(group.project);
    const countLabel = v3ProjectImageCountLabel(group);
    const groupTitle = v3ReadableText(group.title, group.goal || "V3 项目图片");
    const card = document.createElement("article");
    card.className = "v3-history-card v3-history-project-card";
    card.dataset.v3HistoryProjectGroup = group.projectId;
    const canView = Boolean(previewUrl || Number(group.count) > 0);
    const cover = previewUrl
      ? `<img alt="${escapeHtml(groupTitle)}" loading="lazy" decoding="async" />`
      : `<span class="v3-history-empty-thumb">${escapeHtml(emptyImageLabel)}</span>`;
    card.innerHTML = `
      ${canView
        ? `<button class="v3-history-project-preview${stack ? " has-image-stack" : ""}" type="button" data-v3-history-project-group="${escapeHtml(group.projectId)}" aria-label="查看 ${escapeHtml(groupTitle)} 的图片">${stack}${cover}</button>`
        : `<div class="v3-history-project-preview">${cover}</div>`}
      <div class="v3-history-body">
        <strong>${escapeHtml(groupTitle)}</strong>
        <div class="v3-history-meta">
          <span>${escapeHtml(v3TemplatePlainLabel(group.templateId || "general_template"))}</span>
          <span data-v3-home-image-count>${countLabel}</span>
          ${group.latestItem ? `<span class="v3-source-badge" title="生成方式">${escapeHtml(generatedImageSourceText(group.latestItem, group.project))}</span>` : ""}
          ${group.latestAt ? `<span>${escapeHtml(formatDate(group.latestAt))}</span>` : ""}
        </div>
      </div>
      <div class="v3-history-actions">
        <button type="button" class="button compact primary" data-v3-history-project="${escapeHtml(group.projectId)}">继续项目</button>
      </div>
    `;
    els.v3HistoryList.appendChild(card);
    const image = card.querySelector("img");
    const previous = previousImages.get(group.projectId);
    if (image && previous?.dataset.coverUrl === previewUrl && !previous.classList.contains("image-load-failed")) {
      image.replaceWith(previous);
      previousImages.delete(group.projectId);
    } else if (image) {
      image.dataset.coverUrl = previewUrl;
      bindV3ImageWithFallback(image, [previewUrl], { emptyAlt: emptyImageLabel });
    }
  });
  for (const image of previousImages.values()) releaseV3ImageBindingsWithin(image);
  if (v3State.projectsHasMore || groups.length > visibleGroups.length) {
    const loadMore = document.createElement("article");
    loadMore.className = "v3-history-card v3-history-project-card v3-history-load-more-card";
    loadMore.innerHTML = `
      <button type="button" class="button compact secondary" data-v3-history-load-more
        ${v3State.projectsLoadingMore ? "disabled" : ""}>
        ${v3State.projectsLoadingMore ? "加载中…" : "加载更多项目"}
      </button>
    `;
    els.v3HistoryList.appendChild(loadMore);
  }
}

function renderV3HeroHistory() {
  if (activePanelName() !== "v3") return;
  renderHeroHistory(v3ProjectImageGroups().slice(0, heroHistoryPageSize), { source: "v3" });
}

function v3OutputProjectGroupMap(items = v3State.imageHistory) {
  const projectLookup = new Map((Array.isArray(v3State.projects) ? v3State.projects : [])
    .filter((project) => project?.project_id)
    .map((project) => [String(project.project_id), project]));
  const groups = new Map();
  v3HistoryDisplayItems(Array.isArray(items) ? items : []).forEach((item) => {
    const projectId = String(item?.project_id || item?.metadata?.project_id || item?.job_id || "v3-unknown-project");
    if (!groups.has(projectId)) {
      const project = projectLookup.get(projectId) || {};
      groups.set(projectId, {
        projectId,
        title: v3ProjectDisplayTitle(item, v3ProjectDisplayTitle(project, "V3 项目图片")),
        goal: v3ProjectDisplayGoal(item, v3ProjectDisplayGoal(project, "")),
        templateId: item?.template_id || v3ProjectTemplateId(project),
        project,
        items: [],
        latestItem: null,
        latestAt: "",
        count: 0,
        formalCount: 0,
        historyCount: 0,
      });
    }
    const group = groups.get(projectId);
    group.items.push(item);
    group.count += 1;
    if (v3HistoryOnlyOutputVisible(item)) group.historyCount += 1;
    else group.formalCount += 1;
    if (!group.latestItem || v3OutputItemTime(item) >= v3OutputItemTime(group.latestItem)) {
      group.latestItem = item;
      group.latestAt = item?.created_at || item?.updated_at || "";
      group.title = v3ProjectDisplayTitle(item, group.title);
      group.goal = v3ProjectDisplayGoal(item, group.goal);
      group.templateId = item?.template_id || group.templateId;
    }
  });
  return new Map(Array.from(groups.values())
    .map((group) => ({
      ...group,
      items: group.items.sort((a, b) => v3OutputItemTime(b) - v3OutputItemTime(a)),
    }))
    .map((group) => [group.projectId, group]));
}

function v3ProjectThumbnailItem(project) {
  const thumbnails = v3ProjectHomeThumbnailUrls(project);
  const formalThumbnails = v3ProjectHomeFormalThumbnailUrls(project);
  const reviewThumbnails = Array.isArray(project?.latest_review_thumbnail_urls)
    ? project.latest_review_thumbnail_urls.filter(Boolean)
    : [];
  const reviewOnly = !formalThumbnails.length && reviewThumbnails.length > 0;
  const thumbnailUrl = thumbnails[0] || "";
  if (!thumbnailUrl) return null;
  const cachedCover = project.home_preview_cover?.thumbnail_url === thumbnailUrl ? project.home_preview_cover : null;
  return {
    project_id: project.project_id,
    project_title: v3ProjectDisplayTitle(project),
    project_goal: v3ProjectDisplayGoal(project),
    template_id: v3ProjectTemplateId(project),
    thumbnail_url: thumbnailUrl,
    preview_url: thumbnailUrl,
    download_url: thumbnailUrl,
    created_at: cachedCover?.created_at || project.updated_at || project.created_at || "",
    updated_at: project.updated_at || project.created_at || "",
    metadata: {
      project_id: project.project_id,
      template_id: v3ProjectTemplateId(project),
      thumbnail_url: thumbnailUrl,
      display_only_project_cover: true,
      ...(cachedCover?.route === "bridge" || cachedCover?.route === "api"
        ? { primary_provenance: { route: cachedCover.route } }
        : {}),
      ...(cachedCover?.route === "mock" ? { mock: true } : {}),
      ...(reviewOnly ? { review_only: true, home_review_preview: true } : {}),
    },
    ...(reviewOnly ? { review_only: true } : {}),
  };
}

function v3ProjectHomeFormalThumbnailUrls(project) {
  const thumbnails = Array.isArray(project?.latest_thumbnail_urls)
    ? project.latest_thumbnail_urls.map(v3HomeThumbnailUrl).filter(Boolean)
    : [];
  const formalEmpty = v3ProjectVisibleOutputCountKnown(project)
    && v3ProjectVisibleOutputCount(project) === 0
    && v3ProjectHistoryOutputCountKnown(project)
    && v3ProjectHistoryOutputCount(project) === 0;
  return formalEmpty ? [] : thumbnails;
}

function v3ProjectHomeThumbnailUrls(project) {
  const formalThumbnails = v3ProjectHomeFormalThumbnailUrls(project);
  const reviewThumbnails = Array.isArray(project?.latest_review_thumbnail_urls)
    ? project.latest_review_thumbnail_urls.map(v3HomeThumbnailUrl).filter(Boolean)
    : [];
  return [...formalThumbnails, ...reviewThumbnails];
}

function v3ProjectGroupFromProject(project, outputGroup = null) {
  const latestItem = outputGroup?.latestItem || v3ProjectThumbnailItem(project);
  const visibleOutputCount = v3ProjectVisibleOutputCount(project);
  const historyOutputCount = v3ProjectHistoryOutputCount(project);
  const reviewOutputCount = v3ProjectReviewOutputCount(project);
  return {
    projectId: String(project.project_id),
    title: v3ProjectDisplayTitle(project, outputGroup?.title || "V3 项目图片"),
    goal: v3ProjectDisplayGoal(project, outputGroup?.goal || ""),
    templateId: v3ProjectTemplateId(project) || outputGroup?.templateId || "general_template",
    project,
    items: outputGroup?.items || [],
    latestItem,
    latestAt: outputGroup?.latestAt || latestItem?.created_at || project.updated_at || project.created_at || "",
    formalCount: Math.max(outputGroup?.formalCount || 0, visibleOutputCount),
    historyCount: Math.max(outputGroup?.historyCount || 0, historyOutputCount),
    reviewCount: Math.max(outputGroup?.reviewCount || 0, reviewOutputCount),
    count: Math.max(outputGroup?.count || 0, visibleOutputCount, historyOutputCount, reviewOutputCount),
  };
}

function v3ProjectImageGroups(items = v3State.imageHistory) {
  const outputGroups = v3OutputProjectGroupMap(items);
  const projects = (Array.isArray(v3State.projects) ? v3State.projects : [])
    .filter((project) => project?.project_id && project.status !== "archived" && !v3ExpiredFailureOnlyProject(project))
    .sort((a, b) => v3ProjectTime(b) - v3ProjectTime(a));
  if (!projects.length) {
    return Array.from(outputGroups.values())
      .filter((group) => group.project?.status !== "archived" && !v3ExpiredFailureOnlyProject(group.project))
      .sort((a, b) => v3OutputItemTime(b.latestItem) - v3OutputItemTime(a.latestItem));
  }
  return projects.map((project) => v3ProjectGroupFromProject(project, outputGroups.get(String(project.project_id))))
    .sort((a, b) => {
      const time = (Date.parse(b.latestAt || "") || 0) - (Date.parse(a.latestAt || "") || 0);
      return time || v3ProjectTime(b.project) - v3ProjectTime(a.project);
    });
}

function v3OutputItemTime(item) {
  return Date.parse(item?.created_at || item?.updated_at || item?.metadata?.created_at || "") || 0;
}

function v3FailureArtifactExpired(item) {
  if (item?.metadata?.expired_failure_artifact === true) return true;
  const status = String(item?.status || item?.latest_job_status || item?.metadata?.status || "").trim().toLowerCase();
  if (!["failed", "blocked", "not_found"].includes(status)) return false;
  const expiry = item?.failure_expires_at || item?.metadata?.failure_expires_at;
  const updatedAt = item?.updated_at || item?.metadata?.updated_at;
  const timestamp = Date.parse(expiry || updatedAt || "");
  return Boolean(timestamp && (expiry ? timestamp <= Date.now() : Date.now() - timestamp >= 7 * 24 * 60 * 60 * 1000));
}

function v3ExpiredFailureOnlyProject(project) {
  const thumbnails = [
    ...(Array.isArray(project?.latest_thumbnail_urls) ? project.latest_thumbnail_urls : []),
    ...(Array.isArray(project?.latest_review_thumbnail_urls) ? project.latest_review_thumbnail_urls : []),
  ];
  return v3FailureArtifactExpired(project) && !thumbnails.some(Boolean);
}

function v3HistoryOutputVisible(item) {
  if (v3FailureArtifactExpired(item)) return false;
  const state = item?.selection_state || item?.metadata?.selection_state || "";
  if (state === "unselected" || state === "rejected") return false;
  return v3CanonicalFinalDelivery(item);
}

function v3HistoryOnlyOutputVisible(item) {
  if (v3FailureArtifactExpired(item)) return false;
  if (!item?.history_only && !item?.metadata?.history_only && !item?.metadata?.legacy_history_only) return false;
  return v3OutputImageCandidates(item).length > 0;
}

function v3HistoryDisplayItems(items = []) {
  return v3DedupeOutputItems(items).filter(
    (item) => v3HistoryOutputVisible(item) || v3HistoryOnlyOutputVisible(item),
  );
}

function v3ProjectImageGroup(projectId) {
  const cleanProjectId = String(projectId || "");
  const scopedItems = Array.isArray(v3State.projectOutputs)
    ? v3State.projectOutputs.filter((item) => String(item?.project_id || item?.metadata?.project_id || "") === cleanProjectId)
    : [];
  const scopedGroup = v3OutputProjectGroupMap(scopedItems).get(cleanProjectId);
  const project = (Array.isArray(v3State.projects) ? v3State.projects : []).find((item) => String(item?.project_id || "") === cleanProjectId);
  if (project) {
    const baseGroup = scopedGroup || v3OutputProjectGroupMap(v3State.imageHistory).get(cleanProjectId);
    const reviewItems = v3ProjectReviewImageItems(cleanProjectId);
    if (!reviewItems.length) return v3ProjectGroupFromProject(project, baseGroup);
    const group = v3ProjectGroupFromProject(project, baseGroup);
    const items = v3DedupeOutputItems([...(group.items || []), ...reviewItems])
      .sort((a, b) => v3OutputItemTime(b) - v3OutputItemTime(a));
    const latestItem = items.reduce(
      (latest, item) => (!latest || v3OutputItemTime(item) >= v3OutputItemTime(latest) ? item : latest),
      null,
    );
    return {
      ...group,
      items,
      latestItem: latestItem || group.latestItem,
      latestAt: latestItem?.created_at || latestItem?.updated_at || group.latestAt,
      count: Math.max(Number(group.count || 0), items.length),
      reviewOnlyCount: items.filter((item) => item?._v3ReviewOnly === true).length,
    };
  }
  return scopedGroup || v3ProjectImageGroups().find((group) => group.projectId === cleanProjectId) || null;
}

function v3ProjectReviewImageItems(projectId) {
  const cleanProjectId = String(projectId || "").trim();
  if (!cleanProjectId || !Array.isArray(v3State.projectReviewOutputs)) return [];
  return v3State.projectReviewOutputs
    .filter((item) => String(item?.project_id || item?.metadata?.project_id || "") === cleanProjectId)
    .filter((item) => !v3FailureArtifactExpired(item) && v3OutputImageCandidates(item).length > 0)
    .map((item) => ({ ...item, _v3ReviewOnly: true, _v3Source: "project_review_output" }));
}

function v3ProjectHistoryModalCountLabel(group) {
  const reviewOnlyCount = Number(group?.reviewOnlyCount || 0);
  if (reviewOnlyCount > 0) {
    const total = Math.max(Number(group?.items?.length || 0), reviewOnlyCount);
    const nonReviewCount = Math.max(0, total - reviewOnlyCount);
    return nonReviewCount > 0
      ? `${nonReviewCount} 张正式/历史图片 · ${reviewOnlyCount} 张待复核`
      : `${reviewOnlyCount} 张待复核图片`;
  }
  return v3ProjectImageCountLabel(group);
}

function openV3ProjectHistoryModal(projectId) {
  const group = v3ProjectImageGroup(projectId);
  if (!group || !els.v3ProjectHistoryModal) return;
  const historyModalEpoch = Number(v3State.historyModalEpoch || 0) + 1;
  v3State.historyModalEpoch = historyModalEpoch;
  const scopedItems = Array.isArray(v3State.projectOutputs)
    ? v3State.projectOutputs.filter((item) => String(item?.project_id || item?.metadata?.project_id || "") === group.projectId)
    : [];
  const previewOnly = v3State.imageHistorySurface === "home_preview" && scopedItems.length === 0;
  v3State.activeHistoryProjectId = group.projectId;
  const groupTitle = v3ReadableText(group.title, group.goal || "项目生成图片");
  if (els.v3ProjectHistoryTitle) els.v3ProjectHistoryTitle.textContent = groupTitle;
  if (els.v3ProjectHistorySummary) {
    els.v3ProjectHistorySummary.textContent = group.goal ? v3ShortText(group.goal, 88) : "这个项目生成过的图片都在这里。";
  }
  if (els.v3ProjectHistoryCount) {
    els.v3ProjectHistoryCount.textContent = v3ProjectHistoryModalCountLabel(group);
  }
  if (els.v3ProjectHistoryOpenProjectBtn) {
    els.v3ProjectHistoryOpenProjectBtn.dataset.v3HistoryProject = group.projectId;
    els.v3ProjectHistoryOpenProjectBtn.disabled = !group.projectId;
  }
  renderV3ProjectHistoryGrid(group);
  els.v3ProjectHistoryModal.hidden = false;
  document.body.classList.add("modal-open");
  els.v3ProjectHistoryCloseBtn?.focus();
  if ((!group.items.length || previewOnly) && group.projectId) {
    const historyModalRequest = {
      kind: "project_history_modal",
      projectId: group.projectId,
      epoch: historyModalEpoch,
    };
    loadV3ProjectOutputs({
      silent: true,
      force: true,
      limit: 120,
      projectId: group.projectId,
      sessionReceipt: historyModalRequest,
    })
      .then(() => {
        if (!v3HistoryModalRequestIsCurrent(historyModalRequest, group.projectId)) return;
        renderV3ProjectHistoryResults(group.projectId);
      })
      .catch(() => {});
  }
}

function renderV3ProjectHistoryResults(projectId) {
  const group = v3ProjectImageGroup(projectId);
  if (!group) return;
  if (els.v3ProjectHistoryCount) els.v3ProjectHistoryCount.textContent = v3ProjectHistoryModalCountLabel(group);
  renderV3ProjectHistoryGrid(group);
}

function closeV3ProjectHistoryModal({ keepBodyState = false } = {}) {
  if (!els.v3ProjectHistoryModal) return;
  releaseV3ImageBindingsWithin(els.v3ProjectHistoryModal);
  els.v3ProjectHistoryModal.hidden = true;
  v3State.activeHistoryProjectId = "";
  v3State.historyModalEpoch = Number(v3State.historyModalEpoch || 0) + 1;
  if (!keepBodyState) releaseV3ScrollLockIfNoModal();
}

function releaseV3ScrollLockIfNoModal() {
  const hasOpenModal = [
    els.imageLightbox,
    els.v3VisualAssetLibraryDialog,
    els.v3VisualAssetBindingDialog,
    els.v3ProjectHistoryModal,
    els.v3BrandMemoryModal,
    els.favoritePickerModal,
    els.v2FavoriteReferenceModal,
    els.sampleGuideModal,
  ].some((modal) => {
    if (!modal) return false;
    return "open" in modal ? modal.open === true : !modal.hidden;
  });
  if (!hasOpenModal) document.body.classList.remove("modal-open");
  const hasActivePageOverlay = [
    document.querySelector("#v3PageLoadingOverlay"),
    document.querySelector("#appPageLoadingOverlay"),
  ].some((overlay) => overlay && !overlay.hidden);
  if (!hasActivePageOverlay) document.body.classList.remove("v3-page-loading-active");
}

function releaseV3ScrollLockAfterNativeDialogClose() {
  releaseV3ScrollLockIfNoModal();
  window.requestAnimationFrame?.(() => releaseV3ScrollLockIfNoModal());
  window.setTimeout(() => releaseV3ScrollLockIfNoModal(), 0);
}

function renderV3ProjectHistoryGrid(group) {
  if (!els.v3ProjectHistoryGrid) return;
  const items = Array.isArray(group?.items) ? group.items : [];
  releaseV3ImageBindingsWithin(els.v3ProjectHistoryGrid);
  els.v3ProjectHistoryGrid.innerHTML = "";
  els.v3ProjectHistoryGrid.classList.toggle("empty-v3-list", items.length === 0);
  if (!items.length) {
    els.v3ProjectHistoryGrid.textContent = "这个项目还没有可查看的图片。";
    return;
  }
  items.forEach((item, index) => {
    const metadata = item?.metadata || {};
    const previewCandidates = uniqueNonEmpty([
      item?.thumbnail_url,
      metadata.thumbnail_url,
      item?.preview_url,
      metadata.preview_url,
    ]).filter((url) => !String(url).startsWith("mock://")).map(v3MediaUrl);
    const previewUrl = previewCandidates[0] || "";
    const imageTitle = v3ReadableText(item.title, group.title || `图片 ${index + 1}`);
    const reviewOnly = item?._v3ReviewOnly === true;
    const source = escapeHtml(generatedImageSourceText(item, group.project));
    const card = document.createElement("article");
    card.className = `v3-project-history-image-card${reviewOnly ? " review-only" : ""}`;
    card.innerHTML = `
      <div class="v3-image-frame">
        <button class="v3-project-history-image" type="button" data-v3-history-image="${index}" aria-label="查看项目图片">
          ${previewUrl ? `<img alt="${escapeHtml(imageTitle)}" loading="lazy" decoding="async" />` : "<span>图片准备中</span>"}
        </button>
        <div class="v3-image-caption">
          <strong title="${escapeHtml(imageTitle)}">${escapeHtml(v3ShortText(imageTitle, 60))}</strong>
          ${reviewOnly ? v3CardReview(item) : ""}
        </div>
      </div>
      <div class="v3-project-history-image-meta">
        <span class="v3-source-badge" title="生成方式：${source}">${source}</span>
        <time>${escapeHtml(formatDate(item.created_at || item.updated_at))}</time>
      </div>
    `;
    const image = card.querySelector("img");
    if (image) bindV3ImageWithFallback(image, previewCandidates, { emptyAlt: "图片暂不可用" });
    els.v3ProjectHistoryGrid.appendChild(card);
  });
}

function handleV3ProjectHistoryModalClick(event) {
  if (event.target.hasAttribute("data-close-v3-history")) closeV3ProjectHistoryModal();
}

function handleV3ProjectHistoryGridClick(event) {
  const imageButton = event.target.closest("[data-v3-history-image]");
  if (!imageButton) return;
  const group = v3ProjectImageGroup(v3State.activeHistoryProjectId);
  const item = group?.items?.[Number(imageButton.dataset.v3HistoryImage || 0)];
  if (!item) return;
  openV3OutputLightbox(item, {
    title: v3ProjectDisplayTitle(item, group.title || "V3 项目图片"),
    meta: `${v3TemplatePlainLabel(item.template_id || group.templateId || "general_template")} - ${formatDate(item.created_at)}`,
  });
}

function renderV3ProjectDetail() {
  window.AlchemyBridgeTrial?.syncProject(v3State.currentProject?.project_id || "");
  const project = v3State.currentProject;
  const terminalOperation = project?.metadata?.current_operation;
  if (terminalOperation?.terminal === true && terminalOperation?.pending === false) {
    v3State.loading = false;
    if (v3IsActiveEcommerceTerminalReceipt()) {
      // The exact submission receipt is newer and narrower than a project-level
      // terminal operation, which may describe an earlier attempt.
      clearV3RecoverPolling();
      clearV3ProgressTimer();
      v3State.progressStartedAt = null;
      v3State.progressStageKey = "failed";
      v3State.progressDetail = v3EcommerceTerminalReceiptMessage(v3State.currentJob);
      v3State.progressType = "warning";
    } else {
      clearV3Progress();
      const terminalState = String(terminalOperation.state || "").trim().toLowerCase();
      if (terminalState === "delivery_route_unavailable") {
        setV3Progress(
          "failed",
          "当前交付路线不可用。项目和原始参考已保留，请查看交付选项。",
          "warning",
          { forceNotice: true },
        );
      } else if (terminalState === "ambiguous_provider_request_hold") {
        setV3Progress(
          "failed",
          "本次请求未进入交付。项目原图和人物绑定已保留，请查看生成条件。",
          "warning",
          { forceNotice: true },
        );
      }
    }
  }
  if (project?.primary_template_id && v3State.view === "workspace") {
    v3State.selectedTemplate = project.primary_template_id;
  }
  const projectTitle = project ? v3ProjectDisplayTitle(project) : "未打开项目";
  if (els.v3ProjectTitle) {
    globalThis.AlchemyLocale?.preserve(els.v3ProjectTitle, Boolean(project?.user_goal && !project?.title && !project?.project_title));
    els.v3ProjectTitle.textContent = projectTitle;
  }
  if (els.v3ProjectGoal) {
    globalThis.AlchemyLocale?.preserve(els.v3ProjectGoal, Boolean(project?.project_goal || project?.goal || project?.user_goal));
    const goal = project ? v3ShortText(v3ProjectDisplayGoal(project, ""), 140) : "";
    els.v3ProjectGoal.textContent = goal;
    els.v3ProjectGoal.hidden = !goal || goal === projectTitle;
  }
  if (els.v3ProjectStyleChips) {
    const chips = project?.memory_summary?.confirmed_style_chips || project?.latest_context?.confirmed_visual_tone || [];
    els.v3ProjectStyleChips.innerHTML = "";
    (chips.length ? chips : project ? [v3ProjectTemplateLabel(project)] : []).slice(0, 5).forEach((chip) => {
      const el = document.createElement("span");
      el.textContent = chip;
      els.v3ProjectStyleChips.appendChild(el);
    });
  }
  if (els.v3ProjectDeleteBtn) {
    els.v3ProjectDeleteBtn.disabled = !project?.project_id || v3State.loading;
    els.v3ProjectDeleteBtn.hidden = !project?.project_id;
  }
  renderV3ProjectOutputBoard();
  renderV3PhotographyRoleBoard(v3State.currentJob);
  renderV3UsefulReferences();
  renderV3ProjectSnapshot();
  renderV3ProjectWorkflow();
  renderV3StepCards();
  renderV3BrandMemoryPanel();
  renderV3ProjectVisualAssetPanel();
  renderV3ProjectTimeline();
  if (v3EcommerceReviewWithheldFinalizationOperation(project)) {
    openV3ProjectSubpage("review");
    renderV3ProjectNextActions();
  } else if (els.v3ProjectSubpage && !els.v3ProjectSubpage.hidden) {
    renderV3ProjectSubpageScene(v3State.activeProjectStep || "compose");
  }
  // Workspace mode can hide generic actions. Render the terminal action last
  // so a server-owned E-Commerce operation remains reachable.
  renderV3ProjectNextActions();
}

function v3PhotographyRoleLabel(roleKey) {
  const labels = {
    hero_photograph: "单张作品",
    session_hero: "主作品",
    environmental_context: "环境场景",
    detail_or_moment: "细节 / 瞬间",
  };
  return labels[String(roleKey || "")] || "摄影作品";
}

function v3PhotographyRoleState(role, job) {
  const status = String(role?.status || job?.status || "planned");
  const review = String(role?.verification_state || role?.review_status || "");
  if (role?.provider_failure || status === "failed" || status === "blocked") {
    return { label: "暂时不能交付", note: v3ProviderFailureUserMessage(job), tone: "blocked" };
  }
  if (review === "manual_confirmation_required" || review === "manual_confirmation") {
    return { label: "需要确认", note: "这张作品需要人工确认，暂不会自动交付。", tone: "attention" };
  }
  if (status === "generated" || status === "selected" || status === "ready") {
    const certified = role?.real_pixel_certified === true || String(role?.verification_state || "") === "verified";
    return certified
      ? { label: "已完成", note: "已通过检查并作为当前交付保留。", tone: "ready" }
      : { label: "检查中", note: "图片已生成，正在完成交付检查。", tone: "progress" };
  }
  if (status === "finalizing") return { label: "检查中", note: "正在完成交付检查。", tone: "progress" };
  return { label: "生成中", note: "这张作品会独立生成和检查。", tone: "progress" };
}

function renderV3PhotographyRoleBoard(job = v3State.currentJob) {
  if (!els.v3PhotographyRoleBoard) return;
  const scenarioId = job?.scenario?.scenario_id || v3ScenarioForTemplate(v3ProjectTemplateId(v3State.currentProject));
  const summary = job?.metadata?.specialized_execution_summary;
  const roles = Array.isArray(summary?.roles) ? summary.roles : [];
  const isPhotography = scenarioId === "photography";
  els.v3PhotographyRoleBoard.hidden = !isPhotography || !roles.length;
  if (!isPhotography || !roles.length) {
    els.v3PhotographyRoleBoard.innerHTML = "";
    return;
  }
  if (v3EcommerceSubmissionErrorForProject(project)) {
    if (els.v3WorkflowArtifacts) els.v3WorkflowArtifacts.innerHTML = "";
    els.v3ProjectWorkflow.innerHTML = `
      <div class="v3-workflow-step failed">
        <span>本次提交未完成</span>
        <p>项目记录和历史图片已保留。确认需求后可再次尝试，不会自动重新提交。</p>
      </div>
    `;
    return;
  }
  const isSet = roles.length === 3;
  const held = Boolean(summary?.final_delivery_withheld || v3JobDeliveryWithheld(job));
  const roleCards = roles.map((role) => {
    const state = v3PhotographyRoleState(role, job);
    return `
      <article class="v3-photography-role-card ${escapeHtml(state.tone)}">
        <div><strong>${escapeHtml(v3PhotographyRoleLabel(role?.role_key))}</strong><span>${escapeHtml(state.label)}</span></div>
        <p>${escapeHtml(state.note)}</p>
      </article>
    `;
  }).join("");
  els.v3PhotographyRoleBoard.innerHTML = `
    <div class="v3-photography-role-heading">
      <div><span>${isSet ? "三张专业套图" : "单张摄影"}</span><strong>${isSet ? "每张作品独立完成，整套齐全后才会交付。" : "这张作品会独立生成、检查后交付。"}</strong></div>
      <small>${held ? "本次暂不交付：请先处理未完成或需要确认的作品。" : `${roles.length} 张作品进度已显示`}</small>
    </div>
    <div class="v3-photography-role-grid">${roleCards}</div>
  `;
}

function v3ProjectNextSuggestion(project = v3State.currentProject) {
  if (!project?.project_id) return "先从首页创建或打开一个项目";
  const hasImages = Boolean(v3AllProjectImageItems(project).length);
  const hasContinuation = v3ProjectReferenceGroups(project).continuation_outputs.length > 0;
  if (!hasImages) return v3State.selectedScenario === "ecommerce" ? "打开制作页，填写需求后生成商品图片" : "打开制作页，生成第一张图片";
  if (!hasContinuation) return "挑一张满意的图，设为延续方向";
  return "点击“继续生成”，沿着当前方向再做一张";
}

function renderV3ProjectSnapshot() {
  if (!els.v3ProjectSnapshot) return;
  const project = v3State.currentProject;
  els.v3ProjectSnapshot.innerHTML = "";
  if (!project?.project_id) {
    els.v3ProjectSnapshot.classList.add("empty-v3-list");
    els.v3ProjectSnapshot.textContent = "打开项目后，这里会用最简单的方式告诉你：项目类型、原始参考图、延续方向、生成进度和下一步建议。";
    return;
  }
  els.v3ProjectSnapshot.classList.remove("empty-v3-list");
  const referenceGroups = v3ProjectReferenceGroups(project);
  const generatedCount = v3AllProjectImageItems(project).length;
  const jobCount = Array.isArray(project.job_ids) ? project.job_ids.length : 0;
  const boundAssetCount = Array.isArray(v3State.projectVisualAssetBindings)
    ? v3State.projectVisualAssetBindings.filter((item) => item?.status === "active").length
    : 0;
  const reviewWithheldFinalization = v3EcommerceReviewWithheldFinalizationOperation(project);
  const items = [
    {
      label: "项目类型已固定",
      value: v3ProjectTemplateLabel(project),
      note: "中途不换类型，避免风格和流程串线",
    },
    {
      label: "项目目标",
      value: v3ShortText(project.short_summary || project.user_goal || "继续这个项目", 48),
      note: "后续生成都会围绕这个目标",
    },
    {
      label: "原始参考图",
      value: `${referenceGroups.original_inputs.length} 张`,
      note: referenceGroups.original_inputs.length ? "来自你的上传，是本次生成依据" : "可在继续生成时补充原图",
    },
    {
      label: "延续方向",
      value: `${referenceGroups.continuation_outputs.length} 张`,
      note: referenceGroups.continuation_outputs.length ? "来自你选中的项目成片" : "满意成片可单独设为后续方向",
    },
    {
      label: "视觉资产",
      value: boundAssetCount ? `已绑定 ${boundAssetCount} 个` : "未使用",
      note: boundAssetCount ? "新任务会固定使用当前确认的版本" : "需要一致性时再主动选择，不影响普通创作",
    },
    {
      label: reviewWithheldFinalization ? "复核状态" : "当前进度",
      value: reviewWithheldFinalization ? "等待人工确认" : (generatedCount ? `${generatedCount} 张可查看图片` : (jobCount ? `${jobCount} 次尝试` : "还未生成")),
      note: reviewWithheldFinalization ? "图片已保留在项目复核记录中，未进入正式交付" : v3ProjectNextSuggestion(project),
    },
  ];
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "v3-project-snapshot-card";
    card.innerHTML = `
      <span>${escapeHtml(item.label)}</span>
      <strong>${escapeHtml(item.value)}</strong>
      <small>${escapeHtml(item.note)}</small>
    `;
    els.v3ProjectSnapshot.appendChild(card);
  });
}

function v3ProjectOutputStateMap(project = v3State.currentProject) {
  const map = new Map();
  if (!Array.isArray(project?.selected_output_states)) return map;
  project.selected_output_states.forEach((item) => {
    if (item?.output_id) map.set(String(item.output_id), item.selection_state || "selected");
  });
  return map;
}

function v3OutputRefIdentity(ref) {
  return ref?.output_id || ref?.asset_id || ref?.candidate_id || ref?.output_ref_id || "";
}

function v3SelectedOutputRefs(project = v3State.currentProject) {
  const stateMap = v3ProjectOutputStateMap(project);
  return Array.isArray(project?.selected_output_refs)
    ? project.selected_output_refs.filter((ref) => {
        const identity = v3OutputRefIdentity(ref);
        return Boolean(ref) && stateMap.get(identity) !== "unselected" && stateMap.get(identity) !== "rejected";
      })
    : [];
}

function v3ActiveProjectReferences(project = v3State.currentProject) {
  return Array.isArray(project?.reference_assets)
    ? project.reference_assets.filter((ref) => ref && ref.status !== "inactive")
    : [];
}

function v3ReferenceSourceType(ref) {
  const source_type = String(ref?.source_type || "").trim().toLowerCase();
  if (source_type === "generated_selected" || ref?.created_from_output_id) return "generated_selected";
  return "uploaded";
}

function v3ReferenceContinuationIdentity(ref) {
  return String(ref?.created_from_output_id || ref?.output_id || ref?.asset_ref_id || ref?.reference_id || "").trim();
}

function v3ReferenceContentDigest(ref) {
  return String(ref?.content_sha256 || ref?.metadata?.content_sha256 || "").trim().toLowerCase();
}

function v3UploadedProductReference(ref) {
  if (v3ReferenceSourceType(ref) !== "uploaded") return false;
  return ["product", "product_identity"].includes(String(ref?.use_policy || "").trim().toLowerCase());
}

function v3EcommerceProjectView(project = v3State.currentProject) {
  const view = project?.metadata?.ecommerce_project_view;
  if (!view || typeof view !== "object") return null;
  if (view.schema_version !== "doc263_ecommerce_project_view_v1") return null;
  if (!view.groups || typeof view.groups !== "object") return null;
  return view;
}

function v3EcommerceProjectViewGroup(view, key) {
  const group = view?.groups?.[key];
  return group && typeof group === "object" ? group : {};
}

function v3EcommerceProjectViewItems(view, key) {
  const items = v3EcommerceProjectViewGroup(view, key).items;
  return Array.isArray(items) ? items.filter(Boolean) : [];
}

function v3EcommerceProjectViewHistory(view) {
  const group = v3EcommerceProjectViewGroup(view, "generated_and_review_history");
  return {
    delivered_outputs: Array.isArray(group.delivered_outputs) ? group.delivered_outputs.filter(Boolean) : [],
    review_withheld_outputs: Array.isArray(group.review_withheld_outputs) ? group.review_withheld_outputs.filter(Boolean) : [],
    failed_attempts: Array.isArray(group.failed_attempts) ? group.failed_attempts.filter(Boolean) : [],
  };
}

function v3EcommerceProjectReferenceGroups(project = v3State.currentProject) {
  const view = v3EcommerceProjectView(project);
  if (!view) return null;
  const original_inputs = v3EcommerceProjectViewItems(view, "original_product_inputs").map((item) => ({
    ...item,
    source_type: "uploaded",
    use_policy: "product",
    label: item.label || "原始商品图",
  }));
  const continuation_outputs = v3EcommerceProjectViewItems(view, "selected_continuation_directions").map((item) => ({
    ...item,
    source_type: "generated_selected",
    asset_ref_id: item.output_id || item.asset_ref_id,
    created_from_output_id: item.output_id,
    created_from_job_id: item.job_id,
    label: item.label || "已选成片方向",
    use_policy: "style",
  }));
  return { original_inputs, continuation_outputs };
}

function v3ProjectSourceLibraryEntries(project = v3State.currentProject) {
  if (project?.primary_template_id !== "ecommerce_template") return [];
  const library = project?.metadata?.ecommerce_product_truth_inputs || project?.metadata?.project_source_library;
  if (!library || typeof library !== "object" || library.schema_version !== "doc270_project_source_library_public_v1") return [];
  return Array.isArray(library.entries)
    ? library.entries.filter((entry) => entry && typeof entry === "object" && entry.association_reference_id)
    : [];
}

function renderV3ProjectSourceLibraryGroup(entries) {
  if (!entries.length || !els.v3UsefulReferenceBoard) return;
  const states = {
    ready_verified: "已验证",
    upload_not_ready: "需处理",
    upload_missing: "需处理",
    file_missing: "需处理",
    file_unreadable: "需处理",
    content_drift: "需处理",
    role_or_channel_invalid: "需处理",
  };
  const group = document.createElement("section");
  group.className = "v3-project-reference-group project_source_library";
  group.innerHTML = `
    <div class="v3-project-reference-group-head">
      <div>
        <strong>项目原始素材</strong>
        <p>当前项目上传的原图目录；人物资产、已选延续方向和历史记录保持分开。</p>
      </div>
      <span>${entries.length} 张</span>
    </div>
    <div class="v3-project-reference-group-grid"></div>
  `;
  const grid = group.querySelector(".v3-project-reference-group-grid");
  entries.forEach((entry, index) => {
    const available = entry.availability_state === "ready_verified";
    const tile = document.createElement("article");
    tile.className = "v3-useful-reference-tile v3-source-library-tile";
    tile.dataset.v3SourceLibraryAssociation = String(entry.association_reference_id);
    tile.innerHTML = `
      <div class="v3-reference-placeholder">原图</div>
      <div>
        <span class="v3-reference-origin">${available ? "已验证原始素材" : "原始素材需处理"}</span>
        <strong>${escapeHtml(entry.label || `项目原始素材 ${index + 1}`)}</strong>
        <p>${escapeHtml(states[entry.availability_state] || "需处理")}</p>
      </div>
    `;
    grid?.appendChild(tile);
  });
  els.v3UsefulReferenceBoard.appendChild(group);
}

function v3ProjectCurrentOperation(project = v3State.currentProject) {
  const operation = project?.metadata?.current_operation;
  return operation && typeof operation === "object" ? operation : null;
}

function v3ProjectPlanningOperation(project = v3State.currentProject) {
  const operation = v3ProjectCurrentOperation(project);
  return ["planning", "planning_failed"].includes(String(operation?.state || "").trim().toLowerCase())
    ? operation
    : null;
}

function v3PlanningFailureMessage(operation) {
  const code = String(operation?.failure_code || "").trim().toLowerCase();
  const sourceMessage = globalThis.AlchemyReceipts?.sourcePlanningMessage?.(code);
  if (sourceMessage) return sourceMessage;
  if (code === "remote_brain_unavailable" || code === "remote_provider_unavailable" || code === "remote_provider_error") {
    return "共享创意大脑暂时不可用，图像请求尚未发送。项目已保留，请稍后重试。";
  }
  if (code === "remote_brain_unauthorized") {
    return "共享创意大脑连接未通过认证，图像请求尚未发送。请检查运行配置后再试。";
  }
  if (code === "remote_creative_brain_prompt_signoff_unavailable" || code === "remote_prompt_signoff_unavailable") {
    return "规划服务未能完成生图提示词。尚未发送生图请求，项目已保留，请稍后重试。";
  }
  if (code === "remote_contract_invalid" || code === "remote_creative_brain_prompt_signoff_invalid") {
    return "共享创意规划没有返回可用的正式方案，图像请求尚未发送。项目已保留，请稍后重试。";
  }
  if (code === "planning_job_blocked") {
    return "本次规划已安全停止，图像请求尚未发送。项目已保留，请检查需求后再试。";
  }
  return "规划已在图像请求发送前停止，尚未发送图像请求。";
}

function v3EcommerceCurrentOperation(project = v3State.currentProject, job = v3State.currentJob) {
  const projectOperation = v3ProjectCurrentOperation(project);
  const jobOperation = job?.metadata?.current_operation;
  const isTerminal = (operation) => (
    operation
      && typeof operation === "object"
      && operation.terminal === true
      && operation.pending === false
  );
  if (isTerminal(projectOperation)) return projectOperation;
  if (isTerminal(jobOperation)) return jobOperation;
  return projectOperation || (jobOperation && typeof jobOperation === "object" ? jobOperation : null);
}

function v3EcommerceReviewWithheldFinalizationOperation(project = v3State.currentProject, job = v3State.currentJob) {
  const operation = v3EcommerceCurrentOperation(project, job);
  return v3ScenarioForTemplate(v3ProjectTemplateId(project)) === "ecommerce"
    && operation?.state === "review_withheld_finalization_failed"
    && operation?.terminal === true
    && operation?.pending === false;
}

function v3EcommerceDeliveryRouteUnavailableOperation(project = v3State.currentProject, job = v3State.currentJob) {
  const operation = v3EcommerceCurrentOperation(project, job);
  return v3ScenarioForTemplate(v3ProjectTemplateId(project)) === "ecommerce"
    && operation?.state === "delivery_route_unavailable"
    && operation?.terminal === true
    && operation?.pending === false;
}

function v3EcommerceAmbiguousProviderRequestHoldOperation(project = v3State.currentProject, job = v3State.currentJob) {
  const operation = v3EcommerceCurrentOperation(project, job);
  return v3ScenarioForTemplate(v3ProjectTemplateId(project)) === "ecommerce"
    && operation?.state === "ambiguous_provider_request_hold"
    && operation?.terminal === true
    && operation?.pending === false;
}

function v3FaceIntegrityReviewWithheldOperation(project = v3State.currentProject, job = v3State.currentJob) {
  const operation = v3EcommerceCurrentOperation(project, job);
  return operation?.state === "review_withheld_face_integrity"
    && operation?.terminal === true
    && operation?.pending === false;
}

function settleV3FaceIntegrityReviewWithheld(project = v3State.currentProject, job = v3State.currentJob) {
  if (!v3FaceIntegrityReviewWithheldOperation(project, job)) return false;
  clearV3Progress();
  v3State.progressStageKey = null;
  v3State.loading = false;
  if (els.v3CreateJobBtn) {
    els.v3CreateJobBtn.textContent = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative").createLabel;
  }
  return true;
}

function v3LegacyContinuationReference(ref) {
  return {
    reference_id: ref.output_ref_id,
    source_type: "generated_selected",
    asset_ref_id: v3OutputRefIdentity(ref),
    preview_url: ref.thumbnail_url || ref.preview_url,
    label: "已选成片方向",
    user_note: ref.selection_reason,
    use_policy: "style",
    created_from_job_id: ref.job_id,
    created_from_output_id: ref.output_id || v3OutputRefIdentity(ref),
    _legacyOutputRef: ref,
  };
}

function v3ProjectReferenceGroups(project = v3State.currentProject) {
  const ecommerceGroups = v3EcommerceProjectReferenceGroups(project);
  if (ecommerceGroups) return ecommerceGroups;
  const original_inputs = [];
  const continuation_outputs = [];
  const continuation_ids = new Set();
  const uploaded_product_digests = new Set();

  v3ActiveProjectReferences(project).forEach((ref) => {
    if (v3ReferenceSourceType(ref) === "generated_selected") {
      const identity = v3ReferenceContinuationIdentity(ref);
      if (identity) continuation_ids.add(identity);
      continuation_outputs.push(ref);
      return;
    }
    const contentDigest = v3ReferenceContentDigest(ref);
    if (v3UploadedProductReference(ref) && contentDigest) {
      if (uploaded_product_digests.has(contentDigest)) return;
      uploaded_product_digests.add(contentDigest);
    }
    original_inputs.push(ref);
  });

  v3SelectedOutputRefs(project).forEach((ref) => {
    const identity = v3OutputRefIdentity(ref);
    if (!identity || continuation_ids.has(identity)) return;
    continuation_outputs.push(v3LegacyContinuationReference(ref));
    continuation_ids.add(identity);
  });

  return { original_inputs, continuation_outputs };
}

function v3UsefulReferenceItems(project = v3State.currentProject) {
  const ecommerceGroups = v3EcommerceProjectReferenceGroups(project);
  if (ecommerceGroups) return [...ecommerceGroups.original_inputs, ...ecommerceGroups.continuation_outputs];
  const activeReferences = v3ActiveProjectReferences(project);
  if (activeReferences.length) return activeReferences;
  return v3SelectedOutputRefs(project).map(v3LegacyContinuationReference);
}

function v3ReferenceImageCandidates(ref) {
  return uniqueNonEmpty([
    ref?.preview_url,
    ref?.thumbnail_url,
    ref?.download_url,
    ref?._legacyOutputRef?.thumbnail_url,
    ref?._legacyOutputRef?.preview_url,
  ]).map(v3MediaUrl);
}

function v3ProjectAutoIdentityAnchor(project = v3State.currentProject) {
  const anchor = project?.metadata?.doc73_auto_identity_anchor;
  if (!anchor || typeof anchor !== "object" || !String(anchor.output_id || "").trim()) return null;
  return anchor;
}

function v3CurrentJobImageItems(job = v3State.currentJob) {
  if (!job) return [];
  if (v3FailureArtifactExpired(job)) return [];
  const candidates = Array.isArray(job.candidates) ? job.candidates : [];
  const assets = Array.isArray(job.asset_series) ? job.asset_series : [];
  const source = candidates.length ? candidates : assets;
  const persisted = v3ProjectOutputsForJob(job?.job_id);
  if (!v3JobDeliverySettled(job) && !persisted.length) return [];
  const deliveryItems = v3AuthoritativeJobDeliveryItems(source, persisted);
  const visible = deliveryItems
    .map((item, index) => ({ ...item, _v3Index: index, _v3Source: "current_job" }))
    .filter((item) => v3OutputVisibleInProject(item) && (v3OutputImageCandidates(item).length || job.status === "generated"))
    .sort((a, b) => v3ReviewRank(a, job) - v3ReviewRank(b, job));
  return v3DeliveryDisplayItems(visible);
}

function v3AuthoritativeJobDeliveryItems(rawItems, persistedItems) {
  const persisted = Array.isArray(persistedItems) ? persistedItems : [];
  return persisted.length
    ? persisted
    : (Array.isArray(rawItems) ? rawItems : []);
}

function v3ReviewCertification(job = v3State.currentJob) {
  const certification = job?.metadata?.review_certification;
  if (!certification || typeof certification !== "object") return null;
  return certification.scenario_id === "photography" ? certification : null;
}

function v3FinalDeliveryProjection(job = v3State.currentJob) {
  const projection = job?.metadata?.final_delivery;
  return projection && typeof projection === "object" ? projection : null;
}

function v3JobDeliveryWithheld(job = v3State.currentJob) {
  if (job?.metadata?.image_billing?.status === "pending") return false;
  const certification = v3ReviewCertification(job);
  if (certification?.final_delivery_withheld) return true;
  if (job?.metadata?.specialized_execution_summary?.final_delivery_withheld) return true;
  const projection = v3FinalDeliveryProjection(job);
  return Boolean(
    projection?.delivery_gate_applies === true
      && projection?.automatic_delivery_available !== true,
  );
}

function v3JobFinalDeliveryReviewLines(job = v3State.currentJob) {
  const projection = v3FinalDeliveryProjection(job);
  const projectionSummary = Array.isArray(projection?.user_visible_summary)
    ? projection.user_visible_summary
    : [];
  const retrySummary = job?.metadata?.visual_auto_retry || {};
  const executedCount = Number(retrySummary.executed_count || 0);
  const maxAttempts = Number(retrySummary.max_attempts || 0);
  const retryLine = maxAttempts > 0 && executedCount >= maxAttempts
    ? "自动精修次数已用完，系统没有继续重复提交。"
    : "";
  return uniqueNonEmpty([
    ...projectionSummary,
    ...v3PostGenerationReviewLines(job),
    retryLine,
  ]).slice(0, 5);
}

function v3UniversalReviewHoldKind(job = v3State.currentJob) {
  const review = v3PostGenerationReview(job);
  if (review?.quality_failure === true) return "quality_failure";
  if (
    review?.review_reason === "evidence_incomplete"
    || review?.evidence_state === "incomplete"
  ) return "evidence_incomplete";
  if (
    review?.quality_assessment === "needs_manual_review"
    || review?.review_reason === "review_uncertain"
  ) return "review_uncertain";
  return "";
}

function v3JobFinalDeliveryHoldLabel(job = v3State.currentJob) {
  const kind = v3UniversalReviewHoldKind(job);
  if (kind === "evidence_incomplete") return "审核证据需确认";
  if (kind === "review_uncertain") return "自动审核需确认";
  if (kind === "quality_failure") return "视觉问题需处理";
  return "自动审查未通过";
}

function v3JobFinalDeliveryNotice(job = v3State.currentJob) {
  const lines = v3JobFinalDeliveryReviewLines(job);
  const kind = v3UniversalReviewHoldKind(job);
  if (kind === "evidence_incomplete") {
    return lines.length
      ? `图片已经生成，但自动交付所需的审核证据不完整，尚未证明图片质量不合格。${lines[0]} 项目记录已保留，可以查看复核图并人工确认。`
      : "图片已经生成，但自动交付所需的审核证据不完整，尚未证明图片质量不合格。项目记录已保留，可以查看复核图并人工确认。";
  }
  if (kind === "review_uncertain") {
    return lines.length
      ? `图片已经生成，但自动审核暂时无法可靠判定。${lines[0]} 项目记录已保留，可以查看复核图并人工确认。`
      : "图片已经生成，但自动审核暂时无法可靠判定。项目记录已保留，可以查看复核图并人工确认。";
  }
  if (kind === "quality_failure") {
    return lines.length
      ? `图片已经生成，但自动审核发现需要处理的视觉问题。${lines[0]} 项目记录已保留，可以查看复核图或修改需求后重新生成。`
      : "图片已经生成，但自动审核发现需要处理的视觉问题。项目记录已保留，可以查看复核图或修改需求后重新生成。";
  }
  return lines.length
    ? `图片已经生成，但自动质量审查未通过。${lines[0]} 项目记录已保留，可以查看复核图、修改需求后重新生成。`
    : "图片已经生成，但自动质量审查未通过。项目记录已保留，可以查看复核图、修改需求后重新生成。";
}

function v3JobHasTerminalOutcome(job = v3State.currentJob) {
  const status = String(job?.status || "").trim().toLowerCase();
  if (["blocked", "failed", "not_found"].includes(status)) return true;
  if (!["generated", "selected"].includes(status)) return false;
  return !v3JobAwaitingFinalDelivery(job);
}

function v3ReviewOnlyJobImageItems(job = v3State.currentJob) {
  if (!job || v3FailureArtifactExpired(job)) return [];
  const candidates = Array.isArray(job.candidates) ? job.candidates : [];
  const assets = Array.isArray(job.asset_series) ? job.asset_series : [];
  const reviewOutputIds = v3ReviewOutputIdSet("review_output_ids", job);
  const projectReviewItems = v3StoredProjectReviewOutputItems()
    .filter((item) => {
      const itemJobId = String(item?.job_id || item?.metadata?.job_id || item?.related_job_id || "").trim();
      return itemJobId === String(job.job_id || "").trim()
        || (!itemJobId && reviewOutputIds.has(v3OutputItemIdentity(item)));
    });
  const source = mergeV3ReviewImageSources(projectReviewItems, candidates, assets);
  return source
    .map((item, index) => ({ ...item, _v3Index: index, _v3Source: "review_only" }))
    .filter((item) => {
      const identity = v3OutputItemIdentity(item);
      const metadata = item?.metadata && typeof item.metadata === "object" ? item.metadata : {};
      const selectionState = item?.selection_state || v3ProjectOutputStateMap().get(identity);
      const deliveryState = String(item?.delivery_state || metadata.delivery_state || "").trim().toLowerCase();
      const reviewOnly = item?.review_only === true
        || metadata.review_only === true
        || reviewOutputIds.has(identity);
      const attempt = Number.parseInt(String(item?.delivery_attempt_index ?? metadata.delivery_attempt_index ?? ""), 10);
      const finalAttempt = Number.parseInt(String(item?.delivery_final_attempt_index ?? metadata.delivery_final_attempt_index ?? ""), 10);
      const attemptBoundToFinal = Number.isFinite(attempt) && Number.isFinite(finalAttempt)
        ? attempt === finalAttempt
        : reviewOutputIds.has(identity);
      return (
        reviewOnly
        // A review hold may select an earlier attempt while the formal
        // delivery set is empty. Its explicit review IDs own this surface.
        && (reviewOutputIds.has(identity) || (
          deliveryState !== "superseded"
          && metadata.retry_superseded !== true
          && item?.retry_superseded !== true
          && attemptBoundToFinal
        ))
        && v3OutputImageCandidates(item).length > 0
        && selectionState !== "rejected"
      );
    })
    .sort((a, b) => v3ReviewRank(a, job) - v3ReviewRank(b, job));
}

function appendV3ReviewOnlyResultCards(board, items, { job, startIndex = 0 } = {}) {
  (Array.isArray(items) ? items : []).forEach((item, index) => {
    const card = document.createElement("article");
    const title = `复核图 ${startIndex + index + 1}`;
    const imageCandidates = v3OutputImageCandidates(item);
    const downloadUrl = v3OutputDownloadUrl(item);
    card.className = "v3-result-card v3-review-only-card";
    card.innerHTML = `
      <div class="v3-image-frame">
        <button class="v3-result-preview" type="button" data-v3-review-preview aria-label="预览 ${escapeHtml(title)}"><img alt="${escapeHtml(title)}" loading="eager" /></button>
        <div class="v3-image-caption">
          <strong>${escapeHtml(title)}</strong>
          ${v3CardReview(item)}
        </div>
      </div>
      <div class="v3-result-meta">
        <span class="v3-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, job))}</span>
        ${downloadUrl ? `<button class="v3-result-download" type="button" data-v3-download-url="${escapeHtml(v3MediaUrl(downloadUrl))}">下载复核图</button>` : ""}
      </div>
    `;
    const image = card.querySelector(".v3-result-preview img");
    if (image) bindV3ImageWithFallback(image, imageCandidates, { emptyAlt: "复核图暂时无法加载", detailBound: true });
    card.querySelector("[data-v3-review-preview]")?.addEventListener("click", () => {
      openV3OutputLightbox(item, {
        title,
        meta: `${v3ScenarioLabel(job?.scenario?.scenario_id)} - 仅供复核`,
      });
    });
    board.appendChild(card);
  });
}

function v3CardReview(item) {
  return `
    <details class="v3-card-review">
      <summary aria-label="仅供复核，查看审核原因" title="仅供复核 · 未进入正式交付">
        <span>仅供复核</span><span>原因</span>
      </summary>
      <div class="v3-review-copy v3-review-reasons" tabindex="0" role="region" aria-label="查看审核原因">${escapeHtml(v3ProjectReviewReason(item))}</div>
    </details>
  `;
}

function mergeV3ReviewImageSources(...sources) {
  const merged = [];
  const scopedValue = (item, fields) => {
    const metadata = item?.metadata && typeof item.metadata === "object" ? item.metadata : {};
    const values = [...new Set(fields.flatMap((field) => [item?.[field], metadata[field]])
      .map((value) => String(value || "").trim()).filter(Boolean))];
    return { consistent: values.length <= 1, value: values[0] || "" };
  };
  const sameScope = (left, right) => {
    const leftJob = scopedValue(left, ["job_id", "related_job_id"]);
    const rightJob = scopedValue(right, ["job_id", "related_job_id"]);
    const leftProject = scopedValue(left, ["project_id"]);
    const rightProject = scopedValue(right, ["project_id"]);
    return leftJob.consistent && rightJob.consistent
      && leftProject.consistent && rightProject.consistent
      && (!leftJob.value || !rightJob.value || leftJob.value === rightJob.value)
      && (!leftProject.value || !rightProject.value || leftProject.value === rightProject.value);
  };
  const sameImage = (left, right) => {
    if (!sameScope(left, right)) return false;
    const leftOutput = scopedValue(left, ["output_id"]);
    const rightOutput = scopedValue(right, ["output_id"]);
    const leftCandidate = scopedValue(left, ["candidate_id"]);
    const rightCandidate = scopedValue(right, ["candidate_id"]);
    const leftOutputRef = scopedValue(left, ["output_ref_id"]);
    const rightOutputRef = scopedValue(right, ["output_ref_id"]);
    if (![leftOutput, rightOutput, leftCandidate, rightCandidate, leftOutputRef, rightOutputRef].every((value) => value.consistent)) return false;
    const leftOutputId = leftOutput.value;
    const rightOutputId = rightOutput.value;
    if (leftOutputId && rightOutputId) return leftOutputId === rightOutputId;
    const leftCandidateId = leftCandidate.value;
    const rightCandidateId = rightCandidate.value;
    if (leftCandidateId && rightCandidateId) return leftCandidateId === rightCandidateId;
    const leftOutputRefId = leftOutputRef.value;
    const rightOutputRefId = rightOutputRef.value;
    return Boolean(leftOutputRefId && rightOutputRefId && leftOutputRefId === rightOutputRefId);
  };
  const mergeSameImage = (existing, incoming) => {
    const mergedItem = { ...existing };
    const fillFields = ["output_id", "candidate_id", "asset_id", "output_ref_id", "job_id", "project_id", "related_job_id", "review_reason", "review_status", "delivery_state"];
    for (const field of fillFields) {
      if (!String(mergedItem[field] || "").trim() && String(incoming?.[field] || "").trim()) mergedItem[field] = incoming[field];
    }
    for (const field of ["thumbnail_url", "preview_url", "download_url", "url", "preview_uri"]) {
      const currentUrl = mergedItem[field] || mergedItem.metadata?.[field];
      const incomingUrl = incoming?.[field] || incoming?.metadata?.[field];
      if (!currentUrl && incomingUrl) mergedItem[field] = incomingUrl;
    }
    const metadata = { ...(incoming?.metadata || {}), ...(existing?.metadata || {}) };
    for (const [key, value] of Object.entries(incoming?.metadata || {})) {
      if ((metadata[key] == null || metadata[key] === "") && value != null && value !== "") metadata[key] = value;
    }
    mergedItem.metadata = metadata;
    return mergedItem;
  };
  for (const item of sources.flat()) {
    if (!item || typeof item !== "object") continue;
    const existingIndex = merged.findIndex((existing) => sameImage(existing, item));
    if (existingIndex < 0) {
      merged.push(item);
      continue;
    }
    merged[existingIndex] = mergeSameImage(merged[existingIndex], item);
  }
  return merged;
}

function v3ReviewCertificationModes(certification) {
  const roles = Array.isArray(certification?.roles) ? certification.roles : [];
  const modes = roles
    .map((role) => String(role?.review_mode || "").trim())
    .filter(Boolean);
  return [...new Set(modes)].join(" / ") || "unknown";
}

function v3ReviewCertificationLabel(certification) {
  const state = String(certification?.state || "blocked");
  if (state === "certified") return "真实像素审查已认证";
  if (state === "manual_confirmation_required") return "需要人工确认";
  return "真实像素审查未自动认证";
}

function v3ReviewCertificationNotice(certification) {
  const label = v3ReviewCertificationLabel(certification);
  const modes = v3ReviewCertificationModes(certification);
  if (String(certification?.state || "") === "manual_confirmation_required") {
    return `${label}（${modes}）。本次不计入自动验收通过，也不会作为最终交付。`;
  }
  if (String(certification?.state || "") === "certified") {
    return `${label}（${modes}）。该结果可作为摄影任务的最终交付。`;
  }
  return `${label}（${modes}）。像素仅保留在过程历史中，未作为最终交付。`;
}

function v3JobDeliverySettled(job) {
  const status = String(job?.status || "");
  return (status === "generated" || status === "selected")
    && !v3JobAwaitingFinalDelivery(job) && !v3JobDeliveryWithheld(job);
}

function v3CurrentJobRealImageItems(job = v3State.currentJob) {
  return v3CurrentJobImageItems(job).filter((item) => v3OutputImageCandidates(item).length > 0);
}

function v3JobVisibleImageCount(job = v3State.currentJob) {
  return v3CurrentJobRealImageItems(job).length;
}

function v3ExpectedImageCountValue(value) {
  const number = Number.parseInt(String(value ?? ""), 10);
  if (!Number.isFinite(number) || number <= 0) return null;
  return number;
}

function v3ExpectedImageCountForJob(job = v3State.currentJob, explicitCount = null) {
  const metadata = job?.metadata || {};
  const scenarioParameters = metadata.scenario_parameters || {};
  const providerMetadata = metadata.provider_metadata || {};
  const projectOutputs = Array.isArray(metadata.project_outputs) ? metadata.project_outputs : [];
  const firstOutputMetadata = projectOutputs[0]?.metadata || {};
  return (
    v3ExpectedImageCountValue(explicitCount) ||
    v3ExpectedImageCountValue(metadata.requested_image_count) ||
    v3ExpectedImageCountValue(scenarioParameters.requested_image_count) ||
    v3ExpectedImageCountValue(providerMetadata.requested_image_count) ||
    v3ExpectedImageCountValue(firstOutputMetadata.requested_image_count) ||
    1
  );
}

function v3JobHasExpectedVisibleImages(job = v3State.currentJob, expectedCount = null) {
  return v3JobVisibleImageCount(job) >= v3ExpectedImageCountForJob(job, expectedCount);
}

function v3JobHasRecoverablePartialDelivery(job = v3State.currentJob, expectedCount = null) {
  if (!job || !v3JobDeliverySettled(job)) return false;
  const visibleCount = v3JobVisibleImageCount(job);
  if (visibleCount <= 0) return false;
  const metadata = job?.metadata || {};
  const finalDelivery = v3FinalDeliveryProjection(job);
  const finalDeliveryOutputCount = Number(finalDelivery?.final_delivery_output_count || 0);
  const formallyPartial = Boolean(
    finalDelivery?.partial_delivery === true
      && finalDelivery?.automatic_delivery_available === true
      && Number.isFinite(finalDeliveryOutputCount)
      && finalDeliveryOutputCount > 0,
  );
  if (formallyPartial) return true;
  const expectedVisibleCount = v3ExpectedImageCountForJob(job, expectedCount);
  if (visibleCount >= expectedVisibleCount) return false;
  const partialRecovery = metadata.partial_generation_recovery;
  return Boolean(
    (partialRecovery && typeof partialRecovery === "object" && partialRecovery.status === "partial_output_preserved")
    || metadata.restored_from_output_store
    || metadata.recovered_from_project_outputs
  );
}

function v3StoredProjectOutputItems(project = v3State.currentProject) {
  const projectId = project?.project_id || "";
  return Array.isArray(v3State.projectOutputs)
    ? v3State.projectOutputs
        .filter((item) => {
          const itemProjectId = item?.project_id || item?.metadata?.project_id || "";
          return (!projectId || itemProjectId === projectId) && !v3FailureArtifactExpired(item);
        })
        .map((item, index) => ({ ...item, _v3Index: index, _v3Source: "project_output" }))
    : [];
}

function v3StoredProjectReviewOutputItems(project = v3State.currentProject) {
  const projectId = project?.project_id || "";
  return Array.isArray(v3State.projectReviewOutputs)
    ? v3State.projectReviewOutputs
        .filter((item) => projectId && String(item?.project_id || item?.metadata?.project_id || "") === String(projectId))
        .filter((item) => !v3FailureArtifactExpired(item))
        .map((item, index) => ({ ...item, _v3Index: index, _v3Source: "project_review_output" }))
    : [];
}

function v3ProjectOutputsForJob(jobId, project = v3State.currentProject) {
  const targetJobId = String(jobId || "").trim();
  if (!targetJobId) return [];
  const items = v3StoredProjectOutputItems(project).filter((item) => {
    const metadata = item?.metadata || {};
    return item?.job_id === targetJobId || metadata.job_id === targetJobId || item?.related_job_id === targetJobId;
  });
  return v3DeliveryDisplayItems(items);
}

function v3RecoveredJobFromProjectOutputs(jobId, baseJob = v3State.currentJob, { allowPartial = false } = {}) {
  if (["pending", "blocked"].includes(baseJob?.metadata?.image_billing?.status)) return null;
  const baseStatus = String(baseJob?.status || "").trim();
  if (baseJob && !v3JobDeliverySettled(baseJob)) {
    if (!allowPartial || !["blocked", "failed", "not_found"].includes(baseStatus)) return null;
  }
  const outputs = v3ProjectOutputsForJob(jobId);
  if (!outputs.length) return null;
  const visibleCount = outputs.length;
  const expectedCount = v3ExpectedImageCountForJob(baseJob || {});
  const partialRecovery = allowPartial && visibleCount < expectedCount;
  const missingCount = partialRecovery ? Math.max(0, expectedCount - visibleCount) : 0;
  return {
    ...(baseJob || {}),
    job_id: jobId,
    status: "generated",
    candidates: outputs,
    asset_series: outputs,
    metadata: {
      ...(baseJob?.metadata || {}),
      recovered_from_project_outputs: true,
      ...(partialRecovery
        ? {
            partial_generation_recovery: {
              status: "partial_output_preserved",
              source_record_status: baseStatus || "blocked",
              requested_image_count: expectedCount,
              delivered_output_count: visibleCount,
              missing_output_count: missingCount,
              remaining_roles_failed: true,
              append_only_history_preserved: true,
            },
          }
        : {}),
      project_outputs: outputs,
    },
    warnings: partialRecovery
      ? [
          ...new Set([
            ...(Array.isArray(baseJob?.warnings) ? baseJob.warnings : []),
            "A generated image was preserved after a later set role failed; it is available as a recoverable partial result.",
          ]),
        ]
      : baseJob?.warnings,
  };
}

function v3RecoveredLatestVisibleProjectOutputs(project = v3State.currentProject, baseJob = v3State.currentJob) {
  if (baseJob && !v3JobDeliverySettled(baseJob)) return null;
  const visibleOutputs = v3StoredProjectOutputItems(project).filter((item) => v3OutputVisibleInProject(item, project));
  const latestJobId = v3LatestProjectJobId(project) || baseJob?.job_id || "";
  const latestJobOutputs = latestJobId
    ? visibleOutputs.filter((item) => {
        const metadata = item?.metadata || {};
        return item?.job_id === latestJobId || metadata.job_id === latestJobId || item?.related_job_id === latestJobId;
      })
    : [];
  const outputs = v3DeliveryDisplayItems(latestJobOutputs.length ? latestJobOutputs : visibleOutputs);
  if (!outputs.length) return null;
  const inferredJobId =
    outputs.find((item) => item?.job_id || item?.metadata?.job_id || item?.related_job_id)?.job_id ||
    outputs.find((item) => item?.metadata?.job_id)?.metadata?.job_id ||
    outputs.find((item) => item?.related_job_id)?.related_job_id ||
    v3LatestProjectJobId(project) ||
    baseJob?.job_id ||
    "";
  return {
    ...(baseJob || {}),
    job_id: inferredJobId,
    status: "generated",
    candidates: outputs,
    asset_series: outputs,
    metadata: {
      ...(baseJob?.metadata || {}),
      recovered_from_project_outputs: true,
      recovered_without_exact_job_match: true,
      project_outputs: outputs,
    },
  };
}

function syncV3CurrentJobFromProjectOutputs({ preferLatest = false } = {}) {
  const baseJob = v3State.currentJob;
  const jobId = baseJob?.job_id || (preferLatest ? v3LatestProjectJobId(v3State.currentProject) : "");
  const baseStatus = String(baseJob?.status || "").trim();
  const allowPartial = ["blocked", "failed", "not_found"].includes(baseStatus);
  const recovered =
    (jobId ? v3RecoveredJobFromProjectOutputs(jobId, baseJob, { allowPartial }) : null) ||
    (preferLatest ? v3RecoveredLatestVisibleProjectOutputs(v3State.currentProject, baseJob) : null);
  if (!recovered) return false;
  if (v3JobVisibleImageCount(recovered) <= v3JobVisibleImageCount(baseJob)) return false;
  v3State.currentJob = recovered;
  v3State.selectedResult = null;
  return true;
}

function v3OutputVisibleInProject(item, project = v3State.currentProject) {
  const state = item?.selection_state || v3ProjectOutputStateMap(project).get(v3OutputItemIdentity(item));
  if (state === "unselected" || state === "rejected") return false;
  if (!v3CanonicalFinalDelivery(item)) return false;
  const identity = v3OutputItemIdentity(item);
  return !v3ReviewOutputIdSet("hidden_output_ids").has(identity);
}

function v3OutputDeliveryState(item) {
  const state = item?.delivery_state || item?.metadata?.delivery_state || "";
  return String(state || "final_delivery").trim() || "final_delivery";
}

function v3DedupeOutputItems(items) {
  const seen = new Set();
  return (Array.isArray(items) ? items : []).filter((item) => {
    const identity = String(v3OutputItemIdentity(item) || "").trim();
    if (!identity) return true;
    if (seen.has(identity)) return false;
    seen.add(identity);
    return true;
  });
}

function v3DeliveryDisplayItems(items) {
  const list = v3DedupeOutputItems(items);
  const finals = list.filter((item) => v3CanonicalFinalDelivery(item));
  return finals;
}

function v3CanonicalFinalDelivery(item) {
  if (!item || item?._v3Source === "selected_ref") return false;
  const sourceType = String(item?.source_type || item?.metadata?.source_type || "").trim().toLowerCase();
  if (sourceType === "selected_output" || sourceType === "generated_selected") return false;
  if (v3OutputDeliveryState(item) !== "final_delivery") return false;
  return v3OutputImageCandidates(item).length > 0;
}

function v3PostGenerationReview(job = v3State.currentJob) {
  const metadata = job?.metadata || {};
  return metadata.post_generation_review || metadata.post_generation_review_package || {};
}

function v3ReviewOutputIdSet(key, job = v3State.currentJob) {
  const review = v3PostGenerationReview(job);
  const ids = Array.isArray(review?.[key]) ? review[key] : [];
  return new Set(ids.map((item) => String(item || "").trim()).filter(Boolean));
}

function v3ReviewRank(item, job = v3State.currentJob) {
  const identity = v3OutputItemIdentity(item);
  const recommended = v3ReviewOutputIdSet("recommended_output_ids", job);
  if (recommended.has(identity)) return 0;
  if (item?.metadata?.visual_auto_retry_output) return 1;
  return 2;
}

function v3AllProjectImageItems(project = v3State.currentProject) {
  const merged = [];
  const seen = new Set();
  const push = (item, source) => {
    if (!item || !v3OutputVisibleInProject(item, project)) return;
    const identity = v3OutputItemIdentity(item) || `${source}_${merged.length}`;
    if (seen.has(identity)) return;
    seen.add(identity);
    merged.push({ ...item, _v3Source: source, _v3Index: merged.length });
  };
  v3StoredProjectOutputItems(project).forEach((item) => push(item, "project_output"));
  v3CurrentJobImageItems().forEach((item) => push(item, "current_job"));
  return v3DeliveryDisplayItems(merged).sort((a, b) => (Date.parse(b?.created_at || "") || 0) - (Date.parse(a?.created_at || "") || 0));
}

function v3ProjectOutputReason(item) {
  const rawReason = item?.selection_reason || item?.recommendation || item?.purpose || item?.project_goal || "";
  const text = v3ShortText(rawReason, 64);
  if (!text || ["accept", "accepted", "approved", "pass", "passed", "ok", "true"].includes(text.toLowerCase())) {
    return "";
  }
  if (text.toLowerCase() === "manual_review") return "图片已生成，自动复核建议人工确认细节";
  if (["retry", "retry_recommended", "failed_after_retry"].includes(text.toLowerCase())) {
    return "图片已生成，系统保留了可复核的调整记录";
  }
  return text;
}

function v3ProjectOutputReviewNotice(item) {
  const metadata = item?.metadata || {};
  const certification = String(item?.certification_state || metadata.certification_state || "").trim();
  const mode = String(item?.review_mode || metadata.review_mode || "").trim();
  const suffix = mode ? `（${mode}）` : "";
  if (certification === "certified") return `真实像素审查已认证${suffix}`;
  if (certification === "manual_confirmation_required") return `需要人工确认${suffix}`;
  if (certification === "blocked") return `真实像素审查未自动认证${suffix}`;
  return "";
}

function v3ProjectReviewReason(item) {
  return String(
    item?.review_reason
      || item?.metadata?.review_reason
      || "这张图未进入正式交付，保留供复核。",
  ).trim();
}

function v3TimelineHasType(type) {
  return Array.isArray(v3State.projectTimeline) && v3State.projectTimeline.some((item) => item?.item_type === type);
}

function v3OutputItemIdentity(item) {
  const metadata = item?.metadata || {};
  return item?.output_id || metadata.output_id || item?.asset_id || item?.candidate_id || item?.output_ref_id || "";
}

function v3OutputItemCandidateId(item) {
  return item?.candidate_id || item?.metadata?.candidate_id || "";
}

function v3OutputItemAssetId(item) {
  return item?.asset_id || item?.metadata?.asset_id || "";
}

function v3IsOutputItemSelected(item, project = v3State.currentProject) {
  if (item?._v3Source === "selected_ref") return true;
  const identity = v3OutputItemIdentity(item);
  const selectedRefs = v3SelectedOutputRefs(project);
  return selectedRefs.some((ref) => {
    const values = [ref.output_id, ref.asset_id, ref.candidate_id, ref.output_ref_id].filter(Boolean);
    return values.includes(identity) || values.includes(item?.output_id) || values.includes(item?.candidate_id) || values.includes(item?.asset_id);
  });
}

function renderV3ProjectOutputBoard() {
  if (!els.v3ProjectOutputBoard) return;
  const project = v3State.currentProject;
  const currentJobId = v3State.currentJob?.job_id;
  const ecommerceProject = project?.primary_template_id === "ecommerce_template";
  const items = v3AllProjectImageItems(project);
  const reviewItems = v3StoredProjectReviewOutputItems(project);
  v3State.projectOutputItems = items;
  v3State.projectProcessOutputItems = reviewItems;
  releaseV3ImageBindingsWithin(els.v3ProjectOutputBoard);
  els.v3ProjectOutputBoard.innerHTML = "";
  els.v3ProjectOutputBoard.classList.toggle("empty-v3-list", !items.length && !reviewItems.length);
  if (!project) {
    els.v3ProjectOutputBoard.textContent = "打开项目后，这里会优先展示生成图片。";
    return;
  }
  if (!items.length && !reviewItems.length) {
    els.v3ProjectOutputBoard.textContent = "还没有交付图片。";
    return;
  }
  items.forEach((item, index) => {
    const urls = v3OutputImageCandidates(item);
    const itemJobId = item.job_id || item.metadata?.job_id || item.related_job_id;
    const eager = index === 0 || item._v3Source === "current_job" || Boolean(currentJobId && itemJobId === currentJobId);
    const anchorState = project?.metadata?.continuity_anchor;
    const isSelected = anchorState
      ? anchorState.state === "active" && anchorState.active_continuity_anchor?.output_id === item.output_id
      : v3IsOutputItemSelected(item, project);
    const title = `项目图片 ${index + 1}`;
    const reason = v3ProjectOutputReason(item);
    const reviewNotice = v3ProjectOutputReviewNotice(item);
    const downloadUrl = v3OutputDownloadUrl(item) || v3OutputFullImageUrl(item) || v3OutputPreviewImageUrl(item) || "";
    const card = document.createElement("article");
    card.className = `v3-project-output-tile${isSelected ? " selected" : ""}`;
    card.innerHTML = `
      <button class="v3-project-output-preview" type="button" data-v3-project-preview="${index}" aria-label="查看项目图片"><img alt="${escapeHtml(title)}" loading="${eager ? "eager" : "lazy"}" decoding="async" ${index === 0 ? "fetchpriority=\"high\" data-v3-project-first-preview=\"true\"" : ""} /></button>
      <div>
        <strong>${escapeHtml(title)}</strong>
        ${reason ? `<p>${escapeHtml(reason)}</p>` : ""}
      </div>
      <div class="v3-result-meta">
        <span class="v3-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, project))}</span>
        ${reviewNotice ? `<span>${escapeHtml(reviewNotice)}</span>` : ""}
      </div>
      <div class="v3-output-actions">
        ${isSelected
          ? '<span class="v3-output-direction">已设为延续方向</span>'
          : `<button type="button" data-v3-output-action="select" data-v3-output-index="${index}">设为延续方向</button>`}
        ${ecommerceProject
          ? `<button class="v3-output-remove" type="button" data-v3-output-action="remove_from_project" data-v3-output-index="${index}">从项目成果移除</button>`
          : `<details class="v3-card-menu">
            <summary class="button compact ghost">更多</summary>
            <div class="v3-card-menu-items">
              <button type="button" data-v3-output-action="prompt" data-v3-output-index="${index}">提示词</button>
              <button type="button" data-v3-output-action="remove_from_project" data-v3-output-index="${index}">从项目成果移除</button>
            </div>
          </details>`}
        ${downloadUrl ? `<button class="v3-result-download" type="button" data-v3-download-url="${escapeHtml(v3MediaUrl(downloadUrl))}">下载</button>` : ""}
      </div>
    `;
    const image = card.querySelector(".v3-project-output-preview img");
    if (image) bindV3ImageWithFallback(image, urls, { emptyAlt: "V3 project image unavailable", detailBound: true });
    const preview = card.querySelector(".v3-project-output-preview");
    if (preview) {
      preview.addEventListener("click", () => {
        openV3OutputLightbox(item, {
          title,
          meta: isSelected ? "已选为项目延续方向" : "项目生成图片",
        });
      });
    }
    const selectButton = card.querySelector('[data-v3-output-action="select"]');
    if (selectButton) window.AlchemyContinuity?.showPending(selectButton, project.project_id, String(item.output_id || ""));
    els.v3ProjectOutputBoard.appendChild(card);
  });
  if (reviewItems.length) {
    const details = document.createElement("details");
    details.className = "v3-review-output-details";
    details.open = true;
    details.innerHTML = `
      <summary>
        <span>复核记录 ${reviewItems.length} 张</span>
      </summary>
      <div class="v3-review-output-grid"></div>
    `;
    const grid = details.querySelector(".v3-review-output-grid");
    reviewItems.forEach((item, index) => {
      const title = `复核图 ${index + 1}`;
      const urls = v3OutputImageCandidates(item);
      const card = document.createElement("article");
      card.className = "v3-review-output-tile";
      card.innerHTML = `
        <div class="v3-image-frame">
          <button class="v3-process-output-tile" type="button" aria-label="查看${escapeHtml(title)}"><img alt="${escapeHtml(title)}" loading="lazy" /></button>
          <div class="v3-image-caption">
            <strong>${escapeHtml(title)}</strong>
            ${v3CardReview(item)}
          </div>
        </div>
        <span class="v3-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, project))}</span>
      `;
      const image = card.querySelector("img");
      if (image) bindV3ImageWithFallback(image, urls, { emptyAlt: "复核图暂时无法加载", detailBound: true });
      card.querySelector("button")?.addEventListener("click", () => {
        openV3OutputLightbox(item, {
          title,
          meta: "项目复核记录 - 不属于正式交付",
        });
      });
      grid?.appendChild(card);
    });
    els.v3ProjectOutputBoard.appendChild(details);
  }
}

async function handleV3ProjectOutputBoardClick(event) {
  const downloadButton = event.target.closest("[data-v3-download-url]");
  if (downloadButton) {
    event.preventDefault();
    await downloadV3Output(downloadButton.dataset.v3DownloadUrl, downloadButton);
    return;
  }
  const actionButton = event.target.closest("[data-v3-output-action]");
  if (!actionButton) return;
  const item = v3State.projectOutputItems[Number(actionButton.dataset.v3OutputIndex || 0)];
  if (!item) return;
  const action = actionButton.dataset.v3OutputAction;
  if (action === "prompt") {
    openV3OutputLightbox(item, {
      title: "项目图片提示词",
      meta: "这张图片的生成提示词",
      promptOpen: true,
    });
  } else if (action === "select") {
    await selectV3OutputItem(item, actionButton);
  } else if (action === "remove_from_project") {
    await removeV3OutputFromProject(item, actionButton);
  }
}

async function selectV3OutputItem(item, actionButton = null) {
  const projectId = v3State.currentProject?.project_id;
  const jobId = item?.job_id || v3State.currentJob?.job_id || v3LatestProjectJobId(v3State.currentProject);
  if (!projectId || !jobId) {
    updateV3Notice("还没有可选的生成图片。", "warning");
    return;
  }
  const selectedCandidateId = v3OutputItemCandidateId(item);
  const selectedAssetId = v3OutputItemAssetId(item);
  const project = v3State.currentProject;
  if (project?.metadata?.continuity_anchor && window.AlchemyContinuity) {
    const outputId = String(item?.output_id || "");
    if (!outputId || !jobId) return;
    await window.AlchemyContinuity.bind({
      project, request: (path, options) => request(`${v3ApiBase}${path}`, options),
      refresh: () => refreshV3CurrentProject({silent: true}),
      isCurrent: (id) => v3State.currentProject?.project_id === id,
      notify: (text, tone) => updateV3Notice(text, tone),
    }, {output_id: outputId, job_id: jobId}, actionButton);
    return;
  }
  try {
    setV3Busy(true, "正在设为延续方向...");
    const selected = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/jobs/${encodeURIComponent(jobId)}/select`, {
      method: "POST",
      body: {
        selected_candidate_id: selectedCandidateId || null,
        selected_asset_id: selectedCandidateId ? null : selectedAssetId || null,
        apply_memory_update: false,
        metadata: { frontend_surface: "commercial_v3_project_mode", selected_from: "image_card" },
      },
    });
    v3State.selectedResult = selected;
    v3State.activeProjectStep = "compose";
    if (selected.project) v3State.currentProject = selected.project;
    if (selected.job_status) v3State.currentJob = selected.job_status;
    syncV3ProjectOutputsFromPayload(selected);
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    await loadV3ProjectOutputs({ silent: true, force: true });
    renderV3Job(v3State.currentJob);
    renderV3ProjectDetail();
    if (els.v3ProjectSubpage && !els.v3ProjectSubpage.hidden) {
      openV3ProjectSubpage("compose");
    }
    updateV3Notice("已设为主图。后续会沿用允许继承的画面方向，原始参考图和人物资产仍然优先。", "success");
  } catch (error) {
    updateV3Notice(`选中失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

async function removeV3OutputFromProject(item, actionButton = null) {
  const projectId = v3State.currentProject?.project_id;
  const outputId = v3OutputItemIdentity(item);
  if (!projectId || !outputId) {
    updateV3Notice("这张图暂时没有可移除的记录。", "warning");
    return;
  }
  const confirmationText = "从当前项目成果中移除这张图？\n\n它不会删除服务器中的图片文件或项目历史，只会停止把这张图作为当前项目成果和后续生成方向。";
  const ok = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!ok) return;
  const originalButtonContent = actionButton?.innerHTML || "";
  try {
    if (actionButton) {
      actionButton.disabled = true;
      actionButton.setAttribute("aria-busy", "true");
      actionButton.innerHTML = '<span class="v3-continuity-loading-spinner" aria-hidden="true"></span><span class="v3-continuity-loading-label">正在移除</span>';
    }
    setV3Busy(true, "正在从项目成果中移除...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/unselect`, {
      method: "POST",
      body: {
        plain_text: "用户从当前项目成果中移除了这张图。",
        metadata: { frontend_surface: "commercial_v3_project_mode", removed_from: "image_card" },
      },
    });
    if (payload.project) v3State.currentProject = payload.project;
    syncV3ProjectOutputsFromPayload(payload);
    saveV3ProjectSnapshot(v3State.currentProject);
    renderV3Job(v3State.currentJob);
    renderV3ProjectDetail();
    await loadV3ProjectTimeline(projectId, { silent: true });
    await loadV3ProjectOutputs({ silent: true, force: true });
    renderV3Job(v3State.currentJob);
    renderV3ProjectDetail();
    updateV3Notice("已从当前项目成果中移除。这张图仍保留在项目历史里，后续生成不会再沿用它。", "success");
  } catch (error) {
    updateV3Notice(`移除失败：${friendlyError(error)}`, "error");
  } finally {
    if (actionButton?.isConnected && actionButton.getAttribute("aria-busy") === "true") {
      actionButton.disabled = false;
      actionButton.removeAttribute("aria-busy");
      actionButton.innerHTML = originalButtonContent;
    }
    setV3Busy(false);
  }
}

async function rejectV3OutputItem(item) {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId) return;
  const outputId = v3OutputItemIdentity(item);
  const confirmationText = "不想继续哪一点？例如：太暗、太乱、主体不清楚、风格不对";
  const plainText = window.prompt(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!plainText || !plainText.trim()) return;
  try {
    setV3Busy(true, "正在记录反馈...");
    if (v3IsOutputItemSelected(item) && outputId) {
      const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/reject`, {
        method: "POST",
        body: {
          plain_text: plainText.trim(),
          reason_tags: [],
          metadata: { frontend_surface: "commercial_v3_project_mode", rejected_from: "image_card" },
        },
      });
      if (payload.project) v3State.currentProject = payload.project;
      syncV3ProjectOutputsFromPayload(payload);
    } else {
      const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/feedback`, {
        method: "POST",
        body: {
          target_type: "output",
          target_id: outputId || null,
          feedback_type: "avoid_direction",
          plain_text: plainText.trim(),
          metadata: { frontend_surface: "commercial_v3_project_mode", rejected_from: "image_card" },
        },
      });
      if (payload.project) v3State.currentProject = payload.project;
      syncV3ProjectOutputsFromPayload(payload);
    }
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    renderV3ProjectDetail();
    updateV3Notice("已记录，后续会尽量避开这个方向。", "success");
  } catch (error) {
    updateV3Notice(`反馈记录失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function renderV3EcommerceProjectViewReferences(project, ecommerceView) {
  const originalInputs = v3EcommerceProjectViewItems(ecommerceView, "original_product_inputs");
  const lockedIdentity = v3EcommerceProjectViewItems(ecommerceView, "locked_person_identity");
  const selectedDirections = v3EcommerceProjectViewItems(ecommerceView, "selected_continuation_directions");
  const history = v3EcommerceProjectViewHistory(ecommerceView);
  const sourceLibrary = v3ProjectSourceLibraryEntries(project);
  const autoAnchor = v3ProjectAutoIdentityAnchor(project);
  const historyCount = history.delivered_outputs.length + history.review_withheld_outputs.length + history.failed_attempts.length;
  const totalCount = originalInputs.length + lockedIdentity.length + selectedDirections.length + historyCount + (autoAnchor ? 1 : 0);
  els.v3UsefulReferenceBoard.innerHTML = "";
  els.v3UsefulReferenceBoard.classList.toggle("empty-v3-list", totalCount === 0);
  if (!totalCount) {
    els.v3UsefulReferenceBoard.textContent = "还没有原始商品图、人物资产、延续方向或复核记录。";
    return;
  }

  const renderImageGroup = ({ key, title, description, refs, sourceKind }) => {
    if (!refs.length) return;
    const group = document.createElement("section");
    group.className = `v3-project-reference-group ${escapeHtml(key)}`;
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>${escapeHtml(title)}</strong>
          <p>${escapeHtml(description)}</p>
        </div>
        <span>${refs.length} 张</span>
      </div>
      <div class="v3-project-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-project-reference-group-grid");
    refs.forEach((item, index) => {
      const ref = sourceKind === "selected_continuation_directions"
        ? {
            ...item,
            source_type: "generated_selected",
            asset_ref_id: item.output_id || item.asset_ref_id,
            created_from_output_id: item.output_id,
            created_from_job_id: item.job_id,
            use_policy: "style",
          }
        : {
            ...item,
            source_type: "uploaded",
            use_policy: "product",
          };
      const urls = v3ReferenceImageCandidates(ref);
      const outputId = ref.created_from_output_id || ref.output_id || ref.asset_ref_id || "";
      const isGeneratedReference = sourceKind === "selected_continuation_directions";
      const sourceEntry = !isGeneratedReference
        ? sourceLibrary.find((entry) => entry.association_reference_id === String(item.reference_id || "").trim())
        : null;
      const sourceState = sourceEntry?.availability_state || "";
      const sourceUnavailable = Boolean(sourceEntry && sourceState !== "ready_verified");
      const removalLabel = isGeneratedReference ? "取消沿用" : "不再作为商品依据";
      const note = isGeneratedReference
        ? "项目成片只作为延续方向；项目成片不会进入原始商品图。"
        : sourceUnavailable
          ? "这张项目原图需要处理后才能作为商品事实依据。"
          : "用户上传的原始商品图，作为当前商品事实依据。";
      const tile = document.createElement("article");
      tile.className = "v3-useful-reference-tile";
      tile.innerHTML = `
        ${
          urls.length
            ? `<img alt="${escapeHtml(title)} ${index + 1}" />`
            : `<div class="v3-reference-placeholder">${isGeneratedReference ? "方向" : "商品图"}</div>`
        }
        <div>
          <span class="v3-reference-origin">${isGeneratedReference ? "已选成片方向" : "原始商品图"}</span>
          <strong>${escapeHtml(item.label || (isGeneratedReference ? "已选延续方向" : "上传商品图"))}</strong>
          <p>${escapeHtml(sourceUnavailable ? "需处理" : sourceEntry ? "已验证" : note)}</p>
          <div class="v3-reference-actions">
            <button type="button" data-v3-reference-action="remove" data-v3-reference-source="${escapeHtml(ref.source_type)}" data-v3-reference-id="${escapeHtml(ref.reference_id || "")}" data-v3-output-id="${escapeHtml(outputId)}">${removalLabel}</button>
            ${isGeneratedReference ? `<button type="button" data-v3-reference-action="reject" data-v3-reference-source="${escapeHtml(ref.source_type)}" data-v3-reference-id="${escapeHtml(ref.reference_id || "")}" data-v3-output-id="${escapeHtml(outputId)}">不喜欢这个方向</button>` : ""}
          </div>
        </div>
      `;
      const image = tile.querySelector("img");
      if (image) bindImageWithFallback(image, urls, { emptyAlt: "Project reference unavailable" });
      grid?.appendChild(tile);
    });
    els.v3UsefulReferenceBoard.appendChild(group);
  };

  renderImageGroup({
    key: "original_product_inputs",
    title: "原始商品图",
    description: "只放用户上传并被服务器确认为商品事实的原图；生成成片不会混进这里。",
    refs: originalInputs,
    sourceKind: "original_product_inputs",
  });

  if (lockedIdentity.length) {
    const group = document.createElement("section");
    group.className = "v3-project-reference-group locked_person_identity";
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>人物视觉资产</strong>
          <p>绑定的人物身份/脸模只负责人物一致性，不会被当作商品原图。</p>
        </div>
        <span>${lockedIdentity.length} 个</span>
      </div>
      <div class="v3-project-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-project-reference-group-grid");
    lockedIdentity.forEach((item) => {
      const tile = document.createElement("article");
      tile.className = "v3-useful-reference-tile v3-locked-identity-tile";
      tile.innerHTML = `
        <div class="v3-reference-placeholder">人物</div>
        <div>
          <span class="v3-reference-origin">锁定人物资产</span>
          <strong>${escapeHtml(item.display_name || "已绑定人物资产")}</strong>
          <p>${escapeHtml(v3ShortText(item.visual_asset_id || item.selected_version_id || "已绑定当前启用版本", 68))}</p>
        </div>
      `;
      grid?.appendChild(tile);
    });
    els.v3UsefulReferenceBoard.appendChild(group);
  }

  if (autoAnchor) {
    const bound = String(autoAnchor.state || "bound").trim().toLowerCase() === "bound";
    const group = document.createElement("section");
    group.className = "v3-project-reference-group auto_identity_anchor";
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>人物身份锚点</strong>
          <p>${bound ? "本项目首张真实成片，用于保持后续人物一致性。" : "已识别本项目的人物锚点，当前暂不用于后续生成。"}</p>
        </div>
        <span>${bound ? "已绑定" : "未绑定"}</span>
      </div>
      <div class="v3-project-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-project-reference-group-grid");
    const tile = document.createElement("article");
    tile.className = "v3-useful-reference-tile v3-auto-identity-anchor-tile";
    const urls = v3ReferenceImageCandidates(autoAnchor);
    tile.innerHTML = `
      ${urls.length ? `<img alt="人物身份锚点" />` : `<div class="v3-reference-placeholder">锚点图</div>`}
      <div>
        <span class="v3-reference-origin">自动连续性</span>
        <strong>人物身份锚点</strong>
        <p>${bound ? "后续生图会优先保持脸部结构、年龄感和人物连续性。" : "解绑后，后续生图不会再使用这张图维持人物一致性。"}</p>
        <div class="v3-reference-actions">
          <button type="button"
            data-v3-reference-action="${bound ? "remove" : "bind_auto_identity_anchor"}"
            data-v3-reference-source="auto_identity_anchor"
            data-v3-reference-id=""
            data-v3-output-id="${escapeHtml(autoAnchor.output_id)}">
            ${bound ? "解除人物锚点" : "绑定人物锚点"}
          </button>
        </div>
      </div>
    `;
    const image = tile.querySelector("img");
    if (image) bindImageWithFallback(image, urls, { emptyAlt: "人物身份锚点暂时无法加载" });
    grid?.appendChild(tile);
    els.v3UsefulReferenceBoard.appendChild(group);
  }

  renderImageGroup({
    key: "selected_continuation_directions",
    title: "已选延续方向",
    description: "只来自你确认过的项目成片，用来延续画面方向，不覆盖原始商品事实。",
    refs: selectedDirections,
    sourceKind: "selected_continuation_directions",
  });

  if (historyCount) {
    const group = document.createElement("section");
    group.className = "v3-project-reference-group generated_and_review_history";
    const rows = [
      { label: "正式成果", value: `${history.delivered_outputs.length} 张`, note: "展示在下方项目成果里" },
      { label: "复核记录", value: `${history.review_withheld_outputs.length} 张`, note: "未进入正式交付，只供查看确认" },
      { label: "失败尝试", value: `${history.failed_attempts.length} 次`, note: "只保留状态，不展示内部错误细节" },
    ];
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>生成与复核历史</strong>
          <p>正式图、复核图和失败尝试分开记录；首页只取正式交付图。</p>
        </div>
        <span>${historyCount} 条</span>
      </div>
      <div class="v3-ecommerce-history-summary">
        ${rows.map((row) => `
          <article>
            <span>${escapeHtml(row.label)}</span>
            <strong>${escapeHtml(row.value)}</strong>
            <p>${escapeHtml(row.note)}</p>
          </article>
        `).join("")}
      </div>
    `;
    els.v3UsefulReferenceBoard.appendChild(group);
  }
  const usedSources = Array.isArray(project?.metadata?.doc281_used_source_disclosures)
    ? project.metadata.doc281_used_source_disclosures : [];
  usedSources.forEach((disclosure) => {
    const sources = Array.isArray(disclosure?.sources) ? disclosure.sources : [];
    const labels = sources
      .filter((source) => source && typeof source === "object" && source.category === "project_original" && source.label === "Selected original")
      .map(() => "Selected original")
      .filter(Boolean);
    if (!labels.length) return;
    const note = document.createElement("p");
    note.className = "v3-reference-used-source";
    note.textContent = `${String(disclosure.output_label || "Output").trim()}: ${labels.join("; ")}`;
    els.v3UsefulReferenceBoard.appendChild(note);
  });
}

function renderV3UsefulReferences() {
  if (!els.v3UsefulReferenceBoard) return;
  const project = v3State.currentProject;
  if (window.AlchemyContinuity?.render(els.v3UsefulReferenceBoard, {
      project, request: (path, options) => request(`${v3ApiBase}${path}`, options),
      refresh: () => refreshV3CurrentProject({silent: true}),
      isCurrent: (id) => v3State.currentProject?.project_id === id,
      notify: (text, tone) => updateV3Notice(text, tone),
    })) return;
  const ecommerceView = v3EcommerceProjectView(project);
  if (project && ecommerceView) {
    renderV3EcommerceProjectViewReferences(project, ecommerceView);
    return;
  }
  const groups = v3ProjectReferenceGroups(project);
  const sourceLibrary = v3ProjectSourceLibraryEntries(project);
  const autoAnchor = v3ProjectAutoIdentityAnchor(project);
  const referenceCount = (sourceLibrary.length || groups.original_inputs.length)
    + groups.continuation_outputs.length
    + (autoAnchor ? 1 : 0);
  els.v3UsefulReferenceBoard.innerHTML = "";
  els.v3UsefulReferenceBoard.classList.toggle("empty-v3-list", !referenceCount);
  if (!project) {
    els.v3UsefulReferenceBoard.textContent = "打开项目后，原始参考图和已选延续方向会分别显示在这里。";
    return;
  }

  renderV3ProjectSourceLibraryGroup(sourceLibrary);
  if (autoAnchor) {
    const bound = String(autoAnchor.state || "bound").trim().toLowerCase() === "bound";
    const group = document.createElement("section");
    group.className = "v3-project-reference-group auto_identity_anchor";
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>人物身份锚点</strong>
          <p>${bound ? "本项目首张真实成片，用于保持后续人物一致性。" : "已识别本项目的人物锚点，当前暂不用于后续生成。"}</p>
        </div>
        <span>${bound ? "已绑定" : "未绑定"}</span>
      </div>
      <div class="v3-project-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-project-reference-group-grid");
    const tile = document.createElement("article");
    tile.className = "v3-useful-reference-tile v3-auto-identity-anchor-tile";
    const urls = v3ReferenceImageCandidates(autoAnchor);
    tile.innerHTML = `
      ${urls.length ? `<img alt="人物身份锚点" />` : `<div class="v3-reference-placeholder">锚点图</div>`}
      <div>
        <span class="v3-reference-origin">自动连续性</span>
        <strong>人物身份锚点</strong>
        <p>${bound ? "后续生图会优先保持脸部结构、年龄感和人物连续性。" : "解绑后，后续生图不会再使用这张图维持人物一致性。"}</p>
        <div class="v3-reference-actions">
          <button type="button"
            data-v3-reference-action="${bound ? "remove" : "bind_auto_identity_anchor"}"
            data-v3-reference-source="auto_identity_anchor"
            data-v3-reference-id=""
            data-v3-output-id="${escapeHtml(autoAnchor.output_id)}">
            ${bound ? "解除人物锚点" : "绑定人物锚点"}
          </button>
        </div>
      </div>
    `;
    const image = tile.querySelector("img");
    if (image) bindImageWithFallback(image, urls, { emptyAlt: "人物身份锚点暂时无法加载" });
    grid?.appendChild(tile);
    els.v3UsefulReferenceBoard.appendChild(group);
  }
  if (!referenceCount) {
    els.v3UsefulReferenceBoard.textContent = "还没有原始参考图或已选延续方向。正式交付图可单独设为主图。";
    return;
  }

  const usePolicyLabels = {
    product: "商品外观",
    product_identity: "商品外观",
    identity: "人物身份",
    composition: "构图",
    lighting: "光线",
    mood: "氛围",
    brand_asset: "品牌信息",
    style: "画面方向",
    general: "生成依据",
  };
  const renderGroup = (title, description, refs, sourceKind) => {
    if (!refs.length) return;
    const group = document.createElement("section");
    group.className = `v3-project-reference-group ${sourceKind}`;
    group.innerHTML = `
      <div class="v3-project-reference-group-head">
        <div>
          <strong>${escapeHtml(title)}</strong>
          <p>${escapeHtml(description)}</p>
        </div>
        <span>${refs.length} 张</span>
      </div>
      <div class="v3-project-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-project-reference-group-grid");
    refs.forEach((ref, index) => {
      const urls = v3ReferenceImageCandidates(ref);
      const outputId = ref.created_from_output_id || ref.asset_ref_id || ref.reference_id || "";
      const isGeneratedReference = sourceKind === "continuation_outputs";
      const isCollectingNegativeFeedback = isGeneratedReference && outputId === v3State.pendingNegativeFeedbackOutputId;
      const purpose = usePolicyLabels[String(ref.use_policy || "").trim().toLowerCase()] || "生成依据";
      const defaultNote = isGeneratedReference
        ? `来自项目成片，延续${purpose}；不会替代原始参考图或人物资产。`
        : `原始输入，用于${purpose}。`;
      const removalLabel = isGeneratedReference ? "取消沿用" : "不再作为生成依据";
      const tile = document.createElement("article");
      tile.className = "v3-useful-reference-tile";
      tile.innerHTML = `
        ${
          urls.length
            ? `<img alt="${escapeHtml(title)} ${index + 1}" />`
            : `<div class="v3-reference-placeholder">参考图</div>`
        }
        <div>
          <span class="v3-reference-origin">${isGeneratedReference ? "项目成片" : "用户原图"}</span>
          <strong>${escapeHtml(ref.label || (isGeneratedReference ? "已选成片方向" : "上传参考图"))}</strong>
          <p>${escapeHtml(v3ShortText(ref.user_note || ref._legacyOutputRef?.selection_reason || defaultNote, 68))}</p>
          ${
            isCollectingNegativeFeedback
              ? `<div class="v3-reference-feedback-form">
                  <label>
                    <span>告诉 V3 要避开什么</span>
                    <textarea data-v3-negative-feedback-input placeholder="例如：避免当前的近景角度，保留主体和光线"></textarea>
                  </label>
                  <div class="v3-reference-actions">
                    <button type="button" data-v3-reference-action="confirm_reject" data-v3-output-id="${escapeHtml(outputId)}">确认避开</button>
                    <button type="button" data-v3-reference-action="cancel_reject">取消</button>
                  </div>
                </div>`
              : `<div class="v3-reference-actions">
                  <button type="button" data-v3-reference-action="remove" data-v3-reference-source="${escapeHtml(v3ReferenceSourceType(ref))}" data-v3-reference-id="${escapeHtml(ref.reference_id || "")}" data-v3-output-id="${escapeHtml(outputId)}">${removalLabel}</button>
                  ${isGeneratedReference ? `<button type="button" data-v3-reference-action="reject" data-v3-reference-source="${escapeHtml(v3ReferenceSourceType(ref))}" data-v3-reference-id="${escapeHtml(ref.reference_id || "")}" data-v3-output-id="${escapeHtml(outputId)}">不喜欢这个方向</button>` : ""}
                </div>`
          }
        </div>
      `;
      const image = tile.querySelector("img");
      if (image) bindImageWithFallback(image, urls, { emptyAlt: "Project reference unavailable" });
      grid?.appendChild(tile);
    });
    els.v3UsefulReferenceBoard.appendChild(group);
  };

  if (!sourceLibrary.length) {
    renderGroup("原始参考图", "来自你的上传，是本项目的生成依据。", groups.original_inputs, "original_inputs");
  }
  renderGroup("已选延续方向", "来自本项目成片，只延续允许继承的画面方向。", groups.continuation_outputs, "continuation_outputs");
  const usedSources = Array.isArray(project?.metadata?.doc281_used_source_disclosures)
    ? project.metadata.doc281_used_source_disclosures : [];
  usedSources.forEach((disclosure) => {
    const labels = (Array.isArray(disclosure?.sources) ? disclosure.sources : [])
      .filter((source) => source && typeof source === "object" && source.category === "project_original" && source.label === "Selected original")
      .map(() => "Selected original");
    if (!labels.length) return;
    const note = document.createElement("p");
    note.className = "v3-reference-used-source";
    note.textContent = `${String(disclosure.output_label || "Output").trim()}: ${labels.join("; ")}`;
    els.v3UsefulReferenceBoard.appendChild(note);
  });
}

async function handleV3ReferenceBoardClick(event) {
  const button = event.target.closest("[data-v3-reference-action]");
  if (!button || !v3State.currentProject?.project_id) return;
  const action = button.dataset.v3ReferenceAction;
  const referenceId = button.dataset.v3ReferenceId || "";
  const outputId = button.dataset.v3OutputId || "";
  const sourceType = button.dataset.v3ReferenceSource || "";
  if (action === "bind_auto_identity_anchor") {
    await bindV3AutoIdentityAnchor({ output_id: outputId });
  } else if (action === "remove") {
    await removeV3ProjectReference(referenceId, outputId, sourceType);
  } else if (action === "reject") {
    if (!outputId) return;
    v3State.pendingNegativeFeedbackOutputId = outputId;
    renderV3UsefulReferences();
  } else if (action === "cancel_reject") {
    v3State.pendingNegativeFeedbackOutputId = "";
    renderV3UsefulReferences();
  } else if (action === "confirm_reject") {
    const input = button.closest("article")?.querySelector("[data-v3-negative-feedback-input]");
    await rejectV3ProjectReference(outputId, input?.value || "");
  }
}

async function bindV3AutoIdentityAnchor(anchor) {
  const projectId = v3State.currentProject?.project_id;
  const outputId = String(anchor?.output_id || "").trim();
  const projectAnchor = v3ProjectAutoIdentityAnchor(v3State.currentProject);
  const jobId = String(anchor?.job_id || projectAnchor?.job_id || "").trim();
  if (!projectId || !outputId || !jobId) {
    updateV3Notice("这张锚点图暂时不能绑定。", "warning");
    return;
  }
  try {
    setV3Busy(true, "正在绑定人物锚点...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/jobs/${encodeURIComponent(jobId)}/select`, {
      method: "POST",
      body: {
        selected_output_id: outputId,
        selected_asset_id: projectAnchor?.asset_id || null,
        apply_memory_update: false,
        metadata: {
          frontend_surface: "commercial_v3_project_mode",
          identity_anchor_action: "bind",
        },
      },
    });
    if (payload.project) v3State.currentProject = payload.project;
    if (payload.job_status) v3State.currentJob = payload.job_status;
    syncV3ProjectOutputsFromPayload(payload);
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    renderV3ProjectDetail();
    updateV3Notice("已绑定人物身份锚点。", "success");
  } catch (error) {
    updateV3Notice(`绑定失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

async function removeV3ProjectReference(referenceId, outputId, sourceType = "") {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId) return;
  try {
    setV3Busy(true, "更新参考中...");
    if (referenceId) {
      const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/references/${encodeURIComponent(referenceId)}/remove`, {
        method: "POST",
        body: { plain_text: "用户移除了项目参考", metadata: { frontend_surface: "commercial_v3_project_mode" } },
      });
      if (payload.project) v3State.currentProject = payload.project;
      syncV3ProjectOutputsFromPayload(payload);
    } else if (outputId) {
      const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/unselect`, {
        method: "POST",
        body: { metadata: { frontend_surface: "commercial_v3_project_mode" } },
      });
      if (payload.project) v3State.currentProject = payload.project;
      syncV3ProjectOutputsFromPayload(payload);
    }
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    renderV3ProjectDetail();
    updateV3Notice(
      sourceType === "auto_identity_anchor"
        ? "已解绑人物身份锚点。这张图仍保留在项目成果和历史里。"
        : sourceType === "generated_selected"
          ? "已取消沿用这张成片。它仍会保留在项目成果里。"
          : "已停止把这张原图作为后续生成依据。上传记录仍会保留。",
      "success",
    );
  } catch (error) {
    updateV3Notice(`参考更新失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

async function rejectV3ProjectReference(outputId, plainText) {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId || !outputId) return;
  if (!plainText || !plainText.trim()) return;
  try {
    setV3Busy(true, "记录反馈中...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/reject`, {
      method: "POST",
      body: {
        plain_text: plainText.trim(),
        reason_tags: [],
        metadata: { frontend_surface: "commercial_v3_project_mode" },
      },
    });
    if (payload.project) v3State.currentProject = payload.project;
    syncV3ProjectOutputsFromPayload(payload);
    v3State.pendingNegativeFeedbackOutputId = "";
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    renderV3ProjectDetail();
    updateV3Notice("已记录不想要的方向，后续会避开它。", "success");
  } catch (error) {
    updateV3Notice(`反馈记录失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function renderV3ProjectWorkflow() {
  if (!els.v3ProjectWorkflow) return;
  const project = v3State.currentProject;
  if (v3FaceIntegrityReviewWithheldOperation(project) || v3EcommerceReviewWithheldFinalizationOperation(project)) {
    if (els.v3WorkflowArtifacts) els.v3WorkflowArtifacts.innerHTML = "";
    els.v3ProjectWorkflow.innerHTML = `
      <div class="v3-workflow-step active">
        <span>人工复核</span>
        <p>图片已保留在复核记录中，未进入正式交付。</p>
      </div>
    `;
    return;
  }
  if (v3IsActiveEcommerceTerminalReceipt()) {
    if (els.v3WorkflowArtifacts) els.v3WorkflowArtifacts.innerHTML = "";
    els.v3ProjectWorkflow.innerHTML = `
      <div class="v3-workflow-step failed">
        <span>本次生成未交付</span>
        <p>项目和原始参考已保留。确认需求后可再次点击生成，不会自动重新提交。</p>
      </div>
    `;
    return;
  }
  const selectedRefs = v3ProjectReferenceGroups(project).continuation_outputs;
  const hasGenerated = Boolean(v3State.currentJob?.status === "generated" || v3TimelineHasType("job_generated"));
  renderV3WorkflowArtifacts();
  if (v3State.selectedScenario === "ecommerce") {
    const hasProduct = v3ProjectHasProductReference(project) || v3State.files.length > 0 || v3State.uploadedAssets.length > 0;
    const steps = [
      {
        label: "准备商品信息",
        text: hasProduct ? "已准备商品图或商品参考" : "建议上传一张清晰商品图",
        state: hasProduct ? "done" : project ? "active" : "todo",
      },
      {
        label: "说明需求",
        text: project ? "已保存本次想要的画面" : "用一句话说明想呈现什么效果",
        state: project ? "done" : "todo",
      },
      {
        label: "整理画面方向",
        text: "系统会根据本次商品、需求和补充信息决定每张完整图片",
        state: project ? "done" : "todo",
      },
      {
        label: "生成图片",
        text: hasGenerated ? "已有可查看的最终交付" : "生成后会显示每张完整图片",
        state: hasGenerated ? "done" : project ? "active" : "todo",
      },
      {
        label: "查看和继续",
        text: hasGenerated ? "查看、下载或继续制作满意的图片" : "生成后再查看最终交付",
        state: hasGenerated ? "active" : "todo",
      },
    ];
    els.v3ProjectWorkflow.innerHTML = steps
      .map(
        (step) => `
          <div class="v3-workflow-step ${escapeHtml(step.state)}">
            <span>${escapeHtml(step.label)}</span>
            <p>${escapeHtml(step.text)}</p>
          </div>
        `,
      )
      .join("");
    return;
  }
  const steps = [
    {
      label: "理解需求",
      text: project ? "已确认这个项目要做什么" : "先新建或打开一个项目",
      state: project ? "done" : "todo",
    },
    {
      label: "整理参考",
      text: selectedRefs.length ? `已记录 ${selectedRefs.length} 个已选延续方向` : "选中喜欢的图后会进入延续方向",
      state: selectedRefs.length ? "done" : project ? "active" : "todo",
    },
    {
      label: "生成图片",
      text: hasGenerated ? "已有可查看的生成结果" : "生成后图片会优先展示",
      state: hasGenerated ? "done" : project ? "active" : "todo",
    },
    {
      label: "筛选方向",
      text: selectedRefs.length ? "后续会沿着已选方向继续" : "挑一张满意的图作为方向",
      state: selectedRefs.length ? "done" : hasGenerated ? "active" : "todo",
    },
    {
      label: "继续优化",
      text: selectedRefs.length ? "可以同风格继续生成" : "先生成或选图后再续作",
      state: selectedRefs.length ? "active" : "todo",
    },
  ];
  els.v3ProjectWorkflow.innerHTML = steps
    .map(
      (step) => `
        <div class="v3-workflow-step ${escapeHtml(step.state)}">
          <span>${escapeHtml(step.label)}</span>
          <p>${escapeHtml(step.text)}</p>
        </div>
      `,
    )
    .join("");
}

function v3WorkflowArtifact() {
  const project = v3State.currentProject;
  const metadataArtifacts = v3State.currentJob?.metadata?.workflow_artifacts || {};
  const brainSummary = v3BrainUserSummary(metadataArtifacts);
  const brainGuidance = v3BrainPromptGuidance(metadataArtifacts);
  const referenceGroups = v3ProjectReferenceGroups(project);
  const avoidNotes = Array.isArray(project?.rejected_direction_notes) ? project.rejected_direction_notes : [];
  const tone = project?.latest_context?.confirmed_visual_tone || project?.memory_summary?.confirmed_style_chips || [];
  return {
    userRequest: metadataArtifacts.user_request || project?.user_goal || project?.short_summary || "",
    optimizedDirection:
      brainGuidance.optimized_direction ||
      metadataArtifacts.optimized_direction ||
      brainSummary.headline ||
      (tone.length ? `画面需要保持${tone.join("、")}的感觉。` : "V3 会根据项目目标整理画面方向。"),
    styleNotes: uniqueNonEmpty([
      ...(Array.isArray(brainGuidance.style_notes) ? brainGuidance.style_notes : []),
      ...(Array.isArray(metadataArtifacts.style_notes) ? metadataArtifacts.style_notes : []),
    ]),
    layoutNotes: uniqueNonEmpty([
      ...(Array.isArray(brainGuidance.layout_notes) ? brainGuidance.layout_notes : []),
      ...(Array.isArray(metadataArtifacts.layout_notes) ? metadataArtifacts.layout_notes : []),
    ]),
    qualityChecks: uniqueNonEmpty([
      ...(Array.isArray(brainSummary.done) ? brainSummary.done : []),
      ...(Array.isArray(metadataArtifacts.llm_brain?.prompt_review?.checks) ? metadataArtifacts.llm_brain.prompt_review.checks : []),
    ]),
    consistencyStrategy: brainGuidance.consistency_strategy || "",
    finalPrompt: metadataArtifacts.final_provider_prompt || "",
    promptAvailable: Boolean(
      metadataArtifacts.prompt_available ||
        metadataArtifacts.final_prompt_available ||
        metadataArtifacts.optimized_direction ||
        brainGuidance.optimized_direction,
    ),
    restoredWithoutPrompt: Boolean(metadataArtifacts.restored_from_output_store && !metadataArtifacts.final_prompt_available && !metadataArtifacts.prompt_available),
    originalReferenceCount: referenceGroups.original_inputs.length,
    continuationReferenceCount: referenceGroups.continuation_outputs.length,
    selectedReferenceCount: referenceGroups.original_inputs.length + referenceGroups.continuation_outputs.length,
    avoidNotes,
  };
}

function v3PromptArtifact(artifact = v3WorkflowArtifact()) {
  if (artifact.finalPrompt) return artifact.finalPrompt;
  if (artifact.restoredWithoutPrompt) {
    return "这是从本地图片文件恢复的历史结果。图片和项目关系已恢复，但当时的完整提示词没有保存在图片文件中。之后新生成的图片会保留可查看的提示词记录。";
  }
  if (artifact.optimizedDirection) return artifact.optimizedDirection;
  return "生成后，这里会显示 V3 整理后的画面方向和可选查看的最终提示词。";
}

function v3PostGenerationReviewLines(job = v3State.currentJob) {
  const review = v3PostGenerationReview(job);
  const summary = Array.isArray(review?.user_visible_summary) ? review.user_visible_summary : [];
  const inspections = Array.isArray(review?.inspections) ? review.inspections : [];
  const lines = uniqueNonEmpty(summary);
  const retrySummary = job?.metadata?.visual_auto_retry || {};
  const executedCount = Number(retrySummary.executed_count || 0);
  if (executedCount > 0) lines.push("发现可修复问题后，已追加一组更干净的结果");
  if (retrySummary.manual_confirmation_required) {
    lines.push("图片已生成，但自动修复未完成；用于正式交付前请人工确认细节。");
  }
  if (!lines.length && inspections.length) {
    lines.push("V3 已检查生成结果");
  }
  const issueLines = inspections
    .flatMap((item) => (Array.isArray(item.detected_issues) ? item.detected_issues : []))
    .map((issue) => v3SafeReviewIssueText(issue))
    .filter(Boolean);
  return uniqueNonEmpty([...lines, ...issueLines]).slice(0, 6);
}

function v3SafeReviewIssueText(issue) {
  const code = String(issue?.code || "").trim().toLowerCase();
  if (code.includes("exhausted_refine_budget")) return "自动精修次数已用完";
  if (code.includes("reject_recommendation") || code === "reject") return "自动审查建议暂不交付这张图片";
  return issue?.message || (code ? "自动审查发现需要处理的画面问题" : "");
}

function renderV3WorkflowArtifacts() {
  if (!els.v3WorkflowArtifacts) return;
  const project = v3State.currentProject;
  if (!project?.project_id) {
    els.v3WorkflowArtifacts.innerHTML = "";
    return;
  }
  const artifact = v3WorkflowArtifact();
  const styleLine = artifact.styleNotes.length ? artifact.styleNotes.join("、") : "根据项目目标和当前参考结构自动整理";
  const layoutLine = artifact.layoutNotes.length ? artifact.layoutNotes.join("、") : "优先保证主体清晰、画面干净、留出可用空间";
  const checkLine = artifact.qualityChecks.length ? artifact.qualityChecks.slice(0, 3).join("、") : "已检查需求、参考和画面方向";
  const avoidLine = artifact.avoidNotes.length ? artifact.avoidNotes.slice(0, 3).join("；") : "暂无需要避开的方向";
  const reviewLines = v3PostGenerationReviewLines();
  els.v3WorkflowArtifacts.innerHTML = `
    <div class="v3-artifact-card">
      <span>V3 理解到的目标</span>
      <strong>${escapeHtml(v3ShortText(artifact.userRequest || "继续这个项目", 92))}</strong>
      <p>后续生成都会围绕这个项目目标，并分别读取原始参考图和已选延续方向。</p>
    </div>
    <div class="v3-artifact-card">
      <span>优化后的画面方向</span>
      <strong>${escapeHtml(v3ShortText(artifact.optimizedDirection, 110))}</strong>
      <p>风格：${escapeHtml(v3ShortText(styleLine, 96))}</p>
      <p>构图：${escapeHtml(v3ShortText(layoutLine, 96))}</p>
    </div>
    <div class="v3-artifact-card">
      <span>一致性怎么保持</span>
      <strong>${
         artifact.originalReferenceCount && artifact.continuationReferenceCount
           ? `保留 ${artifact.originalReferenceCount} 张原始参考图，沿用 ${artifact.continuationReferenceCount} 个成片方向`
           : artifact.originalReferenceCount
             ? `保留 ${artifact.originalReferenceCount} 张原始参考图`
             : artifact.continuationReferenceCount
               ? `沿用 ${artifact.continuationReferenceCount} 个成片方向`
               : "等待你选择参考"
       }</strong>
      <p>${escapeHtml(
        v3ShortText(
          artifact.consistencyStrategy ||
            (artifact.continuationReferenceCount
              ? "后续生成会保留原始参考图的事实，并沿用已选成片允许继承的方向。"
              : artifact.originalReferenceCount
                ? "后续生成会优先保留原始参考图的事实；满意成片可单独设为主图。"
                : "在图片卡点“设为延续方向”后，一致性会明显更稳。"),
          110,
        ),
      )}</p>
      <p>检查：${escapeHtml(v3ShortText(checkLine, 96))}</p>
      <p>避开：${escapeHtml(v3ShortText(avoidLine, 96))}</p>
    </div>
    ${
      reviewLines.length
        ? `<details class="v3-prompt-artifact v3-review-artifact">
            <summary>
              <span>高级查看：质量复检</span>
              <small>默认已自动处理</small>
            </summary>
            <ul>${reviewLines.map((line) => `<li>${escapeHtml(v3ShortText(line, 120))}</li>`).join("")}</ul>
          </details>`
        : ""
    }
    <details class="v3-prompt-artifact">
      <summary>
        <span>高级查看：最终提示词</span>
        <small>需要复盘时再打开</small>
      </summary>
      <pre>${escapeHtml(v3PromptArtifact(artifact))}</pre>
    </details>
  `;
}

function v3BrainUserSummary(metadataArtifacts = {}) {
  const direct = metadataArtifacts.llm_brain_summary;
  if (direct && typeof direct === "object") return direct;
  const brain = metadataArtifacts.llm_brain;
  if (brain?.user_visible_summary && typeof brain.user_visible_summary === "object") return brain.user_visible_summary;
  return {};
}

function v3BrainPromptGuidance(metadataArtifacts = {}) {
  const brain = metadataArtifacts.llm_brain;
  if (brain?.prompt_guidance && typeof brain.prompt_guidance === "object") return brain.prompt_guidance;
  return {};
}

function renderV3StepCards() {
  if (!els.v3StepCards) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button primary compact v3-production-entry";
  button.dataset.v3Step = "compose";
  button.disabled = !v3State.currentProject?.project_id;
  button.textContent = v3State.selectedScenario === "ecommerce" ? "继续制作商品图片" : "继续生成";
  els.v3StepCards.replaceChildren(button);
}

function handleV3StepCardClick(event) {
  const button = event.target.closest("[data-v3-step]");
  if (!button || button.disabled) return;
  openV3ProjectSubpage(button.dataset.v3Step || "compose");
}

function v3ProjectSubpageCopy(stepKey = "compose") {
  const map = {
    compose: {
      title: v3State.selectedScenario === "ecommerce" ? "继续制作商品图片" : "继续生成图片",
    },
    review: { title: "本次生成结果" },
    select: {
      title: "选择延续方向",
      intro: "后续生成会沿用你选中的画面方向。",
    },
    continue: { title: "继续优化" },
  };
  return map[stepKey] || map.compose;
}

function renderV3ProjectSubpageScene(stepKey = "compose") {
  if (!els.v3SubpageBody) return;
  const rendererMap = {
    compose: renderV3BriefScene,
    review: () => "",
    select: renderV3SelectScene,
    continue: renderV3ContinueScene,
  };
  const renderer = rendererMap[stepKey] || renderV3BriefScene;
  els.v3SubpageBody.innerHTML = renderer();
  applyV3SubpageSceneVisibility(stepKey);
}

function v3SceneStats() {
  const project = v3State.currentProject;
  const images = v3CurrentJobImageItems();
  const referenceGroups = v3ProjectReferenceGroups(project);
  const refs = referenceGroups.continuation_outputs;
  const avoidCount = Array.isArray(project?.rejected_direction_notes) ? project.rejected_direction_notes.length : 0;
  return {
    project,
    images,
    refs,
    originalRefs: referenceGroups.original_inputs,
    avoidCount,
    isEcommerce: v3State.selectedScenario === "ecommerce",
  };
}

function renderV3SceneRows(rows) {
  return `
    <div class="v3-scene-panel">
      ${rows
        .map(
          (row) => `
            <article>
              <span>${escapeHtml(row.label)}</span>
              <strong>${escapeHtml(row.value)}</strong>
              <p>${escapeHtml(row.hint)}</p>
            </article>
          `,
        )
        .join("")}
    </div>
  `;
}

function renderV3BriefScene() {
  const { refs, originalRefs, avoidCount } = v3SceneStats();
  const context = [
    originalRefs.length && `${originalRefs.length} 张原始参考图`,
    refs.length && `${refs.length} 个已选延续方向`,
    avoidCount && `${avoidCount} 条避开方向`,
  ].filter(Boolean).join(" · ");
  return context ? `<p class="v3-production-context">${escapeHtml(context)}</p>` : "";
}

function renderV3SelectScene() {
  const { images, refs } = v3SceneStats();
  return renderV3SceneRows([
    {
      label: "作用",
      value: "锁定后续方向",
      hint: "满意图片会进入“已选延续方向”，后续生成只沿用允许继承的画面方向。",
    },
    {
      label: "可选",
      value: `${images.length} 张图片`,
    hint: images.length ? "在下方图片卡点击“设为延续方向”。" : "这个项目还没有可选图片。",
    },
    {
      label: "已选",
      value: `${refs.length} 个方向`,
      hint: refs.length ? "可以在项目主页的“已选延续方向”里取消沿用。" : "选中后会成为项目续作依据。",
    },
  ]);
}

function renderV3ContinueScene() {
  return renderV3ContinueSceneSimplified();
  const continueStats = v3SceneStats();
  const continueRefs = continueStats.refs;
  const continueStatus = v3BrandMemoryStatus(continueStats.project);
  return renderV3SceneRows([
    {
      label: "续作依据",
      value: continueRefs.length ? `${continueRefs.length} 个已确认方向` : "还缺少确认方向",
    hint: continueRefs.length ? "后续会优先读取原始参考图，并沿用已选延续方向允许继承的画面感觉。" : "先把满意图片设为延续方向，再继续生成会更稳。",
    },
    {
      label: "长期风格",
      value: continueStatus.saved ? `已保存为「${continueStatus.brandName}」` : continueStatus.canSave ? "可以保存" : "选图后可保存",
      hint: continueStatus.saved ? `保存位置：Brand Memory ${continueStatus.brandIdLabel || ""}` : "保存后会变成可复用的风格资产，可被新项目显式沿用。",
    },
    {
      label: "一致性",
      value: continueStatus.saved && continueRefs.length ? "强" : continueRefs.length ? "较强" : "一般",
      hint: `${v3BrandMemoryConsistencyCopy(continueStatus)}；项目已记录 ${continueStats.avoidCount} 条需要避开的方向。`,
    },
  ]);
  const { refs, avoidCount, isEcommerce } = v3SceneStats();
  return renderV3SceneRows([
    {
      label: "继续",
      value: refs.length ? "沿着已选方向继续" : "先选一张参考更稳",
      hint: refs.length ? "可以同风格生成新图，也可以上传新参考再生成。" : "没有确认参考时也能继续，但一致性会弱一些。",
    },
    {
      label: "避开",
      value: `${avoidCount} 条不喜欢方向`,
      hint: avoidCount ? "后续会把这些反馈作为避开方向。" : "如果某张图不对，可以标记不喜欢。",
    },
    {
      label: "复用",
      value: refs.length ? "可保存为长期风格" : "选图后可保存",
      hint: isEcommerce ? "适合后续同商品或同店铺继续制作。" : "适合之后的新项目继续沿用这组视觉感觉。",
    },
  ]);
}

function renderV3ContinueSceneSimplified() {
  const { project, refs } = v3SceneStats();
  const status = v3BrandMemoryStatus(project);
  return renderV3SceneRows([
    {
      label: "方向",
      value: refs.length ? `${refs.length} 个已选参考` : "还没选定",
      hint: refs.length ? "这些图就是这套风格的依据。" : "先到“选方向”里选一张满意图。",
    },
    {
      label: "保存",
      value: status.saved ? "已保存" : status.canSave ? "可以保存" : "暂不能保存",
      hint: status.saved ? "项目主页可以查看、更新或复用。" : "保存风格描述、已选图片和避开方向。",
    },
    {
      label: "作用",
      value: status.saved ? "可沿用" : "保存后可沿用",
      hint: refs.length ? "新项目手动选择它时，会更容易保持同一套感觉。" : "没有已选参考时，一致性会弱一些。",
    },
  ]);
}

function applyV3SubpageSceneVisibility(stepKey = "compose") {
  if (els.v3ProjectSubpage) els.v3ProjectSubpage.dataset.v3Scene = stepKey;
  const composer = els.v3ProjectSubpage?.querySelector(".v3-composer-panel");
  const side = els.v3ProjectSubpage?.querySelector(".v3-side-stack");
  const showComposer = stepKey === "compose";
  const showSide = stepKey === "compose" && v3State.selectedScenario === "ecommerce";
  if (composer) composer.hidden = !showComposer;
  syncV3ResultPanelVisibility(v3State.currentJob, Boolean(v3EcommerceReviewWithheldFinalizationOperation()));
  if (side) side.hidden = !showSide;
  if (els.v3ProjectNextActions) els.v3ProjectNextActions.hidden = true;
}

function openV3ProjectSubpage(stepKey = "compose") {
  if (!v3State.currentProject?.project_id) {
    showGlobalToast("请先新建或打开一个 V3 项目。", "warning");
    return;
  }
  releaseV3ScrollLockIfNoModal();
  v3State.activeProjectStep = stepKey || "compose";
  const subpage = els.v3ProjectSubpage;
  const entering = subpage?.hidden || subpage?.dataset.v3Scene !== v3State.activeProjectStep;
  const copy = v3ProjectSubpageCopy(v3State.activeProjectStep);
  if (els.v3SubpageTitle) els.v3SubpageTitle.textContent = copy.title;
  if (els.v3SubpageIntro) {
    els.v3SubpageIntro.textContent = copy.intro || "";
    els.v3SubpageIntro.hidden = !copy.intro;
  }
  if (subpage) {
    subpage.hidden = false;
    if (entering) subpage.scrollTop = 0;
  }
  renderV3StepCards();
  renderV3ProjectNextActions();
  renderV3ProjectSubpageScene(v3State.activeProjectStep);
  if (!entering) return;
  if (v3State.activeProjectStep === "compose") {
    els.v3PromptInput?.focus({ preventScroll: true });
  } else {
    els.v3CloseSubpageBtn?.focus({ preventScroll: true });
  }
}

function closeV3ProjectSubpage({ silent = false } = {}) {
  if (els.v3ProjectSubpage) els.v3ProjectSubpage.hidden = true;
  if (!silent) {
    els.v3StepCards?.querySelector("[data-v3-step]")?.focus();
  }
}

function renderV3StyleConfirmActions() {
  if (!els.v3ProjectNextActions) return;
  const project = v3State.currentProject;
  const refs = v3UsefulReferenceItems(project);
  const status = v3BrandMemoryStatus(project);
  const canSave = Boolean(project?.project_id && refs.length && !status.saved);
  els.v3ProjectNextActions.innerHTML = `
    <div class="v3-style-confirm-panel ${status.saved ? "saved" : "draft"}">
      <div>
        <span>保存这套风格</span>
        <strong>${status.saved ? "已保存到项目主页" : refs.length ? "确认当前方向" : "先选满意图"}</strong>
        <p>${status.saved ? "更新和复用入口在项目主页，不放在这里重复。" : refs.length ? "保存后，V3 会记住已选图片、风格描述和避开方向。" : "回到“选方向”，选中一张满意图片后再保存。"}</p>
      </div>
      <button class="button primary compact" type="button" data-v3-project-action="save_brand_style" ${canSave ? "" : "disabled"}>
        ${status.saved ? "已保存" : "确认并保存"}
      </button>
    </div>
  `;
}

function renderV3ProjectNextActions() {
  // const title = isEcommerce ? "缁х画鐢熸垚鐢靛晢鍥剧墖" : "缁х画鐢熸垚鍥剧墖";
  if (!els.v3ProjectNextActions) return;
  els.v3ProjectNextActions.innerHTML = "";
  const project = v3State.currentProject;
  if (!project?.project_id) {
    els.v3ProjectNextActions.hidden = true;
    return;
  }
  const job = v3State.currentJob;
  const projectScenario = v3ScenarioForTemplate(v3ProjectTemplateId(project));
  const planningOperation = v3ProjectPlanningOperation(project);
  if (planningOperation?.state === "planning") {
    els.v3ProjectNextActions.hidden = false;
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>正在整理本次需求</span>
          <strong>V3 中枢正在规划画面</strong>
          <p>项目已经记录这次规划。页面刷新或短暂断开后会继续核对同一项工作，不会重复提交。</p>
        </div>
      </div>
    `;
    return;
  }
  if (planningOperation?.state === "planning_failed" && planningOperation?.terminal === true) {
    clearV3RecoverPolling();
    clearV3ProgressTimer();
    v3State.loading = false;
    v3State.progressStartedAt = null;
    setV3Progress(
      "failed",
      v3PlanningFailureMessage(planningOperation),
      "warning",
    );
    if (els.v3CreateJobBtn) {
      els.v3CreateJobBtn.disabled = !v3ScenarioCanCreate(v3State.selectedScenario || "general_creative");
      els.v3CreateJobBtn.textContent = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative").createLabel;
    }
    els.v3ProjectNextActions.hidden = false;
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>本次规划未完成</span>
          <strong>${v3PlanningFailureMessage(planningOperation)}</strong>
          <p>项目历史已保留，不会自动重新提交。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="review_project_request">查看项目需求</button>
          </div>
        </div>
      </div>
    `;
    return;
  }
  if (v3FaceIntegrityReviewWithheldOperation(project, job)) {
    settleV3FaceIntegrityReviewWithheld(project, job);
    els.v3ProjectNextActions.hidden = false;
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>人工复核</span>
          <strong>图片已保留，等待人工确认</strong>
          <p>这次图片没有进入正式交付。请查看项目复核记录后再决定下一步。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="review_generation_history">查看复核记录</button>
          </div>
        </div>
      </div>
    `;
    return;
  }
  if (projectScenario === "photography") {
    els.v3ProjectNextActions.hidden = false;
    const isProfessionalSet = v3State.currentJob?.metadata?.specialized_execution_summary?.roles?.length === 3;
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>继续这个摄影项目</span>
          <strong>${isProfessionalSet ? "先查看每张作品的进度，再决定下一次拍摄。" : "可以继续拍摄新的作品。"}</strong>
          <p>${isProfessionalSet ? "三张专业套图必须分别完成；尚未提供可验证的角色续作信息时，不显示可能失效的续作按钮。" : "继续拍摄会保留在摄影师模板中，不会改成通用创意。"}</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="continue_photography" ${project?.project_id ? "" : "disabled"}>继续拍摄</button>
          </div>
        </div>
      </div>
    `;
    return;
  }
  // General and E-Commerce share the mainline continuation/held-state
  // renderer below.  Photography owns only the branch above and must never
  // hide or replace those shared actions.
  els.v3ProjectNextActions.hidden = false;
  const hasSelectedRefs = v3UsefulReferenceItems(project).length > 0;
  const hasSelectableJob = Boolean(v3State.currentJob?.job_id && Array.isArray(v3State.currentJob.candidates) && v3State.currentJob.candidates.length);
  const ecommerceActive = projectScenario === "ecommerce";
  const operation = v3EcommerceCurrentOperation(project, job);
  const jobOperation = job?.metadata?.current_operation;
  if (v3EcommerceAmbiguousProviderRequestHoldOperation(project, job)) {
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>需要确认生成条件</span>
          <strong>项目原图和人物绑定已保留</strong>
          <p>请查看当前项目的原图、人物绑定和需求后，再决定是否调整条件。系统不会自动重复提交。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="review_generation_conditions">查看生成条件</button>
          </div>
        </div>
      </div>
    `;
    els.v3ProjectNextActions.hidden = false;
    const action = els.v3ProjectNextActions.querySelector("[data-v3-project-action='review_generation_conditions']");
    action?.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      openV3GenerationConditionsReview();
    });
    return;
  }
  if (v3EcommerceDeliveryRouteUnavailableOperation(project, job)) {
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>当前交付路线不可用</span>
          <strong>项目和原始参考已保留</strong>
          <p>请查看当前项目的交付选项后，再决定是否调整需求或参考。系统不会自动重新提交。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="review_delivery_options">查看交付选项</button>
          </div>
        </div>
      </div>
    `;
    els.v3ProjectNextActions.hidden = false;
    const action = els.v3ProjectNextActions.querySelector("[data-v3-project-action='review_delivery_options']");
    action?.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      openV3DeliveryOptions();
    });
    return;
  }
  if (
    projectScenario === "ecommerce"
    && v3EcommerceSubmissionErrorForProject(project)
    && !v3EcommerceCurrentOperation(project, job)
    && !String(job?.job_id || "").trim()
  ) {
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>本次提交未完成</span>
          <strong>项目和历史图片已保留</strong>
          <p>请确认需求后再次尝试。系统不会自动重新提交。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="continue_same_style">打开编辑区</button>
          </div>
        </div>
      </div>
    `;
    els.v3ProjectNextActions.hidden = false;
    return;
  }
  if (v3EcommerceReviewWithheldFinalizationOperation(project, job)) {
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-continuation-panel">
        <div class="v3-continuation-main">
          <span>人工复核</span>
          <strong>图片已保留，等待人工确认</strong>
          <p>这次图片没有进入正式交付。请查看项目复核记录后再决定下一步。</p>
          <div class="v3-continuation-buttons">
            <button class="button primary compact" type="button" data-v3-project-action="review_generation_history">查看复核记录</button>
          </div>
        </div>
      </div>
    `;
    els.v3ProjectNextActions.hidden = false;
    return;
  }
  const needsProductInput = ecommerceActive && (
    String(operation?.state || "").trim().toLowerCase() === "needs_input"
    || (
      jobOperation
      && typeof jobOperation === "object"
      && String(jobOperation.state || "").trim().toLowerCase() === "needs_input"
    )
  );
  const phase4NoJobNeedsInput = needsProductInput
    && !String(job?.job_id || "").trim()
    && String(operation?.state || "").trim().toLowerCase() === "needs_input";
  const continuationReferenceUnavailable = ecommerceActive && (
    String(operation?.state || "").trim().toLowerCase() === "continuation_reference_unavailable"
    || (
      jobOperation
      && typeof jobOperation === "object"
      && String(jobOperation.state || "").trim().toLowerCase() === "continuation_reference_unavailable"
    )
  );
  const sourceAnalysisUnavailable = ecommerceActive && (
    String(operation?.state || "").trim().toLowerCase() === "source_analysis_unavailable"
    || (
      jobOperation
      && typeof jobOperation === "object"
      && String(jobOperation.state || "").trim().toLowerCase() === "source_analysis_unavailable"
    )
  );
  const status = String(job?.status || project?.latest_job_status || "").toLowerCase();
  const withheld = Boolean(job && v3JobDeliveryWithheld(job));
  const visibleCount = job ? v3JobVisibleImageCount(job) : 0;
  const expectedCount = job ? v3ExpectedImageCountForJob(job) : 0;
  const failure = job
    ? (v3IsActiveEcommerceTerminalReceipt(job) ? v3EcommerceTerminalReceiptMessage(job) : (v3ProviderFailureUserMessage(job) || v3EcommerceFailureMessage(job)))
    : "";
  const actionRows = [];
  let title = "继续完善这个项目";
  let detail = "可以补充商品信息、上传参考图，或继续生成。";

  if (sourceAnalysisUnavailable) {
    const sourceFailure = operation?.state === "source_analysis_unavailable" ? operation : jobOperation;
    title = "原图分析暂时不可用";
    detail = globalThis.AlchemyReceipts?.sourcePlanningMessage?.(sourceFailure?.failure_code)
      || "系统没有发送生图请求，也不会自动重复提交。请稍后回到编辑区，确认需求后手动再次生成。";
    actionRows.push(
      '<button class="button primary compact" type="button" data-v3-project-action="retry_source_analysis">稍后重试</button>',
      '<button class="button ghost compact" type="button" data-v3-project-action="return_to_project">返回项目</button>',
    );
  } else if (continuationReferenceUnavailable) {
    title = "已选延续方向需要确认";
    detail = "某张已选生成图不能作为这次续作方向。请回到项目参考区重新选择可用成片；原始商品图不会被要求重新上传。";
    actionRows.push(
      '<button class="button primary compact" type="button" data-v3-project-action="review_continuation_references">检查延续方向</button>',
      '<button class="button ghost compact" type="button" data-v3-project-action="return_to_project">返回项目</button>',
    );
  } else if (needsProductInput) {
    title = "商品原图需要重新确认";
    detail = v3EcommerceFailureMessage(job) || "当前商品参考图需要先处理；系统没有发送生图请求，也不会自动重复提交。";
    if (phase4NoJobNeedsInput) {
      actionRows.push(
        '<button class="button primary compact" type="button" data-v3-project-action="review_product_inputs">检查原图</button>',
      );
    } else {
      actionRows.push(
        '<button class="button primary compact" type="button" data-v3-project-action="edit_ecommerce_details">补充商品信息</button>',
        '<button class="button secondary compact" type="button" data-v3-project-action="upload_reference_continue">更换商品图</button>',
        '<button class="button ghost compact" type="button" data-v3-project-action="return_to_project">返回项目</button>',
      );
    }
  } else if (["blocked", "failed", "not_found"].includes(status) || operation?.state === "failed_no_delivery") {
    title = "这次暂时无法生成";
    detail = failure || "项目已保存。请检查商品图、补充信息，或重新尝试一次。";
    actionRows.push(
      '<button class="button primary compact" type="button" data-v3-project-action="edit_ecommerce_details">补充商品信息</button>',
      '<button class="button secondary compact" type="button" data-v3-project-action="upload_reference_continue">更换商品图</button>',
      '<button class="button ghost compact" type="button" data-v3-project-action="start_first_generation">重新尝试一次</button>',
    );
  } else if (withheld) {
    title = `图片已生成 · ${v3JobFinalDeliveryHoldLabel(job)}`;
    detail = v3JobFinalDeliveryNotice(job);
    actionRows.push(
      '<button class="button primary compact" type="button" data-v3-project-action="show_project_results">查看复核图</button>',
      '<button class="button secondary compact" type="button" data-v3-project-action="continue_same_style">修改后继续生成</button>',
      '<button class="button ghost compact" type="button" data-v3-project-action="edit_ecommerce_details">补充商品信息</button>',
      '<button class="button ghost compact" type="button" data-v3-project-action="return_to_project">返回项目</button>',
    );
  } else if (visibleCount > 0 && v3JobDeliverySettled(job)) {
    els.v3ProjectNextActions.hidden = v3State.activeProjectStep !== "compose";
    els.v3ProjectNextActions.innerHTML = `
      <div class="v3-delivery-callout">
        <strong>已交付 ${visibleCount}${expectedCount && visibleCount !== expectedCount ? ` / ${expectedCount}` : ""} 张</strong>
        <button class="button compact secondary" type="button" data-v3-project-action="show_project_results">查看本次结果</button>
      </div>
    `;
    return;
  } else {
    title = ecommerceActive ? "准备生成商品图片" : "准备生成图片";
    detail = ecommerceActive
      ? "上传商品参考图、写清需求并选择数量后即可开始；补充信息始终是可选的。"
      : "写清需求后即可开始生成。";
    actionRows.push(
      `<button class="button primary compact" type="button" data-v3-project-action="start_first_generation">${ecommerceActive ? "继续填写并生成" : "继续生成"}</button>`,
      `<button class="button secondary compact" type="button" data-v3-project-action="${ecommerceActive ? "upload_reference_continue" : "continue_same_style"}">${ecommerceActive ? "上传商品图" : "继续创作"}</button>`,
      '<button class="button ghost compact" type="button" data-v3-project-action="return_to_project">返回项目</button>',
    );
  }
  els.v3ProjectNextActions.innerHTML = `
    <div class="v3-continuation-panel">
      <div class="v3-continuation-main">
        <span>建议下一步</span>
        <strong>${escapeHtml(title)}</strong>
        <p>${escapeHtml(detail)}</p>
        <div class="v3-continuation-buttons">${actionRows.join("")}</div>
      </div>
    </div>
  `;
  els.v3ProjectNextActions.hidden = false;
}

function renderV3BrandMemoryPanel() {
  if (!els.v3BrandMemoryPanel) return;
  // Brand-memory management is intentionally secondary to the current
  // project loop. It remains available through its dedicated route/modal,
  // but does not compete with generation, selection, or continuation here.
  els.v3BrandMemoryPanel.hidden = true;
  els.v3BrandMemoryPanel.innerHTML = "";
  return;
  const project = v3State.currentProject;
  const refs = v3UsefulReferenceItems(project);
  const canSave = Boolean(project?.project_id && refs.length);
  const status = v3BrandMemoryStatus(project);
  els.v3BrandMemoryPanel.hidden = !(canSave || status.saved);
  if (!(canSave || status.saved)) {
    els.v3BrandMemoryPanel.innerHTML = "";
    return;
  }
  els.v3BrandMemoryPanel.innerHTML = `
    <div class="v3-brand-memory-copy">
      <span>${status.saved ? "长期风格已保存" : "可保存为长期风格"}</span>
      <strong>${status.saved ? escapeHtml(status.brandName) : "把当前方向沉淀成可复用风格"}</strong>
      <p>${status.saved ? `保存位置：Brand Memory ${escapeHtml(status.brandIdLabel || status.brandId)}。以后新项目选择沿用它时，会读取这组已确认图片、风格笔记和避开方向。` : "保存后，它不是一张图，而是一组可复用的视觉记忆：已选图片、参考图、风格描述和避开方向。"}</p>
      <p>${escapeHtml(v3BrandMemoryConsistencyCopy(status))}</p>
    </div>
    <div class="v3-brand-memory-actions-inline">
      <button class="button compact ${status.saved ? "secondary" : "primary"}" type="button" data-v3-brand-memory-action="open">
        ${status.saved ? "查看/更新风格" : "保存长期风格"}
      </button>
      <button class="button compact ghost" type="button" data-v3-brand-memory-action="reuse" ${status.saved && status.brandId ? "" : "disabled"}>
        用此风格新建项目
      </button>
    </div>
  `;
  return;
  const saved = v3TimelineHasType("brand_memory_confirmed");
  els.v3BrandMemoryPanel.innerHTML = `
    <div>
      <strong>${saved ? "已保存过品牌风格" : "这个方向可以长期沿用"}</strong>
      <p>${saved ? "你可以继续更新这组风格，让之后的新项目更一致。" : "确认后，之后的新项目也能沿用这些已选图片和参考图的感觉。"}</p>
    </div>
    <button class="button compact secondary" type="button" data-v3-brand-memory-action="open">
      ${saved ? "更新品牌风格" : "保存为品牌风格"}
    </button>
  `;
}

function handleV3BrandMemoryPanelClick(event) {
  const button = event.target.closest("[data-v3-brand-memory-action]");
  if (!button || button.disabled) return;
  if (button.dataset.v3BrandMemoryAction === "reuse") {
    v3SetBrandMemoryForNextProject();
    return;
  }
  openV3BrandMemoryProposal();
}

async function openV3BrandMemoryProposal() {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId) return;
  try {
    setV3Busy(true, "整理可保存的风格...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/brand-memory/proposal`, {
      method: "POST",
      body: {
        mode: v3State.currentProject?.linked_brand_id ? "append" : "create",
        target_brand_id: v3State.currentProject?.linked_brand_id || null,
        metadata: { frontend_surface: "commercial_v3_project_mode" },
      },
    });
    v3State.brandMemoryProposal = payload.proposal || null;
    if (payload.project) v3State.currentProject = payload.project;
    fillV3BrandMemoryModal(v3State.brandMemoryProposal);
    openV3BrandMemoryModal();
    renderV3ProjectDetail();
  } catch (error) {
    updateV3Notice(`暂时不能保存为品牌风格：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function fillV3BrandMemoryModal(proposal) {
  if (!proposal) return;
  if (els.v3BrandMemoryBrandNameInput) els.v3BrandMemoryBrandNameInput.value = proposal.brand_name_suggestion || v3State.currentProject?.title || "";
  if (els.v3BrandMemoryStyleSummaryInput) els.v3BrandMemoryStyleSummaryInput.value = proposal.style_summary || "";
  if (els.v3BrandMemoryKeepNotesInput) els.v3BrandMemoryKeepNotesInput.value = (proposal.keep_notes || []).join("\n");
  if (els.v3BrandMemoryAvoidNotesInput) els.v3BrandMemoryAvoidNotesInput.value = (proposal.avoid_notes || []).join("\n");
  if (els.v3BrandMemoryUsageScenesInput) els.v3BrandMemoryUsageScenesInput.value = (proposal.usage_scenes || []).join("\n");
  if (els.v3BrandMemoryReferenceSummary) {
    const imageCount = (proposal.reference_output_ids || []).length + (proposal.reference_asset_ids || []).length;
    els.v3BrandMemoryReferenceSummary.textContent = imageCount ? `参考了 ${imageCount} 个已确认方向` : "会根据当前项目目标保存风格";
  }
}

function openV3BrandMemoryModal() {
  if (!els.v3BrandMemoryModal) return;
  els.v3BrandMemoryModal.hidden = false;
  document.body.classList.add("modal-open");
  els.v3BrandMemoryModal.scrollTop = 0;
  window.setTimeout(() => els.v3BrandMemoryBrandNameInput?.focus?.(), 80);
}

function closeV3BrandMemoryModal() {
  if (!els.v3BrandMemoryModal) return;
  els.v3BrandMemoryModal.hidden = true;
  document.body.classList.remove("modal-open");
}

function v3TextareaLines(element) {
  return String(element?.value || "")
    .split(/\n|；|;/)
    .map((item) => item.trim())
    .filter(Boolean);
}

async function confirmV3BrandMemoryProposal(event) {
  event.preventDefault();
  const projectId = v3State.currentProject?.project_id;
  const proposal = v3State.brandMemoryProposal;
  if (!projectId || !proposal?.proposal_id) return;
  try {
    setV3Busy(true, "保存品牌风格...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/brand-memory/confirm`, {
      method: "POST",
      body: {
        proposal_id: proposal.proposal_id,
        edited_brand_name: els.v3BrandMemoryBrandNameInput?.value || "",
        edited_style_summary: els.v3BrandMemoryStyleSummaryInput?.value || proposal.style_summary || "",
        edited_keep_notes: v3TextareaLines(els.v3BrandMemoryKeepNotesInput),
        edited_avoid_notes: v3TextareaLines(els.v3BrandMemoryAvoidNotesInput),
        edited_usage_scenes: v3TextareaLines(els.v3BrandMemoryUsageScenesInput),
        metadata: { frontend_surface: "commercial_v3_project_mode" },
      },
    });
    if (payload.project) v3State.currentProject = payload.project;
    v3State.brandMemoryProposal = payload.proposal || null;
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true });
    closeV3BrandMemoryModal();
    v3State.activeProjectStep = "compose";
    renderV3ProjectDetail();
    if (els.v3ProjectSubpage && !els.v3ProjectSubpage.hidden) {
      renderV3ProjectNextActions();
      renderV3ProjectSubpageScene("compose");
    }
    updateV3Notice(payload.plain_summary || "已保存。以后新项目也可以沿用这个风格。", "success");
  } catch (error) {
    updateV3Notice(`保存品牌风格失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function handleV3ProjectActionClick(event) {
  const button = event.target.closest("[data-v3-project-action]");
  if (!button || button.disabled) return;
  const action = button.dataset.v3ProjectAction;
  if (!v3State.currentProject?.project_id) {
    showGlobalToast("请先新建或打开一个 V3 项目。", "warning");
    return;
  }
  if (action === "select_current_result") {
    selectV3Job();
    return;
  }
  if (action === "save_brand_style") {
    openV3BrandMemoryProposal();
    return;
  }
  if (action === "reuse_brand_style") {
    v3SetBrandMemoryForNextProject();
    return;
  }
  if (action === "return_to_project") {
    closeV3ProjectSubpage();
    return;
  }
  if (action === "review_generation_history") {
    closeV3ProjectSubpage({ silent: true });
    renderV3UsefulReferences();
    const target = els.v3ProjectOutputBoard || els.v3UsefulReferenceBoard;
    target?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    target?.querySelector?.("summary, button, a")?.focus?.({ preventScroll: true });
    updateV3Notice("图片已保留在项目复核记录中，未进入正式交付。", "info");
    return;
  }
  if (action === "review_delivery_options") {
    openV3DeliveryOptions();
    return;
  }
  if (action === "show_project_results") {
    openV3ProjectSubpage("review");
    return;
  }
  if (action === "review_continuation_references") {
    openV3ProjectReferences();
    updateV3Notice("请在已选延续方向或生成与复核历史中重新确认可用成片。系统不会自动重新提交生成。", "info");
    return;
  }
  if (action === "review_product_inputs") {
    setV3Busy(false);
    clearV3Progress();
    openV3ProjectReferences();
    updateV3Notice("请检查当前项目原图后，再决定是否修改需求或重新提交。", "info");
    return;
  }
  if (action === "retry_source_analysis") {
    setV3Busy(false);
    clearV3Progress();
    closeV3ProjectSubpage({ silent: true });
    openV3ProjectSubpage("compose");
    els.v3PromptInput?.focus?.({ preventScroll: true });
    updateV3Notice("原图分析暂时不可用。本次没有发送生图请求；请确认需求后手动再次点击生成。", "info");
    return;
  }
  if (action === "edit_ecommerce_details") {
    if (els.v3EcommerceAdvanced) els.v3EcommerceAdvanced.open = true;
    els.v3EcommerceAdvanced?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    els.v3EcommerceSpecsInput?.focus?.({ preventScroll: true });
    updateV3Notice("请补充已经确认的商品事实，或更换商品参考图后再尝试。", "info");
    return;
  }
  const projectScenario = v3ScenarioForTemplate(v3ProjectTemplateId(v3State.currentProject));
  const currentOperation = v3ProjectCurrentOperation(v3State.currentProject);
  if (v3State.selectedScenario !== projectScenario) setV3Scenario(projectScenario);
  const goal = v3State.currentProject.user_goal || v3State.currentProject.short_summary || "";
  if (action === "review_project_request") {
    setV3Busy(false);
    clearV3Progress();
    openV3ProjectSubpage("compose");
    els.v3PromptInput?.focus?.({ preventScroll: true });
    updateV3Notice("请确认项目需求和参考图后，再明确点击生成。系统不会自动重复提交。", "info");
    return;
  }
  if (action === "continue_photography") {
    if (els.v3PromptInput && !els.v3PromptInput.value.trim()) els.v3PromptInput.value = goal;
    els.v3PromptInput?.focus();
    updateV3Notice("已回到摄影师工作区。确认本次需求后即可继续拍摄。", "info");
    return;
  }
  if (action === "continue_same_style") {
    setV3ContinuationGenerationDefaults();
    if (els.v3PromptInput) {
      els.v3PromptInput.value = v3State.selectedScenario === "ecommerce"
        ? `参考这个项目已确认的商品信息和画面方向，继续制作一张完整商品图片。${goal ? ` 目标：${goal}` : ""}`
        : els.v3PromptInput.value.trim() || goal || "继续生成图片。";
      els.v3PromptInput.focus();
    }
    openV3ProjectSubpage("compose");
    updateV3Notice(v3State.selectedScenario === "ecommerce" ? "已准备好继续制作。确认需求和数量后点击生成即可。" : "已切到同风格续作。确认需求后点击生成即可。", "info");
    return;
  }
  if (action === "upload_reference_continue") {
    if (els.v3PromptInput && !els.v3PromptInput.value.trim()) {
      els.v3PromptInput.value = v3State.selectedScenario === "ecommerce"
        ? (goal || "参考我上传的商品图，继续制作同项目风格的完整商品图片。")
        : (goal || "参考我上传的图片，继续生成同项目风格的图片。");
    }
    if (els.v3AssetInput) els.v3AssetInput.click();
    updateV3Notice(v3State.selectedScenario === "ecommerce" ? "可以上传或更换商品图。参考图会留在这个电商项目里。" : "可以上传新参考图，这次生成会参考它；满意后可选为项目方向。", "info");
    return;
  }
  if (action === "start_first_generation") {
    if (els.v3PromptInput && !els.v3PromptInput.value.trim()) {
      els.v3PromptInput.value = goal;
      els.v3PromptInput.focus();
    }
    openV3ProjectSubpage("compose");
    const ecommerceRecovery = projectScenario === "ecommerce" && ["failed_no_delivery", "needs_input", "continuation_reference_unavailable", "source_analysis_unavailable"].includes(String(currentOperation?.state || ""));
    if (ecommerceRecovery) {
      updateV3Notice(currentOperation?.state === "needs_input" ? "已打开编辑区。请先检查原始商品图，删除失效或重复的商品图，重新上传正确商品图后再生成。" : currentOperation?.state === "continuation_reference_unavailable" ? "已打开编辑区。请先检查已选延续方向，重新确认可用成片后再生成。" : currentOperation?.state === "source_analysis_unavailable" ? "已打开编辑区。原图分析暂时不可用；本次没有发送生图请求，确认后可手动再次生成。" : "已打开恢复编辑区。请先确认原始商品图和需求，再明确点击生成。", "info");
      return;
    }
    updateV3Notice(v3State.selectedScenario === "ecommerce" ? "已打开生成区，正在开始生成新电商图。" : "已打开生成区，正在开始生成第一组图片。", "info");
    void generateV3Job();
    return;
  }
}

function renderV3ProjectTimeline() {
  if (!els.v3ProjectTimeline) return;
  const items = Array.isArray(v3State.projectTimeline) ? v3State.projectTimeline : [];
  els.v3ProjectTimeline.innerHTML = "";
  els.v3ProjectTimeline.classList.toggle("empty-v3-list", items.length === 0);
  if (!items.length) {
    els.v3ProjectTimeline.textContent = v3State.currentProject ? "还没有新的项目动作。" : "项目开始后，关键动作会显示在这里。";
    return;
  }
  items.slice(-5).reverse().forEach((item) => {
    const row = document.createElement("div");
    row.className = "v3-project-timeline-row";
    const certification = item?.metadata?.review_certification;
    const certificationNotice = certification && typeof certification === "object"
      ? `<p class="v3-result-scene">${escapeHtml(v3ReviewCertificationNotice(certification))}</p>`
      : "";
    row.innerHTML = `
      <div class="v3-history-meta">
        <span>${escapeHtml(item.title || "项目动作")}</span>
        <span>${escapeHtml(formatDate(item.created_at))}</span>
      </div>
      <p>${escapeHtml(item.summary || "V3 已更新项目进度。")}</p>
      ${certificationNotice}
    `;
    els.v3ProjectTimeline.appendChild(row);
  });
}

async function archiveV3Project(projectId) {
  if (!projectId) return;
  const currentTitle = v3State.currentProject?.project_id === projectId ? v3State.currentProject?.title : "";
  const confirmationText = `归档${currentTitle ? `「${currentTitle}」` : "这个项目"}？归档后它不会出现在最近项目里。`;
  const ok = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!ok) return;
  try {
    setV3Busy(true, "归档项目中...");
    const payload = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/archive`, {
      method: "POST",
      body: { metadata: { frontend_surface: "commercial_v3_project_mode" } },
    });
    const archivedProject = payload.project || null;
    v3State.projects = v3State.projects.filter((item) => item.project_id !== projectId);
    writeV3LocalProjects(v3State.projects);
    if (v3State.currentProject?.project_id === projectId) {
      v3State.currentProject = archivedProject;
      v3State.currentJob = null;
      v3State.selectedResult = null;
      v3State.projectTimeline = [];
      openV3Home({ silent: true });
    } else {
      renderV3Projects();
    }
    updateV3Notice("项目已归档，最近项目里不会再显示。", "success");
  } catch (error) {
    updateV3Notice(`项目归档失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

async function deleteV3Project(projectId) {
  if (!projectId) return;
  const project = v3State.currentProject?.project_id === projectId
    ? v3State.currentProject
    : v3State.projects.find((item) => item?.project_id === projectId);
  const title = v3ProjectDisplayTitle(project, "这个项目");
  const confirmationText = `确定删除「${title}」吗？\n\n这个项目、项目记录和项目里的图片会从 V3 删除，用来释放服务器空间。此操作不可恢复。`;
  const ok = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!ok) return;
  try {
    setV3Busy(true, "正在删除项目...");
    updateV3Notice("正在删除项目和对应图片，请稍等。", "info");
    await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
    v3State.projects = v3State.projects.filter((item) => item?.project_id !== projectId);
    v3State.imageHistory = (v3State.imageHistory || []).filter((item) => String(item?.project_id || item?.metadata?.project_id || "") !== projectId);
    v3State.projectOutputs = (v3State.projectOutputs || []).filter((item) => String(item?.project_id || item?.metadata?.project_id || "") !== projectId);
    v3State.projectOutputItems = (v3State.projectOutputItems || []).filter((item) => String(item?.project_id || item?.metadata?.project_id || "") !== projectId);
    writeV3LocalProjects(v3State.projects);
    if (v3State.activeHistoryProjectId === projectId) closeV3ProjectHistoryModal();
    if (v3State.currentProject?.project_id === projectId) {
      v3State.currentProject = null;
      v3State.currentJob = null;
      v3State.selectedResult = null;
      v3State.projectTimeline = [];
      v3State.projectOutputs = [];
      v3State.projectOutputsSurface = "none";
      v3State.activeProjectStep = "compose";
      closeV3ProjectSubpage({ silent: true });
      openV3Home({ silent: true });
    }
    renderV3Projects();
    renderV3History();
    renderV3HeroHistory();
    updateV3Notice("项目已删除，相关 V3 图片已清理。", "success");
  } catch (error) {
    updateV3Notice(`项目删除失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function handleV3ProjectClick(event) {
  const actionButton = event.target.closest("[data-v3-project-action]");
  if (actionButton) {
    event.preventDefault();
    event.stopPropagation();
    const projectId = actionButton.dataset.v3ProjectId || "";
    if (actionButton.dataset.v3ProjectAction === "delete_project") {
      deleteV3Project(projectId);
      return;
    }
    if (actionButton.dataset.v3ProjectAction === "archive_project") {
      archiveV3Project(projectId);
      return;
    }
    if (actionButton.dataset.v3ProjectAction === "load_more_projects") {
      loadV3Projects({ silent: false, loadMore: true }).catch((error) => {
        showGlobalToast(`更多项目加载失败：${friendlyError(error)}`, "warning");
      });
      return;
    }
    if (actionButton.dataset.v3ProjectAction === "open_project") {
      if (v3State.projectOpening) return;
      openV3Project(projectId);
      return;
    }
  }
  const card = event.target.closest("[data-v3-project-id]");
  if (!card) return;
  if (v3State.projectOpening) return;
  openV3Project(card.dataset.v3ProjectId);
}

function handleV3HistoryClick(event) {
  if (event.target.closest("[data-v3-history-load-more]")) {
    event.preventDefault();
    event.stopPropagation();
    loadV3Projects({ silent: false, loadMore: true }).catch((error) => {
      showGlobalToast(`更多项目加载失败：${friendlyError(error)}`, "warning");
    });
    return;
  }
  const projectButton = event.target.closest("[data-v3-history-project]");
  const directProjectId = projectButton?.dataset.v3HistoryProject || "";
  if (directProjectId) {
    event.preventDefault();
    event.stopPropagation();
    if (v3State.projectOpening) return;
    openV3Project(directProjectId);
    return;
  }
  const groupButton = event.target.closest("button[data-v3-history-project-group]");
  const projectId = groupButton?.dataset.v3HistoryProjectGroup || "";
  if (projectId) openV3ProjectHistoryModal(projectId);
}

function v3LatestProjectJobId(project = v3State.currentProject) {
  const timeline = Array.isArray(v3State.projectTimeline) ? v3State.projectTimeline : [];
  const generatedTimelineJob = [...timeline]
    .reverse()
    .find((item) => item?.item_type === "job_generated" && (item.job_id || item.related_job_id));
  if (generatedTimelineJob) return generatedTimelineJob.job_id || generatedTimelineJob.related_job_id || "";
  const jobIds = Array.isArray(project?.job_ids) ? project.job_ids.filter(Boolean) : [];
  return jobIds.length ? jobIds[jobIds.length - 1] : "";
}

function v3EcommerceReceiptForProject(project = v3State.currentProject) {
  const receipt = v3State.ecommerceSubmissionReceipt;
  const projectId = String(project?.project_id || "").trim();
  const isEcommerce = v3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce";
  if (!isEcommerce || !projectId || receipt?.projectId !== projectId || !receipt?.jobId) return null;
  return receipt;
}

function v3EcommerceSubmissionErrorForProject(project = v3State.currentProject) {
  return Boolean(
    v3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce"
      && project?.project_id
      && v3State.ecommerceSubmissionErrorProjectId === project.project_id,
  );
}

function v3SetEcommerceSubmissionReceipt(projectId, jobId) {
  if (!projectId || !jobId) return;
  v3State.ecommerceSubmissionReceipt = { projectId: String(projectId), jobId: String(jobId) };
}

function v3DetachProjectOutputRequestOwner() {
  v3State.imageHistoryLoading = false;
  v3State.projectOutputsRequest = null;
  v3State.projectOutputsRequestOwner = null;
  v3State.projectOutputsRequestKey = "";
  if (els.v3RefreshHistoryBtn) els.v3RefreshHistoryBtn.disabled = false;
}

function v3StartEcommerceGenerationSession(projectId) {
  const normalizedProjectId = String(projectId || "").trim();
  const receipt = {
    projectId: normalizedProjectId,
    epoch: Number(v3State.ecommerceGenerationEpoch || 0) + 1,
  };
  v3State.ecommerceGenerationEpoch = receipt.epoch;
  v3State.ecommerceGenerationSession = receipt;
  v3State.projectRecoveryKey = "";
  v3DetachProjectOutputRequestOwner();
  v3State.ecommerceSubmissionReceipt = null;
  v3State.ecommerceSubmissionDiagnostic = "";
  v3State.ecommerceSubmissionErrorProjectId = "";
  v3State.currentJob = null;
  v3State.selectedResult = null;
  clearV3RecoverPolling();
  clearV3Progress();
  setV3Busy(false);
  updateV3Notice("", "info");
  if (String(v3State.currentProject?.project_id || "") === normalizedProjectId) {
    v3State.currentProject = {
      ...v3State.currentProject,
      metadata: {
        ...(v3State.currentProject.metadata || {}),
        current_operation: {
          state: "planning",
          terminal: false,
          pending: true,
          next_actions: [],
        },
      },
    };
  }
  renderV3Job(null);
  return receipt;
}

function v3EcommerceGenerationSessionOwns(receipt) {
  return Boolean(
    receipt
      && v3State.ecommerceGenerationSession
      && v3State.ecommerceGenerationEpoch === receipt.epoch
      && v3State.ecommerceGenerationSession.projectId === receipt.projectId
      && String(v3State.currentProject?.project_id || "") === receipt.projectId,
  );
}

function v3GenerationSessionOwns(shouldContinue) {
  return typeof shouldContinue !== "function" || shouldContinue();
}

function v3IsTerminalJob(job) {
  return ["blocked", "failed", "not_found"].includes(String(job?.status || "").trim().toLowerCase());
}

function v3IsActiveEcommerceTerminalReceipt(job = v3State.currentJob) {
  const receipt = v3EcommerceReceiptForProject();
  return Boolean(receipt && String(job?.job_id || "") === receipt.jobId && v3IsTerminalJob(job));
}

function v3EcommerceTerminalReceiptMessage(job) {
  if (job?.metadata?.image_billing?.status === "blocked") return v3ImageBillingNotice(job);
  const operation = job?.metadata?.current_operation;
  if (String(operation?.state || "").trim().toLowerCase() === "needs_input") {
    return v3EcommerceFailureMessage(job) || "商品原图需要重新确认后再手动尝试。";
  }
  return "本次未获得可交付图片。项目和原始参考已保留，请确认需求后再次尝试。";
}

function v3SettleEcommerceTerminalReceipt(job) {
  if (!v3IsActiveEcommerceTerminalReceipt(job)) return false;
  clearV3RecoverPolling();
  clearV3ProgressTimer();
  v3State.progressStartedAt = null;
  v3State.progressDetail = "";
  setV3Busy(false);
  setV3Progress("failed", v3EcommerceTerminalReceiptMessage(job), "warning", { forceNotice: true });
  return true;
}

function openV3ProjectReferences() {
  closeV3ProjectSubpage({ silent: true });
  renderV3UsefulReferences();
  const panel = els.v3UsefulReferenceBoard?.closest("details");
  if (!panel) return;
  panel.open = true;
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
  panel.querySelector("summary")?.focus({ preventScroll: true });
}

function openV3DeliveryOptions() {
  openV3ProjectReferences();
  document.body.dataset.v3DeliveryOptionsSurface = "open";
  updateV3Notice("请查看项目参考和历史记录后，再决定下一步。系统不会自动重新提交。", "info");
}

function openV3GenerationConditionsReview() {
  v3SettleEcommerceAmbiguousProviderRequestHold();
  openV3ProjectReferences();
  document.body.dataset.v3GenerationConditionsSurface = "open";
  updateV3Notice("请确认项目原图、人物绑定和需求后，再明确点击生成。系统不会自动重复提交。", "info");
}

function v3SettleEcommerceDeliveryRouteUnavailable() {
  if (!v3EcommerceDeliveryRouteUnavailableOperation(v3State.currentProject, v3State.currentJob)) return false;
  clearV3RecoverPolling();
  clearV3ProgressTimer();
  v3State.progressStartedAt = null;
  v3State.progressDetail = "";
  v3State.ecommerceSubmissionReceipt = null;
  v3State.currentJob = null;
  v3State.selectedResult = null;
  setV3Busy(false);
  setV3Progress("failed", "当前交付路线不可用。项目和原始参考已保留，请查看交付选项。", "warning", { forceNotice: true });
  if (els.v3ProjectSubpage?.hidden) openV3ProjectSubpage("review");
  return true;
}

function v3SettleEcommerceAmbiguousProviderRequestHold() {
  if (!v3EcommerceAmbiguousProviderRequestHoldOperation(v3State.currentProject, v3State.currentJob)) return false;
  clearV3RecoverPolling();
  clearV3ProgressTimer();
  v3State.progressStartedAt = null;
  v3State.progressDetail = "";
  v3State.ecommerceSubmissionReceipt = null;
  v3State.currentJob = null;
  v3State.selectedResult = null;
  setV3Busy(false);
  setV3Progress("failed", "本次请求未进入交付。项目原图和人物绑定已保留，请查看生成条件。", "warning", { forceNotice: true });
  if (els.v3ProjectSubpage?.hidden) openV3ProjectSubpage("review");
  return true;
}

function v3SettleEcommerceSubmissionError(error) {
  v3State.ecommerceSubmissionDiagnostic = String(error?.message || error || "");
  v3State.ecommerceSubmissionReceipt = null;
  v3State.ecommerceSubmissionErrorProjectId = v3State.currentProject?.project_id || "";
  v3State.currentJob = null;
  v3State.selectedResult = null;
  clearV3RecoverPolling();
  clearV3ProgressTimer();
  v3State.progressStartedAt = null;
  v3State.progressDetail = "";
  setV3Busy(false);
  setV3Progress("failed", "本次提交未完成。项目和原始参考已保留，请确认需求后再次尝试。", "warning", { forceNotice: true });
  renderV3Job(null);
}

function v3JobHasVisibleImages(job) {
  return v3CurrentJobImageItems(job).length > 0;
}

async function restoreV3LatestProjectJob(project = v3State.currentProject, { silent = true, shouldContinue = null, throwOnError = false, retryStatus = false } = {}) {
  if (!v3GenerationSessionOwns(shouldContinue)) return null;
  const signal = v3ProjectDetailSignal(project?.project_id);
  const token = getVeyraToken();
  const owns = () => !signal?.aborted && getVeyraToken() === token && v3GenerationSessionOwns(shouldContinue);
  const readJob = (jobId) => {
    const path = `${v3ApiBase}/jobs/${encodeURIComponent(jobId)}`;
    const load = () => readWithTimeout(request, path, { signal });
    return retryStatus ? retryV3Read(load, owns) : load();
  };
  const receipt = v3EcommerceReceiptForProject(project);
  if (receipt) {
    if (v3State.currentJob?.job_id === receipt.jobId) {
      if (!v3GenerationSessionOwns(shouldContinue)) return null;
      v3SettleEcommerceTerminalReceipt(v3State.currentJob);
      return v3State.currentJob;
    }
    try {
      const job = await readJob(receipt.jobId);
      if (!job || !owns()) return null;
      v3State.currentJob = job;
      v3State.selectedResult = null;
      v3SettleEcommerceTerminalReceipt(job);
      return job;
    } catch (error) {
      if (throwOnError) throw error;
      if (!silent) showGlobalToast(`V3 project images could not be restored: ${friendlyError(error)}`, "warning");
      return v3State.currentJob?.job_id === receipt.jobId ? v3State.currentJob : null;
    }
  }
  const jobId = v3LatestProjectJobId(project);
  if (!jobId) return null;
  if (!v3GenerationSessionOwns(shouldContinue)) return null;
  if (v3State.currentJob?.job_id === jobId && v3JobDeliverySettled(v3State.currentJob) && v3JobHasVisibleImages(v3State.currentJob)) {
    return v3State.currentJob;
  }
  try {
    const job = await readJob(jobId);
    if (!job || !owns()) return null;
    if (["blocked", "failed", "not_found"].includes(String(job?.status || "").trim().toLowerCase())) {
      const recovered = v3RecoveredJobFromProjectOutputs(jobId, job, { allowPartial: true });
      if (recovered) {
        if (!v3GenerationSessionOwns(shouldContinue)) return null;
        v3State.currentJob = recovered;
        v3State.selectedResult = null;
        return recovered;
      }
    }
    if (!v3JobDeliverySettled(job)) {
      if (!v3GenerationSessionOwns(shouldContinue)) return null;
      v3State.currentJob = job;
      // A background job has no delivery to restore yet, but it is still the
      // authoritative result of opening this project.  Return it explicitly
      // so the caller can start recovery without relying on transient UI
      // state that may be redrawn while the project workspace opens.
      return job;
    }
    if (job?.status === "generated" && v3JobHasVisibleImages(job)) {
      if (!v3GenerationSessionOwns(shouldContinue)) return null;
      v3State.currentJob = job;
      v3State.selectedResult = null;
      return job;
    }
    const recovered = v3RecoveredJobFromProjectOutputs(jobId, job);
    if (recovered) {
      if (!v3GenerationSessionOwns(shouldContinue)) return null;
      v3State.currentJob = recovered;
      v3State.selectedResult = null;
      return recovered;
    }
    const recoveredLatest = v3RecoveredLatestVisibleProjectOutputs(project, job);
    if (recoveredLatest) {
      if (!v3GenerationSessionOwns(shouldContinue)) return null;
      v3State.currentJob = recoveredLatest;
      v3State.selectedResult = null;
      return recoveredLatest;
    }
  } catch (error) {
    if (throwOnError) throw error;
    if (!silent) showGlobalToast(`V3 project images could not be restored: ${friendlyError(error)}`, "warning");
  }
  return null;
}

function v3ProjectJobNeedsRecovery(job) {
  const status = String(job?.status || "");
  return Boolean(
    job?.job_id
    && !v3JobDeliverySettled(job)
    && !v3JobHasTerminalOutcome(job)
    && !["blocked", "failed", "not_found"].includes(status),
  );
}

function resumeV3ActiveProjectJobRecovery(job = v3State.currentJob) {
  const projectId = String(v3State.currentProject?.project_id || "");
  const jobId = String(job?.job_id || "");
  if (!projectId || !jobId || !v3ProjectJobNeedsRecovery(job)) return;
  const recoveryKey = `${projectId}:${jobId}`;
  if (v3State.projectRecoveryKey === recoveryKey) return;
  v3State.projectRecoveryKey = recoveryKey;
  const expectedCount = v3ExpectedImageCountForJob(job);
  setV3Busy(true, "正在恢复后台生成...");
  setV3Progress("recovering", "正在恢复仍在后台完成的图片任务，避免重复生成。", "info", { forceNotice: true });
  void recoverV3GeneratedJob(projectId, jobId, new Error("v3_background_generation_pending"), {
    expectedCount,
    followToTerminal: true,
    shouldContinue: () => (
      v3State.projectRecoveryKey === recoveryKey
      && v3State.currentProject?.project_id === projectId
    ),
  })
    .then(async (generated) => {
      if (v3State.projectRecoveryKey !== recoveryKey || v3State.currentProject?.project_id !== projectId) return;
      await completeV3GeneratedJob(generated, [], v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative"), {
        expectedCount,
        shouldContinue: () => (
          v3State.projectRecoveryKey === recoveryKey
          && v3State.currentProject?.project_id === projectId
        ),
      });
    })
    .catch((error) => {
      if (v3State.currentProject?.project_id !== projectId) return;
      if (String(error?.message || error) === "v3_project_recovery_replaced") return;
      updateV3Notice(`V3 暂时没有读到完成结果：${friendlyError(error)}。项目已保留，页面会继续保持为可恢复状态。`, "warning");
    })
    .finally(() => {
      if (v3State.projectRecoveryKey !== recoveryKey) return;
      v3State.projectRecoveryKey = "";
      if (v3State.currentProject?.project_id !== projectId) return;
      clearV3RecoverPolling();
      clearV3ProgressTimer();
      setV3Busy(false);
    });
}

// Doc173 library-first Visual Asset browser surface.  These calls intentionally
// use only the library-level asset and explicit project-binding APIs.
function v3VisualAssetsPath() {
  return `${v3ApiBase}/visual-assets`;
}

function v3VisualAssetPath(visualAssetId) {
  return `${v3VisualAssetsPath()}/${encodeURIComponent(visualAssetId)}`;
}

function v3ProjectVisualAssetBindingsPath(projectId) {
  return `${v3ApiBase}/projects/${encodeURIComponent(projectId)}/visual-asset-bindings`;
}

function v3VisualAssetErrorMessage(error) {
  const raw = String(error?.message || error || "");
  let detail = raw;
  try {
    const parsed = JSON.parse(raw);
    detail = parsed?.detail?.code || parsed?.detail?.message || parsed?.detail || raw;
  } catch (_error) {
    // Gateway HTML and raw transport details are deliberately not user-facing.
  }
  const code = String(detail || "").toLowerCase();
  if (code.includes("root_source_asset_not_ready")) return "源图还在保存或检查中。请稍后刷新，准备好后再建立资产。";
  if (code.includes("prepare_unavailable") || code.includes("timeout") || code.includes("503") || code.includes("502")) return "标准建模服务暂时不可用。资产已保留，请稍后刷新后再试。";
  if (code.includes("version_not_ready") || code.includes("activation_not_confirmed")) return "这套人物参考尚未通过全部检查，暂时不能启用。";
  if (code.includes("binding") || code.includes("channel_conflict")) return "这个项目当前的视觉资产选择发生变化。请刷新后重新确认。";
  if (code.includes("not_found") || code.includes("404")) return "没有找到这项视觉资产。请刷新资产库后再试。";
  if (code.includes("unsupported") || code.includes("mime") || code.includes("format")) return "图片格式不支持或图片不够清晰。请改用 PNG、JPG 或 WebP 图片。";
  return "这一步暂时没有完成。已保存的信息不会丢失，请刷新后重试。";
}

function v3VisualAssetPreparationFailureMessage(code) {
  const normalized = String(code || "").trim().toLowerCase();
  if (normalized === "remote_brain_unavailable") {
    return "共享创意大脑暂时不可用，标准建模尚未开始。原图已保存，请稍后重新开始。";
  }
  if (normalized === "remote_brain_unauthorized") {
    return "共享创意大脑的连接配置未通过认证，标准建模尚未开始。请先检查运行配置，再重新开始。";
  }
  if (normalized.includes("planning_blocked")) {
    return "共享创意规划没有完成，标准建模尚未开始。原图已保存，请稍后重新开始。";
  }
  if (normalized.includes("generation_failed")) {
    return "标准视角生成没有完成。原图已保存，可以稍后重新处理。";
  }
  if (normalized.includes("no_passing_front_candidate")) {
    return "正面标准参考没有通过共享检查。可以保留原图，调整源图后重新处理。";
  }
  if (normalized.includes("supplementary_view_failed")) {
    return "左前45°、右前45°或侧面90°标准参考没有完成共享检查。可以稍后重新处理。";
  }
  return "这次没有形成可启用的标准参考。原图已保存，可以重新处理。";
}

function v3VisualAssetViewLabel(role) {
  return {
    standard_front: "正面",
    left_front_25: "左前25°",
    three_quarter: "左前45°",
    profile: "侧面90°",
    right_front_25: "右前25°",
    reverse_three_quarter: "右前45°",
    rear_head: "后脑 / 背面",
  }[role] || "视角";
}

const v3CharacterCardModuleOrder = ["face_identity", "expression_set", "body_silhouette"];
const v3CharacterCardModuleMeta = {
  face_identity: {
    title: "人物脸部基础",
    detail: "建立同一个人物在正面、45°、侧面和背面等正式角度下仍然稳定的脸部与头部参考。",
    slots: [
      ["face.front", "正面"],
      ["face.front_three_quarter", "左前45°"],
      ["face.profile", "侧面"],
      ["face.reverse_three_quarter", "右前45°"],
      ["face.rear_head", "后脑 / 背面"],
    ],
  },
  expression_set: {
    title: "表情组",
    detail: "在同一个人物基础上准备中性、开心笑、愤怒和悲伤等常用表情。",
    slots: [
      ["expression.neutral", "中性"],
      ["expression.laugh", "开心笑"],
      ["expression.anger", "愤怒"],
      ["expression.sad", "悲伤"],
    ],
  },
  body_silhouette: {
    title: "身形与全身关系",
    detail: "建立正面、侧面和背面的全身关系，供服装和场景项目保持人物一致。",
    slots: [
      ["body.front_full", "正面全身"],
      ["body.side_full", "侧面全身"],
      ["body.rear_full", "背面全身"],
    ],
  },
};

function v3CharacterCardForAsset(asset) {
  return asset?.character_card && typeof asset.character_card === "object" ? asset.character_card : null;
}

function v3CharacterCardModuleStatus(card, module) {
  return String(card?.[`${module}_status`] || "empty");
}

function v3CharacterCardProofVerified(record) {
  if (!record || typeof record !== "object") return false;
  return Boolean(
    record.activation_eligible === true
      || record.formal_completion_verified === true
      || record.formal_slot_receipt_verified === true
      || record.formal_verified === true
  );
}

function v3CharacterCardStatusLabel(status, proofRecord = null) {
  if (String(status || "empty") === "winner_selected") {
    return v3CharacterCardProofVerified(proofRecord) ? "已完成" : "待确认";
  }
  return {
    empty: "尚未建立",
    preparing: "正在生成",
    reviewing: "等待确认",
    partial: "部分完成",
    active: "已完成",
    stale: "需要更新",
    blocked: "需要重新处理",
  }[status] || "等待处理";
}

function v3CharacterCardAssetFailureMessage(asset) {
  const card = v3CharacterCardForAsset(asset);
  const pendingMcp = (Array.isArray(card?.pending_mcp_handoff_ids) && card.pending_mcp_handoff_ids.length)
    || (Array.isArray(asset?.latest_preparation?.mcp_handoff_ids) && asset.latest_preparation.mcp_handoff_ids.length);
  if (pendingMcp) return "本地生成已经准备好，图片完成后会自动回到这张角色卡；请在本地 MCP 专用会话继续，完成后再从这里继续。";
  if (card?.resume_available) return "这一部分连续尝试后暂时暂停，已完成的内容已保留，可以从断点继续。";
  return v3VisualAssetPreparationFailureMessage(asset?.latest_preparation?.failure_code);
}

function v3CharacterCardSlot(card, slotKey) {
  const slot = card?.slots?.[slotKey];
  if (slot) return slot;
  return { state: "empty", available: false };
}

function v3CharacterCardSlotPreview(card, slotKey) {
  const slot = v3CharacterCardSlot(card, slotKey);
  if (slot.preview_url || slot.download_url) return slot.preview_url || slot.download_url;
  if (slotKey === "expression.neutral") {
    const front = v3CharacterCardSlot(card, "face.front");
    return front.preview_url || front.download_url || "";
  }
  return "";
}

function v3CharacterCardNextExpressionSlot(card) {
  const required = [
    ["expression.laugh", "laugh"],
    ["expression.anger", "anger"],
    ["expression.sad", "sad"],
  ];
  const next = required.find(([slotKey]) => {
    const slot = v3CharacterCardSlot(card, slotKey);
    return !["winner_selected", "active"].includes(String(slot.state || "empty")) || !slot.available;
  });
  return next ? next[1] : "";
}

function v3CharacterCardStagePrerequisite(card, module) {
  const status = v3CharacterCardModuleStatus(card, module);
  if (module === "face_identity") return { allowed: true, status };
  const faceActive = v3CharacterCardModuleStatus(card, "face_identity") === "active";
  if (module === "expression_set") {
    return { allowed: faceActive, status, reason: "请先完成并确认启用人物脸部基础。" };
  }
  const expressionActive = v3CharacterCardModuleStatus(card, "expression_set") === "active";
  return {
    allowed: faceActive && expressionActive,
    status,
    reason: "请先完成并确认启用前面的两部分。",
  };
}

function v3CharacterCardModuleAction(module, card) {
  const status = v3CharacterCardModuleStatus(card, module);
  const prerequisite = v3CharacterCardStagePrerequisite(card, module);
  const busy = Boolean(v3State.visualAssetBusy);
  if (status === "preparing" || v3State.characterCardBusyModule === module) {
    return `<button class="button compact secondary" type="button" disabled>正在处理本部分…</button>`;
  }
  if (status === "reviewing") {
    const action = module === "face_identity" ? "activate-face" : "activate-module";
    const label = module === "face_identity" ? "确认启用脸部基础" : `确认启用${v3CharacterCardModuleMeta[module].title}`;
    return `<button class="button compact primary" type="button" data-v3-character-card-action="${action}" data-v3-character-card-module="${module}" ${busy ? "disabled" : ""}>${label}</button>`;
  }
  if (status === "active") {
    return `<span class="v3-character-card-complete">✓ 这一部分已完成</span>`;
  }
  const label = status === "blocked" || status === "partial" || status === "stale" ? "从断点继续" : `开始${v3CharacterCardModuleMeta[module].title}`;
  return `<button class="button compact secondary" type="button" data-v3-character-card-action="prepare" data-v3-character-card-module="${module}" ${!prerequisite.allowed || busy ? "disabled" : ""}>${label}</button>`;
}

function renderV3CharacterCardWorkspace() {
  const panel = els.v3CharacterCardWorkspace;
  const assetId = String(v3State.visualAssetWorkflowAssetId || "").trim();
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === assetId);
  if (!panel || !asset) {
    if (panel) panel.hidden = true;
    return;
  }
  const card = v3CharacterCardForAsset(asset);
  if (!card) {
    panel.hidden = false;
    if (els.v3CharacterCardTitle) els.v3CharacterCardTitle.textContent = "标准人物角色卡暂不可用";
    if (els.v3CharacterCardDetail) els.v3CharacterCardDetail.textContent = "这个旧资产还没有角色卡状态，刷新资产后再试。";
    if (els.v3CharacterCardModules) els.v3CharacterCardModules.innerHTML = "<div class=\"v3-character-card-empty\">当前资产没有可读取的角色卡。</div>";
    return;
  }
  panel.hidden = false;
  document.querySelectorAll("input[name=\"v3CharacterCardBodySource\"]").forEach((input) => {
    input.checked = input.value === (v3State.characterCardBodySource || "brain_inferred");
  });
  if (els.v3CharacterCardBodyFacts) {
    els.v3CharacterCardBodyFacts.hidden = (v3State.characterCardBodySource || "brain_inferred") !== "user_described";
  }
  if (els.v3CharacterCardGenerationChannelInput) {
    els.v3CharacterCardGenerationChannelInput.value = v3State.characterCardGenerationChannel === "mcp" ? "mcp" : "provider";
  }
  const moduleStatuses = v3CharacterCardModuleOrder.map((module) => v3CharacterCardModuleStatus(card, module));
  const activeCount = moduleStatuses.filter((status) => status === "active").length;
  const lifecycleBlocked = asset.lifecycle_status === "blocked";
  const preparingModule = v3CharacterCardModuleOrder.find((module) => v3CharacterCardModuleStatus(card, module) === "preparing") || v3State.characterCardBusyModule;
  const waitingModule = v3CharacterCardModuleOrder.find((module) => v3CharacterCardModuleStatus(card, module) === "reviewing");
  const progress = activeCount === 3 ? 100 : Math.min(96, activeCount * 33 + (preparingModule ? 16 : waitingModule ? 28 : 0));
  const nextModule = v3CharacterCardModuleOrder.find((module) => v3CharacterCardModuleStatus(card, module) !== "active") || "body_silhouette";
  const nextMeta = v3CharacterCardModuleMeta[nextModule];
  if (els.v3CharacterCardTitle) els.v3CharacterCardTitle.textContent = `${asset.display_name} · 标准人物角色卡`;
  if (els.v3CharacterCardDetail) {
    els.v3CharacterCardDetail.textContent = lifecycleBlocked
      ? v3CharacterCardAssetFailureMessage(asset)
      : activeCount === 3
      ? "三部分都已完成。以后在专业项目中选择这个人物资产即可保持人物一致。"
      : "每个固定位置都会保留。生成完成后，图片会回到对应位置；你可以分次完成，也可以一键按顺序准备。";
  }
  if (els.v3CharacterCardStatus) {
    els.v3CharacterCardStatus.textContent = lifecycleBlocked
      ? "本次未完成"
      : waitingModule ? `等待确认：${v3CharacterCardModuleMeta[waitingModule].title}` : activeCount === 3 ? "角色卡已完成" : `${activeCount}/3 部分已完成`;
  }
  if (els.v3CharacterCardProgressFill) els.v3CharacterCardProgressFill.style.width = `${progress}%`;
  if (els.v3CharacterCardProgressText) {
    els.v3CharacterCardProgressText.textContent = lifecycleBlocked
      ? "这次没有形成可用的标准参考，原图已保留，可重新开始"
      : activeCount === 3
      ? "人物角色卡已完成"
      : waitingModule
        ? `请确认启用：${v3CharacterCardModuleMeta[waitingModule].title}`
        : `下一步：${nextMeta.title}`;
  }
  if (els.v3CharacterCardModules) {
    els.v3CharacterCardModules.innerHTML = v3CharacterCardModuleOrder.map((module, index) => {
      const meta = v3CharacterCardModuleMeta[module];
      const status = v3CharacterCardModuleStatus(card, module);
      const prerequisite = v3CharacterCardStagePrerequisite(card, module);
      const slots = meta.slots.map(([slotKey, label]) => {
        const slot = v3CharacterCardSlot(card, slotKey);
        const preview = v3CharacterCardSlotPreview(card, slotKey);
        const state = String(slot.state || "empty");
        const media = preview
          ? `<button class="v3-character-card-slot-media" type="button" data-v3-character-card-action="preview" data-v3-character-card-slot="${slotKey}" aria-label="查看${label}"><img data-v3-character-card-media="${escapeHtml(v3MediaUrl(preview))}" alt="${escapeHtml(label)}" loading="lazy" /></button>`
          : `<div class="v3-character-card-slot-placeholder"><span>${state === "preparing" ? "正在生成" : state === "blocked" ? "可从断点继续" : "空位"}</span></div>`;
        return `<article class="v3-character-card-slot" data-state="${escapeHtml(state)}">
          ${media}
          <div class="v3-character-card-slot-label"><strong>${escapeHtml(label)}</strong><small>${escapeHtml(v3CharacterCardStatusLabel(state, slot))}</small></div>
        </article>`;
      }).join("");
      return `<section class="v3-character-card-module" data-v3-character-card-module="${module}" data-state="${escapeHtml(status)}">
        <div class="v3-character-card-module-head">
          <div class="v3-character-card-module-index">${index + 1}</div>
          <div><h5>${escapeHtml(meta.title)}</h5><p>${escapeHtml(meta.detail)}</p></div>
          <span class="state-pill">${escapeHtml(v3CharacterCardStatusLabel(status))}</span>
        </div>
        <div class="v3-character-card-slots">${slots}</div>
        <div class="v3-character-card-module-footer">
          <small>${status === "active" ? "已完成，可用于后续专业项目。" : !prerequisite.allowed ? prerequisite.reason : "这一部分会交给共享中枢和共享检查流程完成。"}</small>
          <div class="v3-character-card-module-actions">${v3CharacterCardModuleAction(module, card)}</div>
        </div>
      </section>`;
    }).join("");
    els.v3CharacterCardModules.querySelectorAll("img[data-v3-character-card-media]").forEach((image) => {
      bindImageWithFallback(image, [image.dataset.v3CharacterCardMedia], { emptyAlt: image.alt || "角色卡图片暂不可用" });
    });
  }
  const bodyReady = v3CharacterCardStagePrerequisite(card, "body_silhouette").allowed;
  if (els.v3CharacterCardBodyControls) els.v3CharacterCardBodyControls.hidden = !bodyReady || activeCount === 3;
  if (els.v3CharacterCardRunAllBtn) {
    els.v3CharacterCardRunAllBtn.disabled = Boolean(v3State.visualAssetBusy) || activeCount === 3;
    els.v3CharacterCardRunAllBtn.textContent = activeCount === 3 ? "角色卡已完成" : v3State.characterCardRunAll ? "继续按顺序准备" : "一键按顺序准备";
  }
}

function v3CharacterCardBodyPayload() {
  const sourceClass = v3State.characterCardBodySource || "brain_inferred";
  const payload = { stage: "body_silhouette", source_class: sourceClass };
  if (sourceClass === "user_described") payload.body_facts = String(els.v3CharacterCardBodyFacts?.value || "").trim();
  return payload;
}

async function runV3CharacterCardStage(module, { runAll = false } = {}) {
  const assetId = String(v3State.visualAssetWorkflowAssetId || "").trim();
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === assetId);
  const card = v3CharacterCardForAsset(asset);
  const prerequisite = v3CharacterCardStagePrerequisite(card, module);
  if (!assetId || !asset || !prerequisite.allowed || v3State.visualAssetBusy) {
    if (!prerequisite.allowed && prerequisite.reason) updateV3Notice(prerequisite.reason, "warning");
    return;
  }
  if (module === "body_silhouette" && v3State.characterCardBodySource === "user_described" && !String(els.v3CharacterCardBodyFacts?.value || "").trim()) {
    updateV3Notice("请先补充身形说明，或选择“根据现有资料判断”。", "warning");
    return;
  }
  v3State.visualAssetBusy = true;
  v3State.characterCardBusyModule = module;
  v3State.characterCardRunAll = Boolean(runAll || v3State.characterCardRunAll);
  v3State.visualAssetWorkflowStage = `character_card_${module}`;
  startV3VisualAssetWorkflowTimer();
  renderV3VisualAssetLibrary();
  let advanceAfterStage = false;
  try {
    const statusBefore = v3CharacterCardModuleStatus(card, module);
    const payload = module === "body_silhouette" ? v3CharacterCardBodyPayload() : { stage: module };
    if (module === "expression_set") {
      const expression = v3CharacterCardNextExpressionSlot(card);
      if (expression) payload.expression = expression;
    }
    payload.generation_channel = v3State.characterCardGenerationChannel === "mcp" ? "mcp" : "provider";
    if (statusBefore === "blocked" || statusBefore === "partial" || statusBefore === "stale") {
      payload.resume = true;
    }
    await request(`${v3VisualAssetPath(assetId)}/character-card/prepare`, { method: "POST", body: payload });
    await loadV3VisualAssets({ silent: true, force: true });
    const prepared = v3State.visualAssets.find((item) => item.visual_asset_id === assetId);
    const preparedCard = v3CharacterCardForAsset(prepared);
    const preparedStatus = v3CharacterCardModuleStatus(preparedCard, module);
    const failed = prepared?.lifecycle_status === "blocked"
      || preparedStatus === "blocked"
      || (preparedStatus === "partial" && preparedCard?.last_failed_module === module);
    advanceAfterStage = Boolean(v3State.characterCardRunAll)
      && !failed
      && !["blocked", "reviewing"].includes(preparedStatus);
    if (failed) {
      updateV3Notice(v3CharacterCardAssetFailureMessage(prepared), "warning");
    } else {
      updateV3Notice(`${v3CharacterCardModuleMeta[module].title}已返回共享流程结果，请查看角色卡下一步。`, "success");
    }
  } catch (error) {
    updateV3Notice(v3VisualAssetErrorMessage(error), "warning");
  } finally {
    v3State.visualAssetBusy = false;
    v3State.characterCardBusyModule = "";
    renderV3VisualAssetLibrary();
    if (advanceAfterStage) runNextV3CharacterCardModule();
  }
}

async function activateV3CharacterCardModule(module) {
  const assetId = String(v3State.visualAssetWorkflowAssetId || "").trim();
  if (!assetId || v3State.visualAssetBusy) return;
  v3State.visualAssetBusy = true;
  v3State.characterCardBusyModule = module;
  renderV3VisualAssetLibrary();
  let advanceAfterActivation = false;
  try {
    await request(`${v3VisualAssetPath(assetId)}/character-card/activate`, {
      method: "POST",
      body: { module, confirm_activation: true },
    });
    await loadV3VisualAssets({ silent: true, force: true });
    advanceAfterActivation = v3State.characterCardRunAll;
    updateV3Notice(`${v3CharacterCardModuleMeta[module].title}已启用。`, "success");
  } catch (error) {
    updateV3Notice(v3VisualAssetErrorMessage(error), "warning");
  } finally {
    v3State.visualAssetBusy = false;
    v3State.characterCardBusyModule = "";
    renderV3VisualAssetLibrary();
    if (advanceAfterActivation) runNextV3CharacterCardModule();
  }
}

function runNextV3CharacterCardModule() {
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === v3State.visualAssetWorkflowAssetId);
  const card = v3CharacterCardForAsset(asset);
  if (!card || v3State.visualAssetBusy) return;
  const next = v3CharacterCardModuleOrder.find((module) => v3CharacterCardModuleStatus(card, module) !== "active");
  if (!next) {
    v3State.characterCardRunAll = false;
    renderV3VisualAssetLibrary();
    return;
  }
  if (v3CharacterCardModuleStatus(card, next) === "reviewing") return;
  void runV3CharacterCardStage(next, { runAll: true });
}

function startV3CharacterCardRunAll() {
  v3State.characterCardRunAll = true;
  runNextV3CharacterCardModule();
}

function handleV3CharacterCardAction(event) {
  const actionTarget = event.target.closest("[data-v3-character-card-action]");
  if (!actionTarget || actionTarget.disabled) return;
  const action = actionTarget.dataset.v3CharacterCardAction || "";
  const module = actionTarget.dataset.v3CharacterCardModule || "";
  if (action === "prepare" && module) void runV3CharacterCardStage(module);
  if (action === "activate-face" && module) void activateV3CharacterCardModule(module);
  if (action === "activate-module" && module) void activateV3CharacterCardModule(module);
  if (action === "preview") {
    const asset = v3State.visualAssets.find((item) => item.visual_asset_id === v3State.visualAssetWorkflowAssetId);
    const card = v3CharacterCardForAsset(asset);
    const slotKey = actionTarget.dataset.v3CharacterCardSlot || "";
    const preview = v3CharacterCardSlotPreview(card, slotKey);
    if (preview) openImageLightbox({ id: `character-card-${slotKey}`, title: v3CharacterCardModuleMeta[slotKey.split(".")[0]]?.title || "人物角色卡", url: v3MediaUrl(preview), downloadUrl: v3MediaUrl(card?.slots?.[slotKey]?.download_url || preview), previewUrl: v3MediaUrl(preview), thumbnailUrl: v3MediaUrl(preview), format: "png" });
  }
}

function openV3CharacterCard(visualAssetId) {
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === visualAssetId);
  if (!asset) {
    updateV3Notice("没有找到这个人物资产，请刷新资产库后重试。", "warning");
    return;
  }
  v3State.visualAssetWorkflowAssetId = visualAssetId;
  v3State.visualAssetWorkflowStage = "character_card";
  v3State.visualAssetLibraryCreateOpen = false;
  v3State.characterCardRunAll = false;
  v3State.characterCardGenerationChannel = els.v3CharacterCardGenerationChannelInput?.value === "mcp" ? "mcp" : "provider";
  if (els.v3CharacterCardBodyFacts) els.v3CharacterCardBodyFacts.value = "";
  renderV3VisualAssetLibrary();
  window.setTimeout(() => {
    els.v3CloseCharacterCardBtn?.focus?.({ preventScroll: true });
  }, 0);
}

function closeV3CharacterCard() {
  if (v3State.visualAssetBusy) return;
  clearV3VisualAssetWorkflowTimer();
  v3State.visualAssetWorkflowAssetId = "";
  v3State.visualAssetWorkflowStage = "idle";
  v3State.characterCardRunAll = false;
  renderV3VisualAssetLibrary();
}

function v3VisualAssetLifecycleLabel(asset) {
  const status = String(asset?.lifecycle_status || "draft");
  const preparation = asset?.latest_preparation || null;
  if (status === "active" && asset?.available_for_projects) {
    return { title: "已启用，可用于项目", detail: "此版本可被项目明确选择；项目会在生成时冻结使用的版本。" };
  }
  if (status === "review" && preparation?.version_id) {
    return { title: "等待你确认启用", detail: "三个视角已完成共享检查。确认后，才会出现在项目选择列表中。" };
  }
  if (status === "blocked") {
    return {
      title: "需要重新处理",
      detail: v3CharacterCardAssetFailureMessage(asset),
    };
  }
  if (status === "preparing") {
    return { title: "正在建立标准建模", detail: "正在通过共享流程准备并检查固定视角，请不要重复提交。" };
  }
  if (status === "archived") {
    return { title: "已归档", detail: "已归档的资产不会用于后续项目，历史任务不会受影响。" };
  }
  return { title: "需要建立标准建模", detail: "源图已经保存。下一步会准备正面、左前45°、右前45°和侧面90°等固定参考。" };
}

function v3VisualAssetIsActive(asset) {
  return Boolean(asset?.available_for_projects && asset?.lifecycle_status === "active" && asset?.active_version_id);
}

function v3VisualAssetCreateMissingRequirements() {
  const missing = [];
  if (!(els.v3VisualAssetNameInput?.value || "").trim()) missing.push("资产名称");
  if (!Array.isArray(v3State.visualAssetSourceFiles) || !v3State.visualAssetSourceFiles.length) missing.push("人物源图");
  if (!(els.v3VisualAssetIntentInput?.value || "").trim()) missing.push("建模说明");
  if (!els.v3VisualAssetConsentInput?.checked) missing.push("使用授权确认");
  return missing;
}

function renderV3VisualAssetCreateReadiness() {
  const missing = v3VisualAssetCreateMissingRequirements();
  const attempted = Boolean(v3State.visualAssetCreateAttempted);
  const busy = Boolean(v3State.visualAssetBusy);
  const feedback = String(v3State.visualAssetCreateFeedback || "").trim();
  if (els.v3VisualAssetCreateFeedback) {
    if (busy) {
      els.v3VisualAssetCreateFeedback.hidden = false;
      els.v3VisualAssetCreateFeedback.dataset.tone = "info";
      els.v3VisualAssetCreateFeedback.textContent = "正在保存源图并建立人物资产，请不要重复提交。";
    } else if (feedback) {
      els.v3VisualAssetCreateFeedback.hidden = false;
      els.v3VisualAssetCreateFeedback.dataset.tone = attempted ? "warning" : "info";
      els.v3VisualAssetCreateFeedback.textContent = feedback;
    } else if (attempted && missing.length) {
      els.v3VisualAssetCreateFeedback.hidden = false;
      els.v3VisualAssetCreateFeedback.dataset.tone = "muted";
      els.v3VisualAssetCreateFeedback.textContent = `还需完成：${missing.join("、")}。完成后即可保存人物资产。`;
    } else if (!missing.length) {
      els.v3VisualAssetCreateFeedback.hidden = false;
      els.v3VisualAssetCreateFeedback.dataset.tone = "success";
      els.v3VisualAssetCreateFeedback.textContent = "资料已完整，可以保存人物资产。";
    } else {
      els.v3VisualAssetCreateFeedback.hidden = true;
      els.v3VisualAssetCreateFeedback.textContent = "";
    }
  }
  if (els.v3VisualAssetCreateBtn) {
    els.v3VisualAssetCreateBtn.disabled = busy;
    els.v3VisualAssetCreateBtn.textContent = busy ? "正在保存并打开人物角色卡…" : "保存源图并打开人物角色卡";
  }
  const invalid = (element, isMissing) => {
    if (!element) return;
    if (attempted && isMissing) element.setAttribute("aria-invalid", "true");
    else element.removeAttribute("aria-invalid");
  };
  invalid(els.v3VisualAssetNameInput, missing.includes("资产名称"));
  invalid(els.v3VisualAssetRootInput, missing.includes("人物源图"));
  invalid(els.v3VisualAssetIntentInput, missing.includes("建模说明"));
  invalid(els.v3VisualAssetConsentInput, missing.includes("使用授权确认"));
}

function clearV3VisualAssetWorkflowTimer() {
  if (v3State.visualAssetWorkflowTimer) {
    window.clearInterval(v3State.visualAssetWorkflowTimer);
    v3State.visualAssetWorkflowTimer = null;
  }
}

function startV3VisualAssetWorkflowTimer() {
  clearV3VisualAssetWorkflowTimer();
  v3State.visualAssetWorkflowStartedAt = Date.now();
  v3State.visualAssetWorkflowTimer = window.setInterval(() => {
    renderV3VisualAssetWorkflow();
    const asset = v3State.visualAssets.find((item) => item.visual_asset_id === v3State.visualAssetWorkflowAssetId);
    const card = v3CharacterCardForAsset(asset);
    const characterCardPreparing = v3CharacterCardModuleOrder.some(
      (module) => v3CharacterCardModuleStatus(card, module) === "preparing"
    );
    if ((asset?.lifecycle_status === "preparing" || characterCardPreparing) && !v3State.visualAssetsLoading) {
      void loadV3VisualAssets({ silent: true, force: true });
    }
  }, 700);
}

function v3VisualAssetWorkflowProgressPercent() {
  const elapsed = Math.max(0, Date.now() - Number(v3State.visualAssetWorkflowStartedAt || Date.now()));
  if (elapsed < 5000) return 18;
  if (elapsed < 20000) return 42;
  if (elapsed < 60000) return 68;
  return 84;
}

function renderV3VisualAssetWorkflow() {
  // The Character Card is now the authoritative Professional preparation
  // surface. Keep the legacy nodes for old links/tests, but never render a
  // second, competing three-view workflow beside the fixed slot card.
  if (els.v3VisualAssetWorkflowPanel) els.v3VisualAssetWorkflowPanel.hidden = true;
  renderV3CharacterCardWorkspace();
  return;

  const panel = els.v3VisualAssetWorkflowPanel;
  const assetId = String(v3State.visualAssetWorkflowAssetId || "").trim();
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === assetId);
  if (!panel || !asset) {
    if (panel) panel.hidden = true;
    return;
  }
  panel.hidden = false;
  const status = String(asset.lifecycle_status || "draft");
  const preparing = status === "preparing" || Boolean(v3State.visualAssetBusy && v3State.visualAssetWorkflowStage === "preparing");
  if (preparing && !v3State.visualAssetWorkflowTimer) startV3VisualAssetWorkflowTimer();
  if (!preparing && !v3State.visualAssetBusy && v3State.visualAssetWorkflowTimer) clearV3VisualAssetWorkflowTimer();
  const preparation = asset.latest_preparation || {};
  const views = Array.isArray(preparation.anchor_views) ? preparation.anchor_views : [];
  const reviewed = status === "review" || status === "active";
  const active = status === "active" && Boolean(asset.active_version_id);
  const blocked = status === "blocked";
  if (els.v3VisualAssetWorkflowTitle) {
    els.v3VisualAssetWorkflowTitle.textContent = preparing
      ? `正在建立「${asset.display_name}」的标准人物资产`
      : active
        ? `「${asset.display_name}」已经启用`
        : reviewed
          ? `「${asset.display_name}」已经完成标准建模`
          : blocked
            ? `「${asset.display_name}」这次没有完成`
            : `已保存「${asset.display_name}」，准备开始标准建模`;
  }
  if (els.v3VisualAssetWorkflowDetail) {
    els.v3VisualAssetWorkflowDetail.textContent = preparing
      ? "共享流程正在生成并检查三个标准视角。请留在这里，不需要重复点击。"
      : active
        ? "这个人物资产现在可以在专业项目中选择使用。"
        : reviewed
          ? "三个标准视角已经完成共享检查。确认启用后，它才会出现在项目选择中。"
          : blocked
            ? "这次没有形成可启用的标准参考。可以在这里重新开始，原始源图不会丢失。"
            : "源图已保存。点击下面的按钮即可开始生成和检查三个标准视角。";
  }
  if (els.v3VisualAssetWorkflowProgress) {
    const percent = preparing ? v3VisualAssetWorkflowProgressPercent() : (active || reviewed ? 100 : blocked ? 100 : 8);
    els.v3VisualAssetWorkflowProgress.style.setProperty("--v3-asset-progress", `${percent}%`);
    els.v3VisualAssetWorkflowProgress.setAttribute("aria-valuenow", String(percent));
    els.v3VisualAssetWorkflowProgress.setAttribute("aria-valuetext", preparing ? "正在建立标准人物资产" : active ? "人物资产已启用" : reviewed ? "标准建模完成，等待确认启用" : blocked ? "标准建模未完成，可重新处理" : "准备开始标准建模");
    els.v3VisualAssetWorkflowProgress.classList.toggle("is-running", preparing);
  }
  if (els.v3VisualAssetWorkflowSteps) {
    const viewStatus = views.length
      ? views.map((view) => `${v3VisualAssetViewLabel(view.view_role)}：${view.active ? "已完成" : "未完成"}`).join(" · ")
      : "等待共享流程返回三个视角的检查结果";
    const steps = [
      { title: "源图已保存", state: "done" },
      { title: preparing ? "正在生成三个标准视角" : "生成三个标准视角", state: preparing ? "active" : (reviewed || active || blocked ? "done" : "next") },
      { title: preparing ? "正在进行共享检查" : `三视角检查：${viewStatus}`, state: preparing ? "active" : (reviewed || active ? "done" : blocked ? "blocked" : "next") },
      { title: active ? "已确认启用" : "最后一步：确认启用", state: active ? "done" : reviewed ? "next" : "next" },
    ];
    els.v3VisualAssetWorkflowSteps.innerHTML = steps.map((step) => `<div class="v3-visual-asset-workflow-step" data-state="${step.state}"><span aria-hidden="true"></span><strong>${escapeHtml(step.title)}</strong></div>`).join("");
  }
  if (els.v3VisualAssetWorkflowActivateBtn) {
    els.v3VisualAssetWorkflowActivateBtn.hidden = active || !reviewed;
    els.v3VisualAssetWorkflowActivateBtn.disabled = preparing || !reviewed || v3State.visualAssetBusy;
  }
  if (els.v3VisualAssetWorkflowRetryBtn) {
    els.v3VisualAssetWorkflowRetryBtn.hidden = preparing || active || reviewed;
    els.v3VisualAssetWorkflowRetryBtn.disabled = v3State.visualAssetBusy;
  }
}

function clearV3VisualAssetCreateFeedback() {
  resetV3VisualAssetWorkflowForNewDraft();
  v3State.visualAssetCreateFeedback = "";
  v3State.visualAssetCreateAttempted = false;
  renderV3VisualAssetCreateReadiness();
}

function resetV3VisualAssetWorkflowForNewDraft() {
  if (v3State.visualAssetBusy) return;
  clearV3VisualAssetWorkflowTimer();
  v3State.visualAssetWorkflowAssetId = "";
  v3State.visualAssetWorkflowStage = "idle";
  v3State.visualAssetWorkflowStartedAt = null;
  renderV3VisualAssetWorkflow();
}

function openV3VisualAssetLibraryDialog({ focusBuilder = false } = {}) {
  if (v3State.workspaceMode !== "professional") return;
  const dialog = els.v3VisualAssetLibraryDialog;
  if (!dialog) return;
  if (focusBuilder) {
    v3State.visualAssetLibraryCreateOpen = true;
    v3State.visualAssetLibraryExistingOpen = false;
    v3State.visualAssetWorkflowAssetId = "";
    v3State.visualAssetWorkflowStage = "idle";
    clearV3VisualAssetCreateFeedback();
  }
  renderV3VisualAssetLibrary();
  if (!dialog.open) dialog.showModal();
  document.body.classList.add("modal-open");
  void loadV3VisualAssets({ silent: true, force: true });
  if (!focusBuilder) return;
  window.setTimeout(() => {
    els.v3VisualAssetCreateForm?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    els.v3VisualAssetNameInput?.focus?.({ preventScroll: true });
  }, 0);
}

function closeV3VisualAssetLibraryDialog() {
  if (els.v3VisualAssetLibraryDialog?.open) els.v3VisualAssetLibraryDialog.close();
  releaseV3ScrollLockAfterNativeDialogClose();
}

function handleV3VisualAssetLibraryDialogClose() {
  releaseV3ScrollLockAfterNativeDialogClose();
}

function closeV3VisualAssetBindingDialog() {
  if (els.v3VisualAssetBindingDialog?.open) els.v3VisualAssetBindingDialog.close();
  releaseV3ScrollLockAfterNativeDialogClose();
}

function handleV3VisualAssetBindingDialogClose() {
  releaseV3ScrollLockAfterNativeDialogClose();
}

function openV3VisualAssetLibraryFromBindingDialog() {
  closeV3VisualAssetBindingDialog();
  openV3VisualAssetLibraryDialog({ focusBuilder: true });
}

async function loadV3VisualAssets({ silent = true, force = false } = {}) {
  if (v3State.visualAssetsLoading || (v3State.visualAssetsLoaded && !force)) return v3State.visualAssets;
  v3State.visualAssetsLoading = true;
  v3State.visualAssetsError = "";
  renderV3VisualAssetLibrary();
  renderV3ProjectVisualAssetPanel();
  try {
    const payload = await request(v3VisualAssetsPath());
    v3State.visualAssets = Array.isArray(payload?.visual_assets) ? payload.visual_assets : [];
    v3State.visualAssetsLoaded = true;
    const serverPreparingAsset = v3State.visualAssets.find((asset) => asset.lifecycle_status === "preparing");
    if (serverPreparingAsset && !v3State.visualAssetWorkflowAssetId) {
      v3State.visualAssetWorkflowAssetId = serverPreparingAsset.visual_asset_id;
      v3State.visualAssetWorkflowStage = "preparing";
    }
    if (!v3State.selectedVisualAssetId || !v3State.visualAssets.some((asset) => asset.visual_asset_id === v3State.selectedVisualAssetId)) {
      v3State.selectedVisualAssetId = v3State.visualAssets.find((asset) => v3VisualAssetIsActive(asset))?.visual_asset_id || "";
    }
  } catch (error) {
    v3State.visualAssetsError = v3VisualAssetErrorMessage(error);
    if (!silent) showGlobalToast(v3State.visualAssetsError, "error");
  } finally {
    v3State.visualAssetsLoading = false;
    renderV3VisualAssetLibrary();
    renderV3ProjectVisualAssetPanel();
  }
  return v3State.visualAssets;
}

const V3_VISUAL_ASSET_MAX_SOURCE_FILES = 2;

function isV3VisualAssetImageFile(file) {
  const mediaType = String(file?.type || "").toLowerCase();
  const filename = String(file?.name || "").toLowerCase();
  return /^(image\/(png|jpeg|webp))$/.test(mediaType) || /\.(png|jpe?g|webp)$/.test(filename);
}

function clearV3VisualAssetSourcePreviews() {
  (Array.isArray(v3State.visualAssetSourcePreviewUrls) ? v3State.visualAssetSourcePreviewUrls : []).forEach((url) => {
    if (url) URL.revokeObjectURL(url);
  });
  v3State.visualAssetSourcePreviewUrls = [];
}

function clearV3VisualAssetSourceFiles() {
  clearV3VisualAssetSourcePreviews();
  v3State.visualAssetSourceFiles = [];
  v3State.visualAssetPrimarySourceIndex = 0;
  v3State.visualAssetSourceFeedback = "";
  v3State.visualAssetCreateFeedback = "";
  v3State.visualAssetCreateAttempted = false;
  if (els.v3VisualAssetRootInput) els.v3VisualAssetRootInput.value = "";
  renderV3VisualAssetSourceFiles();
}

function handleV3VisualAssetSourceFiles(event) {
  const selected = Array.from(event?.target?.files || []).filter(isV3VisualAssetImageFile);
  if (event?.target) event.target.value = "";
  if (!selected.length) {
    const message = "请选择 PNG、JPG 或 WebP 人物图片。";
    v3State.visualAssetSourceFeedback = message;
    renderV3VisualAssetSourceFiles();
    showGlobalToast(message, "warning");
    return;
  }
  const current = Array.isArray(v3State.visualAssetSourceFiles) ? v3State.visualAssetSourceFiles : [];
  const combined = [...current, ...selected];
  const fingerprints = combined.map((file) => `${file.name || "source"}:${file.size || 0}:${file.lastModified || 0}`);
  if (new Set(fingerprints).size !== fingerprints.length) {
    const message = "同一张人物源图无需重复添加。";
    v3State.visualAssetSourceFeedback = message;
    renderV3VisualAssetSourceFiles();
    showGlobalToast(message, "warning");
    return;
  }
  if (combined.length > V3_VISUAL_ASSET_MAX_SOURCE_FILES) {
    const message = "一个人物资产最多使用 2 张源图：主原型和一张补充参考。请先移除不需要的图片。";
    v3State.visualAssetSourceFeedback = message;
    renderV3VisualAssetSourceFiles();
    showGlobalToast(message, "warning");
    return;
  }
  resetV3VisualAssetWorkflowForNewDraft();
  v3State.visualAssetSourceFiles = combined;
  const currentPreviewUrls = Array.isArray(v3State.visualAssetSourcePreviewUrls) ? v3State.visualAssetSourcePreviewUrls : [];
  v3State.visualAssetSourcePreviewUrls = [...currentPreviewUrls, ...selected.map((file) => URL.createObjectURL(file))];
  v3State.visualAssetSourceFeedback = "";
  v3State.visualAssetCreateFeedback = "";
  v3State.visualAssetCreateAttempted = false;
  if (v3State.visualAssetPrimarySourceIndex >= combined.length) v3State.visualAssetPrimarySourceIndex = 0;
  renderV3VisualAssetSourceFiles();
  updateV3Notice(
    combined.length === 1
      ? "已选择主原型。你也可以再添加一张补充参考，帮助校准首个标准视角。"
      : "已选择主原型和补充参考。后续三视角会使用固定、可验证的证据预算。",
    "info",
  );
}

function handleV3VisualAssetSourceListClick(event) {
  const button = event.target.closest("[data-v3-visual-asset-source-action]");
  if (!button || button.disabled) return;
  const index = Number(button.dataset.v3VisualAssetSourceIndex);
  if (!Number.isInteger(index) || index < 0 || index >= v3State.visualAssetSourceFiles.length) return;
  if (button.dataset.v3VisualAssetSourceAction === "primary") {
    v3State.visualAssetPrimarySourceIndex = index;
    v3State.visualAssetSourceFeedback = "";
    renderV3VisualAssetSourceFiles();
    updateV3Notice("已更新主原型。补充参考只用于校准首个标准视角。", "info");
    return;
  }
  if (button.dataset.v3VisualAssetSourceAction === "remove") {
    resetV3VisualAssetWorkflowForNewDraft();
    const previewUrls = Array.isArray(v3State.visualAssetSourcePreviewUrls) ? v3State.visualAssetSourcePreviewUrls : [];
    const [removedPreviewUrl] = previewUrls.splice(index, 1);
    if (removedPreviewUrl) URL.revokeObjectURL(removedPreviewUrl);
    v3State.visualAssetSourcePreviewUrls = previewUrls;
    v3State.visualAssetSourceFiles = v3State.visualAssetSourceFiles.filter((_, itemIndex) => itemIndex !== index);
    if (index === v3State.visualAssetPrimarySourceIndex) {
      v3State.visualAssetPrimarySourceIndex = 0;
    } else if (index < v3State.visualAssetPrimarySourceIndex) {
      v3State.visualAssetPrimarySourceIndex -= 1;
    }
    v3State.visualAssetSourceFeedback = "";
    v3State.visualAssetCreateFeedback = "";
    v3State.visualAssetCreateAttempted = false;
    renderV3VisualAssetSourceFiles();
    updateV3Notice(
      v3State.visualAssetSourceFiles.length ? "已移除这张源图。" : "已清空人物源图。",
      "info",
    );
  }
}

function renderV3VisualAssetSourceFiles() {
  const files = Array.isArray(v3State.visualAssetSourceFiles) ? v3State.visualAssetSourceFiles : [];
  const primaryIndex = Math.max(0, Math.min(Number(v3State.visualAssetPrimarySourceIndex) || 0, Math.max(files.length - 1, 0)));
  v3State.visualAssetPrimarySourceIndex = primaryIndex;
  if (els.v3VisualAssetSourceSummary) {
    els.v3VisualAssetSourceSummary.textContent = files.length === 0
      ? "可选 1–2 张：先选主原型，再按需添加补充参考。"
      : files.length === 1
        ? "已选 1 张主原型；可再添加 1 张补充参考。"
        : "已选主原型和补充参考；可切换主原型或移除其中一张。";
  }
  if (els.v3VisualAssetSourceFeedback) {
    const feedback = String(v3State.visualAssetSourceFeedback || "").trim();
    els.v3VisualAssetSourceFeedback.hidden = !feedback;
    els.v3VisualAssetSourceFeedback.textContent = feedback;
  }
  if (!els.v3VisualAssetSourceList) {
    renderV3VisualAssetCreateReadiness();
    return;
  }
  els.v3VisualAssetSourceList.innerHTML = "";
  els.v3VisualAssetSourceList.classList.toggle("empty-v3-list", files.length === 0);
  if (!files.length) {
    els.v3VisualAssetSourceList.textContent = "尚未选择人物源图";
    renderV3VisualAssetCreateReadiness();
    return;
  }
  files.forEach((file, index) => {
    const isPrimary = index === primaryIndex;
    const previewUrl = Array.isArray(v3State.visualAssetSourcePreviewUrls) ? v3State.visualAssetSourcePreviewUrls[index] : "";
    const row = document.createElement("div");
    row.className = "v3-asset-row v3-visual-asset-source-row";
    row.innerHTML = `
      ${previewUrl
        ? `<img class="v3-visual-asset-source-preview" alt="人物源图预览" />`
        : `<span class="v3-visual-asset-source-preview v3-visual-asset-source-preview-placeholder" aria-hidden="true">图</span>`}
      <span class="v3-asset-file-copy">
        <strong>${escapeHtml(file.name || `人物源图 ${index + 1}`)}</strong>
        <small>${escapeHtml(v3FileSizeText(file.size))} · ${isPrimary ? "主原型" : "补充参考"}</small>
      </span>
      <span class="v3-visual-asset-source-actions">
        <button type="button" class="v3-source-primary" data-v3-visual-asset-source-action="primary" data-v3-visual-asset-source-index="${index}" ${isPrimary ? "disabled" : ""}>${isPrimary ? "主原型" : "设为主原型"}</button>
        <button type="button" data-v3-visual-asset-source-action="remove" data-v3-visual-asset-source-index="${index}" aria-label="移除这张人物源图">移除</button>
      </span>
    `;
    const sourceImage = row.querySelector("img");
    if (sourceImage) bindImageWithFallback(sourceImage, [previewUrl], { emptyAlt: "人物源图预览" });
    els.v3VisualAssetSourceList.appendChild(row);
  });
  renderV3VisualAssetCreateReadiness();
}

async function v3UploadVisualAssetRoot(file) {
  if (!file) throw new Error("visual_asset_root_image_missing");
  const created = await request(`${v3ApiBase}/uploads`, {
    method: "POST",
    body: {
      filename: file.name || "visual-asset-root.png",
      mime_type: file.type || "image/png",
      size_bytes: file.size || 0,
      // A People Asset root is identity evidence, not a product reference.
      // The shared Anchor Pack admission deliberately accepts only this
      // explicit role so it cannot mistake a generic/project upload for a
      // reusable person identity.
      role: "face_reference",
      metadata: { frontend_surface: "v3_visual_asset_library" },
    },
  });
  const contentBase64 = await v3FileToBase64(file);
  await request(created.upload_url || `${v3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/content`, {
    method: "PUT",
    body: { content_base64: contentBase64, mime_type: file.type || created.mime_type || "image/png" },
  });
  return request(`${v3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/complete`, { method: "POST" });
}

async function createV3VisualAsset(event) {
  event?.preventDefault?.();
  if (v3State.visualAssetBusy) return;
  const displayName = (els.v3VisualAssetNameInput?.value || "").trim();
  const files = Array.isArray(v3State.visualAssetSourceFiles) ? v3State.visualAssetSourceFiles : [];
  const preparationIntent = (els.v3VisualAssetIntentInput?.value || "").trim();
  const consentConfirmed = Boolean(els.v3VisualAssetConsentInput?.checked);
  const missing = v3VisualAssetCreateMissingRequirements();
  if (missing.length) {
    v3State.visualAssetCreateAttempted = true;
    v3State.visualAssetCreateFeedback = `还差 ${missing.join("、")}。请补全后再保存人物资产。`;
    renderV3VisualAssetCreateReadiness();
    return;
  }
  v3State.visualAssetBusy = true;
  v3State.visualAssetCreateFeedback = "";
  v3State.visualAssetCreateAttempted = false;
  renderV3VisualAssetLibrary();
  try {
    updateV3Notice("正在保存源图并建立人物资产。", "info");
    const readySources = [];
    for (const file of files) {
      const ready = await v3UploadVisualAssetRoot(file);
      if (!ready?.asset_id) throw new Error("visual_asset_root_upload_incomplete");
      readySources.push(ready);
    }
    const primaryIndex = Math.max(0, Math.min(Number(v3State.visualAssetPrimarySourceIndex) || 0, readySources.length - 1));
    const primary = readySources[primaryIndex];
    const supplementary = readySources.filter((_, index) => index !== primaryIndex);
    const createdAssetPayload = await request(v3VisualAssetsPath(), {
      method: "POST",
      body: {
        display_name: displayName,
        asset_type: "people",
        root_source_asset_id: primary.asset_id,
        supplementary_source_asset_ids: supplementary.map((item) => item.asset_id),
        consent_reference: "user_confirmed_visual_asset_use",
        preparation_intent: preparationIntent,
      },
    });
    const createdVisualAssetId = String(createdAssetPayload?.visual_asset?.visual_asset_id || "").trim();
    if (!createdVisualAssetId) throw new Error("visual_asset_create_incomplete");
    v3State.visualAssetWorkflowAssetId = createdVisualAssetId;
    v3State.visualAssetWorkflowStage = "preparing";
    if (els.v3VisualAssetCreateForm) els.v3VisualAssetCreateForm.reset();
    clearV3VisualAssetSourceFiles();
    await loadV3VisualAssets({ silent: true, force: true });
    await prepareV3VisualAsset(createdVisualAssetId, { fromWorkflow: true });
  } catch (error) {
    v3State.visualAssetsError = v3VisualAssetErrorMessage(error);
    v3State.visualAssetCreateFeedback = v3State.visualAssetsError;
    v3State.visualAssetCreateAttempted = true;
    updateV3Notice(v3State.visualAssetsError, "warning");
  } finally {
    v3State.visualAssetBusy = false;
    renderV3VisualAssetLibrary();
  }
}

async function prepareV3VisualAsset(visualAssetId, { fromWorkflow = false } = {}) {
  if (!visualAssetId || (v3State.visualAssetBusy && !fromWorkflow)) return;
  const assetBefore = v3State.visualAssets.find((item) => item.visual_asset_id === visualAssetId);
  const cardBefore = v3CharacterCardForAsset(assetBefore);
  const resumeFace = Boolean(
    assetBefore?.lifecycle_status === "blocked"
    || cardBefore?.resume_available
    || ["blocked", "partial", "stale"].includes(v3CharacterCardModuleStatus(cardBefore, "face_identity"))
  );
  v3State.visualAssetWorkflowAssetId = visualAssetId;
  v3State.visualAssetWorkflowStage = "preparing";
  v3State.visualAssetBusy = true;
  startV3VisualAssetWorkflowTimer();
  renderV3VisualAssetLibrary();
  try {
    updateV3Notice("正在打开人物角色卡，先建立第一部分：人物脸部基础。", "info");
    v3State.characterCardRunAll = false;
    await request(`${v3VisualAssetPath(visualAssetId)}/character-card/prepare`, {
      method: "POST",
      body: {
        stage: "face_identity",
        generation_channel: v3State.characterCardGenerationChannel === "mcp" ? "mcp" : "provider",
        ...(resumeFace ? { resume: true } : {}),
      },
    });
    await loadV3VisualAssets({ silent: true, force: true });
    const preparedAsset = v3State.visualAssets.find((item) => item.visual_asset_id === visualAssetId);
    if (preparedAsset?.lifecycle_status === "review" && preparedAsset?.latest_preparation?.version_id) {
      v3State.visualAssetWorkflowStage = "review";
      updateV3Notice("标准建模已完成。请查看状态后确认是否启用这个版本。", "success");
    } else if (preparedAsset?.lifecycle_status === "blocked") {
      v3State.visualAssetWorkflowStage = "blocked";
      const message = v3VisualAssetPreparationFailureMessage(preparedAsset.latest_preparation?.failure_code);
      v3State.visualAssetsError = message;
      updateV3Notice(message, "warning");
    } else {
      v3State.visualAssetWorkflowStage = "preparing";
      updateV3Notice("标准建模仍在共享流程中，请稍候。", "info");
    }
  } catch (error) {
    v3State.visualAssetWorkflowStage = "blocked";
    v3State.visualAssetsError = v3VisualAssetErrorMessage(error);
    updateV3Notice(v3State.visualAssetsError, "warning");
  } finally {
    clearV3VisualAssetWorkflowTimer();
    v3State.visualAssetBusy = false;
    renderV3VisualAssetLibrary();
  }
}

async function activateV3VisualAsset(visualAssetId) {
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === visualAssetId);
  const versionId = asset?.latest_preparation?.version_id;
  if (!asset || !versionId || v3State.visualAssetBusy) return;
  const confirmationText = "确认启用这个人物资产版本吗？之后只有在项目中明确选择它，新的任务才会使用它。";
  if (!window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText)) return;
  v3State.visualAssetBusy = true;
  v3State.visualAssetWorkflowAssetId = visualAssetId;
  v3State.visualAssetWorkflowStage = "activating";
  renderV3VisualAssetLibrary();
  let advanceAfterActivation = false;
  try {
    await request(`${v3VisualAssetPath(visualAssetId)}/activate`, {
      method: "POST",
      body: { version_id: versionId, confirm_activation: true },
    });
    await loadV3VisualAssets({ silent: true, force: true });
    v3State.visualAssetWorkflowStage = "active";
    advanceAfterActivation = v3State.characterCardRunAll;
    updateV3Notice("人物资产已启用。现在可以在任意 V3 项目中主动选择它。", "success");
  } catch (error) {
    v3State.visualAssetsError = v3VisualAssetErrorMessage(error);
    updateV3Notice(v3State.visualAssetsError, "warning");
  } finally {
    v3State.visualAssetBusy = false;
    renderV3VisualAssetLibrary();
    if (advanceAfterActivation) runNextV3CharacterCardModule();
  }
}

async function archiveV3VisualAsset(visualAssetId) {
  if (!visualAssetId || v3State.visualAssetBusy) return;
  const confirmationText = "归档后它不能再用于新的项目选择，历史任务不会改变。确认归档吗？";
  if (!window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText)) return;
  v3State.visualAssetBusy = true;
  renderV3VisualAssetLibrary();
  try {
    await request(`${v3VisualAssetPath(visualAssetId)}/archive`, { method: "POST", body: { confirm_archive: true } });
    await loadV3VisualAssets({ silent: true, force: true });
    if (v3State.currentProject?.project_id) await loadV3ProjectVisualAssetBindings({ silent: true, force: true });
    updateV3Notice("视觉资产已归档。它不会影响已经开始的历史任务。", "success");
  } catch (error) {
    v3State.visualAssetsError = v3VisualAssetErrorMessage(error);
    updateV3Notice(v3State.visualAssetsError, "warning");
  } finally {
    v3State.visualAssetBusy = false;
    renderV3VisualAssetLibrary();
  }
}

function handleV3VisualAssetAction(event) {
  const button = event.target.closest("[data-v3-visual-asset-action]");
  if (!button || button.disabled) return;
  const action = button.dataset.v3VisualAssetAction || "";
  const id = button.dataset.v3VisualAssetId || "";
  if (action === "toggle-existing-assets") {
    v3State.visualAssetLibraryExistingOpen = !v3State.visualAssetLibraryExistingOpen;
    renderV3VisualAssetLibrary();
    return;
  }
  if (action === "toggle-create-asset") {
    if (v3State.visualAssetBusy) return;
    v3State.visualAssetLibraryCreateOpen = !v3State.visualAssetLibraryCreateOpen;
    if (v3State.visualAssetLibraryCreateOpen) {
      v3State.visualAssetWorkflowAssetId = "";
      v3State.visualAssetWorkflowStage = "idle";
      clearV3VisualAssetCreateFeedback();
    }
    renderV3VisualAssetLibrary();
    if (v3State.visualAssetLibraryCreateOpen) {
      window.setTimeout(() => els.v3VisualAssetNameInput?.focus?.({ preventScroll: true }), 0);
    }
    return;
  }
  if (action === "toggle-asset-details") {
    v3State.visualAssetLibraryExpandedAssetId = v3State.visualAssetLibraryExpandedAssetId === id ? "" : id;
    renderV3VisualAssetLibrary();
    return;
  }
  if (action === "open-card") {
    if (id) openV3CharacterCard(id);
    else updateV3Notice("没有找到这个人物资产，请刷新资产库后重试。", "warning");
    return;
  }
  if (action === "prepare") void prepareV3VisualAsset(id);
  if (action === "activate") void activateV3VisualAsset(id);
  if (action === "archive") void archiveV3VisualAsset(id);
}

function renderV3VisualAssetLibrary() {
  if (!els.v3ProfessionalHomeSurface) return;
  renderV3CreateVisualAssetBindingPanel();
  const assets = Array.isArray(v3State.visualAssets) ? v3State.visualAssets : [];
  const visibleAssets = assets.filter((asset) => asset?.lifecycle_status !== "archived");
  const archivedCount = assets.length - visibleAssets.length;
  const activeCount = visibleAssets.filter((asset) => v3VisualAssetIsActive(asset)).length;
  if (els.v3VisualAssetLibrarySummary) {
    if (v3State.visualAssetsLoading) {
      els.v3VisualAssetLibrarySummary.innerHTML = "<strong>正在读取你的视觉资产</strong><span>读取完成后，可建立新人物资产或管理已有资产。</span>";
    } else if (v3State.visualAssetsError) {
      els.v3VisualAssetLibrarySummary.innerHTML = "<strong>视觉资产库暂时不可用</strong><span>已有项目不会受影响。请打开资产库刷新后再继续。</span>";
    } else if (!visibleAssets.length) {
      els.v3VisualAssetLibrarySummary.innerHTML = "<strong>还没有视觉资产</strong><span>先建立人物资产；通过标准建模并由你确认启用后，它才能被项目选择。</span>";
    } else {
      els.v3VisualAssetLibrarySummary.innerHTML = `<strong>已保存 ${visibleAssets.length} 个当前资产，其中 ${activeCount} 个可用于项目</strong><span>${archivedCount ? `另有 ${archivedCount} 个测试/作废资产已归档，不再干扰选择。` : "打开资产库可继续建模、确认启用或管理已有资产。"}</span>`;
    }
  }
  if (els.v3VisualAssetLibraryStatus) {
    els.v3VisualAssetLibraryStatus.hidden = false;
    if (v3State.visualAssetsLoading) {
      els.v3VisualAssetLibraryStatus.innerHTML = "<strong>正在读取视觉资产库</strong><span>请稍候，读取完成后可继续操作。</span>";
    } else if (v3State.visualAssetsError) {
      els.v3VisualAssetLibraryStatus.innerHTML = `<strong>暂时无法读取</strong><span>${escapeHtml(v3State.visualAssetsError)}</span>`;
    } else if (!visibleAssets.length) {
      els.v3VisualAssetLibraryStatus.innerHTML = "<strong>还没有视觉资产</strong><span>第一阶段可以先建立人物资产。未来产品、场景和品牌资产会在对应模块准备好后出现。</span>";
    } else {
      els.v3VisualAssetLibraryStatus.innerHTML = `<strong>${activeCount ? `已有 ${activeCount} 个已启用资产` : "还没有已启用资产"}</strong><span>只有你明确启用的版本才会出现在项目选择列表中。${archivedCount ? ` 已归档 ${archivedCount} 个测试/作废记录。` : ""}</span>`;
    }
  }
  renderV3VisualAssetCreateReadiness();
  renderV3VisualAssetWorkflow();
  const cardOpen = Boolean(v3State.visualAssetWorkflowAssetId);
  const createOpen = Boolean(v3State.visualAssetLibraryCreateOpen) && !cardOpen;
  if (els.v3VisualAssetLibraryCards) els.v3VisualAssetLibraryCards.hidden = cardOpen;
  if (els.v3VisualAssetLibraryList) els.v3VisualAssetLibraryList.hidden = false;
  if (els.v3VisualAssetCreateForm) els.v3VisualAssetCreateForm.hidden = !createOpen;
  if (els.v3VisualAssetCreateToggle) {
    els.v3VisualAssetCreateToggle.hidden = cardOpen;
    els.v3VisualAssetCreateToggle.setAttribute("aria-expanded", String(createOpen));
    els.v3VisualAssetCreateToggle.dataset.open = createOpen ? "true" : "false";
  }
  if (!els.v3VisualAssetLibraryList) return;
  const existingToggle = els.v3VisualAssetLibraryDialog?.querySelector("[data-v3-visual-asset-action=\"toggle-existing-assets\"]");
  if (existingToggle) {
    existingToggle.setAttribute("aria-expanded", String(Boolean(v3State.visualAssetLibraryExistingOpen)));
    existingToggle.dataset.open = v3State.visualAssetLibraryExistingOpen ? "true" : "false";
  }
  if (!v3State.visualAssetLibraryExistingOpen) {
    els.v3VisualAssetLibraryList.innerHTML = `<button class="v3-visual-asset-collapsed-summary" type="button" data-v3-visual-asset-action="toggle-existing-assets">
      <strong>${visibleAssets.length ? `${visibleAssets.length} 个当前资产` : "暂无当前资产"}</strong>
      <span>${activeCount ? `${activeCount} 个已启用；点击展开查看角色卡。` : "点击展开查看草稿、处理中或已启用资产。"}</span>
    </button>`;
    return;
  }
  els.v3VisualAssetLibraryList.innerHTML = visibleAssets.length ? visibleAssets.map((asset) => {
    const lifecycle = v3VisualAssetLifecycleLabel(asset);
    const preparation = asset.latest_preparation || {};
    const views = Array.isArray(preparation.anchor_views) ? preparation.anchor_views : [];
    const viewText = views.length
      ? views.map((view) => `${v3VisualAssetViewLabel(view.view_role)}：${view.active ? "已完成" : "需要处理"}`).join(" · ")
      : "开始标准建模后会显示三个视角的检查状态";
    const canPrepare = ["draft", "blocked"].includes(asset.lifecycle_status);
    const canActivate = asset.lifecycle_status === "review" && Boolean(preparation.version_id);
    const canArchive = asset.lifecycle_status !== "archived";
    const expanded = v3State.visualAssetLibraryExpandedAssetId === asset.visual_asset_id;
    const prepareAction = canPrepare
      ? `<button class="button compact secondary" type="button" data-v3-visual-asset-action="prepare" data-v3-visual-asset-id="${escapeHtml(asset.visual_asset_id)}" ${!v3State.visualAssetBusy ? "" : "disabled"}>${asset.lifecycle_status === "blocked" ? "重新处理" : "开始标准建模"}</button>`
      : "";
    const activateAction = canActivate
      ? `<button class="button compact primary" type="button" data-v3-visual-asset-action="activate" data-v3-visual-asset-id="${escapeHtml(asset.visual_asset_id)}" ${!v3State.visualAssetBusy ? "" : "disabled"}>确认启用</button>`
      : "";
    const detail = expanded ? `<div class="v3-visual-asset-card-detail">
        <p>${escapeHtml(lifecycle.detail)}</p>
        <small class="v3-visual-asset-view-summary">${escapeHtml(viewText)}</small>
        <div class="v3-visual-asset-actions">
          <button class="button compact primary" type="button" data-v3-visual-asset-action="open-card" data-v3-visual-asset-id="${escapeHtml(asset.visual_asset_id)}">查看资产内容</button>
          ${prepareAction}
          ${activateAction}
          <button class="button compact ghost" type="button" data-v3-visual-asset-action="archive" data-v3-visual-asset-id="${escapeHtml(asset.visual_asset_id)}" ${canArchive && !v3State.visualAssetBusy ? "" : "disabled"}>归档</button>
        </div>
      </div>` : "";
    return `<article class="v3-visual-asset-card${v3VisualAssetIsActive(asset) ? " active" : ""}" data-expanded="${expanded ? "true" : "false"}">
      <button class="v3-visual-asset-card-head" type="button" data-v3-visual-asset-action="toggle-asset-details" data-v3-visual-asset-id="${escapeHtml(asset.visual_asset_id)}" aria-expanded="${expanded ? "true" : "false"}">
        <div><span>人物资产</span><strong>${escapeHtml(asset.display_name)}</strong></div>
        <small>${escapeHtml(lifecycle.title)} · ${expanded ? "收起" : "展开"}</small>
      </button>
      ${detail}
    </article>`;
  }).join("") : "<div class=\"v3-visual-asset-empty\">建立人物资产后，它会保存在这里，可供多个项目主动选择。</div>";
}

async function loadV3ProjectVisualAssetBindings({
  silent = true,
  force = false,
  projectId = "",
  detailEpoch = null,
  shouldContinue = null,
} = {}) {
  const requestedProjectId = projectId || v3State.currentProject?.project_id || "";
  const detailIsCurrent = () => v3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch);
  const requestIsCurrent = () => v3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue);
  if (!requestIsCurrent()) return [];
  projectId = requestedProjectId;
  if (
    !v3ProjectUsesProfessionalWorkspace(v3State.currentProject)
    || v3State.workspaceMode !== "professional"
  ) {
    v3State.projectVisualAssetBindings = [];
    v3State.projectVisualAssetBindingState = "empty";
    v3State.projectVisualAssetBindingsLoading = false;
    renderV3ProjectVisualAssetPanel();
    return [];
  }
  if (!projectId) {
    v3State.projectVisualAssetBindings = [];
    v3State.projectVisualAssetBindingState = "empty";
    return [];
  }
  if (v3State.projectVisualAssetBindingsLoading && !force) return v3State.projectVisualAssetBindings;
  v3State.projectVisualAssetBindingsLoading = true;
  renderV3ProjectVisualAssetPanel();
  try {
    const payload = await request(v3ProjectVisualAssetBindingsPath(projectId), {
      signal: v3ProjectDetailSignal(projectId, detailEpoch),
    });
    if (!requestIsCurrent()) return [];
    v3State.projectVisualAssetBindings = Array.isArray(payload?.bindings) ? payload.bindings : [];
    v3State.projectVisualAssetBindingState = String(payload?.state || "empty");
  } catch (error) {
    if (!requestIsCurrent()) return [];
    v3State.projectVisualAssetBindings = [];
    v3State.projectVisualAssetBindingState = "blocked";
    if (!silent) showGlobalToast(v3VisualAssetErrorMessage(error), "error");
  } finally {
    if (!detailIsCurrent()) return [];
    v3State.projectVisualAssetBindingsLoading = false;
    renderV3ProjectVisualAssetPanel();
    if (v3State.view === "workspace") renderV3ScenarioState();
  }
  return v3State.projectVisualAssetBindings;
}

function v3AssetNameForBinding(binding) {
  return v3State.visualAssets.find((asset) => asset.visual_asset_id === binding?.visual_asset_id)?.display_name || "已绑定人物资产";
}

function renderV3ProjectVisualAssetPanel() {
  const panel = els.v3ProjectVisualAssetPanel;
  if (!panel) return;
  const project = v3State.currentProject;
  const professionalProject = v3ProjectUsesProfessionalWorkspace(project);
  const professionalSurface = v3State.workspaceMode === "professional";
  const shouldShow = Boolean(project?.project_id && professionalProject && professionalSurface);
  panel.dataset.v3ProjectId = v3VisualAssetPanelProjectId(panel) || project?.project_id || "";
  panel.hidden = !shouldShow;
  if (!shouldShow) {
    delete panel.dataset.v3ProjectId;
    return;
  }
  const bindings = Array.isArray(v3State.projectVisualAssetBindings) ? v3State.projectVisualAssetBindings : [];
  if (els.v3ContinueProfessionalProjectBtn) {
    els.v3ContinueProfessionalProjectBtn.disabled = !project?.project_id;
    bindV3ContinueProfessionalProjectButton();
  }
  if (els.v3OpenProjectVisualAssetDialogBtn) {
    els.v3OpenProjectVisualAssetDialogBtn.disabled = v3State.projectVisualAssetBindingsLoading;
    els.v3OpenProjectVisualAssetDialogBtn.textContent = bindings.length ? "管理视觉资产" : "选择视觉资产";
  }
  if (!els.v3ProjectVisualAssetSummary) return;
  if (v3State.projectVisualAssetBindingsLoading) {
    els.v3ProjectVisualAssetSummary.innerHTML = "<strong>正在读取视觉资产选择</strong><span>请稍候。</span>";
  } else if (v3State.projectVisualAssetBindingState === "blocked") {
    els.v3ProjectVisualAssetSummary.innerHTML = "<strong>需要处理资产选择</strong><span>当前绑定的资产不可用于新的任务。请选择其他已启用资产，或明确解除绑定；系统不会悄悄改用普通参考。</span>";
  } else if (!bindings.length) {
    els.v3ProjectVisualAssetSummary.innerHTML = "<strong>视觉资产：未使用</strong><span>这是正常状态。需要同一个人物稳定出现在多个画面时，再主动选择已启用的人物资产。</span>";
  } else {
    els.v3ProjectVisualAssetSummary.innerHTML = bindings.map((binding) => `<span class="v3-project-visual-asset-chip"><strong>${escapeHtml(v3AssetNameForBinding(binding))}</strong><small>人物身份已绑定；新任务会冻结当前版本</small></span>`).join("");
  }
}

function bindV3ContinueProfessionalProjectButton() {
  const button = document.querySelector("#v3ContinueProfessionalProjectBtn") || els.v3ContinueProfessionalProjectBtn;
  if (!button || button.dataset.v3ContinueBound === "true") return;
  button.addEventListener("click", handleV3ProjectVisualAssetPanelClick);
  button.dataset.v3ContinueBound = "true";
}

function v3VisualAssetPanelProjectId(panel = els.v3ProjectVisualAssetPanel) {
  const currentId = v3State.currentProject?.project_id || "";
  if (currentId) return currentId;
  const existing = panel?.dataset?.v3ProjectId || "";
  if (existing) return existing;
  const title = String(window.AlchemyLocale?.sourceText(els.v3ProjectTitle) ?? els.v3ProjectTitle?.textContent ?? "").replace("...", "").trim();
  const projects = Array.isArray(v3State.projects) ? v3State.projects : [];
  const visibleProject = title
    ? projects.find((project) => v3ProjectDisplayTitle(project).startsWith(title) || title.startsWith(v3ShortText(v3ProjectDisplayTitle(project), 24).replace("...", "")))
    : null;
  return visibleProject?.project_id || projects[0]?.project_id || "";
}

async function handleV3ProjectVisualAssetPanelClick(event) {
  if (v3State.workspaceMode !== "professional") return;
  const pathButton = typeof event.composedPath === "function"
    ? event.composedPath().find((node) => node instanceof Element && node.id === "v3ContinueProfessionalProjectBtn")
    : null;
  const currentTargetButton = event.currentTarget instanceof Element && event.currentTarget.id === "v3ContinueProfessionalProjectBtn"
    ? event.currentTarget
    : null;
  const eventTarget = event.target instanceof Element ? event.target : event.target?.parentElement || null;
  const button = pathButton || currentTargetButton || eventTarget?.closest?.("#v3ContinueProfessionalProjectBtn");
  const panelRoot = document.querySelector("#v3ProjectVisualAssetPanel") || els.v3ProjectVisualAssetPanel;
  if (!button || button.disabled || !panelRoot?.contains(button)) return;
  const panel = button.closest("#v3ProjectVisualAssetPanel") || panelRoot;
  const projectId = v3VisualAssetPanelProjectId(panel);
  if (!projectId) {
    updateV3Notice("项目还在读取，请稍后再继续生成。", "warning");
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  if (!v3State.currentProject?.project_id || v3State.currentProject.project_id !== projectId) {
    await openV3Project(projectId);
  }
  if (v3State.currentProject?.project_id === projectId) {
    openV3ProjectSubpage("compose");
  }
  updateV3Notice("已打开继续生成区域。", "info");
}

async function openV3VisualAssetBindingDialog() {
  if (
    !v3State.currentProject?.project_id
    || !v3ProjectUsesProfessionalWorkspace(v3State.currentProject)
    || v3State.workspaceMode !== "professional"
  ) return;
  await Promise.all([
    loadV3VisualAssets({ silent: true, force: true }),
    loadV3ProjectVisualAssetBindings({ silent: true, force: true }),
  ]);
  const available = v3State.visualAssets.filter((asset) => v3VisualAssetIsActive(asset));
  const current = v3State.projectVisualAssetBindings.find((binding) => binding.status === "active");
  v3State.selectedVisualAssetId = current?.visual_asset_id || available[0]?.visual_asset_id || "";
  if (els.v3VisualAssetBindingChoices) {
    els.v3VisualAssetBindingChoices.innerHTML = available.length ? available.map((asset) => `
      <label class="v3-visual-asset-choice">
        <input type="radio" name="v3VisualAssetBinding" value="${escapeHtml(asset.visual_asset_id)}" ${asset.visual_asset_id === v3State.selectedVisualAssetId ? "checked" : ""} />
        <span><strong>人物资产：${escapeHtml(asset.display_name)}</strong><small>已启用，可用于本项目</small></span>
      </label>
    `).join("") : "<div class=\"v3-visual-asset-empty\">还没有可选择的已启用人物资产。请先到视觉资产库完成标准建模和确认启用。</div>";
  }
  if (els.v3VisualAssetBindingDialogHint) {
    els.v3VisualAssetBindingDialogHint.textContent = available.length
      ? "同一项目当前只能绑定一个人物身份资产。以后产品、场景和品牌资产上线后，会在同一位置按兼容性显示。"
      : "现在可以先继续普通创作，或返回视觉资产库建立人物资产。";
  }
  if (els.v3ConfirmVisualAssetBindingBtn) els.v3ConfirmVisualAssetBindingBtn.disabled = !available.length;
  if (els.v3ClearProjectVisualAssetBindingBtn) els.v3ClearProjectVisualAssetBindingBtn.disabled = !current;
  if (els.v3VisualAssetBindingDialog?.showModal) {
    if (!els.v3VisualAssetBindingDialog.open) els.v3VisualAssetBindingDialog.showModal();
    document.body.classList.add("modal-open");
    els.v3VisualAssetBindingDialog.scrollTop = 0;
  }
}

function v3SelectedVisualAssetChoice() {
  return document.querySelector("input[name=\"v3VisualAssetBinding\"]:checked")?.value || "";
}

async function confirmV3VisualAssetBinding() {
  const projectId = v3State.currentProject?.project_id;
  const visualAssetId = v3SelectedVisualAssetChoice();
  if (!projectId || !visualAssetId || v3State.visualAssetBusy) return;
  const asset = v3State.visualAssets.find((item) => item.visual_asset_id === visualAssetId);
  if (!asset?.active_version_id) return;
  const current = v3State.projectVisualAssetBindings.find((binding) => binding.status === "active");
  v3State.visualAssetBusy = true;
  try {
    if (current?.visual_asset_id !== visualAssetId && current?.binding_id) {
      await request(`${v3ProjectVisualAssetBindingsPath(projectId)}/${encodeURIComponent(current.binding_id)}`, {
        method: "DELETE",
        body: { confirm_removal: true },
      });
    }
    if (current?.visual_asset_id !== visualAssetId) {
      await request(v3ProjectVisualAssetBindingsPath(projectId), {
        method: "POST",
        body: {
          visual_asset_id: visualAssetId,
          selected_version_id: asset.active_version_id,
          confirm_binding: true,
        },
      });
    }
    await loadV3ProjectVisualAssetBindings({ silent: true, force: true });
    await refreshV3CurrentProject({ silent: true });
    closeV3VisualAssetBindingDialog();
    updateV3Notice("视觉资产已绑定到这个项目。之后新任务会冻结当前启用版本；历史任务不会改变。", "success");
  } catch (error) {
    showGlobalToast(v3VisualAssetErrorMessage(error), "warning");
  } finally {
    v3State.visualAssetBusy = false;
    renderV3ProjectVisualAssetPanel();
  }
}

async function clearV3ProjectVisualAssetBinding() {
  const projectId = v3State.currentProject?.project_id;
  const bindings = v3State.projectVisualAssetBindings.filter((binding) => binding.status === "active");
  if (!projectId || !bindings.length || v3State.visualAssetBusy) return;
  const confirmationText = "确认解除本项目的视觉资产选择吗？只影响后续新任务，历史任务不会改变。";
  if (!window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText)) return;
  v3State.visualAssetBusy = true;
  try {
    for (const binding of bindings) {
      await request(`${v3ProjectVisualAssetBindingsPath(projectId)}/${encodeURIComponent(binding.binding_id)}`, {
        method: "DELETE",
        body: { confirm_removal: true },
      });
    }
    await loadV3ProjectVisualAssetBindings({ silent: true, force: true });
    await refreshV3CurrentProject({ silent: true });
    closeV3VisualAssetBindingDialog();
    updateV3Notice("已解除视觉资产选择。后续任务会按项目本身的需求继续，不会影响历史任务。", "success");
  } catch (error) {
    showGlobalToast(v3VisualAssetErrorMessage(error), "warning");
  } finally {
    v3State.visualAssetBusy = false;
    renderV3ProjectVisualAssetPanel();
  }
}

function invalidateV3ProjectDetail(projectId) {
  v3State.projectDetailAbortController?.abort();
  v3State.projectDetailAbortController = null;
  v3State.projectDetailEpoch = Number(v3State.projectDetailEpoch || 0) + 1;
  v3State.projectDetailProjectId = String(projectId || "").trim();
  return v3State.projectDetailEpoch;
}

function v3ProjectDetailIsCurrent(projectId, detailEpoch) {
  const activeProjectId = v3State.projectDetailProjectId || v3State.currentProject?.project_id || "";
  return (
    String(activeProjectId || "") === String(projectId || "")
    && v3State.projectDetailEpoch === detailEpoch
  );
}

function v3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue = null) {
  const detailIsCurrent = detailEpoch === null || detailEpoch === undefined
    ? true
    : v3ProjectDetailIsCurrent(projectId, detailEpoch);
  return detailIsCurrent && v3GenerationSessionOwns(shouldContinue);
}

function v3ProjectDetailSignal(projectId, detailEpoch = null) {
  const controller = v3State.projectDetailAbortController;
  if (!controller || controller.signal.aborted) return undefined;
  if (String(v3State.projectDetailProjectId || "") !== String(projectId || "")) return undefined;
  if (detailEpoch !== null && detailEpoch !== undefined && v3State.projectDetailEpoch !== detailEpoch) {
    return undefined;
  }
  return controller.signal;
}

function v3HistoryModalRequestIsCurrent(requestOwner, projectId) {
  if (requestOwner?.kind !== "project_history_modal") return true;
  return Boolean(
    els.v3ProjectHistoryModal
      && !els.v3ProjectHistoryModal.hidden
      && v3State.historyModalEpoch === requestOwner.epoch
      && v3State.activeHistoryProjectId === projectId,
  );
}

async function v3RequestWithTimeout(path, timeoutMs = 6000, parentSignal = null) {
  const controller = new AbortController();
  const abortFromParent = () => controller.abort(parentSignal?.reason);
  if (parentSignal?.aborted) abortFromParent();
  else parentSignal?.addEventListener("abort", abortFromParent, { once: true });
  let timedOut = false;
  const timer = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    return await request(path, { signal: controller.signal });
  } catch (error) {
    if (timedOut) throw new Error("项目首屏读取超时");
    throw error;
  } finally {
    window.clearTimeout(timer);
    parentSignal?.removeEventListener("abort", abortFromParent);
  }
}

function v3ProjectPreviewImages() {
  return Array.from(
    els.v3ProjectOutputBoard?.querySelectorAll("img[data-v3-project-first-preview='true']") || [],
  ).filter((image) => image.getAttribute("src") || image.dataset.fallbackUrls);
}

function waitForV3FirstProjectPreviewImage({ projectId = "", detailEpoch = null, timeoutMs = 8000 } = {}) {
  if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch)) return Promise.resolve(false);
  const images = v3ProjectPreviewImages();
  if (!images.length || images.some(v3ImageLoaded)) return Promise.resolve(true);
  return new Promise((resolve) => {
    const cleanup = [];
    let finished = false;
    const finish = (loaded) => {
      if (finished) return;
      finished = true;
      cleanup.forEach((release) => release());
      window.clearTimeout(timeout);
      resolve(loaded);
    };
    const check = () => {
      if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch)) return finish(false);
      if (images.some(v3ImageLoaded)) return finish(true);
      const settled = images.every((image) => {
        if (image.dataset.fallbackUrls) {
          try {
            const urls = JSON.parse(image.dataset.fallbackUrls);
            return Number(image.dataset.fallbackIndex || 0) >= urls.length - 1 && image.complete;
          } catch {
            return false;
          }
        }
        return image.complete;
      });
      if (settled) finish(false);
    };
    const timeout = window.setTimeout(() => finish(false), timeoutMs);
    images.forEach((image) => {
      const onLoad = () => check();
      const onError = () => window.setTimeout(check, 0);
      image.addEventListener("load", onLoad);
      image.addEventListener("error", onError);
      cleanup.push(() => image.removeEventListener("load", onLoad));
      cleanup.push(() => image.removeEventListener("error", onError));
    });
    check();
  });
}

async function openV3Project(projectId) {
  window.AlchemyBridgeTrial?.close();
  const requestedProjectId = String(projectId || "").trim();
  if (!requestedProjectId || v3State.projectOpening) return;
  const detailEpoch = invalidateV3ProjectDetail(requestedProjectId);
  const detailAbortController = new AbortController();
  v3State.projectDetailAbortController = detailAbortController;
  const sameProject = v3State.currentProject?.project_id === requestedProjectId;
  v3State.projectOpening = true;
  setV3PageLoading(true, "正在进入项目", "正在读取项目摘要。");
  setV3Busy(true, "正在进入项目...");
  updateV3Notice("正在打开项目。", "info");
  const detailIsCurrent = () => v3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch);
  try {
    const payload = await v3RequestWithTimeout(
      `${v3ApiBase}/projects/${encodeURIComponent(requestedProjectId)}?view=summary`,
      6000,
      detailAbortController.signal,
    );
    if (!detailIsCurrent()) return;
    if (!sameProject) {
      v3State.ecommerceSubmissionReceipt = null;
      v3State.ecommerceSubmissionErrorProjectId = "";
      v3State.projectTimeline = [];
      v3State.projectOutputs = [];
      v3State.projectOutputsSurface = "none";
      v3State.projectOutputItems = [];
      v3State.projectReviewOutputs = [];
      v3State.currentJob = null;
      v3State.selectedResult = null;
      v3State.projectVisualAssetBindings = [];
      v3State.projectVisualAssetBindingState = "empty";
      clearV3PendingUploads({ render: true });
    }
    v3State.currentProject = v3ProjectWithResponsePreferences(payload.project || null, payload);
    v3State.view = "workspace";
    v3State.pendingNegativeFeedbackOutputId = "";
    if (els.v3WorkspaceView) els.v3WorkspaceView.dataset.v3Opening = "true";
    closeV3ProjectSubpage({ silent: true });
    renderV3ViewState();
    renderV3ProjectOpeningState(requestedProjectId);
    applyV3GenerationPreferences(v3State.currentProject);
    if (!detailIsCurrent()) return;
    setV3WorkspaceMode(
      v3ProjectUsesProfessionalWorkspace(v3State.currentProject) ? "professional" : "standard",
      { updateRoute: true },
    );
    if (!v3ProjectUsesProfessionalWorkspace(v3State.currentProject)) {
      closeV3VisualAssetBindingDialog();
      closeV3VisualAssetLibraryDialog();
    }
    syncV3ProjectOutputsFromPayload(payload);
    void v3RequestWithTimeout(
      `${v3ApiBase}/project-outputs?limit=1&compact=true&project_id=${encodeURIComponent(requestedProjectId)}&surface=delivery_preview`,
      6000,
      detailAbortController.signal,
    ).then((previewPayload) => {
      if (!detailIsCurrent()) return;
      syncV3ProjectOutputsFromList(
        Array.isArray(previewPayload?.items) ? previewPayload.items : [],
        requestedProjectId,
        [],
        null,
        "delivery_preview",
      );
      renderV3ProjectDetail();
    }).catch(() => {});
    if (Array.isArray(payload.templates) && payload.templates.length) {
      v3State.templates = payload.templates;
      v3State.templateCatalogStatus = "ready";
    }
    const projectTemplateId = v3ProjectTemplateId(v3State.currentProject);
    if (!projectTemplateId) throw new Error("项目类型暂时无法确认");
    v3State.selectedTemplate = projectTemplateId;
    applyV3GenerationPreferences(v3State.currentProject);
    v3State.activeProjectStep = "compose";
    saveV3ProjectSnapshot(v3State.currentProject);
    if (els.v3PromptInput) {
      els.v3PromptInput.value = v3State.currentProject?.user_goal || v3State.currentProject?.short_summary || "";
    }
    openV3ScenarioWorkspace(v3ScenarioForTemplate(projectTemplateId), { fromHistory: true });
    if (els.v3PromptInput) {
      els.v3PromptInput.value = v3State.currentProject?.user_goal || v3State.currentProject?.short_summary || "";
    }
    if (!detailIsCurrent()) return;
    v3State.projectOpening = false;
    if (els.v3WorkspaceView) delete els.v3WorkspaceView.dataset.v3Opening;
    setV3PageLoading(false);
    releaseV3ScrollLockIfNoModal();
    setV3Busy(true, "正在同步项目...");
    updateV3Notice("项目已打开，正在后台同步历史记录。", "info");
    void syncV3ProjectDetailInBackground(requestedProjectId, detailEpoch);
  } catch (error) {
    if (!detailIsCurrent()) return;
    v3State.projectOpening = false;
    if (els.v3WorkspaceView) delete els.v3WorkspaceView.dataset.v3Opening;
    setV3PageLoading(false);
    releaseV3ScrollLockIfNoModal();
    if (sameProject && v3State.currentProject?.project_id === requestedProjectId) {
      try {
        const recoveryJob = await restoreV3LatestProjectJob(v3State.currentProject, {
          silent: true,
          shouldContinue: detailIsCurrent,
          throwOnError: true,
          retryStatus: true,
        });
        if (!detailIsCurrent()) return;
        if (v3ProjectJobNeedsRecovery(recoveryJob || v3State.currentJob)) {
          updateV3Notice("项目显示失败，但上次图片任务仍在运行，正在恢复原任务。", "warning");
          resumeV3ActiveProjectJobRecovery(recoveryJob || v3State.currentJob);
        } else {
          setV3Busy(false);
          updateV3Notice(`项目刷新失败，已保留当前项目：${friendlyError(error)}`, "warning");
        }
      } catch (_restoreError) {
        if (!detailIsCurrent()) return;
        setV3Busy(true, "正在确认上次任务...");
        updateV3Notice("项目刷新失败，且上次图片任务状态暂时无法确认。为避免重复生图，请刷新项目后重试。", "warning");
      }
    } else {
      if (v3State.currentProject?.project_id) {
        const preservedProjectId = String(v3State.currentProject.project_id);
        const restoredDetailEpoch = invalidateV3ProjectDetail(preservedProjectId);
        v3State.projectDetailAbortController = new AbortController();
        v3State.view = "workspace";
        renderV3ViewState();
        renderV3ProjectDetail();
        setV3Busy(true, "正在恢复项目...");
        updateV3Notice(`项目打开失败，已保留当前项目：${friendlyError(error)}`, "error");
        void syncV3ProjectDetailInBackground(preservedProjectId, restoredDetailEpoch);
      } else {
        openV3Home({ silent: true });
        updateV3Notice(`项目打开失败，已返回项目列表：${friendlyError(error)}`, "error");
      }
    }
  }
}

async function syncV3ProjectDetailInBackground(projectId, detailEpoch) {
  const shouldContinue = () => v3ProjectDetailRequestIsCurrent(projectId, detailEpoch);
  let recoveryJob = null;
  let timelineLoadedBeforeRestore = false;
  try {
    const project = v3State.currentProject;
    const receiptJobId = v3EcommerceReceiptForProject(project)?.jobId || "";
    const storedJobIds = Array.isArray(project?.job_ids) ? project.job_ids.filter(Boolean) : [];
    if (!receiptJobId && !storedJobIds.length) {
      await loadV3ProjectTimeline(projectId, { silent: true, detailEpoch, throwOnError: true, timeoutMs: 6000 });
      if (!shouldContinue()) return;
      timelineLoadedBeforeRestore = true;
    }
    recoveryJob = await restoreV3LatestProjectJob(v3State.currentProject, {
      silent: true,
      shouldContinue,
      throwOnError: true,
      retryStatus: true,
    });
    if (!shouldContinue()) return;

    const resumingActiveJob = v3ProjectJobNeedsRecovery(recoveryJob || v3State.currentJob);
    renderV3Job(v3State.currentJob);
    renderV3ProjectDetail();
    v3State.projectOpening = false;
    if (els.v3WorkspaceView) delete els.v3WorkspaceView.dataset.v3Opening;
    if (resumingActiveJob) {
      updateV3Notice("项目已打开，正在恢复后台图片任务。", "info");
      resumeV3ActiveProjectJobRecovery(recoveryJob || v3State.currentJob);
    } else {
      setV3Busy(false);
      updateV3Notice("项目已打开，可以继续同风格生成。", "success");
    }

    const restoredJobId = String(recoveryJob?.job_id || v3State.currentJob?.job_id || "");
    const recoveryKey = resumingActiveJob ? `${projectId}:${restoredJobId}` : "";
    const shouldRefreshHistory = () => (
      shouldContinue()
      && String(v3State.currentJob?.job_id || "") === restoredJobId
      && (
        resumingActiveJob
          ? v3State.projectRecoveryKey === recoveryKey
          : !v3State.loading
      )
    );
    const visualAssetTask = v3ProjectUsesProfessionalWorkspace(v3State.currentProject)
      ? loadV3ProjectVisualAssetBindings({ silent: true, force: true, projectId, detailEpoch, shouldContinue: shouldRefreshHistory })
      : Promise.resolve([]);
    void Promise.allSettled([
      timelineLoadedBeforeRestore
        ? Promise.resolve(v3State.projectTimeline)
        : loadV3ProjectTimeline(projectId, { silent: true, detailEpoch, shouldContinue: shouldRefreshHistory }),
      loadV3ProjectOutputs({
          silent: true,
          force: true,
          limit: 80,
          projectId,
          detailEpoch,
          shouldContinue: shouldRefreshHistory,
          sessionReceipt: { kind: "project_detail", projectId, detailEpoch },
        }),
      visualAssetTask,
    ]).then(() => {
      if (!shouldContinue()) return;
      renderV3ProjectDetail();
    });
  } catch (_error) {
    if (!shouldContinue()) return;
    v3State.projectOpening = false;
    if (els.v3WorkspaceView) delete els.v3WorkspaceView.dataset.v3Opening;
    const unresolvedJobId = String(
      v3EcommerceReceiptForProject(v3State.currentProject)?.jobId
        || v3LatestProjectJobId(v3State.currentProject)
        || "",
    );
    setV3Busy(true, "正在确认上次任务...");
    renderV3Job(v3State.currentJob);
    renderV3ProjectDetail();
    updateV3Notice(
      unresolvedJobId
        ? "项目已打开，但上次图片任务状态暂时无法确认。为避免重复生图，请刷新项目后重试。"
        : "项目已打开，但暂时无法确认历史任务状态。为避免重复生图，请刷新项目后重试。",
      "warning",
    );
  }
}

function renderV3ProjectOpeningState(projectId) {
  const project = v3State.projects.find((item) => item?.project_id === projectId) || null;
  if (els.v3ProjectTitle) {
    globalThis.AlchemyLocale?.preserve(els.v3ProjectTitle, Boolean(project?.user_goal && !project?.title && !project?.project_title));
    els.v3ProjectTitle.textContent = project ? v3ProjectDisplayTitle(project) : "正在进入项目";
  }
  if (els.v3ProjectGoal) {
    els.v3ProjectGoal.textContent = project
      ? `正在读取：${v3ShortText(v3ProjectDisplayGoal(project), 86)}`
      : "正在读取项目图片、记录和上下文，请稍等。";
  }
  if (els.v3ProjectStyleChips) els.v3ProjectStyleChips.innerHTML = "<span>加载中</span>";
  if (els.v3ProjectDeleteBtn) els.v3ProjectDeleteBtn.disabled = true;
  if (els.v3ProjectOutputBoard) {
    els.v3ProjectOutputBoard.classList.add("empty-v3-list");
    els.v3ProjectOutputBoard.innerHTML = "正在进入项目，图片马上出现。";
  }
  if (els.v3UsefulReferenceBoard) {
    els.v3UsefulReferenceBoard.classList.add("empty-v3-list");
    els.v3UsefulReferenceBoard.innerHTML = "正在读取原始参考图和已选延续方向。";
  }
  if (els.v3ProjectSnapshot) {
    els.v3ProjectSnapshot.innerHTML = `
      <article class="v3-project-snapshot-card">
        <span>项目加载中</span>
        <strong>正在整理这个项目</strong>
        <p>请稍等，期间不要重复点击。</p>
      </article>
    `;
  }
  if (els.v3StepCards) {
    els.v3StepCards.innerHTML = `
      <button type="button" class="v3-step-card v3-production-entry current active" disabled>
        <span class="v3-production-kicker">正在进入</span>
        <strong>项目加载中</strong>
        <small>读取完成后会自动打开项目主页。</small>
      </button>
    `;
  }
  renderV3Job(null);
}

async function loadV3ProjectTimeline(projectId, { silent = false, detailEpoch = null, shouldContinue = null, throwOnError = false, timeoutMs = 0 } = {}) {
  if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue)) return [];
  if (!projectId) {
    v3State.projectTimeline = [];
    renderV3ProjectTimeline();
    return [];
  }
  try {
    const path = `${v3ApiBase}/projects/${encodeURIComponent(projectId)}/timeline`;
    const signal = v3ProjectDetailSignal(projectId, detailEpoch);
    const payload = timeoutMs > 0
      ? await v3RequestWithTimeout(path, timeoutMs, signal)
      : await request(path, { signal });
    if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue)) return [];
    v3State.projectTimeline = Array.isArray(payload.items) ? payload.items : [];
  } catch (error) {
    if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue)) return [];
    if (throwOnError) throw error;
    v3State.projectTimeline = [];
    if (!silent) showGlobalToast(`项目记录加载失败：${friendlyError(error)}`, "warning");
  }
  if (!v3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue)) return [];
  renderV3ProjectTimeline();
  return v3State.projectTimeline;
}

async function refreshV3CurrentProject({
  silent = true,
  shouldContinue = null,
  sessionReceipt = null,
  restoreJob = true,
  preserveOutputOnError = false,
} = {}) {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId || !v3GenerationSessionOwns(shouldContinue)) return false;
  try {
    const payload = await request(
      `${v3ApiBase}/projects/${encodeURIComponent(projectId)}`,
      { signal: v3ProjectDetailSignal(projectId) },
    );
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    v3State.currentProject = payload.project || v3State.currentProject;
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    syncV3ProjectOutputsFromPayload(payload);
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    if (Array.isArray(payload.templates) && payload.templates.length) {
      v3State.templates = payload.templates;
      v3State.templateCatalogStatus = "ready";
    }
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(projectId, { silent: true, shouldContinue });
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    await loadV3ProjectOutputs({
      silent: true,
      force: true,
      shouldContinue,
      sessionReceipt,
      preserveOnError: preserveOutputOnError,
    });
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    if (restoreJob) {
      await restoreV3LatestProjectJob(v3State.currentProject, { silent: true, shouldContinue });
      if (!v3GenerationSessionOwns(shouldContinue)) return false;
    }
    renderV3ProjectDetail();
    return true;
  } catch (error) {
    if (!v3GenerationSessionOwns(shouldContinue)) return false;
    if (!silent) showGlobalToast(`项目更新失败：${friendlyError(error)}`, "warning");
    return false;
  }
}

function v3ShortText(value, maxLength = 60) {
  const text = String(value || "").trim();
  return text.length > maxLength ? `${text.slice(0, maxLength - 1)}...` : text;
}

function v3LooksCorruptedText(value) {
  const text = String(value || "").trim();
  if (!text) return true;
  const compact = text.replace(/\s/g, "");
  if (compact.length < 4) return false;
  const questionCount = (compact.match(/\?/g) || []).length;
  const replacementCount = (compact.match(/\uFFFD/g) || []).length;
  return (questionCount + replacementCount) / compact.length >= 0.35;
}

function v3ReadableText(value, fallback = "") {
  const text = String(value || "").trim();
  const fallbackText = String(fallback || "").trim();
  if (!text || v3LooksCorruptedText(text)) return fallbackText || "\u0056\u0033 \u9879\u76EE";
  return text;
}

function v3ProjectDisplayTitle(projectOrItem, fallback = "") {
  return v3ReadableText(
    projectOrItem?.project_title || projectOrItem?.title || projectOrItem?.metadata?.project_title,
    fallback || projectOrItem?.short_summary || projectOrItem?.user_goal || projectOrItem?.project_goal || "\u0056\u0033 \u9879\u76EE",
  );
}

function v3ProjectDisplayGoal(projectOrItem, fallback = "") {
  return v3ReadableText(
    projectOrItem?.project_goal || projectOrItem?.goal || projectOrItem?.short_summary || projectOrItem?.user_goal,
    fallback || "\u7EE7\u7EED\u8FD9\u4E2A\u9879\u76EE",
  );
}

function handleV3AssetFiles(event) {
  const files = Array.from(event.target.files || []).filter((file) => /^image\//.test(file.type || ""));
  v3State.files = files.slice(0, 8);
  v3State.uploadedAssets = [];
  v3State.uploadFingerprints = {};
  renderV3Assets();
  if (event.target) event.target.value = "";
  updateV3Notice(v3State.files.length ? `已添加 ${v3State.files.length} 张参考图，V3 会自动判断用途。` : "参考图已清空。", "info");
}

function handleV3AssetListClick(event) {
  const button = event.target.closest("[data-v3-remove-upload]");
  if (!button) return;
  removeV3AssetFile(Number(button.dataset.v3RemoveUpload));
}

function removeV3AssetFile(index) {
  if (!Number.isInteger(index) || index < 0 || index >= v3State.files.length) return;
  v3State.files = v3State.files.filter((_, itemIndex) => itemIndex !== index);
  v3State.uploadedAssets = [];
  v3State.uploadFingerprints = {};
  if (els.v3AssetInput) els.v3AssetInput.value = "";
  renderV3Assets();
  updateV3Notice(
    v3State.files.length
      ? `已移除这张参考图，当前还有 ${v3State.files.length} 张。`
      : "参考图已清空。",
    "info",
  );
}

function renderV3Assets() {
  if (!els.v3AssetList) return;
  const copy = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative");
  if (els.v3AssetSummary) {
    els.v3AssetSummary.textContent = v3State.files.length ? copy.assetSummaryWithCount(v3State.files.length) : copy.assetSummaryEmpty;
  }
  els.v3AssetList.innerHTML = "";
  els.v3AssetList.hidden = v3State.files.length === 0;
  if (!v3State.files.length) {
    updateV3ReferencePriorityStatuses();
    return;
  }
  v3State.files.forEach((file, index) => {
    const row = document.createElement("div");
    row.className = "v3-asset-row";
    row.innerHTML = `
      <span class="v3-asset-file-copy">
        <strong>${escapeHtml(file.name || `参考图 ${index + 1}`)}</strong>
        <small>${escapeHtml(v3FileSizeText(file.size))}</small>
      </span>
      <button type="button" data-v3-remove-upload="${index}" aria-label="移除这张参考图">移除</button>
    `;
    els.v3AssetList.appendChild(row);
  });
  updateV3ReferencePriorityStatuses();
}

function v3FileSizeText(size) {
  const bytes = Number(size || 0);
  if (!bytes) return "-";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function v3UploadedAssetRoleForCurrentTask(file = null) {
  if (v3State.selectedScenario === "ecommerce") return "product_reference";
  if (v3State.selectedScenario === "photography") {
    return v3State.selectedPhotographyReferenceRole || "unknown_reference";
  }
  const text = [
    els.v3PromptInput?.value,
    els.v3NewProjectGoalInput?.value,
    v3State.currentProject?.user_goal,
    v3State.currentProject?.short_summary,
    file?.name,
  ]
    .filter(Boolean)
    .join(" ");
  if (v3LooksLikeHumanReferenceTask(text)) return "face_reference";
  return "unknown_reference";
}

function v3LooksLikeHumanReferenceTask(text) {
  return /(portrait|person|people|woman|girl|man|model|face|beauty|headshot|fashion photo|人像|真人|写真|摄影|模特|美女|人物|女性|女生|男性|脸)/i.test(
    String(text || ""),
  );
}

function v3UploadedReferenceUsePolicy(asset, isEcommerce = false) {
  if (isEcommerce || asset?.role === "product_reference") return "product";
  const text = [
    asset?.role,
    asset?.filename,
    els.v3PromptInput?.value,
    els.v3NewProjectGoalInput?.value,
    v3State.currentProject?.user_goal,
    v3State.currentProject?.short_summary,
  ].filter(Boolean).join(" ");
  if (asset?.role === "face_reference" || asset?.role === "portrait_identity" || v3LooksLikeHumanReferenceTask(text)) {
    return "identity";
  }
  return "general";
}

function v3CsvList(value) {
  return String(value || "")
    .split(/[,，;；\n]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function v3FileFingerprint(file) {
  return `${file.name || "asset"}|${file.size || 0}|${file.lastModified || 0}`;
}

function v3FileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || "");
      resolve(value.includes(",") ? value.split(",").pop() : value);
    };
    reader.onerror = () => reject(reader.error || new Error("File read failed."));
    reader.readAsDataURL(file);
  });
}

async function uploadV3Files() {
  if (!v3State.files.length) {
    v3State.uploadedAssets = [];
    v3State.uploadFingerprints = {};
    return [];
  }
  const uploaded = [];
  const cache = { ...v3State.uploadFingerprints };
  for (const file of v3State.files) {
    const fingerprint = v3FileFingerprint(file);
    if (cache[fingerprint]) {
      uploaded.push(cache[fingerprint]);
      continue;
    }
    updateV3Notice(`正在上传 ${file.name || "参考图"}...`, "info");
    const created = await request(`${v3ApiBase}/uploads`, {
      method: "POST",
      body: {
        filename: file.name || "reference.png",
        mime_type: file.type || "image/png",
        size_bytes: file.size || 0,
        role: v3UploadedAssetRoleForCurrentTask(file),
        metadata: {
          frontend_surface: "commercial_v3_project_mode",
          frontend_fingerprint: fingerprint,
          selected_upload_role: v3UploadedAssetRoleForCurrentTask(file),
        },
      },
    });
    const contentBase64 = await v3FileToBase64(file);
    await request(created.upload_url || `${v3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/content`, {
      method: "PUT",
      body: {
        content_base64: contentBase64,
        mime_type: file.type || created.mime_type || "image/png",
      },
    });
    const ready = await request(`${v3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/complete`, { method: "POST" });
    cache[fingerprint] = ready;
    uploaded.push(ready);
  }
  v3State.uploadFingerprints = cache;
  v3State.uploadedAssets = uploaded;
  renderV3Assets();
  return uploaded;
}

async function maybePersistV3UploadedReferences(uploadedAssets = []) {
  const projectId = v3State.currentProject?.project_id;
  const assets = Array.isArray(uploadedAssets) ? uploadedAssets.filter((asset) => asset?.asset_id) : [];
  if (!projectId || !assets.length) return;
  const isEcommerce = v3State.selectedScenario === "ecommerce";
  if (!isEcommerce) return; // Standard references belong only to the explicit current task.
  const confirmationText = "要把这次上传的参考图作为本项目后续参考吗？";
  const shouldPersist = isEcommerce || window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!shouldPersist) return;
  for (const asset of assets) {
    await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/references`, {
      method: "POST",
      body: {
        asset_ref_id: asset.asset_id,
        source_type: "uploaded",
        label: asset.filename || (isEcommerce ? "商品图" : "上传参考"),
        user_note: isEcommerce ? "作为这个电商项目的商品参考图" : "用户确认作为本项目后续参考",
        use_policy: v3UploadedReferenceUsePolicy(asset, isEcommerce),
        metadata: {
          frontend_surface: "commercial_v3_project_mode",
          persisted_after_generation: true,
        },
      },
    });
  }
  await refreshV3CurrentProject({ silent: true });
  updateV3Notice(isEcommerce ? "商品图已保存到这个项目，后续电商图片会继续参考。" : "参考图已保存到这个项目，后续生成会继续沿用。", "success");
}

function v3TextLines(value) {
  return String(value || "")
    .split(/\n|;|；/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function v3ProjectHasProductReference(project) {
  const references = Array.isArray(project?.reference_assets) ? project.reference_assets : [];
  const hasProductReference = references.some((item) => item?.status !== "inactive" && item?.use_policy === "product");
  const uploadedRefs = Array.isArray(project?.uploaded_asset_refs) ? project.uploaded_asset_refs : [];
  return hasProductReference || uploadedRefs.some((item) => (
    item?.asset_id
    && item?.status !== "inactive"
    && ["product", "product_reference", "subject_reference"].includes(item?.role)
  ));
}

function v3EcommerceCopyLocaleValue() {
  const value = (els.v3EcommerceCopyLocaleInput?.value || "").trim();
  return ["", "en-US", "zh-CN", "ru-RU"].includes(value) ? value : "";
}

function v3EcommerceCopyLocaleLabel(locale) {
  const labels = {
    "en-US": "英文（美国）",
    "zh-CN": "简体中文",
    "ru-RU": "俄语",
  };
  return labels[locale] || locale || "按平台和市场自动判断";
}

function v3EcommerceProfilePatch() {
  const keywordItems = v3CsvList(els.v3EcommerceKeywordsInput?.value || "");
  const sellingPoints = v3TextLines(els.v3EcommerceSellingPointsInput?.value || "");
  const copyLocale = v3EcommerceCopyLocaleValue();
  const approvedLiteralCopy = (els.v3EcommerceApprovedCopyInput?.value || "").trim();
  return {
    product_name: (els.v3BrandNameInput?.value || "").trim() || null,
    product_category: (els.v3EcommerceCategoryInput?.value || "").trim() || null,
    target_platform: (els.v3EcommercePlatformInput?.value || "generic").trim(),
    target_market: (els.v3EcommerceMarketInput?.value || "").trim() || null,
    target_audience: (els.v3EcommerceAudienceInput?.value || "").trim() || null,
    core_selling_points: sellingPoints,
    must_keep_facts: v3TextLines(els.v3EcommerceSpecsInput?.value || ""),
    avoid_claims: v3CsvList(els.v3EcommerceClaimsInput?.value || ""),
    keyword_roots: keywordItems,
    keywords: keywordItems,
    competitor_notes: v3CsvList(els.v3EcommerceCompetitorInput?.value || ""),
    metadata: {
      copy_locale: copyLocale || null,
      approved_literal_copy: approvedLiteralCopy || null,
    },
  };
}

const v3EcommerceExactCountContract = Object.freeze([1, 2, 4, 7]);

function v3LoadedTemplateById(templateId) {
  const templates = Array.isArray(v3State.templates) ? v3State.templates : [];
  return templates.find((template) => template?.template_id === templateId) || null;
}

function v3DeclaredGenerationCounts(templateId = v3State.selectedTemplate) {
  // Count projection must not make an unavailable template catalog usable.
  // Shared catalog/create authorization owns the failure and recovery state.
  const template = v3LoadedTemplateById(templateId);
  const declared = template?.generation_count_contract
    || template?.capability_contract?.generation_counts
    || template?.capabilities?.generation_counts;
  const parsed = Array.isArray(declared)
    ? declared.map((value) => Number.parseInt(String(value), 10)).filter((value) => Number.isFinite(value) && value > 0)
    : [];
  if (parsed.length) return [...new Set(parsed)].sort((left, right) => left - right);
  return templateId === "ecommerce_template" ? [...v3EcommerceExactCountContract] : [1, 2, 3, 4];
}

function v3BoundedGenerationCount(value, scenarioId = v3State.selectedScenario) {
  const number = Number.parseInt(String(value ?? ""), 10);
  const templateId = v3TemplateIdForScenario(scenarioId || "general_creative");
  const supported = v3DeclaredGenerationCounts(templateId);
  if (!Number.isFinite(number)) return supported.includes(2) ? 2 : supported[0] || 1;
  return supported.includes(number) ? number : (supported.includes(2) ? 2 : supported[0] || 1);
}

function v3FixedGenerationCountForSelectedScenario() {
  const scenarioId = v3State.selectedScenario
    || v3ScenarioForTemplate(v3State.currentProject?.primary_template_id || v3State.selectedTemplate || "general_template");
  if (scenarioId !== "photography") return null;
  return v3State.selectedPreset === "professional_set" ? 3 : 1;
}

function setV3ContinuationGenerationDefaults() {
  const fixedCount = v3FixedGenerationCountForSelectedScenario();
  const scenarioId = v3State.selectedScenario || "general_creative";
  const supported = v3DeclaredGenerationCounts(v3TemplateIdForScenario(scenarioId));
  const stored = v3State.currentProject?.generation_preferences;
  const storedCount = scenarioId === "general_creative"
    ? stored?.general?.requested_image_count ?? stored?.requested_image_count
    : stored?.photography?.requested_image_count ?? stored?.requested_image_count;
  const fallback = supported.includes(2) ? 2 : supported[0] || 1;
  const count = fixedCount ?? v3BoundedGenerationCount(storedCount ?? v3State.generationCount ?? fallback, scenarioId);
  v3State.generationCount = count;
  if (els.v3CountInput) els.v3CountInput.value = String(count);
  syncV3GenerationCountControl();
}

function syncV3GenerationCountControl() {
  const fixedCount = v3FixedGenerationCountForSelectedScenario();
  const input = els.v3CountInput;
  const scenarioId = v3State.selectedScenario || "general_creative";
  const supported = v3DeclaredGenerationCounts(v3TemplateIdForScenario(scenarioId));
  const requested = v3BoundedGenerationCount(input?.value || v3State.generationCount || 2, scenarioId);
  if (input && input.tagName === "SELECT") {
    input.innerHTML = supported
      .map((count) => `<option value="${count}">${count} 张</option>`)
      .join("");
  }
  if (fixedCount === null) {
    if (input) {
      v3State.generationCount = requested;
      input.value = String(requested);
      input.disabled = false;
      input.removeAttribute("aria-label");
    }
    if (els.v3CountHint) els.v3CountHint.hidden = true;
    return;
  }
  v3State.generationCount = fixedCount;
  if (input) {
    input.value = String(fixedCount);
    input.disabled = true;
    input.setAttribute("aria-label", `摄影模式固定生成数量 ${fixedCount} 张`);
  }
  if (els.v3CountHint) {
    els.v3CountHint.textContent = "张数由当前拍摄方式固定。";
    els.v3CountHint.hidden = false;
  }
}

function v3CurrentGenerationSettings() {
  const fixedCount = v3FixedGenerationCountForSelectedScenario();
  const scenarioId = v3State.selectedScenario || "general_creative";
  const stateCount = Number.parseInt(String(v3State.generationCount ?? ""), 10);
  const countSource = Number.isFinite(stateCount) ? stateCount : els.v3CountInput?.value || 2;
  const count = fixedCount ?? v3BoundedGenerationCount(countSource, scenarioId);
  const size = String(v3State.selectedSize || "");
  v3State.generationCount = count;
  v3State.selectedSize = size;
  if (els.v3CountInput) {
    els.v3CountInput.value = String(count);
    els.v3CountInput.disabled = fixedCount !== null;
  }
  return {
    count,
    size,
    sizeLabel: v3SizeLabel(size),
  };
}

function v3AdvancedReferenceControlsPayload() {
  return {
    preserve_person_identity: Boolean(els.v3PreservePersonIdentityInput?.checked) && v3HasPersonIdentityReferenceForAdvancedControls(),
    preserve_product_appearance: Boolean(els.v3PreserveProductAppearanceInput?.checked),
    preserve_scene_consistency: Boolean(els.v3PreserveSceneConsistencyInput?.checked),
  };
}

function v3EcommerceAdvancedReferenceControlsPayload() {
  return {
    preserve_person_identity: Boolean(els.v3EcommercePreservePersonIdentityInput?.checked) && v3HasPersonIdentityReferenceForAdvancedControls(),
    preserve_product_appearance: Boolean(els.v3EcommercePreserveProductAppearanceInput?.checked),
    preserve_scene_consistency: Boolean(els.v3EcommercePreserveSceneConsistencyInput?.checked),
  };
}

function v3AdvancedReferenceControlsPayloadForScenario(scenarioId = v3State.selectedScenario) {
  if (scenarioId === "ecommerce") return v3EcommerceAdvancedReferenceControlsPayload();
  if (scenarioId === "general_creative") return v3AdvancedReferenceControlsPayload();
  return undefined;
}

function v3HasActiveReferenceForAdvancedControls() {
  return Boolean(
    (v3State.files && v3State.files.length)
      || (v3State.uploadedAssets && v3State.uploadedAssets.length)
      || v3UsefulReferenceItems(v3State.currentProject).length
      || v3ProjectHasProductReference(v3State.currentProject)
  );
}

function v3HasPersonIdentityReferenceForAdvancedControls() {
  const references = [
    ...(Array.isArray(v3State.uploadedAssets) ? v3State.uploadedAssets : []),
    ...v3UsefulReferenceItems(v3State.currentProject),
  ];
  const hasTypedPersonReference = references.some((item) => {
    const text = [item?.role, item?.use_policy, item?.declared_role, item?.intended_use, item?.filename]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return /portrait|face|person|character|human|人像|人物|脸|面部/.test(text);
  });
  if (hasTypedPersonReference) return true;
  const goal = els.v3PromptInput?.value || v3State.currentProject?.user_goal || "";
  return Boolean(v3State.files?.length && v3LooksLikeHumanReferenceTask(goal));
}

function v3HasProductReferenceForAdvancedControls() {
  if (v3ProjectHasProductReference(v3State.currentProject)) return true;
  return [
    ...(Array.isArray(v3State.uploadedAssets) ? v3State.uploadedAssets : []),
    ...v3UsefulReferenceItems(v3State.currentProject),
  ].some((item) => /product|商品|物品|logo|brand/.test([
    item?.role,
    item?.use_policy,
    item?.declared_role,
    item?.intended_use,
  ].filter(Boolean).join(" ").toLowerCase()));
}

function v3ReferencePriorityStatusText(controls, hasReference, { hasProductReference = false } = {}) {
  if (!hasReference) return "上传参考图后，可优先保持人物、物品或场景一致";
  if (controls.preserve_person_identity) return "已保持同一个人的长相，造型和场景按本次要求";
  if (hasProductReference) return "已保持参考物品的外观，场景和镜头按本次要求";
  if (controls.preserve_product_appearance || controls.preserve_scene_consistency) return "已开启参考图一致性";
  return "参考图会作为普通画面参考";
}

function updateV3ReferencePriorityStatus() {
  if (!els.v3ReferencePriorityStatus) return;
  els.v3ReferencePriorityStatus.textContent = v3ReferencePriorityStatusText(
    v3AdvancedReferenceControlsPayload(),
    v3HasActiveReferenceForAdvancedControls(),
    { hasProductReference: v3HasProductReferenceForAdvancedControls() },
  );
}

function updateV3EcommerceReferencePriorityStatus() {
  if (!els.v3EcommerceReferencePriorityStatus) return;
  els.v3EcommerceReferencePriorityStatus.textContent = v3ReferencePriorityStatusText(
    v3EcommerceAdvancedReferenceControlsPayload(),
    v3HasActiveReferenceForAdvancedControls(),
    { hasProductReference: v3HasProductReferenceForAdvancedControls() },
  );
}

function updateV3ReferencePriorityStatuses() {
  updateV3ReferencePriorityStatus();
  updateV3EcommerceReferencePriorityStatus();
}

function syncV3SharedAdvancedFieldPlacement(selected = v3State.selectedScenario) {
  const targetSlot = selected === "ecommerce" ? els.v3EcommerceAdvancedFieldsSlot : els.v3GeneralAdvancedFieldsSlot;
  if (!targetSlot || !els.v3SharedBrandFields) return;
  if (els.v3SharedBrandFields.parentElement !== targetSlot) {
    targetSlot.appendChild(els.v3SharedBrandFields);
  }
}

function v3SizeLabel(size) {
  const labels = {
    "1024x1536": "竖版",
    "1024x1024": "方图",
    "1536x1024": "横版",
  };
  return labels[size] || "自动";
}

function buildV3JobPayload(uploadedAssets = v3State.uploadedAssets) {
  if (!v3State.currentProject?.project_id) {
    throw new Error("请先新建或打开一个 V3 项目。");
  }
  const userInput = (els.v3PromptInput?.value || v3State.currentProject.user_goal || v3State.currentProject.short_summary || "").trim();
  if (!userInput) {
    throw new Error("请先输入简单需求。");
  }
  const projectTemplateId = v3ProjectTemplateId(v3State.currentProject);
  if (!projectTemplateId) {
    throw new Error("这个项目的类型还没有确认，暂时不能生成。请返回项目列表后重新打开，或新建项目。 ");
  }
  const scenarioId = v3ScenarioForTemplate(projectTemplateId);
  const templateId = v3TemplateIdForScenario(scenarioId);
  if (templateId !== projectTemplateId) {
    throw new Error("项目类型与当前制作页面不一致。请重新打开该项目后再试。 ");
  }
  v3State.selectedTemplate = templateId;
  v3State.selectedScenario = scenarioId;
  if (!v3ScenarioCanCreate(scenarioId)) {
    throw new Error("这个模板还不能创建新内容。");
  }
  const hasProductReference = scenarioId === "ecommerce" && (uploadedAssets.length > 0 || v3ProjectHasProductReference(v3State.currentProject));
  const brandName = (els.v3BrandNameInput?.value || "").trim();
  const brandTone = (els.v3BrandToneInput?.value || "").trim();
  const generationSettings = v3CurrentGenerationSettings();
  const selectedVariationMode = scenarioId === "general_creative"
    ? v3CanonicalVariationMode(v3State.selectedVariationMode || "auto")
    : "";
  const hasReferenceForVariation = Boolean(
    uploadedAssets.length || v3UsefulReferenceItems(v3State.currentProject).length,
  );
  const inferredVariationMode = scenarioId === "general_creative"
    ? inferV3VariationMode(userInput, {
        requestedCount: generationSettings.count,
        hasReference: hasReferenceForVariation,
        selectedSize: generationSettings.size,
      })
    : "";
  const effectiveVariationMode = selectedVariationMode && selectedVariationMode !== "auto" ? selectedVariationMode : inferredVariationMode;
  const generationPreferences = v3GenerationPreferencesPayload(scenarioId, generationSettings.count, {
    hasReference: hasReferenceForVariation,
    selectedSize: generationSettings.size,
  });
  const advancedReferenceControls = v3AdvancedReferenceControlsPayloadForScenario(scenarioId);
  const ecommerceCopyLocale = scenarioId === "ecommerce" ? v3EcommerceCopyLocaleValue() : "";
  const ecommerceApprovedLiteralCopy = scenarioId === "ecommerce" ? (els.v3EcommerceApprovedCopyInput?.value || "").trim() : "";
  const photographerProfile = scenarioId === "photography"
    ? ((v3State.photographerProfiles || []).find((item) => item.profile_id === v3State.selectedPhotographerProfileId)
      || (v3State.photographerProfilesLoaded && v3State.selectedPhotographerProfileId === "general_photography"
        ? { profile_id: "general_photography", binding_mode: "general" }
        : null))
    : null;
  const namedPhotographerProfileConfirmed = photographerProfile?.binding_mode === "named"
    && v3State.confirmedPhotographerProfileId === photographerProfile.profile_id
    && v3State.confirmedPhotographerProfileVersion === (photographerProfile.profile_version || "");
  if (scenarioId === "photography" && v3State.photographerProfilesError) {
    throw new Error("摄影师档案目录暂时无法读取。为避免误绑档案，请刷新后再试。 ");
  }
  if (scenarioId === "photography" && photographerProfile?.binding_mode === "named" && !namedPhotographerProfileConfirmed) {
    throw new Error("请先确认要使用的摄影师档案及其版本，或改选通用摄影。 ");
  }
  if (scenarioId === "photography" && !photographerProfile) {
    throw new Error("请等待摄影师档案加载完成后再生成。 ");
  }
  const selectedPhotographerProfileId = photographerProfile?.profile_id || "general_photography";
  const hasUploadedReference = uploadedAssets.length > 0;
  const existingPhotographyReferences = v3UsefulReferenceItems(v3State.currentProject);
  const hasPhotographyReference = hasUploadedReference || existingPhotographyReferences.length > 0;
  if (scenarioId === "photography" && v3State.selectedPreset === "reference_reshoot" && !hasPhotographyReference) {
    throw new Error("参考重拍需要先上传一张参考图。 ");
  }
  if (scenarioId === "photography" && v3State.selectedPhotographyScene === "animal" && hasPhotographyReference
    && v3State.selectedPhotographyReferenceRole !== "nonhuman_identity_reference") {
    throw new Error("动物或宠物身份参考必须选择“动物/宠物身份参考”。 ");
  }
  const payload = {
    user_input: userInput,
    template_id: templateId,
    photographer_profile_id: scenarioId === "photography" ? selectedPhotographerProfileId : undefined,
    photographer_profile_selection_source: namedPhotographerProfileConfirmed ? "user_explicit_ui" : undefined,
    uploaded_asset_ids: uploadedAssets.map((asset) => asset.asset_id),
    use_project_context: true,
    advanced_reference_controls: advancedReferenceControls,
    metadata: {
      frontend_surface: "commercial_v3_project_mode",
      interaction_style: "project_card_module",
      advanced_reference_controls: advancedReferenceControls,
      selected_mode_id: scenarioId === "ecommerce" ? undefined : v3State.selectedPreset,
      selected_preset_id: scenarioId === "ecommerce" ? undefined : v3State.selectedPreset,
      variation_mode: scenarioId === "general_creative" ? selectedVariationMode : undefined,
      variation_mode_override: scenarioId === "general_creative" && selectedVariationMode !== "auto"
        ? selectedVariationMode
        : undefined,
      inferred_variation_mode: scenarioId === "general_creative" ? inferredVariationMode : undefined,
      effective_variation_mode: scenarioId === "general_creative" ? effectiveVariationMode : undefined,
      variation_mode_source: scenarioId === "general_creative" ? (selectedVariationMode === "auto" ? "auto" : "manual") : undefined,
      variation_mode_label: scenarioId === "general_creative" ? v3VariationModeLabel(effectiveVariationMode) : undefined,
      generation_preferences: generationPreferences,
      brand_or_project_name: brandName || undefined,
      visual_tone: brandTone || undefined,
      requested_image_count: generationSettings.count,
      requested_image_size: generationSettings.size || undefined,
      requested_aspect_label: generationSettings.sizeLabel,
      v3_user_initiated_generation: true,
      v3_retry_after_terminal_job_id: (
        v3State.currentJob?.job_id
        && ["generated", "selected", "ready", "blocked", "failed", "not_found"].includes(
          String(v3State.currentJob?.status || "").trim().toLowerCase(),
        )
        && v3JobVisibleImageCount(v3State.currentJob) === 0
          ? v3State.currentJob.job_id
          : undefined
      ),
      scene_domain: scenarioId === "photography" ? v3State.selectedPhotographyScene : undefined,
      photography_reference_role: scenarioId === "photography" && hasPhotographyReference ? v3State.selectedPhotographyReferenceRole : undefined,
      has_product_reference: scenarioId === "ecommerce" ? hasProductReference : undefined,
      ecommerce_text_to_image_fallback: scenarioId === "ecommerce" ? !hasProductReference : undefined,
      ecommerce_copy_locale: ecommerceCopyLocale || undefined,
      ecommerce_approved_literal_copy: ecommerceApprovedLiteralCopy || undefined,
      reference_files: uploadedAssets.map((asset) => ({
        asset_id: asset.asset_id,
        name: asset.filename,
        type: asset.mime_type,
        size: asset.size_bytes,
        role: asset.role,
        content_url: asset.content_url,
      })),
    },
  };
  if (scenarioId === "ecommerce") {
    payload.commerce_profile_patch = v3EcommerceProfilePatch();
  }
  return payload;
}

async function recoverV3PlannedJob(projectId, operationId, { shouldContinue = null } = {}) {
  const cleanOperationId = String(operationId || "").trim();
  if (!cleanOperationId) return { operation: null, job: null };
  const operationEndpoint = `${v3ApiBase}/projects/${encodeURIComponent(projectId)}/planning-operations/${encodeURIComponent(cleanOperationId)}`;
  for (let attempt = 1; v3GenerationSessionOwns(shouldContinue); attempt += 1) {
    const delay = attempt === 1 ? 450 : attempt <= 12 ? 2500 : 10000;
    await new Promise((resolve) => window.setTimeout(resolve, delay));
    if (!v3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
    try {
      const operation = await readWithTimeout(request, operationEndpoint);
      if (!v3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
      if (operation?.state === "planning_failed") {
        if (operation.operation_id !== cleanOperationId) continue;
        await refreshV3CurrentProject({ silent: true, shouldContinue, restoreJob: false });
        if (!v3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
        renderV3ProjectDetail();
        return { operation, job: null };
      }
      if (operation?.state === "completed" && operation.operation_id === cleanOperationId) {
        const jobId = String(operation.job_id || "").trim();
        if (!jobId) throw new Error("v3_planning_operation_job_missing");
        const job = await readWithTimeout(request, `${v3ApiBase}/jobs/${encodeURIComponent(jobId)}`);
        if (!v3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
        if (job?.job_id !== jobId) continue;
        return { operation: null, job };
      }
      if (operation?.operation_id !== cleanOperationId || operation?.state !== "planning") continue;
      setV3Progress("planning", `V3 中枢正在理解需求并规划画面，已刷新 ${attempt} 次。`);
    } catch (_error) {
      if (!v3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
      setV3Progress("planning", `正在核对后台规划进度，已刷新 ${attempt} 次。`);
    }
  }
  return { operation: null, job: null };
}

async function createV3Job() {
  const projectId = v3State.currentProject?.project_id;
  if (!projectId || v3State.loading || v3State.followingGeneration?.projectId === projectId) return;
  if (globalThis.AlchemyReceipts?.original?.("v3", projectId)) {
    globalThis.AlchemyReceipts.renderOriginals();
    return;
  }
  if (v3State.projectVisualAssetBindingState === "blocked") {
    await openV3VisualAssetBindingDialog();
    showGlobalToast("当前绑定的视觉资产需要先处理。请在弹窗里选择其他已启用资产，或解除绑定后再继续生成。", "warning");
    return;
  }
  let ecommerceSession = null;
  const detailEpoch = v3State.projectDetailEpoch;
  const follow = { projectId };
  v3State.followingGeneration = follow;
  const shouldContinue = () => v3State.followingGeneration === follow
    && v3State.currentProject?.project_id === projectId
    && v3State.projectDetailEpoch === detailEpoch
    && (!ecommerceSession || v3EcommerceGenerationSessionOwns(ecommerceSession));
  try {
    const copy = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative");
    if (v3State.selectedScenario === "ecommerce") {
      ecommerceSession = v3StartEcommerceGenerationSession(v3State.currentProject?.project_id);
    }
    setV3Busy(true, v3State.files.length ? "上传并生成中..." : copy.busyLabel);
    startV3Progress("uploading", v3State.files.length ? "正在上传并理解参考图。" : "正在准备项目上下文。");
    const uploadedAssets = await uploadV3Files();
    if (!shouldContinue()) return;
    setV3Progress("planning", "V3 中枢正在理解需求并规划画面。");
    const payload = buildV3JobPayload(uploadedAssets);
    const generationSettings = v3CurrentGenerationSettings();
    payload.auto_generate = {
      quality_mode: "standard",
      metadata: {
        frontend_surface: "commercial_v3_project_mode",
        require_real_images: true,
        requested_image_count: generationSettings.count,
        requested_image_size: generationSettings.size || null,
        advanced_reference_controls: payload.metadata.advanced_reference_controls,
        variation_mode: payload.metadata.variation_mode,
        variation_mode_override: payload.metadata.variation_mode_override,
        inferred_variation_mode: payload.metadata.inferred_variation_mode,
        effective_variation_mode: payload.metadata.effective_variation_mode,
        variation_mode_source: payload.metadata.variation_mode_source,
        generation_preferences: payload.metadata.generation_preferences,
        has_product_reference: payload.metadata.has_product_reference,
        ecommerce_text_to_image_fallback: payload.metadata.ecommerce_text_to_image_fallback,
      },
    };
    updateV3Notice(copy.planningNotice, "info");
    let created = await request(`${v3ApiBase}/projects/${encodeURIComponent(projectId)}/jobs`, { method: "POST", body: payload, taskSubmission: "v3" });
    if (!shouldContinue()) return;
    if (uploadedAssets.length && (created?.job_id || created?.metadata?.current_operation?.operation_id)) clearV3PendingUploads({ render: true });
    v3State.currentJob = created;
    v3State.selectedResult = null;
    syncV3ProjectOutputsFromPayload(created);
    if (String(created?.status || "").trim().toLowerCase() === "planning" && !String(created?.job_id || "").trim()) {
      const operationId = String(created?.metadata?.current_operation?.operation_id || "").trim();
      v3State.currentJob = null;
      renderV3Job(null);
      if (!operationId) {
        updateV3Notice("后台已接受规划请求，但没有返回本次操作编号。项目已保留，请刷新项目状态后再试。", "warning");
        return;
      }
      const planningResult = await recoverV3PlannedJob(projectId, operationId, { shouldContinue });
      if (!shouldContinue()) return;
      if (!planningResult?.job) {
        if (planningResult?.operation?.state === "planning_failed") {
          globalThis.AlchemyReceipts?.observe?.("v3", projectId, planningResult.operation, operationId);
          updateV3Notice(v3PlanningFailureMessage(planningResult.operation), "warning");
        }
        return;
      }
      created = planningResult.job;
      globalThis.AlchemyReceipts?.observe?.("v3", projectId, created, operationId);
      v3State.currentJob = created;
      syncV3ProjectOutputsFromPayload(created);
    }
    if (v3State.selectedScenario === "ecommerce" && created?.job_id) {
      v3SetEcommerceSubmissionReceipt(v3State.currentProject?.project_id, created.job_id);
      v3SettleEcommerceTerminalReceipt(created);
    }
    if (!shouldContinue()) return;
    if (!v3IsTerminalJob(created)) {
      let generated = created;
      if (!v3JobHasTerminalOutcome(created)) {
        renderV3Job(created);
        setV3Progress("generating", created?.metadata?.background_generation_started === false ? "后台已有同一任务在生成，正在同步结果。" : "后台已开始生成，页面会持续刷新结果。");
        generated = await recoverV3GeneratedJob(projectId, created.job_id, new Error("v3_background_generation_pending"), {
          expectedCount: generationSettings.count,
          shouldContinue,
          sessionReceipt: ecommerceSession,
          followToTerminal: true,
        });
      }
      await completeV3GeneratedJob(generated, uploadedAssets, copy, {
        expectedCount: generationSettings.count,
        shouldContinue,
        sessionReceipt: ecommerceSession,
      });
      return;
    }
    if (v3IsTerminalJob(created)) {
      renderV3Job(created);
      if (created.metadata?.image_billing?.status === "blocked") {
        setV3Progress("failed", v3ImageBillingNotice(created), "warning");
        return;
      }
      await loadV3ProjectOutputs({
        silent: true,
        force: true,
        limit: 160,
        projectId,
        shouldContinue,
        sessionReceipt: ecommerceSession,
      });
      if (!shouldContinue()) return;
      const recoveredFromOutputs = v3RecoveredJobFromProjectOutputs(created.job_id, created, { allowPartial: true });
      if (recoveredFromOutputs) {
        await completeV3GeneratedJob(recoveredFromOutputs, uploadedAssets, copy, {
          expectedCount: generationSettings.count,
          shouldContinue,
          sessionReceipt: ecommerceSession,
        });
        return;
      }
      const ecommerceFailure = v3EcommerceFailureMessage(created);
      if (ecommerceFailure) {
        v3SettleEcommerceTerminalReceipt(created);
        updateV3Notice(v3IsActiveEcommerceTerminalReceipt(created) ? v3EcommerceTerminalReceiptMessage(created) : ecommerceFailure, "warning");
        return;
      }
      const photographyFailure = payload.template_id === "photographer_template" ? v3ProviderFailureUserMessage(created) : "";
      if (photographyFailure) {
        updateV3Notice(photographyFailure, "warning");
        return;
      }
    }
    const terminalFailure = v3ProviderFailureUserMessage(created);
    updateV3Notice(v3IsTerminalJob(created) ? (terminalFailure || "本次未获得可交付图片。项目和原始参考已保留，请确认需求后再次尝试。") : "已理解需求，可以继续生成图片。", v3IsTerminalJob(created) ? "warning" : "success");
  } catch (error) {
    if (!shouldContinue()) return;
    if (error?.pendingReceipt) {
      updateV3Notice(error.message);
      return;
    }
    if (error?.status === 409 && error.message.includes("workbench_project_planning_in_progress")) {
      if (v3State.selectedScenario === "ecommerce") v3SettleEcommerceSubmissionError(error);
      const message = "项目上一批仍在规划或生成，本次需求尚未提交。草稿和参考图已保留，请等上一批结束后重试。";
      setV3Progress("failed", message, "warning");
      updateV3Notice(message, "warning");
      return;
    }
    if (v3State.selectedScenario === "ecommerce") {
      v3SettleEcommerceSubmissionError(error);
      updateV3Notice("本次提交未完成。项目和原始参考已保留，请确认需求后再次尝试。", "warning");
      return;
    }
    const detail = friendlyError(error);
    const status = Number(error?.status || 0);
    if (status >= 400 && status < 500) {
      updateV3Notice(`当前生成请求被拒绝：${detail}。项目已保留，可以修改后再试。`, "warning");
      return;
    }
    updateV3Notice(`V3 暂时没有读到完成结果：${detail}。项目已保留，可以稍后刷新。`, "warning");
  } finally {
    if (v3State.followingGeneration === follow) {
      const active = shouldContinue();
      v3State.followingGeneration = null;
      if (active) {
        clearV3RecoverPolling();
        clearV3ProgressTimer();
        setV3Busy(false);
        globalThis.AlchemyReceipts?.renderOriginals?.();
      }
    }
  }
}

async function completeV3GeneratedJob(
  generated,
  uploadedAssets = [],
  copy = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative"),
  { expectedCount = null, shouldContinue = null, sessionReceipt = null } = {},
) {
  if (typeof shouldContinue === "function" && !shouldContinue()) return null;
  v3State.currentJob = generated;
  globalThis.AlchemyReceipts?.observe?.("v3", receiptProjectId(), generated);
  v3SettleEcommerceTerminalReceipt(generated);
  v3State.activeProjectStep = "compose";
  syncV3ProjectOutputsFromPayload(generated);
  const partialRecovery = v3JobHasRecoverablePartialDelivery(generated, expectedCount);
  const deliveryWithheld = v3JobDeliveryWithheld(generated);
  const finalDelivery = v3FinalDeliveryProjection(generated);
  const formalPartialDelivery = partialRecovery && finalDelivery?.partial_delivery === true;
  const failedCount = Number(finalDelivery?.generation_failed_count || 0);
  const partialDeliveryNotice = formalPartialDelivery
    ? (failedCount > 0
      ? `已交付 ${Number(finalDelivery.final_delivery_output_count)} 张合格图片，另有 ${failedCount} 张生成失败。`
      : `已交付 ${Number(finalDelivery.final_delivery_output_count)} 张合格图片；其余图片未通过审核或需要人工确认。`)
    : "已保留已成功生成的图片；同组后续图片未完成，可先查看、下载或继续生成。";
  const hasExpectedDelivery = v3JobHasExpectedVisibleImages(generated, expectedCount);
  const terminalFailure = ["blocked", "failed", "not_found"].includes(
    String(generated?.status || "").trim().toLowerCase()
  );
  const missingDelivery = !hasExpectedDelivery && !partialRecovery && !deliveryWithheld;
  const failedWithoutPartialDelivery = (terminalFailure && !partialRecovery) || missingDelivery;
  const billingNotice = generated?.metadata?.image_billing ? v3ImageBillingNotice(generated) : "";
  const terminalFailureNotice = generated?.metadata?.image_billing?.status === "blocked"
    ? billingNotice
    : missingDelivery && !terminalFailure
    ? "任务已结束，但没有可交付图片；项目记录已保留。"
    : generated?.status === "not_found"
    ? "任务不存在或已无法恢复，请从项目中重新发起生成。"
    : generated?.status === "failed"
      ? (generated.warnings?.[0] || "生成任务失败，项目记录已保留。")
      : (generated.warnings?.[0] || "生成遇到阻碍，已保留项目记录。");
  setV3Progress(
    failedWithoutPartialDelivery ? "failed" : deliveryWithheld ? "review_blocked" : "completed",
    failedWithoutPartialDelivery
      ? terminalFailureNotice
      : deliveryWithheld
        ? v3JobFinalDeliveryNotice(generated)
      : partialRecovery
        ? partialDeliveryNotice
        : billingNotice || "后台已完成出图，正在刷新项目图片。",
    failedWithoutPartialDelivery || deliveryWithheld ? "warning" : partialRecovery ? "warning" : "success"
  );
  const itemMedia = (item) => [
    v3OutputItemIdentity(item), v3OutputImageCandidates(item), v3OutputDownloadUrl(item),
    generatedImageSourceText(item, v3State.currentJob),
  ];
  const resultSignature = () => JSON.stringify([
    v3CurrentJobImageItems(v3State.currentJob).map((item) => [
      ...itemMedia(item), v3IsOutputItemSelected(item), v3OutputDisplayPurpose(item),
      item.status || v3State.currentJob?.status, v3OutputItemCandidateId(item), v3OutputItemAssetId(item),
      item.metadata?.photography_lineage_role || item.metadata?.role_key || item.role_key || "",
    ]),
    v3ReviewOnlyJobImageItems(v3State.currentJob).map((item) => [...itemMedia(item), v3ProjectReviewReason(item)]),
  ]);
  const previousResult = resultSignature();
  renderV3Job(generated);
  await loadV3ProjectOutputs({
    silent: true,
    force: true,
    limit: 160,
    shouldContinue,
    sessionReceipt,
    preserveOnError: true,
  });
  if (typeof shouldContinue === "function" && !shouldContinue()) return null;
  if (syncV3CurrentJobFromProjectOutputs({ preferLatest: false })) {
    renderV3Job(v3State.currentJob);
  } else if (resultSignature() !== previousResult) {
    renderV3ResultBoard(v3State.currentJob);
  }
  await maybePersistV3UploadedReferences(uploadedAssets);
  if (typeof shouldContinue === "function" && !shouldContinue()) return null;
  if (uploadedAssets.length) clearV3PendingUploads({ render: true });
  if (els.v3ProjectSubpage && !els.v3ProjectSubpage.hidden) {
    openV3ProjectSubpage("compose");
  }
  if (failedWithoutPartialDelivery && generated?.metadata?.image_billing?.status !== "blocked") {
    const ecommerceFailure = v3EcommerceFailureMessage(generated);
    if (ecommerceFailure) {
      updateV3Notice(ecommerceFailure, "warning");
      return;
    }
  }
  updateV3Notice(
    failedWithoutPartialDelivery
      ? terminalFailureNotice
      : deliveryWithheld
        ? v3JobFinalDeliveryNotice(generated)
      : partialRecovery
        ? [partialDeliveryNotice, billingNotice].filter(Boolean).join(" ")
        : billingNotice || copy.generatedNotice,
    failedWithoutPartialDelivery || deliveryWithheld || partialRecovery ? "warning" : "success"
  );
}

async function runV3GenerationWithRecovery({ projectId, jobId, body, expectedCount = null }) {
  const endpoint = `${v3ApiBase}/projects/${encodeURIComponent(projectId)}/jobs/${encodeURIComponent(jobId)}/generate`;
  const generationBody = { ...(body || {}), async_background: true };
  const generationRequest = request(endpoint, { method: "POST", body: generationBody });
  try {
    const generated = await withV3SoftTimeout(generationRequest, v3GenerationSoftTimeoutMs);
    if (v3JobHasTerminalOutcome(generated) || v3JobHasExpectedVisibleImages(generated, expectedCount)) {
      return generated;
    }
    setV3Progress("recovering", "后台已开始生成，页面正在等待图片结果。", "info", { forceNotice: true });
    return await recoverV3GeneratedJob(projectId, jobId, new Error("v3_background_generation_pending"), { expectedCount });
  } catch (error) {
    const detail = v3IsSoftTimeout(error)
      ? "后台还在生成，页面正在持续核对结果。"
      : "页面连接刚刚中断，正在核对后台是否已经完成出图。";
    setV3Progress("recovering", detail, "warning", { forceNotice: true });
    return await recoverV3GeneratedJob(projectId, jobId, error, { expectedCount });
  }
}

function v3JobOutputProjectionSignature(job) {
  if (!job || typeof job !== "object") return "";
  const outputIds = [
    ...(Array.isArray(job.asset_series) ? job.asset_series : []),
    ...(Array.isArray(job.candidates) ? job.candidates : []),
    ...(Array.isArray(job.outputs) ? job.outputs : []),
  ]
    .map((item) => String(item?.output_id || "").trim())
    .filter(Boolean)
    .sort();
  const finalDelivery = job.metadata?.final_delivery || {};
  const closure = job.metadata?.post_generation_review_closure || {};
  const deliveryStatus = String(finalDelivery.final_delivery_status || "");
  const reviewClosure = String(closure.state || "");
  const restoreState = String(job.metadata?.output_store_restore_state || "");
  if (!outputIds.length && !deliveryStatus && !reviewClosure && !restoreState) return "";
  return JSON.stringify({
    outputIds,
    deliveryStatus,
    deliveryCount: Number(finalDelivery.final_delivery_output_count || 0),
    partialDelivery: Boolean(finalDelivery.partial_delivery),
    reviewClosure,
    restoreState,
  });
}

function withV3SoftTimeout(promise, timeoutMs) {
  let timer = null;
  const timeoutPromise = new Promise((_, reject) => {
    timer = window.setTimeout(() => reject(new Error("v3_generation_soft_timeout")), timeoutMs);
  });
  promise.catch(() => {});
  return Promise.race([promise, timeoutPromise]).finally(() => {
    if (timer) window.clearTimeout(timer);
  });
}

function v3IsSoftTimeout(error) {
  return String(error?.message || error || "").includes("v3_generation_soft_timeout");
}

async function recoverV3GeneratedJob(
  projectId,
  jobId,
  originalError,
  { expectedCount = null, shouldContinue = null, sessionReceipt = null, followToTerminal = false } = {},
) {
  clearV3RecoverPolling();
  let lastError = originalError;
  let recoveryAttemptLimit = v3RecoveryMaxAttempts;
  let lastOutputProjectionSignature = "";
  let outputRetryAttempt = 0;
  let nextOutputRetryAt = 0;
  let latestObservedJob = v3State.currentJob?.job_id === jobId ? v3State.currentJob : null;
  for (let attempt = 1; followToTerminal || attempt <= recoveryAttemptLimit || latestObservedJob?.metadata?.image_billing?.status === "pending"; attempt += 1) {
    if (typeof shouldContinue === "function" && !shouldContinue()) {
      throw new Error("v3_project_recovery_replaced");
    }
    v3State.recoverPollAttempt = attempt;
    await v3Delay(v3RecoveryDelayMs(attempt));
    if (typeof shouldContinue === "function" && !shouldContinue()) {
      throw new Error("v3_project_recovery_replaced");
    }
    let outputProjectionChanged = false;
    let outputProjectionSignature = "";
    let statusReadFailed = true;
    try {
      const job = await readWithTimeout(request, `${v3ApiBase}/jobs/${encodeURIComponent(jobId)}`);
      statusReadFailed = false;
      latestObservedJob = job;
      if (typeof shouldContinue === "function" && !shouldContinue()) {
        throw new Error("v3_project_recovery_replaced");
      }
      if (followToTerminal && job?.job_id !== jobId) continue;
      if (globalThis.syncAlchemySettlement?.("V3", job, (path, options) => request(`${v3ApiBase}${path}`, options))) {
        await globalThis.waitForAlchemySettlement("V3", job);
        continue;
      }
      outputProjectionSignature = v3JobOutputProjectionSignature(job);
      outputProjectionChanged = Boolean(
        outputProjectionSignature
        && outputProjectionSignature !== lastOutputProjectionSignature
        && Date.now() >= nextOutputRetryAt
      );
      if (v3JobHasTerminalOutcome(job)) {
        v3State.currentJob = job;
        if (!followToTerminal) {
          v3SettleEcommerceTerminalReceipt(job);
          renderV3Job(job);
        }
        return job;
      }
      if (!followToTerminal && v3JobHasExpectedVisibleImages(job, expectedCount)) {
        return job;
      }
      if (!followToTerminal && v3JobHasRecoverablePartialDelivery(job, expectedCount)) {
        v3State.currentJob = job;
        v3SettleEcommerceTerminalReceipt(job);
        renderV3Job(job);
        setV3Progress("completed", "已保留已成功生成的图片；同组后续图片未完成，可先查看、下载或继续生成。", "warning", { forceNotice: true });
        return job;
      }
      if (job?.status === "blocked" || job?.status === "failed" || job?.status === "not_found") {
        const recovered = v3RecoveredJobFromProjectOutputs(jobId, job, { allowPartial: true });
        if (recovered) {
          v3State.currentJob = recovered;
          renderV3Job(recovered);
          setV3Progress(
            "completed",
            v3JobHasRecoverablePartialDelivery(recovered, expectedCount)
              ? "已保留已成功生成的图片；同组后续图片未完成，可先查看、下载或继续生成。"
              : "后台已保留可用图片，项目可以继续查看或重新生成。",
            v3JobHasRecoverablePartialDelivery(recovered, expectedCount) ? "warning" : "success",
            { forceNotice: true }
          );
          return recovered;
        }
        v3State.currentJob = job;
        renderV3Job(job);
        setV3Progress("failed", v3ProviderFailureUserMessage(job), "warning", { forceNotice: true });
        return job;
      }
      recoveryAttemptLimit = Math.max(
        recoveryAttemptLimit,
        v3RecoveryAttemptLimitForServerWatchdog(job, attempt),
      );
      v3State.currentJob = job || v3State.currentJob;
      renderV3Job(v3State.currentJob);
    } catch (error) {
      lastError = error;
    }
    if (typeof shouldContinue === "function" && !shouldContinue()) {
      throw new Error("v3_project_recovery_replaced");
    }
    try {
      if (!followToTerminal && outputProjectionChanged) {
        try {
          await loadV3ProjectOutputs({
            silent: true,
            force: true,
            projectId,
            shouldContinue,
            sessionReceipt,
            throwOnError: true,
            preserveOnError: true,
          });
          lastOutputProjectionSignature = outputProjectionSignature;
          outputRetryAttempt = 0;
          nextOutputRetryAt = 0;
        } catch (error) {
          lastError = error;
          outputRetryAttempt += 1;
          nextOutputRetryAt = Date.now() + Math.min(30000, 1000 * (2 ** Math.min(outputRetryAttempt, 5)));
          outputProjectionChanged = false;
        }
      }
      if (typeof shouldContinue === "function" && !shouldContinue()) {
        throw new Error("v3_project_recovery_replaced");
      }
      const recoveredFromOutputs = followToTerminal ? null : v3RecoveredJobFromProjectOutputs(jobId, v3State.currentJob);
      if (recoveredFromOutputs && v3JobHasExpectedVisibleImages(recoveredFromOutputs, expectedCount)) {
        v3State.currentJob = recoveredFromOutputs;
        return recoveredFromOutputs;
      }
      if (recoveredFromOutputs && v3JobHasRecoverablePartialDelivery(recoveredFromOutputs, expectedCount)) {
        v3State.currentJob = recoveredFromOutputs;
        return recoveredFromOutputs;
      }
    } catch (error) {
      lastError = error;
    }
    const waitProgress = v3RecoveryProgressPresentation(
      latestObservedJob || v3State.currentJob,
      attempt,
      { statusReadFailed },
    );
    const progressStageKey = v3State.progressStageKey === "reviewing" && waitProgress.stageKey === "recovering"
      ? "reviewing"
      : waitProgress.stageKey;
    setV3Progress(progressStageKey, waitProgress.detail, waitProgress.type, {
      forceNotice: attempt === 1 || attempt % 12 === 0,
    });
    if (attempt === 1 || attempt % 5 === 0) {
      renderV3ProjectDetail();
    }
  }
  try {
    await loadV3ProjectOutputs({
      silent: true,
      force: true,
      projectId,
      shouldContinue,
      sessionReceipt,
      throwOnError: true,
      preserveOnError: true,
    });
    if (typeof shouldContinue === "function" && !shouldContinue()) {
      throw new Error("v3_project_recovery_replaced");
    }
    const recoveredFromOutputs = v3RecoveredJobFromProjectOutputs(jobId, v3State.currentJob);
    if (recoveredFromOutputs && v3JobHasExpectedVisibleImages(recoveredFromOutputs, expectedCount)) return recoveredFromOutputs;
    if (recoveredFromOutputs && v3JobHasRecoverablePartialDelivery(recoveredFromOutputs, expectedCount)) return recoveredFromOutputs;
  } catch (error) {
    lastError = error;
  }
  throw lastError || originalError || new Error("V3 generation status could not be restored.");
}

function v3JobAwaitingFinalDelivery(job) {
  return job?.status === "finalizing" || Boolean(job?.metadata?.delivery_settling)
    || job?.metadata?.image_billing?.status === "pending";
}

function v3ImageBillingNotice(job) {
  const billing = job?.metadata?.image_billing;
  if (billing?.status === "checking" && !billing.unit_price) return "正在核对账户余额。";
  if (billing?.status === "pending") {
    if (billing.resume_required || billing.code === "insufficient_balance") {
      const en = globalThis.document?.documentElement?.lang === "en";
      if (billing.code === "insufficient_balance") return en
        ? "Your images are saved. Top up, then resume settlement for this task."
        : "图片已保留。请补足积分后，在原任务上继续结算。";
      return en ? "Your images are saved. Resume settlement for this task." : "图片已保留。请在原任务上继续结算。";
    }
    if (billing.code === "delivery_unavailable") return "图片已生成，但交付文件暂时不可用。项目已保留，请稍后查看原任务。";
    return "图片已生成，正在确认本次扣费。页面会继续核对原任务。";
  }
  if (billing?.status === "blocked") {
    return billing.code === "insufficient_balance"
      ? "积分不足，本次未开始生成，也未扣费。请前往账户补足积分后再试。"
      : "账户余额暂时无法核对，本次未扣费。请稍后再试。";
  }
  if (billing?.status === "charged" && /^\d+(?:\.\d{1,2})?$/.test(billing.amount)) {
    return `图片已交付，已扣 ${billing.amount} 积分。`;
  }
  return "";
}

function v3RecoveryDelayMs(attempt) {
  const poll = Math.max(1, Number.parseInt(String(attempt ?? ""), 10) || 1);
  if (poll === 1) return 1200;
  if (poll <= 25) return 2500;
  if (poll <= 61) return 5000;
  return 10000;
}

function v3RecoveryProgressPresentation(job, attempt, { statusReadFailed = false } = {}) {
  const status = String(job?.status || "").trim().toLowerCase();
  const pollCount = Math.max(0, Number.parseInt(String(attempt ?? ""), 10) || 0);
  const checked = pollCount ? `后台状态查询已尝试 ${pollCount} 次。` : "";
  const billing = job?.metadata?.image_billing;
  if (["pending", "blocked"].includes(billing?.status) || (billing?.status === "checking" && !billing.unit_price)) {
    return {
      stageKey: billing.status === "blocked" ? "failed" : billing.status === "pending" ? "billing" : "recovering",
      detail: v3ImageBillingNotice(job),
      type: billing.code || billing.status === "blocked" ? "warning" : "info",
    };
  }
  if (statusReadFailed || !status) {
    return {
      stageKey: "recovering",
      detail: `暂时无法读取最新任务状态。${checked}系统没有重复提交任务。`,
      type: "warning",
    };
  }
  if (v3JobProviderRetryActive(job)) {
    return {
      stageKey: "recovering",
      detail: `上游正在恢复同一任务。${checked}`,
      type: "warning",
    };
  }
  if (status === "generating" && job?.metadata?.canvas_recovery_active === true) {
    return { stageKey: "regenerating", detail: "上游返回的画布尺寸不符，正在按原要求重新生成这一张。", type: "info" };
  }
  if (status === "finalizing") {
    const phase = job?.metadata?.review_stage;
    if (phase === "replanning") {
      return { stageKey: phase, detail: "正在根据审核结果重新规划需要修正的图片。", type: "info" };
    }
    if (phase === "regenerating") {
      return { stageKey: phase, detail: "正在原任务内重新生成需要修正的图片。", type: "info" };
    }
    if (phase === "reviewing") {
      return { stageKey: phase, detail: "正在审核图片，核对主体、画面和你的要求。", type: "info" };
    }
  }
  if (status !== "generating" && v3JobAwaitingFinalDelivery(job)) {
    return {
      stageKey: "reviewing",
      detail: `图片已返回，正在完成质量复检和最终交付。${checked}`,
      type: "info",
    };
  }
  if (status === "queued") {
    return {
      stageKey: "recovering",
      detail: `任务已进入后台队列。${checked}`,
      type: "info",
    };
  }
  if (status === "planned") {
    return {
      stageKey: "recovering",
      detail: `任务已提交，后台正在准备生成。${checked}`,
      type: "info",
    };
  }
  if (status === "generating") {
    return {
      stageKey: "recovering",
      detail: `后台正在生成图片。${checked}`,
      type: "info",
    };
  }
  return {
    stageKey: "recovering",
    detail: `后台任务仍在处理，页面会继续核对结果。${checked}`,
    type: pollCount >= 60 ? "warning" : "info",
  };
}

function v3RecoveryAttemptLimitForServerWatchdog(job, completedAttempt) {
  const watchdog = job?.metadata?.background_generation_watchdog;
  const timeoutSeconds = Number(watchdog?.timeout_seconds);
  const startedAt = Date.parse(String(watchdog?.started_at || ""));
  if (!Number.isFinite(timeoutSeconds) || timeoutSeconds <= 0 || !Number.isFinite(startedAt)) return 0;
  const remainingMs = Math.max(0, (startedAt + (timeoutSeconds * 1000)) - Date.now());
  const completionBufferAttempts = 4;
  let attemptLimit = completedAttempt;
  let budgetMs = 0;
  while (budgetMs < remainingMs && attemptLimit - completedAttempt < 100000) {
    attemptLimit += 1;
    budgetMs += v3RecoveryDelayMs(attemptLimit);
  }
  return attemptLimit + completionBufferAttempts;
}

function v3JobProviderRetrySummary(job) {
  const summary = job?.metadata?.provider_failure_retry;
  return summary && typeof summary === "object" ? summary : {};
}

function v3JobProviderRetryActive(job) {
  const summary = v3JobProviderRetrySummary(job);
  const finalStatus = String(summary.final_status || "");
  return Boolean(summary && Number(summary.executed_count || 0) > 0 && !["succeeded", "failed"].includes(finalStatus));
}

function v3SpecializedProviderFailure(job) {
  const roles = job?.metadata?.specialized_execution_summary?.roles;
  if (!Array.isArray(roles)) return {};
  const failure = roles.find((role) => role?.provider_failure?.failure_code)?.provider_failure;
  return failure && typeof failure === "object" ? failure : {};
}

function v3EcommerceFailureMessage(job) {
  const scenarioId = String(job?.scenario?.scenario_id || "").trim().toLowerCase();
  const metadata = job?.metadata && typeof job.metadata === "object" ? job.metadata : {};
  const templateId = String(metadata.template_id || metadata.template_manifest_id || "").trim().toLowerCase();
  const status = String(job?.status || "").trim().toLowerCase();
  const operation = metadata.current_operation;
  const needsProductInput = operation && typeof operation === "object" && String(operation.state || "").trim().toLowerCase() === "needs_input";
  const continuationReferenceUnavailable = operation && typeof operation === "object" && String(operation.state || "").trim().toLowerCase() === "continuation_reference_unavailable";
  if (!["blocked", "failed"].includes(status)) return "";
  if (scenarioId !== "ecommerce" && templateId !== "ecommerce_template" && !needsProductInput && !continuationReferenceUnavailable) return "";
  if (continuationReferenceUnavailable) {
    return "已选延续方向需要重新确认：某张已选生成图不能作为这次续作方向。请回到项目参考区重新选择可用成片；原始商品图不会被要求重新上传。";
  }
  if (operation && typeof operation === "object" && String(operation.state || "").trim().toLowerCase() === "needs_input") {
    return "商品原图需要重新确认：当前项目里的商品参考图缺少可验证的文件、角色或授权记录，尚未发送生图请求。请检查原始参考图，删除失效或重复的商品图，重新上传正确商品图后再生成。";
  }
  const providerFailure = job?.metadata?.provider_failure_retry;
  const providerFailureCode = String(
    providerFailure?.final_failure_code
      || providerFailure?.failure_code
      || providerFailure?.attempts?.find((item) => item?.failure_code)?.failure_code
      || "",
  ).trim().toLowerCase();
  const providerFailureClass = String(
    providerFailure?.final_classification
      || providerFailure?.classification
      || "",
  ).trim().toLowerCase();
  if (
    providerFailureCode === "ecommerce_product_truth_pool_mismatch"
    || (
      providerFailureClass === "non_retryable_input_contract_failure"
      && Number(providerFailure?.fresh_upstream_requests || 0) === 0
    )
  ) {
    return "\u5546\u54c1\u53c2\u8003\u56fe\u4e0e\u5f53\u524d\u5546\u54c1\u4e8b\u5b9e\u7ed1\u5b9a\u4e0d\u4e00\u81f4\uff0c\u5c1a\u672a\u53d1\u9001\u751f\u56fe\u8bf7\u6c42\u3002\u8bf7\u91cd\u65b0\u9009\u62e9\u4e0e\u5f53\u524d\u9879\u76ee\u5339\u914d\u7684\u5546\u54c1\u53c2\u8003\u56fe\u540e\u518d\u751f\u6210\u3002";
  }
  const provenance = job?.metadata?.ecommerce_runtime_provenance;
  const events = Array.isArray(provenance?.events) ? provenance.events : [];
  const codes = events.flatMap((event) => Array.isArray(event?.failure_reason_codes) ? event.failure_reason_codes : []);
  const warnings = Array.isArray(job?.warnings) ? job.warnings : [];
  const detail = `${codes.join(" ")} ${warnings.join(" ")}`.toLowerCase();
  if (detail.includes("requested_image_count_not_supported_by_declared_contract")) {
    return "\u5f53\u524d\u5e73\u53f0\u6216\u751f\u56fe\u80fd\u529b\u4e0d\u652f\u6301\u4f60\u8bf7\u6c42\u7684\u51fa\u56fe\u6570\u91cf\uff0c\u5df2\u4fdd\u7559\u9879\u76ee\uff1b\u8bf7\u8c03\u6574\u6570\u91cf\u540e\u91cd\u8bd5\u3002";
  }
  if (detail.includes("remote_creative_brain_output_count_mismatch") || detail.includes("template_deliverable_plan_output_count_mismatch")) {
    return "\u4e2d\u592e\u5927\u8111\u8fd4\u56de\u7684\u56fe\u50cf\u610f\u56fe\u6570\u91cf\u4e0e\u8bf7\u6c42\u4e0d\u4e00\u81f4\uff0c\u672c\u6b21\u5df2\u4e25\u683c\u963b\u65ad\uff0c\u4e0d\u4f1a\u8865\u51fa\u672c\u5730\u5957\u56fe\u3002";
  }
  if (detail.includes("remote_creative_brain_image_set_plan_invalid") || detail.includes("remote_creative_brain_image_set_missing")) {
    return "\u4e2d\u592e\u5927\u8111\u6ca1\u6709\u8fd4\u56de\u5b8c\u6574\u7684\u7535\u5546\u56fe\u50cf\u610f\u56fe\u96c6\u5408\uff0c\u672c\u6b21\u5df2\u4e25\u683c\u963b\u65ad\uff0c\u4e0d\u4f1a\u7528\u672c\u5730\u89c4\u5219\u964d\u7ea7\u51fa\u56fe\u3002";
  }
  if (detail.includes("remote_creative_brain_required")) {
    return "\u7535\u5546\u521b\u610f\u4e2d\u67a2\u6682\u4e0d\u53ef\u7528\uff0c\u672c\u6b21\u5df2\u4e25\u683c\u963b\u65ad\uff1b\u7cfb\u7edf\u4e0d\u4f1a\u56de\u9000\u5230\u56fa\u5b9a\u5957\u56fe\u3002";
  }
  return "\u7535\u5546\u56fe\u50cf\u96c6\u672a\u8fbe\u5230\u53ef\u4ea4\u4ed8\u7684\u8fdc\u7a0b\u521b\u610f\u8ba1\u5212\u5408\u540c\uff0c\u5df2\u4fdd\u7559\u9879\u76ee\u548c\u5931\u8d25\u539f\u56e0\u3002";
}

function v3RemoteCreativeBrainFailureMessage(job) {
  const outcome = job?.metadata?.remote_creative_brain_outcome;
  if (!outcome || String(outcome.state || "").toLowerCase() !== "blocked") return "";
  const outcomeClass = String(outcome.outcome_class || "").toLowerCase();
  const reason = String(outcome.reason_code || "").toLowerCase();
  if (outcomeClass === "remote_provider_error") {
    return "中央大脑暂时没有返回可用的创意方向，本次已安全阻断；未调用图片生成，也没有回退到本地规则。";
  }
  if (reason.includes("output_count_mismatch")) {
    return "中央大脑返回的图像方向数量与请求不一致，本次已安全阻断；没有补出本地方案。";
  }
  if (reason.includes("image_set_plan")) {
    return "中央大脑没有返回完整的图像方向，本次已安全阻断；没有调用图片生成。";
  }
  return "中央大脑的创意合同暂时不可用，本次已安全阻断；项目已保留且没有生成图片。";
}

function v3ProviderFailureUserMessage(job) {
  if (job?.metadata?.image_billing?.status === "blocked") return v3ImageBillingNotice(job);
  const ecommerceFailure = v3EcommerceFailureMessage(job);
  if (ecommerceFailure) return ecommerceFailure;
  const remoteBrainFailure = v3RemoteCreativeBrainFailureMessage(job);
  if (remoteBrainFailure) return remoteBrainFailure;
  const providerExecution = job?.metadata?.provider_execution;
  const operations = Array.isArray(providerExecution?.operations) ? providerExecution.operations : [];
  const specializedFailure = v3SpecializedProviderFailure(job);
  const failureCode = String(
    operations.find((operation) => !operation?.automatic_delivery_available)?.safe_reason_code
    || specializedFailure.failure_code
    || ""
  );
  if (failureCode === "reference_input_unsupported") {
    return "提供的参考图片无法被当前生图链路读取。本次没有生成图片，也没有用文字替代参考图；请更换有效的原图后再试。";
  }
  if (failureCode === "reference_input_capability_mismatch") {
    return "当前生图线路不支持这次必须保留的参考图。本次已安全阻断，不会降级成纯文字生图。";
  }
  if (failureCode === "reference_input_rejected") {
    return "上游拒绝了这次提交的参考图。本次没有生成图片，也没有自动换图或改写需求。";
  }
  if (failureCode === "image_edit_invalid_request_unattributed" || failureCode === "image_generation_invalid_request_unattributed") {
    return "上游在返回图片前拒绝了本次请求，但原因尚无法可靠归因。本次没有生成图片，系统没有把它误判为画面质量问题或自动改写需求。";
  }
  if (failureCode === "provider_policy_blocked") {
    return "上游在返回图片前阻断了本次请求。本次没有生成图片，系统不会通过换年龄、换场景或改写参考图来规避该阻断。";
  }
  const summary = v3JobProviderRetrySummary(job);
  const executed = Number(summary.executed_count || 0);
  const warnings = Array.isArray(job?.warnings) ? job.warnings.join(" ") : "";
  const text = `${warnings} ${JSON.stringify(summary || {})}`.toLowerCase();
  if (executed > 0 && /timeout|timed out|gateway|502|503|504|could not be downloaded|bad_response/.test(text)) {
    return "上游生图暂时超时，V3 已自动换线重试但这次仍未成功。项目已保留，可以稍后重新生成。";
  }
  if (/timeout|timed out|gateway|502|503|504|could not be downloaded|bad_response/.test(text)) {
    return "上游生图暂时超时，本次没有生成图片。项目已保留，可以稍后重新生成。";
  }
  if (/api key|not configured|insufficient|policy|safety|invalid/.test(text)) {
    return "生成配置或策略暂时不满足要求，本次没有生成图片。项目已保留。";
  }
  return "本次没有生成图片，项目已保留，可以稍后重新生成。";
}

function v3Delay(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function generateV3Job() {
  if (!v3State.currentProject?.project_id) {
    updateV3Notice("请先打开一个 V3 项目。", "warning");
    return;
  }
  await createV3Job();
}

async function selectV3Job() {
  if (!v3State.currentJob?.job_id) {
    updateV3Notice("还没有可选择的 V3 任务。", "warning");
    return;
  }
  if (!v3State.currentProject?.project_id) {
    updateV3Notice("请先打开这个任务所属的 V3 项目。", "warning");
    return;
  }
  try {
    setV3Busy(true, "选择中...");
    const projectId = encodeURIComponent(v3State.currentProject.project_id);
    const selected = await request(`${v3ApiBase}/projects/${projectId}/jobs/${encodeURIComponent(v3State.currentJob.job_id)}/select`, {
      method: "POST",
      body: { apply_memory_update: false, metadata: { frontend_surface: "commercial_v3_project_mode" } },
    });
    if (selected?.metadata?.selection_held) {
      if (selected.job_status) v3State.currentJob = selected.job_status;
      if (selected.project) v3State.currentProject = selected.project;
      syncV3ProjectOutputsFromPayload(selected);
      renderV3Job(v3State.currentJob);
      renderV3ProjectDetail();
      updateV3Notice(selected.warnings?.[0] || "这张图暂时还不能安全作为后续参考。", "warning");
      return;
    }
    v3State.selectedResult = selected;
    v3State.activeProjectStep = "compose";
    if (selected.project) v3State.currentProject = selected.project;
    if (selected.job_status) v3State.currentJob = selected.job_status;
    syncV3ProjectOutputsFromPayload(selected);
    renderV3Job(v3State.currentJob);
    saveV3ProjectSnapshot(v3State.currentProject);
    await loadV3ProjectTimeline(v3State.currentProject.project_id, { silent: true });
    await loadV3ProjectOutputs({ silent: true, force: true });
    renderV3ProjectDetail();
    if (els.v3ProjectSubpage && !els.v3ProjectSubpage.hidden) {
      openV3ProjectSubpage("compose");
    }
    updateV3Notice("已选中结果，后续生成会参考这次确认的风格。", "success");
  } catch (error) {
    updateV3Notice(`V3 选择失败：${friendlyError(error)}`, "error");
  } finally {
    setV3Busy(false);
  }
}

function resetV3Workspace() {
  const currentScenario = v3State.selectedScenario || "general_creative";
  v3State.currentJob = null;
  v3State.selectedResult = null;
  v3State.activeProjectStep = "compose";
  clearV3PendingUploads();
  if (els.v3PromptInput) els.v3PromptInput.value = "";
  if (els.v3BrandNameInput) els.v3BrandNameInput.value = "";
  if (els.v3BrandToneInput) els.v3BrandToneInput.value = "";
  if (els.v3EcommercePlatformInput) els.v3EcommercePlatformInput.value = "generic";
  if (els.v3EcommerceCategoryInput) els.v3EcommerceCategoryInput.value = "";
  if (els.v3EcommerceMarketInput) els.v3EcommerceMarketInput.value = "";
  if (els.v3EcommerceSpecsInput) els.v3EcommerceSpecsInput.value = "";
  if (els.v3EcommerceSellingPointsInput) els.v3EcommerceSellingPointsInput.value = "";
  if (els.v3EcommerceAudienceInput) els.v3EcommerceAudienceInput.value = "";
  if (els.v3EcommerceCopyLocaleInput) els.v3EcommerceCopyLocaleInput.value = "";
  if (els.v3EcommerceApprovedCopyInput) els.v3EcommerceApprovedCopyInput.value = "";
  if (els.v3EcommerceKeywordsInput) els.v3EcommerceKeywordsInput.value = "";
  if (els.v3EcommerceCompetitorInput) els.v3EcommerceCompetitorInput.value = "";
  if (els.v3EcommerceClaimsInput) els.v3EcommerceClaimsInput.value = "";
  setV3VariationMode("auto");
  setV3Scenario(currentScenario);
  setV3Preset(v3State.presetByScenario[currentScenario] || v3DefaultPresetForScenario(currentScenario));
  renderV3Assets();
  renderV3Job(null);
  updateV3Notice("当前工作台已清空。", "success");
}

function setV3Busy(isBusy, label = "") {
  v3State.loading = Boolean(isBusy);
  const copy = v3ScenarioWorkspaceCopy(v3State.selectedScenario || "general_creative");
  if (els.v3CreateJobBtn) {
    els.v3CreateJobBtn.textContent = isBusy
      ? (label || copy.busyLabel)
      : (v3IsActiveEcommerceTerminalReceipt() ? "再次尝试" : copy.createLabel);
  }
  renderV3ScenarioState();
}

function ensureV3PageLoadingOverlay() {
  let overlay = document.querySelector("#v3PageLoadingOverlay");
  if (overlay) return overlay;
  overlay = document.createElement("div");
  overlay.id = "v3PageLoadingOverlay";
  overlay.className = "v3-page-loading-overlay";
  overlay.hidden = true;
  overlay.innerHTML = `
    <strong id="v3PageLoadingTitle">正在进入项目</strong>
    <small id="v3PageLoadingDetail">正在读取项目图片、记录和上下文。</small>
  `;
  document.body.appendChild(overlay);
  return overlay;
}

function setV3PageLoading(visible, title = "", detail = "") {
  const overlay = ensureV3PageLoadingOverlay();
  overlay.hidden = !visible;
  document.body.classList.toggle("v3-page-loading-active", Boolean(visible));
  if (!visible) releaseV3ScrollLockIfNoModal();
  const titleNode = overlay.querySelector("#v3PageLoadingTitle");
  const detailNode = overlay.querySelector("#v3PageLoadingDetail");
  if (titleNode) titleNode.textContent = title || "正在进入项目";
  if (detailNode) detailNode.textContent = detail || "正在读取项目图片、记录和上下文。";
}

function ensureAppPageLoadingOverlay() {
  let overlay = document.querySelector("#appPageLoadingOverlay");
  if (overlay) return overlay;
  overlay = document.createElement("div");
  overlay.id = "appPageLoadingOverlay";
  overlay.className = "v3-page-loading-overlay app-page-loading-overlay";
  overlay.hidden = true;
  overlay.innerHTML = `
    <strong id="appPageLoadingTitle">正在加载</strong>
    <small id="appPageLoadingDetail">正在读取页面数据。</small>
  `;
  document.body.appendChild(overlay);
  return overlay;
}

function setAppPageLoading(visible, title = "", detail = "") {
  const overlay = ensureAppPageLoadingOverlay();
  overlay.hidden = !visible;
  document.body.classList.toggle("v3-page-loading-active", Boolean(visible));
  if (!visible) releaseV3ScrollLockIfNoModal();
  const titleNode = overlay.querySelector("#appPageLoadingTitle");
  const detailNode = overlay.querySelector("#appPageLoadingDetail");
  if (titleNode) titleNode.textContent = title || "正在加载";
  if (detailNode) detailNode.textContent = detail || "正在读取页面数据。";
}

function waitForV3Paint() {
  return new Promise((resolve) => {
    window.requestAnimationFrame(() => window.requestAnimationFrame(resolve));
  });
}

function v3ImageLoaded(image) {
  return Boolean(image?.complete && image.naturalWidth > 0);
}

const v3ProgressStages = [
  { key: "queued", percent: 12, label: "准备项目" },
  { key: "uploading", percent: 22, label: "上传参考" },
  { key: "planning", percent: 38, label: "理解需求" },
  { key: "generating", percent: 68, label: "生成图片" },
  { key: "recovering", percent: 82, label: "核对结果" },
  { key: "reviewing", percent: 88, label: "图片审核" },
  { key: "replanning", percent: 90, label: "重新规划" },
  { key: "regenerating", percent: 93, label: "重新生成" },
  { key: "rechecking", percent: 95, label: "再次审核" },
  { key: "billing", percent: 96, label: "确认扣费" },
  { key: "completed", percent: 100, label: "完成" },
  { key: "review_blocked", percent: 100, label: "未交付" },
  { key: "failed", percent: 100, label: "需要处理" },
];

const v3ProgressByKey = Object.fromEntries(v3ProgressStages.map((stage) => [stage.key, stage]));
const v3GenerationSoftTimeoutMs = 180000;
// Preserve the former ten-minute foreground observation window with adaptive polling.
const v3RecoveryMaxAttempts = 96;

function startV3Progress(stageKey = "queued", detail = "") {
  clearV3ProgressTimer();
  v3State.progressStartedAt = Date.now();
  v3State.progressNoticeKey = "";
  v3State.longRunNoticeKey = "";
  els.v3CapabilityList?.replaceChildren();
  setV3Progress(stageKey, detail, "info", { forceNotice: true });
  v3State.progressTimer = window.setInterval(() => {
    maybeUpdateV3LongRunningProgress();
    renderV3ProjectWorkflow();
  }, 1000);
}

function clearV3ProgressTimer() {
  if (!v3State.progressTimer) return;
  window.clearInterval(v3State.progressTimer);
  v3State.progressTimer = null;
}

function clearV3Progress() {
  clearV3ProgressTimer();
  clearV3RecoverPolling();
  v3State.progressStartedAt = null;
  v3State.progressStageKey = "queued";
  v3State.progressDetail = "";
  v3State.progressType = "info";
  v3State.progressNoticeKey = "";
  v3State.longRunNoticeKey = "";
  if (els.v3ProgressPanel) els.v3ProgressPanel.hidden = !v3State.currentJob;
  renderV3ProjectWorkflow();
}

function clearV3RecoverPolling() {
  if (v3State.recoverPollTimer) {
    window.clearTimeout(v3State.recoverPollTimer);
    v3State.recoverPollTimer = null;
  }
  v3State.recoverPollAttempt = 0;
}

function setV3Progress(stageKey = "planning", detail = "", type = "info", { forceNotice = false } = {}) {
  const rechecking = stageKey === "reviewing" && ["regenerating", "rechecking"].includes(v3State.progressStageKey);
  const normalized = rechecking ? "rechecking" : v3ProgressByKey[stageKey] ? stageKey : "planning";
  const stage = v3ProgressByKey[normalized];
  v3State.progressStageKey = normalized;
  v3State.progressDetail = detail || stage.label;
  v3State.progressType = type;
  if (els.v3ProgressPanel) els.v3ProgressPanel.hidden = false;
  if (v3State.loading && stage.percent < 100) renderV3OutcomeItems();
  if (normalized === "billing" && v3State.loading && els.v3CreateJobBtn) {
    els.v3CreateJobBtn.textContent = "确认扣费中…";
  }
  renderV3ProjectWorkflow();
  const noticeKey = `${normalized}:${v3State.progressDetail}:${type}`;
  if (forceNotice || noticeKey !== v3State.progressNoticeKey) {
    v3State.progressNoticeKey = noticeKey;
    updateV3Notice(`${stage.label} · ${v3State.progressDetail}`, type);
  }
}

function maybeUpdateV3LongRunningProgress() {
  if (!v3State.loading || !v3State.progressStartedAt) return;
  const elapsedSeconds = Math.max(0, Math.round((Date.now() - v3State.progressStartedAt) / 1000));
  let key = "";
  let detail = "";
  if (v3State.progressStageKey === "generating") {
    if (elapsedSeconds >= 300) {
      key = "generating-300";
      detail = "上游仍在处理，V3 会继续等后台结果，不会覆盖项目记录。";
    } else if (elapsedSeconds >= 180) {
      key = "generating-180";
      detail = "这次出图比较慢，可能是上游排队或图生图处理时间较长。";
    } else if (elapsedSeconds >= 90) {
      key = "generating-90";
      detail = "页面已切换为后台核对模式，完成后会自动补回图片。";
    } else if (elapsedSeconds >= 45) {
      key = "generating-45";
      detail = "生图引擎还在工作，复杂图片可能需要多等一会儿。";
    }
  } else if (v3State.progressStageKey === "recovering" && elapsedSeconds >= 180) {
    key = "recovering-180";
    detail = "仍在核对后台结果，可以稍后刷新项目，生成成功的图片会保留在项目里。";
  }
  if (!key || key === v3State.longRunNoticeKey) return;
  v3State.longRunNoticeKey = key;
  setV3Progress(v3State.progressStageKey, detail, v3State.progressStageKey === "recovering" ? "warning" : "info", { forceNotice: true });
}

function renderV3Job(job) {
  globalThis.AlchemyReceipts?.renderOriginals?.();
  v3SettleEcommerceTerminalReceipt(job);
  const ambiguousProviderRequestHold = v3SettleEcommerceAmbiguousProviderRequestHold();
  if (ambiguousProviderRequestHold) job = null;
  const deliveryRouteUnavailable = v3SettleEcommerceDeliveryRouteUnavailable();
  if (deliveryRouteUnavailable) job = null;
  const reviewWithheldFinalization = v3EcommerceReviewWithheldFinalizationOperation();
  if (reviewWithheldFinalization) {
    clearV3ProgressTimer();
    clearV3RecoverPolling();
    v3State.loading = false;
    v3State.progressStartedAt = null;
    v3State.progressDetail = "";
  }
  if (els.v3JobStatus) {
    let label = "";
    if (job?.metadata?.image_billing?.status === "pending") label = "确认扣费";
    else if (reviewWithheldFinalization) label = "人工复核";
    else if (deliveryRouteUnavailable) label = "交付选项";
    else if (ambiguousProviderRequestHold) label = "确认条件";
    else if (job?.status === "finalizing") {
      const phase = job?.metadata?.review_stage;
      label = ["reviewing", "replanning", "regenerating"].includes(phase)
        ? v3ProgressByKey[phase].label : "交付收尾中";
    }
    else if (job?.status === "generating" || v3IsTerminalJob(job)) label = v3StatusLabel(job.status);
    els.v3JobStatus.textContent = label;
    els.v3JobStatus.hidden = !label;
  }
  if (els.v3JobId) els.v3JobId.textContent = reviewWithheldFinalization || deliveryRouteUnavailable || ambiguousProviderRequestHold || v3IsActiveEcommerceTerminalReceipt(job) ? "-" : (job?.job_id ? shortOutputId(job.job_id) : "-");
  renderV3ResultBoard(job);
  renderV3PhotographyRoleBoard(job);
  renderV3ProjectOutputBoard();
  renderV3ProjectSnapshot();
  renderV3ProjectWorkflow();
  renderV3StepCards();
  renderV3ProjectNextActions();
  const scenarioId = job?.scenario?.scenario_id || v3State.selectedScenario || "general_creative";
  if (job?.ecommerce || scenarioId === "ecommerce") {
    renderV3EcommerceSummary(job?.ecommerce || null, job?.metadata, job);
  } else if (scenarioId === "photography") {
    renderV3GeneralSummary(null);
  } else {
    renderV3GeneralSummary(job?.general_creative || null);
  }
  renderV3ScenarioState();
  // Scenario-state layout can hide project actions while switching surfaces.
  // Reapply the terminal project operation as the final desktop projection.
  renderV3ProjectNextActions();
}

function renderV3GeneralSummary(summary) {
  const brainSummary = v3BrainUserSummary(v3State.currentJob?.metadata?.workflow_artifacts || {});
  const brainProgress = uniqueNonEmpty(brainSummary.progress_messages || []);
  const brainDone = uniqueNonEmpty(brainSummary.done || []);
  const entries = brainProgress.length ? brainProgress : ["已理解这张图的使用场景"];
  if (!summary) {
    entries.push(...(brainDone.length ? brainDone : ["会整理画面风格和氛围", "会参考你上传的图片", "会检查生成结果是否符合需求"]));
  } else {
    entries.push(...brainDone);
    if (summary.reference_understanding?.length || summary.reference_bindings?.length) entries.push("已参考你上传的图片");
    if (summary.visual_grammar?.length) entries.push("已整理画面风格和构图方向");
    if (summary.information_integrity?.length) entries.push("已保护需要保留的文字或主体");
    if (summary.history_continuation?.length) entries.push("已参考历史里的风格方向");
    if (summary.review_hints?.length || summary.closure_checks?.length) entries.push("已检查生成结果是否贴近需求");
  }
  renderV3OutcomeItems(entries);
  renderV3ClosureChecks([]);
  renderV3Warnings(summary?.warnings || []);
  renderV3EcommercePlanList(null);
  renderV3EcommerceExportList(null);
}

function v3EcommerceCategoryLabel(categoryId) {
  const labels = {
    apparel: "服饰 / 鞋包",
    beauty: "美妆 / 护肤",
    electronics: "数码 / 3C",
    home_kitchen: "家居 / 厨房",
    food_beverage: "食品 / 饮品",
  };
  const category = String(categoryId || "").trim();
  if (!category || category === "generic_product") return "";
  return labels[category] || category;
}

function renderV3EcommerceSummary(summary, metadata = null, job = null) {
  if (v3EcommerceReviewWithheldFinalizationOperation()) {
    renderV3OutcomeItems([]);
    renderV3ClosureChecks([]);
    renderV3Warnings([]);
    renderV3EcommercePlanList(null);
    renderV3EcommerceExportList(null);
    return;
  }
  const categoryId = summary?.creative_context?.metadata?.category_id || summary?.product_truth?.product_category;
  const categoryLabel = v3EcommerceCategoryLabel(categoryId);
  const targetAudience = Array.isArray(summary?.target_audience) ? summary.target_audience.filter(Boolean).slice(0, 2) : [];
  const copyLocale = String(metadata?.ecommerce_copy_locale || "").trim();
  const approvedCopy = String(summary?.creative_context?.approved_literal_copy || metadata?.ecommerce_approved_literal_copy || "").trim();
  const copyPlanningLabel = copyLocale || approvedCopy ? v3EcommerceCopyLocaleLabel(copyLocale || summary?.creative_context?.copy_locale || summary?.export_package?.metadata?.copy_locale) : "";
  const outputIntents = Array.isArray(summary?.remote_brain_output_intents) ? summary.remote_brain_output_intents : [];
  const failureMessage = v3IsActiveEcommerceTerminalReceipt(job)
    ? v3EcommerceTerminalReceiptMessage(job)
    : v3EcommerceFailureMessage(job);
  // This server-owned flag remains a compatibility signal; it never turns a
  // browser result into a production claim.
  const productionGatePassed = summary?.metadata?.production_ready === true;
  const entries = [
    ...(failureMessage ? [failureMessage, "项目已保存，不会用固定图组或本地图片代替这次结果。"] : []),
    "已整理商品事实、参考图和不可违背的约束",
    ...(summary?.platform ? [`已附上 ${summary.platform}${summary.market ? ` / ${summary.market}` : ""} 的发布要求，发布前仍建议核验最新规则`] : []),
    ...(categoryLabel ? [`已补充 ${categoryLabel} 类目的商品事实`] : []),
    ...(outputIntents.length ? [`本次已整理 ${outputIntents.length} 个完整画面方向`] : ["会根据本次商品和目标整理完整画面方向"]),
    ...(copyPlanningLabel && approvedCopy ? [`已记录需要按 ${copyPlanningLabel} 使用的原文文案`] : []),
    ...(targetAudience.length ? [`已优先考虑：${targetAudience.join(" / ")}`] : []),
    "每张图片都由本次商品、需求和补充信息共同决定",
  ];
  const sellingPoints = Array.isArray(summary?.selling_points) ? summary.selling_points.filter(Boolean).slice(0, 2) : [];
  if (sellingPoints.length) entries.push(`重点卖点：${sellingPoints.join(" / ")}`);
  const trustDrivers = Array.isArray(summary?.trust_drivers) ? summary.trust_drivers.filter(Boolean).slice(0, 2) : [];
  if (trustDrivers.length) entries.push(`已考虑信任背书：${trustDrivers.join(" / ")}`);
  if (productionGatePassed) entries.push("当前项目结果已记录为可交付状态。");
  renderV3OutcomeItems(entries);
  renderV3ClosureChecks([]);
  renderV3Warnings([...(summary?.warnings || []), ...(job?.warnings || [])]);
  renderV3EcommercePlanList(summary);
  renderV3EcommerceExportList(summary);
}

function renderV3OutcomeItems(entries) {
  if (!els.v3CapabilityList) return;
  const awaitingReview = v3EcommerceReviewWithheldFinalizationOperation();
  if (els.v3ProgressPanel) {
    els.v3ProgressPanel.hidden = !awaitingReview && !v3State.currentJob && !v3State.progressDetail;
    els.v3ProgressPanel.classList.toggle("is-settled", !v3State.loading && v3JobDeliverySettled(v3State.currentJob));
  }
  if (awaitingReview) {
    if (els.v3SummaryTitle) els.v3SummaryTitle.textContent = "等待人工确认";
    if (els.v3SummaryPill) els.v3SummaryPill.textContent = "人工复核";
    if (els.v3ProgressFill) els.v3ProgressFill.style.width = "100%";
    if (els.v3SummaryIntro) els.v3SummaryIntro.textContent = "图片已保留在项目复核记录中。";
    if (els.v3SummaryFootnote) els.v3SummaryFootnote.textContent = "未进入正式交付，也不会自动重试或继续生成。";
    if (els.v3SummaryFootnote) els.v3SummaryFootnote.hidden = false;
    els.v3CapabilityList.innerHTML = "";
    const step = document.createElement("span");
    step.className = "run-progress-step done";
    step.textContent = "请查看复核记录后再决定下一步";
    els.v3CapabilityList.appendChild(step);
    return;
  }
  if (entries) {
    const steps = uniqueNonEmpty(entries).slice(0, 4).map((item) => {
      const step = document.createElement("span");
      step.textContent = item;
      return step;
    });
    els.v3CapabilityList.replaceChildren(...steps);
  }
  const steps = Array.from(els.v3CapabilityList.children);
  const progressStage = v3State.loading ? v3ProgressByKey[v3State.progressStageKey] : null;
  const job = progressStage?.percent < 100 ? null : v3State.currentJob;
  const jobStatus = job?.status || "";
  const deliveryWithheld = v3JobDeliveryWithheld(job);
  const percentMap = {
    planned: 42,
    generated: 100,
    selected: 100,
    blocked: 100,
    failed: 100,
    not_found: 100,
  };
  const percent = progressStage?.percent || percentMap[jobStatus] || (v3State.loading ? 66 : 12);
  const activeIndex = Math.max(0, Math.min(steps.length - 1, Math.ceil((percent / 100) * steps.length) - 1));
  const failed = deliveryWithheld || jobStatus === "failed" || jobStatus === "blocked" || jobStatus === "not_found";
  const elapsed = v3ProgressElapsedLabel();
  if (els.v3SummaryTitle) {
    els.v3SummaryTitle.textContent = deliveryWithheld
      ? "图片已生成，但暂未交付"
      : failed
        ? "生成已停止"
        : percent >= 100
          ? "生成完成"
          : progressStage?.label || "生成进度";
  }
  if (els.v3SummaryPill) {
    els.v3SummaryPill.textContent = deliveryWithheld
      ? "需处理"
      : failed
        ? "需处理"
        : percent >= 100
          ? "已完成"
          : elapsed
            ? `累计用时 ${elapsed}`
            : v3State.loading
              ? "进行中"
              : "待开始";
  }
  if (els.v3ProgressFill) els.v3ProgressFill.style.width = `${percent}%`;
  if (els.v3SummaryIntro) {
    els.v3SummaryIntro.textContent =
      (deliveryWithheld && v3JobFinalDeliveryNotice(job)) ||
      (v3State.loading && v3State.progressDetail) ||
      (v3JobDeliverySettled(job) && (v3ImageBillingNotice(job) || "可查看本次结果。")) ||
      steps[activeIndex]?.textContent ||
      (v3State.currentJob ? "V3 正在把项目需求整理成可执行的画面方向。" : "写一句需求后，V3 会把它整理成清晰的画面方向。");
  }
  if (els.v3SummaryFootnote) {
    els.v3SummaryFootnote.textContent = deliveryWithheld
      ? v3JobFinalDeliveryNotice(v3State.currentJob)
      : failed
      ? "本次没有交付图片，项目记录已保留；不会自动重复提交。"
      : percent >= 100
        ? "图片已准备好，下一步可以挑选满意方向。"
        : "如果网络短暂断开，页面会继续核对后台结果。";
    els.v3SummaryFootnote.hidden = !deliveryWithheld && !failed && percent < 100;
  }
  steps.forEach((step, index) => {
    step.className = `run-progress-step ${
      failed && index === activeIndex ? "failed" : index < activeIndex || percent >= 100 ? "done" : index === activeIndex ? "active" : ""
    }`.trim();
  });
}

function v3ProgressElapsedLabel() {
  if (!v3State.progressStartedAt) return "";
  const seconds = Math.max(0, Math.round((Date.now() - v3State.progressStartedAt) / 1000));
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function renderV3EcommercePlanList(summary) {
  if (!els.v3EcommercePlanList) return;
  const intents = Array.isArray(summary?.remote_brain_output_intents) ? summary.remote_brain_output_intents : [];
  els.v3EcommercePlanList.innerHTML = "";
  if (!intents.length) {
    els.v3EcommercePlanList.hidden = true;
    return;
  }
  els.v3EcommercePlanList.hidden = false;
  intents.slice(0, 6).forEach((intent, index) => {
    const row = document.createElement("div");
    row.className = "v3-commerce-plan-row";
    const outputLabel = v3EcommerceOutputLabel(intent.output_id, index + 1);
    const purpose = intent.intent || "正在整理这张完整图片的画面方向";
    row.innerHTML = `
      <strong>${escapeHtml(index + 1)}. ${escapeHtml(outputLabel)}</strong>
      <span>${escapeHtml(purpose)}</span>
    `;
    els.v3EcommercePlanList.appendChild(row);
  });
}

function renderV3EcommerceExportList(summary) {
  if (!els.v3EcommerceExportList) return;
  els.v3EcommerceExportList.innerHTML = "";
  const exportPackage = summary?.export_package || {};
  const files = Array.isArray(exportPackage.files) ? exportPackage.files : [];
  const metadata = exportPackage.metadata || {};
  const checks = Array.isArray(metadata.publish_checks) ? metadata.publish_checks : [];
  if (!files.length && !checks.length) {
    els.v3EcommerceExportList.hidden = true;
    return;
  }
  els.v3EcommerceExportList.hidden = false;
  const platform = summary?.platform || exportPackage.platform || "当前平台";
  const market = summary?.market || exportPackage.market || "";
  const profile = metadata.marketplace_profile_version ? `规则版本 ${metadata.marketplace_profile_version}` : "规则版本待确认";
  const attention = checks.filter((check) => check?.status === "attention");
  const fileRows = files.slice(0, 6).map((file, index) => {
    const outputLabel = v3EcommerceOutputLabel(file.opaque_output_id, index + 1);
    const copyState = file.provider_native_complete_image ? "模型原生完整图片" : "等待模型最终图片";
    return `
      <div class="v3-commerce-export-row">
        <strong>${escapeHtml(outputLabel)}</strong>
        <span>${escapeHtml(file.intent || file.dimension_hint || "输出意图待确认")} · ${escapeHtml(copyState)}</span>
      </div>
    `;
  });
  const checkRows = attention.slice(0, 4).map((check) => `
    <div class="v3-commerce-export-row">
      <strong>发布前检查</strong>
      <span>${escapeHtml(check.message || "请检查商品细节和平台适配")}</span>
    </div>
  `);
  els.v3EcommerceExportList.innerHTML = `
    <div class="v3-commerce-export-row">
      <strong>导出准备 · ${escapeHtml(platform)}${market ? ` / ${escapeHtml(market)}` : ""}</strong>
      <span>${escapeHtml(metadata.publish_summary || `${files.length} 张图片已规划`)} · ${escapeHtml(profile)}</span>
    </div>
    ${fileRows.join("")}
    ${checkRows.join("")}
  `;
}

function renderV3ClosureChecks(checks) {
  if (!els.v3ClosureList) return;
  els.v3ClosureList.innerHTML = "";
  els.v3ClosureList.hidden = true;
}

function renderV3Warnings(warnings) {
  if (!els.v3WarningList) return;
  const items = v3IsActiveEcommerceTerminalReceipt()
    ? []
    : (Array.isArray(warnings) ? warnings.filter((item) => !v3IsInternalWarning(item)) : []);
  const messages = items
    .slice(0, 4)
    .map((item) => v3PlainWarningText(item))
    .map((message) => String(message || "").trim())
    .filter(Boolean);
  els.v3WarningList.hidden = messages.length === 0;
  els.v3WarningList.innerHTML = "";
  messages.forEach((message) => {
    const line = document.createElement("div");
    line.textContent = message;
    els.v3WarningList.appendChild(line);
  });
}

function v3OutputDisplayPurpose(item, fallback = "") {
  const direct = String(item?.purpose || item?.selling_point || "").trim();
  if (direct) return direct;
  const recommendation = String(item?.recommendation || "").trim().toLowerCase();
  if (recommendation === "manual_review") return "图片已生成，自动复核建议人工确认细节。";
  if (["retry", "retry_recommended", "failed_after_retry"].includes(recommendation)) {
    return "图片已生成，系统保留了可复核的调整记录。";
  }
  return fallback;
}

function v3IsInternalWarning(item) {
  const text = String(item || "").trim().toLowerCase();
  if (!text) return true;
  const internalMarkers = [
    "output review ran without live image inspection",
    "no candidate pixels supplied",
    "review is metadata-only",
    "metadata-only output review",
    "marketplace policy guidance is versioned first-pass metadata",
    "not live legal or platform-policy advice",
  ];
  return internalMarkers.some((marker) => text.includes(marker));
}

function v3PlainWarningText(item) {
  const text = String(item || "").trim();
  const lower = text.toLowerCase();
  if (lower.includes("recoverable partial result") || lower.includes("partial_output_preserved")) {
    return "已保留已成功生成的图片；同组后续图片未完成，可先查看、下载或设为后续参考。";
  }
  const looksLikeMissingConfig =
    lower.includes("api key") ||
    lower.includes("base url") ||
    lower.includes("not configured") ||
    lower.includes("missing configuration") ||
    lower.includes("provider_not_configured") ||
    lower.includes("no image provider");
  const looksLikeProviderTransit =
    lower.includes("provider_error") ||
    lower.includes("timeout") ||
    lower.includes("timed out") ||
    lower.includes("could not be downloaded") ||
    lower.includes("internal_server_error") ||
    lower.includes("temporarily") ||
    lower.includes("403") ||
    lower.includes("429") ||
    lower.includes("500") ||
    lower.includes("502") ||
    lower.includes("503") ||
    lower.includes("504");
  if (looksLikeMissingConfig) {
    return "\u56fe\u7247\u751f\u6210\u914d\u7f6e\u6682\u65f6\u4e0d\u53ef\u7528\uff0c\u8bf7\u68c0\u67e5\u540e\u53f0\u914d\u7f6e\u6216\u7a0d\u540e\u518d\u8bd5\u3002";
  }
  if (looksLikeProviderTransit) {
    return "\u56fe\u7247\u751f\u6210\u670d\u52a1\u521a\u521a\u6ce2\u52a8\uff0c\u9879\u76ee\u5df2\u4fdd\u7559\uff0c\u53ef\u4ee5\u7a0d\u540e\u91cd\u8bd5\u751f\u6210\u3002";
  }
  if (lower.includes("claim") || lower.includes("unsupported")) {
    return "\u6709\u4e9b\u5ba3\u4f20\u8bf4\u6cd5\u9700\u8981\u786e\u8ba4\u540e\u518d\u653e\u8fdb\u56fe\u7247\u3002";
  }
  return text;
}

function syncV3ResultPanelVisibility(job, reviewWithheld) {
  const panel = els.v3ResultBoard?.closest(".v3-results-panel");
  if (!panel) return;
  const scene = els.v3ProjectSubpage?.dataset.v3Scene || "compose";
  panel.hidden = !(scene === "review" || scene === "select" || (scene === "compose" && (job || reviewWithheld)));
}

function renderV3ResultBoard(job) {
  if (!els.v3ResultBoard) return;
  const scenarioId = job?.scenario?.scenario_id || v3State.selectedScenario || "general_creative";
  const copy = v3ScenarioWorkspaceCopy(scenarioId);
  const assets = Array.isArray(job?.asset_series) ? job.asset_series : [];
  const candidates = Array.isArray(job?.candidates) ? job.candidates : [];
  const warnings = Array.isArray(job?.warnings) ? job.warnings : [];
  const finalizationWithheld = v3EcommerceReviewWithheldFinalizationOperation(v3State.currentProject, job);
  syncV3ResultPanelVisibility(job, finalizationWithheld);
  releaseV3ImageBindingsWithin(els.v3ResultBoard);
  els.v3ResultBoard.innerHTML = "";
  if (finalizationWithheld) {
    v3State.resultItems = [];
    els.v3ResultBoard.classList.remove("empty-v3-board");
    const notice = document.createElement("article");
    notice.className = "v3-result-notice v3-review-hold-card";
    notice.innerHTML = `
      <div class="v3-card-head">
        <strong>审核未闭环，图片保留在复核区</strong>
        <span class="mini-pill">仅供复核</span>
      </div>
      <p>正式交付尚未确认。下面的图片仅供查看，不会作为正式交付或后续参考。</p>
    `;
    els.v3ResultBoard.appendChild(notice);
  }
  const persistedItems = finalizationWithheld ? [] : v3ProjectOutputsForJob(job?.job_id);
  const hasPersistedDelivery = persistedItems.some((item) => v3OutputVisibleInProject(item));
  els.v3ResultBoard.classList.toggle("empty-v3-board", !job && !finalizationWithheld);
  if (!job) {
    v3State.resultItems = [];
    if (!finalizationWithheld) els.v3ResultBoard.textContent = copy.emptyResult;
    return;
  }
  const billing = job?.metadata?.image_billing;
  if (["pending", "blocked"].includes(billing?.status) || (billing?.status === "checking" && !billing.unit_price)) {
    v3State.resultItems = [];
    els.v3ResultBoard.classList.add("empty-v3-board");
    els.v3ResultBoard.textContent = v3ImageBillingNotice(job);
    return;
  }
  const reviewCertification = finalizationWithheld ? null : v3ReviewCertification(job);
  const expectedCount = v3ExpectedImageCountForJob(job);
  if ((!v3JobDeliverySettled(job) || finalizationWithheld) && !hasPersistedDelivery) {
    v3State.resultItems = [];
    els.v3ResultBoard.classList.add("empty-v3-board");
    if (v3JobDeliveryWithheld(job) || finalizationWithheld) {
      const notice = document.createElement("article");
      notice.className = "v3-result-notice v3-review-hold-card";
      const reviewLines = v3JobFinalDeliveryReviewLines(job);
      notice.innerHTML = finalizationWithheld ? "" : `
        <div class="v3-card-head">
          <strong>${escapeHtml(reviewCertification ? v3ReviewCertificationLabel(reviewCertification) : v3JobFinalDeliveryHoldLabel(job))}</strong>
          <span class="mini-pill">已结束 · 需要确认</span>
        </div>
        <p>${escapeHtml(reviewCertification ? v3ReviewCertificationNotice(reviewCertification) : v3JobFinalDeliveryNotice(job))}</p>
        ${reviewLines.length ? `<ul class="v3-review-reasons">${reviewLines.map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul>` : ""}
      `;
      els.v3ResultBoard.classList.remove("empty-v3-board");
      if (!finalizationWithheld) els.v3ResultBoard.appendChild(notice);
      const reviewItems = v3ReviewOnlyJobImageItems(job);
      appendV3ReviewOnlyResultCards(els.v3ResultBoard, reviewItems.slice(0, expectedCount), { job });
      return;
    }
    if (["blocked", "failed", "not_found"].includes(String(job.status || "").toLowerCase())) {
      const notice = document.createElement("article");
      notice.className = "v3-result-notice";
      notice.innerHTML = `
        <div class="v3-card-head">
          <strong>这次暂时无法生成</strong>
          <span class="mini-pill">需处理</span>
        </div>
        <p>${escapeHtml(v3IsActiveEcommerceTerminalReceipt(job) ? v3EcommerceTerminalReceiptMessage(job) : (v3ProviderFailureUserMessage(job) || "项目已保存。请检查商品图或补充信息后重新尝试。"))}</p>
      `;
      els.v3ResultBoard.appendChild(notice);
      return;
    }
    els.v3ResultBoard.classList.add("empty-v3-board");
    els.v3ResultBoard.textContent = job.status === "finalizing"
      ? v3RecoveryProgressPresentation(job, 0).detail
      : "图片正在生成中，请稍候。";
    return;
  }
  if (reviewCertification) {
    const notice = document.createElement("article");
    notice.className = "v3-result-notice";
    notice.innerHTML = `
      <div class="v3-card-head">
        <strong>${escapeHtml(v3ReviewCertificationLabel(reviewCertification))}</strong>
        <span class="mini-pill">${escapeHtml(v3ReviewCertificationModes(reviewCertification))}</span>
      </div>
      <p>${escapeHtml(v3ReviewCertificationNotice(reviewCertification))}</p>
    `;
    els.v3ResultBoard.appendChild(notice);
  }
  // Compatibility records may retain historical recipes, slots, or overlays,
  // but the current delivery board only accepts actual final image deliveries.
  const rawItems = candidates.length ? candidates : assets;
  const deliveryItems = v3AuthoritativeJobDeliveryItems(rawItems, persistedItems);
  const visibleItems = deliveryItems
    .filter((item) => v3OutputVisibleInProject(item))
    .sort((a, b) => v3ReviewRank(a, job) - v3ReviewRank(b, job));
  const items = v3DeliveryDisplayItems(visibleItems).slice(0, expectedCount);
  if (!items.length) {
    v3State.resultItems = [];
    els.v3ResultBoard.classList.add("empty-v3-board");
    els.v3ResultBoard.textContent = rawItems.length ? "这次生成的图片已从项目里移除。" : (warnings[0] ? v3PlainWarningText(warnings[0]) : copy.pendingResult);
    return;
  }
  v3State.resultItems = items.map((item, index) => ({ ...item, _v3Index: index, _v3Source: "current_result" }));
  els.v3ResultBoard.classList.remove("empty-v3-board");
  const reviewItems = v3ReviewOnlyJobImageItems(job)
    .filter((item) => !items.some((delivered) => v3OutputItemIdentity(delivered) === v3OutputItemIdentity(item)))
    .slice(0, Math.max(0, expectedCount - items.length));
  const summary = document.createElement("p");
  summary.className = "v3-result-delivery-summary";
  const counts = [`已交付 ${items.length} 张`];
  if (reviewItems.length) counts.push(`仅供复核 ${reviewItems.length} 张`);
  if (items.length + reviewItems.length < expectedCount) {
    counts.push(`未交付 ${expectedCount - items.length - reviewItems.length} 张`);
  }
  summary.textContent = counts.join(" · ");
  els.v3ResultBoard.appendChild(summary);
  v3State.resultItems.slice(0, 8).forEach((item, index) => {
    const card = document.createElement("article");
    const isSelected = v3IsOutputItemSelected(item);
    card.className = `v3-result-card${isSelected ? " selected" : ""}`;
    const metadata = item.metadata || {};
    const photographyRole = metadata.photography_lineage_role || metadata.role_key || item.role_key || "";
    const title = scenarioId === "ecommerce"
      ? `图片 ${index + 1}`
      : scenarioId === "photography"
        ? `${v3PhotographyRoleLabel(photographyRole)} ${index + 1}`
        : `创意图片 ${index + 1}`;
    const cardPurpose = v3OutputDisplayPurpose(item);
    const imageCandidates = v3OutputImageCandidates(item);
    const downloadUrl = v3OutputDownloadUrl(item);
    const hasRealImage = imageCandidates.length > 0;
    card.innerHTML = `
      ${
        hasRealImage
          ? `<button class="v3-result-preview" type="button" data-v3-preview="${escapeHtml(String(index))}" aria-label="预览 ${escapeHtml(v3ReadableTitle(title))}"><img alt="${escapeHtml(v3ReadableTitle(title))}" loading="eager" /></button>`
          : `<div class="v3-result-placeholder"><span>${escapeHtml(job.status === "generated" ? "准备中" : "已规划")}</span></div>`
      }
      <div class="v3-card-head">
        <strong>${escapeHtml(v3ReadableTitle(title))}</strong>
        ${isSelected ? '<span class="mini-pill">延续方向</span>' : ""}
      </div>
      ${cardPurpose ? `<p>${escapeHtml(cardPurpose)}</p>` : ""}
      <div class="v3-result-meta">
        <span class="v3-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, job))}</span>
        ${downloadUrl ? `<button class="v3-result-download" type="button" data-v3-download-url="${escapeHtml(v3MediaUrl(downloadUrl))}">下载</button>` : ""}
      </div>
      <div class="v3-output-actions">
        ${isSelected ? "" : `<button type="button" data-v3-result-action="select" data-v3-result-index="${index}">设为延续方向</button>`}
        <button class="v3-output-remove" type="button" data-v3-result-action="remove_from_project" data-v3-result-index="${index}">从项目成果移除</button>
      </div>
    `;
    const image = card.querySelector(".v3-result-preview img");
    const showImageRecovery = () => {
      if (scenarioId !== "ecommerce" || card.querySelector(".v3-image-recovery")) return;
      const recovery = document.createElement("div");
      recovery.className = "v3-image-recovery";
      recovery.innerHTML = `
        <span>图片暂时无法加载。</span>
        <button class="button compact ghost" type="button" data-v3-image-reload>重新加载图片</button>
        <button class="button compact ghost" type="button" data-v3-project-refresh>稍后刷新项目</button>
      `;
      recovery.querySelector("[data-v3-image-reload]")?.addEventListener("click", () => {
        if (image) bindV3ImageWithFallback(image, imageCandidates, { emptyAlt: "图片暂时无法加载", onExhausted: showImageRecovery, detailBound: true });
      });
      recovery.querySelector("[data-v3-project-refresh]")?.addEventListener("click", () => {
        refreshV3CurrentProject({ silent: false }).catch(() => {});
      });
      card.appendChild(recovery);
    };
    if (image) bindV3ImageWithFallback(image, imageCandidates, { emptyAlt: "V3 generated image unavailable", onExhausted: showImageRecovery, detailBound: true });
    const preview = card.querySelector(".v3-result-preview");
    if (preview) {
      preview.addEventListener("click", () => {
        openV3OutputLightbox(item, {
          title: v3ReadableTitle(title),
          meta: isSelected ? "延续方向" : "本次交付",
        });
      });
    }
    card.querySelectorAll("[data-v3-result-action]").forEach((button) => {
      button.addEventListener("click", async () => {
        const resultItem = v3State.resultItems[Number(button.dataset.v3ResultIndex || 0)];
        if (!resultItem) return;
        if (button.dataset.v3ResultAction === "select") await selectV3OutputItem(resultItem);
        if (button.dataset.v3ResultAction === "remove_from_project") await removeV3OutputFromProject(resultItem, button);
      });
    });
    els.v3ResultBoard.appendChild(card);
  });
  appendV3ReviewOnlyResultCards(els.v3ResultBoard, reviewItems, { job, startIndex: items.length });
}

function v3OutputImageCandidates(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.thumbnail_url,
    metadata.thumbnail_url,
    item?.preview_url,
    metadata.preview_url,
    item?.preview_uri,
    metadata.preview_uri,
  ]).filter((url) => !String(url).startsWith("mock://")).map(v3MediaUrl);
}

function v3OutputDownloadUrl(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.download_url,
    metadata.download_url,
    item?.url,
    metadata.url,
  ]).find((url) => !String(url).startsWith("mock://")) || "";
}

function v3OutputPreviewImageUrl(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.preview_url,
    metadata.preview_url,
    item?.thumbnail_url,
    metadata.thumbnail_url,
    item?.download_url,
    metadata.download_url,
    item?.url,
    metadata.url,
  ]).filter((url) => !String(url).startsWith("mock://")).map(v3MediaUrl)[0] || "";
}

function v3OutputStrictThumbImageUrl(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.thumbnail_url,
    metadata.thumbnail_url,
    item?.preview_url,
    metadata.preview_url,
  ]).map(v3HomeThumbnailUrl).find(Boolean) || "";
}

function v3HomeThumbnailUrl(value) {
  const url = String(value || "").trim();
  const match = url.match(/^((?:https?:\/\/[^/]+)?\/api\/v3\/creative-agent\/outputs\/[^/?#]+\/)(thumbnail|preview(?:\.webp)?|download|original)(?:[?#].*)?$/);
  return match ? v3MediaUrl(match[2] === "thumbnail" ? url : `${match[1]}thumbnail`) : "";
}

function v3OutputFullImageUrl(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.download_url,
    metadata.download_url,
    item?.preview_url,
    metadata.preview_url,
    item?.url,
    metadata.url,
  ]).filter((url) => !String(url).startsWith("mock://")).map(v3MediaUrl)[0] || "";
}

function v3OutputThumbImageUrl(item) {
  const metadata = item?.metadata || {};
  return uniqueNonEmpty([
    item?.thumbnail_url,
    metadata.thumbnail_url,
    item?.preview_url,
    metadata.preview_url,
    item?.download_url,
    metadata.download_url,
  ]).filter((url) => !String(url).startsWith("mock://")).map(v3MediaUrl)[0] || "";
}

function openV3OutputLightbox(item, { title = "V3 生成图片", meta = "", promptText = "", promptOpen = false } = {}) {
  const metadata = item?.metadata || {};
  const templateId = item?.template_id || metadata.template_id || v3State.currentProject?.primary_template_id || "";
  const suppressPrompt = templateId === "ecommerce_template";
  const fullUrl = v3OutputFullImageUrl(item);
  const previewUrl = v3OutputPreviewImageUrl(item);
  const thumbnailUrl = v3OutputThumbImageUrl(item) || previewUrl || fullUrl;
  const url = fullUrl || previewUrl || thumbnailUrl;
  if (!url) {
    updateV3Notice("这张图还没有可预览的图片文件。", "warning");
    return;
  }
  openImageLightbox({
    id: v3OutputItemIdentity(item) || `v3_${Date.now()}`,
    title,
    url,
    downloadUrl: fullUrl || url,
    thumbnailUrl,
    previewUrl: previewUrl || thumbnailUrl || url,
    format: metadata.format || "png",
    meta,
    promptText: suppressPrompt ? "" : (promptText || metadata.final_prompt || metadata.optimized_prompt || ""),
  });
  if (promptOpen && els.lightboxPromptPanel?.hidden) toggleLightboxPrompt();
}

function v3MediaUrl(url) {
  const value = String(url || "").trim();
  if (!value) return "";
  if (value.startsWith("/api/v3/creative-agent")) {
    return `${v3ApiBase}${value.slice("/api/v3/creative-agent".length)}`;
  }
  return value;
}

function updateV3Notice(message, type = "info") {
  if (!els.v3NoticeBar) return;
  const normalizedMessage = String(message || "").trim();
  els.v3NoticeBar.textContent = normalizedMessage;
  els.v3NoticeBar.hidden = !normalizedMessage;
  els.v3NoticeBar.className = `notice-bar v3-inline-notice ${type === "info" ? "" : type}`.trim();
}

function v3ReadableTitle(value) {
  return String(value || "").replace(/^asset_/, "").replace(/^candidate_/, "候选 ").replace(/[_-]+/g, " ");
}

function v3EcommerceOutputLabel(outputId, fallbackIndex) {
  const match = String(outputId || "").match(/^ecommerce_output_(\d+)$/);
  const index = match?.[1] || fallbackIndex;
  return `中央大脑输出 ${index}`;
}

function v3CommercePurposeLabel(goal) {
  const labels = {
    click: "吸引点击",
    understand: "帮助买家快速看懂",
    desire: "突出购买理由",
    trust: "增强信任感",
    compare: "帮助对比选择",
    remember: "加深商品记忆",
    support: "辅助下单转化",
  };
  return labels[goal] || goal;
}

function v3StatusLabel(status) {
  const labels = {
    generating: "生成中",
    finalizing: "交付收尾中",
    planned: "已规划",
    generated: "已生成",
    selected: "已选择",
    blocked: "需要处理",
    failed: "失败",
    not_found: "未找到",
    ready: "就绪",
  };
  return labels[status] || status || "待创建";
}

function v3ClosureStatusLabel(status) {
  const labels = {
    done: "已完成",
    attention: "需复核",
    pending: "待处理",
    not_applicable: "无需处理",
  };
  return labels[status] || status || "待处理";
}

function v3ScenarioLabel(scenarioId) {
  const labels = {
    general_creative: "通用创意",
    ecommerce: "电商特调",
    photography: "摄影师模板",
    new_media: "新媒体投放",
    private_domain: "私域运营",
    brand_ip: "品牌 IP",
  };
  return labels[scenarioId] || "V3 场景";
}

function setLabStyleLibraryOpen(open) {
  labState.styleLibraryOpen = Boolean(open);
  renderLabStyleLibraryState();
}

function renderLabStyleLibraryState() {
  const open = els.labStyleLibraryToggleBtn ? Boolean(labState.styleLibraryOpen) : true;
  if (els.labStyleLibraryPanel) els.labStyleLibraryPanel.hidden = !open;
  if (els.labStyleLibraryToggleBtn) {
    els.labStyleLibraryToggleBtn.setAttribute("aria-expanded", String(open));
    els.labStyleLibraryToggleBtn.textContent = open ? "收起完整风格库" : "展开完整风格库";
  }
}

function setLabReferenceOpen(open) {
  labState.referenceOpen = Boolean(open);
  renderLabReferenceState();
}

function renderLabReferenceState(message = "") {
  const open = els.labReferenceToggleBtn ? Boolean(labState.referenceOpen) : true;
  const count = labState.referenceAssets.length;
  if (els.labReferencePanel) els.labReferencePanel.hidden = !open;
  if (els.labReferenceToggleBtn) els.labReferenceToggleBtn.setAttribute("aria-expanded", String(open));
  if (els.labReferenceCountLabel) {
    els.labReferenceCountLabel.textContent = count ? `${count} 张已添加` : "未添加";
  }
  if (els.labReferenceState) {
    els.labReferenceState.textContent = message || (count ? "参考图会作为约束输入，不会覆盖已选稀有风格。" : "支持 PNG / JPEG / WebP，单张不超过 12MB。");
  }
  if (!els.labReferenceList) return;
  els.labReferenceList.innerHTML = "";
  if (!count) return;
  labState.referenceAssets.forEach((asset) => {
    const row = document.createElement("div");
    row.className = "lab-reference-row";
    row.innerHTML = `
      <div>
        <strong>${escapeHtml(asset.display_name || asset.filename || "参考图")}</strong>
        <small>${escapeHtml(labReferenceAssetText(asset))}</small>
      </div>
      <button class="lab-reference-remove" type="button" data-lab-reference-remove="${escapeHtml(asset.asset_id)}">移除</button>
    `;
    els.labReferenceList.appendChild(row);
  });
}

async function handleLabReferenceFiles(event) {
  const files = Array.from(event.target?.files || []);
  if (event.target) event.target.value = "";
  if (!files.length) return;
  const role = labState.referenceRole || "subject_reference";
  const consent = AlchemyAssetConsent.confirmUse(files.length, [role]);
  if (!consent) return;
  const batch = { role, consent, strength: labState.referenceStrength || "strong", notes: (labState.referenceNotes || "").trim() };
  labState.referenceUploading = true;
  setLabBusy(labState.loading || true);
  setLabReferenceOpen(true);
  renderLabReferenceState(`正在上传 ${files.length} 张参考图...`);
  let successCount = 0;
  try {
    for (const file of files) {
      const uploaded = await uploadLabReferenceFile(file, batch);
      labState.referenceAssets = [...labState.referenceAssets, uploaded];
      successCount += 1;
      renderLabReferenceState(`本次已上传 ${successCount}/${files.length} 张，当前共 ${labState.referenceAssets.length} 张。`);
    }
    updateLabNotice(`已追加 ${successCount} 张参考图，当前共 ${labState.referenceAssets.length} 张；会在所选稀有风格上做约束增强。`, "success");
  } catch (error) {
    updateLabNotice(`参考图上传失败：${friendlyError(error)}`, "error");
    renderLabReferenceState(`上传失败：${friendlyError(error)}`);
  } finally {
    labState.referenceUploading = false;
    setLabBusy(labState.loading);
    renderLabReferenceState();
    updateLabCountLabel();
  }
}

async function uploadLabReferenceFile(file, { role, consent, strength, notes }) {
  validateLabReferenceFile(file);
  const created = await request("/api/lab/uploads", {
    method: "POST",
    body: {
      filename: file.name || "lab-reference-image",
      mime_type: file.type,
      size_bytes: file.size,
      role,
      constraint_strength: strength,
      intended_use: notes,
      consent,
    },
  });
  if (!created?.asset_id || !created?.upload_url) throw new Error("上传初始化失败。");
  await request(`/api/lab/uploads/${encodeURIComponent(created.asset_id)}/content`, {
    method: "PUT",
    body: {
      content_base64: await fileToBase64(file),
      mime_type: file.type,
    },
  });
  const completed = await request(`/api/lab/uploads/${encodeURIComponent(created.asset_id)}/complete`, { method: "POST" });
  return {
    asset_id: completed.asset?.asset_id || created.asset_id,
    display_name: completed.asset?.display_name || file.name || "参考图",
    filename: file.name || "参考图",
    role,
    constraint_strength: strength,
    notes,
    visual_summary: completed.asset?.visual_summary || "",
  };
}

function validateLabReferenceFile(file) {
  if (!labReferenceMimeTypes.includes(file.type)) {
    throw new Error("仅支持 PNG、JPEG、WebP 图片。");
  }
  if (file.size > labReferenceMaxBytes) {
    throw new Error("单张参考图不能超过 12MB。");
  }
}

function handleLabReferenceListClick(event) {
  const button = event.target.closest("[data-lab-reference-remove]");
  if (!button) return;
  const assetId = button.dataset.labReferenceRemove;
  labState.referenceAssets = labState.referenceAssets.filter((asset) => asset.asset_id !== assetId);
  renderLabReferenceState();
  updateLabCountLabel();
}

function labReferencePayload() {
  return labState.referenceAssets.map((asset) => ({
    asset_id: asset.asset_id,
    role: asset.role || labState.referenceRole || "subject_reference",
    constraint_strength: asset.constraint_strength || labState.referenceStrength || "strong",
    notes: asset.notes || labState.referenceNotes || "",
  }));
}

function labReferenceAssetText(asset) {
  return [
    labReferenceRoleLabels[asset.role] || asset.role,
    labReferenceStrengthLabels[asset.constraint_strength] || asset.constraint_strength,
    asset.visual_summary,
  ].filter(Boolean).join(" · ");
}

function labReferenceSummaryText(reference) {
  if (!reference) return "";
  const roles = Array.isArray(reference.roles) ? reference.roles : [];
  if (reference.summary) return reference.summary;
  if (roles.length) return `参考图：${roles.map((item) => `${item.label || item.role || "参考"} ${item.count || 1}`).join("、")}`;
  return "";
}

function setLabNavOpen(open) {
  const nextOpen = Boolean(open && activePanelName() === "lab");
  labState.navOpen = nextOpen;
  if (els.labNavMenu) els.labNavMenu.classList.toggle("is-open", nextOpen);
  if (els.labNavTab) els.labNavTab.setAttribute("aria-expanded", String(nextOpen));
  if (els.labNavDropdown) {
    if (nextOpen && els.labNavTab) {
      const rect = els.labNavTab.getBoundingClientRect();
      els.labNavDropdown.style.setProperty("--lab-menu-left", `${rect.left + rect.width / 2}px`);
      els.labNavDropdown.style.setProperty("--lab-menu-top", `${rect.bottom + 8}px`);
    }
    els.labNavDropdown.hidden = !nextOpen;
  }
}

function hydrateLabControlLimits() {
  if (els.labTargetCountInput) els.labTargetCountInput.max = String(labState.limits.maxTotalImages || 12);
  if (els.labImagesPerStyleInput) els.labImagesPerStyleInput.max = String(labState.limits.maxImagesPerStyle || 4);
  if (els.labIntervalInput) els.labIntervalInput.max = String(labState.limits.maxGenerationIntervalSeconds || 60);
}

function createLabStylePreview(style, { eager = false, compact = false } = {}) {
  const title = style.display_name || style.id;
  const url = style.sample_preview_url;
  const tile = document.createElement(url ? "button" : "div");
  tile.className = "lab-style-preview";
  const placeholder = document.createElement("span");
  placeholder.className = "lab-style-placeholder";
  placeholder.textContent = compact ? title : "样张待补";
  tile.append(placeholder);
  if (!url) return tile;

  tile.type = "button";
  tile.title = title;
  tile.setAttribute("aria-label", `查看${title}样张`);
  const image = document.createElement("img");
  image.alt = title;
  image.width = 480;
  image.height = 480;
  image.decoding = "async";
  image.loading = eager ? "eager" : "lazy";
  image.fetchPriority = eager ? "high" : "low";
  image.addEventListener("load", () => { placeholder.hidden = true; }, { once: true });
  image.addEventListener("error", () => { image.remove(); }, { once: true });
  tile.append(image);
  image.src = url;
  tile.addEventListener("click", () => openImageLightbox({
    id: style.id, title, url, format: url.endsWith(".webp") ? "webp" : "jpg",
    catalogPreview: true, meta: "固定风格样张",
  }));
  return tile;
}

function renderLabStyleSelection() {
  const strip = document.getElementById("labStyleSelection");
  const selected = labState.selectedStyleIds.map((id) => labState.styles.find((style) => style.id === id)).filter(Boolean);
  strip.hidden = !selected.length;
  strip.replaceChildren(...selected.map((style) => createLabStylePreview(style, { compact: true })));
  if (els.labLimitsLabel) els.labLimitsLabel.textContent = `${labState.selectedStyleIds.length}/${labState.limits.maxSelectedStyles || 8}`;
  for (const button of els.labStyleGrid.querySelectorAll("[data-lab-style-id]")) {
    const active = labState.selectedStyleIds.includes(button.dataset.labStyleId);
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  }
}

function renderLabStyles() {
  if (!els.labStyleGrid) return;
  const styles = filteredLabStyles();
  const renderLimit = Math.min(Number(labState.styleRenderLimit || labStylePageSize), styles.length);
  const renderedStyles = styles.slice(0, renderLimit);
  els.labStyleGrid.innerHTML = "";
  els.labStyleGrid.classList.toggle("empty-v2-list", styles.length === 0);
  if (els.labStyleCount) els.labStyleCount.textContent = `${labState.styles.length || 0}`;
  renderLabStyleSelection();
  if (!styles.length) {
    const query = String(labState.search || "").trim();
    els.labStyleGrid.textContent = query ? `没有匹配“${query}”的风格。` : "暂无可用风格。";
    return;
  }
  renderedStyles.forEach((style, index) => {
    const tile = document.createElement("article");
    tile.className = "lab-style-tile";
    const selected = labState.selectedStyleIds.includes(style.id);
    const button = document.createElement("button");
    button.className = `lab-style-card${selected ? " active" : ""}`;
    button.type = "button";
    button.dataset.labStyleId = style.id;
    button.setAttribute("aria-pressed", String(selected));
    button.innerHTML = `
      <span>${escapeHtml(style.category || style.family || "style")}</span>
      <strong>${escapeHtml(style.display_name || style.id)}</strong>
      <small>${escapeHtml(style.short_description || "")}</small>
      ${labState.semanticSearchQuery && typeof style.score === "number" ? `<small class="lab-style-score">相关度 ${Math.round(Number(style.score) * 100)}% · ${escapeHtml(style.why_selected || "语义匹配")}</small>` : ""}
      <em>${escapeHtml(style.id || "")}</em>
    `;
    tile.append(createLabStylePreview(style, { eager: index < labStyleEagerImageCount }), button);
    els.labStyleGrid.appendChild(tile);
  });
  if (renderLimit < styles.length) {
    const note = document.createElement("button");
    note.className = "lab-style-more-note";
    note.type = "button";
    note.dataset.labLoadMoreStyles = "true";
    note.textContent = `已显示 ${renderLimit} / ${styles.length} 个匹配风格，点击加载更多。`;
    els.labStyleGrid.appendChild(note);
  }
}

function filteredLabStyles() {
  const query = String(labState.search || "").trim().toLowerCase();
  const selected = new Set(labState.selectedStyleIds || []);
  const semanticActive = Boolean(labState.semanticSearchQuery && labState.semanticSearchResults.length);
  const baseStyles = semanticActive ? labState.semanticSearchResults : labState.styles || [];
  return baseStyles.filter((style) => {
    if (!selected.has(style.id) && labState.styleFamily && style.family !== labState.styleFamily) return false;
    if (semanticActive) return true;
    if (!query) return true;
    const blob = [style.id, style.display_name, style.short_description, style.category, style.family, ...(style.tags || [])].join(" ").toLowerCase();
    return selected.has(style.id) || blob.includes(query);
  }).sort((a, b) => {
    const selectedDelta = Number(selected.has(b.id)) - Number(selected.has(a.id));
    if (selectedDelta) return selectedDelta;
    if (semanticActive) {
      const scoreDelta = Number(b.score || 0) - Number(a.score || 0);
      if (scoreDelta) return scoreDelta;
    }
    const beginnerDelta = Number(Boolean(b.is_beginner_default)) - Number(Boolean(a.is_beginner_default));
    if (beginnerDelta) return beginnerDelta;
    return String(a.display_name || a.id).localeCompare(String(b.display_name || b.id), "zh-CN");
  });
}

async function searchLabStyles() {
  if (!els.labStyleSearchInput) return;
  const query = els.labStyleSearchInput.value.trim();
  labState.search = query;
  labState.styleRenderLimit = labStylePageSize;
  if (!query) {
    clearLabSemanticStyleSearch();
    renderLabStyles();
    updateLabNotice("已恢复完整风格库。", "success");
    return;
  }
  setLabStyleSearchThinking(true, query);
  try {
    const payload = await request("/api/lab/rare-style-explorer/styles/search", {
      method: "POST",
      body: {
        query_text: query,
        family_filter: labState.styleFamily || null,
        limit: 620,
        diversity_level: "medium",
      },
    });
    labState.semanticSearchQuery = query;
    labState.semanticSearchResults = Array.isArray(payload.styles) ? payload.styles : [];
    labState.semanticSearchSource = payload.source || "";
    renderLabStyles();
    const sourceLabel = labState.semanticSearchSource === "llm_rerank" ? "智能语义重排" : "本地语义评分";
    updateLabNotice(
      labState.semanticSearchResults.length
        ? `${sourceLabel}已找到 ${labState.semanticSearchResults.length} 个相关风格。`
        : `没有匹配“${query}”的风格，可以换成主体、用途、材质或情绪描述。`,
      labState.semanticSearchResults.length ? "success" : "warning",
    );
  } catch (error) {
    clearLabSemanticStyleSearch({ keepQuery: true });
    renderLabStyles();
    updateLabNotice(`智能匹配失败，已保留本地关键词过滤：${friendlyError(error)}`, "warning");
  } finally {
    setLabStyleSearchThinking(false);
  }
}

function clearLabSemanticStyleSearch({ keepQuery = false } = {}) {
  labState.semanticSearchQuery = "";
  labState.semanticSearchResults = [];
  labState.semanticSearchSource = "";
  labState.semanticSearchLoading = false;
  if (!keepQuery) labState.search = "";
}

function clearLabStyleSearchInput() {
  clearLabSemanticStyleSearch();
  if (els.labStyleSearchInput) els.labStyleSearchInput.value = "";
  labState.search = "";
  labState.styleRenderLimit = labStylePageSize;
}

function renderLabSearchEmptyNotice() {
  const query = String(labState.search || "").trim();
  if (!query || labState.semanticSearchLoading || labState.semanticSearchQuery) return;
  if (filteredLabStyles().length === 0) {
    updateLabNotice(`没有匹配“${query}”的本地风格，可点击智能匹配做语义搜索，或换主体、用途、材质描述。`, "warning");
  }
}

function setLabStyleSearchThinking(isLoading, query = "") {
  labState.semanticSearchLoading = Boolean(isLoading);
  if (els.labStyleSearchThinking) {
    els.labStyleSearchThinking.hidden = !isLoading;
    const label = els.labStyleSearchThinking.querySelector("small");
    if (label && isLoading) {
      label.textContent = query
        ? `正在理解“${query}”的主体、用途、风格和材质，再按相关度排序。`
        : "正在读取风格库画像并准备展示。";
    }
  }
  if (els.labStyleSearchBtn) {
    els.labStyleSearchBtn.disabled = Boolean(isLoading);
    els.labStyleSearchBtn.classList.toggle("is-thinking", Boolean(isLoading));
    els.labStyleSearchBtn.textContent = isLoading ? "匹配中..." : "智能匹配";
  }
}

function handleLabStyleGridClick(event) {
  const loadMore = event.target.closest("[data-lab-load-more-styles]");
  if (loadMore) {
    const total = filteredLabStyles().length;
    labState.styleRenderLimit = Math.min(Number(labState.styleRenderLimit || labStylePageSize) + labStylePageSize, total);
    renderLabStyles();
    return;
  }
  const button = event.target.closest("[data-lab-style-id]");
  if (!button) return;
  const styleId = button.dataset.labStyleId;
  if (labState.selectedStyleIds.includes(styleId)) {
    labState.selectedStyleIds = labState.selectedStyleIds.filter((id) => id !== styleId);
  } else if (labState.selectedStyleIds.length < (labState.limits.maxSelectedStyles || 8)) {
    labState.selectedStyleIds = [...labState.selectedStyleIds, styleId];
  } else {
    updateLabNotice(`一次最多选择 ${labState.limits.maxSelectedStyles || 8} 种风格。`, "warning");
  }
  renderLabStyleSelection();
  updateLabCountLabel("styles");
}

function updateLabCountLabel(priority) {
  const selectedCount = labState.selectedStyleIds.length;
  const { total, imagesPerStyle, canCover, allocation } = globalThis.fitAlchemyLabQuantities(
    labState.targetCount, labState.imagesPerStyle, selectedCount, labState.limits, priority,
  );
  labState.targetCount = total;
  labState.imagesPerStyle = imagesPerStyle;
  const autoCount = Math.max(1, Math.min(labState.limits.maxSelectedStyles || 8, Math.ceil(total / imagesPerStyle)));
  const hasIdea = Boolean((els.labIdeaInput?.value || "").trim());
  if (els.labTargetCountInput) els.labTargetCountInput.value = String(total);
  if (els.labImagesPerStyleInput) els.labImagesPerStyleInput.value = String(imagesPerStyle);
  if (els.labTargetCountValue) els.labTargetCountValue.textContent = String(total);
  if (els.labImagesPerStyleValue) els.labImagesPerStyleValue.textContent = String(imagesPerStyle);
  if (els.labIntervalValue) els.labIntervalValue.textContent = String(Math.max(0, Number(labState.generationIntervalSeconds || 0)));
  if (els.labImageCountLabel) {
    const breakdown = labState.selectedStyleIds.map((id, i) => `${id} ×${allocation[i]}`).join(" / ");
    els.labImageCountLabel.textContent = !canCover
      ? "总张数少于已选风格数，请减少风格或增加张数。"
      : selectedCount ? `预计 ${total} 张 · ${breakdown}`
        : `预计 ${total} 张 · 自动抽样约 ${autoCount} 个风格`;
  }
  if (els.labGenerateBtn) {
    els.labGenerateBtn.disabled =
      labState.loading ||
      labState.referenceUploading ||
      !canCover || !hasIdea;
  }
  return { total, imagesPerStyle, canCover };
}

async function runLabExploration() {
  if (labState.loading) return;
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  const receiptOnly = globalThis.AlchemyReceipts?.pending("lab", getVeyraToken);
  if (!receiptOnly && !labState.loaded) await loadLabStyles();
  if (labState.loading) return;
  const idea = (els.labIdeaInput?.value || "").trim();
  if (!receiptOnly && !idea) {
    updateLabNotice("请先填写画面想法。", "warning");
    els.labIdeaInput?.focus();
    return;
  }
  if (!receiptOnly && labState.referenceUploading) {
    updateLabNotice("参考图还在上传，请稍等。", "warning");
    return;
  }
  const { total, imagesPerStyle, canCover } = receiptOnly ? {} : updateLabCountLabel();
  if (!receiptOnly && !canCover) return;
  const selectedStyleIds = [...labState.selectedStyleIds];
  labState.loading = true;
  setLabBusy(true);
  stopLabPolling();
  updateLabNotice("正在确认任务回执，请稍候。", "info");
  updateLabSessionState("正在确认");
  if (els.labProgress) els.labProgress.textContent = "正在确认任务回执，请稍候。";
  try {
    let payload;
    if (receiptOnly) {
      payload = await request("/api/lab/rare-style-explorer/sessions", { taskSubmission: "lab", receiptOnly });
    } else {
      if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) {
        throw new Error("Account changed; please submit again.");
      }
      const providersReady = await ensureSharedProviderSettings({ explicit: true });
      if (!providersReady || authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) {
        throw new Error("Account changed; please submit again.");
      }
      payload = await request("/api/lab/rare-style-explorer/sessions", {
        method: "POST", taskSubmission: "lab",
        body: {
          idea,
          selected_style_ids: selectedStyleIds,
          target_count: total,
          mode: labState.mode || inferLabMode(idea),
          style_family: labState.styleFamily || null,
          freshness: labState.freshness || "high",
          quality_enhancement: labState.qualityEnhancement || "auto",
          images_per_style: imagesPerStyle,
          generation_interval_seconds: Math.max(0, Number(labState.generationIntervalSeconds || 0)),
          seed: labState.seed === "" ? null : Number(labState.seed),
          avoid_generic: true,
          aspect_ratio: labState.aspectRatio,
          provider_preference: labProviderPreference(),
          reference_assets: labReferencePayload(),
          reference_mode: labState.referenceAssets.length ? "guided" : "off",
          intent_director: labState.intentDirector || "auto",
        },
      });
    }
    if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) {
      throw new Error("Account changed. Check the original account’s history.");
    }
    labState.currentSession = payload.session;
    labState.currentBoard = payload.board;
    renderLabIntentSummary(payload.session?.intent_plan);
    renderLabBoard(payload.board);
    updateLabSessionFromPayload(payload, { submittedTotal: total });
    if (isLabTerminalStatus(payload.session?.status || payload.board?.status)) {
      await finishLabPolling(payload.board);
    } else {
      scheduleLabPolling();
    }
  } catch (error) {
    if (error.pendingReceipt) {
      updateLabNotice("上次提交待确认，查询不会再次扣费。", "warning");
      updateLabSessionState("正在确认");
    } else {
      updateLabNotice(`生成失败：${friendlyError(error)}`, "error");
      updateLabSessionState("失败");
    }
    if (els.labProgress) els.labProgress.textContent = "";
    labState.loading = false;
    setLabBusy(false);
  }
}

function scheduleLabPolling() {
  stopLabPolling();
  labState.pollAttempt = 0;
  const sessionId = labState.currentSession?.id;
  const tick = async () => {
    if (!sessionId || labState.currentSession?.id !== sessionId) {
      stopLabPolling();
      labState.loading = false;
      setLabBusy(false);
      return;
    }
    labState.pollAttempt += 1;
    try {
      const payload = await readWithTimeout(request, `/api/lab/rare-style-explorer/sessions/${encodeURIComponent(sessionId)}`);
      if (labState.currentSession?.id !== sessionId) return;
      labState.currentSession = payload.session;
      const settlementPaused = globalThis.syncAlchemySettlement?.("Lab", payload.session, request);
      labState.currentBoard = payload.board;
      renderLabIntentSummary(payload.session?.intent_plan);
      renderLabBoard(payload.board);
      updateLabSessionFromPayload(payload);
      if (isLabTerminalStatus(payload.session?.status || payload.board?.status)) {
        await finishLabPolling(payload.board);
        return;
      }
      if (settlementPaused) {
        await globalThis.waitForAlchemySettlement("Lab", payload.session);
        if (labState.currentSession !== payload.session) return;
      }
      if (labState.pollAttempt === labPollMaxAttempts) {
        updateLabNotice(payload.session?.progress?.message || "任务仍在后台串行生成，页面会继续查询同一任务。", "warning");
      }
    } catch (error) {
      if (labState.currentSession?.id !== sessionId) return;
      updateLabNotice(`状态刷新暂时失败：${friendlyError(error)}。页面会继续查询原任务。`, "warning");
      labState.pollTimer = window.setTimeout(tick, 15000);
      return;
    }
    labState.pollTimer = window.setTimeout(tick, labState.pollAttempt >= labPollMaxAttempts ? 30000 : labPollIntervalMs);
  };
  labState.pollTimer = window.setTimeout(tick, labPollIntervalMs);
}

function stopLabPolling() {
  if (labState.pollTimer) {
    window.clearTimeout(labState.pollTimer);
    labState.pollTimer = null;
  }
}

async function finishLabPolling(board) {
  stopLabPolling();
  const okCount = countLabCards(board, "succeeded");
  const failedCount = countLabCards(board, "failed");
  updateLabSessionState(labStatusLabel(board?.status));
  const firstError = firstLabErrorMessage(board);
  updateLabNotice(
    firstError
      ? `已完成 ${okCount} 张，失败 ${failedCount} 张。${firstError}`
      : `已完成 ${okCount} 张，失败 ${failedCount} 张。`,
    failedCount ? "warning" : "success",
  );
  labState.loading = false;
  setLabBusy(false);
  await loadLabHistory({ silent: true, force: true }).catch(() => {});
}

function updateLabSessionFromPayload(payload, options = {}) {
  const board = payload?.board || {};
  const session = payload?.session || {};
  const progress = session.progress || {};
  const okCount = countLabCards(board, "succeeded");
  const failedCount = countLabCards(board, "failed");
  const total = Number(progress.total || options.submittedTotal || countLabCards(board) || labState.targetCount || 0);
  const pending = Math.max(0, total - okCount - failedCount);
  updateLabSessionState(labStatusLabel(session.status || board.status || progress.status));
  if (els.labProgress) {
    const wait = Number(progress.next_wait_seconds || 0);
    const waitText = wait > 0 ? ` · 冷却 ${Math.ceil(wait)} 秒后继续` : "";
    els.labProgress.textContent = `${okCount}/${total} 已生成 · ${failedCount} 失败 · ${pending} 等待${waitText}`;
  }
  if (!isLabTerminalStatus(session.status || board.status)) {
    const message = progress.message || `串行生成中，已完成 ${okCount}/${total} 张。`;
    updateLabNotice(message, "info");
  }
}

function isLabTerminalStatus(status) {
  return ["completed", "partial_success", "failed", "cancelled", "canceled"].includes(status);
}

function inferLabMode(idea) {
  const text = idea.toLowerCase();
  if (/人像|肖像|portrait|角色|模特|美女|男士/.test(text)) return "character";
  if (/海报|poster|标题|封面|banner/.test(text)) return "poster";
  if (/产品|商品|包装|瓶|杯|鞋|包|香水|食物|甜品|咖啡/.test(text)) return "product";
  return "minimal";
}

function labProviderPreference() {
  const provider = safeImageProviderPreference(state.selectedProvider, "");
  return provider || null;
}

function renderLabBoard(board) {
  if (!els.labComparisonGrid) return;
  const groups = Array.isArray(board?.groups) ? board.groups : [];
  const cards = groups.flatMap((group) =>
    (Array.isArray(group.cards) ? group.cards : []).map((card) => ({ group, card })),
  );
  els.labComparisonGrid.innerHTML = "";
  els.labComparisonGrid.classList.toggle("empty-v2-list", cards.length === 0);
  if (!cards.length) {
    els.labComparisonGrid.textContent = "暂无对比结果。";
    if (els.labProgress) els.labProgress.textContent = "等待生成风格变化。";
    return;
  }
  if (els.labProgress) {
    els.labProgress.textContent = `${groups.length} 组风格 · ${countLabCards(board)} 张结果 · ${labStatusLabel(board.status)}`;
  }
  cards.forEach(({ group, card }) => {
    const article = document.createElement("article");
    article.className = `lab-result-card ${labResultCardClass(card.status)}`;
    const styleName = group.style_name || group.style_preset_id || "Rare Style";
    const imageHtml = card.image_url
      ? `<button class="lab-image-button" type="button" data-lab-preview="${escapeHtml(card.image_url)}" data-lab-thumbnail="${escapeHtml(card.thumbnail_url || "")}" data-lab-display="${escapeHtml(card.preview_url || "")}" data-lab-title="${escapeHtml(styleName)}" data-lab-prompt="${escapeHtml(card.prompt || "")}"><img alt="${escapeHtml(styleName)}" loading="lazy" decoding="async" /></button>`
      : `<div class="lab-error-tile">${escapeHtml(labPlaceholderText(card))}</div>`;
    const imageActions = card.image_url
      ? `<a class="lab-card-action" href="${escapeHtml(card.image_url)}" data-lab-download="${escapeHtml(card.image_url)}" data-lab-filename="${escapeHtml(`alchemy-lab-${card.variant_id || "image"}.png`)}">下载原图</a>`
      : "";
    const qualityText = labQualityMetaText(card.quality);
    const qualityDetails = labQualityDetailsText(card.quality);
    const referenceText = labReferenceSummaryText(card.reference);
    const intentText = labIntentMetaText(card.intent);
    article.innerHTML = `
      ${imageHtml}
      <div class="lab-result-info" tabindex="0">
        <div class="lab-card-meta">
          <strong>${escapeHtml(styleName)}</strong>
          <span>${escapeHtml(labCardStatusLabel(card.status))}</span>
        </div>
        ${intentText ? `<p class="lab-card-intent">${escapeHtml(intentText)}</p>` : ""}
        ${referenceText ? `<p class="lab-card-reference">${escapeHtml(referenceText)}</p>` : ""}
        ${qualityText ? `<p class="lab-card-quality">${escapeHtml(qualityText)}</p>` : ""}
        ${qualityDetails ? `<small class="lab-card-quality-detail">${escapeHtml(qualityDetails)}</small>` : ""}
        <details class="lab-prompt-detail">
          <summary>查看本图使用的提示词</summary>
          <pre>${escapeHtml(card.prompt || "")}</pre>
        </details>
      </div>
      <div class="lab-card-actions">
        <button class="lab-card-action" data-lab-copy-prompt="${escapeHtml(card.variant_id || "")}" data-lab-prompt="${escapeHtml(card.prompt || "")}" type="button">复制提示词</button>
        ${imageActions}
        <button class="lab-card-action lab-favorite-btn${card.is_favorite ? " active" : ""}" data-lab-favorite="${escapeHtml(card.variant_id)}" type="button" aria-pressed="${String(Boolean(card.is_favorite))}">收藏</button>
      </div>
    `;
    els.labComparisonGrid.appendChild(article);
    const labImage = article.querySelector("img");
    if (labImage) bindImageWithFallback(labImage, [card.thumbnail_url, card.preview_url].filter((url) => url !== card.image_url), { emptyAlt: styleName });
  });
}

function firstLabErrorMessage(board) {
  for (const group of board?.groups || []) {
    for (const card of group.cards || []) {
      const message = card.error?.message || "";
      if (message) return message;
    }
  }
  return "";
}

async function handleLabComparisonClick(event) {
  const previewButton = event.target.closest("[data-lab-preview]");
  if (previewButton) {
    openLabPreview(previewButton.dataset);
    return;
  }
  const copyPromptButton = event.target.closest("[data-lab-copy-prompt]");
  if (copyPromptButton) {
    await copyLabPrompt(copyPromptButton.dataset.labPrompt || "");
    return;
  }
  const downloadLink = event.target.closest("[data-lab-download]");
  if (downloadLink) {
    event.preventDefault();
    await downloadImageFile(downloadLink.dataset.labDownload || downloadLink.href, downloadLink.dataset.labFilename || "alchemy-lab.png", downloadLink);
    return;
  }
  const favoriteButton = event.target.closest("[data-lab-favorite]");
  if (!favoriteButton || !labState.currentSession) return;
  const variantId = favoriteButton.dataset.labFavorite;
  const favorites = new Set(labState.currentBoard?.favorites || []);
  if (favorites.has(variantId)) favorites.delete(variantId);
  else favorites.add(variantId);
  try {
    const payload = await request(`/api/lab/rare-style-explorer/sessions/${labState.currentSession.id}/favorites`, {
      method: "POST",
      body: { variant_ids: Array.from(favorites) },
    });
    labState.currentSession = payload.session;
    labState.currentBoard = payload.board;
    renderLabBoard(payload.board);
    updateLabNotice(`已收藏 ${payload.board?.favorites?.length || 0} 张。`, "success");
  } catch (error) {
    updateLabNotice(`收藏失败：${friendlyError(error)}`, "error");
  }
}

async function copyLabPrompt(prompt) {
  if (!prompt) return;
  try {
    if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(prompt);
    else copyTextFallback(prompt);
  } catch (error) {
    copyTextFallback(prompt);
  }
  updateLabNotice("已复制这张图使用的提示词。", "success");
}

function openLabPreview({ labPreview: url, labTitle: title, labPrompt: prompt, labThumbnail, labDisplay }) {
  if (!url || !els.imageLightbox) return;
  openImageLightbox({
    id: "alchemy-lab",
    title: title || "Alchemy Lab",
    url,
    thumbnailUrl: labThumbnail || labDisplay || url,
    previewUrl: labDisplay || labThumbnail || url,
    format: "png",
    meta: "Alchemy Lab",
    promptText: prompt || "",
  });
}

function resetLabExplorer() {
  stopLabPolling();
  if (els.labIdeaInput) els.labIdeaInput.value = "";
  labState.targetCount = 4;
  labState.imagesPerStyle = 1;
  labState.generationIntervalSeconds = labDefaultGenerationIntervalSeconds;
  labState.mode = "minimal";
  labState.styleFamily = "";
  labState.freshness = "high";
  labState.intentDirector = "auto";
  labState.qualityEnhancement = "auto";
  labState.seed = "";
  labState.search = "";
  labState.referenceOpen = true;
  labState.referenceAssets = [];
  labState.referenceRole = "subject_reference";
  labState.referenceStrength = "strong";
  labState.referenceNotes = "";
  labState.referenceUploading = false;
  if (els.labTargetCountInput) els.labTargetCountInput.value = "4";
  if (els.labImagesPerStyleInput) els.labImagesPerStyleInput.value = "1";
  if (els.labIntervalInput) els.labIntervalInput.value = String(labDefaultGenerationIntervalSeconds);
  if (els.labModeInput) els.labModeInput.value = "minimal";
  if (els.labFamilyInput) els.labFamilyInput.value = "";
  if (els.labFreshnessInput) els.labFreshnessInput.value = "high";
  if (els.labIntentDirectorInput) els.labIntentDirectorInput.value = "auto";
  if (els.labQualityEnhancementInput) els.labQualityEnhancementInput.value = "auto";
  if (els.labSeedInput) els.labSeedInput.value = "";
  if (els.labStyleSearchInput) els.labStyleSearchInput.value = "";
  if (els.labReferenceRoleInput) els.labReferenceRoleInput.value = "subject_reference";
  if (els.labReferenceStrengthInput) els.labReferenceStrengthInput.value = "strong";
  if (els.labReferenceNotesInput) els.labReferenceNotesInput.value = "";
  labState.selectedStyleIds = [];
  labState.currentSession = null;
  labState.currentBoard = null;
  labState.loading = false;
  setLabBusy(false);
  renderLabReferenceState();
  renderLabStyles();
  renderLabBoard(null);
  updateLabCountLabel();
  updateLabSessionState("待生成");
  updateLabNotice("输入想法后可自动抽样，也可手选风格生成对比图。", "info");
  renderLabIntentSummary(null);
}

function setLabBusy(isBusy) {
  if (els.labGenerateBtn) {
    if (isBusy) els.labGenerateBtn.disabled = true;
    else updateLabCountLabel();
    els.labGenerateBtn.textContent = isBusy ? "生成中..." : "生成对比";
  }
  if (els.labResetBtn) els.labResetBtn.disabled = isBusy;
}

function updateLabNotice(message, type = "info") {
  if (!els.labNoticeBar) return;
  els.labNoticeBar.textContent = message;
  els.labNoticeBar.className = `notice-bar ${type === "info" ? "" : type}`.trim();
}

function renderLabIntentSummary(intentPlan) {
  if (!els.labIntentSummaryText) return;
  const mode = labState.intentDirector || "auto";
  if (els.labIntentSummaryTitle) els.labIntentSummaryTitle.textContent = mode === "off" ? "纯随机" : "智能判断";
  if (mode === "off" && !intentPlan) {
    els.labIntentSummaryText.textContent = "不调用智能判断收束风格族，按完整风格库随机探索；参考图仍可作为生成输入使用。";
    return;
  }
  const text = labIntentMetaText(publicLabIntentFromPlan(intentPlan));
  els.labIntentSummaryText.textContent = text || "调用智能判断理解文字和参考图用途，优先推荐更匹配的风格族与约束；不会覆盖手动选择的风格。";
}

function updateLabSessionState(label) {
  if (els.labSessionState) els.labSessionState.textContent = label || "待生成";
}

function countLabCards(board, status = "") {
  return (board?.groups || []).reduce((total, group) => {
    return total + (group.cards || []).filter((card) => !status || card.status === status).length;
  }, 0);
}

function labStatusLabel(status) {
  const labels = {
    queued: "排队中",
    running: "生成中",
    completed: "已完成",
    partial_success: "部分完成",
    failed: "失败",
  };
  return labels[status] || "待生成";
}

function labCardStatusLabel(status) {
  const labels = {
    succeeded: "已生成",
    failed: "失败",
    running: "生成中",
    queued: "排队中",
  };
  return labels[status] || status || "-";
}

function labResultCardClass(status) {
  if (status === "succeeded") return "is-ready";
  if (status === "failed") return "is-failed";
  if (status === "running") return "is-running";
  return "is-queued";
}

function labPlaceholderText(card) {
  if (card.status === "running") return "生成中";
  if (card.status === "queued") return "等待串行生成";
  return card.error?.message || "生成失败";
}

function labQualityModeLabel(mode) {
  const labels = {
    auto: "自动",
    off: "关闭",
    balanced: "精修",
    curated: "策展",
  };
  return labels[mode] || mode || "";
}

function labQualityStrategyLabel(strategy) {
  const labels = {
    off: "未增强",
    balanced: "平衡增强",
    curated: "策展增强",
  };
  return labels[strategy] || strategy || "";
}

function labQualityMetaText(quality) {
  if (!quality) return "";
  const mode = labQualityModeLabel(quality.quality_enhancement_mode);
  const strategy = labQualityStrategyLabel(quality.quality_enhancement_strategy);
  const applied = quality.quality_enhancement_applied ? "已精修" : "未改写";
  return [mode ? `质量增强 ${mode}` : "", strategy, applied].filter(Boolean).join(" · ");
}

function labQualityDetailsText(quality) {
  if (!quality) return "";
  const parts = [];
  if (quality.text_hierarchy_applied) parts.push("智能文案层级已规划");
  if (quality.text_hierarchy_summary) parts.push(quality.text_hierarchy_summary);
  if (quality.art_direction_summary) parts.push(quality.art_direction_summary);
  return parts.filter(Boolean).join(" · ");
}

function publicLabIntentFromPlan(plan) {
  if (!plan || typeof plan !== "object") return {};
  if (plan.source === "disabled" || plan.applied === false && plan.source === "disabled") return {};
  const constraints = plan.prompt_constraints && typeof plan.prompt_constraints === "object" ? plan.prompt_constraints : {};
  return {
    summary: plan.user_goal_summary || constraints.director_summary || plan.director_summary || "",
    target_use: plan.target_use || "",
    confidence: plan.confidence || "",
    must_keep: Array.isArray(constraints.must_keep) ? constraints.must_keep : [],
  };
}

function labIntentMetaText(intent) {
  if (!intent || typeof intent !== "object") return "";
  const summary = intent.summary || "";
  const target = labIntentTargetLabel(intent.target_use);
  const confidence = labIntentConfidenceLabel(intent.confidence);
  const mustKeep = Array.isArray(intent.must_keep) && intent.must_keep.length ? `保留 ${intent.must_keep.slice(0, 2).join("、")}` : "";
  return [target ? `智能判断 ${target}` : "智能判断", summary, mustKeep, confidence].filter(Boolean).join(" · ");
}

function labIntentTargetLabel(target) {
  const labels = {
    product: "产品",
    poster: "海报",
    portrait: "人像",
    food: "美食",
    packaging: "包装",
    logo: "标识",
    scene: "场景",
    material: "材质",
    abstract: "抽象",
    image_exploration: "创意探索",
  };
  return labels[target] || "";
}

function labIntentConfidenceLabel(confidence) {
  const labels = { high: "高置信", medium: "中置信", low: "保守判断" };
  return labels[confidence] || "";
}

function hydratePortalHomeLink() {
  if (!els.brandHomeLink) return;
  const configuredUrl =
    typeof window.VEYRA_PORTAL_URL === "string" && window.VEYRA_PORTAL_URL.trim()
      ? window.VEYRA_PORTAL_URL.trim()
      : "";
  const localHostnames = new Set(["127.0.0.1", "localhost", "::1"]);
  const portalUrl = configuredUrl || (localHostnames.has(window.location.hostname) ? localPortalHomeUrl : productionPortalHomeUrl);
  els.brandHomeLink.href = portalUrl;
}

function setActive(activeButton, selector) {
  document.querySelectorAll(selector).forEach((button) => button.classList.remove("active"));
  activeButton.classList.add("active");
}

function setAssetMode(mode) {
  state.assetMode = mode === "advanced" ? "advanced" : "basic";
  if (els.advancedAssetPanel) {
    els.advancedAssetPanel.hidden = false;
  }
  if (els.assetState) {
    els.assetState.textContent = state.assetIds.length ? "高级" : "空";
  }
}

function selectedAssetRolesFromDom() {
  return Array.from(document.querySelectorAll("[data-asset-role]:checked"))
    .map((input) => input.dataset.assetRole)
    .filter(Boolean);
}

function setAdvancedAssetRoles(roles = ["style_reference"]) {
  const selectedRoles = roles.length ? roles : ["style_reference"];
  state.selectedAssetRoles = selectedRoles;
  document.querySelectorAll("[data-asset-role]").forEach((input) => {
    input.checked = selectedRoles.includes(input.dataset.assetRole);
  });
  renderAdvancedAssetRoles();
}

function syncAdvancedAssetRoles() {
  state.selectedAssetRoles = selectedAssetRolesFromDom();
  renderAdvancedAssetRoles();
  renderAssetPanel();
}

function renderAdvancedAssetRoles() {
  const roles = state.selectedAssetRoles.length ? state.selectedAssetRoles : [];
  if (els.assetPlacementField) {
    els.assetPlacementField.hidden = !roles.includes("logo_overlay");
  }
  if (els.assetPreservationInput) {
    if (roles.includes("logo_overlay")) els.assetPreservationInput.value = "exact";
    else if (roles.some((role) => ["subject_reference", "portrait_identity"].includes(role))) els.assetPreservationInput.value = "strict";
    else if (roles.length === 1 && roles.includes("style_reference")) els.assetPreservationInput.value = "loose";
    else els.assetPreservationInput.value = "medium";
  }
}

function primaryAssetRole(roles = state.selectedAssetRoles) {
  const priority = ["logo_overlay", "portrait_identity", "subject_reference", "style_reference", "background_reference", "composition_reference"];
  return priority.find((role) => roles.includes(role)) || roles[0] || "style_reference";
}

function bindSimpleModeControls() {
  document.querySelectorAll("[data-mode-switch]").forEach((button) => {
    if (button.dataset.simpleModeBound === "true") return;
    button.dataset.simpleModeBound = "true";
    button.addEventListener("click", (event) => {
      event.preventDefault();
      applyModeSwitch(button);
    });
    button.addEventListener("keydown", (event) => {
      handleModeSwitchKey(event, button);
    });
  });
  document.querySelectorAll(".mode-switch").forEach((control) => {
    if (control.dataset.modeSwitchFallbackBound === "true") return;
    control.dataset.modeSwitchFallbackBound = "true";
    control.addEventListener("click", (event) => {
      if (event.target.closest("[data-mode-switch]")) return;
      const buttons = Array.from(control.querySelectorAll("[data-mode-switch]"));
      if (!buttons.length) return;
      const rect = control.getBoundingClientRect();
      const target = event.clientX < rect.left + rect.width / 2 ? buttons[0] : buttons[buttons.length - 1];
      applyModeSwitch(target);
    });
  });
  if (els.v1SimpleAssetInput) {
    els.v1SimpleAssetInput.addEventListener("change", () => handleSimpleFileSelection("v1"));
  }
  if (els.v2SimpleAssetInput) {
    els.v2SimpleAssetInput.addEventListener("change", () => handleSimpleFileSelection("v2"));
  }
  if (els.v1SimpleRunBtn) els.v1SimpleRunBtn.addEventListener("click", runV1SimpleMode);
  if (els.v2SimpleRunBtn) els.v2SimpleRunBtn.addEventListener("click", runV2SimpleMode);
  if (els.v1SimpleClearBtn) els.v1SimpleClearBtn.addEventListener("click", () => clearSimpleMode("v1"));
  if (els.v2SimpleClearBtn) els.v2SimpleClearBtn.addEventListener("click", () => clearSimpleMode("v2"));
  setSimpleMode("v1", simpleModeState.v1.mode);
  setSimpleMode("v2", simpleModeState.v2.mode);
  renderSimpleFileList("v1");
  renderSimpleFileList("v2");
  renderV2SimpleCaseSummary("idle");
}

function applyModeSwitch(button) {
  if (!button) return;
  setSimpleMode(button.dataset.modeSwitch, button.dataset.modeValue || "professional");
}

function handleModeSwitchKey(event, button) {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const control = button.closest(".mode-switch");
  if (!control) return;
  const buttons = Array.from(control.querySelectorAll("[data-mode-switch]"));
  const currentIndex = buttons.indexOf(button);
  if (currentIndex < 0) return;
  event.preventDefault();
  let nextIndex = currentIndex;
  if (event.key === "ArrowLeft") nextIndex = Math.max(0, currentIndex - 1);
  if (event.key === "ArrowRight") nextIndex = Math.min(buttons.length - 1, currentIndex + 1);
  if (event.key === "Home") nextIndex = 0;
  if (event.key === "End") nextIndex = buttons.length - 1;
  buttons[nextIndex]?.focus();
  applyModeSwitch(buttons[nextIndex]);
}

function simpleModeEls(version) {
  if (version === "v2") {
    return {
      prompt: els.v2SimplePromptInput,
      input: els.v2SimpleAssetInput,
      summary: els.v2SimpleAssetSummary,
      list: els.v2SimpleFileList,
      notice: els.v2SimpleNotice,
      run: els.v2SimpleRunBtn,
      clear: els.v2SimpleClearBtn,
    };
  }
  return {
    prompt: els.v1SimplePromptInput,
    input: els.v1SimpleAssetInput,
    summary: els.v1SimpleAssetSummary,
    list: els.v1SimpleFileList,
    notice: els.v1SimpleNotice,
    run: els.v1SimpleRunBtn,
    clear: els.v1SimpleClearBtn,
  };
}

function setSimpleMode(version, mode) {
  if (!simpleModeState[version]) return;
  const nextMode = mode === "simple" ? "simple" : "professional";
  simpleModeState[version].mode = nextMode;
  document.querySelectorAll(`[data-mode-root="${version}"]`).forEach((root) => {
    root.dataset.currentMode = nextMode;
  });
  document.querySelectorAll(`[data-simple-panel="${version}"]`).forEach((panel) => {
    panel.hidden = nextMode !== "simple";
  });
  document.querySelectorAll(`[data-mode-switch="${version}"]`).forEach((button) => {
    const active = button.dataset.modeValue === nextMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-checked", String(active));
  });
}

function handleSimpleFileSelection(version) {
  const refs = simpleModeEls(version);
  const files = Array.from(refs.input?.files || []);
  const imageFiles = files.filter(isImageAssetFile);
  if (imageFiles.length !== files.length) {
    updateSimpleNotice(version, "已跳过非图片文件。", "warning");
  }
  if (imageFiles.length) {
    simpleModeState[version].files = [...(simpleModeState[version].files || []), ...imageFiles];
    updateSimpleNotice(version, `已追加 ${imageFiles.length} 张图片，当前共 ${simpleModeState[version].files.length} 张。`, "info");
  } else if (!files.length) {
    updateSimpleNotice(version, "没有选择新图片。", "info");
  } else {
    updateSimpleNotice(version, `未添加有效图片，已保留当前 ${simpleModeState[version].files.length} 张。`, "warning");
  }
  renderSimpleFileList(version);
  if (refs.input) refs.input.value = "";
}

function clearSimpleMode(version) {
  const refs = simpleModeEls(version);
  simpleModeState[version].files = [];
  if (version === "v2") simpleModeState.v2.editSourceFile = null;
  if (refs.prompt) refs.prompt.value = "";
  if (refs.input) refs.input.value = "";
  renderSimpleFileList(version);
  resetSimpleProgress(version);
  if (version === "v2") renderV2SimpleCaseSummary("idle");
  updateSimpleNotice(version, version === "v2" ? "已清空极简模式输入；专业模式设置未变。" : "已清空极简模式输入。", "info");
}

function renderSimpleFileList(version) {
  const refs = simpleModeEls(version);
  const files = simpleModeState[version]?.files || [];
  if (refs.summary) {
    refs.summary.textContent = files.length ? `${files.length} 张图片待使用` : version === "v2" ? "可选，V2 会自动判断用途" : "可选，支持多张图片";
  }
  if (!refs.list) return;
  refs.list.innerHTML = "";
  refs.list.classList.toggle("empty-simple-list", !files.length);
  if (!files.length) {
    refs.list.textContent = "未上传图片";
    return;
  }
  files.slice(0, 6).forEach((file, index) => {
    const row = document.createElement("div");
    row.className = "simple-file-row";
    const title = document.createElement("strong");
    title.textContent = `${index + 1}. ${file.name}`;
    const meta = document.createElement("span");
    meta.textContent = simpleFileSize(file.size);
    row.append(title, meta);
    if (version === "v2") {
      const selected = simpleModeState.v2.editSourceFile === file;
      appendV2EditSourceButton(row, selected, () => {
        simpleModeState.v2.editSourceFile = selected ? null : file;
        renderSimpleFileList("v2");
      });
    }
    refs.list.appendChild(row);
  });
}

function appendV2EditSourceButton(row, selected, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button compact ghost";
  button.textContent = selected ? "原图已选" : "设为原图";
  button.setAttribute("aria-pressed", String(selected));
  button.addEventListener("click", onClick);
  row.appendChild(button);
}

function updateSimpleNotice(version, message, type = "info") {
  const refs = simpleModeEls(version);
  if (!refs.notice) return;
  refs.notice.textContent = message;
  refs.notice.className = `notice-bar simple-notice ${type}`.trim();
}

function progressElapsedLabel(startedAt) {
  if (!startedAt) return "";
  const seconds = Math.max(0, Math.round((Date.now() - startedAt) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ${seconds % 60}s`;
}

function renderRunProgress({ panel, title, elapsed, fill, steps, detail }, stageList, stageKey, detailText, startedAt, { failed = false } = {}) {
  if (!panel) return;
  const activeKey = stageList.some((stage) => stage.key === stageKey) ? stageKey : stageList[0]?.key;
  const stage = stageList.find((item) => item.key === activeKey) || stageList[0];
  const activeIndex = Math.max(0, stageList.findIndex((item) => item.key === activeKey));
  panel.hidden = false;
  if (title) title.textContent = stage?.label || "处理中";
  if (elapsed) elapsed.textContent = progressElapsedLabel(startedAt) ? `已用 ${progressElapsedLabel(startedAt)}` : "刚开始";
  if (fill) fill.style.width = `${stage?.percent || 0}%`;
  if (detail) detail.textContent = detailText || stage?.label || "正在处理。";
  if (!steps) return;
  steps.innerHTML = "";
  stageList.forEach((item, index) => {
    const step = document.createElement("span");
    step.className = "run-progress-step";
    if (index < activeIndex) step.classList.add("done");
    if (index === activeIndex) step.classList.add(failed ? "failed" : "active");
    step.textContent = item.label;
    steps.appendChild(step);
  });
}

function simpleProgressEls(version) {
  if (version === "v2") {
    return {
      panel: els.v2SimpleProgressPanel,
      title: els.v2SimpleProgressTitle,
      elapsed: els.v2SimpleProgressElapsed,
      fill: els.v2SimpleProgressFill,
      steps: els.v2SimpleProgressSteps,
      detail: els.v2SimpleProgressDetail,
    };
  }
  return {
    panel: els.v1SimpleProgressPanel,
    title: els.v1SimpleProgressTitle,
    elapsed: els.v1SimpleProgressElapsed,
    fill: els.v1SimpleProgressFill,
    steps: els.v1SimpleProgressSteps,
    detail: els.v1SimpleProgressDetail,
  };
}

function simpleProgressStages(version) {
  return version === "v2" ? v2ProgressStages : v1ProgressStages;
}

function startSimpleProgress(version, stageKey, detailText) {
  const progress = simpleModeState[version];
  if (!progress) return;
  clearSimpleProgressTimer(version);
  progress.progressStartedAt = Date.now();
  setSimpleProgress(version, stageKey, detailText);
  progress.progressTimer = window.setInterval(() => renderSimpleProgress(version), 1000);
}

function setSimpleProgress(version, stageKey, detailText, { type = "info" } = {}) {
  const progress = simpleModeState[version];
  if (!progress) return;
  progress.progressStageKey = stageKey;
  progress.progressDetail = detailText || "";
  progress.progressType = type;
  renderSimpleProgress(version);
}

function renderSimpleProgress(version) {
  const progress = simpleModeState[version];
  if (!progress) return;
  renderRunProgress(
    simpleProgressEls(version),
    simpleProgressStages(version),
    progress.progressStageKey,
    progress.progressDetail,
    progress.progressStartedAt,
    { failed: progress.progressType === "error" || progress.progressStageKey === "failed" }
  );
}

function finishSimpleProgress(version, stageKey, detailText, type = "success") {
  setSimpleProgress(version, stageKey, detailText, { type });
  clearSimpleProgressTimer(version);
}

function clearSimpleProgressTimer(version) {
  const progress = simpleModeState[version];
  if (!progress?.progressTimer) return;
  window.clearInterval(progress.progressTimer);
  progress.progressTimer = null;
}

function resetSimpleProgress(version) {
  clearSimpleProgressTimer(version);
  const progress = simpleModeState[version];
  if (progress) {
    progress.progressStartedAt = null;
    progress.progressStageKey = version === "v2" ? "queued" : "preparing";
    progress.progressDetail = "";
    progress.progressType = "info";
  }
  const refs = simpleProgressEls(version);
  if (refs.panel) refs.panel.hidden = true;
}

function updateSimpleProgressFromV1Job(version, job, { actionLabel = "生成" } = {}) {
  const status = job?.status || "queued";
  const stageKey = v1JobStatusStageMap[status] || "generating";
  const outputs = Array.isArray(job?.outputs) ? job.outputs.length : 0;
  let detail = `${actionLabel}任务正在处理。`;
  if (stageKey === "queued") detail = `${actionLabel}任务已提交，正在等待模型接手。`;
  if (stageKey === "generating") detail = `模型正在出图，已返回 ${outputs} 张。`;
  if (stageKey === "postprocessing") detail = outputs ? `已得到 ${outputs} 张，正在整理结果。` : "正在整理生成结果。";
  if (stageKey === "ready") detail = `完成，共得到 ${outputs} 张输出。`;
  if (stageKey === "failed") detail = jobErrorMessage(job);
  setSimpleProgress(version, stageKey, detail, { type: stageKey === "failed" ? "error" : stageKey === "ready" ? "success" : "info" });
}

function updateSimpleProgressFromV2Run(run) {
  const statusStage = v2StatusStageMap[run?.status] || "planning";
  const stageKey = refineV2ProgressStage(statusStage, run);
  const detail = v2ProgressDetailForRun(stageKey, run);
  setSimpleProgress("v2", stageKey, detail, { type: v2ProgressTypeForRun(run) });
  if (stageKey === "retrieving_cases" || (run?.selected_cases || []).length) {
    renderV2SimpleCaseSummary("matching", run?.selected_cases || []);
  }
}

function renderV2SimpleCaseSummary(state = "idle", cases = []) {
  const target = els.v2SimpleCaseSummary;
  if (!target) return;
  const selectedCases = Array.isArray(cases) ? cases.filter(Boolean) : [];
  const previewCases = selectedCases.slice(0, 3);
  const className = state === "matching" ? "matching" : selectedCases.length ? "selected" : "idle";
  const title =
    state === "matching"
      ? "正在匹配案例库"
      : selectedCases.length
        ? `已参考 ${selectedCases.length} 个案例`
        : "自动匹配案例库";
  const detail =
    state === "matching"
      ? "思考模型会从案例库提炼视觉结构，再结合你的需求生成。"
      : selectedCases.length
        ? "案例库已参与本次视觉策略。"
        : "无需手选案例，生成时自动选择视觉参考。";
  const chips = previewCases
    .map((item) => item.title || item.name || item.category || "视觉参考")
    .filter(Boolean)
    .map((label) => `<span class="simple-case-chip">${escapeHtml(label)}</span>`)
    .join("");
  target.className = `simple-case-summary ${className}`.trim();
  target.innerHTML = `
    <div class="simple-case-summary-main">
      <span>案例库</span>
      <strong>${escapeHtml(title)}</strong>
    </div>
    <p>${escapeHtml(detail)}</p>
    ${chips ? `<div class="simple-case-chips">${chips}</div>` : ""}
  `;
}

function v2SimpleRunStatusLabel(status) {
  const labels = {
    queued: "排队中",
    running: "运行中",
    completed: "已完成",
    failed: "失败",
    cancelled: "已取消",
    blocked_by_policy: "策略阻止",
    waiting_for_user: "等待处理",
  };
  return labels[status] || status || "未知状态";
}

function setSimpleRunning(version, running) {
  const refs = simpleModeEls(version);
  simpleModeState[version].running = running;
  if (refs.run) {
    refs.run.disabled = running;
    refs.run.textContent = running ? "生成中..." : "一键生成";
  }
  if (refs.clear) refs.clear.disabled = running;
}

function simpleFileSize(size) {
  if (!Number.isFinite(size) || size <= 0) return "-";
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function simplePromptOrFallback(version, prompt, files) {
  const clean = String(prompt || "").trim();
  if (clean) return clean;
  if (!files.length) return "";
  return version === "v2"
    ? "基于上传的参考图片生成一张高质量视觉图，保持核心主体和风格一致，并由 V2 Agent 自动选择合适案例与表现方式。"
    : "基于上传的参考图片生成一张高质量视觉图，保持核心主体和风格一致。";
}

function inferSimpleAssetRoles(prompt) {
  const text = String(prompt || "").toLowerCase();
  const roles = [];
  if (/(logo|标志|商标|品牌|字标)/i.test(text)) roles.push("logo_reference");
  if (/(人脸|头像|肖像|脸|人物|模特|portrait|face|person|model)/i.test(text)) roles.push("face_reference");
  if (/(产品|瓶|包装|主体|主角|商品|product|subject|bottle|package)/i.test(text)) roles.push("subject_reference");
  if (/(背景|场景|环境|background|scene)/i.test(text)) roles.push("background_reference");
  if (/(构图|版式|布局|海报|composition|layout|poster)/i.test(text)) roles.push("composition_reference");
  if (simplePromptUsesReferenceAsPrototype(text)) roles.push("subject_reference", "composition_reference", "style_reference");
  if (!roles.length) roles.push("style_reference");
  return Array.from(new Set(roles));
}

function simplePromptUsesReferenceAsPrototype(prompt) {
  return /((以|按|基于|根据|参考|照着|用).{0,12}(这张图|上传图|参考图|原图|图片|素材|reference image|uploaded image).{0,16}(原型|基础|模板|蓝本|参考|改|生成|制作|做)|(这张图|上传图|参考图|原图|图片|素材|reference image|uploaded image).{0,16}(为原型|为基础|作模板|做模板|继续|改成|生成))/i.test(String(prompt || ""));
}

function mapV2RoleToV1Role(role) {
  const map = {
    logo_reference: "logo_overlay",
    face_reference: "portrait_identity",
    subject_reference: "subject_reference",
    background_reference: "background_reference",
    composition_reference: "composition_reference",
    style_reference: "style_reference",
  };
  return map[role] || "style_reference";
}

function setCheckedByDataset(selector, datasetKey, values) {
  const selected = new Set(values.filter(Boolean));
  document.querySelectorAll(selector).forEach((input) => {
    input.checked = selected.has(input.dataset[datasetKey]);
  });
}

function snapshotInput(input) {
  return input ? input.value : "";
}

function restoreInput(input, value) {
  if (input) input.value = value;
}

function snapshotPreview(preview, label) {
  return preview
    ? {
        className: preview.className,
        backgroundImage: preview.style.backgroundImage || "",
        label: window.AlchemyLocale?.sourceText(label) ?? label?.textContent ?? "",
      }
    : null;
}

function restorePreview(preview, label, snapshot) {
  if (!preview || !snapshot) return;
  preview.className = snapshot.className || preview.className;
  preview.style.backgroundImage = snapshot.backgroundImage || "";
  if (label) label.textContent = snapshot.label || "";
}

function setSimpleV1Defaults(assetRoles, prompt = "") {
  restoreInput(els.promptInput, snapshotInput(els.v1SimplePromptInput));
  els.countInput.value = "1";
  els.countValue.textContent = "1";
  setSize("");
  setFormat("png");
  setQuality("high");
  setIntensity("balanced");
  setAdvancedAssetRoles(assetRoles);
  if (els.assetStrengthInput) {
    els.assetStrengthInput.value = "70";
    els.assetStrengthValue.textContent = "70%";
  }
  if (els.assetPreservationInput) {
    els.assetPreservationInput.value = assetRoles.some((role) => ["logo_overlay", "portrait_identity", "subject_reference"].includes(role)) ? "strict" : "medium";
  }
  if (els.assetIntentNotesInput) {
    const prototypeNote = simplePromptUsesReferenceAsPrototype(prompt)
      ? "用户把上传图作为原型/模板参考；只改变用户明确要求改变的部分，默认保留参考图中的可见主体、文字、标识、包装、界面和场景信息。"
      : "极简模式自动判断素材用途；请以用户一句话需求为准，不要擅自移除参考图中的有效信息。";
    els.assetIntentNotesInput.value = prototypeNote;
  }
}

function restoreV1Context(snapshot) {
  restoreInput(els.promptInput, snapshot.prompt);
  restoreInput(els.countInput, snapshot.count);
  els.countValue.textContent = snapshot.count;
  setSize(snapshot.size);
  setFormat(snapshot.format);
  setQuality(snapshot.quality);
  setIntensity(snapshot.intensity);
  state.assets = snapshot.assets;
  state.assetIds = snapshot.assetIds;
  state.assetMode = snapshot.assetMode;
  setAdvancedAssetRoles(snapshot.roles);
  if (els.assetStrengthInput) {
    els.assetStrengthInput.value = snapshot.assetStrength;
    els.assetStrengthValue.textContent = `${snapshot.assetStrength}%`;
  }
  restoreInput(els.assetPreservationInput, snapshot.assetPreservation);
  restoreInput(els.assetIntentNotesInput, snapshot.assetNotes);
  restorePreview(els.assetPreview, els.assetPreviewLabel, snapshot.assetPreview);
  renderAssetPanel();
}

function snapshotV1Context() {
  return {
    prompt: snapshotInput(els.promptInput),
    count: snapshotInput(els.countInput) || "1",
    size: state.selectedSize,
    format: state.selectedFormat,
    quality: state.selectedQuality,
    intensity: state.selectedIntensity,
    assets: [...state.assets],
    assetIds: [...state.assetIds],
    assetMode: state.assetMode,
    roles: [...state.selectedAssetRoles],
    assetStrength: snapshotInput(els.assetStrengthInput) || "65",
    assetPreservation: snapshotInput(els.assetPreservationInput),
    assetNotes: snapshotInput(els.assetIntentNotesInput),
    assetPreview: snapshotPreview(els.assetPreview, els.assetPreviewLabel),
  };
}

async function runV1SimpleMode() {
  if (globalThis.AlchemyReceipts?.original?.("v1")) {
    globalThis.AlchemyReceipts.renderOriginals();
    return;
  }
  const files = Array.from(simpleModeState.v1.files || []);
  const prompt = simplePromptOrFallback("v1", els.v1SimplePromptInput?.value || "", files);
  if (!prompt) {
    updateSimpleNotice("v1", "请先输入一句需求，或上传参考图。", "warning");
    els.v1SimplePromptInput?.focus();
    return;
  }
  const roles = inferSimpleAssetRoles(prompt).map(mapV2RoleToV1Role);
  const consent = files.length ? AlchemyAssetConsent.confirmUse(files.length, roles) : null;
  if (files.length && !consent) return;
  setSimpleRunning("v1", true);
  startSimpleProgress("v1", "preparing", "正在理解一句话需求并套用 V1 默认参数。");
  updateSimpleNotice("v1", "正在准备 V1 极简生成。", "info");
  const snapshot = snapshotV1Context();
  try {
    setSimpleV1Defaults(roles, prompt);
    els.promptInput.value = prompt;
    const uploaded = [];
    for (const file of files) {
      setSimpleProgress("v1", "assets", `正在上传参考图 ${uploaded.length + 1}/${files.length}。`);
      uploaded.push(await uploadV1AssetFile(file, consent, primaryAssetRole(roles)));
      updateSimpleNotice("v1", `已上传 ${uploaded.length}/${files.length} 张参考图。`, "info");
    }
    state.assets = uploaded;
    state.assetIds = uploaded.map((asset) => asset.asset_id);
    state.assetMode = uploaded.length ? "advanced" : "basic";
    renderAssetPanel();
    updateSimpleNotice("v1", "已交给 V1 生成链路。", "info");
    setSimpleProgress("v1", "submitting", "正在提交给 V1 生图链路。");
    const completedJob = await generateImage({
      progressTarget: "simple-v1",
      imageRequestOverrides: { count: 1, quality: "high", workIntensity: "balanced", outputFormat: "png", size: "" },
      onJobUpdate: (job) => updateSimpleProgressFromV1Job("v1", job, { actionLabel: "生成" }),
    });
    if (v1ImageJobReady(completedJob)) {
      finishSimpleProgress("v1", "ready", `V1 已完成，共得到 ${completedJob.outputs.length} 张输出。`);
      updateSimpleNotice("v1", "V1 已完成，请查看结果区。", "success");
    } else if (v1ImageJobDeferred(completedJob)) {
      const message = v1ImageJobDeferredMessage(completedJob, "生成");
      finishSimpleProgress("v1", "generating", message, "warning");
      updateSimpleNotice("v1", message, "warning");
    } else if (completedJob) {
      finishSimpleProgress("v1", "failed", `V1 未完成：${jobErrorMessage(completedJob)}`, "error");
      updateSimpleNotice("v1", `V1 未完成：${jobErrorMessage(completedJob)}`, "error");
    } else {
      const pending = globalThis.AlchemyReceipts?.original?.("v1");
      const message = pending ? (document.documentElement.lang.startsWith("en") ? "Check your previous submission." : "上次提交待确认，请先查询原任务。") : "V1 生成链路未返回结果，请查看页面提示。";
      finishSimpleProgress("v1", pending ? "generating" : "failed", message, pending ? "warning" : "error");
      updateSimpleNotice("v1", message, pending ? "warning" : "error");
    }
  } catch (error) {
    finishSimpleProgress("v1", "failed", `V1 极简生成失败：${friendlyError(error)}`, "error");
    updateSimpleNotice("v1", `V1 极简生成失败：${friendlyError(error)}`, "error");
  } finally {
    restoreV1Context(snapshot);
    setSimpleRunning("v1", false);
  }
}

function snapshotV2Context() {
  return {
    prompt: snapshotInput(els.v2PromptInput),
    count: snapshotInput(els.v2CountInput) || "1",
    ratio: v2State.selectedRatio,
    transformMode: v2PromptTransformMode(),
    uploadedAssets: [...v2State.uploadedAssets],
    failedAssetUploads: v2State.failedAssetUploads,
    editSourceAssetId: v2State.editSourceAssetId,
    selectedTemplateId: v2State.selectedTemplateId,
    selectedTemplateDetail: v2State.selectedTemplateDetail,
    favoriteReferenceItem: v2State.favoriteReferenceItem,
    favoriteReferenceAsset: v2State.favoriteReferenceAsset,
    subject: snapshotInput(els.v2SubjectInput),
    style: snapshotInput(els.v2StyleInput),
    useCase: snapshotInput(els.v2UseCaseInput),
    assetStrength: snapshotInput(els.v2AssetStrengthInput) || "strong",
    assetNotes: snapshotInput(els.v2AssetNotesInput),
    roles: v2SelectedAssetRoles(),
    assetPreview: snapshotPreview(els.v2AssetPreview, els.v2AssetPreviewLabel),
  };
}

function restoreV2Context(snapshot) {
  restoreInput(els.v2PromptInput, snapshot.prompt);
  restoreInput(els.v2CountInput, snapshot.count);
  if (els.v2CountValue) els.v2CountValue.textContent = snapshot.count;
  v2State.selectedRatio = snapshot.ratio;
  hydrateV2AspectButtons();
  document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
    const active = (button.dataset.v2Ratio || "") === (snapshot.ratio || "");
    button.classList.toggle("active", active);
  });
  setV2PromptTransformMode(snapshot.transformMode);
  v2State.uploadedAssets = snapshot.uploadedAssets;
  v2State.failedAssetUploads = snapshot.failedAssetUploads;
  v2State.editSourceAssetId = snapshot.editSourceAssetId;
  v2State.selectedTemplateId = snapshot.selectedTemplateId;
  v2State.selectedTemplateDetail = snapshot.selectedTemplateDetail;
  v2State.favoriteReferenceItem = snapshot.favoriteReferenceItem;
  v2State.favoriteReferenceAsset = snapshot.favoriteReferenceAsset;
  restoreInput(els.v2SubjectInput, snapshot.subject);
  restoreInput(els.v2StyleInput, snapshot.style);
  restoreInput(els.v2UseCaseInput, snapshot.useCase);
  restoreInput(els.v2AssetStrengthInput, snapshot.assetStrength);
  restoreInput(els.v2AssetNotesInput, snapshot.assetNotes);
  setCheckedByDataset("[data-v2-asset-role]", "v2AssetRole", snapshot.roles);
  els.v2SelectedTemplateLabel.textContent = snapshot.selectedTemplateId
    ? `模板：${findV2TemplateInCache(snapshot.selectedTemplateId)?.title || snapshot.selectedTemplateId}`
    : "未选择模板";
  restorePreview(els.v2AssetPreview, els.v2AssetPreviewLabel, snapshot.assetPreview);
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
  updateV2FavoriteReferenceLabel();
}

async function runV2SimpleMode() {
  if (v2State.submitting || simpleModeState.v2.running) return;
  const token = globalThis.getVeyraToken?.();
  const receiptOnly = globalThis.AlchemyReceipts?.pending("v2", getVeyraToken);
  const files = simpleModeState.v2.files || [];
  const prompt = receiptOnly ? "" : simplePromptOrFallback("v2", els.v2SimplePromptInput?.value || "", files);
  if (!receiptOnly && !prompt) {
    updateSimpleNotice("v2", "请先输入一句需求，或上传参考图。", "warning");
    els.v2SimplePromptInput?.focus();
    return;
  }
  setSimpleRunning("v2", true);
  const preparing = receiptOnly ? "正在找回原任务的提交回执，请稍候。" : "正在整理需求，准备提交给 V2 Agent。";
  startSimpleProgress("v2", "queued", preparing);
  updateSimpleNotice("v2", preparing, "info");
  let snapshot;
  try {
    if (!receiptOnly) {
      renderV2SimpleCaseSummary("matching");
      // Only a new action may replace the professional form or upload assets.
      while (v2State.pendingAssetUploads.size) {
        await Promise.allSettled(v2State.pendingAssetUploads);
      }
      snapshot = snapshotV2Context();
      const sourceFile = simpleModeState.v2.editSourceFile;
      v2State.failedAssetUploads = new Map();
      v2State.editSourceAssetId = null;
      const roles = inferSimpleAssetRoles(prompt);
      els.v2PromptInput.value = prompt;
      els.v2CountInput.value = "1";
      els.v2CountValue.textContent = "1";
      v2State.selectedRatio = "";
      document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
        button.classList.toggle("active", (button.dataset.v2Ratio || "") === "");
      });
      setV2PromptTransformMode("auto");
      v2State.selectedTemplateId = null;
      v2State.selectedTemplateDetail = null;
      v2State.favoriteReferenceItem = null;
      v2State.favoriteReferenceAsset = null;
      restoreInput(els.v2SubjectInput, "");
      restoreInput(els.v2StyleInput, "");
      restoreInput(els.v2UseCaseInput, "");
      setCheckedByDataset("[data-v2-asset-role]", "v2AssetRole", roles);
      if (els.v2AssetStrengthInput) els.v2AssetStrengthInput.value = "strong";
      if (els.v2AssetNotesInput) els.v2AssetNotesInput.value = "极简模式自动判断素材用途；请以用户一句话需求为准。";
      const uploaded = [];
      const primaryRole = roles[0] || "style_reference";
      for (const file of files) {
        setSimpleProgress("v2", "planning", `正在上传并理解素材 ${uploaded.length + 1}/${files.length}。`);
        const asset = await uploadV2AssetFile(file, { role: primaryRole, strength: "strong" });
        uploaded.push(asset);
        if (file === sourceFile) v2State.editSourceAssetId = asset.asset_id;
        updateSimpleNotice("v2", `已上传 ${uploaded.length}/${files.length} 张参考图。`, "info");
      }
      v2State.uploadedAssets = uploaded.map((asset) => ({ ...asset, roles, constraint_strength: "strong" }));
      els.v2SelectedTemplateLabel.textContent = "未选择模板";
      updateV2FavoriteReferenceLabel();
      renderV2Templates(v2State.visibleTemplates);
      renderV2AssetPanel();
      updateSimpleNotice("v2", "已交给 V2 Agent 极简链路，正在提炼案例参考。", "info");
      setSimpleProgress("v2", "retrieving_cases", "正在匹配案例库并提炼可复用视觉结构。");
    }
    if (token !== globalThis.getVeyraToken?.()) throw new Error("Account changed. Check the original account’s history.");
    let pauseMessage;
    const run = await runV2Creative({
      onPollPaused: message => { pauseMessage = message; },
      progressTarget: "simple-v2",
      onRunUpdate: updateSimpleProgressFromV2Run,
    });
    renderV2SimpleCaseSummary(run ? "selected" : "idle", run?.selected_cases || []);
    if (pauseMessage) {
      finishSimpleProgress("v2", "queued", pauseMessage, "warning");
      updateSimpleNotice("v2", pauseMessage, "warning");
    } else if (run?.status === "completed") {
      const notice = v2RunNotice(run);
      finishSimpleProgress("v2", "completed", notice.message, notice.type);
      updateSimpleNotice("v2", notice.message, notice.type);
    } else if (run) {
      const notice = v2RunNotice(run);
      finishSimpleProgress("v2", v2StatusStageMap[run.status] || "failed", notice.message, notice.type);
      updateSimpleNotice("v2", notice.message, notice.type);
    } else if (globalThis.AlchemyReceipts?.pending("v2", getVeyraToken)) {
      const message = "上次提交待确认，查询不会再次扣费。";
      finishSimpleProgress("v2", "queued", message, "warning");
      updateSimpleNotice("v2", message, "warning");
    } else {
      finishSimpleProgress("v2", "failed", "V2 Agent 未完成，请查看结果区错误提示。", "error");
      updateSimpleNotice("v2", "V2 Agent 未完成，请查看结果区错误提示。", "error");
    }
  } catch (error) {
    finishSimpleProgress("v2", "failed", `V2 极简生成失败：${friendlyError(error)}`, "error");
    updateSimpleNotice("v2", `V2 极简生成失败：${friendlyError(error)}`, "error");
  } finally {
    if (snapshot) restoreV2Context(snapshot);
    setSimpleRunning("v2", false);
  }
}

function assetRolePriority(role) {
  if (role === "logo_overlay") return 100;
  if (role === "portrait_identity" || role === "subject_reference") return 90;
  if (role === "style_reference") return 80;
  return 70;
}

function setSize(size) {
  const button = document.querySelector(`[data-size="${size}"]`);
  if (!button) return;
  setActive(button, "[data-size]");
  state.selectedSize = size;
}

function setFormat(format) {
  const button = document.querySelector(`[data-format="${format}"]`);
  if (!button) return;
  setActive(button, "[data-format]");
  state.selectedFormat = format;
}

function setQuality(quality) {
  const button = document.querySelector(`[data-quality="${quality}"]`);
  if (!button) return;
  setActive(button, "[data-quality]");
  state.selectedQuality = quality;
  els.qualityValue.textContent = qualityMap[quality] || quality;
}

function setIntensity(value) {
  const button = document.querySelector(`[data-intensity="${value}"]`);
  if (!button) return;
  setActive(button, "[data-intensity]");
  state.selectedIntensity = value;
  els.intensityValue.textContent = intensityMap[value].label;
}

function setImageProvider(provider, { persist = false } = {}) {
  const requested = ["openai_gpt_image", "doubao_image", "gemini_image"].includes(provider) ? provider : "openai_gpt_image";
  if (isGeminiImageTemporarilyDisabled(requested)) {
    showNotice(geminiImageUnavailableReason, "warning");
  } else if (["openai_gpt_image", "doubao_image", "gemini_image"].includes(requested) && !isImageProviderUsable(requested)) {
    showNotice(`${providerLabel(requested)} API 尚未配置；该通道需要独立 Key，不会复用其他模型 Key。`, "warning");
  } else {
    state.selectedProvider = requested;
  }
  document.querySelectorAll("[data-image-provider]").forEach((button) => {
    button.classList.toggle("active", button.dataset.imageProvider === state.selectedProvider);
  });
  els.imageActiveLabel.textContent = `${providerShortLabel(state.selectedProvider)} 已选`;
  if (persist) scheduleProviderSettingsSync({ immediate: true });
}

function firstUsableImageProvider(candidates = ["openai_gpt_image", "doubao_image", "gemini_image"]) {
  return candidates.find((provider) => isImageProviderUsable(provider)) || "";
}

function setThinkingProvider(provider, { persist = false } = {}) {
  state.selectedLlmProvider = normalizeThinkingProvider(provider);
  document.querySelectorAll("[data-llm-provider]").forEach((button) => {
    button.classList.toggle("active", button.dataset.llmProvider === state.selectedLlmProvider);
  });
  els.thinkingActiveLabel.textContent = `${thinkingProviderLabel(state.selectedLlmProvider)} 优先`;
  if (persist) scheduleProviderSettingsSync({ immediate: true });
}

function bindProviderAutosave() {
  [
    els.openaiBaseUrlInput,
    els.llmGatewayBaseUrlInput,
    els.geminiImageBaseUrlInput,
    els.openaiImageModelInput,
    els.doubaoImageModelInput,
    els.doubaoImageBaseUrlInput,
    els.geminiImageModelInput,
    els.openaiLlmModelInput,
    els.agentLlmModelInput,
  ].forEach((input) => {
    if (!input) return;
    input.addEventListener("input", () => scheduleProviderSettingsSync());
    input.addEventListener("change", () => scheduleProviderSettingsSync({ immediate: true }));
  });

  [els.openaiApiKeyInput, els.doubaoImageApiKeyInput, els.geminiImageApiKeyInput, els.llmGatewayApiKeyInput].forEach((input) => {
    if (!input) return;
    input.addEventListener("input", () => scheduleProviderSettingsSync({ delay: 900 }));
    input.addEventListener("change", () => scheduleProviderSettingsSync({ immediate: true }));
  });
}

function scheduleProviderSettingsSync({ immediate = false, delay = 650 } = {}) {
  providerChangeVersion += 1;
  const version = providerChangeVersion;
  window.clearTimeout(providerSaveTimer);
  els.providerState.textContent = "应用中";
  providerSaveTimer = window.setTimeout(() => {
    providerSaveTimer = null;
    syncProviderSettings({ silent: false, version }).catch(() => null);
  }, immediate ? 0 : delay);
}

function openSampleGuide() {
  els.samplePromptPreview.textContent = coffeeSamplePrompt;
  els.sampleGuideModal.hidden = false;
  document.body.classList.add("modal-open");
  els.closeSampleGuideBtn.focus();
}

function closeSampleGuide() {
  els.sampleGuideModal.hidden = true;
  document.body.classList.remove("modal-open");
  els.smokeBtn.focus();
}

async function applyCoffeeSample({ generate }) {
  closeSampleGuide();
  switchTab("image");
  els.promptInput.value = coffeeSamplePrompt;
  els.countInput.value = coffeeSampleCount;
  els.countValue.textContent = coffeeSampleCount;
  setSize("1024x1536");
  setFormat("png");
  setQuality("high");
  setIntensity("balanced");
  showNotice("咖啡海报示例已载入工作台。", "success");
  showGlobalToast(generate ? "示例已载入，开始生成。" : "示例已载入。");
  els.promptInput.scrollIntoView({ behavior: "smooth", block: "center" });
  if (generate) {
    await generateImage();
  }
}

async function createSession({ announce = true } = {}) {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  const session = await request("/v1/sessions", {
    method: "POST",
    body: {
      project_id: "frontend_project",
      title: "Verya Alchemy",
      orchestration_mode: "runtime_first",
    },
  });
  if (token !== getVeyraToken() || authEpoch !== (state.historyAuthEpoch || 0)) return null;
  state.sessionId = session.id;
  state.assetIds = [];
  state.assets = [];
  state.currentJob = null;
  state.selectedOutputId = null;
  state.selectedRevisionSource = null;
  els.sessionLabel.textContent = session.id;
  els.gallery.innerHTML = "";
  els.gallery.classList.remove("loading");
  els.gallery.classList.add("empty-gallery");
  els.assetName.textContent = "支持多图，单次最多 6 张";
  els.assetState.textContent = "空";
  els.assetInput.value = "";
  setAssetMode("basic");
  setAdvancedAssetRoles(["style_reference"]);
  if (els.assetIntentNotesInput) els.assetIntentNotesInput.value = "";
  resetAssetPreview();
  renderAssetPanel();
  els.revisionInput.value = "";
  clearRevisionSelection({ keepNotice: true });
  setStatus("待命", 0, "-");
  showNotice("会话已准备好。", "success");
  if (announce) {
    showGlobalToast(`新会话已创建：${session.id}`);
  }
  toggleBusy(false);
  renderEvents([]);
  return session;
}

async function startNewSession() {
  const originalText = globalThis.AlchemyLocale?.sourceText(els.newSessionBtn) ?? els.newSessionBtn.textContent;
  els.newSessionBtn.disabled = true;
  els.newSessionBtn.textContent = "创建中";
  showGlobalToast("正在创建新会话。");
  try {
    if (activeTabName === "v2") {
      resetV2Session();
      switchTab("v2");
      els.v2PromptInput?.focus();
    } else {
      await createSession();
      switchTab("image");
      els.promptInput.value = "";
      els.countInput.value = defaultImageCount;
      els.countValue.textContent = defaultImageCount;
      setSize("");
      setFormat("png");
      setQuality("high");
      els.promptInput.focus();
    }
  } catch (error) {
    showNotice(`新会话创建失败：${friendlyError(error)}`, "error");
    showGlobalToast("新会话创建失败。", "error");
  } finally {
    els.newSessionBtn.disabled = false;
    els.newSessionBtn.textContent = originalText;
  }
}

function resetV2Session() {
  v2State.selectedTemplateId = null;
  v2State.selectedTemplateDetail = null;
  v2State.templateAutoFields = { subject: "", style: "", useCase: "" };
  v2State.selectedRatio = "";
  v2State.uploadedAssets = [];
  clearV2FavoriteReference({ keepNotice: true });
  v2State.currentRun = null;
  resetV2Progress();
  if (els.v2PromptInput) els.v2PromptInput.value = "";
  if (els.v2SubjectInput) els.v2SubjectInput.value = "";
  if (els.v2StyleInput) els.v2StyleInput.value = "";
  if (els.v2UseCaseInput) els.v2UseCaseInput.value = "";
  if (els.v2CountInput) els.v2CountInput.value = defaultImageCount;
  if (els.v2CountValue) els.v2CountValue.textContent = defaultImageCount;
  const defaultRatioButton = document.querySelector('[data-v2-ratio=""]');
  if (defaultRatioButton) setActive(defaultRatioButton, "[data-v2-ratio]");
  if (els.v2SelectedTemplateLabel) els.v2SelectedTemplateLabel.textContent = "未选择模板";
  clearV2Asset({ keepNotice: true });
  clearV2RunResult();
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
  renderHeroHistory(v2State.history, { source: "v2" });
  updateV2Notice("V2.0 新会话已准备好。", "success");
  showGlobalToast("V2.0 新会话已创建。");
}

async function loadProviders() {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  const [providers, runtime] = await Promise.all([
    request("/v1/providers"),
    request("/v1/runtime/provider-settings"),
  ]);
  if (token !== getVeyraToken() || authEpoch !== (state.historyAuthEpoch || 0)) return;
  state.providerSettings = runtime;
  state.imageProviderCapabilities = Object.fromEntries((providers.image || []).map((provider) => [provider.provider, provider]));
  state.selectedProvider = safeImageProviderPreference(runtime.default_image_provider || "openai_gpt_image");
  state.selectedLlmProvider = normalizeThinkingProvider(runtime.default_llm_provider || "openai");
  state.selectedIntensity = runtime.image_work_intensity || "balanced";
  els.openaiImageModelInput.value = runtime.openai_image_model || "gpt-image-2";
  els.doubaoImageModelInput.value = runtime.doubao_image_model || "doubao-seedream-4-0-250828";
  els.geminiImageModelInput.value = runtime.gemini_image_model || "gemini-3-pro-image-preview";
  els.openaiLlmModelInput.value = runtime.backup_llm_model || "claude-sonnet-5-5";
  els.agentLlmModelInput.value = runtime.default_llm_model || "gpt-6.3-astra";
  els.llmGatewayBaseUrlInput.value = runtime.llm_gateway_base_url || "";
  els.doubaoImageBaseUrlInput.value = runtime.doubao_image_base_url || "";
  els.geminiImageBaseUrlInput.value = runtime.gemini_image_base_url || "";
  els.openaiBaseUrlInput.value = runtime.openai_base_url || "";
  els.intensityValue.textContent = intensityMap[state.selectedIntensity]?.label || "均衡";
  setActiveIntensity(state.selectedIntensity);
  if (!isImageProviderUsable(state.selectedProvider)) {
    state.selectedProvider = firstUsableImageProvider(["openai_gpt_image", "doubao_image", "gemini_image"]) || state.selectedProvider;
  }
  setImageProvider(state.selectedProvider);
  setThinkingProvider(state.selectedLlmProvider);

  renderProviderLists(providers, runtime);
  const openai = providers.image.find((provider) => provider.provider === "openai_gpt_image");
  const doubao = providers.image.find((provider) => provider.provider === "doubao_image");
  const gemini = providers.image.find((provider) => provider.provider === "gemini_image");
  const selectedImage = providers.image.find((provider) => provider.provider === state.selectedProvider);
  state.imageProviderReady = Boolean(selectedImage?.configured);
  els.openaiImageState.textContent = openai?.configured ? runtime.openai_image_model : "需 API";
  els.doubaoImageState.textContent = doubao?.configured ? runtime.doubao_image_model : "需 API";
  els.geminiImageState.textContent = isGeminiImageTemporarilyDisabled("gemini_image")
    ? geminiImageUnavailableShortLabel
    : gemini?.configured
      ? runtime.gemini_image_model
      : "需 API";
  els.agentThinkingState.textContent = runtime.llm_gateway_api_key_configured ? runtime.default_llm_model : "需配置统一 API Key";
  els.openaiThinkingState.textContent = runtime.llm_gateway_api_key_configured ? runtime.backup_llm_model : "需配置统一 API Key";
  els.providerState.textContent = state.imageProviderReady ? `${providerLabel(state.selectedProvider)} ready` : "需要 API";
  renderV2ModelSettings();
  renderV2ProviderInheritance();
  setImageProviderAvailability("openai_gpt_image", Boolean(openai?.configured), "");
  setImageProviderAvailability(
    "doubao_image",
    Boolean(doubao?.configured),
    doubao?.configured ? "" : "填写豆包 API Key 后即可选择。"
  );
  setImageProviderAvailability(
    "gemini_image",
    !isGeminiImageTemporarilyDisabled("gemini_image") && Boolean(gemini?.configured),
    isGeminiImageTemporarilyDisabled("gemini_image")
      ? geminiImageUnavailableReason
      : gemini?.configured
        ? ""
        : "填写 Gemini API Key 后即可选择。"
  );

  if (state.imageProviderReady) {
    showNotice(`模型已就绪：生图 ${providerLabel(state.selectedProvider)}；思考 ${thinkingProviderLabel(state.selectedLlmProvider)}。`, "success");
  } else {
    showNotice(`请在高级 API 配置里保存 ${providerLabel(state.selectedProvider)} 独立 API Key 后生成图片。`, "warning");
  }
}

function setActiveIntensity(value) {
  const button = document.querySelector(`[data-intensity="${value}"]`) || document.querySelector("[data-intensity='balanced']");
  if (button) setActive(button, "[data-intensity]");
}

function renderProviderLists(providers, runtime) {
  els.providerList.innerHTML = "";
  providers.image
    .filter((provider) => ["openai_gpt_image", "doubao_image", "gemini_image", "mock_image"].includes(provider.provider))
    .forEach((provider) => {
    els.providerList.appendChild(providerRow(provider, runtime.provider_notes?.[provider.provider]));
  });

}

function providerRow(provider, note) {
  const row = document.createElement("div");
  const temporarilyDisabled = isGeminiImageTemporarilyDisabled(provider.provider);
  row.className = `provider-row ${provider.configured && !temporarilyDisabled ? "ready" : "muted-row"} ${temporarilyDisabled ? "temporarily-disabled" : ""}`.trim();

  const title = document.createElement("div");
  title.className = "provider-title";
  const name = document.createElement("strong");
  name.textContent = providerLabel(provider.provider);
  const badge = document.createElement("span");
  badge.className = "mini-pill";
  badge.textContent = temporarilyDisabled
    ? geminiImageUnavailableShortLabel
    : provider.configured
      ? "已接入"
      : ["openai_gpt_image", "doubao_image", "gemini_image"].includes(provider.provider)
        ? "需 API"
        : "未接入";
  title.append(name, badge);

  const models = document.createElement("span");
  models.className = "provider-models";
  models.textContent = provider.models.join(", ") || "-";

  const reason = document.createElement("p");
  reason.textContent = temporarilyDisabled ? geminiImageUnavailableReason : provider.reason || note || "";

  row.append(title, models, reason);
  return row;
}

function providerLabel(provider) {
  const labels = {
    openai_gpt_image: "GPT Image 2",
    doubao_image: "豆包 Seedream",
    gemini_image: "Gemini Image",
    mock_image: "Mock Image",
    render_bridge: "Render Bridge",
    "codex-image": "Codex CLI · Render Bridge",
  };
  return labels[provider] || provider;
}

function providerShortLabel(provider) {
  const labels = {
    openai_gpt_image: "GPT",
    doubao_image: "豆包",
    gemini_image: "Gemini",
    mock_image: "Mock",
  };
  return labels[provider] || providerLabel(provider);
}

function generatedImageRoute(item, fallback = null) {
  const metadata = item?.metadata && typeof item.metadata === "object" ? item.metadata : {};
  const routeEvidence = [
    metadata.primary_provenance,
    item?.primary_provenance,
    metadata.render_bridge_primary,
    item?.render_bridge_primary,
  ].find((value) => value && typeof value === "object" && String(value.route || "").trim());
  if (routeEvidence) {
    const route = String(routeEvidence.route || "").trim().toLowerCase();
    if (route === "bridge") return "bridge";
    if (route === "api") return "api";
    return "unknown";
  }
  const fallbackMetadata = fallback?.metadata && typeof fallback.metadata === "object" ? fallback.metadata : {};
  const actualProvider = String(
    metadata.actual_provider || metadata.provider || item?.provider_id || item?.provider || fallback?.actual_provider || fallbackMetadata.actual_provider || "",
  ).trim().toLowerCase();
  if (metadata.mock === true || actualProvider === "mock_image") return "mock";
  if (actualProvider.includes("render_bridge") || actualProvider === "renderbridge" || ["codex-image", "codex_cli"].includes(actualProvider)) return "bridge";
  if (["openai_gpt_image", "doubao_image", "gemini_image"].includes(actualProvider)) return "api";
  return "unknown";
}

function generatedImageSourceText(item, fallback = null) {
  const route = generatedImageRoute(item, fallback);
  if (route === "bridge") return "RenderBridge";
  if (route === "api") return "API";
  if (route === "mock") return "Mock";
  return "来源未记录";
}

function providerResultText({ requestedProvider, actualProvider, actualModel, fallback }) {
  const actual = providerLabel(actualProvider || "image");
  const model = actualModel && actualModel !== "unknown" ? ` · ${actualModel}` : "";
  if (fallback?.from && fallback?.to) {
    const fallbackTarget = providerLabel(fallback.to);
    const fallbackModel = actualModel && actualModel !== "unknown" ? ` · ${actualModel}` : "";
    return `${providerLabel(fallback.from)} → ${fallbackTarget} 兜底${fallbackModel}`;
  }
  if (actualProvider === "render_bridge" || actualProvider === "codex-image") {
    return `Render Bridge 主路由${model}`;
  }
  return `${actual}${model}`;
}

function providerInputSummaryFromJob(job) {
  const plan = job?.asset_plan?.provider_input_plan || job?.prompt_plan?.variables?.provider_input_plan;
  const outputMeta = job?.outputs?.[0]?.metadata || {};
  const referenceCount = plan?.reference_image_count ?? outputMeta.reference_image_count;
  const operation = plan?.operation || outputMeta.api_operation;
  if (!referenceCount && !operation) return "";
  const chunks = [];
  if (referenceCount) chunks.push(`参考图 ${referenceCount} 张`);
  if (operation) chunks.push(providerInputOperationLabel(operation));
  return chunks.join(" · ");
}

function imageProviderResultText(job) {
  if (!job) return "生图模型";
  const providerText = providerResultText({
    requestedProvider: job.raw_response_summary?.requested_image_provider,
    actualProvider: job.provider,
    actualModel: job.model,
    fallback: job.raw_response_summary?.image_provider_fallback,
  });
  const inputSummary = providerInputSummaryFromJob(job);
  return inputSummary ? `${providerText} · ${inputSummary}` : providerText;
}

function outputProviderResultText(output, job) {
  return generatedImageSourceText(output, job);
}

function historyProviderResultText(item) {
  return generatedImageSourceText(item);
}

function isImageProviderUsable(provider) {
  if (isGeminiImageTemporarilyDisabled(provider)) return false;
  return Boolean(state.imageProviderCapabilities?.[provider]?.configured);
}

function setImageProviderAvailability(provider, enabled, title) {
  const button = document.querySelector(`[data-image-provider="${provider}"]`);
  if (!button) return;
  const temporarilyDisabled = isGeminiImageTemporarilyDisabled(provider);
  const available = enabled && !temporarilyDisabled;
  button.disabled = !available;
  button.title = temporarilyDisabled ? geminiImageUnavailableReason : title || "";
  button.classList.toggle("disabled", !available);
  button.classList.toggle("temporarily-disabled", temporarilyDisabled);
}

function thinkingProviderLabel(provider) {
  if (provider === "anthropic") return "Claude Sonnet 5.5";
  return "GPT";
}

function normalizeThinkingProvider(provider) {
  if (provider === "anthropic" || provider === "kimi") return "anthropic";
  if (provider === "deepseek") return "deepseek";
  return "openai";
}

async function flushProviderSettingsSync({ silent = true } = {}) {
  if (!providerSaveTimer) return null;
  const version = providerChangeVersion;
  window.clearTimeout(providerSaveTimer);
  providerSaveTimer = null;
  return syncProviderSettings({ silent, version });
}

async function syncProviderSettings({ silent, version = providerChangeVersion }) {
  toggleProviderSaving(true);
  try {
    const payload = {
      default_image_provider: safeImageProviderPreference(state.selectedProvider),
      default_image_model: selectedImageModel(),
      openai_image_model: els.openaiImageModelInput.value.trim() || "gpt-image-2",
      doubao_image_model: els.doubaoImageModelInput.value.trim() || "doubao-seedream-4-0-250828",
      doubao_image_base_url: els.doubaoImageBaseUrlInput.value.trim(),
      gemini_image_model: els.geminiImageModelInput.value.trim() || "gemini-3-pro-image-preview",
      gemini_image_base_url: els.geminiImageBaseUrlInput.value.trim(),
      default_llm_provider: textProviderForModel(els.agentLlmModelInput.value, "openai"),
      default_llm_model: els.agentLlmModelInput.value.trim() || "gpt-6.3-astra",
      backup_llm_provider: textProviderForModel(els.openaiLlmModelInput.value, "anthropic"),
      backup_llm_model: els.openaiLlmModelInput.value.trim() || "claude-sonnet-5-5",
      openai_llm_model: els.agentLlmModelInput.value.trim() || "gpt-6.3-astra",
      lab_llm_provider: textProviderForModel(els.agentLlmModelInput.value, "openai"),
      lab_llm_model: els.agentLlmModelInput.value.trim() || "gpt-6.3-astra",
      llm_gateway_base_url: els.llmGatewayBaseUrlInput.value.trim(),
      image_work_intensity: state.selectedIntensity,
      openai_base_url: els.openaiBaseUrlInput.value.trim(),
    };
    const apiKey = els.openaiApiKeyInput.value.trim();
    if (apiKey) payload.openai_api_key = apiKey;
    const doubaoImageApiKey = els.doubaoImageApiKeyInput.value.trim();
    if (doubaoImageApiKey) payload.doubao_image_api_key = doubaoImageApiKey;
    const geminiImageApiKey = els.geminiImageApiKeyInput.value.trim();
    if (geminiImageApiKey) payload.gemini_image_api_key = geminiImageApiKey;
    const gatewayApiKey = els.llmGatewayApiKeyInput.value.trim();
    if (gatewayApiKey) payload.llm_gateway_api_key = gatewayApiKey;

    const runtime = await request("/v1/runtime/provider-settings", {
      method: "POST",
      body: payload,
    });
    state.providerSettings = runtime;
    const isCurrentSave = version === providerChangeVersion;
    if (!isCurrentSave) return runtime;
    els.openaiApiKeyInput.value = "";
    els.doubaoImageApiKeyInput.value = "";
    els.geminiImageApiKeyInput.value = "";
    els.llmGatewayApiKeyInput.value = "";
    await loadProviders();
    if (!silent) {
      const message = modelEffectMessage(runtime);
      if (runtime.runtime_persistence_warning) {
        showNotice(`${message} ${runtime.runtime_persistence_warning}`, "warning");
        showGlobalToast("配置已临时生效，但未能持久化。", "error");
      } else {
        showNotice(message, "success");
        showGlobalToast(message);
      }
    }
    return runtime;
  } catch (error) {
    showNotice(`Provider 配置失败：${friendlyError(error)}`, "error");
    throw error;
  } finally {
    if (version === providerChangeVersion) toggleProviderSaving(false);
  }
}

function selectedImageModel() {
  if (state.selectedProvider === "gemini_image" && !isGeminiImageTemporarilyDisabled("gemini_image")) {
    return els.geminiImageModelInput.value.trim() || "gemini-3-pro-image-preview";
  }
  if (state.selectedProvider === "doubao_image") {
    return els.doubaoImageModelInput.value.trim() || "doubao-seedream-4-0-250828";
  }
  return els.openaiImageModelInput.value.trim() || "gpt-image-2";
}

function selectedThinkingModel() {
  return els.agentLlmModelInput.value.trim() || "gpt-6.3-astra";
}

function textProviderForModel(model, defaultProvider = "openai") {
  const value = String(model || "").trim().toLowerCase();
  if (value.startsWith("claude-")) return "anthropic";
  if (value.startsWith("gpt-") || value.startsWith("deepseek-") || value.startsWith("kimi-") || value.startsWith("doubao-") || /^o[134](?:-|$)/.test(value)) return "openai";
  return normalizeThinkingProvider(defaultProvider);
}

function toggleProviderSaving(isSaving) {
  if (isSaving) {
    els.providerState.textContent = "应用中";
    return;
  }
  els.providerState.textContent = state.imageProviderReady ? "配置已生效" : "需要 API";
}

function otherThinkingProvider(provider) {
  return normalizeThinkingProvider(provider) === "openai" ? "deepseek" : "openai";
}

function modelEffectMessage(runtime) {
  const imageProvider = safeImageProviderPreference(runtime.default_image_provider || state.selectedProvider);
  const thinkingProvider = runtime.default_llm_provider || state.selectedLlmProvider;
  const imageRoute = `生图通道 ${providerLabel(imageProvider)} 独立启用`;
  return `配置已生效：${imageRoute}；思考 ${thinkingProviderLabel(thinkingProvider)} 优先，${thinkingProviderLabel(otherThinkingProvider(thinkingProvider))} 兜底。`;
}

function applyV2HistoryResponse(historyResponse = {}) {
  v2State.historyRenderLimit = v2HistoryPageSize;
  v2State.history = historyResponse.items || [];
  v2State.historyTotal = Number.isFinite(historyResponse.total) ? historyResponse.total : v2State.history.length;
  renderV2History(v2State.history);
  if (activePanelName() === "v2") renderHeroHistory(v2State.history, { source: "v2" });
}

async function initV2({ silent = true, force = false } = {}) {
  if (v2State.loading) return;
  if (!force && v2State.loaded) {
    renderV2ProviderInheritance();
    renderV2AssetPanel();
    return;
  }
  v2State.loading = true;
  toggleV2Loading(true);
  const showPageOverlay = activePanelName() === "v2" || !silent;
  if (showPageOverlay) setAppPageLoading(true, "正在加载 V2", "正在读取历史、模板和中枢状态。");
  const loadingNotice = "正在读取 V2 设置和案例。";
  updateV2Notice(loadingNotice);
  if (force) invalidateHistoryDemand("v2");
  ensureHistoryDemand("v2").catch((error) => updateV2Notice(`2.0 历史加载失败：${friendlyError(error)}`, "error"));
  try {
    const [
      health,
      providersResponse,
      imageProviderCapabilities,
      templateIndexResponse,
      templatesPageResponse,
      orchestratorStatus,
      modelSettings,
    ] = await Promise.all([
      loadV2OptionalResource("/health", { agents_sdk_available: false }),
      loadV2OptionalResource("/resource-providers", { providers: [] }),
      loadV2OptionalResource("/provider-capabilities", { providers: [] }),
      loadV2TemplateBootstrap("/templates/index", null),
      loadV2TemplateBootstrap(v2TemplatePageEndpoint(), null),
      loadV2OptionalResource("/orchestrator/status", null),
      loadV2OptionalResource("/runtime/model-settings", null),
    ]);
    v2State.health = health;
    v2State.providers = providersResponse?.providers || [];
    v2State.imageProviderCapabilities = imageProviderCapabilities?.providers || [];
    v2State.orchestratorStatus = orchestratorStatus;
    v2State.modelSettings = modelSettings;
    if (templateIndexResponse) applyV2TemplateIndex(templateIndexResponse);
    if (templatesPageResponse) {
      applyV2TemplatePage(templatesPageResponse, { reset: true });
    }
    scheduleV2TemplatePrefetch();
    v2State.loaded = true;
    renderV2Health(health);
    renderV2Providers(v2State.providers);
    renderV2CaseFacets();
    renderV2Templates(v2State.visibleTemplates);
    renderV2ModelSettings();
    renderV2ProviderInheritance();
    renderV2Brain(null, orchestratorStatus);
    renderV2AssetPanel();
    if ((window.AlchemyLocale?.sourceText(els.v2NoticeBar) ?? els.v2NoticeBar?.textContent) === loadingNotice) updateV2Notice("");
  } catch (error) {
    v2State.loaded = false;
    if (els.v2HealthState) els.v2HealthState.textContent = "离线";
    updateV2Notice(`2.0 初始化失败：${friendlyError(error)}`, "error");
    throw error;
  } finally {
    v2State.loading = false;
    toggleV2Loading(false);
    if (showPageOverlay) setAppPageLoading(false);
  }
}

function renderV2ModelSettings() {
  const settings = v2State.modelSettings;
  if (!settings) {
    if (els.v2ModelSummary) els.v2ModelSummary.textContent = "等待 V2 后端";
    renderV2ModelCards({});
    return;
  }
  const selectedImageProvider = v2EffectiveImageProvider(settings);
  setInputValue(els.v2ImageProviderInput, selectedImageProvider || "auto");
  setInputValue(els.v2AgentModelInput, settings.default_agent_model || "gpt-4.1-mini");
  setInputValue(els.v2ClaudeModelInput, settings.claude_orchestrator_model || "");
  setInputValue(
    els.v2ClaudeFallbackModelInput,
    settings.claude_orchestrator_fallback_model || settings.claude_orchestrator_fallback_models?.[0] || "claude-sonnet-5-5",
  );
  setInputValue(els.v2CaseIntelligenceProviderInput, settings.case_intelligence_provider || "rules");
  setInputValue(els.v2CaseIntelligenceModelInput, settings.case_intelligence_model || "");
  setInputValue(els.v2ReviewModelInput, settings.claude_orchestrator_multimodal_model || settings.claude_orchestrator_model || "");

  const imageModel = v2ImageModelName(selectedImageProvider, settings);
  const claudeModel = settings.claude_orchestrator_model || "gpt-6.3-astra";
  const caseSource = v2CaseIntelligenceSourceLabel(settings.case_intelligence_provider);
  if (els.v2ModelSummary) {
    els.v2ModelSummary.textContent = `生图 ${imageModel} · 中枢 ${claudeModel} · 案例理解 ${caseSource}`;
  }
  renderV2ModelCards(settings);
  hydrateV2CaseIntelligenceModelHint();
}

function renderV2ModelCards(settings = v2State.modelSettings || {}) {
  const provider = v2EffectiveImageProvider(settings);
  syncV2ImageProviderOptionState(provider);
  document.querySelectorAll("[data-v2-image-provider]").forEach((button) => {
    const isActive = button.dataset.v2ImageProvider === provider;
    const capability = v2ProviderCapability(button.dataset.v2ImageProvider);
    const isConfigured = v2ImageProviderConfigured(button.dataset.v2ImageProvider);
    button.classList.toggle("active", isActive);
    button.disabled = !isConfigured;
    button.classList.toggle("temporarily-disabled", isGeminiImageTemporarilyDisabled(button.dataset.v2ImageProvider));
    button.title = isGeminiImageTemporarilyDisabled(button.dataset.v2ImageProvider)
      ? geminiImageUnavailableReason
      : isConfigured
        ? ""
        : capability?.reason || "请先配置 V2 生图通道的 API Key。";
  });
  if (els.v2ImageActiveLabel) {
    els.v2ImageActiveLabel.textContent = v2ImageChannelLabel(provider);
  }
  if (els.v2OpenaiImageState) {
    const capability = v2ProviderCapability("openai_gpt_image");
    els.v2OpenaiImageState.textContent = settings.openai_api_key_configured
      ? capability?.configured === false
        ? "不可用"
        : settings.openai_image_model || "gpt-image-2"
      : "需 V2 API";
  }
  if (els.v2DoubaoImageState) {
    const capability = v2ProviderCapability("doubao_image");
    els.v2DoubaoImageState.textContent = settings.doubao_image_api_key_configured
      ? capability?.configured === false
        ? "不可用"
        : settings.doubao_image_model || "doubao-seedream-4-0-250828"
      : "需 V2 API";
  }
  if (els.v2GeminiImageState) {
    const capability = v2ProviderCapability("gemini_image");
    els.v2GeminiImageState.textContent = isGeminiImageTemporarilyDisabled("gemini_image")
      ? geminiImageUnavailableShortLabel
      : settings.gemini_api_key_configured
      ? capability?.configured === false
        ? "模型不可生图"
        : settings.gemini_image_model || "gemini-2.5-flash-image"
      : "需 V2 API";
  }
  if (els.v2BrainActiveLabel) els.v2BrainActiveLabel.textContent = "GPT-6.3 Astra";
  if (els.v2BrainModelState) {
    els.v2BrainModelState.textContent = settings.claude_orchestrator_model || v2State.orchestratorStatus?.model || "默认模型";
  }
}

function syncV2ImageProviderOptionState(fallbackProvider = "openai_gpt_image") {
  if (!els.v2ImageProviderInput) return;
  const option = els.v2ImageProviderInput.querySelector('option[value="gemini_image"]');
  if (option) {
    option.disabled = geminiImageGenerationTemporarilyDisabled;
    option.textContent = geminiImageGenerationTemporarilyDisabled ? "Gemini Image（暂不可用）" : "Gemini Image";
  }
  if (isGeminiImageTemporarilyDisabled(els.v2ImageProviderInput.value)) {
    els.v2ImageProviderInput.value = fallbackProvider || "auto";
  }
}

function v2EffectiveImageProvider(settings = v2State.modelSettings || {}) {
  const configured = safeImageProviderPreference(settings.image_generation_provider, "auto");
  if (["openai_gpt_image", "doubao_image", "gemini_image"].includes(configured) && v2ImageProviderConfigured(configured, settings)) {
    return configured;
  }
  if (configured === "mock_image" && settings.persisted) return "mock_image";
  const liveProvider = v2PreferredLiveImageProvider(settings);
  if (liveProvider) return liveProvider;
  return "auto";
}

function v2RequestedImageProvider(settings = v2State.modelSettings || {}) {
  const selected = safeImageProviderPreference(els.v2ImageProviderInput?.value || "", "auto");
  if (["openai_gpt_image", "doubao_image", "gemini_image", "mock_image"].includes(selected) && v2ImageProviderConfigured(selected, settings)) {
    return selected;
  }
  return v2EffectiveImageProvider(settings);
}

function v2PreferredLiveImageProvider(settings = v2State.modelSettings || {}) {
  if (v2ImageProviderConfigured("openai_gpt_image", settings)) return "openai_gpt_image";
  if (v2ImageProviderConfigured("doubao_image", settings)) return "doubao_image";
  if (v2ImageProviderConfigured("gemini_image", settings)) return "gemini_image";
  return "";
}

function v2ImageProviderConfigured(provider, settings = v2State.modelSettings || {}) {
  if (isGeminiImageTemporarilyDisabled(provider)) return false;
  if (provider === "mock_image") return true;
  const capability = v2ProviderCapability(provider);
  if (capability && capability.configured === false) return false;
  if (provider === "gemini_image") return Boolean(settings.gemini_api_key_configured);
  if (provider === "doubao_image") return Boolean(settings.doubao_image_api_key_configured);
  if (provider === "openai_gpt_image") return Boolean(settings.openai_api_key_configured);
  return false;
}

function v2ProviderCapability(provider) {
  return (v2State.imageProviderCapabilities || []).find((item) => item.provider === provider) || null;
}

function v2ImageModelName(provider, settings = v2State.modelSettings || {}) {
  if (provider === "gemini_image") return settings.gemini_image_model || "gemini-2.5-flash-image";
  if (provider === "doubao_image") return settings.doubao_image_model || "doubao-seedream-4-0-250828";
  if (provider === "mock_image") return "mock-image-v2-native";
  return settings.openai_image_model || "gpt-image-2";
}

async function setV2ImageProvider(provider, { persist = false } = {}) {
  const requested = ["openai_gpt_image", "doubao_image", "gemini_image", "mock_image"].includes(provider) ? provider : "openai_gpt_image";
  if (isGeminiImageTemporarilyDisabled(requested)) {
    updateV2Notice(geminiImageUnavailableReason, "warning");
    renderV2ModelCards();
    return;
  }
  if (!v2ImageProviderConfigured(requested)) {
    updateV2Notice("请先配置 V2 生图通道的 API Key。", "warning");
    renderV2ModelCards();
    return;
  }
  if (els.v2ImageProviderInput) els.v2ImageProviderInput.value = requested;
  v2State.modelSettings = {
    ...(v2State.modelSettings || {}),
    image_generation_provider: requested,
  };
  renderV2ModelCards(v2State.modelSettings);
  renderV2ProviderInheritance();
  if (persist) await applyV2ModelSettings();
}

function setInputValue(input, value) {
  if (!input || document.activeElement === input) return;
  input.value = value;
}

function v2CaseIntelligenceSourceLabel(value) {
  const labels = {
    rules: "本地案例画像",
    "claude-code": "思考模型",
  };
  return labels[value] || value || "本地案例画像";
}

function hydrateV2CaseIntelligenceModelHint() {
  if (!els.v2CaseIntelligenceProviderInput || !els.v2CaseIntelligenceModelInput) return;
  const source = els.v2CaseIntelligenceProviderInput.value;
  if (source === "claude-code") {
    els.v2CaseIntelligenceModelInput.placeholder = els.v2ClaudeModelInput?.value || "gpt-6.3-astra";
  } else {
    els.v2CaseIntelligenceModelInput.placeholder = "本地案例画像不调用 LLM";
  }
}

async function applyV2ModelSettings() {
  if (!els.v2ModelApplyBtn) return;
  const originalText = globalThis.AlchemyLocale?.sourceText(els.v2ModelApplyBtn) ?? els.v2ModelApplyBtn.textContent;
  els.v2ModelApplyBtn.disabled = true;
  els.v2ModelApplyBtn.textContent = "应用中";
  updateV2Notice("正在应用 V2 模型配置。", "info");
  try {
    const caseSource = els.v2CaseIntelligenceProviderInput?.value || "rules";
    const caseModel =
      els.v2CaseIntelligenceModelInput?.value.trim()
      || (caseSource === "claude-code" ? els.v2ClaudeModelInput?.value.trim() : "");
    const response = await v2Request("/runtime/model-settings", {
      method: "POST",
      body: {
        image_generation_provider: safeImageProviderPreference(els.v2ImageProviderInput?.value || "auto", "auto"),
        openai_image_model: els.openaiImageModelInput?.value.trim() || "gpt-image-2",
        doubao_image_model: els.doubaoImageModelInput?.value.trim() || "doubao-seedream-4-0-250828",
        gemini_image_model: els.geminiImageModelInput?.value.trim() || "gemini-2.5-flash-image",
        default_agent_model: els.v2AgentModelInput?.value.trim() || "gpt-4.1-mini",
        output_review_agent_enabled: true,
        claude_orchestrator_enabled: true,
        case_intelligence_provider: caseSource,
        case_intelligence_model: caseModel,
      },
    });
    v2State.modelSettings = response;
    v2State.orchestratorStatus = await v2Request("/orchestrator/status");
    renderV2ModelSettings();
    renderV2ProviderInheritance();
    renderV2Brain(v2State.currentRun?.orchestrator_decision || null, v2State.orchestratorStatus);
    updateV2Notice("V2 模型配置已生效。", "success");
    showGlobalToast("V2 模型配置已应用。");
  } catch (error) {
    updateV2Notice(`V2 模型配置失败：${friendlyError(error)}`, "error");
  } finally {
    els.v2ModelApplyBtn.disabled = false;
    els.v2ModelApplyBtn.textContent = originalText;
  }
}

function renderV2Health(health) {
  if (!els.v2HealthState) return;
  els.v2HealthState.textContent = health?.agents_sdk_available ? "Agents SDK" : "Fallback";
}

function renderV2Providers(providers) {
  const provider = providers[0];
  if (!provider) {
    els.v2ProviderState.textContent = "未接入";
    els.v2ProviderMeta.textContent = "等待 provider";
    els.v2IndexState.textContent = "-";
    els.v2SyncMeta.textContent = "暂无索引";
    return;
  }
  els.v2ProviderState.textContent = provider.enabled ? provider.display_name : "已停用";
  els.v2ProviderMeta.textContent = provider.provider_id;
  els.v2IndexState.textContent = provider.active_index_version || "种子索引";
  els.v2SyncMeta.textContent = provider.last_sync_at ? formatDate(provider.last_sync_at) : "等待同步";
}

function renderV2ProviderInheritance() {
  if (!els.v2InheritedProviderState) return;
  const modelSettings = v2State.modelSettings || {};
  const imageProvider = v2EffectiveImageProvider(modelSettings);
  const imageReady = v2ImageProviderConfigured(imageProvider, modelSettings);
  const agentReady = Boolean(v2State.orchestratorStatus?.enabled || v2State.health?.agents_sdk_available);
  const thinkerReady = modelSettings.case_intelligence_provider === "claude-code" ? agentReady : true;
  els.v2InheritedProviderState.textContent = imageReady && thinkerReady ? "可用" : imageReady ? "缺中枢" : "待配置";
  const imageModel = v2ImageModelName(imageProvider, modelSettings);
  const claudeModel = modelSettings.claude_orchestrator_model || v2State.orchestratorStatus?.model || "gpt-6.3-astra";
  const imageChannel = v2ImageChannelLabel(imageProvider);
  const caseSource = v2CaseIntelligenceSourceLabel(modelSettings.case_intelligence_provider || "rules");
  if (els.v2ProviderModelState) els.v2ProviderModelState.textContent = `${imageChannel} ${imageModel}`;
  els.v2InheritedModelMeta.textContent = `${imageChannel} ${imageModel} · 中枢 ${claudeModel} · ${caseSource}`;
}

function v2ImageChannelLabel(value) {
  const labels = {
    auto: "自动",
    openai_gpt_image: "OpenAI",
    doubao_image: "豆包",
    gemini_image: "Gemini",
    mock_image: "Mock",
  };
  return labels[value] || value || "自动";
}

async function syncV2Provider(mode) {
  const providerId = v2State.providers[0]?.provider_id || "github_evolinkai_gpt_image_cases";
  toggleV2Loading(true);
  updateV2Notice(mode === "remote" ? "正在检查 GitHub 是否有新案例。" : "正在恢复内置种子案例。", "info");
  try {
    const syncRun = await v2Request(`/resource-providers/${providerId}/sync?mode=${mode}`, { method: "POST" });
    const skipped = syncRun.stats?.skipped;
    els.v2SyncMeta.textContent = `${skipped ? "latest" : syncRun.status} · ${syncRun.stats?.cases_published || 0} cases`;
    await initV2({ silent: true, force: true });
    updateV2Notice(
      skipped ? `本地案例库已是最新：${syncRun.stats?.cases_published || 0} 个案例。` : `同步完成：${syncRun.stats?.cases_published || 0} 个案例。`,
      "success"
    );
    showGlobalToast("2.0 案例库已同步。");
  } catch (error) {
    updateV2Notice(`同步失败：${friendlyError(error)}`, "error");
  } finally {
    toggleV2Loading(false);
  }
}

function applyV2TemplateIndex(index) {
  v2State.templateIndex = index || null;
  v2State.templateTotal = Number(index?.total || 0);
  if (index?.index_version && els.v2IndexState) {
    els.v2IndexState.textContent = index.index_version;
  }
}

function applyV2TemplatePage(page, { reset = false } = {}) {
  const items = page?.items || [];
  if (reset && typeof v2StructuredLibrary !== "undefined") v2StructuredLibrary?.showRelated(page?.related_cases, !items.length);
  const nextTemplates = reset ? [] : [...v2State.templates];
  const seen = new Set(nextTemplates.map((item) => item.case_id));
  items.forEach((item) => {
    if (!seen.has(item.case_id)) {
      nextTemplates.push(item);
      seen.add(item.case_id);
    }
  });
  v2State.templates = nextTemplates;
  v2State.visibleTemplates = nextTemplates;
  v2State.templateTotal = Number(page?.total ?? v2State.templateTotal ?? nextTemplates.length);
  v2State.templateNextCursor = page?.next_cursor || null;
  v2State.templateHasMore = Boolean(page?.has_more);
  v2State.templateRenderLimit = reset && !v2State.caseSearchQuery ? v2TemplatePageSize : nextTemplates.length;
}

function v2TemplatePageEndpoint({ cursor = null, facet = v2State.activeCaseFacet, limit = v2TemplatePageSize } = {}) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (cursor) params.set("cursor", cursor);
  if (facet && facet !== "all") params.set("facet", facet);
  return `/templates/page?${params.toString()}`;
}

function v2TemplatePageKey({ cursor = null, facet = v2State.activeCaseFacet, limit = v2TemplatePageSize } = {}) {
  return v2TemplatePageEndpoint({ cursor, facet, limit });
}

async function loadV2TemplatePage({ reset = false, refreshIndex = false, silent = true } = {}) {
  if (!reset && (v2State.templateLoadingMore || !v2State.templateHasMore)) return false;
  const sequence = ++v2State.templatePageSequence;
  v2State.templatePageController?.abort();
  const controller = new AbortController();
  v2State.templatePageController = controller;
  const { signal } = controller;
  const library = typeof v2StructuredLibrary !== "undefined" ? v2StructuredLibrary : null;
  const query = v2State.caseSearchQuery;
  if (reset) library?.setLegacyLoading(true, Boolean(query));
  const facet = v2State.activeCaseFacet;
  const cursor = reset ? null : v2State.templateNextCursor;
  v2State.templateLoadingMore = true;
  if (!reset) renderV2Templates(v2State.visibleTemplates);
  let pageLoaded = false;
  try {
    if (refreshIndex && !query) {
      const index = await v2Request("/templates/index", { signal });
      if (sequence !== v2State.templatePageSequence) return false;
      applyV2TemplateIndex(index);
    }
    let page;
    if (query) {
      const body = {
        query_text: query, facet, cursor, limit: 24, related_limit: 6,
        risk_filters: ["exclude_protected_ip", "exclude_unlicensed_logo"],
      };
      try {
        page = await v2Request("/prompt-cases/search", { method: "POST", body, signal });
      } catch (error) {
        if (!cursor || error.status !== 409 || sequence !== v2State.templatePageSequence) throw error;
        page = await v2Request("/prompt-cases/search", { method: "POST", body: { ...body, cursor: null }, signal });
        reset = true;
      }
      if (sequence !== v2State.templatePageSequence) return false;
      v2State.caseSearchFacets = page.facets || [];
      if (facet === "all") v2State.caseSearchTotal = Number(page.total ?? page.cases?.length ?? 0);
      page = { ...page, items: page.cases, total: page.total ?? page.cases?.length ?? 0 };
    } else {
      page = await loadV2TemplatePageData({ cursor, facet }, { allowPrefetchReuse: !reset, signal });
    }
    if (sequence !== v2State.templatePageSequence) return false;
    applyV2TemplatePage(page, { reset });
    pageLoaded = true;
    scheduleV2TemplatePrefetch();
    if (!silent) {
      updateV2Notice(`已加载 ${v2State.templates.length} / ${v2State.templateTotal || v2State.templates.length} 个案例。`, "success");
    }
    return true;
  } catch (error) {
    if (signal.aborted || error.name === "AbortError") return false;
    if (sequence === v2State.templatePageSequence) updateV2Notice(`案例加载失败：${friendlyError(error)}`, "error");
    return false;
  } finally {
    if (sequence === v2State.templatePageSequence) {
      v2State.templatePageController = null;
      v2State.templateLoadingMore = false;
      if (pageLoaded || !reset) {
        renderV2CaseFacets();
        renderV2Templates(v2State.visibleTemplates);
      }
      if (reset) library?.setLegacyLoading(false);
    }
  }
}

async function loadV2TemplatePageData(request, { allowPrefetchReuse = true, signal } = {}) {
  const key = v2TemplatePageKey(request);
  if (allowPrefetchReuse && v2State.templatePrefetchKey === key) {
    if (v2State.templatePrefetchPage) {
      const page = v2State.templatePrefetchPage;
      clearV2TemplatePrefetch();
      return page;
    }
    if (v2State.templatePrefetchPromise) {
      const pending = v2State.templatePrefetchPromise;
      const page = await pending;
      if (signal?.aborted) throw signal.reason;
      if (v2State.templatePrefetchPromise === pending) clearV2TemplatePrefetch();
      if (page) return page;
    }
  }
  return v2Request(key, { signal });
}

function clearV2TemplatePrefetch() {
  v2State.templatePrefetchController?.abort();
  v2State.templatePrefetchController = null;
  v2State.templatePrefetchKey = "";
  v2State.templatePrefetchPromise = null;
  v2State.templatePrefetchPage = null;
}

function scheduleV2TemplatePrefetch() {
  if (!historyDemandVisible("v2")) return;
  if (v2State.caseSearchQuery || !v2State.templateHasMore || !v2State.templateNextCursor) {
    clearV2TemplatePrefetch();
    return;
  }
  const request = { cursor: v2State.templateNextCursor };
  const key = v2TemplatePageKey(request);
  if (v2State.templatePrefetchKey === key && (v2State.templatePrefetchPage || v2State.templatePrefetchPromise)) return;
  clearV2TemplatePrefetch();
  v2State.templatePrefetchKey = key;
  const controller = new AbortController();
  v2State.templatePrefetchController = controller;
  const { signal } = controller;
  v2State.templatePrefetchPromise = v2IdleCallback(() => !signal.aborted && historyDemandVisible("v2") ? v2Request(key, { signal }) : null)
    .then((page) => {
      if (!signal.aborted) v2State.templatePrefetchPage = page;
      return page;
    })
    .catch((error) => {
      if (signal.aborted) return null;
      if (v2State.templatePrefetchKey === key) clearV2TemplatePrefetch();
      console.warn("V2 template prefetch failed", error);
      return null;
    });
}

function v2IdleCallback(callback) {
  return new Promise((resolve, reject) => {
    const run = () => {
      try {
        Promise.resolve(callback()).then(resolve, reject);
      } catch (error) {
        reject(error);
      }
    };
    if ("requestIdleCallback" in window) {
      window.requestIdleCallback(run, { timeout: 1600 });
    } else {
      window.setTimeout(run, 500);
    }
  });
}

async function loadV2History({ silent = true, invalidate = false } = {}) {
  if (invalidate) invalidateHistoryDemand("v2");
  if (!historyDemandVisible("v2")) {
    if (invalidate) historyDemandState("v2").dirty = true;
    return;
  }
  if (els.v2RefreshHistoryBtn) els.v2RefreshHistoryBtn.disabled = true;
  if (!silent) v2State.historyHeroDirty = true;
  try {
    await readHistoryDemand("v2", { reset: true });
    if (!silent) await ensureHistoryHero("v2");
    if (!silent && historyDemandVisible("v2")) updateV2Notice(historyWindowLabel("v2", Math.min(v2State.historyRenderLimit, v2State.history.length)), "success");
    return historyDemandState("v2").loaded && !historyDemandState("v2").dirty;
  } catch (error) {
    if (historyDemandVisible("v2")) updateV2Notice(`2.0 历史加载失败：${friendlyError(error)}`, "error");
    return false;
  } finally {
    if (els.v2RefreshHistoryBtn) els.v2RefreshHistoryBtn.disabled = false;
  }
}

function hasMoreV2History() {
  const demand = historyDemandState("v2");
  return !demand.exhausted && demand.offset < (v2State.historyTotal || 0);
}

async function loadMoreV2History() {
  if (!historyDemandVisible("v2") || v2State.historyLoadingMore) return;
  const visibleItems = v2State.history.filter((item) => isRenderableV2HistoryImage(item) && (!v2State.historyFavoritesOnly || item.favorite));
  if (v2State.historyRenderLimit < visibleItems.length
    && (visibleItems.length >= v2State.historyRenderLimit + v2HistoryPageSize || !hasMoreV2History()
      || historyDemandState("v2").offset - historyDemandState("v2").start >= historyWindowSize)) {
    v2State.historyRenderLimit = Math.min(v2State.historyRenderLimit + v2HistoryPageSize, visibleItems.length);
    renderHistoryDemand("v2");
    return;
  }
  if (!hasMoreV2History()) return;
  try {
    await readHistoryDemand("v2");
  } catch (error) {
    if (historyDemandVisible("v2")) updateV2Notice(`更多 2.0 历史加载失败：${friendlyError(error)}`, "error");
  }
}

async function loadRemainingV2HistoryForFavorites() {
  // Favorites are a paged server query, never an eager whole-history scan.
  if (historyFavoritesDemanded("v2")) await ensureHistoryDemand("v2");
}

async function searchV2Templates() {
  const query = els.v2TemplateSearch.value.trim();
  toggleV2Loading(true);
  setV2CaseSearchThinking(true, query);
  try {
    v2State.caseSearchQuery = query;
    v2State.activeCaseFacet = "all";
    clearV2TemplatePrefetch();
    if (!await loadV2TemplatePage({ reset: true, refreshIndex: !query })) return;
    if (query && !v2State.templateTotal) {
      updateV2Notice("没有匹配的案例。可以试一个更短的主体或版式词。", "warning");
    } else {
      updateV2Notice(query ? `找到 ${v2State.templateTotal} 个案例。` : `已展示 ${v2State.templates.length} / ${v2State.templateTotal} 个案例。`, "success");
    }
  } finally {
    if (v2State.caseSearchQuery === query) {
      setV2CaseSearchThinking(false);
      toggleV2Loading(false);
    }
  }
}

function setV2CaseSearchThinking(isLoading, query = "") {
  if (!els.v2SearchThinking) return;
  els.v2SearchThinking.hidden = !isLoading;
  if (els.v2TemplateSearchBtn) {
    els.v2TemplateSearchBtn.classList.toggle("is-thinking", isLoading);
    els.v2TemplateSearchBtn.textContent = isLoading ? "匹配中..." : "匹配案例";
  }
  if (isLoading) {
    const label = els.v2SearchThinking.querySelector("small");
    if (label) {
      label.textContent = query
        ? `正在匹配“${query}”…`
        : "正在读取本地案例画像并准备展示。";
    }
  }
}

function renderV2CaseFacets() {
  if (!els.v2CaseFacetBar) return;
  const indexFacets = v2State.caseSearchQuery ? v2State.caseSearchFacets : v2State.templateIndex?.facets || [];
  const facets = indexFacets.length
    ? indexFacets.map((item) => [item.value, item.count]).slice(0, 28)
    : v2LocalFacetCounts(v2State.templates).slice(0, 28);
  els.v2CaseFacetBar.innerHTML = "";
  const allCount = v2State.caseSearchQuery ? v2State.caseSearchTotal : Number(v2State.templateIndex?.total || v2State.templateTotal || v2State.templates.length);
  const allButton = v2FacetButton("全部", "all", allCount);
  els.v2CaseFacetBar.appendChild(allButton);
  facets.forEach(([tag, count]) => {
    els.v2CaseFacetBar.appendChild(v2FacetButton(v2DisplayLabel(tag), tag, count));
  });
}

function v2LocalFacetCounts(templates) {
  const counts = new Map();
  templates.forEach((template) => {
    const templateTags = new Set([template.category, ...(template.style_tags || []), ...(template.use_case_tags || [])].filter(Boolean));
    templateTags.forEach((tag) => counts.set(tag, (counts.get(tag) || 0) + 1));
  });
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

function v2FacetButton(label, value, count) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `v2-facet ${v2State.activeCaseFacet === value ? "active" : ""}`;
  button.append(label, ` ${count}`);
  button.addEventListener("click", () => {
    v2State.activeCaseFacet = value;
    applyV2CaseFacet();
  });
  return button;
}

async function applyV2CaseFacet() {
  clearV2TemplatePrefetch();
  if (await loadV2TemplatePage({ reset: true })) {
    updateV2Notice(v2State.templateTotal ? `当前分类共有 ${v2State.templateTotal} 个案例。` : "这个分类下没有匹配案例。",
      v2State.templateTotal ? "success" : "warning");
  }
}

function renderV2Templates(templates) {
  const library = typeof v2StructuredLibrary !== "undefined" ? v2StructuredLibrary : null;
  library?.refreshSelection();
  if (activePanelName() !== "v2" || els.v2TemplateGrid?.closest("[hidden]")) return;
  if (!els.v2TemplateGrid) return;
  const mediaEpoch = state.historyAuthEpoch || 0;
  const mediaToken = getVeyraToken();
  const shouldContinue = () => mediaEpoch === (state.historyAuthEpoch || 0) && mediaToken === getVeyraToken()
    && activePanelName() === "v2" && !els.v2TemplateGrid.closest("[hidden]");
  els.v2TemplateGrid.classList.add("v2-gallery-grid");
  library?.clearThumbnails(els.v2TemplateGrid);
  els.v2TemplateGrid.innerHTML = "";
  const isSearchMode = Boolean(v2State.caseSearchQuery);
  const renderLimit = isSearchMode ? Math.min(v2State.templateRenderLimit, templates.length) : templates.length;
  const renderedTemplates = templates.slice(0, renderLimit);
  const total = v2State.templateTotal || templates.length;
  els.v2TemplateCount.textContent = total ? `${renderLimit}/${total}` : "0";
  els.v2TemplateGrid.classList.toggle("empty-v2-list", templates.length === 0);
  els.v2TemplateGrid.classList.toggle("has-empty-message", templates.length === 0);
  if (templates.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-v2-message";
    empty.textContent = v2State.caseSearchQuery
      ? `没有匹配“${v2State.caseSearchQuery}”的案例。`
      : "暂无案例数据。";
    els.v2TemplateGrid.appendChild(empty);
    return;
  }
  renderedTemplates.forEach((template, index) => {
    const title = template.title || template.case_id;
    const isSelected = template.case_id === v2State.selectedTemplateId;
    const selectTemplate = () => {
      if (!isSelected) selectV2Template(template.case_id);
    };
    const preview = document.createElement(template.preview_url ? "button" : "div");
    preview.className = "v2-template-preview";
    if (template.preview_url) {
      preview.type = "button";
      globalThis.markV2CasePreview?.(preview, template.title || "案例");
      const fullImageUrl = v2CasePreviewUrl(template.preview_url, template.index_version);
      const image = document.createElement("img");
      const thumbnailImageUrl = v2CaseThumbnailUrl(template.preview_url, "grid", template.index_version) || fullImageUrl;
      image.alt = template.title || "案例预览";
      image.width = 720;
      image.height = 900;
      image.loading = library || index < v2TemplateEagerImageCount ? "eager" : "lazy";
      image.decoding = "async";
      image.fetchPriority = index < v2TemplateEagerImageCount ? "high" : "low";
      preview.appendChild(image);
      if (library) {
        library.observeThumbnail(preview, image, thumbnailImageUrl, {
          searchTile: isSearchMode, searchLead: isSearchMode && index === 0,
          shouldContinue, fallback: fullImageUrl,
          onResult: loaded => {
            image.alt = loaded ? (template.title || "案例预览") : "案例预览暂不可用";
            image.classList.toggle("image-load-failed", !loaded);
          },
        });
      } else {
        bindImageWithFallback(image, [thumbnailImageUrl, fullImageUrl], { shouldContinue, emptyAlt: "案例预览暂不可用" });
      }
      preview.addEventListener("click", () => openV2CasePreview(template, fullImageUrl));
    } else {
      preview.textContent = "暂无预览";
    }

    const button = document.createElement("button");
    button.type = "button";
    globalThis.syncV2GalleryChoice(button, title, isSelected);
    button.addEventListener("click", selectTemplate);
    const card = globalThis.makeV2GalleryCard(preview, title, button);
    if (typeof v2StructuredLibrary !== "undefined") v2StructuredLibrary?.addSimilar(card, template.case_id);
    card.classList.add("v2-template-card");
    card.classList.toggle("selected", isSelected);
    if (isSearchMode && template.why_selected) {
      const reason = document.createElement("small");
      reason.className = "v2-case-match";
      reason.textContent = template.why_selected;
      card.appendChild(reason);
    }
    els.v2TemplateGrid.appendChild(card);
  });
  if (v2State.templateHasMore) {
    const loadMore = document.createElement("article");
    loadMore.className = "v2-template-load-more";
    const text = document.createElement("span");
    text.textContent = `已加载 ${renderLimit} / ${total}`;
    const button = document.createElement("button");
    button.className = "button secondary";
    button.type = "button";
    button.textContent = v2State.templateLoadingMore ? "加载中..." : "加载更多案例";
    button.disabled = v2State.templateLoadingMore;
    button.addEventListener("click", () => loadV2TemplatePage({ silent: false }));
    loadMore.append(text, button);
    els.v2TemplateGrid.appendChild(loadMore);
  }
}

function openV2CasePreview(template, previewUrl = null) {
  if (!template?.preview_url) return;
  openImageLightbox({
    id: template.case_id, catalogPreview: true,
    title: template.title || "案例预览",
    url: previewUrl || v2CasePreviewUrl(template.preview_url, template.index_version),
    format: "jpg",
    meta: [...(template.style_tags || []), ...(template.use_case_tags || [])].slice(0, 8).map(v2DisplayLabel).join(" · ") || v2DisplayLabel(template.category),
    promptText: template.summary || template.why_selected || "",
  });
}

function findV2TemplateInCache(caseId) {
  if (!caseId) return null;
  const pools = [
    v2State.selectedTemplateDetail,
    ...(v2State.templates || []),
    ...(v2State.visibleTemplates || []),
    ...Object.values(v2State.templateDetailCache || {}),
  ].filter(Boolean);
  return pools.find((template) => template.case_id === caseId) || null;
}

async function loadV2TemplateDetailForHistory(caseId) {
  if (!caseId) return null;
  if (v2State.templateDetailCache?.[caseId]) return v2State.templateDetailCache[caseId];
  const cached = findV2TemplateInCache(caseId);
  if (cached?.preview_url && cached?.title) {
    v2State.templateDetailCache[caseId] = cached;
    return cached;
  }
  try {
    const detail = await v2Request(`/prompt-cases/${encodeURIComponent(caseId)}`);
    v2State.templateDetailCache[caseId] = detail;
    return detail;
  } catch (error) {
    if (cached) return cached;
    console.warn("Template history detail load failed", caseId, error);
    return null;
  }
}

function v2DisplayLabel(value) {
  if (!value) return "";
  return v2TagLabels[value] || v2CategoryLabels[value] || value;
}

function v2ReasonLabel(value) {
  if (!value) return "";
  return value
    .replaceAll("case profile match", "案例画像匹配")
    .replaceAll("feature tag match", "特征匹配")
    .replaceAll("semantic prompt overlap", "语义重合")
    .replaceAll("fuzzy text match", "模糊匹配")
    .replaceAll("style filter match", "风格匹配")
    .replaceAll("use-case match", "用途匹配")
    .replaceAll("category match", "分类匹配")
    .replaceAll("quality", "质量分");
}

function v2CasePreviewUrl(url, version = "") {
  if (!url) return "";
  const assetPath = v2CaseAssetPath(url);
  if (assetPath) return v2CaseThumbnailEndpoint(assetPath, "preview", version);
  if (url.startsWith("/api/v2/")) return v2MediaUrl(url);
  return "";
}

function v2CaseThumbnailUrl(url, variant = "grid", version = "") {
  const assetPath = v2CaseAssetPath(url);
  if (assetPath) return v2CaseThumbnailEndpoint(assetPath, variant, version);
  if (url?.startsWith("/api/v2/")) return v2MediaUrl(url);
  return "";
}

function v2CaseThumbnailEndpoint(assetPath, variant = "grid", version = "") {
  const endpoint = `${v2ApiBase}/case-thumbnails/${variant}/${encodeV2CaseAssetPath(assetPath)}`;
  return version ? `${endpoint}?v=${encodeURIComponent(version)}` : endpoint;
}

function v2CaseAssetPath(url) {
  if (!url) return "";
  const normalizedUrl = String(url);
  const thumbnailMarker = "/case-thumbnails/";
  if (normalizedUrl.includes(thumbnailMarker)) {
    const thumbnailPath = normalizedUrl.split(thumbnailMarker)[1].split("#", 1)[0].split("?", 1)[0].replace(/^\/+/, "");
    return thumbnailPath.replace(/^(grid|preview)\//, "");
  }
  const assetMarker = "/case-assets/";
  if (normalizedUrl.includes(assetMarker)) {
    return normalizedUrl.split(assetMarker)[1].split("#", 1)[0].split("?", 1)[0].replace(/^\/+/, "");
  }
  if (url.startsWith("../images/")) {
    return url.replace(/^(\.\.\/)+/, "");
  }
  const marker = "/awesome-gpt-image-2-API-and-Prompts/main/";
  if (url.includes("raw.githubusercontent.com") && url.includes(marker)) {
    return url.split(marker)[1];
  }
  const blobMarker = "/awesome-gpt-image-2-API-and-Prompts/blob/main/";
  if (url.includes("github.com") && url.includes(blobMarker)) {
    return url.split(blobMarker)[1];
  }
  const rawMarker = "/awesome-gpt-image-2-API-and-Prompts/raw/main/";
  if (url.includes("github.com") && url.includes(rawMarker)) {
    return url.split(rawMarker)[1];
  }
  return "";
}

function encodeV2CaseAssetPath(assetPath) {
  return assetPath
    .split("/")
    .map(encodeV2CaseAssetSegment)
    .join("/");
}

function encodeV2CaseAssetSegment(segment) {
  try {
    return encodeURIComponent(decodeURIComponent(segment));
  } catch {
    return encodeURIComponent(segment);
  }
}

function fallbackV2CaseImageToPreview(image, fullImageUrl, preview) {
  if (!image || image.dataset.caseFallbackApplied === "1") {
    if (preview) {
      preview.classList.add("missing-case-preview");
      preview.textContent = "Case";
    }
    return;
  }
  image.dataset.caseFallbackApplied = "1";
  if (fullImageUrl) {
    bindImageWithFallback(image, [fullImageUrl], { emptyAlt: "案例预览暂不可用" });
    return;
  }
  if (preview) {
    preview.classList.add("missing-case-preview");
    preview.textContent = "Case";
  }
}

async function selectV2Template(caseId, catalogCase = null) {
  clearV2FavoriteReference({ keepNotice: true });
  if (v2State.selectedTemplateId !== caseId) v2State.selectedTemplateDetail = catalogCase;
  v2State.selectedTemplateId = caseId;
  const template = catalogCase || v2State.templates.find((item) => item.case_id === caseId);
  els.v2SelectedTemplateLabel.textContent = template ? `模板：${template.title}` : `模板：${caseId}`;
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
  try {
    const detail = await v2Request(`/prompt-cases/${encodeURIComponent(caseId)}`);
    if (v2State.selectedTemplateId !== caseId) return;
    v2State.selectedTemplateDetail = detail;
    els.v2SelectedTemplateLabel.textContent = `模板：${detail.title || caseId}`;
    hydrateV2TemplateVariables(detail);
    updateV2Notice(`已选择模板：${detail.title || caseId}，可以继续修改定制项。`, "success");
  } catch (error) {
    if (v2State.selectedTemplateId !== caseId) return;
    updateV2Notice(`模板详情加载失败：${friendlyError(error)}`, "warning");
  }
}

function clearV2Template(options = {}) {
  v2State.selectedTemplateId = null;
  v2State.selectedTemplateDetail = null;
  v2State.templateAutoFields = { subject: "", style: "", useCase: "" };
  if (!options.keepFavoriteReference) clearV2FavoriteReference({ keepNotice: true });
  els.v2SelectedTemplateLabel.textContent = "未选择模板";
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
}

function hydrateV2TemplateVariables(detail) {
  if (!detail) return;
  const previousAuto = v2State.templateAutoFields || { subject: "", style: "", useCase: "" };
  const atoms = detail.prompt_atoms || {};
  const subject = v2FriendlyTemplateSubject(atoms.subject);
  if (els.v2SubjectInput) {
    const currentSubject = els.v2SubjectInput.value.trim();
    const canAutofill = subject ? v2ShouldReplaceTemplateField(currentSubject) : currentSubject === previousAuto.subject;
    if (canAutofill) els.v2SubjectInput.value = subject;
  }
  if (els.v2StyleInput && (!els.v2StyleInput.value.trim() || els.v2StyleInput.value.trim() === previousAuto.style)) {
    els.v2StyleInput.value = "";
  }
  if (els.v2UseCaseInput && (!els.v2UseCaseInput.value.trim() || els.v2UseCaseInput.value.trim() === previousAuto.useCase)) {
    els.v2UseCaseInput.value = "";
  }
  v2State.templateAutoFields = { subject, style: "", useCase: "" };
}

function v2FriendlyTemplateSubject(subject) {
  const normalized = String(subject || "").trim().toLowerCase();
  const generic = new Set(["product", "subject", "object", "item", "person", "model"]);
  if (!normalized || generic.has(normalized)) return "";
  return subject;
}

function v2ShouldReplaceTemplateField(value) {
  const clean = String(value || "").trim();
  if (!clean) return true;
  return clean
    .split(/[、,\s]+/)
    .filter(Boolean)
    .every((item) => /^[a-z0-9-]+$/i.test(item));
}

function startV2Progress(stageKey = "queued", detail = "正在提交任务到 V2.0 Agent。") {
  clearV2ProgressTimer();
  v2State.progressStartedAt = Date.now();
  v2State.progressNoticeKey = "";
  setV2Progress(stageKey, detail, "info", { forceNotice: true });
  v2State.progressTimer = window.setInterval(renderV2Progress, 1000);
}

function clearV2ProgressTimer() {
  if (!v2State.progressTimer) return;
  window.clearInterval(v2State.progressTimer);
  v2State.progressTimer = null;
}

function resetV2Progress() {
  clearV2ProgressTimer();
  v2State.progressStartedAt = null;
  v2State.progressStageKey = "queued";
  v2State.progressDetail = "";
  v2State.progressType = "info";
  v2State.progressNoticeKey = "";
  if (els.v2ProgressPanel) els.v2ProgressPanel.hidden = true;
}

function finishV2Progress(stageKey, detail, type = "success") {
  setV2Progress(stageKey, detail, type, { forceNotice: true });
  clearV2ProgressTimer();
}

function shouldShowV2ProfessionalProgress(options = {}) {
  return options.progressTarget !== "simple-v2";
}

function setV2Progress(stageKey = "planning", detail = "", type = "info", { forceNotice = false } = {}) {
  const normalizedStage = v2ProgressByKey[stageKey] ? stageKey : "planning";
  const stage = v2ProgressByKey[normalizedStage];
  v2State.progressStageKey = normalizedStage;
  v2State.progressDetail = detail || stage.label;
  v2State.progressType = type;
  renderV2Progress();
  if (els.v2RunBtn?.disabled) {
    els.v2RunBtn.textContent = `${stage.short}...`;
  }
  const noticeKey = `${normalizedStage}:${v2State.progressDetail}:${type}`;
  if (forceNotice || noticeKey !== v2State.progressNoticeKey) {
    v2State.progressNoticeKey = noticeKey;
    updateV2Notice(`${stage.label} · ${v2State.progressDetail}`, type);
  }
}

function renderV2Progress() {
  if (!els.v2ProgressPanel) return;
  const stage = v2ProgressByKey[v2State.progressStageKey] || v2ProgressByKey.planning;
  const elapsed = v2ProgressElapsedLabel();
  els.v2ProgressPanel.hidden = false;
  els.v2ProgressTitle.textContent = stage.label;
  els.v2ProgressElapsed.textContent = elapsed ? `已用 ${elapsed}` : "刚开始";
  els.v2ProgressFill.style.width = `${stage.percent}%`;
  els.v2ProgressDetail.textContent = v2State.progressDetail || "V2.0 Agent 正在处理。";
  renderV2ProgressSteps(stage.key);
}

function renderV2ProgressSteps(activeKey) {
  if (!els.v2ProgressSteps) return;
  const activeIndex = v2ProgressStages.findIndex((stage) => stage.key === activeKey);
  els.v2ProgressSteps.innerHTML = "";
  v2ProgressStages.forEach((stage, index) => {
    const step = document.createElement("span");
    step.className = "v2-progress-step";
    if (index < activeIndex) step.classList.add("done");
    if (index === activeIndex) step.classList.add("active");
    step.textContent = stage.label;
    els.v2ProgressSteps.appendChild(step);
  });
}

function v2ProgressElapsedLabel() {
  if (!v2State.progressStartedAt) return "";
  const seconds = Math.max(0, Math.round((Date.now() - v2State.progressStartedAt) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ${seconds % 60}s`;
}

function v2ClaudeProgressSummary(run = v2State.currentRun) {
  const summary = run?.progress_summary;
  return summary && typeof summary === "object" ? summary : null;
}

function v2ClaudeProgressEvents(run = v2State.currentRun) {
  return Array.isArray(run?.progress_events) ? run.progress_events : [];
}

function v2DurationFromMs(ms) {
  const value = Number(ms);
  if (!Number.isFinite(value) || value <= 0) return "";
  const seconds = Math.round(value / 1000);
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function updateV2ProgressFromRun(run) {
  const statusStage = v2StatusStageMap[run?.status] || "planning";
  const stageKey = refineV2ProgressStage(statusStage, run);
  setV2Progress(stageKey, v2ProgressDetailForRun(stageKey, run), v2ProgressTypeForRun(run));
}

function refineV2ProgressStage(stageKey, run) {
  if (run?.status === "planning") {
    if (run.prompt_plan || run.orchestrator_decision?.final_prompt) return "composing_prompt";
    if ((run.selected_cases || []).length) return "retrieving_cases";
  }
  if (run?.status === "completed") return "completed";
  if (run?.status === "failed" || run?.status === "cancelled" || run?.status === "blocked_by_policy") return "failed";
  return stageKey;
}

function v2ProgressDetailForRun(stageKey, run) {
  const decision = run?.orchestrator_decision;
  const claudeProgress = v2ClaudeProgressSummary(run);
  const jobs = run?.generation_jobs || [];
  const outputs = jobs.flatMap((job) => job.outputs || []);
  const waitingMessage = v2QueuedRetryMessage(run);
  if (run?.status === "failed") return run.next_actions?.[0] || "任务失败，已停止生成。";
  if (run?.status === "blocked_by_policy") return "安全策略要求停止本次生成。";
  if (run?.status === "waiting_for_user") return "需要用户确认后继续。";
  if (run?.status === "completed") return outputs.length ? `流程完成，共得到 ${outputs.length} 张输出。` : "流程结束。";
  if (waitingMessage) return waitingMessage;
  if (stageKey === "composing_prompt" && claudeProgress?.message) {
    const elapsed = v2DurationFromMs(claudeProgress.elapsed_ms);
    return elapsed ? `${claudeProgress.message} · 规划累计 ${elapsed}` : claudeProgress.message;
  }
  if (decision?.fallback_reason) return v2FallbackReasonLabel(decision.fallback_reason);
  if (decision?.semantic_cache_hit || decision?.cache_hit) return "命中中枢缓存，正在快速复用高质量提示词。";
  if (stageKey === "queued") return "任务已提交，正在进入 Agent 流程。";
  if (stageKey === "planning") return "思考模型正在理解需求并制定策略。";
  if (stageKey === "retrieving_cases") return `已匹配 ${(run?.selected_cases || []).length} 个案例，正在提炼可复用特征。`;
  if (stageKey === "composing_prompt") return "正在生成精简、可直接交给 Image 引擎的最终提示词。";
  if (stageKey === "safety_checking") return "正在检查提示词、素材绑定和生图通道是否可以安全执行。";
  if (stageKey === "generating") return `正在调用生图引擎，已返回 ${outputs.length} 张。`;
  if (stageKey === "reviewing") return outputs.length ? `已生成 ${outputs.length} 张，正在做质量复检。` : "正在等待出图结果并准备复检。";
  return "V2.0 Agent 正在处理。";
}

function v2ProgressTypeForRun(run) {
  if (run?.status === "failed" || run?.status === "cancelled") return "error";
  if (run?.status === "blocked_by_policy" || run?.status === "waiting_for_user") return "warning";
  if (run?.status === "completed") return "success";
  if (v2QueuedRetryMessage(run)) return "warning";
  if (run?.orchestrator_decision?.fallback_reason) return "warning";
  return "info";
}

function v2QueuedRetryMessage(run) {
  if (!run || run.status === "completed" || run.status === "failed") return "";
  const bridgeWaitMessage = v2BridgeWaitMessage(run);
  if (bridgeWaitMessage) return bridgeWaitMessage;
  const actions = Array.isArray(run.next_actions) ? run.next_actions : [];
  const message = String(actions[0] || "").trim();
  if (!message) return "";
  if (/上游|线路|额度|限流|队列|自动重试|稍后重试|暂时不可用|rate limit|retry/i.test(message)) {
    return message;
  }
  const job = (run.generation_jobs || [])[0];
  const error = job?.error || {};
  if (error.retryable || error.error_code === "provider_rate_limit") {
    return message || "上游暂时不可用，任务已保留在队列中，稍后自动重试。";
  }
  return "";
}

function v2BridgeWaitMessage(run) {
  const jobs = Array.isArray(run?.generation_jobs) ? run.generation_jobs : [];
  const job = jobs.find((item) => item?.provider_id === "render_bridge"
    && item?.error?.error_code === "bridge_wait");
  if (!job) return "";
  if (job.error?.detail?.attention_code === "codex_turn_timed_out") {
    return "Codex 生图超过 600 秒；本机进程已停止，Bridge 确认后已释放执行名额，但上游可能仍完成。重新生成可能产生重复结果；本任务不会自动切换 API。";
  }
  if (job.error?.detail?.attention_code === "codex_turn_timeout_unconfirmed") {
    return "Codex 生图超过 600 秒，但 Bridge 未能确认本机进程已退出；名额仍被占用并等待对账。本任务不会自动切换 API。";
  }
  if (job.error?.detail?.attention_code === "execution_reconciliation_overdue") {
    return "执行租约已过期，但没有证据证明上游执行已停止。任务仍保留在 Bridge 中，请核对同一任务。";
  }
  const action = String(run?.next_actions?.[0] || "").trim();
  if (action) return action;
  const state = String(job.error?.detail?.state || "");
  if (state === "awaiting_user") return "Render Bridge 等待人工处理；系统会保留并查询同一任务。";
  if (["execution_unknown", "bridge_submission_unknown"].includes(state)) {
    return "Render Bridge 尚未确认原任务结果；系统会继续对账，不会重新生图或切换 API。";
  }
  return "Render Bridge 尚未返回最终结果；系统会继续查询同一任务。";
}

function v2FallbackReasonLabel(reason) {
  const text = String(reason || "");
  if (/claude_timeout|TimeoutExpired/i.test(text)) {
    return "思考模型触达时间边界，系统应压缩续跑；若仍无可恢复结果则停止出图。";
  }
  if (/claude_output_token_limit|output token maximum|MAX_OUTPUT_TOKENS/i.test(text)) {
    return "思考模型输出触达上限，系统应压缩续跑；若仍无可恢复结果则停止出图。";
  }
  if (/kimi_context_canceled|context canceled|kimi/i.test(text)) {
    return "Kimi 连接暂时不可用。";
  }
  if (/claude_api_error|api error/i.test(text)) {
    return "思考模型暂时不可用，系统会尝试备用源接力；无可恢复结果则停止出图。";
  }
  return "思考模型未产出可恢复结果，流程已按中枢原则处理。";
}

async function runV2Creative(options = {}) {
  if (options instanceof Event) options = {};
  if (v2State.submitting || (options.progressTarget !== "simple-v2" && simpleModeState.v2.running)) return;
  const receiptOnly = globalThis.AlchemyReceipts?.pending("v2", getVeyraToken);
  const token = globalThis.getVeyraToken?.();
  const prompt = receiptOnly ? "" : buildV2UserPrompt();
  if (!receiptOnly && !v2HasGenerationInput(prompt)) {
    updateV2Notice("信息不全：请先填写提示词，或选择案例模板/上传素材后再生成。", "warning");
    showGlobalToast("请先补全生图信息。", "error");
    els.v2PromptInput?.focus();
    return;
  }
  const imageProvider = v2RequestedImageProvider(v2State.modelSettings || {});
  if (!receiptOnly && imageProvider === "mock_image") {
    updateV2Notice("当前选择的是 Mock 测试通道，会快速生成占位图；需要真实生图请切换到 OpenAI 或 Gemini。", "warning");
  }
  v2State.submitting = true;
  toggleV2Loading(true);
  if (shouldShowV2ProfessionalProgress(options)) {
    startV2Progress("queued", receiptOnly ? "正在找回原任务的提交回执，请稍候。" : "正在提交任务到 V2.0 Agent。");
  }
  renderV2RunPlaceholder();
  try {
    let queuedRun;
    if (receiptOnly) {
      queuedRun = await submitV2Run(null, receiptOnly, true);
    } else {
      const pendingUploads = v2State.pendingAssetUploads;
      while (pendingUploads.size) {
        updateV2Notice("正在等待本次素材上传完成。", "info");
        await Promise.allSettled(pendingUploads);
      }
      if (pendingUploads !== v2State.pendingAssetUploads) {
        throw new Error("素材已清空，请确认当前需求后重新生成。");
      }
      if (v2State.failedAssetUploads.size) {
        throw new Error("请重传或移除上传失败的素材，再生成图片。");
      }
      const favoriteReferenceAsset = await ensureV2FavoriteReferenceAsset();
      if (pendingUploads !== v2State.pendingAssetUploads || pendingUploads.size || v2State.failedAssetUploads.size) {
        throw new Error("素材状态已更改，请确认后重新生成。");
      }
      const assetPayload = [...v2FavoriteReferencePayload(favoriteReferenceAsset), ...v2AssetPayload()];
      const templateCaseId = favoriteReferenceAsset ? null : v2State.selectedTemplateId;
      const output = {
        count: Number(els.v2CountInput.value),
        quality: "high",
        output_format: "png",
        provider_hint: imageProvider || "auto",
      };
      if (v2State.selectedRatio) {
        output.aspect_ratio = v2State.selectedRatio;
      }
      const promptTransformMode = v2PromptTransformMode();
      if (promptTransformMode !== "auto") {
        output.prompt_transform_mode = promptTransformMode;
      }
      if (token !== globalThis.getVeyraToken?.()) throw new Error("Account changed. Check the original account’s history.");
      queuedRun = await submitV2Run({
        user_prompt: prompt,
        mode_hint: templateCaseId ? "template_customize" : "smart_enhance",
        template_case_id: templateCaseId,
        assets: assetPayload,
        edit_source_asset_id: v2State.editSourceAssetId || favoriteReferenceAsset?.asset_id || null,
        output,
      }, null, true);
    }
    v2State.currentRun = queuedRun;
    els.v2TraceId.textContent = queuedRun.trace_id || queuedRun.run_id || "planning";
    options.onRunUpdate?.(queuedRun);
    if (shouldShowV2ProfessionalProgress(options)) {
      setV2Progress("planning", "任务已创建，思考模型开始规划。", "info", { forceNotice: true });
    }
    const run = await pollV2Run(queuedRun.run_id, options, queuedRun, !receiptOnly);
    v2State.currentRun = run;
    renderV2Run(run);
    const notice = v2RunNotice(run);
    updateV2Notice(notice.message, notice.type);
    if (shouldShowV2ProfessionalProgress(options)) {
      finishV2Progress(v2StatusStageMap[run.status] || "completed", notice.message, notice.type);
    }
    if (run.status === "completed" && notice.type === "success") {
      showGlobalToast("V2.0 Agent 已完成出图流程。");
    } else {
      showGlobalToast(notice.message, notice.type);
    }
    if (run.generation_jobs?.some(job => job.outputs?.length)) scrollV2HomeResultsIntoView(run);
    await loadV2History({ silent: true, invalidate: true });
    await refreshVeyraAccountPanelAfterHistoryChange();
    return run;
  } catch (error) {
    if (error.pollPaused) {
      if (shouldShowV2ProfessionalProgress(options)) finishV2Progress("queued", error.message, "warning");
      options.onPollPaused?.(error.message);
      updateV2Notice(error.message, "warning");
      return null;
    }
    if (error.pendingReceipt) {
      const message = "上次提交待确认，查询不会再次扣费。";
      if (shouldShowV2ProfessionalProgress(options)) finishV2Progress("queued", message, "warning");
      updateV2Notice(message, "warning");
      return null;
    }
    const message = `V2.0 Agent 失败：${friendlyError(error)}`;
    if (shouldShowV2ProfessionalProgress(options)) {
      finishV2Progress("failed", message, "error");
    }
    updateV2Notice(message, "error");
    clearV2RunResult();
    return null;
  } finally {
    if (shouldShowV2ProfessionalProgress(options)) {
      clearV2ProgressTimer();
    }
    v2State.submitting = false;
    toggleV2Loading(false);
  }
}

async function submitV2Run(body, receiptOnly = null, followRun = false) {
  return globalThis.postAlchemyTask(v2Request, "/creative/runs/async", {
    method: "POST", taskSubmission: "v2", body, receiptOnly, followRun,
    onRecover: async () => {
      updateV2Notice("正在找回原任务的提交回执，请稍候。", "info");
      await v2Delay(2500);
    },
  }, getVeyraToken);
}

async function pollV2Run(runId, options = {}, initial = {run_id: runId}, fresh = false) {
  const showProfessionalProgress = shouldShowV2ProfessionalProgress(options);
  return globalThis.AlchemyReceipts.followV2(initial, fresh, getVeyraToken, {
    read: () => readWithTimeout(v2Request, "/creative/runs/" + encodeURIComponent(runId)),
    delay: v2Delay,
    terminal: v2IsTerminalRun,
    settlement: run => globalThis.syncAlchemySettlement?.("V2", run, v2Request),
    retry: errors => {
      const detail = "暂时读不到任务状态，稍后将自动重试。";
      if (showProfessionalProgress) {
        setV2Progress(v2State.progressStageKey || "planning", detail, "warning", { forceNotice: errors === 1 });
      } else {
        setSimpleProgress("v2", simpleModeState.v2.progressStageKey || "planning", detail, { type: "warning" });
      }
    },
    update: (run, attempt) => {
      v2State.currentRun = run;
      els.v2TraceId.textContent = run.trace_id || run.run_id || "planning";
      options.onRunUpdate?.(run);
      if (showProfessionalProgress) {
        updateV2ProgressFromRun(run);
      }
      if (attempt === v2RunLongWaitAttempt || (attempt > v2RunLongWaitAttempt && attempt % 30 === 0)) {
        const stage = refineV2ProgressStage(v2StatusStageMap[run.status] || "planning", run);
        const longWaitDetail = v2BridgeWaitMessage(run) || "后台仍在运行，页面会持续刷新直到任务明确完成或失败；真实出图可能需要数分钟。";
        if (showProfessionalProgress) {
          setV2Progress(stage, longWaitDetail, "info", { forceNotice: true });
        } else {
          setSimpleProgress("v2", stage, longWaitDetail);
        }
      }
      if (run.prompt_plan || run.orchestrator_decision || run.generation_jobs?.length || run.progress_summary?.message || run.progress_events?.length) {
        renderV2Run(run);
      }
    },
  });
}

function v2Delay(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function v2IsTerminalRun(run) {
  return ["completed", "failed", "cancelled", "blocked_by_policy", "waiting_for_user"].includes(run?.status);
}

function buildV2UserPrompt() {
  const base = els.v2PromptInput.value.trim();
  const variables = [
    els.v2SubjectInput?.value.trim() ? `替换主体：${els.v2SubjectInput.value.trim()}` : "",
    els.v2StyleInput?.value.trim() ? `想要的感觉：${els.v2StyleInput.value.trim()}` : "",
    els.v2UseCaseInput?.value.trim() ? `使用场景：${els.v2UseCaseInput.value.trim()}` : "",
  ].filter(Boolean);
  return variables.length ? `${base}\n${variables.join("\n")}` : base;
}

function v2HasGenerationInput(prompt = "") {
  return Boolean(String(prompt || "").trim() || v2State.selectedTemplateId || v2State.favoriteReferenceItem
    || v2State.uploadedAssets.length || v2State.pendingAssetUploads.size || v2State.failedAssetUploads.size);
}

function setV2PromptTransformMode(mode) {
  const nextMode = Object.prototype.hasOwnProperty.call(v2PromptTransformModes, mode) ? mode : "auto";
  v2State.promptTransformMode = nextMode;
  document.querySelectorAll("[data-v2-prompt-transform]").forEach((button) => {
    const active = button.dataset.v2PromptTransform === nextMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-checked", String(active));
  });
  if (els.v2PromptTransformState) {
    els.v2PromptTransformState.textContent = v2PromptTransformModes[nextMode].label;
  }
  updateV2PromptTransformHint();
}

function v2PromptTransformMode() {
  const mode = v2State.promptTransformMode || "auto";
  return Object.prototype.hasOwnProperty.call(v2PromptTransformModes, mode) ? mode : "auto";
}

function hydrateV2PromptTransformButtons() {
  document.querySelectorAll("[data-v2-prompt-transform]").forEach((button) => {
    const mode = button.dataset.v2PromptTransform || "auto";
    const profile = v2PromptTransformModes[mode];
    if (!profile) return;
    button.textContent = profile.label;
    button.dataset.tooltip = profile.hint;
    button.setAttribute("aria-label", `${profile.label}：${profile.hint}`);
    button.title = profile.hint;
  });
}

function v2SizeLabel(value) {
  const labels = {
    "": "自动画幅",
    "1024x1536": "竖版",
    "1024x1024": "方图",
    "1536x1024": "横版",
  };
  return labels[value || ""] || value || "自动画幅";
}

function hydrateV2AspectButtons() {
  document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
    const value = button.dataset.v2Ratio || "";
    const hints = {
      "": "不锁定尺寸，可能随模板、生图引擎或探索模式变化。",
      "1024x1536": "锁定竖版输出：1024x1536。探索模式只改变创意路径，不改变画幅。",
      "1024x1024": "锁定方图输出：1024x1024。探索模式只改变创意路径，不改变画幅。",
      "1536x1024": "锁定横版输出：1536x1024。探索模式只改变创意路径，不改变画幅。",
    };
    button.textContent = v2SizeLabel(value).replace("画幅", "");
    button.title = hints[value] || value;
    button.setAttribute("aria-label", `${v2SizeLabel(value)}：${hints[value] || "手动画幅锁定。"}`);
  });
}

function updateV2PromptTransformHint() {
  if (!els.v2PromptTransformHint) return;
  const mode = v2PromptTransformMode();
  els.v2PromptTransformHint.textContent = v2PromptTransformModes[mode]?.hint || "";
}

function v2RunNotice(run) {
  const decision = run?.orchestrator_decision;
  if (run?.status === "failed") {
    if (run.failure_code === "v2_reference_unavailable") {
      return { message: "有参考图不可用，请检查素材是否已上传完成。本次未提交生图。", type: "error" };
    }
    if (run.failure_code && run.next_actions?.[0]) {
      return { message: run.next_actions[0], type: "error" };
    }
    return { message: `V2.0 Agent 失败：${run.next_actions?.[0] || "任务未完成"}。`, type: "error" };
  }
  if (run?.status === "blocked_by_policy") {
    return { message: "V2.0 已根据安全策略阻断本次请求。", type: "warning" };
  }
  if (run?.status === "waiting_for_user") {
    return { message: run.next_actions?.[0] || "V2.0 需要用户确认后才能继续生成。", type: "warning" };
  }
  if (run?.status === "cancelled") return { message: "任务已取消。", type: "warning" };
  const job = run?.generation_jobs?.[0];
  if (job?.status === "failed") {
    return { message: `V2.0 Agent 失败：${job.error?.message || "真实出图未完成"}。`, type: "error" };
  }
  if (job?.error && job.outputs?.length) {
    return { message: "真实出图失败，已使用 V2.0 mock 兜底。", type: "warning" };
  }
  const liveCount = (job?.outputs || []).filter((output) => output.metadata?.live).length;
  if (liveCount) {
    const reviews = (job?.outputs || []).filter((output) => output.metadata?.live).map((output) => output.review);
    if (reviews.some((review) => review?.analysis_mode === "vision_pending")) {
      return { message: `已生成 ${liveCount} 张，正在做质量复检，图片可查看。`, type: "info" };
    }
    const needsReview = reviews.filter((review) => review?.analysis_mode === "vision_model" && review.decision !== "pass");
    if (needsReview.length) {
      return { message: `已生成 ${liveCount} 张，${needsReview.length} 张视觉审核需确认，图片已保留；可在图片下查看审核说明。`, type: "warning" };
    }
    if (reviews.some((review) => review?.analysis_mode !== "vision_model")) {
      return { message: `已生成 ${liveCount} 张，视觉审核未完成核实，待人工确认，图片已保留。`, type: "warning" };
    }
    const brain = decision?.cache_hit ? "命中中枢缓存" : decision?.provider === "claude-code" ? "思考模型已参与" : "中枢已完成";
    return { message: `V2.0 Agent 已生成 ${liveCount} 张，视觉审核通过，${v2ProviderResultText(job, job.outputs?.[0])}，${brain}。`, type: "success" };
  }
  if (decision?.fallback_reason) {
    return { message: `V2.0 ${v2FallbackReasonLabel(decision.fallback_reason)}`, type: "warning" };
  }
  return { message: `V2.0 Agent 已完成：${run.mode}。`, type: "success" };
}

function renderV2RunPlaceholder() {
  els.v2TraceId.textContent = "planning";
  els.v2SelectedCases.classList.add("empty-v2-list");
  els.v2SelectedCases.innerHTML = "";
  renderV2Brain({ invocation_status: "planning", provider: "claude-code" });
  globalThis.AlchemyLocale?.preserve(els.v2PromptPlan, false);
  els.v2PromptPlan.textContent = "正在组合提示词。";
  els.v2Outputs.classList.add("empty-v2-list");
  els.v2Outputs.innerHTML = "";
}

function renderV2Run(run) {
  els.v2TraceId.textContent = run.trace_id || run.run_id || "-";
  renderV2SelectedCases(run.selected_cases || []);
  renderV2Brain(run.orchestrator_decision, v2State.orchestratorStatus);
  renderV2PromptPlan(run.prompt_plan, run);
  const jobs = run.generation_jobs || [];
  const outputs = jobs.flatMap((job) => job.outputs || []);
  renderV2Outputs(outputs, jobs[0]);
}

function scrollV2HomeResultsIntoView(run) {
  const outputs = (run?.generation_jobs || []).flatMap((job) => job.outputs || []);
  if (!outputs.length) return;
  const resultSection = els.v2Outputs?.closest(".gallery-wrap");
  resultSection?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderV2SelectedCases(cases) {
  els.v2SelectedCases.innerHTML = "";
  els.v2SelectedCases.classList.toggle("empty-v2-list", cases.length === 0);
  cases.forEach((item) => {
    const row = document.createElement("div");
    row.className = "v2-case-row";
    const title = document.createElement("strong");
    title.textContent = item.title || item.case_id;
    const reason = document.createElement("span");
    reason.textContent = v2ReasonLabel(item.why_selected) || item.category || item.case_id;
    row.append(title, reason);
    const profileTags = document.createElement("div");
    profileTags.className = "v2-tag-row";
    (item.profile_tags || []).slice(0, 5).forEach((tag) => {
      const pill = document.createElement("span");
      pill.textContent = v2DisplayLabel(tag);
      profileTags.appendChild(pill);
    });
    if (profileTags.childElementCount) row.appendChild(profileTags);
    els.v2SelectedCases.appendChild(row);
  });
}

function renderV2Brain(decision, status = null) {
  if (!els.v2BrainPanel) return;
  els.v2BrainPanel.innerHTML = "";
  const rows = [];
  const claudeProgress = v2ClaudeProgressSummary();
  const claudeEvents = v2ClaudeProgressEvents();
  if (decision) {
    const directives = decision.prompt_directives || {};
    const variables = v2State.currentRun?.prompt_plan?.user_variables || {};
    const uploadedAssets = Array.isArray(variables.uploaded_assets) ? variables.uploaded_assets : [];
    const providerPlan = variables.provider_input_plan || variables.asset_binding_plan?.provider_input_plan || {};
    const provider =
      decision.provider === "claude-code"
        ? decision.cache_hit
          ? "复用规划缓存"
          : [...(decision.claude_stage_trace || [])].reverse().find((event) => event.status === "success" && event.model)?.model
            || claudeProgress?.model || "思考模型"
        : "安全回退";
    const selectedCaseCount = Array.isArray(decision.selected_case_ids) ? decision.selected_case_ids.length : 0;
    const caseSource = v2CaseIntelligenceSourceLabel(v2State.modelSettings?.case_intelligence_provider || "rules");
    rows.push(["中枢", provider, decision.fallback_reason ? "warn" : "ok"]);
    rows.push(["状态", v2BrainStatusLabel(decision), decision.fallback_reason ? "warn" : "ok"]);
    rows.push(["案例", selectedCaseCount ? `参考 ${selectedCaseCount} 个案例` : caseSource, ""]);
    if (uploadedAssets.length) rows.push(["素材", `已绑定 ${uploadedAssets.length} 张上传图片`, "ok"]);
    if (providerPlan.reference_image_count) {
      rows.push(["图像输入", `参考图 ${providerPlan.reference_image_count} 张 · ${providerInputOperationLabel(providerPlan.operation)}`, "ok"]);
    }
    if (directives.visual_strategy) rows.push(["策略", directives.visual_strategy, ""]);
    else if (directives.case_selection_rationale) rows.push(["策略", directives.case_selection_rationale, ""]);
    if (decision.fallback_reason) rows.push(["提示", v2FallbackReasonLabel(decision.fallback_reason), "warn"]);
  } else if (status) {
    const caseSource = v2CaseIntelligenceSourceLabel(v2State.modelSettings?.case_intelligence_provider || "rules");
    const caseCount = Array.isArray(v2State.templates) ? v2State.templates.length : 0;
    rows.push(["中枢", status.enabled ? "已开启智能规划" : "安全回退模式", status.enabled ? "ok" : "warn"]);
    rows.push(["状态", status.enabled ? "待命" : "备用流程待命", status.enabled ? "ok" : "warn"]);
    rows.push(["案例", caseCount ? `${caseSource} · ${caseCount} 个案例` : caseSource, ""]);
  }
  if (claudeProgress?.message) {
    const isWarn = ["error", "failed", "missing_decision"].includes(claudeProgress.status);
    rows.push(["规划阶段", claudeProgress.message, isWarn ? "warn" : "ok"]);
    const elapsed = v2DurationFromMs(claudeProgress.elapsed_ms);
    const meta = [
      elapsed ? `累计 ${elapsed}` : "",
      claudeProgress.finished_stage_count ? `完成 ${claudeProgress.finished_stage_count} 段` : "",
      claudeProgress.retry_count ? `压缩续跑 ${claudeProgress.retry_count} 次` : "",
      claudeProgress.fallback_count ? `备用接力 ${claudeProgress.fallback_count} 次` : "",
    ].filter(Boolean);
    if (meta.length) rows.push(["规划耗时", meta.join(" · "), isWarn ? "warn" : ""]);
    claudeEvents.slice(-3).forEach((event) => {
      const duration = v2DurationFromMs(event.duration_ms);
      const value = `${event.stage_label || event.stage || "思考模型"} · ${event.status || ""}${duration ? ` · ${duration}` : ""}`;
      const tone = ["error", "failed", "missing_decision"].includes(event.status) ? "warn" : "";
      rows.push(["最近", value, tone]);
    });
  }
  els.v2BrainPanel.classList.toggle("empty-v2-list", rows.length === 0);
  if (rows.length === 0) {
    els.v2BrainPanel.textContent = "等待 Agent 判断。";
    return;
  }
  rows.forEach(([label, value, tone]) => {
    const row = document.createElement("div");
    row.className = `v2-brain-row ${tone ? `status-${tone}` : ""}`.trim();
    const strong = document.createElement("strong");
    strong.textContent = label;
    const span = document.createElement("span");
    span.textContent = value || "-";
    row.append(strong, span);
    els.v2BrainPanel.appendChild(row);
  });
}

function v2BrainStatusLabel(decision) {
  const status = decision?.invocation_status || "unknown";
  if (status === "success") return "规划完成";
  if (status === "cache_hit") return "命中缓存";
  if (status === "fallback") return "已回退";
  if (status === "disabled") return "未启用";
  if (status === "planning") return "中枢规划中";
  return status;
}

function v2PlanVariables(plan) {
  return plan?.user_variables || plan?.variables || {};
}

function v2FirstGenerationJob(run) {
  const jobs = Array.isArray(run?.generation_jobs) ? run.generation_jobs : [];
  return jobs.find((job) => v2PlanVariables(job?.prompt_plan).prompt_transform) || jobs.find((job) => job?.prompt_plan) || null;
}

function v2PromptTransformMetadata(plan, run = v2State.currentRun) {
  const variables = v2PlanVariables(plan);
  const jobVariables = v2PlanVariables(v2FirstGenerationJob(run)?.prompt_plan);
  return variables.prompt_transform || jobVariables.prompt_transform || null;
}

function v2GenerationPromptFromPlan(plan, run = v2State.currentRun) {
  const variables = v2PlanVariables(plan);
  const jobVariables = v2PlanVariables(v2FirstGenerationJob(run)?.prompt_plan);
  return v2CleanPromptText(variables.generation_prompt || jobVariables.generation_prompt || "");
}

function v2PromptTransformLabel(mode, fidelity) {
  const normalized = String(mode || "").toLowerCase();
  if (normalized && v2PromptTransformModes[normalized]) return v2PromptTransformModes[normalized].label;
  if (fidelity === "strict") return v2PromptTransformModes.enhanced.label;
  if (fidelity === "original") return v2PromptTransformModes.stable.label;
  if (fidelity === "off") return v2PromptTransformModes.exploration.label;
  return v2PromptTransformModes.auto.label;
}

function v2PromptTransformStatus(transform) {
  if (!transform) return "等待生成";
  if (transform.fallback_used) return "已回退";
  return transform.applied ? "已应用" : "未改写";
}

function v2PromptPreviewText(text, limit = 900) {
  const value = v2CleanPromptText(text);
  if (!value || value.length <= limit) return value;
  return `${value.slice(0, limit).trimEnd()}\n...`;
}

function v2PromptTransformPlanLines(transform, plan, run) {
  const variables = v2PlanVariables(plan);
  const requested = variables.prompt_transform_mode || "auto";
  const lines = [];
  if (!transform) {
    lines.push(`Prompt Transform: ${v2PromptTransformLabel(requested, "")} · 待生成`);
    return lines;
  }
  const label = v2PromptTransformLabel(transform.transform_mode, transform.fidelity_mode);
  lines.push(`Prompt Transform: ${label} · ${v2PromptTransformStatus(transform)}`);
  if (Number(transform.constraint_count || 0) > 0) {
    lines.push(`Hard Constraints: ${transform.constraint_count}`);
    (transform.constraints || []).slice(0, 6).forEach((item) => lines.push(`- ${item}`));
  }
  const generationPrompt = v2GenerationPromptFromPlan(plan, run);
  const originalPrompt = v2CleanPromptText(plan?.prompt || "");
  if (generationPrompt && generationPrompt !== originalPrompt) {
    lines.push("最终提示词预览:");
    lines.push(v2PromptPreviewText(generationPrompt));
  }
  return lines;
}

function promptUiLabel(label) {
  return globalThis.AlchemyLocale?.translate(label) ?? label;
}

function v2PromptTransformText(transform) {
  if (!transform) return "";
  const lines = [
    "提示词转换",
    `${v2PromptTransformLabel(transform.transform_mode, transform.fidelity_mode)} · ${v2PromptTransformStatus(transform)}`,
  ];
  if (Number(transform.constraint_count || 0) > 0) {
    lines.push(`硬约束 ${transform.constraint_count} 条`);
    (transform.constraints || []).slice(0, 8).forEach((item) => lines.push(`- ${item}`));
  }
  if (transform.fallback_used && transform.error) {
    lines.push(`回退原因：${transform.error}`);
  }
  return lines.join("\n");
}

function renderV2PromptPlan(plan, run = v2State.currentRun) {
  if (!plan) {
    const claudeProgress = v2ClaudeProgressSummary(run);
    if (claudeProgress?.message) {
      const events = v2ClaudeProgressEvents(run).slice(-5);
      const elapsed = v2DurationFromMs(claudeProgress.elapsed_ms);
      const lines = [
        "规划进度",
        claudeProgress.message,
        elapsed ? `累计耗时: ${elapsed}` : "",
        claudeProgress.retry_count ? `压缩续跑: ${claudeProgress.retry_count} 次` : "",
        claudeProgress.fallback_count ? `备用接力: ${claudeProgress.fallback_count} 次` : "",
        "",
        ...events.map((event) => {
          const duration = v2DurationFromMs(event.duration_ms);
          return `- ${event.stage_label || event.stage || "思考模型"} · ${event.status || "-"}${duration ? ` · ${duration}` : ""}`;
        }),
      ].filter((line, index, list) => line || list[index - 1]);
      globalThis.AlchemyLocale?.preserve(els.v2PromptPlan, false);
      els.v2PromptPlan.textContent = lines.join("\n");
      return;
    }
    globalThis.AlchemyLocale?.preserve(els.v2PromptPlan, false);
    els.v2PromptPlan.textContent = "正在等待提示词计划。";
    return;
  }
  const variables = plan.user_variables || plan.variables || {};
  const providerPlan = variables.provider_input_plan || variables.asset_binding_plan?.provider_input_plan || null;
  const uploadedAssets = Array.isArray(variables.uploaded_assets) ? variables.uploaded_assets : [];
  const bindingPlan = variables.asset_binding_plan || null;
  const transformLines = v2PromptTransformPlanLines(v2PromptTransformMetadata(plan, run), plan, run);
  const assetLines = [];
  if (variables.template_lock_enabled) {
    assetLines.push("Template Lock: 已启用，手选案例优先锁定画面框架。");
  }
  if (uploadedAssets.length) {
    assetLines.push(`Uploaded Assets: ${uploadedAssets.length} 张`);
    uploadedAssets.slice(0, 4).forEach((asset) => {
      assetLines.push(`- ${assetRoleLabel(asset.role)} · ${asset.filename || asset.asset_id}`);
    });
  }
  if (providerPlan?.reference_image_count) {
    assetLines.push(`生成输入: ${providerInputOperationLabel(providerPlan.operation)} · 参考图 ${providerPlan.reference_image_count} 张`);
  }
  if (Array.isArray(providerPlan?.placement_targets) && providerPlan.placement_targets.length) {
    assetLines.push("融合意图:");
    providerPlan.placement_targets.slice(0, 4).forEach((target) => {
      const mode = assetFusionModeLabel(target.fusion_mode);
      const label = target.target_label || target.target_surface || "-";
      assetLines.push(`- ${assetRoleLabel(target.role)} · ${mode} · ${label}`);
    });
  } else if (Array.isArray(bindingPlan?.bindings) && bindingPlan.bindings.length) {
    assetLines.push("融合意图:");
    bindingPlan.bindings.slice(0, 4).forEach((binding) => {
      const mode = assetFusionModeLabel(binding.fusion_mode);
      const placement = binding.placement_intent || {};
      const label = placement.target_label || binding.target_surface || "-";
      assetLines.push(`- ${assetRoleLabel(binding.role)} · ${mode} · ${label}`);
    });
  }
  if (Array.isArray(bindingPlan?.conflicts) && bindingPlan.conflicts.length) {
    assetLines.push(`Conflict Policy: ${bindingPlan.conflicts[0].resolution || "保持模板优先，素材填槽"}`);
  }
  const lines = [
    plan.prompt,
    ...(transformLines.length ? ["", transformLines.join("\n")] : []),
    "",
    `Negative: ${plan.negative_prompt || "-"}`,
    "",
    `Mode: ${plan.mode}`,
    `Aspect: ${v2AspectDisplay(plan)}`,
    `Count: ${plan.provider_parameters?.count || "-"}`,
    ...(assetLines.length ? ["", assetLines.join("\n")] : []),
    "",
    plan.explanation || "",
  ].filter((line, index, list) => line || list[index - 1]);
  if (globalThis.AlchemyLocale?.showPlan) {
    globalThis.AlchemyLocale.showPlan(els.v2PromptPlan, lines);
  } else {
    els.v2PromptPlan.textContent = lines.join("\n");
  }
}

function v2AspectDisplay(plan) {
  const lock = plan?.user_variables?.aspect_lock || {};
  const provider = plan?.provider_parameters || {};
  if (lock.locked) {
    const value = lock.value || provider.size || provider.aspect_ratio || "-";
    const ratio = lock.aspect_ratio ? ` · ${lock.aspect_ratio}` : "";
    return `${value}${ratio} (locked)`;
  }
  return provider.aspect_ratio || provider.size || "auto";
}

function renderV2Outputs(outputs, job) {
  els.v2Outputs.innerHTML = "";
  els.v2Outputs.classList.toggle("empty-v2-list", outputs.length === 0 && !job?.error);
  outputs.forEach((output, index) => {
    const card = document.createElement("article");
    card.className = "v2-output-card";
    const preview = document.createElement("button");
    preview.className = output.metadata?.mock ? "v2-live-preview v2-mock-preview" : "v2-live-preview";
    preview.type = "button";
    const image = document.createElement("img");
    image.alt = `2.0 生成结果 ${index + 1}`;
    image.loading = "lazy";
    image.decoding = "async";
    bindImageWithFallback(image, v2OutputImageCandidates(output), { emptyAlt: image.alt });
    preview.appendChild(image);
    preview.addEventListener("click", () => {
      openImageLightbox({
        id: output.output_id,
        title: `2.0 生成结果 ${index + 1}`,
        url: v2OutputImageUrl(output, { thumbnail: false }),
        downloadUrl: v2ExplicitDownloadUrl(output),
        thumbnailUrl: v2OutputImageUrl(output),
        previewUrl: v2OutputPreviewCandidates(output)[0] || v2OutputImageUrl(output),
        v2Preview: true,
        format: v2OutputFormat(output),
        meta: v2ProviderResultText(job, output),
        v2Review: output.review,
        promptText: v2PromptTextFromJob(job),
      });
    });
    const meta = document.createElement("div");
    meta.className = "v2-output-meta";
    const title = document.createElement("strong");
    title.textContent = `生成结果 ${index + 1}`;
    const detail = document.createElement("span");
    detail.className = `v2-route-badge ${generatedImageRoute(output, job)}`;
    detail.textContent = `生成方式：${v2ProviderResultText(job, output)}`;
    const review = output.review;
    meta.append(title, detail);
    appendV2ReviewDetails(meta, review);
    card.append(preview, meta);
    els.v2Outputs.appendChild(card);
  });
  if (job?.error) {
    const error = document.createElement("p");
    error.className = "v2-output-error";
    error.textContent = job.error.message || "真实出图失败，已使用兜底输出。";
    els.v2Outputs.appendChild(error);
  }
}

function renderV2History(items) {
  if (!historyDemandVisible("v2") || els.v2HistoryGrid?.closest("[hidden]")) return;
  if (!els.v2HistoryGrid) return;
  clearHistoryMedia(els.v2HistoryGrid);
  if (historyDemandState("v2").mode !== (historyFavoritesDemanded("v2") ? "favorites" : "all")) items = [];
  const renderableItems = items.filter((item) => isRenderableV2HistoryImage(item));
  const visibleItems = renderableItems.filter((item) => !v2State.historyFavoritesOnly || item.favorite);
  const hiddenMockCount = items.length - renderableItems.length;
  const renderLimit = Math.min(historyWindowSize, v2State.historyRenderLimit, visibleItems.length);
  const renderedItems = visibleItems.slice(0, renderLimit);
  els.v2HistoryCount.textContent = historyWindowLabel("v2", renderLimit);
  els.v2HistoryGrid.classList.toggle("empty-v2-list", visibleItems.length === 0);
  renderedItems.forEach((item, index) => {
    const card = document.createElement("article");
    card.className = `v2-history-card ${item.favorite ? "is-favorite" : ""}`.trim();
    const cardPrompt = v2HistoryCardPrompt(item);

    const preview = document.createElement(item.metadata?.mock ? "div" : "button");
    preview.className = item.metadata?.mock ? "v2-mock-preview" : "v2-live-preview";
    if (item.metadata?.mock) {
      preview.textContent = `H${index + 1}`;
    } else {
      preview.type = "button";
      const image = document.createElement("img");
      image.alt = cardPrompt || `2.0 历史 ${index + 1}`;
      image.loading = "lazy";
      image.decoding = "async";
      bindImageWithFallback(image, v2HistoryImageCandidates(item), { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v2", els.v2HistoryGrid, false) });
      preview.appendChild(image);
      preview.addEventListener("click", () => openV2HistoryLightbox(item, index, card));
    }
    const favoriteButton = createFavoriteButton({
      favorite: item.favorite,
      label: item.favorite ? "取消星标" : "星标收藏",
      onToggle: (next) => toggleV2Favorite(item, next),
    });

    const meta = document.createElement("div");
    meta.className = "v2-history-meta";
    const prompt = document.createElement("strong");
    globalThis.AlchemyLocale?.preserve(prompt, Boolean(cardPrompt));
    prompt.textContent = cardPrompt || item.output_id;
    const details = document.createElement("span");
    details.textContent = historyDetailText(historyRecordLabel(item), v2HistoryProviderResultText(item), formatDate(item.created_at));
    meta.append(prompt, details);
    appendV2ReviewDetails(meta, item.review);

    const footer = document.createElement("div");
    footer.className = "output-meta v2-history-footer";
    const id = document.createElement("span");
    id.className = "output-id";
    id.textContent = item.output_id ? shortOutputId(item.output_id) : "";
    const actions = document.createElement("div");
    actions.className = "history-card-actions";
    const link = document.createElement("a");
    link.className = "download-link";
    bindDownloadLink(
      link,
      v2ExplicitDownloadUrl(item),
      `${item.output_id || "v2-image"}.${v2HistoryFormat(item) === "jpeg" ? "jpg" : v2HistoryFormat(item)}`,
    );
    link.textContent = "下载原图";
    actions.append(link);
    if (historyItemCanDelete(item)) {
      const deleteButton = document.createElement("button");
      deleteButton.className = "delete-link";
      deleteButton.type = "button";
      deleteButton.textContent = "删除";
      deleteButton.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteV2HistoryItem(item, card);
      });
      actions.append(deleteButton);
    }
    footer.append(id, actions);

    card.append(preview, favoriteButton, meta, footer);
    els.v2HistoryGrid.appendChild(card);
  });
  if (hiddenMockCount > 0) {
    const note = document.createElement("article");
    note.className = "v2-history-note";
    note.textContent = `已隐藏 ${hiddenMockCount} 条测试占位记录，只显示真实图片。`;
    els.v2HistoryGrid.appendChild(note);
  }
  renderHistoryWindowNavigation("v2", els.v2HistoryGrid, visibleItems.length, renderLimit);
}

async function toggleV2Favorite(item, favorite) {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  await v2Request(`/image/history/${encodeURIComponent(item.output_id)}/favorite`, {
    method: "PUT",
    body: { favorite },
  });
  if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) return;
  v2State.history = v2State.history.map((entry) => (entry.output_id === item.output_id ? { ...entry, favorite } : entry));
  if (!favorite && v2State.favoriteReferenceItem?.output_id === item.output_id) {
    clearV2FavoriteReference({ keepNotice: true });
  }
  renderV2History(v2State.history);
  if (els.v2FavoriteReferenceModal && !els.v2FavoriteReferenceModal.hidden) renderV2FavoriteReferencePicker();
  if (activePanelName() === "v2") renderHeroHistory(v2State.history, { source: "v2" });
  v2State.historyHeroItems = (v2State.historyHeroItems || []).map((entry) => entry.output_id === item.output_id ? { ...entry, favorite } : entry);
  invalidateHistoryDemand("v2", { refreshHero: false });
  await ensureHistoryDemand("v2");
  showGlobalToast(favorite ? "2.0 图片已加入星标。" : "2.0 图片已取消星标。");
}

function v2FavoriteReferenceItems() {
  return (v2State.history || []).filter((item) => item.favorite && isRenderableV2HistoryImage(item));
}

function openV2FavoriteReferencePicker() {
  if (!els.v2FavoriteReferenceModal) return;
  els.v2FavoriteReferenceModal.hidden = false;
  renderV2FavoriteReferencePicker();
  document.body.classList.add("modal-open");
  loadRemainingV2HistoryForFavorites();
}

function closeV2FavoriteReferencePicker() {
  if (!els.v2FavoriteReferenceModal) return;
  els.v2FavoriteReferenceModal.hidden = true;
  document.body.classList.remove("modal-open");
  clearHistoryMedia(els.v2FavoriteReferenceGrid);
  changeHistoryBrowseMode("v2");
}

function renderV2FavoriteReferencePicker() {
  if (!historyDemandVisible("v2") || !historyPickerVisible("v2")) return;
  if (!els.v2FavoriteReferenceGrid) return;
  const visibleItems = historyDemandState("v2").mode === "favorites" ? v2FavoriteReferenceItems() : [];
  const items = visibleItems.slice(0, Math.min(historyWindowSize, v2State.historyRenderLimit));
  clearHistoryMedia(els.v2FavoriteReferenceGrid);
  els.v2FavoriteReferenceGrid.classList.toggle("empty-v2-list", items.length === 0);
  els.v2FavoriteReferenceGrid.classList.toggle("has-empty-message", items.length === 0);
  if (els.v2FavoriteReferenceCount) els.v2FavoriteReferenceCount.textContent = historyWindowLabel("v2", items.length);
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "empty-v2-message";
    const demand = historyDemandState("v2");
    empty.textContent = !demand.loaded || demand.mode !== "favorites" || demand.dirty
      ? "星标历史尚未加载，请稍候或重试。"
      : demand.offset > 0 && (v2State.historyTotal > 0)
        ? "本组没有可显示的星标图片，可使用下方按钮继续浏览。"
        : "还没有星标图片。先在历史图片上点亮星标，再回来选择。";
    els.v2FavoriteReferenceGrid.appendChild(empty);
    renderHistoryWindowNavigation("v2", els.v2FavoriteReferenceGrid, visibleItems.length, items.length);
    return;
  }
  items.forEach((item, index) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = `favorite-picker-card ${v2State.favoriteReferenceItem?.output_id === item.output_id ? "selected" : ""}`.trim();
    const preview = document.createElement("span");
    preview.className = "favorite-picker-preview";
    const image = document.createElement("img");
    image.alt = v2HistoryCardPrompt(item) || `2.0 星标图片 ${index + 1}`;
    image.loading = "lazy";
    image.decoding = "async";
    bindImageWithFallback(image, v2HistoryImageCandidates(item), { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v2", els.v2FavoriteReferenceGrid, true) });
    preview.appendChild(image);
    const meta = document.createElement("span");
    meta.className = "favorite-picker-meta";
    const title = document.createElement("strong");
    const originalPrompt = v2HistoryCardPrompt(item);
    globalThis.AlchemyLocale?.preserve(title, Boolean(originalPrompt));
    title.textContent = originalPrompt || item.output_id || `2.0 星标图片 ${index + 1}`;
    const detail = document.createElement("span");
    detail.textContent = historyDetailText(historyRecordLabel(item), v2HistoryProviderResultText(item), formatDate(item.created_at || item.updated_at));
    const action = document.createElement("em");
    action.className = "favorite-picker-action";
    action.textContent = v2State.favoriteReferenceItem?.output_id === item.output_id ? "已选择为参考" : "用作本次参考";
    meta.append(title, detail, action);
    card.append(preview, meta);
    card.addEventListener("click", () => selectV2FavoriteReference(item));
    els.v2FavoriteReferenceGrid.appendChild(card);
  });
  renderHistoryWindowNavigation("v2", els.v2FavoriteReferenceGrid, visibleItems.length, items.length);
}

function selectV2FavoriteReference(item) {
  v2State.favoriteReferenceItem = item;
  v2State.favoriteReferenceAsset = null;
  clearV2Template({ keepFavoriteReference: true, keepNotice: true });
  updateV2FavoriteReferenceLabel();
  closeV2FavoriteReferencePicker();
  updateV2Notice("已选择星标图作为可选参考；本次会放弃原模板，改用这张图作为画面参考。", "success");
  els.v2FavoriteReferenceLabel?.scrollIntoView({ behavior: "smooth", block: "center" });
}

function clearV2FavoriteReference(options = {}) {
  v2State.favoriteReferenceItem = null;
  v2State.favoriteReferenceAsset = null;
  updateV2FavoriteReferenceLabel();
  if (!options.keepNotice) updateV2Notice("已清除星标参考；本次会继续使用当前模板或你的文字需求。", "info");
}

function updateV2FavoriteReferenceLabel() {
  const item = v2State.favoriteReferenceItem;
  const selected = Boolean(item);
  els.v2FavoriteReferenceCard?.classList.toggle("is-empty", !selected);
  els.v2FavoriteReferenceCard?.classList.toggle("has-selection", selected);
  if (els.v2FavoriteReferenceLabel) {
    els.v2FavoriteReferenceLabel.textContent = item ? `已选择 ${shortOutputId(item.output_id)}` : "未选择";
    els.v2FavoriteReferenceLabel.title = item ? (v2HistoryCardPrompt(item) || item.output_id || "已选择") : "";
  }
  if (els.v2FavoriteReferenceState) {
    els.v2FavoriteReferenceState.textContent = item ? "将替代模板" : "可选";
  }
  if (els.v2FavoriteReferenceHint) {
    els.v2FavoriteReferenceHint.textContent = item
      ? "本次会把这张星标图作为画面参考；如想继续用模板，请先清除。"
      : "不选也能生成；选择后以星标图作画面参考，并放弃当前模板。";
  }
  if (els.v2ClearFavoriteReferenceBtn) {
    els.v2ClearFavoriteReferenceBtn.hidden = !item;
  }
}

async function ensureV2FavoriteReferenceAsset() {
  const item = v2State.favoriteReferenceItem;
  if (!item?.output_id) return null;
  if (v2State.favoriteReferenceAsset?.source_output_id === item.output_id) {
    return v2State.favoriteReferenceAsset;
  }
  const asset = await v2Request(`/image/history/${encodeURIComponent(item.output_id)}/reference-asset`, {
    method: "POST",
    body: {
      role: "composition_reference",
      constraint_strength: "required",
      intended_use: "continue_modifying_selected_favorite_image",
      notes: "Use this starred V2 history image as the selected continuation frame reference. Current user changes take priority for local edits and replace conflicting visible details.",
    },
  });
  if (v2State.favoriteReferenceItem?.output_id !== item.output_id) {
    throw new Error("历史参考图已更改，请确认后重新生成。");
  }
  v2State.favoriteReferenceAsset = { ...asset, source_output_id: item.output_id };
  return v2State.favoriteReferenceAsset;
}

function isRenderableV2HistoryImage(item) {
  if (!item) return false;
  if (item.metadata?.mock || item.provider_id === "mock_image") return false;
  if (String(item.url || item.metadata?.url || "").includes("/mock-outputs/")) return false;
  return Boolean(v2HistoryImageUrl(item, { thumbnail: false }) || v2HistoryImageUrl(item));
}

function openV2HistoryLightbox(item, index = 0, card = null) {
  const cardPrompt = v2HistoryCardPrompt(item);
  const actions = historyItemCanDelete(item)
    ? [
        {
          label: "删除",
          tone: "danger",
          run: () => deleteV2HistoryItem(item, card),
        },
      ]
    : [];
  openImageLightbox({
    id: item.output_id,
    title: cardPrompt ? cardPrompt.slice(0, 34) : `2.0 历史图片 ${index + 1}`,
    historyTitle: cardPrompt,
    url: v2HistoryImageUrl(item, { thumbnail: false }),
    downloadUrl: v2ExplicitDownloadUrl(item),
    thumbnailUrl: v2HistoryImageUrl(item),
    previewUrl: v2HistoryPreviewCandidates(item)[0] || v2HistoryImageUrl(item),
    v2Preview: true,
    format: v2HistoryFormat(item),
    meta: historyDetailText(historyRecordLabel(item), v2HistoryProviderResultText(item), formatDate(item.created_at || item.updated_at)),
    v2Review: item.review,
    promptText: v2PromptTextFromHistory(item),
    actions,
  });
}

async function deleteV2HistoryItem(item, card) {
  if (!historyItemCanDelete(item)) {
    updateV2Notice("这条历史记录不可删除。", "warning");
    return;
  }
  const confirmationText = "删除后这张图片将从 2.0 历史记录中移除。确认删除？";
  const confirmed = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!confirmed) return;
  const deleteButton = card?.querySelector(".delete-link");
  if (deleteButton) {
    deleteButton.disabled = true;
    deleteButton.textContent = "删除中";
  }
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  try {
    await v2Request(`/image/history/${encodeURIComponent(item.output_id)}`, { method: "DELETE" });
    if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) return;
    v2State.historyHeroItems = (v2State.historyHeroItems || []).filter((entry) => entry.output_id !== item.output_id);
    invalidateHistoryDemand("v2");
    v2State.history = v2State.history.filter((entry) => entry.output_id !== item.output_id);
    if (!els.imageLightbox.hidden && els.lightboxDownload.href.includes(encodeURIComponent(item.output_id))) {
      closeImageLightbox();
    }
    await ensureHistoryDemand("v2");
    await refreshVeyraAccountPanelAfterHistoryChange();
    updateV2Notice("2.0 历史图片已删除。", "success");
    showGlobalToast("2.0 历史图片已删除。");
  } catch (error) {
    if (deleteButton) {
      deleteButton.disabled = false;
      deleteButton.textContent = "删除";
    }
    updateV2Notice(`删除失败：${friendlyError(error)}`, "error");
  }
}

function v2PromptTextFromJob(job) {
  const plan = job?.prompt_plan;
  if (!plan) return "";
  const variables = v2PlanVariables(plan);
  const original = v2CleanPromptText(variables.user_prompt || variables.original_prompt);
  const finalPrompt = v2CleanPromptText(variables.generation_prompt || plan.prompt);
  const finalLabel = "Agent 最终提示词";
  const blocks = [`${promptUiLabel("原始提示词")}\n${original || promptUiLabel("未记录原始提示词。")}`];
  if (finalPrompt) blocks.push(`${promptUiLabel(finalLabel)}\n${finalPrompt}`);
  const transformText = v2PromptTransformText(variables.prompt_transform);
  if (transformText) blocks.push(promptUiLabel(transformText));
  if (plan.negative_prompt) blocks.push(`Negative\n${plan.negative_prompt}`);
  if (plan.explanation) blocks.push(`${promptUiLabel("说明")}\n${plan.explanation}`);
  return blocks.join("\n\n");
}

function v2PromptTextFromHistory(item) {
  const metadata = item?.metadata || {};
  const original = v2CleanPromptText(metadata.original_prompt || metadata.user_prompt || metadata.original_user_prompt);
  const finalPrompt = v2CleanPromptText(metadata.final_prompt || item?.prompt);
  const finalLabel = "Agent 最终提示词";
  const blocks = [`${promptUiLabel("原始提示词")}\n${original || promptUiLabel("这条旧历史记录未保存原始提示词。")}`];
  if (finalPrompt) blocks.push(`${promptUiLabel(finalLabel)}\n${finalPrompt}`);
  const transformText = v2PromptTransformText(metadata.prompt_transform);
  if (transformText) blocks.push(promptUiLabel(transformText));
  if (metadata.negative_prompt) blocks.push(`Negative\n${metadata.negative_prompt}`);
  if (metadata.prompt_explanation || metadata.explanation) blocks.push(`${promptUiLabel("说明")}\n${metadata.prompt_explanation || metadata.explanation}`);
  return blocks.join("\n\n");
}

function v2HistoryCardPrompt(item) {
  return (
    v2CleanPromptText(item?.metadata?.original_prompt || item?.metadata?.user_prompt || item?.metadata?.original_user_prompt) ||
    v2CleanPromptText(item?.prompt)
  );
}

function v2CleanPromptText(value) {
  return String(value || "").trim();
}

function v2ProviderResultText(job, output) {
  return generatedImageSourceText(output, job);
}

function v2HistoryProviderResultText(item) {
  return generatedImageSourceText(item);
}

function v2OutputFormat(output) {
  return output?.metadata?.format || "png";
}

function v2HistoryFormat(item) {
  return item?.metadata?.format || "png";
}

function v2MediaUrl(url) {
  if (!url) return "";
  if (url.startsWith("/api/v2/")) {
    return `${v2ApiBase}${url.slice("/api/v2".length)}`;
  }
  if (url.startsWith("/outputs/") || url.startsWith("/image/") || url.startsWith("/uploads/")) {
    return `${v2ApiBase}${url}`;
  }
  return url;
}

function v2DisplayMediaUrl(url) {
  if (!url) return "";
  if (url.startsWith("/api/v2/")) {
    return `${v2MediaDisplayBase}${url.slice("/api/v2".length)}`;
  }
  if (url.startsWith("/outputs/") || url.startsWith("/image/") || url.startsWith("/uploads/")) {
    return `${v2MediaDisplayBase}${url}`;
  }
  return url;
}

function uniqueNonEmpty(values) {
  return [...new Set(values.map((value) => String(value || "").trim()).filter(Boolean))];
}

function v1OutputDownloadUrl(outputId) {
  const clean = String(outputId || "").trim();
  return clean ? `/v1/outputs/${encodeURIComponent(clean)}/download` : "";
}

function v1ExplicitDownloadUrl(item) {
  const outputId = item?.id || item?.output_id;
  return (
    uniqueNonEmpty([item?.download_url, item?.url])
      .find((url) => /\/v1\/outputs\/[^/?#]+\/download(?:[?#]|$)/.test(url)) ||
    v1OutputDownloadUrl(outputId)
  );
}

function v2OutputDownloadUrl(outputId) {
  const clean = String(outputId || "").trim();
  return clean ? v2MediaUrl(`/api/v2/outputs/${encodeURIComponent(clean)}/download`) : "";
}

function v2ExplicitDownloadUrl(item) {
  const metadata = item?.metadata || {};
  const outputId = item?.output_id || metadata.output_id;
  return (
    uniqueNonEmpty([item?.download_url, metadata.download_url, item?.url, metadata.url])
      .map((url) => v2MediaUrl(url))
      .find((url) => /\/outputs\/[^/?#]+\/download(?:[?#]|$)/.test(url)) ||
    v2OutputDownloadUrl(outputId)
  );
}

function v2OutputThumbnailUrl(outputId) {
  const clean = String(outputId || "").trim();
  return clean ? v2MediaUrl(`/api/v2/image/history/${encodeURIComponent(clean)}/thumbnail`) : "";
}

function v2OutputPreviewUrl(outputId) {
  const clean = String(outputId || "").trim();
  return clean ? v2MediaUrl(`/api/v2/image/history/${encodeURIComponent(clean)}/preview`) : "";
}

function v2OutputImageUrl(output, { thumbnail = true } = {}) {
  return v2OutputImageCandidates(output, { thumbnail })[0] || "";
}

function v2HistoryImageUrl(item, { thumbnail = true } = {}) {
  return v2HistoryImageCandidates(item, { thumbnail })[0] || "";
}

function v2OutputImageCandidates(output, { thumbnail = true } = {}) {
  const metadata = output?.metadata || {};
  const outputId = output?.output_id || metadata.output_id;
  const downloadUrl = v2ExplicitDownloadUrl(output);
  const candidates = thumbnail ? [
    output?.thumbnail_url,
    metadata.thumbnail_url,
    v2OutputThumbnailUrl(outputId),
    output?.preview_url,
    metadata.preview_url,
    metadata.mock ? "" : v2OutputPreviewUrl(outputId),
  ].filter((url) => url !== downloadUrl) : [downloadUrl];
  return uniqueNonEmpty(candidates).flatMap((url) => [v2DisplayMediaUrl(url), v2MediaUrl(url)]);
}

function v2OutputPreviewCandidates(output) {
  const metadata = output?.metadata || {};
  const outputId = output?.output_id || metadata.output_id;
  const previewEndpoint = metadata.mock ? "" : v2OutputPreviewUrl(outputId);
  return uniqueNonEmpty([
    output?.preview_url,
    metadata.preview_url,
    previewEndpoint,
    output?.thumbnail_url,
    metadata.thumbnail_url,
    v2OutputThumbnailUrl(outputId),
    output?.url,
    metadata.url,
    metadata.download_url,
    v2OutputDownloadUrl(outputId),
  ]).flatMap((url) => [v2DisplayMediaUrl(url), v2MediaUrl(url)]);
}

function v2HistoryImageCandidates(item, { thumbnail = true } = {}) {
  const metadata = item?.metadata || {};
  const outputId = item?.output_id || metadata.output_id;
  const downloadUrl = v2ExplicitDownloadUrl(item);
  const candidates = thumbnail ? [
    item?.thumbnail_url,
    metadata.thumbnail_url,
    v2OutputThumbnailUrl(outputId),
    item?.preview_url,
    metadata.preview_url,
    metadata.mock ? "" : v2OutputPreviewUrl(outputId),
  ].filter((url) => url !== downloadUrl) : [downloadUrl];
  return uniqueNonEmpty(candidates).flatMap((url) => [v2DisplayMediaUrl(url), v2MediaUrl(url)]);
}

function v2HistoryPreviewCandidates(item) {
  const metadata = item?.metadata || {};
  const outputId = item?.output_id || metadata.output_id;
  const previewEndpoint = metadata.mock ? "" : v2OutputPreviewUrl(outputId);
  return uniqueNonEmpty([
    item?.preview_url,
    metadata.preview_url,
    previewEndpoint,
    item?.thumbnail_url,
    metadata.thumbnail_url,
    v2OutputThumbnailUrl(outputId),
    item?.url,
    metadata.url,
    metadata.download_url,
    v2OutputDownloadUrl(outputId),
  ]).flatMap((url) => [v2DisplayMediaUrl(url), v2MediaUrl(url)]);
}

function mediaUrlNeedsAuthenticatedFetch(url) {
  const value = String(url || "").trim();
  if (!value) return false;
  let parsed;
  try {
    parsed = new URL(value, window.location.href);
  } catch {
    return false;
  }
  if (!["http:", "https:"].includes(parsed.protocol)) return false;
  if (!/^\/(?:api|v1)(?:\/|$)/.test(parsed.pathname)) return false;
  const allowedOrigins = new Set([window.location.origin]);
  for (const base of [v2ApiBase, v3ApiBase, v2MediaDisplayBase]) {
    try {
      allowedOrigins.add(new URL(base, window.location.href).origin);
    } catch {
      // Ignore an optional external base that is not a valid URL.
    }
  }
  return allowedOrigins.has(parsed.origin);
}

const v3ProtectedMediaQueue = [];
const v3ProtectedMediaInflight = new Map();
let v3ProtectedMediaActive = 0;
let v2ActiveNeighborReads = 0;
let v3ProtectedMediaPreviewActive = false;
const v3ProtectedMediaConcurrency = 2;

function v3AbortError() {
  const error = new Error("Protected image load was cancelled.");
  error.name = "AbortError";
  return error;
}

let v2SearchSlotReserved = null;
function reserveV2SearchSlot(needed, waitingForLead = false) {
  const slot = needed ? (waitingForLead ? "lead" : "tile") : null;
  if (slot === v2SearchSlotReserved) return;
  v2SearchSlotReserved = slot;
  // The first URL may arrive after other tiles. Wake them on handoff or cancellation.
  if (slot !== "lead") scheduleV3ProtectedMediaFetches();
}

function scheduleV3ProtectedMediaFetches() {
  while (v3ProtectedMediaActive < v3ProtectedMediaConcurrency && v3ProtectedMediaQueue.length) {
    // Use the next free slot. Never interrupt a reader or exceed the shared cap.
    const leadIndex = v3ProtectedMediaQueue.findIndex((entry) => entry.leadWaiters > 0);
    // Keep the last slot available during the handoff from old cards to a
    // new result. The other slot continues to serve normal media in order.
    const reserved = v2SearchSlotReserved && v3ProtectedMediaActive === v3ProtectedMediaConcurrency - 1;
    // Keep one lane free for the next lead while a reusable neighbor finishes.
    const visibleIndex = leadIndex >= 0 ? leadIndex : v3ProtectedMediaQueue.findIndex(
      (entry) => !entry.preview && !(v2ActiveNeighborReads && entry.gridRead) &&
        (!reserved || (v2SearchSlotReserved === "tile" && entry.tileWaiters > 0)),
    );
    if (reserved && visibleIndex < 0) return;
    if (visibleIndex < 0 && v3ProtectedMediaPreviewActive) return;
    const next = visibleIndex >= 0 ? visibleIndex : v3ProtectedMediaQueue.findIndex(entry => entry.preview);
    if (next < 0) return;
    const [entry] = v3ProtectedMediaQueue.splice(next, 1);
    if (!entry || entry.waiters <= 0) {
      if (entry) {
        if (v3ProtectedMediaInflight.get(entry.key) === entry) {
          v3ProtectedMediaInflight.delete(entry.key);
        }
        entry.reject(v3AbortError());
      }
      continue;
    }
    entry.started = true;
    v3ProtectedMediaActive += 1;
    if (entry.gridRead) v2ActiveNeighborReads += 1;
    if (entry.preview) v3ProtectedMediaPreviewActive = true;
    const mediaDeadline = setTimeout(() => entry.controller.abort(), entry.timeoutMs);
    void (async () => {
      const headers = entry.token ? { Authorization: `Bearer ${entry.token}` } : {};
      if (globalThis.isV2CardGrid?.(entry.url)) headers["X-Alchemy-Grid"] = "card-v1";
      const init = {
        credentials: "include",
        headers,
        signal: entry.controller.signal,
        priority: entry.leadWaiters ? "high" : "low",
      };
      const response = entry.epoch !== undefined && globalThis.fetchV2CatalogRead
        ? await globalThis.fetchV2CatalogRead(entry.url, init,
          () => entry.token === getVeyraToken() && entry.epoch === (state.historyAuthEpoch || 0), entry.recovering,
          () => entry.waiters > 1 || !entry.gridRead?.detached)
        : await fetch(entry.url, init);
      if (!response.ok) {
        const error = new Error(`Media request failed (${response.status})`);
        error.status = response.status;
        throw error;
      }
      const blob = await response.blob();
      if (!blob.size || !String(blob.type || "").toLowerCase().startsWith("image/")) {
        throw new Error("Media response did not contain an image.");
      }
      return blob;
    })().then(entry.resolve, entry.reject).finally(() => {
      clearTimeout(mediaDeadline);
      v3ProtectedMediaActive = Math.max(0, v3ProtectedMediaActive - 1);
      if (entry.gridRead) v2ActiveNeighborReads -= 1;
      if (entry.preview) v3ProtectedMediaPreviewActive = false;
      if (v3ProtectedMediaInflight.get(entry.key) === entry) {
        v3ProtectedMediaInflight.delete(entry.key);
      }
      scheduleV3ProtectedMediaFetches();
    });
  }
}

function fetchV3ProtectedMediaBlob(url, signal, { preview = false, searchLead = false, searchTile = false, recovering = false, gridRead, timeoutMs = 30000 } = {}) {
  if (signal?.aborted) return Promise.reject(v3AbortError());
  const token = getVeyraToken();
  const epoch = globalThis.isV2CardGrid?.(url) ? (state.historyAuthEpoch || 0) : undefined;
  const key = JSON.stringify(epoch === undefined ? [url, token] : [url, token, epoch]);
  let entry = v3ProtectedMediaInflight.get(key);
  if (!entry) {
    let resolveEntry;
    let rejectEntry;
    const promise = new Promise((resolve, reject) => {
      resolveEntry = resolve;
      rejectEntry = reject;
    });
    promise.catch(() => {});
    entry = {
      key,
      url,
      token,
      epoch,
      controller: new AbortController(),
      promise,
      resolve: resolveEntry,
      reject: rejectEntry,
      waiters: 0,
      leadWaiters: 0,
      tileWaiters: 0,
      started: false,
      preview,
      gridRead,
      timeoutMs,
    };
    v3ProtectedMediaInflight.set(key, entry);
    v3ProtectedMediaQueue.push(entry);
  }
  if (gridRead) gridRead.started = () => entry.started;
  if (!preview && !entry.started) entry.preview = false;
  if (recovering && !entry.started) entry.recovering = true;
  if (!entry.started) entry.timeoutMs = Math.max(entry.timeoutMs, timeoutMs);
  if (searchLead && !preview) entry.leadWaiters += 1;
  if (searchTile && !preview) entry.tileWaiters += 1;
  entry.waiters += 1;
  scheduleV3ProtectedMediaFetches();
  return new Promise((resolve, reject) => {
    let settled = false;
    const release = () => {
      if (settled) return false;
      settled = true;
      entry.waiters = Math.max(0, entry.waiters - 1);
      if (searchLead && !preview) entry.leadWaiters -= 1;
      if (searchTile && !preview) entry.tileWaiters -= 1;
      signal?.removeEventListener("abort", onAbort);
      if (entry.waiters === 0) {
        if (!entry.started) {
          const index = v3ProtectedMediaQueue.indexOf(entry);
          if (index >= 0) v3ProtectedMediaQueue.splice(index, 1);
          if (v3ProtectedMediaInflight.get(key) === entry) v3ProtectedMediaInflight.delete(key);
          entry.reject(v3AbortError());
        } else {
          entry.controller.abort();
          if (v3ProtectedMediaInflight.get(key) === entry) v3ProtectedMediaInflight.delete(key);
        }
      }
      return true;
    };
    const onAbort = () => {
      if (release()) reject(v3AbortError());
    };
    signal?.addEventListener("abort", onAbort, { once: true });
    entry.promise.then(
      (blob) => { if (release()) resolve(blob); },
      (error) => { if (release()) reject(error); },
    );
    if (signal?.aborted) onAbort();
  });
}

async function resolveAuthenticatedMediaSource(url, { signal = null, v3Queued = true, preview = false, searchLead = false, searchTile = false, recovering = false, gridRead, timeoutMs = 30000 } = {}) {
  const source = String(url || "").trim();
  if (!mediaUrlNeedsAuthenticatedFetch(source)) return { url: source, objectUrl: false };
  const value = globalThis.v2ThumbnailTransportUrl?.(source) ?? source;
  const token = getVeyraToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : undefined;
  let blob;
  if (v3Queued) {
    blob = await fetchV3ProtectedMediaBlob(value, signal, { preview, searchLead, searchTile, recovering, gridRead, timeoutMs });
  } else {
    const response = await fetch(value, { credentials: "include", headers, signal: signal || undefined });
    if (!response.ok) {
      const error = new Error(`Media request failed (${response.status})`);
      error.status = response.status;
      throw error;
    }
    blob = await response.blob();
  }
  if (!blob.size || !String(blob.type || "").toLowerCase().startsWith("image/")) {
    throw new Error("Media response did not contain an image.");
  }
  return { url: URL.createObjectURL(blob), objectUrl: true, blob };
}

function releaseImageObjectUrl(image) {
  const objectUrl = image?.dataset?.authenticatedObjectUrl || "";
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  if (image?.dataset) delete image.dataset.authenticatedObjectUrl;
}

const v3DeferredImageLoads = new Map();
const v3ImageBindingStates = new WeakMap();
const authenticatedImageLoadControllers = new WeakMap();
let v3DeferredImageObserver = null;

function cancelV3DeferredImageLoad(image) {
  const pending = v3DeferredImageLoads.get(image);
  if (!pending) return;
  v3DeferredImageLoads.delete(image);
  v3DeferredImageObserver?.unobserve(image);
  pending.signal?.removeEventListener("abort", pending.onAbort);
}

function releaseV3ImageBindingsWithin(root) {
  if (!root) return;
  const images = [...(root.querySelectorAll?.("img") || [])];
  if (root.matches?.("img")) images.unshift(root);
  for (const image of images) {
    v3ImageBindingStates.get(image)?.cleanup();
    v3ImageBindingStates.delete(image);
    authenticatedImageLoadControllers.get(image)?.abort();
    authenticatedImageLoadControllers.delete(image);
    cancelV3DeferredImageLoad(image);
    releaseImageObjectUrl(image);
    image.onload = null;
    image.onerror = null;
  }
}

function deferV3ImageUntilVisible(image, start, signal) {
  if (signal?.aborted) return;
  if (typeof IntersectionObserver !== "function") {
    start();
    return;
  }
  if (!v3DeferredImageObserver) {
    v3DeferredImageObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const pending = v3DeferredImageLoads.get(entry.target);
        if (!pending) continue;
        if (!entry.target.isConnected) {
          cancelV3DeferredImageLoad(entry.target);
          continue;
        }
        if (!entry.isIntersecting && entry.intersectionRatio <= 0) continue;
        cancelV3DeferredImageLoad(entry.target);
        pending.start();
      }
    }, { rootMargin: "240px 0px" });
  }
  const onAbort = () => cancelV3DeferredImageLoad(image);
  v3DeferredImageLoads.set(image, { start, signal, onAbort });
  signal?.addEventListener("abort", onAbort, { once: true });
  v3DeferredImageObserver.observe(image);
}

function bindImageWithFallback(
  image,
  candidates,
  { emptyAlt = "图片暂不可用", preview = false, onExhausted = null, signal = null, deferAuthenticated = null, v3Queued = true, shouldContinue = () => true } = {},
) {
  if (!image || !shouldContinue()) return;
  authenticatedImageLoadControllers.get(image)?.abort();
  authenticatedImageLoadControllers.delete(image);
  cancelV3DeferredImageLoad(image);
  const urls = uniqueNonEmpty(candidates || []);
  const loadToken = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  image.dataset.mediaLoadToken = loadToken;
  releaseImageObjectUrl(image);
  image.dataset.fallbackIndex = "0";
  if (!urls.length) {
    image.removeAttribute("src");
    image.alt = image.alt || emptyAlt;
    image.classList.add("image-load-missing");
    onExhausted?.();
    return;
  }
  const imageController = signal ? null : new AbortController();
  const effectiveSignal = signal || imageController.signal;
  if (imageController) authenticatedImageLoadControllers.set(image, imageController);
  const shouldDeferAuthenticated = deferAuthenticated ?? image.loading === "lazy";
  image.classList.remove("image-load-missing", "image-load-failed");
  image.dataset.fallbackUrls = JSON.stringify(urls);
  image.onload = () => {
    image.classList.remove("image-load-failed", "image-load-missing");
    authenticatedImageLoadControllers.get(image)?.abort();
    authenticatedImageLoadControllers.delete(image);
  };
  const fail = () => {
    if (image.dataset.mediaLoadToken !== loadToken || !shouldContinue()) return;
    image.onerror = null;
    releaseImageObjectUrl(image);
    image.classList.add("image-load-failed");
    onExhausted?.();
  };
  const loadCandidate = async (index) => {
    if (effectiveSignal.aborted || image.dataset.mediaLoadToken !== loadToken || !shouldContinue()) return;
    const candidate = urls[index];
    if (!candidate) {
      fail();
      return;
    }
    image.dataset.fallbackIndex = String(index);
    try {
      const resolved = await resolveAuthenticatedMediaSource(candidate, { signal: effectiveSignal, v3Queued, preview });
      if (effectiveSignal.aborted || image.dataset.mediaLoadToken !== loadToken || !shouldContinue()) {
        if (resolved.objectUrl) URL.revokeObjectURL(resolved.url);
        return;
      }
      releaseImageObjectUrl(image);
      if (resolved.objectUrl) image.dataset.authenticatedObjectUrl = resolved.url;
      image.src = resolved.url;
    } catch {
      if (effectiveSignal?.aborted) return;
      await loadCandidate(index + 1);
    }
  };
  image.onerror = () => { void loadCandidate(Number(image.dataset.fallbackIndex || 0) + 1); };
  // Keep public/static media available in the same synchronous first paint
  // path as the legacy renderer. Protected API media must still wait for the
  // authenticated Blob resolver so a raw protected URL never leaks into the
  // DOM. The error handler above continues the bounded fallback chain for a
  // public candidate that later fails to load.
  if (!mediaUrlNeedsAuthenticatedFetch(urls[0])) {
    image.src = urls[0];
    return;
  }
  if (shouldDeferAuthenticated && image.loading !== "eager") {
    deferV3ImageUntilVisible(image, () => { void loadCandidate(0); }, effectiveSignal);
    return;
  }
  void loadCandidate(0);
}

function bindV3ImageWithFallback(image, candidates, { detailBound = false, ...options } = {}) {
  if (!image) return;
  const previous = v3ImageBindingStates.get(image);
  previous?.cleanup();
  const pageSignal = detailBound
    ? v3ProjectDetailSignal(v3State.projectDetailProjectId, v3State.projectDetailEpoch)
    : undefined;
  if (detailBound && v3State.projectDetailAbortController?.signal.aborted) return;
  const controller = new AbortController();
  const abortForProjectChange = () => controller.abort();
  const cleanup = () => {
    pageSignal?.removeEventListener("abort", abortForProjectChange);
    if (!controller.signal.aborted) controller.abort();
  };
  const releaseOnAbort = () => {
    cancelV3DeferredImageLoad(image);
    releaseImageObjectUrl(image);
    image.removeAttribute("src");
  };
  controller.signal.addEventListener("abort", releaseOnAbort, { once: true });
  pageSignal?.addEventListener("abort", abortForProjectChange, { once: true });
  v3ImageBindingStates.set(image, { cleanup, controller });
  bindImageWithFallback(image, candidates, {
    ...options,
    signal: controller.signal,
    deferAuthenticated: true,
    v3Queued: true,
  });
}

let lightboxPreviewController = null;

async function loadV2LightboxSource(display, original, signal) {
  const read = (url) => withRequestDeadline(
    (attempt) => resolveAuthenticatedMediaSource(url, { signal: attempt, preview: true }), 8000, signal,
  );
  try {
    return await read(display);
  } catch (error) {
    if (signal.aborted) throw error;
    if (error.status === 404 && original && original !== display) return read(original);
    if (["TimeoutError", "TypeError"].includes(error.name) || [502, 503, 504].includes(error.status)) {
      return read(display);
    }
    throw error;
  }
}

function waitForV3PreviewConnection(signal, retryWhileOnline) {
  if (signal.aborted) return Promise.reject(signal.reason);
  return new Promise((resolve, reject) => {
    let timer;
    const cleanup = () => {
      window.clearTimeout(timer);
      window.removeEventListener("online", resume);
      signal.removeEventListener("abort", cancel);
    };
    const resume = () => {
      if (navigator.onLine === false) return;
      cleanup();
      resolve();
    };
    const cancel = () => {
      cleanup();
      reject(signal.reason);
    };
    window.addEventListener("online", resume);
    signal.addEventListener("abort", cancel, { once: true });
    if (retryWhileOnline) timer = window.setTimeout(resume, 1000);
  });
}

async function loadV3LightboxSource(display, signal) {
  let retryWhileOnline = true;
  while (!signal.aborted) {
    try {
      return await resolveAuthenticatedMediaSource(display, { signal, preview: true, timeoutMs: 60000 });
    } catch (error) {
      if (signal.aborted || !(error.name === "AbortError" || v3TransientReadError(error))) throw error;
      // One retry for a transient failure while online. Further attempts wait for reconnection.
      await waitForV3PreviewConnection(signal, retryWhileOnline);
      retryWhileOnline = false;
    }
  }
  throw signal.reason;
}

function bindProgressiveLightboxImage(image, { displayUrl = "", thumbnailUrl = "", emptyAlt = "图片暂不可用", recoverPreview = false, recoverV3Preview = false, originalUrl = "" } = {}) {
  if (!image) return;
  lightboxPreviewController?.abort();
  const display = String(displayUrl || "").trim();
  const thumbnail = String(thumbnailUrl || "").trim();
  const token = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  image.dataset.lightboxLoadToken = token;
  const hasSeparateThumbnail = Boolean(thumbnail && thumbnail !== display);
  const initialUrl = hasSeparateThumbnail ? thumbnail : display;
  const recover = recoverPreview || recoverV3Preview;
  bindImageWithFallback(image, recover && !hasSeparateThumbnail ? [] : [initialUrl], { emptyAlt, preview: !hasSeparateThumbnail });
  if (!display || (!hasSeparateThumbnail && !recover)) {
    image.classList.remove("is-loading-full");
    return;
  }
  const controller = new AbortController();
  lightboxPreviewController = controller;
  image.classList.add("is-loading-full");
  const preloader = new Image();
  preloader.decoding = "async";
  const source = recoverV3Preview
    ? loadV3LightboxSource(display, controller.signal)
    : recoverPreview
      ? loadV2LightboxSource(display, originalUrl, controller.signal)
      : resolveAuthenticatedMediaSource(display, { signal: controller.signal, preview: true });
  void source.then((resolved) => {
    if (image.dataset.lightboxLoadToken !== token) {
      if (resolved.objectUrl) URL.revokeObjectURL(resolved.url);
      return;
    }
    preloader.onload = () => {
      if (image.dataset.lightboxLoadToken !== token) {
        if (resolved.objectUrl) URL.revokeObjectURL(resolved.url);
        return;
      }
      authenticatedImageLoadControllers.get(image)?.abort();
      releaseImageObjectUrl(image);
      if (resolved.objectUrl) image.dataset.authenticatedObjectUrl = resolved.url;
      image.classList.remove("is-loading-full", "image-load-missing");
      image.src = resolved.url;
    };
    preloader.onerror = () => {
      if (resolved.objectUrl) URL.revokeObjectURL(resolved.url);
      if (image.dataset.lightboxLoadToken === token) image.classList.remove("is-loading-full");
    };
    preloader.src = resolved.url;
  }).catch(() => {
    if (image.dataset.lightboxLoadToken === token) image.classList.remove("is-loading-full");
  });
}

function bindProgressiveGridImage(image, { thumbnailUrl = "", previewUrl = "", emptyAlt = "图片暂不可用" } = {}) {
  if (!image) return;
  const thumbnail = String(thumbnailUrl || "").trim();
  const preview = String(previewUrl || "").trim();
  bindImageWithFallback(image, uniqueNonEmpty([thumbnail, preview]), { emptyAlt });
}

function v2ReviewText(review) {
  if (review?.analysis_mode === "vision_pending") return "图片已生成，视觉审核中";
  if (review?.analysis_mode === "vision_unavailable") return "视觉审核暂不可用，待人工确认";
  if (review?.analysis_mode === "vision_model") {
    return review.decision === "pass" ? "视觉审核通过" : "视觉审核需确认，图片已保留";
  }
  return "待人工确认（未做视觉审核）";
}

function v2ReviewShortText(review) {
  if (!review || typeof review !== "object") return "审核状态未记录";
  if (review.analysis_mode === "vision_pending") return "审核中";
  if (review.analysis_mode === "vision_unavailable") return "待人工确认";
  if (review.analysis_mode === "vision_model") {
    if (review.decision === "pass") return "视觉审核通过";
    if (review.decision === "failed") return "审核失败";
    return "需确认";
  }
  return "未做视觉审核";
}

function v2ReviewExplanation(review) {
  return [...new Set((review?.revision_directives || []).filter((line) => typeof line === "string" && line.trim()))].join("；");
}

function appendV2ReviewDetails(container, review) {
  const label = document.createElement("span");
  label.className = "v2-review-badge";
  label.textContent = v2ReviewShortText(review);
  const explanation = v2ReviewExplanation(review);
  if (!explanation) {
    container.appendChild(label);
    return;
  }

  const details = document.createElement("details");
  details.className = "v2-review-details v2-card-review";
  const summary = document.createElement("summary");
  summary.ariaLabel = `${label.textContent}，查看审核原因`;
  const trigger = document.createElement("span");
  trigger.className = "v2-review-trigger";
  trigger.textContent = "原因";
  summary.append(label, trigger);
  const text = document.createElement("p");
  text.textContent = explanation;
  details.append(summary, text);
  container.appendChild(details);
}

function v2ReviewLabel(decision) {
  if (decision === "pass") return "已通过";
  if (decision === "needs_review") return "待复核";
  if (decision === "retry_recommended") return "建议重试";
  if (decision === "failed") return "失败";
  return "未评估";
}

function v2OutputScore(score = {}) {
  if (typeof score.goal_match === "number") return score.goal_match;
  if (typeof score.prompt_adherence === "number") return score.prompt_adherence;
  if (typeof score.composition === "number") return score.composition;
  return 0;
}

function clearV2RunResult() {
  els.v2TraceId.textContent = "-";
  els.v2SelectedCases.innerHTML = "";
  els.v2SelectedCases.classList.add("empty-v2-list");
  renderV2Brain(null, v2State.orchestratorStatus);
  globalThis.AlchemyLocale?.preserve(els.v2PromptPlan, false);
  els.v2PromptPlan.textContent = "等待 V2.0 Agent 输出。";
  els.v2Outputs.innerHTML = "";
  els.v2Outputs.classList.add("empty-v2-list");
}

function toggleV2Loading(isLoading) {
  [els.v2RefreshBtn, els.v2SeedSyncBtn, els.v2RemoteSyncBtn, els.v2TemplateSearchBtn, els.v2RunBtn, els.v2RefreshHistoryBtn]
    .filter(Boolean)
    .forEach((button) => {
      button.disabled = isLoading;
    });
  if (els.v2RunBtn) els.v2RunBtn.textContent = isLoading ? "处理中..." : "生成图片";
}

function updateV2Notice(message, type = "info") {
  if (!els.v2NoticeBar) return;
  els.v2NoticeBar.textContent = message;
  els.v2NoticeBar.className = `notice-bar ${type === "info" ? "" : type}`.trim();
}

function getVeyraToken() {
  try {
    return localStorage.getItem(veyraTokenStorageKey) || "";
  } catch {
    return "";
  }
}

function hasVeyraClientSession() {
  return Boolean(getVeyraToken() || veyraState.account);
}

function setVeyraToken(token) {
  const nextToken = String(token || "");
  const previousToken = getVeyraToken();
  if (nextToken !== previousToken || !nextToken) globalThis.AlchemyBridgeTrial?.close();
  if (nextToken !== previousToken || !nextToken) clearHistoryDemandCaches();
  if (nextToken !== previousToken) clearV3LocalCaches();
  try {
    if (nextToken) {
      localStorage.setItem(veyraTokenStorageKey, nextToken);
    } else {
      localStorage.removeItem(veyraTokenStorageKey);
      localStorage.removeItem(veyraAccountStorageKey);
      veyraState.account = null;
      veyraState.history = [];
      veyraState.usage = [];
      veyraState.usedTemplates = [];
      updateAdminSettingsEntry();
    }
  } catch {
    // Ignore unavailable storage; the backend remains the source of truth.
  }
  if (nextToken !== previousToken) globalThis.AlchemyReceipts?.bind("", getVeyraToken);
}

function hydrateCachedVeyraAccount() {
  if (!getVeyraToken()) {
    updateAdminSettingsEntry();
    return;
  }
  try {
    const cached = localStorage.getItem(veyraAccountStorageKey);
    if (!cached) {
      updateAdminSettingsEntry();
      return;
    }
    veyraState.account = JSON.parse(cached);
  } catch {
    veyraState.account = null;
  }
  updateAdminSettingsEntry();
}

function isVeyraAdmin(account = veyraState.account) {
  const user = veyraAccountUser(account);
  return String(user?.role || "").toLowerCase() === "admin";
}

function updateAdminSettingsEntry() {
  if (!els.headerAdminSettingsLink) return;
  els.headerAdminSettingsLink.hidden = !hasVeyraClientSession() || !isVeyraAdmin();
}

async function openBillingAdmin(event) {
  event.preventDefault();
  try {
    await v2Request("/veyra/session-cookie", { method: "POST" });
    window.location.assign("/admin/billing");
  } catch (error) {
    showGlobalToast(`管理员设置打开失败：${friendlyError(error)}`, "error");
    if (error?.status === 401) {
      await handleVeyraUnauthorized();
    }
  }
}

const v2AccountHistoryTimeoutMs = 8000;
// Local V1-to-V2 proxy bootstrap can serialize its first burst of read-only
// status requests while the V2 runtime opens its stores.  Keep those status
// cards optional, but give the complete burst enough time to return before
// rendering a misleading "not configured" state.
const v2OptionalResourceTimeoutMs = 8000;
const v2TemplateBootstrapTimeoutMs = 20000;

function v2HistoryEndpoint(basePath, { limit = v2HistoryFetchPageSize, offset = 0, full = false, favorite = false } = {}) {
  if (full) return `${basePath}?limit=160`;
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(Math.max(0, offset || 0)),
  });
  if (favorite) params.set("favorite", "true");
  return `${basePath}?${params.toString()}`;
}

function v2HistoryPath(options = {}) {
  return v2HistoryEndpoint("/veyra/history", options);
}

function v2HistoryItemCount(response) {
  return Array.isArray(response?.items) ? response.items.length : 0;
}

function v2HistoryLoadErrorMessage(error) {
  if (!error) return "";
  if (error.name === "AbortError") return "请求超时";
  return friendlyError(error);
}

async function loadV2RequestWithTimeout(path, timeoutMs) {
  if (!timeoutMs) return await v2Request(path);
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await v2Request(path, { signal: controller.signal });
  } finally {
    window.clearTimeout(timeout);
  }
}

async function loadV2HistoryWithTimeout(path, timeoutMs) {
  return await loadV2RequestWithTimeout(path, timeoutMs);
}

async function loadV2OptionalResource(path, fallbackValue = null, { timeoutMs = v2OptionalResourceTimeoutMs } = {}) {
  try {
    return await loadV2RequestWithTimeout(path, timeoutMs);
  } catch (error) {
    console.warn(`V2 optional resource unavailable: ${path}`, error);
    return fallbackValue;
  }
}

function setVeyraAccount(account) {
  const previousOwnerId = v3CacheOwnerId();
  veyraState.account = account;
  const nextOwnerId = v3CacheOwnerId(account);
  globalThis.AlchemyReceipts?.bind(nextOwnerId, getVeyraToken);
  if (previousOwnerId && previousOwnerId !== nextOwnerId) globalThis.AlchemyBridgeTrial?.close();
  if (previousOwnerId && previousOwnerId !== nextOwnerId) clearHistoryDemandCaches();
  if (previousOwnerId && nextOwnerId && previousOwnerId !== nextOwnerId) clearV3LocalCaches();
}

async function downloadV3Output(url, button) {
  return downloadImageFile(url, "", button);
}

async function loadV2TemplateBootstrap(path, fallbackValue = null) {
  try {
    return await loadV2RequestWithTimeout(path, v2TemplateBootstrapTimeoutMs);
  } catch (error) {
    console.warn(`V2 template bootstrap unavailable: ${path}`, error);
    return fallbackValue;
  }
}

async function loadV2HistoryPage(options, shouldContinue) {
  try {
    return await loadV2HistoryResponse(options);
  } catch (error) {
    if (error.name !== "AbortError" || options.limit <= 1 || !shouldContinue()) throw error;
    return loadV2HistoryResponse({ ...options, limit: Math.ceil(options.limit / 2) });
  }
}

async function loadV2HistoryResponse(options = {}) {
  const timeoutMs = Object.prototype.hasOwnProperty.call(options, "timeoutMs") ? options.timeoutMs : v2AccountHistoryTimeoutMs;
  return await loadV2HistoryWithTimeout(v2HistoryPath(options), timeoutMs);
}

async function loadVeyraAuthPolicy() {
  if (veyraState.authPolicy) return veyraState.authPolicy;
  try {
    veyraState.authPolicy = await v2Request("/veyra/auth-policy", { skipVeyraAuth: true });
  } catch {
    veyraState.authPolicy = {
      enabled: false,
      require_ui_auth: false,
      login_base_url: defaultVeyraLoginBaseUrl,
    };
  }
  return veyraState.authPolicy;
}

function veyraLoginUrl(target = "alchemy") {
  const policy = veyraState.authPolicy || {};
  const base = String(policy.login_base_url || defaultVeyraLoginBaseUrl).replace(/\/+$/, "");
  const callback = `/_veyra/return?target=${encodeURIComponent(target)}`;
  const login = new URL("/login", base);
  login.searchParams.set("redirect", callback);
  return login.toString();
}

async function hasValidVeyraSession() {
  if (getVeyraToken()) return true;
  try {
    const account = await v2Request("/veyra/me", { skipVeyraAuth: true });
    setVeyraAccount(account);
    try {
      localStorage.setItem(veyraAccountStorageKey, JSON.stringify(account));
    } catch {
      // Ignore browser storage failures.
    }
    updateAdminSettingsEntry();
    return true;
  } catch {
    setVeyraToken("");
    return false;
  }
}

async function enforceVeyraUiAuth({ target = "alchemy" } = {}) {
  const policy = await loadVeyraAuthPolicy();
  if (!policy.enabled || !policy.require_ui_auth) return false;
  if (await hasValidVeyraSession()) return false;
  persistPendingModuleRouteForLogin();
  window.location.replace(veyraLoginUrl(target));
  return true;
}

function redirectToVeyraLogin(target = "alchemy") {
  persistPendingModuleRouteForLogin();
  window.location.replace(veyraLoginUrl(target));
}

function persistPendingModuleRouteForLogin() {
  const requestedRoute = initialModuleRoute() || activeTabName;
  if (normalizeModuleRouteToken(requestedRoute) !== "v2") return;
  try {
    window.sessionStorage.setItem(pendingModuleRouteStorageKey, "v2");
  } catch {
    // Keep login usable even when browser storage is unavailable.
  }
}

async function handleVeyraUnauthorized() {
  setVeyraToken("");
  const policy = await loadVeyraAuthPolicy();
  if (policy.enabled && policy.require_ui_auth) {
    redirectToVeyraLogin("alchemy");
  }
}

function cleanVeyraTicketFromUrl() {
  const url = new URL(window.location.href);
  if (!url.searchParams.has("ticket")) return;
  url.searchParams.delete("ticket");
  window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);
}

async function handleVeyraTicketFromUrl() {
  const ticket = new URLSearchParams(window.location.search).get("ticket");
  if (!ticket) return true;
  try {
    const session = await v2Request("/veyra/login", {
      method: "POST",
      body: { ticket },
      skipVeyraAuth: true,
    });
    setVeyraToken(session.access_token || "");
    await syncVeyraSessionCookie();
    cleanVeyraTicketFromUrl();
    await refreshVeyraAccount();
    updateV2Notice("Veyra 账户已接入。", "success");
    return true;
  } catch (error) {
    setVeyraToken("");
    cleanVeyraTicketFromUrl();
    const message = `Veyra 登录失败：${friendlyError(error)}`;
    updateV2Notice(message, "error");
    showNotice(message, "error");
    return false;
  }
}

async function syncVeyraSessionCookie() {
  if (!getVeyraToken()) return;
  try {
    await v2Request("/veyra/session-cookie", { method: "POST" });
  } catch (error) {
    console.warn("Veyra session cookie sync failed", error);
  }
}

async function refreshVeyraAccount() {
  const token = getVeyraToken();
  const epoch = state.historyAuthEpoch || 0;
  try {
    const account = await v2Request("/veyra/me");
    if (token !== getVeyraToken() || epoch !== (state.historyAuthEpoch || 0)) return null;
    setVeyraAccount(account);
    try {
      localStorage.setItem(veyraAccountStorageKey, JSON.stringify(account));
    } catch {
      // Ignore storage failures; this cache is only for browser display continuity.
    }
    updateAdminSettingsEntry();
    return account;
  } catch (error) {
    if (token !== getVeyraToken() || epoch !== (state.historyAuthEpoch || 0)) return null;
    if (String(error?.message || error).includes("401")) setVeyraToken("");
    updateAdminSettingsEntry();
    return null;
  }
}

function veyraAccountUser(account = veyraState.account) {
  return account?.user || account || null;
}

function formatVeyraMoney(value) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "-";
  return amount.toFixed(4).replace(/\.?0+$/, "") || "0";
}

function veyraUsageTotal(items = []) {
  return items.reduce((sum, item) => {
    const amount = Number(item?.amount);
    return Number.isFinite(amount) ? sum + amount : sum;
  }, 0);
}

function setVeyraAccountLoading(isLoading) {
  veyraState.loading = isLoading;
  if (els.veyraRefreshAccountBtn) {
    els.veyraRefreshAccountBtn.disabled = isLoading;
    els.veyraRefreshAccountBtn.textContent = isLoading ? "刷新中..." : "刷新账户";
  }
}

function setVeyraAccountLoadNotice(message = "") {
  if (!els.veyraAccountLoadNotice) return;
  els.veyraAccountLoadNotice.textContent = message;
  els.veyraAccountLoadNotice.hidden = !message;
}

function renderVeyraSignedOut() {
  updateAdminSettingsEntry();
  if (els.veyraAccountState) els.veyraAccountState.textContent = "未接入";
  if (els.veyraAccountEmail) els.veyraAccountEmail.textContent = "从 Veyra Agent 登录后显示";
  if (els.veyraAccountBalance) els.veyraAccountBalance.textContent = "-";
  if (els.veyraAccountStatus) els.veyraAccountStatus.textContent = "等待登录";
  if (els.veyraAccountUserId) els.veyraAccountUserId.textContent = "-";
  if (els.veyraAccountHistoryCount) els.veyraAccountHistoryCount.textContent = "0";
  if (els.veyraAccountHistoryScope) els.veyraAccountHistoryScope.textContent = "当前账户与旧版生图记录";
  if (els.veyraAccountHistoryTitle) els.veyraAccountHistoryTitle.textContent = "我的生成记录";
  if (els.veyraAccountUsageTotal) els.veyraAccountUsageTotal.textContent = "-";
  renderVeyraAccountHistory([]);
  renderVeyraTemplateHistory([]);
  renderVeyraUsageList([]);
}

function renderVeyraAccountSummary() {
  const user = veyraAccountUser();
  if (!user) {
    if (!hasVeyraClientSession()) {
      renderVeyraSignedOut();
      return;
    }
    updateAdminSettingsEntry();
    if (els.veyraAccountState) els.veyraAccountState.textContent = "暂时不可用";
    if (els.veyraAccountEmail) els.veyraAccountEmail.textContent = "账户信息暂时无法读取";
    if (els.veyraAccountBalance) els.veyraAccountBalance.textContent = "-";
    if (els.veyraAccountStatus) els.veyraAccountStatus.textContent = "请稍后刷新";
    if (els.veyraAccountUserId) els.veyraAccountUserId.textContent = "已保留当前登录状态";
    return;
  }
  updateAdminSettingsEntry();
  const balance = Number(user.balance);
  if (els.veyraAccountState) els.veyraAccountState.textContent = "已接入";
  if (els.veyraAccountEmail) els.veyraAccountEmail.textContent = user.email || `用户 ${user.user_id || "-"}`;
  if (els.veyraAccountBalance) els.veyraAccountBalance.textContent = formatVeyraMoney(balance);
  if (els.veyraAccountStatus) {
    els.veyraAccountStatus.textContent = Number.isFinite(balance) && balance > 0 ? "可继续生成" : "余额不足会阻止生成";
  }
  if (els.veyraAccountUserId) {
    const role = user.role ? ` · ${user.role}` : "";
    els.veyraAccountUserId.textContent = `User #${user.user_id || "-"}${role}`;
  }
  if (els.veyraAccountHistoryCount) els.veyraAccountHistoryCount.textContent = String(veyraState.history.length);
  if (els.veyraAccountHistoryScope) {
    els.veyraAccountHistoryScope.textContent = isVeyraAdmin() ? "管理员可见全部账户" : "当前账户与旧版生图记录";
  }
  if (els.veyraAccountHistoryTitle) {
    els.veyraAccountHistoryTitle.textContent = isVeyraAdmin() ? "全部生成记录" : "我的生成记录";
  }
  if (els.veyraAccountUsageTotal) els.veyraAccountUsageTotal.textContent = formatVeyraMoney(veyraUsageTotal(veyraState.usage));
}

function renderAccountEmpty(container, message, actionLabel = "", onAction = null) {
  if (!container) return;
  container.innerHTML = "";
  const empty = document.createElement("div");
  empty.className = "account-empty-state";
  const text = document.createElement("p");
  text.textContent = message;
  empty.appendChild(text);
  if (actionLabel && typeof onAction === "function") {
    const button = document.createElement("button");
    button.className = "button secondary";
    button.type = "button";
    button.textContent = actionLabel;
    button.addEventListener("click", onAction);
    empty.appendChild(button);
  }
  container.appendChild(empty);
}

function renderVeyraAccountHistory(items = []) {
  if (!accountSectionVisible(els.veyraAccountHistoryGrid)) return;
  if (!els.veyraAccountHistoryGrid) return;
  clearHistoryMedia(els.veyraAccountHistoryGrid);
  els.veyraAccountHistoryGrid.innerHTML = "";
  if (!hasVeyraClientSession()) {
    renderAccountEmpty(els.veyraAccountHistoryGrid, "登录后这里会按账户展示你自己的生图记录。");
    return;
  }
  const adminView = isVeyraAdmin();
  if (!items.length) {
    renderAccountEmpty(
      els.veyraAccountHistoryGrid,
      adminView ? "当前还没有任何账户生成记录。" : "当前账户还没有生成记录。",
      "去 V2.0 生图",
      () => switchTab("v2"),
    );
    return;
  }
  const sortedItems = [...items].sort(compareHistoryItems);
  sortedItems.slice(0, 24).forEach((item, index) => {
    const card = document.createElement("article");
    card.className = "account-history-card";
    const cardPrompt = accountHistoryCardPrompt(item);
    const imageUrl = accountHistoryImageUrl(item);
    const mock = accountHistoryIsMock(item);
    const preview = document.createElement(mock || !imageUrl ? "div" : "button");
    preview.className = mock || !imageUrl ? "account-mock-preview" : "account-live-preview";
    if (mock || !imageUrl) {
      preview.textContent = `H${index + 1}`;
    } else {
      preview.type = "button";
      const image = document.createElement("img");
      image.alt = cardPrompt || `账户生成记录 ${index + 1}`;
      image.loading = "lazy";
      image.decoding = "async";
      bindImageWithFallback(image, accountHistoryImageCandidates(item), { emptyAlt: image.alt, shouldContinue: accountMediaDemand(els.veyraAccountHistoryGrid) });
      preview.appendChild(image);
      preview.addEventListener("click", () => openAccountHistoryLightbox(item, index));
    }

    const meta = document.createElement("div");
    meta.className = "account-history-meta";
    const title = document.createElement("strong");
    globalThis.AlchemyLocale?.preserve(title, Boolean(cardPrompt));
    title.textContent = cardPrompt || item.output_id || `生成记录 ${index + 1}`;
    const detail = document.createElement("span");
    detail.textContent = historyDetailText(
      accountHistorySourceLabel(item),
      historyRecordLabel(item),
      accountHistoryProviderText(item),
      formatDate(item.created_at || item.updated_at),
    );
    meta.append(title, detail);
    card.append(preview, meta);
    els.veyraAccountHistoryGrid.appendChild(card);
  });
}

function v2HistoryTemplateCaseId(item) {
  const contract = item?.metadata?.template_lock_contract || {};
  return String(
    item?.template_case_id ||
      item?.metadata?.template_case_id ||
      item?.metadata?.primary_case_id ||
      contract.locked_case_id ||
      contract.case_id ||
      ""
  ).trim();
}

async function buildVeyraTemplateHistory(v2Items = [], { enrich = true, shouldContinue = () => true } = {}) {
  const byCase = new Map();
  v2Items.forEach((item) => {
    const caseId = v2HistoryTemplateCaseId(item);
    if (!caseId) return;
    const time = historyTime(item);
    const existing = byCase.get(caseId);
    const next = existing || {
      case_id: caseId,
      usage_count: 0,
      latest_item: item,
      latest_time: time,
    };
    next.usage_count += 1;
    if (!existing || time > existing.latest_time) {
      next.latest_item = item;
      next.latest_time = time;
    }
    byCase.set(caseId, next);
  });

  const entries = [...byCase.values()].sort((a, b) => b.latest_time - a.latest_time);
  if (!enrich) return entries;
  // Bound in-flight detail work and stop scheduling as soon as the section closes.
  for (let index = 0; index < Math.min(30, entries.length) && shouldContinue(); index += 4) {
    await Promise.all(entries.slice(index, Math.min(index + 4, 30)).map(async (entry) => {
      const detail = await loadV2TemplateDetailForHistory(entry.case_id);
      entry.template = detail || null;
      entry.title = detail?.title || entry.case_id;
      entry.summary = detail?.summary || v2HistoryCardPrompt(entry.latest_item) || "";
      entry.preview_url = detail?.preview_url || "";
      entry.index_version = detail?.index_version || "";
      entry.category = detail?.category || "";
      entry.tags = [...(detail?.style_tags || []), ...(detail?.use_case_tags || [])].slice(0, 5);
    }));
  }
  return entries;
}

function renderVeyraTemplateHistory(items = []) {
  if (!accountSectionVisible(els.veyraTemplateHistoryList)) return;
  if (!els.veyraTemplateHistoryList) return;
  clearHistoryMedia(els.veyraTemplateHistoryList);
  els.veyraTemplateHistoryList.innerHTML = "";
  if (!hasVeyraClientSession()) {
    renderAccountEmpty(els.veyraTemplateHistoryList, "登录后这里会展示 V2.0 曾经使用过的模板。");
    return;
  }
  if (!items.length) {
    renderAccountEmpty(els.veyraTemplateHistoryList, "还没有 V2.0 模板使用记录。", "去 V2.0 生图", () => switchTab("v2"));
    return;
  }
  items.slice(0, 30).forEach((item, index) => {
    const card = document.createElement("article");
    card.className = "account-template-card";
    const previewUrl = item.preview_url ? v2CaseThumbnailUrl(item.preview_url, "grid", item.index_version) : "";
    const preview = document.createElement(previewUrl ? "button" : "div");
    preview.className = "account-template-preview";
    if (previewUrl) {
      preview.type = "button";
      const image = document.createElement("img");
      image.alt = item.title || `历史使用模板 ${index + 1}`;
      image.loading = "lazy";
      image.decoding = "async";
      bindImageWithFallback(image, [previewUrl], { emptyAlt: "模板预览暂不可用", shouldContinue: accountMediaDemand(els.veyraTemplateHistoryList) });
      preview.appendChild(image);
      preview.addEventListener("click", () => openV2CasePreview(item.template || item, v2CasePreviewUrl(item.preview_url, item.index_version)));
    } else {
      preview.textContent = "Case";
    }

    const meta = document.createElement("div");
    meta.className = "account-template-meta";
    const title = document.createElement("strong");
    title.textContent = item.title || item.case_id || `模板 ${index + 1}`;
    const summary = document.createElement("p");
    summary.textContent = item.summary || "V2.0 生成时使用过的视觉模板。";
    const detail = document.createElement("span");
    const tags = item.tags?.length
      ? ` · ${item.tags.map(v2DisplayLabel).filter(Boolean).slice(0, 3).join(" / ")}`
      : item.category
        ? ` · ${v2DisplayLabel(item.category)}`
        : "";
    detail.textContent = `${formatDate(item.latest_item?.created_at || item.latest_item?.updated_at)} · 使用 ${item.usage_count} 次${tags}`;
    meta.append(title, summary, detail);
    card.append(preview, meta);
    els.veyraTemplateHistoryList.appendChild(card);
  });
}

function mergeAccountHistory(v1Items = [], v2Items = []) {
  const normalized = [
    ...v1Items.map((item) => ({ ...item, account_history_source: "v1" })),
    ...v2Items.map((item) => ({ ...item, account_history_source: "v2" })),
  ];
  return normalized.sort(compareHistoryItems);
}

function mergeVeyraUsage(v1Items = [], v2Items = []) {
  const seen = new Set();
  return [...v1Items, ...v2Items]
    .filter((item) => {
      const key = item?.idempotency_key || item?.reference_id || JSON.stringify(item);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => historyTime(b) - historyTime(a));
}

function accountHistorySourceLabel(item) {
  return item?.account_history_source === "v1" ? "V1" : "V2";
}

function accountHistoryIsV1(item) {
  return item?.account_history_source === "v1" || Boolean(item?.id && !item?.output_id);
}

function accountHistoryIsMock(item) {
  if (accountHistoryIsV1(item)) return false;
  return Boolean(item?.metadata?.mock || item?.provider_id === "mock_image");
}

function accountHistoryCardPrompt(item) {
  return accountHistoryIsV1(item) ? promptTextFromHistoryItem(item).split("\n").find(Boolean) || item?.prompt || "" : v2HistoryCardPrompt(item);
}

function accountHistoryImageUrl(item, { thumbnail = true, preview = false } = {}) {
  if (!accountHistoryIsV1(item)) return v2HistoryImageUrl(item, { thumbnail });
  if (preview) return item?.preview_url || item?.thumbnail_url || item?.url || "";
  return (thumbnail && item?.thumbnail_url) || item?.url || "";
}

function accountHistoryImageCandidates(item, { thumbnail = true } = {}) {
  if (!accountHistoryIsV1(item)) return v2HistoryImageCandidates(item, { thumbnail });
  return uniqueNonEmpty(thumbnail ? [item?.thumbnail_url, item?.preview_url] : [item?.url]);
}

function accountHistoryProviderText(item) {
  return accountHistoryIsV1(item) ? historyProviderResultText(item) : v2HistoryProviderResultText(item);
}

function openAccountHistoryLightbox(item, index = 0) {
  if (!accountHistoryIsV1(item)) {
    openV2HistoryLightbox(item, index);
    return;
  }
  const title = accountHistoryCardPrompt(item);
  openImageLightbox({
    id: item.id,
    title: title ? title.slice(0, 34) : `历史图片 ${index + 1}`,
    historyTitle: title,
    url: accountHistoryImageUrl(item, { thumbnail: false }),
    downloadUrl: v1ExplicitDownloadUrl(item),
    thumbnailUrl: accountHistoryImageUrl(item),
    previewUrl: accountHistoryImageUrl(item, { preview: true }),
    format: item.format || "png",
    meta: historyMetaText(item),
    promptText: promptTextFromHistoryItem(item),
  });
}

function renderVeyraUsageList(items = []) {
  if (!accountSectionVisible(els.veyraUsageList)) return;
  if (!els.veyraUsageList) return;
  els.veyraUsageList.innerHTML = "";
  if (!hasVeyraClientSession()) {
    renderAccountEmpty(els.veyraUsageList, "登录后这里会展示 Alchemy 生图资金流水。");
    return;
  }
  if (!items.length) {
    renderAccountEmpty(els.veyraUsageList, "当前账户还没有资金消耗记录。");
    return;
  }
  items.slice(0, 40).forEach((item) => {
    const row = document.createElement("article");
    row.className = "account-usage-row";
    const main = document.createElement("div");
    const amount = document.createElement("strong");
    amount.textContent = `-${formatVeyraMoney(item.amount)}`;
    const meta = document.createElement("span");
    meta.textContent = `${item.source || "alchemy"} · ${formatDate(item.created_at)}${item.replayed ? " · 已重放" : ""}`;
    main.append(amount, meta);

    const side = document.createElement("div");
    const balance = document.createElement("strong");
    balance.textContent = formatVeyraMoney(item.balance_after);
    const reference = document.createElement("span");
    reference.textContent = item.reference_id || item.idempotency_key || "-";
    side.append(balance, reference);
    row.append(main, side);
    els.veyraUsageList.appendChild(row);
  });
}

function accountOverviewDemanded() {
  const overview = document.querySelector('[data-account-view="overview"]');
  return Boolean(overview && !overview.hidden
    && (activePanelName() === "account" || document.body.dataset.mobileActiveSurface === "account"));
}

function accountSectionVisible(node) {
  if (!node || !accountOverviewDemanded() || node.closest("[hidden]")) return false;
  const section = node.closest("section") || node;
  const rect = section.getBoundingClientRect();
  return rect.bottom > 0 && rect.top < window.innerHeight;
}

function observeAccountOverviewSections() {
  veyraState.sectionObserver?.disconnect();
  if (veyraState.sectionScrollListener) document.removeEventListener("scroll", veyraState.sectionScrollListener, true);
  veyraState.sectionScrollListener = null;
  if (!accountOverviewDemanded()) return;
  const rendered = new Set();
  const render = () => {
    if (!rendered.has("history") && accountSectionVisible(els.veyraAccountHistoryGrid)) {
      rendered.add("history");
      renderVeyraAccountHistory(veyraState.history);
    }
    if (!rendered.has("usage") && accountSectionVisible(els.veyraUsageList)) {
      rendered.add("usage");
      renderVeyraUsageList(veyraState.usage);
    }
    if (!rendered.has("templates") && accountSectionVisible(els.veyraTemplateHistoryList)) {
      if (veyraState.templateHistoryReady) rendered.add("templates");
      loadVeyraTemplateHistorySection().catch((error) => {
        if (accountOverviewDemanded()) setVeyraAccountLoadNotice(`模板记录暂时无法完整读取：${friendlyError(error)}`);
      });
    }
  };
  if (typeof IntersectionObserver === "function") {
    veyraState.sectionObserver = new IntersectionObserver(render);
    for (const node of [els.veyraAccountHistoryGrid, els.veyraTemplateHistoryList, els.veyraUsageList]) {
      if (node) veyraState.sectionObserver.observe(node.closest("section") || node);
    }
  } else {
    veyraState.sectionScrollListener = render;
    document.addEventListener("scroll", render, true);
  }
  render();
}

async function loadVeyraTemplateHistorySection() {
  if (!accountSectionVisible(els.veyraTemplateHistoryList)) return;
  if (veyraState.templateHistoryReady) {
    renderVeyraTemplateHistory(veyraState.usedTemplates);
    return;
  }
  if (veyraState.templateHistoryPromise) {
    await veyraState.templateHistoryPromise;
    if (!veyraState.templateHistoryReady && accountSectionVisible(els.veyraTemplateHistoryList)) return loadVeyraTemplateHistorySection();
    return;
  }
  const epoch = veyraState.overviewEpoch || 0;
  const demanded = () => epoch === (veyraState.overviewEpoch || 0) && accountSectionVisible(els.veyraTemplateHistoryList);
  veyraState.templateHistoryPromise = (async () => {
    const entries = await buildVeyraTemplateHistory(veyraState.templateHistoryItems || [], { shouldContinue: demanded });
    if (!demanded()) return;
    veyraState.usedTemplates = entries;
    veyraState.templateHistoryReady = true;
    renderVeyraTemplateHistory(entries);
  })();
  try {
    await veyraState.templateHistoryPromise;
  } finally {
    veyraState.templateHistoryPromise = null;
  }
}

async function loadVeyraAccountPanel({ silent = true, force = false } = {}) {
  if (!accountOverviewDemanded()) return veyraState.account;
  if (veyraState.overviewPromise) {
    const joinedEpoch = veyraState.overviewEpoch || 0;
    await veyraState.overviewPromise;
    if (joinedEpoch !== (veyraState.overviewEpoch || 0) && veyraState.overviewDirty && accountOverviewDemanded()) return loadVeyraAccountPanel({ silent });
    return veyraState.account;
  }
  if (veyraState.overviewLoaded && !veyraState.overviewDirty && !force) {
    renderVeyraAccountSummary();
    observeAccountOverviewSections();
    return veyraState.account;
  }
  veyraState.overviewEpoch = (veyraState.overviewEpoch || 0) + 1;
  const epoch = veyraState.overviewEpoch || 0;
  const token = getVeyraToken();
  const current = () => epoch === (veyraState.overviewEpoch || 0) && token === getVeyraToken();
  setVeyraAccountLoading(true);
  setVeyraAccountLoadNotice("");
  veyraState.overviewPromise = (async () => {
    if (!getVeyraToken() && !veyraState.account && !(await hasValidVeyraSession())) {
      if (current() && accountOverviewDemanded()) renderVeyraSignedOut();
      return null;
    }
    if (!current() || !accountOverviewDemanded()) return null;
    const results = await Promise.allSettled([
      refreshVeyraAccount(),
      request(`/v1/image/history?limit=${accountV1HistoryWindow}&offset=0`),
      loadV2HistoryResponse({ limit: accountV2HistoryWindow, offset: 0, timeoutMs: v2AccountHistoryTimeoutMs }),
      request("/v1/veyra/usage?limit=100"),
      v2Request("/veyra/usage?limit=100"),
    ]);
    if (!current()) return null;
    const [accountResult, v1HistoryResult, v2HistoryResult, v1UsageResult, v2UsageResult] = results;
    const value = (result) => result.status === "fulfilled" ? result.value : null;
    const account = value(accountResult);
    if (account) setVeyraAccount(account);
    if (!current()) return null;
    if (!account && !veyraState.account) {
      if (accountOverviewDemanded()) renderVeyraSignedOut();
      return null;
    }
    const v1History = value(v1HistoryResult);
    const v2History = value(v2HistoryResult);
    const v1Usage = value(v1UsageResult);
    const v2Usage = value(v2UsageResult);
    const failedSections = [];
    if (!v1History || !v2History) failedSections.push("生成记录");
    if (!v1Usage || !v2Usage) failedSections.push("资金流水");
    if (!v2History) failedSections.push("模板记录");
    if (!account) failedSections.unshift("账户信息");
    // These are deliberately sampled windows, not API totals or the module's loaded cards.
    if (v1History || v2History) veyraState.history = mergeAccountHistory(v1History?.items || [], v2History?.items || []);
    if (v1Usage || v2Usage) veyraState.usage = mergeVeyraUsage(v1Usage?.items || [], v2Usage?.items || []);
    if (v2History) {
      veyraState.templateHistoryItems = v2History.items || [];
      veyraState.usedTemplates = await buildVeyraTemplateHistory(veyraState.templateHistoryItems, { enrich: false });
      veyraState.templateHistoryReady = false;
    }
    if (!current()) return null;
    veyraState.overviewLoaded = true;
    veyraState.overviewDirty = failedSections.length > 0;
    if (accountOverviewDemanded()) {
      renderVeyraAccountSummary();
      observeAccountOverviewSections();
      if (failedSections.length) setVeyraAccountLoadNotice(`${failedSections.join("、")}暂时无法完整读取，已加载的内容仍可查看；请稍后刷新。`);
      else if (!silent) showGlobalToast("账户信息已刷新。");
    }
    return veyraState.account;
  })();
  try {
    return await veyraState.overviewPromise;
  } catch (error) {
    if (current() && accountOverviewDemanded()) setVeyraAccountLoadNotice(`账户刷新失败：${friendlyError(error)}`);
    throw error;
  } finally {
    veyraState.overviewPromise = null;
    setVeyraAccountLoading(false);
  }
}

async function refreshVeyraAccountPanelAfterHistoryChange() {
  veyraState.overviewEpoch = (veyraState.overviewEpoch || 0) + 1;
  veyraState.overviewDirty = true;
  veyraState.templateHistoryReady = false;
  if (!hasVeyraClientSession() || !accountOverviewDemanded()) return;
  try {
    await loadVeyraAccountPanel({ silent: true });
  } catch (error) {
    console.warn("Veyra account panel refresh failed", error);
  }
}


async function v2Request(path, options = {}) {
  const headers = {};
  if (options.body) headers["Content-Type"] = "application/json";
  if (options.headers) Object.assign(headers, options.headers);
  const token = getVeyraToken();
  if (token && !options.skipVeyraAuth && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }
  const url = `${v2ApiBase}${path}`;
  const method = options.method || "GET";
  const started = !options.body && !options.headers
    && globalThis.takeAlchemyV3StartupResponse?.(url, method, headers.Authorization || "", options.signal);
  const init = {
    method,
    headers: Object.keys(headers).length ? headers : undefined,
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "include",
    signal: options.signal,
  };
  const catalog = globalThis.isV2CatalogQuery?.(url, method);
  const epoch = catalog && state.historyAuthEpoch;
  const response = (started && await started) || await (catalog
    ? globalThis.fetchV2CatalogRead(url, init, () => token === getVeyraToken() && epoch === state.historyAuthEpoch)
    : fetch(url, init));
  if (!response.ok) {
    const detail = await response.text();
    if (response.status === 401 && !options.skipVeyraAuth && token === getVeyraToken()) {
      await handleVeyraUnauthorized();
    }
    const buildError = (message) => {
      const error = new Error(message || `HTTP ${response.status}`);
      error.status = response.status;
      error.retryAfter = response.headers?.get?.("Retry-After");
      return error;
    };
    try {
      const payload = JSON.parse(detail);
      const payloadMessage = v2ErrorMessageFromPayload(payload, detail);
      throw buildError(payloadMessage);
    } catch (error) {
      if (error instanceof SyntaxError) throw buildError(detail);
      throw error;
    }
  }
  return response.json();
}

function v2ErrorMessageFromPayload(payload, fallbackText = "") {
  if (!payload || typeof payload !== "object") return fallbackText;
  if (typeof payload.detail === "string") return payload.detail;
  if (payload.detail && typeof payload.detail === "object") {
    if (typeof payload.detail.message === "string") return payload.detail.message;
    if (typeof payload.detail.error_code === "string") return payload.detail.error_code;
    if (typeof payload.detail.code === "string") return payload.detail.code;
  }
  if (typeof payload.message === "string") return payload.message;
  if (typeof payload.error === "string") return payload.error;
  return fallbackText;
}

function v2UploadFileKey(file) {
  return JSON.stringify([file.name, file.size, file.lastModified]);
}

async function handleV2Asset(retryFiles) {
  const files = Array.isArray(retryFiles) ? retryFiles : Array.from(els.v2AssetInput?.files || []);
  if (!files.length) return;
  const imageFiles = files.filter(isImageAssetFile);
  if (imageFiles.length !== files.length) {
    updateV2Notice("V2 上传素材目前只支持图片，已跳过非图片文件。", "warning");
  }
  if (!imageFiles.length) {
    if (els.v2AssetInput) els.v2AssetInput.value = "";
    renderV2AssetPanel();
    updateV2Notice(v2State.uploadedAssets.length ? `未添加有效图片，已保留当前 ${v2State.uploadedAssets.length} 张素材。` : "没有可上传的图片素材。", "warning");
    return;
  }
  const role = v2PrimaryAssetRole();
  const strength = v2SelectedAssetStrength();
  if (els.v2AssetName) els.v2AssetName.textContent = `${imageFiles.length} 张素材上传中`;
  if (els.v2AssetState) els.v2AssetState.textContent = "上传中";
  renderV2AssetPreview(imageFiles[0], imageFiles.length);
  const pendingUploads = v2State.pendingAssetUploads;
  let uploadedCount = 0;
  const upload = (async () => {
    for (const file of imageFiles) {
      const asset = await uploadV2AssetFile(file, { role, strength });
      if (pendingUploads !== v2State.pendingAssetUploads) return;
      v2State.uploadedAssets.push(asset);
      v2State.failedAssetUploads.delete(v2UploadFileKey(file));
      uploadedCount += 1;
      if (els.v2AssetState) els.v2AssetState.textContent = `上传 ${uploadedCount}/${imageFiles.length}`;
    }
    if (!v2State.failedAssetUploads.size) updateV2Notice(`已上传 ${uploadedCount} 张素材。`, "success");
  })();
  pendingUploads.add(upload);
  try {
    await upload;
  } catch (error) {
    if (pendingUploads !== v2State.pendingAssetUploads) return;
    for (const file of imageFiles.slice(uploadedCount)) {
      v2State.failedAssetUploads.set(v2UploadFileKey(file), file);
    }
    updateV2Notice(`素材上传未完成。请重传或移除：${friendlyError(error)}`, "error");
  } finally {
    pendingUploads.delete(upload);
    if (pendingUploads === v2State.pendingAssetUploads) {
      if (els.v2AssetInput) els.v2AssetInput.value = "";
      renderV2AssetPanel();
    }
  }
}

async function uploadV2AssetFile(file, { role, strength }) {
  const mimeType = file.type || imageMimeTypeFromName(file.name);
  const upload = await v2Request("/uploads", {
    method: "POST",
    body: {
      filename: file.name,
      mime_type: mimeType,
      size_bytes: file.size,
      role,
      constraint_strength: strength,
      intended_use: "v2_image_generation",
    },
  });
  if (!upload.upload_url) {
    throw new Error("素材未通过 V2 上传校验。");
  }
  await uploadBinaryFile(`${v2ApiBase}/uploads/${encodeURIComponent(upload.asset_id)}/content`, file, mimeType);
  const asset = await v2Request(`/uploads/${encodeURIComponent(upload.asset_id)}/complete`, { method: "POST" });
  if (asset.status !== "ready") {
    throw new Error(asset.error?.message || `素材状态：${asset.status}`);
  }
  return {
    asset_id: asset.asset_id,
    filename: asset.filename || file.name,
    status: asset.status,
    role,
    constraint_strength: strength,
    brief: asset.brief || null,
    source_url: asset.source_url || null,
    preview_url: asset.thumbnail_url || asset.source_url || null,
  };
}

function v2SelectedAssetRoles() {
  return Array.from(document.querySelectorAll("[data-v2-asset-role]:checked"))
    .map((input) => input.dataset.v2AssetRole)
    .filter(Boolean);
}

function v2PrimaryAssetRole() {
  return v2SelectedAssetRoles()[0] || v2State.uploadedAssets[0]?.role || "style_reference";
}

function v2SelectedAssetStrength() {
  return els.v2AssetStrengthInput?.value || v2State.uploadedAssets[0]?.constraint_strength || "strong";
}

function v2AssetPayload() {
  if (!v2State.uploadedAssets.length) return [];
  const roles = v2RolesForCurrentPrompt();
  if (!roles.length) {
    throw new Error("请至少选择一个 V2 素材用途。");
  }
  const strength = v2SelectedAssetStrength();
  const notes = els.v2AssetNotesInput?.value.trim() || "";
  return v2State.uploadedAssets.flatMap((asset) =>
    roles.map((role) => ({
      asset_id: asset.asset_id,
      role,
      constraint_strength: strength,
      notes,
    }))
  );
}

function v2FavoriteReferencePayload(asset) {
  if (!asset?.asset_id) return [];
  return [
    {
      asset_id: asset.asset_id,
      role: "composition_reference",
      constraint_strength: "required",
      notes: "Use the selected starred V2 history image as the continuation frame: preserve its composition, lighting, palette, spatial hierarchy, and visual rhythm while applying the current user changes. If the current user change conflicts with an object, prop, text, or surface in the reference image, replace the conflicting reference detail instead of preserving it.",
    },
  ];
}

function v2RolesForCurrentPrompt() {
  const roles = v2SelectedAssetRoles();
  if (v2PromptRequestsUploadedContentSource() && !roles.includes("subject_reference")) {
    return [...roles, "subject_reference"];
  }
  return roles;
}

function v2PromptRequestsUploadedContentSource() {
  const text = `${els.v2PromptInput?.value || ""} ${els.v2AssetNotesInput?.value || ""}`.toLowerCase();
  if (!text.trim()) return false;
  const hasUploadedSource =
    /(上传(的)?(图片|图|素材|参考图)|参考图|上次(的)?图片|原图|图里|图中|图片里|图片中|uploaded\s+(image|asset|reference)|source\s+(image|poster|asset))/i.test(text);
  const hasContent =
    /(食物内容|食物部分|菜品|菜名|食品|美食|餐食|商品内容|产品内容|文案|文字|标题|价格|优惠|套餐|配送|加购|页脚|购买|规则|二维码|qr|copy|text|menu|food|dish|product|offer|price)/i.test(text);
  const hasTransfer =
    /(摘取|提取|抽取|取出|保留|完整保留|体现|放到|匹配到|迁移|转移|套到|套进|设计成|改成|替换|replace|extract|migrate|transfer|preserve|fit\s+into|adapt\s+into)/i.test(text);
  const hasTemplate = /(模板|案例|海报|poster|template|case|layout)/i.test(text);
  return hasUploadedSource && hasContent && (hasTransfer || hasTemplate);
}

function renderV2AssetPreview(file, count = 1) {
  if (!els.v2AssetPreview || !els.v2AssetPreviewLabel) return;
  els.v2AssetPreview.classList.remove("empty-asset-preview");
  els.v2AssetPreview.style.backgroundImage = "";
  els.v2AssetPreviewLabel.textContent = count > 1 ? `${file.name} 等 ${count} 张` : file.name;
  const pendingUploads = v2State.pendingAssetUploads;
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    if (pendingUploads !== v2State.pendingAssetUploads) return;
    els.v2AssetPreview.style.backgroundImage = `url("${reader.result}")`;
    els.v2AssetPreviewLabel.textContent = "";
  });
  reader.readAsDataURL(file);
}

function resetV2AssetPreview() {
  if (!els.v2AssetPreview || !els.v2AssetPreviewLabel) return;
  els.v2AssetPreview.classList.add("empty-asset-preview");
  els.v2AssetPreview.style.backgroundImage = "";
  els.v2AssetPreviewLabel.textContent = "未选择素材";
}

function renderV2AssetPanel() {
  const hasAsset = v2State.uploadedAssets.length > 0;
  const hasFailed = v2State.failedAssetUploads.size > 0;
  const roles = v2SelectedAssetRoles();
  const role = roles[0] || v2PrimaryAssetRole();
  const strength = v2SelectedAssetStrength();
  if (hasAsset) {
    v2State.uploadedAssets = v2State.uploadedAssets.map((asset) => ({ ...asset, role, roles, constraint_strength: strength }));
  }
  if (els.v2AssetState) els.v2AssetState.textContent = hasFailed ? "有素材未上传" : hasAsset ? "已就绪" : "可选";
  if (els.v2AssetList) {
    els.v2AssetList.innerHTML = "";
    els.v2AssetList.classList.toggle("empty-v2-list", !hasAsset && !hasFailed);
    if (!hasAsset && !hasFailed) {
      els.v2AssetList.textContent = "暂无上传素材";
    } else {
      v2State.uploadedAssets.forEach((asset) => {
        const row = document.createElement("div");
        row.className = "v2-asset-row";
        const title = document.createElement("strong");
        title.textContent = asset.filename || asset.asset_id;
        const detail = document.createElement("span");
        const summary = asset.brief?.visual_summary ? ` · ${asset.brief.visual_summary}` : "";
        const roleText = roles.length ? roles.map(assetRoleLabel).join(" + ") : "请选择用途";
        detail.textContent = `${roleText} · ${v2ConstraintStrengthLabel(strength)}${summary}`;
        row.append(title, detail);
        const selected = v2State.editSourceAssetId === asset.asset_id;
        appendV2EditSourceButton(row, selected, () => {
          v2State.editSourceAssetId = selected ? null : asset.asset_id;
          renderV2AssetPanel();
        });
        els.v2AssetList.appendChild(row);
      });
    }
    for (const [key, file] of v2State.failedAssetUploads) {
      const row = document.createElement("div");
      row.className = "v2-asset-row";
      const label = document.createElement("strong");
      label.textContent = `${file.name} · 未上传`;
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "button compact ghost";
      retry.textContent = "重传";
      retry.disabled = v2State.pendingAssetUploads.size > 0;
      retry.addEventListener("click", () => {
        retry.disabled = true;
        void handleV2Asset([file]);
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "button compact ghost";
      remove.textContent = "移除";
      remove.addEventListener("click", () => {
        v2State.failedAssetUploads.delete(key);
        renderV2AssetPanel();
        if (!v2State.failedAssetUploads.size) updateV2Notice("已移除未上传的素材。", "info");
      });
      row.append(label, retry, remove);
      els.v2AssetList.appendChild(row);
    }
  }
  if (els.v2AssetLockHint) {
    els.v2AssetLockHint.textContent = v2State.selectedTemplateId
      ? "已选案例优先锁定画面；上传素材只填入主体、Logo、人脸等可替换位置。"
      : "未选案例时，中枢会自由结合素材与案例库。";
  }
}

function clearV2Asset(options = {}) {
  v2State.uploadedAssets = [];
  v2State.pendingAssetUploads = new Set();
  v2State.failedAssetUploads = new Map();
  v2State.editSourceAssetId = null;
  if (els.v2AssetInput) els.v2AssetInput.value = "";
  if (els.v2AssetName) els.v2AssetName.textContent = "可与案例、提示词协作生效";
  resetV2AssetPreview();
  renderV2AssetPanel();
  if (!options.keepNotice) updateV2Notice("已清空 V2 上传素材。", "info");
}

function v2ConstraintStrengthLabel(value) {
  const labels = {
    required: "必须保留",
    strong: "强参考",
    soft: "弱参考",
  };
  return labels[value] || value || "强参考";
}

async function handleAsset() {
  const files = Array.from(els.assetInput?.files || []);
  if (!files.length) return;
  const imageFiles = files.filter(isImageAssetFile);
  if (imageFiles.length !== files.length) {
    showNotice("高级版素材目前只支持图片，已跳过非图片文件。", "warning");
  }
  if (!imageFiles.length) {
    els.assetInput.value = "";
    els.assetState.textContent = "拒绝";
    renderAssetPanel();
    showNotice(state.assets.length ? `未添加有效图片，已保留当前 ${state.assets.length} 张素材。` : "没有可上传的图片素材。", "warning");
    return;
  }
  const roles = selectedAssetRolesFromDom();
  const consent = AlchemyAssetConsent.confirmUse(imageFiles.length, roles);
  if (!consent) {
    els.assetInput.value = "";
    return;
  }
  state.assetMode = "advanced";
  els.assetState.textContent = "上传";
  renderAssetPreview(imageFiles[0], imageFiles.length);
  try {
    const uploaded = [];
    for (const file of imageFiles) {
      uploaded.push(await uploadV1AssetFile(file, consent, primaryAssetRole(roles)));
      els.assetState.textContent = `上传 ${uploaded.length}/${imageFiles.length}`;
    }
    state.assets = [...state.assets, ...uploaded];
    state.assetIds = state.assets.map((asset) => asset.asset_id);
    renderAssetPanel();
    els.assetState.textContent = "高级";
    showNotice(`已追加 ${uploaded.length} 张素材，当前共 ${state.assets.length} 张；生成时会作为多图参考传入。`, "success");
  } catch (error) {
    els.assetState.textContent = "失败";
    renderAssetPanel();
    showNotice(`高级素材上传失败：${friendlyError(error)}`, "error");
  } finally {
    els.assetInput.value = "";
  }
}

async function uploadV1AssetFile(file, consent, role) {
  if (!consent?.user_confirmed_rights) throw new Error("未确认素材授权，已保留当前素材。");
  const mimeType = file.type || imageMimeTypeFromName(file.name);
  const upload = await request("/v1/assets/upload-url", {
    method: "POST",
    body: {
      filename: file.name,
      mime_type: mimeType,
      size_bytes: file.size,
      declared_role: role,
      intended_use: "image_generation",
      consent,
    },
  });
  if (!upload.upload_url) {
    throw new Error("素材未通过校验，请更换素材后重试。");
  }
  await uploadBinaryFile(upload.upload_url || `/v1/assets/${encodeURIComponent(upload.asset_id)}/content`, file, mimeType);
  const asset = await request(`/v1/assets/${upload.asset_id}/complete`, { method: "POST" });
  if (asset.status !== "ready") {
    throw new Error(asset.error?.message || `素材状态：${asset.status}`);
  }
  addEvent("asset.status", `${asset.id} · ${asset.material_brief?.asset_type || "image"}`);
  return {
    asset_id: asset.id,
    confirmedUse: consent,
    filename: asset.filename || file.name,
    status: asset.status,
    material_brief: asset.material_brief || null,
    source_url: asset.source_url || `/v1/assets/${asset.id}/content`,
  };
}

function isImageAssetFile(file) {
  const mimeType = file.type || imageMimeTypeFromName(file.name);
  return mimeType.startsWith("image/");
}

function imageMimeTypeFromName(filename = "") {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
  if (lower.endsWith(".png")) return "image/png";
  if (lower.endsWith(".webp")) return "image/webp";
  if (lower.endsWith(".gif")) return "image/gif";
  if (lower.endsWith(".avif")) return "image/avif";
  if (lower.endsWith(".bmp")) return "image/bmp";
  return "application/octet-stream";
}

async function uploadBinaryFile(pathOrUrl, file, mimeType) {
  const headers = {
    "Content-Type": mimeType,
    "X-Asset-Mime-Type": mimeType,
  };
  const token = getVeyraToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(pathOrUrl, {
    method: "PUT",
    headers,
    body: file,
    credentials: "include",
  });
  if (!response.ok) {
    const detail = await response.text();
    if (response.status === 401) await handleVeyraUnauthorized();
    throw new Error(detail);
  }
  return response.json();
}

async function fileToBase64(file) {
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  const chunks = [];
  const chunkSize = 0x8000;
  for (let index = 0; index < bytes.length; index += chunkSize) {
    chunks.push(String.fromCharCode(...bytes.subarray(index, index + chunkSize)));
  }
  return window.btoa(chunks.join(""));
}

function renderAssetPreview(file, count = 1) {
  els.assetPreview.classList.remove("empty-asset-preview");
  els.assetPreview.style.backgroundImage = "";
  els.assetPreviewLabel.textContent = count > 1 ? `${file.name} 等 ${count} 张` : file.name;
  if (!file.type.startsWith("image/")) {
    els.assetPreview.classList.add("document-preview");
    return;
  }
  els.assetPreview.classList.remove("document-preview");
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    els.assetPreview.style.backgroundImage = `url("${reader.result}")`;
    els.assetPreviewLabel.textContent = "";
  });
  reader.readAsDataURL(file);
}

function resetAssetPreview() {
  els.assetPreview.classList.add("empty-asset-preview");
  els.assetPreview.classList.remove("document-preview");
  els.assetPreview.style.backgroundImage = "";
  els.assetPreviewLabel.textContent = "未选择素材";
}

function clearV1Asset(options = {}) {
  state.assetIds = [];
  state.assets = [];
  state.assetMode = "basic";
  if (els.assetInput) els.assetInput.value = "";
  resetAssetPreview();
  renderAssetPanel();
  if (!options.keepNotice) {
    showNotice("已清除高级版参考素材。", "info");
    showGlobalToast("高级版素材已清除。");
  }
}

function renderAssetPanel() {
  const hasAssets = state.assets.length > 0;
  if (els.assetState) els.assetState.textContent = hasAssets ? "高级" : "空";
  if (els.clearAssetBtn) els.clearAssetBtn.hidden = !hasAssets;
  if (els.assetName) {
    els.assetName.textContent = hasAssets ? `${state.assets.length} 张素材已就绪` : "支持多图，单次最多 6 张";
  }
  if (!els.assetList) return;
  els.assetList.innerHTML = "";
  els.assetList.classList.toggle("empty-v2-list", !hasAssets);
  if (!hasAssets) {
    els.assetList.textContent = "暂无上传素材";
    return;
  }
  const roles = selectedAssetRolesFromDom();
  const strength = Number(els.assetStrengthInput?.value || 65);
  state.assets.forEach((asset, index) => {
    const row = document.createElement("div");
    row.className = "v2-asset-row";
    const title = document.createElement("strong");
    title.textContent = `${index + 1}. ${asset.filename || asset.asset_id}`;
    const detail = document.createElement("span");
    const summary = asset.material_brief?.summary || asset.material_brief?.asset_type || "";
    const roleText = roles.length ? roles.map(assetRoleLabel).join(" + ") : "请选择用途";
    detail.textContent = `${roleText} · 强度 ${strength}%${summary ? ` · ${summary}` : ""}`;
    row.append(title, detail);
    els.assetList.appendChild(row);
  });
}

function imageAssetPayload() {
  if (!state.assetIds.length) {
    state.assetMode = "basic";
    return {
      asset_mode: "basic",
      asset_ids: [],
    };
  }
  state.assetMode = "advanced";
  const roles = selectedAssetRolesFromDom();
  state.selectedAssetRoles = roles;
  if (!roles.length) {
    throw new Error("请至少选择一个高级版素材用途。");
  }
  return {
    asset_mode: "advanced",
    asset_intents: AlchemyAssetConsent.forAssets(state.assets, state.assetIds, roles)
      .map(({ assetId, role, consent }) => advancedAssetIntentPayload(assetId, role, consent)),
  };
}

function advancedAssetIntentPayload(assetId, role, consent) {
  const placementAnchor = els.assetPlacementInput?.value || "bottom_right";
  return {
    asset_id: assetId,
    role,
    priority: assetRolePriority(role),
    preservation: els.assetPreservationInput?.value || (role === "logo_overlay" ? "exact" : "medium"),
    strength: Number(els.assetStrengthInput?.value || 65) / 100,
    notes: els.assetIntentNotesInput?.value.trim() || "",
    placement:
      role === "logo_overlay"
        ? {
            anchor: placementAnchor,
            margin_ratio: 0.06,
            width_ratio: 0.18,
            opacity: 1,
            safe_area: true,
          }
        : null,
    consent,
  };
}

function v1ImageJobReady(job) {
  return job?.status === "ready" && Array.isArray(job.outputs) && job.outputs.length > 0;
}

function v1ImageJobDeferred(job) {
  return Boolean(job?.polling_deferred);
}

function v1ImageJobDeferredMessage(job, actionLabel = "生成") {
  return job?.polling_message || `${actionLabel}任务已提交，后台仍在处理；稍后刷新历史即可看到结果。`;
}

function deferV1ImageJob(job, message) {
  return {
    ...(job || {}),
    status: job?.status || "generating",
    outputs: Array.isArray(job?.outputs) ? job.outputs : [],
    polling_deferred: true,
    polling_message: message,
  };
}

function v1ImageJobTerminal(job) {
  return ["ready", "failed", "provider_not_configured", "rejected", "canceled"].includes(job?.status);
}

function v1ImageJobPollDelay(attempt) {
  if (attempt < 4) return 1200;
  if (attempt < 30) return 2500;
  if (attempt >= 120) return 10000;
  return 5000;
}

function v1BridgeWaitMessage(job) {
  const code = String(job?.error?.code || "");
  if (!code.startsWith("bridge_")) return "";
  const state = code.slice("bridge_".length);
  const messages = {
    codex_turn_timed_out: "Codex 生图超过 600 秒；本机进程已停止，Bridge 确认后已释放执行名额，但上游可能仍完成。重新生成可能产生重复结果；本任务不会自动切换 API。",
    codex_turn_timeout_unconfirmed: "Codex 生图超过 600 秒，但 Bridge 未能确认本机进程已退出；名额仍被占用并等待对账。本任务不会自动切换 API。",
    execution_reconciliation_overdue: "执行租约已过期，但没有证据证明上游执行已停止。任务仍保留在 Bridge 中，请核对同一任务。",
    queued: "Bridge 已接收原任务，正在排队等待 Codex 节点。",
    claimed: "Codex 节点已接收原任务，正在准备执行。",
    running: "Codex 节点正在执行原图任务。",
    execution_unknown: "Bridge 尚未确认原任务的执行结果，系统正在继续对账。",
    bridge_submission_unknown: "Bridge 尚未确认是否接收原任务，系统正在查询同一任务。",
    awaiting_user: "Bridge 任务等待人工处理，请检查执行窗口。",
    artifacts_ready: "Bridge 已有生成结果，Alchemy 正在接收并登记原图。",
    bridge_store_busy: "Bridge 输入存储暂忙；系统会继续检查原任务状态。",
  };
  return messages[state] || "";
}

function delay(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function scrollV1GalleryIntoView() {
  try {
    els.galleryWrap?.scrollIntoView?.({ behavior: "smooth", block: "start" });
  } catch (error) {
    console.warn("V1 gallery scroll failed", error);
  }
}

async function refreshV1GenerationSideEffects() {
  const tasks = [
    ["history", () => refreshHistory({ silent: true, invalidate: true })],
    ["account", () => refreshVeyraAccountPanelAfterHistoryChange()],
    ["events", () => refreshEvents()],
  ];
  for (const [label, task] of tasks) {
    try {
      await task();
    } catch (error) {
      console.warn(`V1 post-generation ${label} refresh failed`, error);
    }
  }
}

async function waitForV1ImageJob(initialJob, { actionLabel = "生成", onJobUpdate = null } = {}) {
  let job = initialJob;
  let transientErrors = 0;
  for (let attempt = 0; ; attempt += 1) {
    state.currentJob = job;
    onJobUpdate?.(job);
    if (globalThis.syncAlchemySettlement?.("V1", job, request)) {
      await globalThis.waitForAlchemySettlement("V1", job);
    }
    const bridgeTimedOut = job?.error?.code === "bridge_codex_turn_timed_out";
    const bridgeTimeoutUnconfirmed = job?.error?.code === "bridge_codex_turn_timeout_unconfirmed";
    setStatus(bridgeTimedOut ? "Codex 超时，名额已释放" : bridgeTimeoutUnconfirmed ? "Codex 超时，名额待对账" : job?.status || "生成中", job?.outputs?.length || 0, job?.trace_id || "-");
    const bridgeMessage = v1BridgeWaitMessage(job);
    if (bridgeMessage) {
      const bridgeState = String(job?.error?.code || "").slice("bridge_".length);
      showNotice(bridgeMessage, ["execution_unknown", "bridge_submission_unknown", "awaiting_user", "codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue"].includes(bridgeState) ? "warning" : "info");
    }
    if (v1ImageJobReady(job) || v1ImageJobTerminal(job)) {
      globalThis.AlchemyReceipts?.observe?.("v1", job.session_id, job);
      return job;
    }
    if (!job?.id) {
      return job;
    }
    if (attempt === 0) {
      showNotice(`${actionLabel}任务已提交，后台正在生成。`, "info");
    }
    await delay(v1ImageJobPollDelay(attempt));
    try {
      job = await readWithTimeout(request, `/v1/image/jobs/${encodeURIComponent(job.id)}`);
      transientErrors = 0;
      onJobUpdate?.(job);
    } catch (error) {
      transientErrors += 1;
      if (transientErrors >= 3) {
        showNotice(`${actionLabel}任务状态暂时无法读取，正在继续查询同一任务。`, "warning");
      }
    }
  }
}

async function generateImage(options = {}) {
  if (globalThis.AlchemyReceipts?.original?.("v1")) {
    globalThis.AlchemyReceipts.renderOriginals();
    return null;
  }
  if (options instanceof Event) options = {};
  const showProfessionalProgress = options.progressTarget !== "simple-v1";
  const prompt = els.promptInput.value.trim();
  if (!prompt) {
    showNotice("信息不全：请先填写提示词后再生成图片。", "warning");
    showGlobalToast("请先填写提示词。", "error");
    els.promptInput.focus();
    return null;
  }
  await ensureSession();
  await flushProviderSettingsSync({ silent: true });
  if (
    !state.imageProviderReady ||
    els.llmGatewayApiKeyInput.value.trim() ||
    els.openaiApiKeyInput.value.trim() ||
    els.doubaoImageApiKeyInput.value.trim() ||
    els.geminiImageApiKeyInput.value.trim()
  ) {
    await syncProviderSettings({ silent: true });
  }
  if (!state.imageProviderReady) {
    showNotice(`生图模型未就绪。请先配置当前选择的 ${providerLabel(state.selectedProvider)} 独立 API。`, "warning");
    const keyInput = state.selectedProvider === "gemini_image"
      ? els.geminiImageApiKeyInput
      : state.selectedProvider === "doubao_image"
        ? els.doubaoImageApiKeyInput
        : els.openaiApiKeyInput;
    keyInput.focus();
    return null;
  }

  let assetPayload;
  try {
    if (els.generateBtn.disabled) return null;
    assetPayload = imageAssetPayload();
  } catch (error) {
    showNotice(friendlyError(error), "warning");
    return null;
  }

  toggleBusy(true);
  const imageRequestOverrides = options.imageRequestOverrides || {};
  const count = Number(imageRequestOverrides.count ?? els.countInput.value);
  const requestQuality = imageRequestOverrides.quality || state.selectedQuality;
  const requestIntensity = imageRequestOverrides.workIntensity || state.selectedIntensity;
  const requestFormat = imageRequestOverrides.outputFormat || state.selectedFormat;
  const requestSize = Object.prototype.hasOwnProperty.call(imageRequestOverrides, "size")
    ? imageRequestOverrides.size
    : state.selectedSize;
  const providerName = providerLabel(state.selectedProvider);
  const modeText = assetPayload.asset_mode === "advanced" ? "V1.0 高级版" : "V1.0 基础版";
  showNotice(`${modeText}正在生成 ${count} 张图片；使用 ${providerName} 独立通道，质量：${qualityMap[requestQuality] || qualityMap[state.selectedQuality]}。`, "info");
  if (showProfessionalProgress) {
    startImageProgress({
      label: "生成中",
      count,
      providerName,
      stageKey: "submitting",
      detail: `正在提交 ${count} 张图片任务到 ${providerName}。`,
    });
  }
  renderSkeleton(count);
  let submittedJob = null;
  try {
    const body = {
      session_id: state.sessionId,
      prompt,
      ...assetPayload,
      count,
      quality: requestQuality,
      work_intensity: requestIntensity,
      output_format: requestFormat,
      provider_preference: state.selectedProvider,
    };
    if (requestSize) {
      body.size = requestSize;
      body.size_mode = "aspect";
    }
    submittedJob = await request("/v1/image/jobs", {
      method: "POST",
      taskSubmission: "v1",
      body,
    });
    if (showProfessionalProgress) {
      setImageProgress("queued", "任务已提交，正在等待模型接手。");
    }
    options.onJobUpdate?.(submittedJob);
    const completedJob = await waitForV1ImageJob(submittedJob, {
      actionLabel: "生成",
      onJobUpdate: (job) => {
        if (showProfessionalProgress) updateV1ProfessionalProgressFromJob(job, { actionLabel: "生成" });
        options.onJobUpdate?.(job);
      },
    });
    state.currentJob = completedJob;
    setStatus(completedJob.status, completedJob.outputs.length, completedJob.trace_id);
    if (v1ImageJobDeferred(completedJob)) {
      const message = v1ImageJobDeferredMessage(completedJob, "生成");
      if (showProfessionalProgress) finishImageProgress("generating", message, "warning");
      showNotice(message, "warning");
      setStatus("后台处理中", completedJob.outputs.length, completedJob.trace_id);
      await refreshV1GenerationSideEffects();
      return completedJob;
    }
    if (!v1ImageJobReady(completedJob)) {
      if (showProfessionalProgress) finishImageProgress("failed", `生成失败：${jobErrorMessage(completedJob)}`, "error");
      renderGallery([]);
      showNotice(`生成失败：${jobErrorMessage(completedJob)}`, "error");
      await refreshEvents();
      return completedJob;
    }
    if (showProfessionalProgress) finishImageProgress("ready", `完成，共得到 ${completedJob.outputs.length} 张输出。`);
    renderGallery(completedJob.outputs);
    showNotice(`已生成 ${completedJob.outputs.length} 张图片：${imageProviderResultText(completedJob)}。`, "success");
    scrollV1GalleryIntoView();
    await refreshV1GenerationSideEffects();
    return completedJob;
  } catch (error) {
    const submitted = Boolean(submittedJob?.id || error?.pendingReceipt);
    if (showProfessionalProgress) {
      finishImageProgress(submitted ? "queued" : "failed", submitted ? friendlyError(error) : `生成失败：${friendlyError(error)}`, submitted ? "warning" : "error");
    }
    showNotice(submitted ? friendlyError(error) : `生成失败：${friendlyError(error)}`, submitted ? "warning" : "error");
    setStatus(submitted ? "后台处理中" : "失败", 0, submittedJob?.trace_id || "-");
    if (!submitted) {
      renderGallery([]);
    }
    return null;
  } finally {
    stopImageProgress();
    toggleBusy(false);
  }
}

async function reviseSelectedOutput() {
  if (globalThis.AlchemyReceipts?.original?.("v1")) {
    globalThis.AlchemyReceipts.renderOriginals();
    return;
  }
  if (!state.currentJob || !state.selectedOutputId) {
    showNotice("请先在结果区选择一张图片。", "warning");
    return;
  }
  const feedback = els.revisionInput.value.trim();
  if (!feedback) {
    showNotice("请填写修改意见。", "warning");
    els.revisionInput.focus();
    return;
  }
  const source = state.currentJob;
  const outputId = state.selectedOutputId;
  await ensureSession();
  if (els.generateBtn.disabled || source !== state.currentJob || outputId !== state.selectedOutputId) return;
  toggleBusy(true);
  showNotice("V1.0 基础版正在生成修改版本。", "info");
  const sourceJobId = state.currentJob.id;
  const revisionProvider = state.currentJob.forceProviderPreference || state.selectedProvider;
  startImageProgress({
    label: "修改中",
    count: 1,
    providerName: providerLabel(revisionProvider),
    traceId: state.currentJob.trace_id,
    stageKey: "submitting",
    detail: "正在提交继续修改任务。",
  });
  let submittedJob = null;
  try {
    submittedJob = await request(`/v1/image/jobs/${sourceJobId}/revise`, {
      method: "POST",
      taskSubmission: "v1",
      submissionParent: source.session_id || state.sessionId,
      body: {
        output_id: state.selectedOutputId,
        feedback,
        preserve: ["composition", "main_subject"],
        provider_preference: revisionProvider,
      },
    });
    setImageProgress("queued", "修改任务已提交，正在等待模型接手。");
    const completedJob = await waitForV1ImageJob(submittedJob, {
      actionLabel: "修改",
      onJobUpdate: (job) => updateV1ProfessionalProgressFromJob(job, { actionLabel: "修改" }),
    });
    state.currentJob = completedJob;
    setStatus(completedJob.status, completedJob.outputs.length, completedJob.trace_id);
    if (v1ImageJobDeferred(completedJob)) {
      const message = v1ImageJobDeferredMessage(completedJob, "修改");
      finishImageProgress("generating", message, "warning");
      showNotice(message, "warning");
      setStatus("后台处理中", completedJob.outputs.length, completedJob.trace_id);
      await refreshV1GenerationSideEffects();
      return;
    }
    if (!v1ImageJobReady(completedJob)) {
      finishImageProgress("failed", `修改失败：${jobErrorMessage(completedJob)}`, "error");
      showNotice(`修改失败：${jobErrorMessage(completedJob)}`, "error");
      await refreshEvents();
      return;
    }
    finishImageProgress("ready", `修改完成，共得到 ${completedJob.outputs.length} 张输出。`);
    renderGallery(completedJob.outputs);
    showNotice(`修改版本已生成：${imageProviderResultText(completedJob)}。`, "success");
    scrollV1GalleryIntoView();
    await refreshV1GenerationSideEffects();
  } catch (error) {
    const submitted = Boolean(submittedJob?.id || error?.pendingReceipt);
    finishImageProgress(submitted ? "queued" : "failed", submitted ? friendlyError(error) : `修改失败：${friendlyError(error)}`, submitted ? "warning" : "error");
    showNotice(submitted ? friendlyError(error) : `修改失败：${friendlyError(error)}`, submitted ? "warning" : "error");
  } finally {
    stopImageProgress();
    toggleBusy(false);
  }
}

async function ensureSession() {
  if (state.v1ModulePromise) await state.v1ModulePromise;
  if (!state.sessionId) {
    showNotice("正在准备会话，请稍候。", "info");
    await createSession();
  }
}

function renderGallery(outputs) {
  els.gallery.innerHTML = "";
  els.gallery.classList.remove("loading");
  els.gallery.classList.toggle("empty-gallery", outputs.length === 0);
  clearRevisionSelection({ keepNotice: true });

  outputs.forEach((output, index) => {
    const node = els.outputTemplate.content.cloneNode(true);
    const card = node.querySelector(".output-card");
    const preview = node.querySelector(".output-preview");
    const id = node.querySelector(".output-id");
    const provider = node.querySelector(".output-provider");
    const link = node.querySelector(".download-link");
    preview.dataset.label = `${output.format.toUpperCase()} · ${index + 1}`;
    preview.innerHTML = `<img class="output-image" alt="生成结果 ${index + 1}" loading="lazy" decoding="async" />`;
    id.textContent = output.id;
    provider.textContent = outputProviderResultText(output, state.currentJob);
    bindDownloadLink(link, v1ExplicitDownloadUrl(output), `${output.id}.${output.format === "jpeg" ? "jpg" : output.format}`);
    preview.addEventListener("click", () => {
      document.querySelectorAll(".output-card").forEach((item) => item.classList.remove("selected"));
      card.classList.add("selected");
      setRevisionSelection({
        outputId: output.id,
        job: state.currentJob,
        imageUrl: output.thumbnail_url || output.url,
        title: `生成结果 ${index + 1}`,
        meta: `${shortOutputId(output.id)} · ${outputProviderResultText(output, state.currentJob)} · ${output.format.toUpperCase()}`,
        prompt: promptTextFromJob(state.currentJob),
      });
      openImageLightbox({
        id: output.id,
        title: `生成结果 ${index + 1}`,
        url: output.url,
        downloadUrl: v1ExplicitDownloadUrl(output),
        thumbnailUrl: output.thumbnail_url || output.url,
        previewUrl: output.preview_url || output.thumbnail_url || output.url,
        format: output.format,
        meta: `${outputProviderResultText(output, state.currentJob)} · ${output.format.toUpperCase()} · ${output.width || "-"}x${output.height || "-"}`,
        promptText: promptTextFromJob(state.currentJob),
      });
    });
    els.gallery.appendChild(node);
    bindImageWithFallback(
      preview.querySelector("img"),
      uniqueNonEmpty([output.thumbnail_url, output.preview_url]),
      { emptyAlt: `生成结果 ${index + 1}` },
    );
  });
}

function renderSkeleton(count) {
  els.gallery.innerHTML = "";
  els.gallery.classList.add("loading");
  els.gallery.classList.remove("empty-gallery");
  const total = Math.max(1, Math.min(10, count || 1));
  for (let index = 0; index < total; index += 1) {
    const card = document.createElement("div");
    card.className = "skeleton-card";
    els.gallery.appendChild(card);
  }
}

async function refreshHistory({ silent = false, append = false, invalidate = false } = {}) {
  if (invalidate) invalidateHistoryDemand("v1");
  if (!historyDemandVisible("v1")) return;
  if (els.refreshHistoryBtn) els.refreshHistoryBtn.disabled = true;
  if (!silent) state.historyHeroDirty = true;
  try {
    await readHistoryDemand("v1", { reset: !append });
    if (!silent) await ensureHistoryHero("v1");
    if (!silent && historyDemandVisible("v1")) {
      showNotice(historyWindowLabel("v1", Math.min(state.historyRenderLimit, state.historyItems.length)), "success");
      showGlobalToast("历史图片已刷新。");
    }
    return historyDemandState("v1").loaded && !historyDemandState("v1").dirty;
  } catch (error) {
    if (historyDemandVisible("v1")) showNotice(`历史图片加载失败：${friendlyError(error)}`, "error");
    return false;
  } finally {
    if (els.refreshHistoryBtn) els.refreshHistoryBtn.disabled = false;
  }
}

function hasMoreV1History() {
  const demand = historyDemandState("v1");
  return !demand.exhausted && demand.offset < (state.historyTotal || 0);
}

async function loadMoreV1History() {
  if (!historyDemandVisible("v1") || state.historyLoadingMore) return;
  const visibleItems = state.historyItems.filter((item) => !state.historyFavoritesOnly || item.favorite);
  if (state.historyRenderLimit < visibleItems.length
    && (visibleItems.length >= state.historyRenderLimit + historyPageSize || !hasMoreV1History()
      || historyDemandState("v1").offset - historyDemandState("v1").start >= historyWindowSize)) {
    state.historyRenderLimit = Math.min(state.historyRenderLimit + historyPageSize, visibleItems.length);
    renderHistoryDemand("v1");
    return;
  }
  if (!hasMoreV1History()) return;
  try {
    await readHistoryDemand("v1");
  } catch (error) {
    if (historyDemandVisible("v1")) showNotice(`更多历史图片加载失败：${friendlyError(error)}`, "error");
  }
}

async function loadRemainingV1HistoryForFavorites() {
  // Favorites are a paged server query, never an eager whole-history scan.
  if (historyFavoritesDemanded("v1")) await ensureHistoryDemand("v1");
}

function renderHistory(items) {
  if (!historyDemandVisible("v1") || els.historyGallery?.closest("[hidden]")) return;
  clearHistoryMedia(els.historyGallery);
  if (historyDemandState("v1").mode !== (historyFavoritesDemanded("v1") ? "favorites" : "all")) items = [];
  const sortedItems = [...items].filter((item) => !state.historyFavoritesOnly || item.favorite).sort(compareHistoryItems);
  const renderLimit = Math.min(historyWindowSize, state.historyRenderLimit, sortedItems.length);
  const renderedItems = sortedItems.slice(0, renderLimit);
  els.historyCount.textContent = historyWindowLabel("v1", renderLimit);
  els.historyGallery.classList.toggle("empty-history", sortedItems.length === 0);
  renderedItems.forEach((item, index) => {
    const card = document.createElement("article");
    card.className = `output-card history-card ${item.source === "repository" ? "" : "readonly"} ${item.favorite ? "is-favorite" : ""}`.trim();

    const preview = document.createElement("button");
    preview.className = "output-preview";
    preview.type = "button";
    preview.dataset.label = `${item.format.toUpperCase()} · ${item.source === "repository" ? "可编辑" : "历史"}`;

    const image = document.createElement("img");
    image.className = "output-image";
    image.alt = `历史图片 ${index + 1}`;
    image.loading = "lazy";
    image.decoding = "async";
    preview.appendChild(image);
    bindImageWithFallback(image, [item.thumbnail_url, item.preview_url], { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v1", els.historyGallery, false) });

    const meta = document.createElement("div");
    meta.className = "history-meta";

    const prompt = document.createElement("p");
    prompt.className = "history-prompt";
    globalThis.AlchemyLocale?.preserve(prompt, Boolean(item.original_prompt || item.prompt));
    prompt.textContent = item.original_prompt || item.prompt || "本地历史图片";

    const details = document.createElement("div");
    details.className = "history-detail";
    const model = item.model || item.source;
    details.textContent = historyMetaText(item, model);

    const footer = document.createElement("div");
    footer.className = "output-meta";
    const diagnostics = document.createElement("details");
    diagnostics.className = "output-diagnostics";
    const diagnosticsSummary = document.createElement("summary");
    diagnosticsSummary.textContent = "图片 ID";
    const id = document.createElement("span");
    id.className = "output-id";
    id.textContent = item.id;
    diagnostics.append(diagnosticsSummary, id);
    const link = document.createElement("a");
    link.className = "download-link";
    bindDownloadLink(link, v1ExplicitDownloadUrl(item), `${item.id}.${item.format === "jpeg" ? "jpg" : item.format}`);
    link.textContent = "下载原图";
    let deleteButton = null;
    if (historyItemCanDelete(item)) {
      deleteButton = document.createElement("button");
      deleteButton.className = "delete-link";
      deleteButton.type = "button";
      deleteButton.textContent = "删除";
      deleteButton.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteHistoryItem(item, card);
      });
    }
    const favoriteButton = createFavoriteButton({
      favorite: item.favorite,
      label: item.favorite ? "取消星标" : "星标收藏",
      onToggle: (next) => toggleV1Favorite(item, next),
    });

    preview.addEventListener("click", () => selectHistoryItem(item, card));
    const actions = document.createElement("div");
    actions.className = "history-card-actions";
    actions.append(link);
    if (deleteButton) actions.append(deleteButton);
    footer.append(actions);
    meta.append(prompt, details, diagnostics);
    card.append(preview, favoriteButton, meta, footer);
    els.historyGallery.appendChild(card);
  });
  renderHistoryWindowNavigation("v1", els.historyGallery, sortedItems.length, renderLimit);
}

function createFavoriteButton({ favorite = false, label = "星标收藏", onToggle }) {
  const button = document.createElement("button");
  button.className = `favorite-star-button ${favorite ? "active" : ""}`.trim();
  button.type = "button";
  button.setAttribute("aria-pressed", String(Boolean(favorite)));
  button.setAttribute("aria-label", label);
  button.title = label;
  button.textContent = "★";
  button.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (button.disabled) return;
    button.disabled = true;
    const next = !button.classList.contains("active");
    try {
      await onToggle(next);
    } catch (error) {
      showGlobalToast(`星标更新失败：${friendlyError(error)}`, "error");
    } finally {
      button.disabled = false;
    }
  });
  return button;
}

async function toggleV1Favorite(item, favorite) {
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  await request(`/v1/image/history/${encodeURIComponent(item.id)}/favorite`, {
    method: "PUT",
    body: { favorite },
  });
  if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) return;
  applyV1FavoriteState(item.id, favorite);
  renderHistory(state.historyItems);
  if (els.favoritePickerModal && !els.favoritePickerModal.hidden) renderFavoritePicker();
  if (activePanelName() === "image") renderHeroHistory(state.historyItems, { source: "v1" });
  state.historyHeroItems = (state.historyHeroItems || []).map((entry) => entry.id === item.id ? { ...entry, favorite } : entry);
  invalidateHistoryDemand("v1", { refreshHero: false });
  await ensureHistoryDemand("v1");
  showGlobalToast(favorite ? "已加入星标。" : "已取消星标。");
}

function applyV1FavoriteState(outputId, favorite) {
  state.historyItems = state.historyItems.map((entry) => (entry.id === outputId ? { ...entry, favorite } : entry));
}

function editableFavoriteHistoryItems() {
  return state.historyItems
    .filter((item) => item.favorite)
    .sort(compareHistoryItems);
}

function openFavoritePicker() {
  if (!els.favoritePickerModal) return;
  els.favoritePickerModal.hidden = false;
  renderFavoritePicker();
  document.body.classList.add("modal-open");
  els.closeFavoritePickerBtn?.focus();
  loadRemainingV1HistoryForFavorites();
}

function closeFavoritePicker() {
  if (!els.favoritePickerModal) return;
  els.favoritePickerModal.hidden = true;
  document.body.classList.remove("modal-open");
  clearHistoryMedia(els.favoritePickerGrid);
  changeHistoryBrowseMode("v1");
}

function renderFavoritePicker() {
  if (!historyDemandVisible("v1") || !historyPickerVisible("v1")) return;
  if (!els.favoritePickerGrid) return;
  const visibleItems = historyDemandState("v1").mode === "favorites" ? editableFavoriteHistoryItems() : [];
  const items = visibleItems.slice(0, Math.min(historyWindowSize, state.historyRenderLimit));
  clearHistoryMedia(els.favoritePickerGrid);
  els.favoritePickerGrid.classList.toggle("empty-v2-list", items.length === 0);
  els.favoritePickerGrid.classList.toggle("has-empty-message", items.length === 0);
  if (els.favoritePickerCount) els.favoritePickerCount.textContent = historyWindowLabel("v1", items.length);
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "empty-v2-message";
    const demand = historyDemandState("v1");
    empty.textContent = !demand.loaded || demand.mode !== "favorites" || demand.dirty
      ? "星标历史尚未加载，请稍候或重试。"
      : demand.offset > 0 && (state.historyTotal > 0)
        ? "本组没有可显示的星标图片，可使用下方按钮继续浏览。"
        : "还没有星标图片。先在历史图片上点亮星标，再回来选择。";
    els.favoritePickerGrid.appendChild(empty);
    renderHistoryWindowNavigation("v1", els.favoritePickerGrid, visibleItems.length, items.length);
    return;
  }
  items.forEach((item, index) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "favorite-picker-card";
    card.addEventListener("click", () => chooseFavoriteForRevision(item));
    const preview = document.createElement("span");
    preview.className = "favorite-picker-preview";
    const image = document.createElement("img");
    image.alt = `星标图片 ${index + 1}`;
    image.loading = "lazy";
    image.decoding = "async";
    preview.appendChild(image);
    bindImageWithFallback(image, [item.thumbnail_url, item.preview_url], { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v1", els.favoritePickerGrid, true) });
    const meta = document.createElement("div");
    meta.className = "favorite-picker-meta";
    const title = document.createElement("strong");
    globalThis.AlchemyLocale?.preserve(title, true);
    title.textContent = item.original_prompt || item.prompt || item.id;
    const detail = document.createElement("span");
    detail.textContent = favoriteRevisionDetail(item);
    const action = document.createElement("em");
    action.className = "favorite-picker-action";
    action.textContent = "选择此图继续修改";
    meta.append(title, detail, action);
    card.append(preview, meta);
    els.favoritePickerGrid.appendChild(card);
  });
  renderHistoryWindowNavigation("v1", els.favoritePickerGrid, visibleItems.length, items.length);
}

function chooseFavoriteForRevision(item) {
  const job = {
    id: item.job_id,
    trace_id: item.trace_id || "",
    forceProviderPreference: "openai_gpt_image",
    revisionSource: item.source || "history",
  };
  setRevisionSelection({
    outputId: item.id,
    job,
    imageUrl: item.thumbnail_url || item.url,
    title: "星标图片",
    meta: `${shortOutputId(item.id)} · ${favoriteRevisionDetail(item)}`,
    prompt: promptTextFromHistoryItem(item),
  });
  closeFavoritePicker();
  showNotice("已选中星标图片，将以原图作为参考继续修改。", "success");
  els.revisionSelectedCard?.scrollIntoView({ behavior: "smooth", block: "center" });
  els.revisionInput?.focus();
}

function favoriteRevisionDetail(item) {
  const source = item.source === "repository" ? "当前任务" : "历史恢复";
  const provider = providerLabel(item.requested_provider || item.provider || "openai_gpt_image");
  return `${source} · 使用 GPT Image 2 参考原图继续修改 · ${provider}`;
}

function shortOutputId(value) {
  const text = String(value || "").trim();
  if (!text) return "星标图";
  return text.length > 14 ? `${text.slice(0, 14)}...` : text;
}

function setRevisionSelection({ outputId, job, imageUrl, title, meta, prompt }) {
  state.currentJob = job || null;
  state.selectedOutputId = outputId || null;
  state.selectedRevisionSource = {
    outputId,
    imageUrl,
    title,
    meta,
    prompt,
  };
  if (els.selectedOutputLabel) els.selectedOutputLabel.textContent = outputId ? "已选" : "未选";
  renderRevisionSelection();
  updateRevisionState();
}

function clearRevisionSelection(options = {}) {
  state.currentJob = null;
  state.selectedOutputId = null;
  state.selectedRevisionSource = null;
  if (els.selectedOutputLabel) els.selectedOutputLabel.textContent = options.label || "未选";
  renderRevisionSelection();
  updateRevisionState();
  if (!options.keepNotice) showNotice("已清除继续修改参考图。", "info");
}

function renderRevisionSelection() {
  const selected = state.selectedRevisionSource;
  if (els.revisionSelectedCard) els.revisionSelectedCard.classList.toggle("is-empty", !selected);
  const preview = els.revisionSelectedCard?.querySelector(".revision-selected-preview");
  if (preview) {
    preview.innerHTML = "";
    if (selected?.imageUrl) {
      const image = document.createElement("img");
      image.alt = selected.title || "继续修改参考图";
      image.loading = "lazy";
      image.decoding = "async";
      preview.appendChild(image);
      bindImageWithFallback(image, [selected.imageUrl], { emptyAlt: image.alt });
    } else {
      const empty = document.createElement("span");
      empty.textContent = "未选";
      preview.appendChild(empty);
    }
  }
  if (els.revisionSelectedTitle) {
    els.revisionSelectedTitle.textContent = selected?.title || "未选择图片";
    els.revisionSelectedTitle.title = selected?.prompt || selected?.title || "";
  }
  if (els.revisionSelectedMeta) {
    els.revisionSelectedMeta.textContent = selected?.meta || "从生成结果、历史图片或星标图片中选择一张继续修改。";
    els.revisionSelectedMeta.title = selected?.meta || "";
  }
  if (els.clearRevisionSelectionBtn) els.clearRevisionSelectionBtn.hidden = !selected;
}

function renderHeroHistory(items, { source = "v1" } = {}) {
  if ((source === "v1" || source === "v2") && !historyDemandVisible(source)) return;
  if (!els.heroHistoryCarousel) return;
  clearHeroCarouselTimer();
  if (source === "v1" || source === "v2") {
    const model = source === "v2" ? v2State : state;
    items = model.historyHeroItems || [];
    clearHistoryMedia(els.heroHistoryCarousel);
  }
  const heroItems = [...items]
    .filter((item) => (source === "v3" ? item?.latestItem : source === "v2" ? isRenderableV2HistoryImage(item) : item.url || item.thumbnail_url))
    .sort(compareHistoryItems)
    .slice(0, heroHistoryPageSize)
    .map((item, index) => normalizeHeroHistoryItem(item, source, index));
  state.heroHistorySource = source;
  state.heroHistoryItems = heroItems;
  els.heroHistoryCarousel.innerHTML = "";
  els.heroHistoryCarousel.classList.toggle("empty-hero-history", heroItems.length === 0);
  if (heroItems.length === 0) {
    const emptySlide = document.createElement("article");
    emptySlide.className = "case-slide active";
    els.heroHistoryCarousel.appendChild(emptySlide);
    restartHeroCarousels();
    return;
  }
  heroItems.forEach((item, index) => {
    const slide = document.createElement("article");
    slide.className = `case-slide ${index === 0 ? "active" : ""}`;

    const image = document.createElement("img");
    image.alt = item.title || `历史生成作品 ${index + 1}`;
    image.loading = index === 0 ? "eager" : "lazy";
    image.decoding = "async";
    bindImageWithFallback(image, item.imageCandidates || [item.thumbnailUrl, item.previewUrl].filter((url) => url !== item.url), { emptyAlt: image.alt, shouldContinue: source === "v1" || source === "v2" ? historyMediaDemand(source, els.heroHistoryCarousel) : undefined });

    slide.append(image);
    els.heroHistoryCarousel.appendChild(slide);
  });
  restartHeroCarousels();
}

function openActiveHeroHistorySlide() {
  if (!state.heroHistoryItems.length || !els.heroHistoryCarousel) return;
  const slides = Array.from(els.heroHistoryCarousel.querySelectorAll(".case-slide"));
  const activeIndex = Math.max(0, slides.findIndex((slide) => slide.classList.contains("active")));
  const item = state.heroHistoryItems[activeIndex];
  if (!item) return;
  if (item.source === "v3" && item.projectId) {
    openV3ProjectHistoryModal(item.projectId);
    return;
  }
  openImageLightbox({
    id: item.id,
    title: item.title ? item.title.slice(0, 34) : "历史图片",
    historyTitle: item.title,
    url: item.url,
    downloadUrl: normalizeOriginalDownloadUrl(item.downloadUrl || item.url),
    thumbnailUrl: item.thumbnailUrl || item.url,
    previewUrl: item.previewUrl || item.thumbnailUrl || item.url,
    v2Preview: item.source === "v2",
    format: item.format,
    meta: item.meta,
    promptText: item.promptText,
  });
}

function normalizeHeroHistoryItem(item, source, index) {
  if (source === "v2") {
    const title = v2HistoryCardPrompt(item) || `2.0 历史图片 ${index + 1}`;
    return {
      id: item.output_id || item.id || `v2-history-${index}`,
      title,
      url: v2HistoryImageUrl(item, { thumbnail: false }),
      downloadUrl: v2ExplicitDownloadUrl(item),
      thumbnailUrl: v2HistoryImageUrl(item),
      previewUrl: v2HistoryPreviewCandidates(item)[0] || v2HistoryImageUrl(item),
      imageCandidates: v2HistoryImageCandidates(item),
      format: v2HistoryFormat(item),
      meta: `${v2HistoryProviderResultText(item)} · ${formatDate(item.created_at || item.updated_at)}`,
      promptText: v2PromptTextFromHistory(item),
      source: "v2",
    };
  }
  if (source === "lab") {
    return {
      id: item.id || `lab-history-${index}`,
      title: item.title || `Alchemy Lab 历史图片 ${index + 1}`,
      url: item.url,
      downloadUrl: item.url,
      thumbnailUrl: item.thumbnail_url || item.url,
      previewUrl: item.preview_url || item.thumbnail_url || item.url,
      format: item.format || "png",
      meta: labHistoryMetaText(item),
      promptText: item.final_prompt || item.prompt || "",
      source: "lab",
    };
  }
  if (source === "v3") {
    const latest = item.latestItem || item;
    const previewUrl = v3OutputPreviewImageUrl(latest);
    const fullUrl = v3OutputFullImageUrl(latest);
    const thumbUrl = v3OutputStrictThumbImageUrl(latest);
    return {
      id: item.projectId || latest?.project_id || `v3-history-${index}`,
      title: v3ReadableText(item.title || latest?.project_title, `V3 项目图片 ${index + 1}`),
      url: fullUrl || previewUrl || thumbUrl,
      downloadUrl: fullUrl || previewUrl || thumbUrl,
      thumbnailUrl: thumbUrl,
      previewUrl: previewUrl || thumbUrl || fullUrl,
      imageCandidates: [thumbUrl].filter(Boolean),
      format: latest?.metadata?.format || "png",
      meta: `${v3TemplatePlainLabel(item.templateId || latest?.template_id || "general_template")} - ${item.count || 1} 张`,
      promptText: latest?.metadata?.final_prompt || latest?.metadata?.optimized_prompt || "",
      source: "v3",
      projectId: item.projectId || latest?.project_id || "",
    };
  }
  return {
    id: item.id,
    title: item.original_prompt || item.prompt || `历史图片 ${index + 1}`,
    url: item.url,
    downloadUrl: v1ExplicitDownloadUrl(item),
    thumbnailUrl: item.thumbnail_url || item.url,
    previewUrl: item.preview_url || item.thumbnail_url || item.url,
    format: item.format,
    meta: historyMetaText(item),
    promptText: promptTextFromHistoryItem(item),
    source: "v1",
  };
}

function activePanelName() {
  return document.querySelector("[data-panel].active")?.dataset.panel || "image";
}

function restartHeroCarousels() {
  clearHeroCarouselTimer();
  heroCarouselIndex = 0;
  const carousels = [els.heroHistoryCarousel, els.caseReferenceCarousel].filter(Boolean);
  carousels.forEach((carousel) => {
    carousel.classList.add("synced-carousel");
    activateCarouselSlide(carousel, 0);
  });
  const maxSlideCount = Math.max(0, ...carousels.map((carousel) => carousel.querySelectorAll(".case-slide").length));
  if (maxSlideCount <= 1) return;
  heroCarouselTimer = window.setInterval(() => {
    heroCarouselIndex += 1;
    carousels.forEach((carousel) => {
      const slideCount = carousel.querySelectorAll(".case-slide").length;
      if (slideCount > 1) {
        activateCarouselSlide(carousel, heroCarouselIndex % slideCount);
      }
    });
  }, heroCarouselIntervalMs);
}

function activateCarouselSlide(carousel, activeIndex) {
  const slides = Array.from(carousel.querySelectorAll(".case-slide"));
  slides.forEach((slide, index) => {
    slide.classList.toggle("active", index === activeIndex);
  });
}

function clearHeroCarouselTimer() {
  if (!heroCarouselTimer) return;
  window.clearInterval(heroCarouselTimer);
  heroCarouselTimer = null;
}

function compareHistoryItems(a, b) {
  const timeA = historyTime(a);
  const timeB = historyTime(b);
  if (timeA !== timeB) return timeB - timeA;
  return String(b.id || "").localeCompare(String(a.id || ""));
}

function historyTime(item) {
  const value = item.created_at || item.updated_at || item.latestAt || item.latestItem?.created_at || item.latestItem?.updated_at;
  if (!value) return 0;
  const time = new Date(value).getTime();
  return Number.isNaN(time) ? 0 : time;
}

async function deleteHistoryItem(item, card) {
  if (!historyItemCanDelete(item)) {
    showNotice("这条历史记录不可删除。", "warning");
    return;
  }
  const confirmationText = "删除后这张图片将从历史记录中移除，并删除本地文件。确认删除？";
  const confirmed = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!confirmed) return;
  const deleteButton = card.querySelector(".delete-link");
  if (deleteButton) {
    deleteButton.disabled = true;
    deleteButton.textContent = "删除中";
  }
  const authEpoch = state.historyAuthEpoch || 0;
  const token = getVeyraToken();
  try {
    await request(`/v1/image/history/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    if (authEpoch !== (state.historyAuthEpoch || 0) || token !== getVeyraToken()) return;
    state.historyHeroItems = (state.historyHeroItems || []).filter((entry) => entry.id !== item.id);
    clearHistoryMedia(card);
    card.remove();
    const remaining = els.historyGallery.querySelectorAll(".history-card").length;
    els.historyCount.textContent = String(remaining);
    els.historyGallery.classList.toggle("empty-history", remaining === 0);
    if (state.selectedOutputId === item.id) {
      clearRevisionSelection({ keepNotice: true });
    }
    if (!els.imageLightbox.hidden && els.lightboxDownload.href.includes(encodeURIComponent(item.id))) {
      closeImageLightbox();
    }
    await refreshHistory({ silent: true, invalidate: true });
    await ensureHistoryHero("v1");
    await refreshVeyraAccountPanelAfterHistoryChange();
    showNotice("历史图片已删除。", "success");
    showGlobalToast("历史图片已删除。");
  } catch (error) {
    if (deleteButton) {
      deleteButton.disabled = false;
      deleteButton.textContent = "删除";
    }
    showNotice(`删除失败：${friendlyError(error)}`, "error");
  }
}

function selectHistoryItem(item, card) {
  document.querySelectorAll(".output-card, .history-card").forEach((node) => node.classList.remove("selected"));
  card.classList.add("selected");
  const actions = historyItemCanDelete(item)
    ? [
        {
          label: "删除",
          tone: "danger",
          run: () => deleteHistoryItem(item, card),
        },
      ]
    : [];
  openImageLightbox({
    id: item.id,
    title: (item.original_prompt || item.prompt) ? (item.original_prompt || item.prompt).slice(0, 34) : "历史图片",
    historyTitle: item.original_prompt || item.prompt,
    url: item.url,
    downloadUrl: v1ExplicitDownloadUrl(item),
    thumbnailUrl: item.thumbnail_url || item.url,
    previewUrl: item.preview_url || item.thumbnail_url || item.url,
    format: item.format,
    meta: historyMetaText(item),
    promptText: promptTextFromHistoryItem(item),
    actions,
  });
  if (item.source !== "repository") {
    clearRevisionSelection({ label: "只读", keepNotice: true });
    updateRevisionState();
    showNotice("这张历史图来自本地历史清单，可查看和下载；当前会话缺少任务上下文，不能直接继续修改。", "warning");
    return;
  }
  setRevisionSelection({
    outputId: item.id,
    job: { id: item.job_id },
    imageUrl: item.thumbnail_url || item.url,
    title: "历史图片",
    meta: `${shortOutputId(item.id)} · ${historyMetaText(item)}`,
    prompt: promptTextFromHistoryItem(item),
  });
  showNotice("历史图片已选中，可以在“继续修改”里生成新版本。", "success");
}

function openImageLightbox({ id, title, historyTitle, url, downloadUrl, thumbnailUrl, previewUrl, v2Preview = false, v2Review, format, meta, promptText, catalogPreview = false, actions = [] }) {
  const promptTitle = Boolean(title && !catalogPreview && promptText?.includes(title));
  globalThis.AlchemyLocale?.preserve(els.lightboxTitle, Boolean(historyTitle) || promptTitle);
  globalThis.AlchemyLocale?.preserve(els.lightboxImage, promptTitle);
  els.lightboxTitle.textContent = historyTitle || title || "图片预览";
  els.lightboxImage.alt = title || "放大预览图";
  els.lightboxImage.dataset.fullUrl = url || "";
  const originalDownloadUrl = normalizeOriginalDownloadUrl(downloadUrl || url);
  const v3Output = originalDownloadUrl.match(/^([^?#]*\/api\/v3\/creative-agent\/outputs\/[^/?#]+\/)download([?#].*)?$/);
  const [, v3OutputBase, v3OutputSuffix = ""] = v3Output || [];
  const v3PreviewUrl = v3Output ? new URL(v3OutputBase + "preview" + v3OutputSuffix, window.location.href) : null;
  v3PreviewUrl?.searchParams.set("format", "webp");
  const displayUrl = v2Preview && previewUrl && previewUrl !== thumbnailUrl ? previewUrl : url;
  bindProgressiveLightboxImage(els.lightboxImage, {
    displayUrl: v3PreviewUrl?.href || displayUrl || previewUrl || thumbnailUrl,
    thumbnailUrl: v3Output ? v3OutputBase + "thumbnail" + v3OutputSuffix : thumbnailUrl,
    emptyAlt: els.lightboxImage.alt,
    recoverPreview: v2Preview,
    recoverV3Preview: Boolean(v3Output),
    originalUrl: v2Preview ? url : "",
  });
  const defaultShareTitle = "Alchemy 生成图片";
  els.lightboxImage.dataset.shareTitle = promptTitle ? title : (globalThis.AlchemyLocale?.translate(title || defaultShareTitle) ?? (title || defaultShareTitle));
  els.lightboxImage.dataset.shareImage = v2Preview ? originalDownloadUrl : url || "";
  els.lightboxImage.dataset.shareThumb = thumbnailUrl || shareThumbFromImageUrl(url);
  els.lightboxImage.dataset.shareDesc = shareDescriptionFromPrompt(promptText);
  els.lightboxMeta.textContent = meta || id || "-";
  const reviewReason = v2Preview ? v2ReviewExplanation(v2Review) : "";
  els.lightboxV2Review.hidden = !v2Preview;
  els.lightboxV2ReviewStatus.textContent = v2Preview ? v2ReviewText(v2Review) : "";
  els.lightboxV2ReviewDetails.open = false;
  els.lightboxV2ReviewDetails.hidden = !reviewReason;
  els.lightboxV2ReviewReason.textContent = reviewReason;
  const fullPrompt = promptText || "";
  globalThis.AlchemyLocale?.preserve(els.lightboxPromptText, Boolean(fullPrompt) && !catalogPreview);
  els.lightboxPromptText.textContent = fullPrompt || "这张图片没有记录到提示词。";
  if (catalogPreview && fullPrompt) globalThis.AlchemyLocale?.markCaseSummary(els.lightboxPromptText, id);
  els.lightboxPromptText.scrollTop = 0;
  els.lightboxPromptBtn.disabled = !fullPrompt;
  els.copyPromptBtn.disabled = !fullPrompt;
  setPromptCopyState("复制");
  els.lightboxPromptBtn.classList.toggle("available", Boolean(fullPrompt));
  closeLightboxPrompt();
  resetLightboxZoom();
  bindDownloadLink(els.lightboxDownload, originalDownloadUrl, `${id || "image"}.${format === "jpeg" ? "jpg" : format || "png"}`);
  renderLightboxActions([{ label: "分享", tone: "primary", run: shareCurrentLightboxImage }, ...actions]);
  els.imageLightbox.hidden = false;
  if (typeof els.imageLightbox.showModal === "function" && !els.imageLightbox.open) {
    try {
      els.imageLightbox.showModal();
    } catch (_) {
      // If a browser refuses stacked modal dialogs, keep the existing fixed
      // overlay fallback visible inside the current page.
    }
  }
  document.body.classList.add("modal-open");
  els.lightboxTitle.scrollTop = 0;
  els.lightboxInfo.scrollTop = 0;
  els.closeImageLightboxBtn.focus();
}

function closeImageLightbox() {
  if (typeof els.imageLightbox.close === "function" && els.imageLightbox.open) {
    els.imageLightbox.close();
  }
  els.imageLightbox.hidden = true;
  els.imageLightbox.querySelector(".share-poster-sheet")?.remove();
  lightboxPreviewController?.abort();
  lightboxPreviewController = null;
  authenticatedImageLoadControllers.get(els.lightboxImage)?.abort();
  authenticatedImageLoadControllers.delete(els.lightboxImage);
  els.lightboxImage.dataset.mediaLoadToken = "";
  els.lightboxImage.classList.remove("is-loading-full");
  releaseImageObjectUrl(els.lightboxImage);
  els.lightboxImage.removeAttribute("src");
  els.lightboxImage.removeAttribute("data-full-url");
  els.lightboxImage.removeAttribute("data-lightbox-load-token");
  els.lightboxImage.removeAttribute("data-share-title");
  els.lightboxImage.removeAttribute("data-share-image");
  els.lightboxImage.removeAttribute("data-share-thumb");
  els.lightboxImage.removeAttribute("data-share-desc");
  resetLightboxZoom();
  closeLightboxPrompt();
  renderLightboxActions([]);
  releaseV3ScrollLockIfNoModal();
}

function renderLightboxActions(actions = []) {
  activeLightboxActions = Array.isArray(actions) ? actions.filter((action) => action && action.label && typeof action.run === "function") : [];
  if (!els.lightboxActionBar) return;
  els.lightboxActionBar.innerHTML = "";
  els.lightboxActionBar.hidden = activeLightboxActions.length === 0;
  activeLightboxActions.forEach((action, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `button ${action.tone === "danger" ? "ghost lightbox-danger-action" : action.tone === "primary" ? "primary" : "secondary"}`;
    button.textContent = action.label;
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await activeLightboxActions[index]?.run();
      } finally {
        if (button.isConnected) button.disabled = false;
      }
    });
    els.lightboxActionBar.appendChild(button);
  });
}

async function shareCurrentLightboxImage() {
  const originalImageUrl = els.lightboxImage.dataset.shareImage || els.lightboxImage.dataset.fullUrl || els.lightboxImage.src;
  const title = els.lightboxImage.dataset.shareTitle || els.lightboxTitle.textContent || "Alchemy 生成图片";
  const desc = els.lightboxImage.dataset.shareDesc || "来自 Alchemy Media Agent 的 AI 影像作品。";
  const cardShareUrl = buildShareImageUrl({
    imageUrl: originalImageUrl,
    thumbUrl: els.lightboxImage.dataset.shareThumb || els.lightboxImage.dataset.shareImage,
    title,
    desc,
  });
  const posterUrl = buildSharePosterUrl({
    imageUrl: originalImageUrl,
    thumbUrl: els.lightboxImage.dataset.shareThumb || els.lightboxImage.dataset.shareImage,
    desc: "扫码查看原图",
    shareUrl: cardShareUrl,
  });
  showSharePosterPanel({
    posterUrl,
    shareUrl: cardShareUrl,
    title: "Alchemy Media Agent",
    desc: "下载分享图发送到微信，扫码打开。",
  });
}

function buildSharePosterUrl({ imageUrl, thumbUrl, desc, shareUrl }) {
  const params = new URLSearchParams();
  params.set("image", absoluteUrl(imageUrl));
  params.set("thumb", absoluteUrl(thumbUrl || imageUrl));
  params.set("title", "Alchemy Media Agent");
  params.set("desc", compactShareText(desc, "扫码查看原图", 18));
  params.set("url", shareUrl);
  return `${window.location.origin}/share/poster?${params.toString()}`;
}

function showSharePosterPanel({ posterUrl, shareUrl, title, desc }) {
  els.imageLightbox.querySelector(".share-poster-sheet")?.remove();
  const sheet = document.createElement("section");
  sheet.className = "share-poster-sheet";
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.innerHTML = `
    <button class="share-poster-backdrop" type="button" aria-label="关闭分享海报"></button>
    <article class="share-poster-card">
      <div class="share-poster-copy">
        <span>分享海报</span>
        <strong></strong>
        <p></p>
        <small class="share-poster-note"></small>
      </div>
      <div class="share-poster-preview">
        <img alt="分享海报预览" />
      </div>
      <div class="share-poster-actions">
        <a class="button primary share-poster-download" download="alchemy-share-poster.png">下载分享图</a>
        <button class="button secondary share-poster-copy-link" type="button">分享链接</button>
        <button class="button ghost share-poster-close" type="button">关闭</button>
      </div>
    </article>
  `;
  sheet.querySelector("strong").textContent = title || "Alchemy Media Agent";
  sheet.querySelector("p").textContent = desc || "下载图片发到微信，好友扫码即可打开。";
  sheet.querySelector(".share-poster-note").textContent = isWeChatBrowser() ? "微信内请用右上角分享" : "二维码进入分享页";
  const image = sheet.querySelector("img");
  image.src = posterUrl;
  const download = sheet.querySelector(".share-poster-download");
  download.href = posterUrl;
  sheet.querySelector(".share-poster-backdrop").addEventListener("click", () => sheet.remove());
  sheet.querySelector(".share-poster-close").addEventListener("click", () => sheet.remove());
  sheet.querySelector(".share-poster-copy-link").addEventListener("click", async () => {
    await shareOrCopyLink(shareUrl, "Alchemy Media Agent");
  });
  els.imageLightbox.appendChild(sheet);
  if (!isWeChatBrowser()) {
    showGlobalToast("分享图已生成，可下载后发微信。");
  }
}

function shareThumbFromImageUrl(url = "") {
  if (!url) return "/static/showcase/city-poster.jpg";
  if (url.includes("/download")) return url.replace(/\/download(?:\?.*)?$/, "/thumbnail");
  return url;
}

function buildShareImageUrl({ imageUrl, thumbUrl, title, desc }) {
  const params = new URLSearchParams();
  params.set("image", absoluteUrl(imageUrl));
  params.set("thumb", absoluteUrl(thumbUrl || imageUrl));
  params.set("title", compactShareText(title, "Alchemy 生成图片", 48));
  params.set("desc", compactShareText(desc, "来自 Alchemy Media Agent 的 AI 影像作品。", 88));
  if (globalThis.document?.documentElement?.lang === "en") params.set("lang", "en");
  return `${window.location.origin}/share/image?${params.toString()}`;
}

function shareDescriptionFromPrompt(promptText = "") {
  const defaultDescription = "来自 Alchemy Media Agent 的 AI 影像作品。";
  const fallback = globalThis.AlchemyLocale?.translate(defaultDescription) ?? defaultDescription;
  const text = compactShareText(promptText, fallback, 88);
  return text.replace(/^(原始提示词|Agent 最终提示词|Claude 思考后的最终提示词)\s*/i, "") || fallback;
}

function absoluteUrl(url = "") {
  if (!url) return `${window.location.origin}/static/showcase/city-poster.jpg`;
  try {
    return new URL(url, window.location.origin).href;
  } catch {
    return `${window.location.origin}/static/showcase/city-poster.jpg`;
  }
}

function compactShareText(value, fallback, limit) {
  const compact = String(value || "").replace(/\s+/g, " ").trim();
  return (compact || fallback).slice(0, limit);
}

function isWeChatBrowser() {
  return /MicroMessenger/i.test(navigator.userAgent || "");
}

async function copyShareUrl(url) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(url);
    return;
  }
  copyTextFallback(url);
}

async function shareOrCopyLink(url, title = "Alchemy Media Agent") {
  if (isWeChatBrowser()) {
    try {
      await copyShareUrl(url);
      showGlobalToast("链接已复制。");
    } catch (error) {
      showGlobalToast("复制失败，请手动复制。", "error");
    }
    showWeChatShareGuide();
    return;
  }
  if (navigator.share && !isWeChatBrowser()) {
    try {
      await navigator.share({ title, url });
      showGlobalToast("分享面板已打开。");
      return;
    } catch (error) {
      if (error?.name === "AbortError") return;
    }
  }
  try {
    await copyShareUrl(url);
    showGlobalToast("分享链接已复制。");
  } catch (error) {
    showGlobalToast("复制失败，请手动复制。", "error");
  }
}

function showWeChatShareGuide(shareUrl) {
  const guide = document.createElement("button");
  guide.type = "button";
  guide.className = "wechat-share-guide";
  guide.innerHTML = `
    <span>微信分享</span>
    <strong>请用右上角分享</strong>
    <small>按钮会复制链接。</small>
  `;
  guide.addEventListener("click", () => guide.remove());
  document.body.appendChild(guide);
  window.setTimeout(() => {
    if (guide.isConnected) guide.remove();
  }, 5200);
}

function toggleLightboxZoom(event) {
  event?.stopPropagation?.();
  if (!els.lightboxStage || !els.lightboxImage.src) return;
  const zoomed = els.lightboxStage.classList.toggle("zoomed");
  els.lightboxImage.classList.toggle("zoomed", zoomed);
}

function resetLightboxZoom() {
  els.lightboxStage?.classList.remove("zoomed");
  els.lightboxImage?.classList.remove("zoomed");
  if (els.lightboxStage) {
    els.lightboxStage.scrollTop = 0;
    els.lightboxStage.scrollLeft = 0;
  }
}

function bindDownloadLink(link, url, filename) {
  if (!link) return;
  const downloadUrl = normalizeOriginalDownloadUrl(url);
  link.href = downloadUrl || "#";
  link.download = filename || "image.png";
  link.dataset.downloadUrl = downloadUrl || "";
  link.dataset.downloadFilename = filename || "image.png";
  if (link.dataset.downloadBound !== "true") {
    link.addEventListener("click", handleDownloadLinkClick);
    link.dataset.downloadBound = "true";
  }
}

async function handleDownloadLinkClick(event) {
  event.preventDefault();
  event.stopPropagation();
  const link = event.currentTarget;
  const url = normalizeOriginalDownloadUrl(link?.dataset?.downloadUrl || link?.href);
  const filename = link?.dataset?.downloadFilename || link?.download || "image.png";
  if (!url || url === "#") return;
  await downloadImageFile(url, filename, link);
}

function normalizeOriginalDownloadUrl(url = "") {
  const value = String(url || "").trim();
  if (!value || value === "#") return value;
  const original = value
    .replace(/^([^?#]*\/api\/v3\/creative-agent\/outputs\/[^/?#]+\/)(?:thumbnail|preview)(?=[?#]|$)/, "$1download")
    .replace(/\/v1\/outputs\/([^/?#]+)\/(?:thumbnail|preview)(?=([?#]|$))/, "/v1/outputs/$1/download")
    .replace(/\/api\/v2\/image\/history\/([^/?#]+)\/(?:thumbnail|preview)(?=([?#]|$))/, "/api/v2/outputs/$1/download")
    .replace(/\/image\/history\/([^/?#]+)\/(?:thumbnail|preview)(?=([?#]|$))/, "/outputs/$1/download");
  if (!/^(?:https?:\/\/[^/?#]+)?\/api\/v2\/outputs\/[^/?#]+\/download(?:[?#]|$)/.test(original)) return original;
  const directUrl = new URL(original, window.location.href);
  directUrl.searchParams.set("direct", "true");
  return directUrl.href;
}

async function downloadImageFile(url, filename, link) {
  url = normalizeOriginalDownloadUrl(url);
  const originalText = globalThis.AlchemyLocale?.sourceText(link) ?? link?.textContent;
  if (link?.dataset.downloading === "true") return;
  if (link) {
    link.dataset.downloading = "true";
    link.textContent = "已开始";
  }
  if (!url.includes("/api/v3/creative-agent/outputs/")) {
    try {
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename || "image.png";
      anchor.rel = "noopener";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      showGlobalToast("图片下载已开始。");
    } catch (error) {
      const fallbackUrl = url.startsWith("http") || url.startsWith("/") ? url : link?.href;
      if (fallbackUrl) window.open(fallbackUrl, "_blank", "noopener,noreferrer");
      showGlobalToast("下载受浏览器限制，已在新标签打开原图。");
    } finally {
      if (link) {
        window.setTimeout(() => {
          link.dataset.downloading = "false";
          link.textContent = originalText || "下载原图";
        }, 900);
      }
    }
    return;
  }
  try {
    const token = getVeyraToken();
    const response = await fetch(url, {
      credentials: "include",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    });
    if (!response.ok) {
      const detail = await response.text();
      if (response.status === 401) await handleVeyraUnauthorized();
      const error = new Error(detail || `Download failed (${response.status})`);
      error.status = response.status;
      throw error;
    }
    const blob = await response.blob();
    if (!blob.size) throw new Error("Downloaded image is empty.");
    const disposition = response.headers.get("content-disposition") || "";
    const filenameMatch = disposition.match(/filename\*?=(?:UTF-8''|\")?([^\";]+)/i);
    const resolvedFilename = filenameMatch?.[1]
      ? decodeURIComponent(filenameMatch[1].replace(/^\"|\"$/g, ""))
      : filename || "image.png";
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = resolvedFilename;
    anchor.rel = "noopener";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    showGlobalToast("图片下载已开始。");
  } catch (error) {
    console.error("V3 image download failed", error);
    showGlobalToast(error?.status === 401 ? "登录状态已失效，请重新登录。" : "图片下载失败，请稍后重试。", "error");
  } finally {
    if (link) {
      window.setTimeout(() => {
        link.dataset.downloading = "false";
        link.textContent = originalText || "下载原图";
      }, 900);
    }
  }
}

function toggleLightboxPrompt() {
  if (els.lightboxPromptBtn.disabled) return;
  els.lightboxPromptPanel.hidden = !els.lightboxPromptPanel.hidden;
  els.lightboxPromptBtn.setAttribute("aria-expanded", String(!els.lightboxPromptPanel.hidden));
  if (!els.lightboxPromptPanel.hidden) {
    els.lightboxPromptText.scrollTop = 0;
    els.lightboxPromptText.focus({ preventScroll: true });
  }
}

function closeLightboxPrompt() {
  if (els.lightboxPromptPanel.contains(document.activeElement)) els.lightboxPromptBtn.focus({ preventScroll: true });
  els.lightboxPromptPanel.hidden = true;
  els.lightboxPromptBtn.setAttribute("aria-expanded", "false");
}

async function copyLightboxPrompt() {
  const prompt = els.lightboxPromptText.textContent || "";
  if (!prompt || els.copyPromptBtn.disabled) return;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(prompt);
    } else {
      copyTextFallback(prompt);
    }
    setPromptCopyState("已复制", true);
    showGlobalToast("完整提示词已复制。");
  } catch (error) {
    copyTextFallback(prompt);
    setPromptCopyState("已复制", true);
    showGlobalToast("完整提示词已复制。");
  }
}

function copyTextFallback(text) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  textarea.style.top = "0";
  document.body.appendChild(textarea);
  textarea.select();
  const copied = document.execCommand("copy");
  textarea.remove();
  if (!copied) throw new Error("copy_failed");
}

function setPromptCopyState(label, copied = false) {
  els.copyPromptBtn.textContent = label;
  els.copyPromptBtn.classList.toggle("copied", copied);
  window.clearTimeout(setPromptCopyState.timer);
  if (copied) {
    setPromptCopyState.timer = window.setTimeout(() => setPromptCopyState("复制"), 1600);
  }
}

function promptTextFromJob(job) {
  const plan = job?.prompt_plan;
  if (!plan) return "";
  const advanced = plan.variables?.advanced_prompt_plan;
  if (advanced) {
    return advancedPromptDisplayText({
      originalPrompt: advanced.original_prompt || plan.variables?.original_prompt || plan.main_subject,
      finalPrompt: advanced.final_prompt || plan.variables?.generation_prompt,
      assetIntents: job.asset_plan?.assets || [],
      assetVisionProfiles: advanced.asset_vision_profiles || plan.variables?.asset_vision_profiles || [],
      providerInputPlan: advanced.provider_input_plan || plan.variables?.provider_input_plan || job.asset_plan?.provider_input_plan,
      visualReview: job.outputs?.[0]?.visual_review,
      negativePrompt: advanced.negative_prompt,
    });
  }
  const generationPrompt = plan.variables?.generation_prompt;
  if (generationPrompt) return generationPrompt;
  return [plan.main_subject, plan.scene, plan.style, plan.composition]
    .filter(Boolean)
    .join("\n");
}

function promptTextFromHistoryItem(item) {
  if (item?.asset_mode === "advanced" || item?.asset_plan || item?.original_prompt || item?.final_prompt) {
    return advancedPromptDisplayText({
      originalPrompt: item.original_prompt || item.prompt || "",
      finalPrompt: item.final_prompt || item.prompt || "",
      assetIntents: item.asset_intents || item.asset_plan?.assets || [],
      assetVisionProfiles: item.asset_vision_profiles || item.prompt_plan?.asset_vision_profiles || [],
      providerInputPlan: item.provider_input_plan || item.prompt_plan?.provider_input_plan || item.asset_plan?.provider_input_plan,
      visualReview: item.visual_review,
      negativePrompt: item.prompt_plan?.negative_prompt,
    });
  }
  return item?.prompt || "";
}

function advancedPromptDisplayText({ originalPrompt, finalPrompt, assetIntents, assetVisionProfiles, providerInputPlan, visualReview, negativePrompt }) {
  const roleLines = (assetIntents || []).map((item) => {
    const label = item.role_label || assetRoleLabel(item.role);
    const strength = item.strength !== undefined ? ` · 强度 ${Math.round(Number(item.strength) * 100)}%` : "";
    const preservation = item.preservation ? ` · ${assetPreservationLabel(item.preservation)}` : "";
    return `- ${label}${preservation}${strength}`;
  });
  const visionLines = (assetVisionProfiles || []).map((profile) => {
    const status = profile.status ? ` · ${assetVisionStatusLabel(profile.status)}` : "";
    const summary = profile.summary || profile.image?.filename || profile.asset_id || "图片素材";
    return `- ${summary}${status}`;
  });
  const inputLines = providerInputPlan
    ? [
        `- 操作：${providerInputOperationLabel(providerInputPlan.operation)}`,
        `- 参考图片：${providerInputPlan.reference_image_count || 0} 张`,
        providerInputPlan.postprocess_asset_ids?.length ? `- 后处理素材：${providerInputPlan.postprocess_asset_ids.length} 个` : "",
      ].filter(Boolean)
    : [];
  const reviewLines = visualReview
    ? [
        visualReview.overall_score !== undefined && visualReview.overall_score !== null
          ? `- 综合评分：${Math.round(Number(visualReview.overall_score) * 100)}%`
          : "",
        ...(visualReview.issues || []).map((issue) => `- ${issue.message || issue.code || "复检提醒"}`),
        visualReview.retry_recommendation ? `- ${visualReview.retry_recommendation}` : "",
      ].filter(Boolean)
    : [];
  return [
    promptUiLabel("原始提示词"),
    originalPrompt || "-",
    "",
    promptUiLabel("高级素材用途"),
    roleLines.length ? roleLines.map(promptUiLabel).join("\n") : "-",
    "",
    promptUiLabel("素材视觉理解"),
    visionLines.length ? visionLines.map(promptUiLabel).join("\n") : "-",
    "",
    promptUiLabel("图片输入链路"),
    inputLines.length ? inputLines.map(promptUiLabel).join("\n") : "-",
    "",
    promptUiLabel("视觉复检"),
    reviewLines.length ? reviewLines.map(promptUiLabel).join("\n") : "-",
    "",
    promptUiLabel("最终提示词"),
    finalPrompt || "-",
    negativePrompt ? `\n${promptUiLabel("负向约束")}\n${negativePrompt}` : "",
  ]
    .filter((part) => part !== "")
    .join("\n");
}

function assetVisionStatusLabel(value) {
  const labels = {
    pending: "等待分析",
    ready: "已分析",
    failed: "分析失败",
    skipped: "已跳过",
  };
  return labels[value] || value;
}

function providerInputOperationLabel(value) {
  const labels = {
    generate: "文生图",
    image_edit_with_reference_images: "带参考图生成",
    image_edit_with_mask: "局部编辑",
    "images.edit": "图片编辑接口",
  };
  return labels[value] || value || "未声明";
}

function assetRoleLabel(role) {
  const labels = {
    style_reference: "风格参考",
    subject_reference: "主体参考",
    logo_reference: "Logo/标识",
    face_reference: "人物脸/身份",
    logo_overlay: "Logo/标识",
    portrait_identity: "人物脸/身份",
    background_reference: "背景参考",
    composition_reference: "构图参考",
    color_reference: "色彩参考",
    local_edit: "局部修改",
    negative_reference: "反向参考",
  };
  return labels[role] || role || "素材";
}

function assetFusionModeLabel(value) {
  const labels = {
    logo_product_surface: "Logo 融入物体表面",
    logo_canvas_brand_mark: "Logo 作为海报品牌标识",
    logo_template_slot: "Logo 填入模板品牌槽",
    logo_brand_mark: "Logo 品牌标识",
    typographic_brand_text: "品牌文字排版",
    subject_identity: "主体身份保留",
    face_identity: "人脸身份保留",
    background_identity: "背景身份保留",
    background_mood: "背景氛围参考",
    style_signal: "风格信号参考",
    composition_signal: "构图信号参考",
    color_signal: "色彩信号参考",
    negative_visual_exclusion: "反向视觉排除",
    reference: "参考素材",
  };
  return labels[value] || value || "参考素材";
}

function assetPreservationLabel(value) {
  const labels = {
    loose: "宽松参考",
    medium: "中等参考",
    strict: "强保真",
    exact: "精确保留",
  };
  return labels[value] || value;
}

async function refreshEvents() {
  const headers = {};
  const token = getVeyraToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`/v1/sessions/${state.sessionId}/events`, {
    headers: Object.keys(headers).length ? headers : undefined,
    credentials: "include",
  });
  if (response.status === 401) {
    await handleVeyraUnauthorized();
    throw new Error("Veyra session is required.");
  }
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const text = await response.text();
  const rows = text
    .trim()
    .split("\n\n")
    .filter(Boolean)
    .map((block) => {
      const event = block.match(/^event: (.*)$/m)?.[1] || "event";
      const data = block.match(/^data: (.*)$/m)?.[1] || "{}";
      return { event, data };
    });
  renderEvents(rows);
}

function addEvent(event, data) {
  renderEvents([{ event, data }]);
}

function renderEvents(events) {
  els.eventList.innerHTML = "";
  els.eventCount.textContent = String(events.length);
  events.slice(-8).forEach((event) => {
    const row = document.createElement("div");
    row.className = "event-row";
    row.innerHTML = `<strong>${event.event}</strong><span>${escapeHtml(String(event.data))}</span>`;
    els.eventList.appendChild(row);
  });
}

function v1ProfessionalProgressEls() {
  return {
    panel: els.v1ProgressPanel,
    title: els.v1ProgressTitle,
    elapsed: els.v1ProgressElapsed,
    fill: els.v1ProgressFill,
    steps: els.v1ProgressSteps,
    detail: els.v1ProgressDetail,
  };
}

function startImageProgress({ label, count, providerName, traceId = "pending", stageKey = "submitting", detail: initialDetail = "" }) {
  stopImageProgress();
  state.imageProgressStartedAt = Date.now();
  state.imageProgressLabel = label || "生成中";
  state.imageProgressStageKey = stageKey;
  state.imageProgressDetail = initialDetail || `${providerName || "生图引擎"} · ${count || 1} 张`;
  state.imageProgressType = "info";
  state.imageProgressNoticeKey = "";
  const outputDetail = `${providerName || "生图引擎"} · ${count || 1} 张`;
  const update = () => {
    const elapsed = imageProgressElapsedLabel();
    renderImageProgress();
    const stage = v1ProgressByKey[state.imageProgressStageKey] || v1ProgressByKey.generating;
    setStatus(`${stage.short || state.imageProgressLabel} · ${elapsed}`, 0, traceId);
    if (els.outputCount) els.outputCount.title = outputDetail;
  };
  update();
  state.imageProgressTimer = window.setInterval(update, 1000);
}

function setImageProgress(stageKey, detail = "", type = "info") {
  const normalized = v1ProgressByKey[stageKey] ? stageKey : "generating";
  state.imageProgressStageKey = normalized;
  state.imageProgressDetail = detail || v1ProgressByKey[normalized]?.label || "正在处理。";
  state.imageProgressType = type;
  renderImageProgress();
}

function renderImageProgress() {
  renderRunProgress(
    v1ProfessionalProgressEls(),
    v1ProgressStages,
    state.imageProgressStageKey,
    state.imageProgressDetail,
    state.imageProgressStartedAt,
    { failed: state.imageProgressType === "error" || state.imageProgressStageKey === "failed" }
  );
}

function finishImageProgress(stageKey, detail = "", type = "success") {
  setImageProgress(stageKey, detail, type);
  stopImageProgress();
}

function updateV1ProfessionalProgressFromJob(job, { actionLabel = "生成" } = {}) {
  const status = job?.status || "queued";
  const stageKey = v1JobStatusStageMap[status] || "generating";
  const outputs = Array.isArray(job?.outputs) ? job.outputs.length : 0;
  let detail = `${actionLabel}任务正在处理。`;
  const bridgeMessage = v1BridgeWaitMessage(job);
  if (bridgeMessage) detail = bridgeMessage;
  if (stageKey === "queued") detail = `${actionLabel}任务已提交，后台正在排队或准备模型。`;
  if (stageKey === "generating" && !bridgeMessage) detail = `模型正在出图，已返回 ${outputs} 张。`;
  if (stageKey === "postprocessing") detail = outputs ? `已得到 ${outputs} 张，正在整理和复检。` : "正在整理生成结果。";
  if (stageKey === "ready") detail = `完成，共得到 ${outputs} 张输出。`;
  if (stageKey === "failed") detail = jobErrorMessage(job);
  setImageProgress(stageKey, detail, stageKey === "failed" ? "error" : stageKey === "ready" ? "success" : "info");
}

function stopImageProgress() {
  if (!state.imageProgressTimer) return;
  window.clearInterval(state.imageProgressTimer);
  state.imageProgressTimer = null;
}

function imageProgressElapsedLabel() {
  if (!state.imageProgressStartedAt) return "0s";
  const seconds = Math.max(0, Math.round((Date.now() - state.imageProgressStartedAt) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ${seconds % 60}s`;
}

function setStatus(status, outputs, traceId) {
  els.jobStatus.textContent = status;
  els.outputCount.textContent = String(outputs);
  els.traceId.textContent = traceId || "-";
}

function toggleBusy(isBusy) {
  els.generateBtn.disabled = isBusy;
  globalThis.AlchemyReceipts?.renderOriginals?.();
  updateRevisionState();
  els.generateBtn.textContent = isBusy ? "生成中..." : "生成图片";
  els.reviseBtn.textContent = isBusy ? "处理中..." : "生成修改版本";
}

function updateRevisionState() {
  els.reviseBtn.disabled = els.generateBtn.disabled || !state.currentJob || !state.selectedOutputId || !els.revisionInput.value.trim();
}

async function withRequestDeadline(load, timeoutMs = 8000, signal = null) {
  if (signal?.aborted) throw signal.reason;
  const controller = new AbortController();
  let timer;
  let rejectDeadline;
  const deadline = new Promise((_, reject) => {
    rejectDeadline = reject;
    timer = window.setTimeout(() => {
      const error = new DOMException("Request timed out", "TimeoutError");
      reject(error);
      controller.abort(error);
    }, timeoutMs);
  });
  const abort = () => {
    rejectDeadline(signal.reason);
    controller.abort(signal.reason);
  };
  signal?.addEventListener("abort", abort, { once: true });
  try {
    return await Promise.race([deadline, load(controller.signal)]);
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

async function readWithTimeout(load, path, { retry = false, signal = null } = {}) {
  const read = () => withRequestDeadline((requestSignal) => load(path, { signal: requestSignal }), 8000, signal);
  try {
    return await read();
  } catch (error) {
    if (!retry || signal?.aborted || error.name !== "TimeoutError") throw error;
    return await read();
  }
}

function v3TransientReadError(error) {
  return ["TimeoutError", "TypeError"].includes(error.name)
    || [408, 429].includes(error.status)
    || (error.status >= 500 && error.status < 600);
}

async function retryV3Read(read, owns, { delayFirst = false } = {}) {
  const wait = () => new Promise((resolve) => window.setTimeout(resolve, 5000));
  if (delayFirst) await wait();
  while (owns()) {
    try {
      const result = await read();
      return owns() ? result : null;
    } catch (error) {
      if (!owns()) return null;
      if (!v3TransientReadError(error)) throw error;
      await wait();
    }
  }
  return null;
}

function receiptBusy(product) {
  return product === "v1" ? els.generateBtn?.disabled : Boolean(v3State.followingGeneration?.projectId === receiptProjectId());
}

function receiptProjectId() {
  return v3State.currentProject?.project_id || "";
}

function showOriginalTask(product, job) {
  const en = document.documentElement.lang.startsWith("en");
  const active = en ? "Original task found. Check again later." : "已找到原任务，稍后可继续查询。";
  const found = en ? "Original task retrieved." : "已找回原任务。";
  if (product === "v1") {
    state.currentJob = job;
    setStatus(job.status, job.outputs?.length || 0, job.trace_id);
    if (v1ImageJobReady(job)) renderGallery(job.outputs);
    showNotice(v1ImageJobTerminal(job) ? found : active, "info");
    return;
  }
  if (!job.job_id) {
    updateV3Notice(job.state === "planning_failed" ? v3PlanningFailureMessage(job) : active);
    return;
  }
  v3State.currentJob = job;
  syncV3ProjectOutputsFromPayload(job);
  renderV3Job(job);
  updateV3Notice(v3JobHasTerminalOutcome(job) ? found : active);
}

async function request(path, options = {}) {
  if (options.taskSubmission) return globalThis.postAlchemyTask(request, path, options, getVeyraToken);
  const headers = {};
  if (options.body) headers["Content-Type"] = "application/json";
  if (options.headers) Object.assign(headers, options.headers);
  const token = getVeyraToken();
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }
  const method = options.method || "GET";
  const started = !options.body && !options.headers
    && globalThis.takeAlchemyV3StartupResponse?.(path, method, headers.Authorization || "", options.signal);
  const response = (started && await started) || await fetch(path, {
    method,
    headers: Object.keys(headers).length ? headers : undefined,
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "include",
    signal: options.signal,
    ...(options.priority ? { priority: options.priority } : {}),
  });
  if (!response.ok) {
    const detail = await response.text();
    if (response.status === 401 && !options.skipVeyraAuth && token === getVeyraToken()) {
      await handleVeyraUnauthorized();
    }
    const error = new Error(detail);
    error.status = response.status;
    error.responseText = detail;
    throw error;
  }
  return response.json();
}

function showNotice(message, type = "info") {
  els.noticeBar.textContent = message;
  els.noticeBar.className = `notice-bar ${type === "info" ? "" : type}`.trim();
}

function showGlobalToast(message, type = "success") {
  els.globalToast.textContent = message;
  els.globalToast.className = `global-toast ${type === "error" ? "error" : ""}`.trim();
  els.globalToast.hidden = false;
  window.clearTimeout(showGlobalToast.timer);
  showGlobalToast.timer = window.setTimeout(() => {
    els.globalToast.hidden = true;
  }, 2600);
}

const publicErrorFallbackMessage = "暂时无法完成，请刷新后重试。";

function containsPrivateDiagnostic(value) {
  const text = String(value || "");
  return /(?:job_|mcp_handoff_|candidate_|v3_output_|artifact_|inspection_|asset_|sha256|hash|provider|payload|prompt|negative_prompt|traceback|stack|exception|\.json|\.png|\.jpg|\.jpeg|\.webp|[A-Za-z]:\\|\\\\|\/(?:api|tmp|var|home|mnt|Users|AI)\/|[a-f0-9]{32,})/i.test(text);
}

function publicSafeErrorText(value) {
  const text = String(value || "").trim();
  if (!text) return publicErrorFallbackMessage;
  if (containsPrivateDiagnostic(text)) return publicErrorFallbackMessage;
  return text.length > 160 ? `${text.slice(0, 157)}...` : text;
}

function friendlyError(error) {
  if (!error) return "未知错误";
  try {
    const parsed = JSON.parse(error.message);
    const detail = parsed && typeof parsed.detail === "object" ? parsed.detail : null;
    return publicSafeErrorText(detail?.message || detail?.code || parsed.message || error.message);
  } catch {
    return publicSafeErrorText(error.message || String(error));
  }
}

function jobErrorMessage(job) {
  if (!job || !job.error) return job ? job.status : "未知错误";
  const detail = job.error.detail || {};
  if (detail.primary_provider) {
    const primary = providerLabel(detail.primary_provider);
    const fallback = providerLabel(detail.fallback_provider || job.error.provider);
    const primaryReason = detail.primary_error_message || detail.primary_error_code || "未知原因";
    const fallbackReason = detail.fallback_error_message || job.error.message || job.error.code || "未知原因";
    return `${primary} 失败：${primaryReason}；已尝试 ${fallback} 兜底，也失败：${fallbackReason}。`;
  }
  if (job.error.code === "rate_limit_error") {
    const retryAfter = job.error.detail?.retry_after_seconds;
    const waitHint = retryAfter ? `预计 ${retryAfter} 秒后再试。` : "请稍后再试。";
    return `上游图片额度或并发受限，系统已进入本地保护冷却。${waitHint}`;
  }
  return job.error.detail?.message || job.error.message || job.error.code || job.status;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => {
    const map = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" };
    return map[char];
  });
}

function formatDate(value) {
  if (!value) return "未知时间";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "未知时间";
  return date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function historyRecordLabel(item) {
  if (item?.record_label) return item.record_label;
  if (item?.metadata?.record_label) return item.metadata.record_label;
  if (item?.veyra_legacy_public || item?.metadata?.veyra_legacy_public) return "旧版生图记录";
  return "";
}

function historyItemCanDelete(item) {
  return item?.can_delete === true || item?.metadata?.can_delete === true;
}

function historyDetailText(...parts) {
  return parts.filter(Boolean).join(" · ");
}

function historyMetaText(item, model = item.model || item.source) {
  const providerText = historyProviderResultText(item);
  const parts = [historyRecordLabel(item), providerText || model];
  const intensity = item.work_intensity_label || intensityMap[item.work_intensity]?.label;
  if (intensity) parts.push(`强度：${intensity}`);
  parts.push(formatDate(item.created_at || item.updated_at));
  return parts.filter(Boolean).join(" · ");
}
