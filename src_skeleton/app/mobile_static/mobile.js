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
  account: "账户资金、生成历史与消耗记录集中查看。",
};
const coffeeSamplePrompt = "生成 1 张日系清爽风格的咖啡产品海报，适配手机竖屏的";
const defaultImageCount = "1";
const coffeeSampleCount = "1";
const heroCarouselIntervalMs = 5000;
const historyPageSize = 24;
const historyFetchPageSize = 24;
const historyWindowSize = 72;
const accountV1HistoryWindow = 48;
const accountV2HistoryWindow = 72;
const heroHistoryPageSize = 8;
const mobileV3ProjectPageSize = 4;
const mobileV3ProjectFetchLimit = mobileV3ProjectPageSize;
const mobileV3HomePreviewRequestTimeoutMs = 30000;
const mobileV3ProjectCacheLimit = 80;
const v2TemplatePageSize = 10;
let v2StructuredLibrary = null;
const v2TemplateEagerImageCount = 4;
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
const v2ApiBase = window.ALCHEMY_V2_API_BASE || `${window.location.origin}/api/v2`;
const v2MediaDisplayBase = window.ALCHEMY_V2_MEDIA_BASE || (isLocalAlchemyHost() ? "http://127.0.0.1:8020/api/v2" : v2ApiBase);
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
  historyFavoritesOnly: false,
  historyTotal: 0,
  historyLoadingMore: false,
  selectedRevisionSource: null,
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
  historyLoadEpoch: 0,
  historyFavoritesOnly: false,
  historyTotal: 0,
  historyLoadingMore: false,
  favoriteReferenceItem: null,
  favoriteReferenceAsset: null,
  selectedTemplateId: null,
  selectedTemplateDetail: null,
  templateAutoFields: { subject: "", style: "", useCase: "" },
  activeCaseFacet: "all",
  caseSearchQuery: "",
  caseSearchFacets: [],
  caseSearchTotal: 0,
  templatePageSequence: 0,
  templateBootstrap: "",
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
};

function isGeminiImageTemporarilyDisabled(provider) {
  return geminiImageGenerationTemporarilyDisabled && provider === "gemini_image";
}

function safeImageProviderPreference(provider, fallback = "openai_gpt_image") {
  const allowed = ["auto", "openai_gpt_image", "doubao_image", "gemini_image", "mock_image"];
  if (!allowed.includes(provider)) return fallback;
  return isGeminiImageTemporarilyDisabled(provider) ? fallback : provider;
}

const veyraState = {
  account: null,
  history: [],
  usage: [],
  usedTemplates: [],
  loading: false,
  authPolicy: null,
};

let providerSaveTimer = null;
let providerChangeVersion = 0;
let heroCarouselTimer = null;
let heroCarouselIndex = 0;
let mobileSummaryTimer = null;
let mobileHistoryToken = 0;
let activeLightboxActions = [];

const els = {
  mobileHeaderAccountBtn: document.querySelector("#mobileHeaderAccountBtn"),
  sessionLabel: document.querySelector("#sessionLabel"),
  tabs: document.querySelectorAll("[data-tab]"),
  panels: document.querySelectorAll("[data-panel]"),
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
  v2AssetUploadBtn: document.querySelector("#v2AssetUploadBtn"),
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
  selectedOutputLabel: document.querySelector("#selectedOutputLabel"),
  revisionSelectedCard: document.querySelector("#revisionSelectedCard"),
  revisionSelectedTitle: document.querySelector("#revisionSelectedTitle"),
  revisionSelectedMeta: document.querySelector("#revisionSelectedMeta"),
  clearRevisionSelectionBtn: document.querySelector("#clearRevisionSelectionBtn"),
  pickFavoriteRevisionBtn: document.querySelector("#pickFavoriteRevisionBtn"),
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
  favoritePickerModal: document.querySelector("#favoritePickerModal"),
  favoritePickerGrid: document.querySelector("#favoritePickerGrid"),
  favoritePickerCount: document.querySelector("#favoritePickerCount"),
  closeFavoritePickerBtn: document.querySelector("#closeFavoritePickerBtn"),
  v2FavoriteReferenceModal: document.querySelector("#v2FavoriteReferenceModal"),
  v2FavoriteReferenceGrid: document.querySelector("#v2FavoriteReferenceGrid"),
  v2FavoriteReferenceCount: document.querySelector("#v2FavoriteReferenceCount"),
  closeV2FavoriteReferenceBtn: document.querySelector("#closeV2FavoriteReferenceBtn"),
  mobileViewLayer: document.querySelector("#mobileViewLayer"),
  mobileSheetLayer: document.querySelector("#mobileSheetLayer"),
};

document.addEventListener("DOMContentLoaded", async () => {
  hydrateCachedVeyraAccount();
  globalThis.AlchemyReceipts?.bind(mobileV3CacheOwnerId(), getVeyraToken);
  bindControls();
  setupH5AdvancedPanels();
  setupMobileV3Adapter();
  const initialNavigation = state.mobileNavigation;
  const hadVeyraTicket = new URLSearchParams(window.location.search).has("ticket");
  try {
    const ticketAccepted = await handleVeyraTicketFromUrl();
    if (hadVeyraTicket && !ticketAccepted) return;
    if (await enforceVeyraUiAuth({ target: "alchemy-mobile" })) return;
    await syncVeyraSessionCookie();
    restoreInitialModuleRoute(initialNavigation === state.mobileNavigation);
    updateMobileAccountSummary();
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
  return historyDemandVisible(moduleName) && (historyPickerVisible(moduleName)
    || (model.historyFavoritesOnly && document.body.dataset.mobileActiveSurface === `${moduleName}-history`));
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
    cancelDeferredAuthenticatedImage(image);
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
  els.tabs.forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.tab === "lab") {
        labState.activeModule = "";
      }
      switchTab(button.dataset.tab);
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
      scheduleMobileSummaryUpdate();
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
  if (els.v2AssetUploadBtn) {
    els.v2AssetUploadBtn.addEventListener("click", () => els.v2AssetInput?.click());
  }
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
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.veyraRefreshAccountBtn) els.veyraRefreshAccountBtn.addEventListener("click", () => loadVeyraAccountPanel({ silent: false, force: true }));
  if (els.v2RunBtn) els.v2RunBtn.addEventListener("click", runV2Creative);
  bindSimpleModeControls();
  if (els.labImagesPerStyleInput) {
    els.labImagesPerStyleInput.addEventListener("input", () => {
      labState.imagesPerStyle = Number(els.labImagesPerStyleInput.value || 1);
      updateLabCountLabel("perStyle");
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labIdeaInput) {
    els.labIdeaInput.addEventListener("input", () => {
      updateLabCountLabel();
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labTargetCountInput) {
    els.labTargetCountInput.addEventListener("input", () => {
      labState.targetCount = Number(els.labTargetCountInput.value || 4);
      updateLabCountLabel();
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labIntervalInput) {
    els.labIntervalInput.addEventListener("input", () => {
      labState.generationIntervalSeconds = Number(els.labIntervalInput.value || 0);
      updateLabCountLabel();
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labModeInput) {
    els.labModeInput.addEventListener("change", () => {
      labState.mode = els.labModeInput.value || "minimal";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labFamilyInput) {
    els.labFamilyInput.addEventListener("change", () => {
      labState.styleFamily = els.labFamilyInput.value || "";
      clearLabSemanticStyleSearch({ keepQuery: true });
      labState.styleRenderLimit = labStylePageSize;
      renderLabStyles();
      updateLabCountLabel();
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labFreshnessInput) {
    els.labFreshnessInput.addEventListener("change", () => {
      labState.freshness = els.labFreshnessInput.value || "high";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labIntentDirectorInput) {
    els.labIntentDirectorInput.addEventListener("change", () => {
      labState.intentDirector = els.labIntentDirectorInput.value || "auto";
      renderLabIntentSummary(null);
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labQualityEnhancementInput) {
    els.labQualityEnhancementInput.addEventListener("change", () => {
      labState.qualityEnhancement = els.labQualityEnhancementInput.value || "auto";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labSeedInput) {
    els.labSeedInput.addEventListener("input", () => {
      labState.seed = els.labSeedInput.value || "";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labStyleSearchInput) {
    els.labStyleSearchInput.addEventListener("input", () => {
      labState.search = els.labStyleSearchInput.value || "";
      if (!labState.search.trim()) {
        clearLabSemanticStyleSearch();
      }
      labState.styleRenderLimit = labStylePageSize;
      renderLabStyles();
      renderLabSearchEmptyNotice();
      scheduleMobileSummaryUpdate();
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
      scheduleMobileSummaryUpdate();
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
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labReferenceStrengthInput) {
    els.labReferenceStrengthInput.addEventListener("change", () => {
      labState.referenceStrength = els.labReferenceStrengthInput.value || "strong";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labReferenceNotesInput) {
    els.labReferenceNotesInput.addEventListener("input", () => {
      labState.referenceNotes = els.labReferenceNotesInput.value || "";
      scheduleMobileSummaryUpdate();
    });
  }
  if (els.labReferenceList) els.labReferenceList.addEventListener("click", handleLabReferenceListClick);
  document.querySelectorAll("[data-lab-module-open]").forEach((button) => {
    button.addEventListener("click", () => {
      openLabModule(button.dataset.labModuleOpen || "rare-style-explorer");
    });
  });
  document.querySelectorAll("[data-lab-home-open]").forEach((button) => {
    button.addEventListener("click", () => {
      openLabHome();
    });
  });
  document.querySelectorAll("[data-lab-aspect]").forEach((button) => {
    button.addEventListener("click", () => {
      setActive(button, "[data-lab-aspect]");
      labState.aspectRatio = button.dataset.labAspect || "square";
      scheduleMobileSummaryUpdate();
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
  bindProviderAutosave();
  els.newSessionBtn.addEventListener("click", startNewSession);
  els.smokeBtn.addEventListener("click", openSampleGuide);
  els.closeSampleGuideBtn.addEventListener("click", closeSampleGuide);
  els.closeImageLightboxBtn.addEventListener("click", closeImageLightbox);
  els.lightboxImage.addEventListener("click", toggleLightboxZoom);
  bindLightboxPromptButton(els.lightboxPromptBtn);
  els.copyPromptBtn.addEventListener("click", copyLightboxPrompt);
  els.closePromptPanelBtn.addEventListener("click", closeLightboxPrompt);
  if (els.closeFavoritePickerBtn) els.closeFavoritePickerBtn.addEventListener("click", closeFavoritePicker);
  if (els.closeV2FavoriteReferenceBtn) els.closeV2FavoriteReferenceBtn.addEventListener("click", closeV2FavoriteReferencePicker);
  els.applySampleBtn.addEventListener("click", () => applyCoffeeSample({ generate: false }));
  els.applyAndGenerateSampleBtn.addEventListener("click", () => applyCoffeeSample({ generate: true }));
  els.sampleGuideModal.addEventListener("click", (event) => {
    if (event.target === els.sampleGuideModal) closeSampleGuide();
  });
  els.imageLightbox.addEventListener("click", (event) => {
    if (event.target.hasAttribute("data-close-lightbox")) closeImageLightbox();
  });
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
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !els.sampleGuideModal.hidden) closeSampleGuide();
    if (event.key === "Escape" && !els.imageLightbox.hidden) {
      closeImageLightbox();
      return;
    }
    if (event.key === "Escape" && els.favoritePickerModal && !els.favoritePickerModal.hidden) closeFavoritePicker();
    if (event.key === "Escape" && els.v2FavoriteReferenceModal && !els.v2FavoriteReferenceModal.hidden) closeV2FavoriteReferencePicker();
    if (event.key === "Escape" && document.body.dataset.mobileActiveSurface) closeMobileSurface();
  });
  window.addEventListener("popstate", (event) => {
    const activeSurface = document.body.dataset.mobileActiveSurface;
    if (activeSurface && event.state?.mobileSurface !== activeSurface) {
      closeMobileSurface({ silent: true, fromHistory: true });
      if (activeSurface.startsWith("v3-")) resumeMobileV3HomePreviews();
    }
  });
  window.addEventListener("online", () => {
    if (activePanelName() === "v3") resumeMobileV3HomePreviews();
  });
}

function switchTab(tabName) {
  const leavingCatalog = document.body.dataset.activeModule === "v2" && tabName !== "v2";
  state.mobileNavigation = (state.mobileNavigation || 0) + 1;
  if (document.body.dataset.mobileActiveSurface) closeMobileSurface({ silent: true });
  updateHeroCopy(tabName);
  document.body.dataset.activeModule = tabName || "image";
  els.tabs.forEach((button) => {
    const active = button.dataset.tab === tabName;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
    if (active) button.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
  });
  els.panels.forEach((panel) => {
    const active = panel.dataset.panel === tabName;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
  if (leavingCatalog) v2StructuredLibrary?.suspend?.();
  updateH5QuickGuide(tabName);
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
  } else {
    renderHeroHistory(state.historyItems, { source: "v1" });
  }
  if (tabName === "v3") {
    loadMobileV3Projects({ silent: true }).catch((error) => updateMobileV3Status(`V3 项目加载失败：${friendlyError(error)}`));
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
  const loadingNotice = "正在载入稀有风格预设。";
  updateLabNotice(loadingNotice);
  try {
    const payload = await request("/api/lab/rare-style-explorer/styles");
    labState.styles = Array.isArray(payload.styles) ? payload.styles : [];
    labState.limits = payload.limits || labState.limits;
    hydrateLabControlLimits();
    labState.loaded = true;
    renderLabStyles();
    updateLabCountLabel();
    if ((window.AlchemyLocale?.sourceText(els.labNoticeBar) ?? els.labNoticeBar?.textContent) === loadingNotice) updateLabNotice("");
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
    prepareNativeDownloadLink(downloadLink, downloadLink.dataset.labDownload || downloadLink.href, downloadLink.dataset.labFilename || "alchemy-lab.png");
    showDownloadStartHint(downloadLink);
    event.stopPropagation();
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
  document.querySelectorAll("[data-tab='lab']").forEach((button) => {
    button.setAttribute("aria-expanded", String(active));
  });
}

function normalizeModuleRouteToken(value) {
  const token = decodeURIComponent(String(value || ""))
    .replace(/^#/, "")
    .replace(/^\/+/, "")
    .trim()
    .toLowerCase();
  if (["rare-style-explorer", "rare_style_explorer"].includes(token)) return "rare-style-explorer";
  if (["lab", "alchemy-lab", "alchemy_lab"].includes(token)) return "lab";
  if (["image", "v1", "v2"].includes(token)) return token === "v1" ? "image" : token;
  return "";
}

function initialModuleRoute() {
  const params = new URLSearchParams(window.location.search);
  const directRoute = normalizeModuleRouteToken(params.get("module") || params.get("tab") || window.location.hash);
  if (directRoute) return directRoute;
  try {
    return normalizeModuleRouteToken(window.sessionStorage.getItem(pendingModuleRouteStorageKey));
  } catch {
    return "";
  }
}

function panelExists(tabName) {
  return Array.from(els.panels).some((panel) => panel.dataset.panel === tabName);
}

function restoreInitialModuleRoute(restore = true) {
  const route = initialModuleRoute();
  try {
    window.sessionStorage.removeItem(pendingModuleRouteStorageKey);
  } catch {
    // Ignore storage failures; direct URL routing remains available.
  }
  if (!restore) return;
  if (route === "rare-style-explorer") {
    openLabModule("rare-style-explorer");
    return;
  }
  if (route === "lab") {
    openLabHome();
    return;
  }
  if (route && panelExists(route)) {
    switchTab(route);
  }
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
      scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  const prioritizeImages = els.labStyleGrid.getClientRects().length > 0;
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
    tile.append(createLabStylePreview(style, { eager: prioritizeImages && index < labStyleEagerImageCount }), button);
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
    scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
    const labImage = article.querySelector("img");
    if (labImage) bindImageWithFallback(labImage, [card.thumbnail_url, card.preview_url].filter((url) => url !== card.image_url), { emptyAlt: styleName });
    els.labComparisonGrid.appendChild(article);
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
    prepareNativeDownloadLink(downloadLink, downloadLink.dataset.labDownload || downloadLink.href, downloadLink.dataset.labFilename || "alchemy-lab.png");
    showDownloadStartHint(downloadLink);
    event.stopPropagation();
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
  updateLabNotice("");
  renderLabIntentSummary(null);
  scheduleMobileSummaryUpdate();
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

function setupH5AdvancedPanels() {
  if (document.body.dataset.h5AdvancedInit === "true") return;
  document.body.dataset.h5AdvancedInit = "true";
  document.body.classList.add("h5-simplified");
  ensureMobileLayers();
  insertH5QuickGuide();
  bindMobileHeroCards();

  const imageStack = document.querySelector("#imageTab .module-stack");
  createMobileV1Architecture(imageStack);

  const v2Stack = document.querySelector("#v2Tab .module-stack");
  createMobileV2Architecture(v2Stack);
  createMobileLabArchitecture();
  createMobileAccountArchitecture();
  bindMobileEntryButtons(document);
  updateMobileSummaries();
}

function insertH5QuickGuide() {
  if (document.querySelector(".h5-quick-guide")) return;
  const hero = document.querySelector(".hero-band");
  if (!hero) return;
  const guide = document.createElement("section");
  guide.className = "h5-quick-guide";
  guide.setAttribute("aria-label", "快速使用步骤");
  hero.insertAdjacentElement("afterend", guide);
  updateH5QuickGuide(document.body.dataset.activeModule || "image");
}

function updateH5QuickGuide(tabName = document.body.dataset.activeModule || "image") {
  const guide = document.querySelector(".h5-quick-guide");
  if (!guide) return;
  const v2Simple = simpleModeState?.v2?.mode === "simple";
  const steps =
    tabName === "v2"
      ? v2Simple
        ? ["1 写需求", "2 自动匹配案例", "3 传图", "4 点生成"]
        : ["1 写需求", "2 选案例", "3 传图设参", "4 点生成"]
      : ["1 写需求", "2 可选案例或素材", "3 点生成"];
  guide.dataset.guideSteps = String(steps.length);
  guide.innerHTML = `<strong>怎么用</strong>${steps.map((step) => `<span>${escapeHtml(step)}</span>`).join("")}`;
}

function ensureMobileLayers() {
  if (!els.mobileViewLayer) {
    const layer = document.createElement("div");
    layer.id = "mobileViewLayer";
    layer.className = "mobile-view-layer";
    layer.hidden = true;
    document.body.appendChild(layer);
    els.mobileViewLayer = layer;
  }
  if (!els.mobileSheetLayer) {
    const layer = document.createElement("div");
    layer.id = "mobileSheetLayer";
    layer.className = "mobile-sheet-layer";
    layer.hidden = true;
    layer.addEventListener("click", (event) => {
      if (event.target === layer) closeMobileSurface();
    });
    document.body.appendChild(layer);
    els.mobileSheetLayer = layer;
  }
}

function bindMobileHeroCards() {
  const historyCard = document.querySelector(".history-showcase");
  if (historyCard && historyCard.dataset.mobileHeroBound !== "true") {
    historyCard.dataset.mobileHeroBound = "true";
    historyCard.id ||= "mobileHeroHistoryCard";
    historyCard.setAttribute("role", "button");
    historyCard.tabIndex = 0;
    const openHistory = () => {
      const activePanel = activePanelName();
      if (state.heroHistorySource === "lab" || activePanel === "lab") {
        switchTab("lab");
        openMobileSurface("lab-history", historyCard);
        return;
      }
      const isV2History = state.heroHistorySource === "v2" || activePanel === "v2";
      switchTab(isV2History ? "v2" : "image");
      openMobileSurface(isV2History ? "v2-history" : "v1-history", historyCard);
    };
    historyCard.addEventListener(
      "click",
      (event) => {
        event.preventDefault();
        event.stopPropagation();
        openHistory();
      },
      true
    );
    historyCard.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openHistory();
      }
    });
  }

  const caseCard = document.querySelector(".case-showcase");
  if (caseCard && caseCard.dataset.mobileHeroBound !== "true") {
    caseCard.dataset.mobileHeroBound = "true";
    caseCard.id ||= "mobileHeroCaseCard";
    caseCard.setAttribute("role", "button");
    caseCard.tabIndex = 0;
    const sourceLink = caseCard.querySelector(".case-source");
    sourceLink?.addEventListener("click", (event) => event.stopPropagation());
    const openCases = () => {
      switchTab("v2");
      openMobileSurface("v2-cases", caseCard);
    };
    caseCard.addEventListener(
      "click",
      (event) => {
        if (event.target.closest(".case-source")) return;
        event.preventDefault();
        event.stopPropagation();
        openCases();
      },
      true
    );
    caseCard.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openCases();
      }
    });
  }
}

function createMobileV1Architecture(stack) {
  if (!stack || document.querySelector(".mobile-v1-main-actions")) return;
  const studio = document.querySelector("#imageTab .studio-panel");
  const tuning = document.querySelector("#imageTab .tuning-section");
  const revision = document.querySelector("#imageTab .revision-section");
  const history = document.querySelector("#imageTab .history-section");
  const events = document.querySelector("#imageTab #eventList")?.closest(".panel");
  const gallery = document.querySelector("#imageTab .gallery-wrap");
  const paramsCard = document.querySelector("#imageTab .params-card");
  const materialCard = document.querySelector("#imageTab .material-card");

  createMobileSheet({
    id: "v1-params",
    title: "基础参数",
    eyebrow: "V1 Controls",
    footerLabel: "完成",
    targets: [paramsCard].filter(Boolean),
  });
  createMobileView({
    id: "v1-material",
    title: "高级素材",
    eyebrow: "V1 Material",
    footerLabel: "保存设置",
    targets: [materialCard].filter(Boolean),
  });
  createMobileView({
    id: "v1-revision",
    title: "继续修改",
    eyebrow: "Revision",
    footerLabel: "返回工作台",
    targets: [revision].filter(Boolean),
  });
  createMobileView({
    id: "v1-history",
    title: "历史图片",
    eyebrow: "Archive",
    footerLabel: "返回工作台",
    targets: [history].filter(Boolean),
  });
  createMobileView({
    id: "v1-events",
    title: "事件日志",
    eyebrow: "Events",
    footerLabel: "返回工作台",
    targets: [events].filter(Boolean),
  });

  const actions = document.createElement("section");
  actions.className = "mobile-action-panel mobile-v1-main-actions";
  actions.dataset.modeArea = "v1-professional";
  actions.innerHTML = `
    <div class="mobile-summary-grid">
      ${mobileEntryMarkup("v1-params", "参数", "默认参数", "mobileV1ParamsSummary")}
      ${mobileEntryMarkup("v1-material", "高级素材", "未上传素材", "mobileV1MaterialSummary")}
      ${mobileEntryMarkup("v1-history", "历史图片", "查看全部历史", "mobileV1HistorySummary")}
      ${mobileEntryMarkup("v1-revision", "继续修改", "选择结果后可用", "mobileV1RevisionSummary")}
      ${mobileEntryMarkup("account", "我的账户", "登录后查看", "mobileAccountSummary")}
      ${mobileEntryMarkup("v1-events", "事件", "暂无事件", "mobileV1EventsSummary")}
    </div>
  `;
  bindMobileEntryButtons(actions);
  studio?.insertAdjacentElement("afterend", actions);

  if (gallery) {
    gallery.classList.add("mobile-primary-results");
    actions.insertAdjacentElement("afterend", gallery);
  }
  if (tuning) tuning.remove();
}

function createMobileV2Architecture(stack) {
  if (!stack || document.querySelector(".mobile-v2-main-actions")) return;
  const caseArea = document.querySelector("#v2Tab .v2-case-area");
  const agent = document.querySelector("#v2Tab .v2-agent-area");
  const sideControls = document.querySelector("#v2Tab .v2-side-controls");
  const assetPanel = document.querySelector("#v2Tab .v2-asset-panel");
  const outputArea = document.querySelector("#v2Tab .gallery-wrap");
  const orchestrationDetail = document.querySelector("#v2Tab .v2-orchestration-detail");
  const history = document.querySelector("#v2HistoryGrid")?.closest(".panel");

  createMobileView({
    id: "v2-cases",
    title: "选模板",
    eyebrow: "",
    footerLabel: "返回工作台",
    targets: [caseArea].filter(Boolean),
  });
  createMobileView({
    id: "v2-assets",
    title: "素材与续作",
    eyebrow: "Asset Binding",
    footerLabel: "保存素材设置",
    targets: [assetPanel].filter(Boolean),
  });
  createMobileSheet({
    id: "v2-params",
    title: "参数与模板微调",
    eyebrow: "V2 Controls",
    footerLabel: "完成",
    targets: [sideControls].filter(Boolean),
  });
  createMobileView({
    id: "v2-run-detail",
    title: "生成详情",
    eyebrow: "",
    footerLabel: "返回工作台",
    targets: [orchestrationDetail].filter(Boolean),
  });
  createMobileView({
    id: "v2-history",
    title: "2.0 历史",
    eyebrow: "V2 Archive",
    footerLabel: "返回工作台",
    targets: [history].filter(Boolean),
  });

  const actions = document.createElement("section");
  actions.className = "mobile-action-panel mobile-v2-main-actions";
  actions.dataset.modeArea = "v2-professional";
  actions.innerHTML = `
    <div class="mobile-summary-grid">
      ${mobileEntryMarkup("v2-cases", "案例模板", "未选择模板", "mobileV2TemplateSummary")}
      ${mobileEntryMarkup("v2-assets", "素材/续作", "未选择", "mobileV2AssetSummary")}
      ${mobileEntryMarkup("v2-params", "参数", "1 张 · 自动画幅", "mobileV2ParamsSummary")}
      ${mobileEntryMarkup("v2-run-detail", "生成详情", "生成后可查看", "mobileV2RunSummary")}
      ${mobileEntryMarkup("v2-history", "2.0 历史", "查看全部历史", "mobileV2HistorySummary")}
      ${mobileEntryMarkup("account", "我的账户", "登录后查看", "mobileAccountSummary")}
    </div>
  `;
  bindMobileEntryButtons(actions);
  agent?.insertAdjacentElement("afterend", actions);
  createV2HomeContext(agent, actions);
  if (outputArea) {
    outputArea.classList.add("mobile-v2-home-results");
    actions.insertAdjacentElement("afterend", outputArea);
  }
}

function createMobileLabArchitecture() {
  if (document.querySelector('[data-mobile-view="lab-run-params"]')) return;
  const labPanel = document.querySelector("#rareStyleExplorerPanel");
  const actionPanel = document.querySelector("#labMobileActionPanel");
  const controlRows = Array.from(labPanel?.querySelectorAll(".lab-control-row") || []);
  const runControls = controlRows[0];
  const exploreControls = controlRows[1];
  const referenceBox = document.querySelector("#rareStyleExplorerPanel .lab-reference-box");
  const stylePanel = document.querySelector("#rareStyleExplorerPanel .lab-style-panel");
  const historyPanel = document.querySelector("#labTab .lab-history-panel");

  createMobileSheet({
    id: "lab-run-params",
    title: "生成参数",
    eyebrow: "Lab Controls",
    footerLabel: "完成",
    targets: [runControls].filter(Boolean),
  });
  createMobileSheet({
    id: "lab-explore-settings",
    title: "探索设置",
    eyebrow: "Rare Style",
    footerLabel: "完成",
    targets: [exploreControls].filter(Boolean),
  });
  createMobileView({
    id: "lab-reference",
    title: "参考图",
    eyebrow: "Reference",
    footerLabel: "保存参考图设置",
    targets: [referenceBox].filter(Boolean),
  });
  createMobileView({
    id: "lab-style-library",
    title: "风格库",
    eyebrow: "Style Library",
    footerLabel: "返回工作台",
    targets: [stylePanel].filter(Boolean),
  });
  createMobileView({
    id: "lab-history",
    title: "实验室历史",
    eyebrow: "Alchemy Lab History",
    footerLabel: "返回实验室",
    targets: [historyPanel].filter(Boolean),
  });
  if (actionPanel) bindMobileEntryButtons(actionPanel);
}

function createMobileAccountArchitecture() {
  const accountModule = document.querySelector("#accountModule");
  if (!accountModule || document.querySelector('[data-mobile-view="account"]')) return;
  createMobileView({
    id: "account",
    title: "我的账户",
    eyebrow: "Veyra Account",
    footerLabel: "返回工作台",
    targets: [accountModule],
  });
}

function createV2HomeContext(agent, actions) {
  if (!agent || document.querySelector(".mobile-v2-context-strip")) return;
  const context = document.createElement("section");
  context.className = "mobile-v2-context-strip";
  context.dataset.modeArea = "v2-professional";
  context.innerHTML = `
    <div id="mobileV2ContextSummary" class="mobile-v2-context-icons" aria-label="当前上下文"></div>
    <button id="mobileV2AssetThumb" class="mobile-v2-asset-thumb empty" data-mobile-open="v2-assets" type="button" aria-label="打开上传素材">+</button>
  `;
  actions.insertAdjacentElement("beforebegin", context);
  bindMobileEntryButtons(context);
}

function v2ContextChipMarkup({ key, label, value, state = "idle" }) {
  return `
    <span class="v2-context-chip ${escapeHtml(state)}" data-context-key="${escapeHtml(key)}">
      <span class="v2-context-dot" aria-hidden="true"></span>
      <span class="v2-context-label">${escapeHtml(label)}</span>
      <strong>${escapeHtml(value)}</strong>
    </span>
  `;
}

function v2RenderContextChips(template) {
  const roles = v2SelectedAssetRoles().map(assetRoleLabel).slice(0, 2).join("/");
  const assetCount = v2State.uploadedAssets.length;
  return [
    {
      key: "template",
      label: "模板",
      value: template ? "已锁" : "未选",
      state: template ? "ready" : "idle",
    },
    {
      key: "asset",
      label: "素材",
      value: assetCount ? `${assetCount}张` : "未传",
      state: assetCount ? "ready" : "idle",
    },
    {
      key: "count",
      label: "数量",
      value: `${els.v2CountInput?.value || "1"}张`,
      state: "ready",
    },
    {
      key: "ratio",
      label: "画幅",
      value: shortSizeLabel(v2State.selectedRatio),
      state: v2State.selectedRatio ? "ready" : "idle",
    },
    {
      key: "transform",
      label: "增强",
      value: v2PromptTransformLabel(v2PromptTransformMode(), ""),
      state: v2PromptTransformMode() === "auto" ? "idle" : "ready",
    },
    ...(assetCount && roles
      ? [
          {
            key: "role",
            label: "用途",
            value: roles,
            state: "ready",
          },
        ]
      : []),
  ]
    .map(v2ContextChipMarkup)
    .join("");
}

function shortSizeLabel(value) {
  const labels = {
    "": "默认",
    "1024x1536": "竖",
    "1024x1024": "方",
    "1536x1024": "横",
  };
  return labels[value || ""] || "自定";
}

function mobileEntryMarkup(viewId, title, summary, summaryId) {
  return `
    <button class="mobile-entry-card" data-mobile-open="${escapeHtml(viewId)}" type="button">
      <span>${escapeHtml(title)}</span>
      <strong id="${escapeHtml(summaryId)}">${escapeHtml(summary)}</strong>
    </button>
  `;
}

function bindMobileEntryButtons(root = document) {
  root.querySelectorAll("[data-mobile-open]").forEach((button) => {
    if (button.dataset.mobileBound === "true") return;
    button.dataset.mobileBound = "true";
    button.addEventListener("click", (event) => {
      if (button.tagName === "A") event.preventDefault();
      openMobileSurface(button.dataset.mobileOpen, button);
    });
  });
}

function createMobileView({ id, title, eyebrow, footerLabel, targets }) {
  if (!els.mobileViewLayer || !id || document.querySelector(`[data-mobile-view="${id}"]`)) return null;
  const view = document.createElement("section");
  view.className = "mobile-view";
  view.dataset.mobileView = id;
  view.hidden = true;
  view.innerHTML = `
    <header class="mobile-view-head">
      <button class="mobile-back-button" type="button" data-mobile-close aria-label="返回">返回</button>
      <div>
        ${eyebrow === "" ? "" : `<p class="eyebrow">${escapeHtml(eyebrow || "Mobile")}</p>`}
        <h3>${escapeHtml(title)}</h3>
      </div>
    </header>
    <div class="mobile-view-body"></div>
    <footer class="mobile-view-footer">
      <button class="button secondary full-width" type="button" data-mobile-close data-mobile-primary-close>${escapeHtml(footerLabel || "完成")}</button>
    </footer>
  `;
  const body = view.querySelector(".mobile-view-body");
  targets.filter(Boolean).forEach((target) => {
    target.classList.add("mobile-subpage-section");
    body.appendChild(target);
  });
  view.querySelectorAll("[data-mobile-close]").forEach((button) => {
    button.addEventListener("click", closeMobileSurface);
  });
  els.mobileViewLayer.appendChild(view);
  return view;
}

function createMobileSheet({ id, title, eyebrow, footerLabel, targets }) {
  if (!els.mobileSheetLayer || !id || document.querySelector(`[data-mobile-sheet="${id}"]`)) return null;
  const sheet = document.createElement("section");
  sheet.className = "mobile-sheet";
  sheet.dataset.mobileSheet = id;
  sheet.hidden = true;
  sheet.innerHTML = `
    <header class="mobile-sheet-head">
      <span class="mobile-sheet-grabber" aria-hidden="true"></span>
      <div>
        <p class="eyebrow">${escapeHtml(eyebrow || "Mobile")}</p>
        <h3>${escapeHtml(title)}</h3>
      </div>
    </header>
    <div class="mobile-sheet-body"></div>
    <footer class="mobile-sheet-footer">
      <button class="button primary full-width" type="button" data-mobile-close data-mobile-primary-close>${escapeHtml(footerLabel || "完成")}</button>
    </footer>
  `;
  const body = sheet.querySelector(".mobile-sheet-body");
  targets.filter(Boolean).forEach((target) => {
    target.classList.add("mobile-subpage-section");
    body.appendChild(target);
  });
  sheet.querySelectorAll("[data-mobile-close]").forEach((button) => {
    button.addEventListener("click", closeMobileSurface);
  });
  els.mobileSheetLayer.appendChild(sheet);
  return sheet;
}

const mobileV3ApiBase = window.ALCHEMY_V3_API_BASE || `${window.location.origin}/api/v3/creative-agent`;
const mobileV3ProjectsCacheKey = "alchemy_mobile_v3_projects_v1";
const mobileV3OutputsCacheKey = "alchemy_mobile_v3_outputs_v1";
const mobileV3OutputsSurfaceCacheKey = "alchemy_mobile_v3_outputs_surface_v1";
const mobileV3PreviewProjectIdsCacheKey = "alchemy_mobile_v3_preview_project_ids_v1";
const mobileV3CanonicalVariationModes = Object.freeze([
  "auto",
  "selection_candidates",
  "delivery_suite",
  "creative_exploration",
  "format_layout_adaptation",
]);
const MOBILE_V3_VARIATION_MODE_ALIASES = Object.freeze({
  similar_options: "selection_candidates",
  suite_expansion: "delivery_suite",
  creative_explore: "creative_exploration",
  layout_adaptation: "format_layout_adaptation",
  format_adaptation: "format_layout_adaptation",
});
const mobileV3State = {
  initialized: false,
  loaded: false,
  loading: false,
  busy: false,
  generationCount: 2,
  selectedSize: "",
  selectedMode: "auto",
  files: [],
  uploadedAssets: [],
  uploadFingerprints: {},
  projects: [],
  templates: [],
  templatesLoaded: false,
  templatesError: "",
  projectRenderLimit: mobileV3ProjectPageSize,
  projectsLoadingMore: false,
  projectsNextCursor: null,
  projectsHasMore: false,
  projectsTotal: null,
  projectsLoadError: "",
  outputs: [],
  reviewOutputs: [],
  outputError: "",
  outputsSurface: "none",
  previewProjectIds: new Set(),
  workspaceMode: "standard",
  selectedTemplate: "general_template",
  currentProject: null,
  currentJob: null,
  ecommerceSubmissionReceipt: null,
  ecommerceRecoveryEpoch: 0,
  ecommerceGenerationEpoch: 0,
  ecommerceGenerationSession: null,
  ecommerceSubmissionDiagnostic: "",
  ecommerceSubmissionErrorProjectId: "",
  projectDetailEpoch: 0,
  currentTimeline: [],
  activeGalleryProjectId: "",
  outputsLoaded: false,
  promptEdited: false,
  selectedPhotographyScene: "portrait",
  selectedPhotographyReferenceRole: "face_reference",
  selectedPhotographyMode: "single_hero",
  photographerProfiles: [],
  photographerProfilesLoaded: false,
  photographerProfilesError: "",
  selectedPhotographerProfileId: "general_photography",
  confirmedPhotographerProfileId: "",
  confirmedPhotographerProfileVersion: "",
  visualAssets: [],
  visualAssetsLoaded: false,
  visualAssetsLoading: false,
  visualAssetsError: "",
  visualAssetBusy: false,
  visualAssetSourceFiles: [],
  visualAssetSourcePreviewUrls: [],
  visualAssetPrimarySourceIndex: 0,
  activeVisualAssetId: "",
};

function setupMobileV3Adapter() {
  const tab = document.querySelector("#v3Tab");
  if (!tab || mobileV3State.initialized) return;
  mobileV3State.initialized = true;
  normalizeMobileV3HomeSurface();
  ensureMobileV3GallerySurface();
  hydrateMobileV3Caches();
  createMobileSheet({
    id: "v3-gallery",
    title: "项目图片",
    eyebrow: "V3 Project Gallery",
    footerLabel: "关闭",
    targets: [document.querySelector("#mobileV3ProjectGalleryPanel")],
  });
  createMobileView({
    id: "v3-project-detail",
    title: "项目主页",
    eyebrow: "V3 creative OS",
    footerLabel: "返回最近项目",
    targets: [document.querySelector("#mobileV3ProjectDetail")],
  });
  createMobileView({
    id: "v3-compose",
    title: "继续项目",
    eyebrow: "V3 creative OS",
    footerLabel: "返回 V3 首页",
    targets: [document.querySelector("#mobileV3ComposePanel")],
  });
  createMobileSheet({
    id: "v3-workflow",
    title: "V3 做了什么",
    eyebrow: "Workflow",
    footerLabel: "知道了",
    targets: [document.querySelector("#mobileV3WorkflowPanel")],
  });
  createMobileSheet({
    id: "v3-visual-assets",
    title: "建立和管理视觉资产",
    eyebrow: "Professional Mode",
    footerLabel: "返回基础版",
    targets: [document.querySelector("#mobileV3VisualAssetLibraryPanel")],
  });
  createMobileSheet({
    id: "v3-visual-asset-create",
    title: "新建人物资产",
    eyebrow: "People Asset",
    footerLabel: "返回基础版",
    targets: [document.querySelector("#mobileV3VisualAssetCreatePanel")],
  });
  createMobileSheet({
    id: "v3-visual-asset-detail",
    title: "资产内容",
    eyebrow: "Character Card",
    footerLabel: "返回基础版",
    targets: [document.querySelector("#mobileV3VisualAssetDetailPanel")],
  });
  [tab, els.mobileViewLayer, els.mobileSheetLayer].filter(Boolean).forEach((root) => {
    root.addEventListener("click", handleMobileV3Click);
  });
  document.querySelector("#mobileV3OpenVisualAssetLibraryBtn")?.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    openMobileV3VisualAssetLibrary(event.currentTarget);
  });
  document.querySelector("#mobileV3CreateVisualAssetShortcutBtn")?.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    openMobileV3VisualAssetCreate(event.currentTarget);
  });
  document.querySelector("#mobileV3VisualAssetRootInput")?.addEventListener("change", handleMobileV3VisualAssetSourceFiles);
  document.querySelector("#mobileV3CountInput")?.addEventListener("change", handleMobileV3CountInput);
  document.querySelector("#mobileV3ReferenceInput")?.addEventListener("change", handleMobileV3ReferenceFiles);
  document.querySelector("#mobileV3PhotographySceneInput")?.addEventListener("change", (event) => {
    setMobileV3PhotographyScene(event.target?.value || "portrait");
  });
  document.querySelector("#mobileV3PhotographyReferenceRoleInput")?.addEventListener("change", (event) => {
    mobileV3State.selectedPhotographyReferenceRole = event.target?.value || "face_reference";
    renderMobileV3PhotographyControls();
  });
  document.querySelector("#mobileV3PhotographerProfileInput")?.addEventListener("change", (event) => {
    mobileV3State.selectedPhotographerProfileId = event.target?.value || "general_photography";
    if (mobileV3State.confirmedPhotographerProfileId !== mobileV3State.selectedPhotographerProfileId) {
      mobileV3State.confirmedPhotographerProfileId = "";
      mobileV3State.confirmedPhotographerProfileVersion = "";
    }
    renderMobileV3PhotographerProfiles();
  });
  document.querySelector("#mobileV3ConfirmPhotographerProfileBtn")?.addEventListener("click", () => {
    mobileV3State.confirmedPhotographerProfileId = mobileV3State.selectedPhotographerProfileId;
    const selected = mobileV3State.photographerProfiles.find((item) => item.profile_id === mobileV3State.selectedPhotographerProfileId);
    mobileV3State.confirmedPhotographerProfileVersion = selected?.profile_version || "";
    renderMobileV3PhotographerProfiles();
  });
  [
    "#mobileV3PreservePersonIdentityInput",
    "#mobileV3PreserveProductAppearanceInput",
    "#mobileV3PreserveSceneConsistencyInput",
  ].forEach((selector) => {
    document.querySelector(selector)?.addEventListener("change", updateMobileV3ReferencePriorityStatus);
  });
  document.querySelector("#mobileV3PromptInput")?.addEventListener("input", () => {
    mobileV3State.promptEdited = true;
    updateMobileV3FullPromptButton();
  });
  document.querySelector("#mobileV3FullPromptCloseBtn")?.addEventListener("click", closeMobileV3FullPrompt);
  document.querySelector("#mobileV3FullPromptDialog")?.addEventListener("click", (event) => {
    if (event.target === event.currentTarget) closeMobileV3FullPrompt();
  });
  renderMobileV3ReferenceUploads();
  renderMobileV3WorkspaceMode();
  renderMobileV3VisualAssets();
  updateMobileV3ControlState();
}

function normalizeMobileV3HomeSurface() {
  const grid = document.querySelector(".v3-mobile-template-grid");
  if (grid) {
    if (!mobileV3State.templatesLoaded && !mobileV3State.templatesError) {
      grid.innerHTML = '<div class="v3-mobile-template-state">正在读取可用模板…</div>';
      return;
    }
    if (mobileV3State.templatesError) {
      grid.innerHTML = '<div class="v3-mobile-template-state error">模板目录暂时无法读取。为避免创建到错误类型，请刷新项目后再试。</div>';
      return;
    }
    grid.innerHTML = mobileV3TemplateCards().map((template) => {
      const canCreate = Boolean(template.project_can_create_jobs);
      const active = template.template_id === mobileV3State.selectedTemplate && canCreate;
      return `
        <button class="lab-module-card v3-mobile-template-card${active ? " active" : ""}${canCreate ? "" : " locked"}" data-mobile-v3-template="${escapeHtml(template.template_id)}" type="button" ${canCreate ? "" : "disabled"}>
          <span>${escapeHtml(template.display_name)}</span>
          <strong>${escapeHtml(canCreate ? template.short_title : "稍后开放")}</strong>
          <small>${escapeHtml(template.short_description)}</small>
        </button>
      `;
    }).join("");
  }
  setText(".v3-mobile-home-panel h3", "项目式生图");
  setText(".v3-mobile-home-panel .section-subcopy", "先选模板，再创建项目；后续每次生成都会回到同一个项目里。");
  setText(".v3-mobile-goal-field > span", "这个项目想做什么");
  setText(".v3-mobile-projects-panel h3", "最近项目");
  setText(".v3-mobile-projects-panel .section-subcopy", "按项目展示最近图片。点项目名称进入主页；点封面或“查看图片”浏览整组图片。");
  const selected = mobileV3TemplateById(mobileV3State.selectedTemplate);
  setText("#mobileV3CreateProjectBtn", selected?.template_id === "photographer_template" ? "创建摄影项目" : selected?.template_id === "ecommerce_template" ? "创建电商项目" : "创建通用创意项目");
  setText("#mobileV3RefreshBtn", "刷新项目");
  const goalInput = document.querySelector("#mobileV3GoalInput");
  if (goalInput) {
    goalInput.rows = 3;
    goalInput.placeholder = "例如：做一组清爽高级的夏季饮料宣传图，适合小红书封面";
  }
  renderMobileV3WorkspaceMode();
}

function mobileV3TemplateCards() {
  return Array.isArray(mobileV3State.templates) ? mobileV3State.templates : [];
}

function mobileV3TemplateById(templateId) {
  return mobileV3TemplateCards().find((template) => template?.template_id === templateId) || null;
}

function setMobileV3WorkspaceMode(mode) {
  mobileV3State.workspaceMode = mode === "professional" ? "professional" : "standard";
  renderMobileV3WorkspaceMode();
  renderMobileV3ProjectCards({ deferImages: true });
  if (mobileV3State.workspaceMode === "professional" && !mobileV3State.visualAssetsLoaded && !mobileV3State.visualAssetsLoading) {
    loadMobileV3VisualAssets({ silent: true, force: true }).catch(() => {});
  }
}

function mobileV3ProjectUsesProfessionalWorkspace(project) {
  const projectMetadata = project?.metadata && typeof project.metadata === "object" ? project.metadata : {};
  const summaryMetadata = project?.memory_summary?.metadata && typeof project.memory_summary.metadata === "object"
    ? project.memory_summary.metadata
    : {};
  const workspace = String(projectMetadata.v3_workspace ?? summaryMetadata.v3_workspace ?? "").trim().toLowerCase();
  return workspace === "professional";
}

function mobileV3ProjectCountLabel(visibleCount) {
  const loadedCount = Array.isArray(mobileV3State.projects) ? mobileV3State.projects.length : 0;
  const serverTotal = Number(mobileV3State.projectsTotal);
  if (!mobileV3State.projectsHasMore) return `${visibleCount} 个项目`;
  if (Number.isFinite(serverTotal) && serverTotal > loadedCount) {
    return `${visibleCount} 个项目 · 已载入 ${loadedCount}/${Math.floor(serverTotal)}`;
  }
  return `${visibleCount} 个项目 · 还有更多`;
}

function renderMobileV3WorkspaceMode() {
  globalThis.AlchemyReceipts?.renderOriginals?.();
  const professional = mobileV3State.workspaceMode === "professional";
  document.body.dataset.mobileV3Workspace = professional ? "professional" : "standard";
  const panel = document.querySelector("#mobileV3ProfessionalAssetPanel");
  if (panel) panel.hidden = !professional;
  setText(".v3-mobile-home-panel h3", professional ? "专业项目工作区" : "项目式生图");
  setText(
    ".v3-mobile-home-panel .section-subcopy",
    professional
      ? "先建立或选择视觉资产，再创建专业项目；不会因为人物关键词自动切换。"
      : "先选模板，再创建项目；后续每次生成都会回到同一个项目里。",
  );
  const selected = mobileV3TemplateById(mobileV3State.selectedTemplate);
  const label = selected?.template_id === "photographer_template" ? "创建摄影项目" : selected?.template_id === "ecommerce_template" ? "创建电商项目" : "创建通用创意项目";
  setText("#mobileV3CreateProjectBtn", professional ? `${label}（专业版）` : label);
  renderMobileV3VisualAssetSummary();
}

function mobileV3VisibleVisualAssets() {
  return (Array.isArray(mobileV3State.visualAssets) ? mobileV3State.visualAssets : []).filter((asset) => asset?.lifecycle_status !== "archived");
}

function mobileV3VisualAssetIsActive(asset) {
  return Boolean(asset?.available_for_projects && asset?.lifecycle_status === "active" && asset?.active_version_id);
}

function mobileV3CharacterCard(asset) {
  return asset?.character_card || asset?.latest_preparation?.character_card || null;
}

function mobileV3CharacterCardModuleStatus(card, module) {
  const statusFields = {
    face_identity: card?.face_identity_status,
    expression_set: card?.expression_set_status,
    body_silhouette: card?.body_silhouette_status,
  };
  return String(statusFields[module] || "empty");
}

function mobileV3CharacterCardProofVerified(record) {
  if (!record || typeof record !== "object") return false;
  return Boolean(
    record.activation_eligible === true
      || record.formal_completion_verified === true
      || record.formal_slot_receipt_verified === true
      || record.formal_verified === true
  );
}

function mobileV3CharacterCardModuleProof(card, module) {
  return {
    activation_eligible: card?.[`${module}_activation_eligible`],
    formal_completion_verified: card?.[`${module}_formal_completion_verified`],
    formal_slot_receipt_verified: card?.[`${module}_formal_slot_receipt_verified`],
    formal_verified: card?.[`${module}_formal_verified`],
  };
}

const mobileV3CharacterCardPreviewSlots = [
  ["face.front", "正面", "Face"],
  ["face.front_three_quarter", "左45°", "Face"],
  ["face.profile", "90°侧面", "Face"],
  ["face.reverse_three_quarter", "右45°", "Face"],
  ["face.rear_head", "后脑/背面", "Face"],
  ["expression.laugh", "笑", "Expression"],
  ["expression.anger", "怒", "Expression"],
  ["expression.sad", "悲", "Expression"],
  ["body.front_full", "全身正面", "Body"],
  ["body.side_full", "全身侧面", "Body"],
  ["body.rear_full", "全身背面", "Body"],
];

function mobileV3CharacterCardPreviewItems(card) {
  const slots = card?.slots && typeof card.slots === "object" ? card.slots : {};
  return mobileV3CharacterCardPreviewSlots
    .map(([slotKey, label, moduleLabel]) => {
      const slot = slots[slotKey];
      const previewUrl = mobileV3MediaUrl(slot?.preview_url || "");
      const downloadUrl = mobileV3MediaUrl(slot?.download_url || slot?.preview_url || "");
      if (!slot?.available || !previewUrl) return null;
      return {
        slotKey,
        label,
        moduleLabel,
        previewUrl,
        downloadUrl,
        stateLabel: mobileV3CharacterCardStateLabel(slot?.state || "active", slot?.formal_slot_receipt || {}),
      };
    })
    .filter(Boolean);
}

function mobileV3CharacterCardPreviewGridMarkup(items) {
  if (!items.length) {
    return `<p class="v3-mobile-character-card-preview-empty">角色卡图片完成后会在这里显示缩略图。</p>`;
  }
  return `
    <div class="v3-mobile-character-card-preview-grid" aria-label="标准人物卡图片预览">
      ${items.map((item, index) => `
        <button class="v3-mobile-character-card-thumb" type="button" data-mobile-v3-character-card-preview="${index}" aria-label="放大查看${escapeHtml(item.label)}">
          <img alt="${escapeHtml(item.label)}缩略图" loading="lazy" decoding="async" />
          <span>${escapeHtml(item.label)}</span>
        </button>
      `).join("")}
    </div>
  `;
}

function openMobileV3CharacterCardPreview(index) {
  const asset = mobileV3VisibleVisualAssets().find((item) => item.visual_asset_id === mobileV3State.activeVisualAssetId);
  const item = mobileV3CharacterCardPreviewItems(mobileV3CharacterCard(asset))[index];
  if (!item) return;
  openImageLightbox({
    id: `character-card-${index + 1}`,
    title: item.label,
    url: item.downloadUrl || item.previewUrl,
    downloadUrl: item.downloadUrl || item.previewUrl,
    thumbnailUrl: item.previewUrl,
    previewUrl: item.previewUrl,
    format: "png",
    meta: `${item.moduleLabel} · ${item.stateLabel}`,
    promptText: "",
  });
}

function mobileV3VisualAssetLabel(asset) {
  if (mobileV3VisualAssetIsActive(asset)) return "已启用，可用于项目";
  const card = mobileV3CharacterCard(asset);
  const statuses = ["face_identity", "expression_set", "body_silhouette"].map((module) => mobileV3CharacterCardModuleStatus(card, module));
  if (statuses.includes("reviewing")) return "等待确认启用";
  if (statuses.some((status) => ["preparing", "partial", "stale"].includes(status))) return "部分完成，可继续";
  if (asset?.lifecycle_status === "blocked" || statuses.includes("blocked")) return "需要重新处理";
  return "已保存，待建立角色卡";
}

function renderMobileV3VisualAssetSummary() {
  const node = document.querySelector("#mobileV3VisualAssetSummary");
  if (!node) return;
  if (mobileV3State.visualAssetsLoading) {
    node.textContent = "正在读取视觉资产库。";
    return;
  }
  if (mobileV3State.visualAssetsError) {
    node.textContent = "视觉资产库暂时不可用，请打开后刷新；已有项目不会自动改用普通版。";
    return;
  }
  const visible = mobileV3VisibleVisualAssets();
  const active = visible.filter(mobileV3VisualAssetIsActive).length;
  node.textContent = visible.length
    ? `已有 ${visible.length} 个当前人物资产，其中 ${active} 个已启用。上传源图不等于启用。`
    : "还没有视觉资产。可以先新建人物资产，完成角色卡并确认后再用于专业项目。";
}

function renderMobileV3VisualAssets() {
  renderMobileV3VisualAssetSummary();
  const notice = document.querySelector("#mobileV3VisualAssetNotice");
  const list = document.querySelector("#mobileV3VisualAssetList");
  if (notice) {
    notice.textContent = mobileV3State.visualAssetsLoading
      ? "正在读取视觉资产库。"
      : mobileV3State.visualAssetsError
        ? `暂时无法读取：${mobileV3State.visualAssetsError}`
        : "上传源图只是保存素材；完成角色卡并确认后才可用于专业项目。";
  }
  if (!list) return;
  const visible = mobileV3VisibleVisualAssets();
  list.innerHTML = "";
  list.classList.toggle("empty-v2-list", !visible.length);
  if (!visible.length) {
    list.textContent = mobileV3State.visualAssetsLoading ? "正在读取视觉资产。" : "还没有视觉资产。";
    return;
  }
  visible.forEach((asset) => {
    const card = document.createElement("article");
    card.className = `v3-mobile-visual-asset-card${mobileV3VisualAssetIsActive(asset) ? " active" : ""}`;
    card.innerHTML = `
      <div>
        <span>人物资产</span>
        <strong>${escapeHtml(asset.display_name || "未命名人物资产")}</strong>
        <small>${escapeHtml(mobileV3VisualAssetLabel(asset))}</small>
      </div>
      <button class="button compact secondary" type="button" data-mobile-v3-visual-asset-open="${escapeHtml(asset.visual_asset_id || "")}">查看资产内容</button>
    `;
    card.querySelector("[data-mobile-v3-visual-asset-open]")?.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      openMobileV3VisualAssetDetail(event.currentTarget.dataset.mobileV3VisualAssetOpen || "");
    });
    list.appendChild(card);
  });
}

async function loadMobileV3VisualAssets({ silent = true, force = false } = {}) {
  if (mobileV3State.visualAssetsLoading || (mobileV3State.visualAssetsLoaded && !force)) return mobileV3State.visualAssets;
  mobileV3State.visualAssetsLoading = true;
  mobileV3State.visualAssetsError = "";
  renderMobileV3VisualAssets();
  try {
    const payload = await mobileV3Request("/visual-assets");
    mobileV3State.visualAssets = Array.isArray(payload?.visual_assets) ? payload.visual_assets : [];
    mobileV3State.visualAssetsLoaded = true;
  } catch (error) {
    mobileV3State.visualAssetsError = friendlyError(error);
    if (!silent) updateMobileV3Status(`视觉资产读取失败：${mobileV3State.visualAssetsError}`);
  } finally {
    mobileV3State.visualAssetsLoading = false;
    renderMobileV3VisualAssets();
  }
  return mobileV3State.visualAssets;
}

function openMobileV3VisualAssetLibrary(opener = null) {
  if (mobileV3State.workspaceMode !== "professional") return;
  loadMobileV3VisualAssets({ silent: true, force: true }).catch(() => {});
  openMobileSurface("v3-visual-assets", opener || document.querySelector("#mobileV3OpenVisualAssetLibraryBtn"));
}

function openMobileV3VisualAssetCreate(opener = null) {
  if (mobileV3State.workspaceMode !== "professional") return;
  setMobileV3VisualAssetCreateFeedback("");
  renderMobileV3VisualAssetSourceFiles();
  openMobileSurface("v3-visual-asset-create", opener || document.querySelector("#mobileV3CreateVisualAssetShortcutBtn"));
}

function openMobileV3VisualAssetDetail(visualAssetId) {
  if (mobileV3State.workspaceMode !== "professional") return;
  const asset = mobileV3VisibleVisualAssets().find((item) => item.visual_asset_id === visualAssetId);
  const detail = document.querySelector("#mobileV3VisualAssetDetail");
  if (!asset || !detail) {
    updateMobileV3Status("没有找到这个人物资产，请刷新资产库后重试。");
    return;
  }
  mobileV3State.activeVisualAssetId = visualAssetId;
  const card = mobileV3CharacterCard(asset);
  const previewItems = mobileV3CharacterCardPreviewItems(card);
  const rows = [
    ["人物脸部基础", mobileV3CharacterCardModuleStatus(card, "face_identity")],
    ["表情包", mobileV3CharacterCardModuleStatus(card, "expression_set")],
    ["身体轮廓", mobileV3CharacterCardModuleStatus(card, "body_silhouette")],
  ];
  detail.innerHTML = `
    <article class="v3-mobile-visual-asset-detail-card">
      <span>人物资产</span>
      <strong>${escapeHtml(asset.display_name || "未命名人物资产")}</strong>
      <small>${escapeHtml(mobileV3VisualAssetLabel(asset))}</small>
      <section class="v3-mobile-character-card-preview">
        <div>
          <span>标准人物卡</span>
          <small>点开缩略图可以放大查看。</small>
        </div>
        ${mobileV3CharacterCardPreviewGridMarkup(previewItems)}
      </section>
      <div class="v3-mobile-visual-asset-module-list">
        ${rows.map(([label, state], index) => {
          const module = ["face_identity", "expression_set", "body_silhouette"][index];
          const proof = mobileV3CharacterCardModuleProof(card, module);
          return `<p><strong>${escapeHtml(label)}</strong><span>${escapeHtml(mobileV3CharacterCardStateLabel(state, proof))}</span>${mobileV3CharacterCardModuleAction(asset, module, state, proof)}</p>`;
        }).join("")}
      </div>
      <p>这些按钮调用正式共享角色卡流程；上传源图仍不等于启用。</p>
    </article>
  `;
  detail.querySelectorAll(".v3-mobile-character-card-thumb img").forEach((image, index) => {
    bindImageWithFallback(image, [previewItems[index]?.previewUrl], { emptyAlt: image.alt });
  });
  detail.querySelectorAll("[data-mobile-v3-character-card-preview]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      openMobileV3CharacterCardPreview(Number(event.currentTarget.dataset.mobileV3CharacterCardPreview || 0));
    });
  });
  openMobileSurface("v3-visual-asset-detail", document.querySelector("#mobileV3VisualAssetList"));
}

function mobileV3CharacterCardModuleAction(asset, module, state, proofRecord = null) {
  if (mobileV3State.visualAssetBusy) return "";
  const card = mobileV3CharacterCard(asset);
  const faceActive = mobileV3CharacterCardModuleStatus(card, "face_identity") === "active";
  const blockedByPrerequisite = (module === "expression_set" || module === "body_silhouette") && !faceActive;
  if (state === "active" || mobileV3CharacterCardProofVerified(proofRecord)) return "<em>已完成</em>";
  if (state === "reviewing" || state === "winner_selected") {
    return `<button class="button compact primary" type="button" data-mobile-v3-visual-asset-activate-module="${escapeHtml(module)}">确认启用</button>`;
  }
  const label = state === "blocked" || state === "partial" || state === "stale" ? "继续处理" : "开始";
  const disabled = blockedByPrerequisite ? "disabled" : "";
  return `<button class="button compact secondary" type="button" data-mobile-v3-visual-asset-prepare-module="${escapeHtml(module)}" ${disabled}>${label}</button>`;
}

async function prepareMobileV3VisualAssetModule(module) {
  const assetId = mobileV3State.activeVisualAssetId;
  if (!assetId || mobileV3State.visualAssetBusy) return;
  mobileV3State.visualAssetBusy = true;
  updateMobileV3Status("正在提交角色卡处理，请不要重复点击。");
  try {
    const body = { stage: module };
    if (module === "body_silhouette") body.source_class = "brain_inferred";
    await mobileV3Request(`/visual-assets/${encodeURIComponent(assetId)}/character-card/prepare`, { method: "POST", body });
    await loadMobileV3VisualAssets({ silent: true, force: true });
    updateMobileV3Status("角色卡流程已返回，请查看资产内容。");
    openMobileV3VisualAssetDetail(assetId);
  } catch (error) {
    updateMobileV3Status(`角色卡处理失败：${friendlyError(error)}`);
  } finally {
    mobileV3State.visualAssetBusy = false;
  }
}

async function activateMobileV3VisualAssetModule(module) {
  const assetId = mobileV3State.activeVisualAssetId;
  if (!assetId || mobileV3State.visualAssetBusy) return;
  const confirmationText = "确认启用这一部分角色卡吗？启用后，专业项目会按这个版本读取。";
  const ok = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!ok) return;
  mobileV3State.visualAssetBusy = true;
  updateMobileV3Status("正在确认启用。");
  try {
    await mobileV3Request(`/visual-assets/${encodeURIComponent(assetId)}/character-card/activate`, {
      method: "POST",
      body: { module, confirm_activation: true },
    });
    await loadMobileV3VisualAssets({ silent: true, force: true });
    updateMobileV3Status("这一部分已启用。");
    openMobileV3VisualAssetDetail(assetId);
  } catch (error) {
    updateMobileV3Status(`确认启用失败：${friendlyError(error)}`);
  } finally {
    mobileV3State.visualAssetBusy = false;
  }
}

function mobileV3CharacterCardStateLabel(state, proofRecord = null) {
  if (String(state || "empty") === "winner_selected") {
    return mobileV3CharacterCardProofVerified(proofRecord) ? "已完成" : "待确认";
  }
  const labels = {
    empty: "空位",
    preparing: "正在生成",
    reviewing: "待确认",
    active: "已完成",
    partial: "部分完成",
    blocked: "需处理",
    stale: "需更新",
  };
  return labels[String(state || "empty")] || "待处理";
}

function isMobileV3VisualAssetImageFile(file) {
  const mediaType = String(file?.type || "").toLowerCase();
  const filename = String(file?.name || "").toLowerCase();
  return /^(image\/(png|jpeg|webp))$/.test(mediaType) || /\.(png|jpe?g|webp)$/.test(filename);
}

function setMobileV3VisualAssetCreateFeedback(message) {
  const node = document.querySelector("#mobileV3VisualAssetCreateFeedback");
  if (!node) return;
  node.textContent = String(message || "").trim();
  node.hidden = !node.textContent;
}

function handleMobileV3VisualAssetSourceFiles(event) {
  const selected = Array.from(event?.target?.files || []).filter(isMobileV3VisualAssetImageFile);
  if (event?.target) event.target.value = "";
  if (!selected.length) {
    setMobileV3VisualAssetCreateFeedback("请选择 PNG、JPG 或 WebP 人物图片。");
    return;
  }
  const combined = [...mobileV3State.visualAssetSourceFiles, ...selected];
  if (combined.length > 2) {
    setMobileV3VisualAssetCreateFeedback("一个人物资产最多使用 2 张源图：主原型和一张补充参考。");
    return;
  }
  mobileV3State.visualAssetSourcePreviewUrls.forEach((url) => URL.revokeObjectURL(url));
  mobileV3State.visualAssetSourceFiles = combined;
  mobileV3State.visualAssetSourcePreviewUrls = combined.map((file) => URL.createObjectURL(file));
  renderMobileV3VisualAssetSourceFiles();
}

function renderMobileV3VisualAssetSourceFiles() {
  const list = document.querySelector("#mobileV3VisualAssetSourceList");
  const summary = document.querySelector("#mobileV3VisualAssetSourceSummary");
  const files = mobileV3State.visualAssetSourceFiles;
  if (summary) summary.textContent = files.length ? `已选 ${files.length} 张人物源图。` : "可选 1–2 张：先选主原型。";
  if (!list) return;
  list.innerHTML = "";
  list.classList.toggle("is-empty", !files.length);
  if (!files.length) {
    list.textContent = "尚未选择人物源图";
    return;
  }
  files.forEach((file, index) => {
    const row = document.createElement("div");
    row.className = "v3-mobile-upload-row";
    row.innerHTML = `<strong>${escapeHtml(file.name || `人物源图 ${index + 1}`)}</strong><small>${index === 0 ? "主原型" : "补充参考"}</small>`;
    list.appendChild(row);
  });
}

async function uploadMobileV3VisualAssetRoot(file) {
  const created = await mobileV3Request("/uploads", {
    method: "POST",
    body: {
      filename: file.name || "visual-asset-root.png",
      mime_type: file.type || "image/png",
      size_bytes: file.size || 0,
      role: "face_reference",
      metadata: { frontend_surface: "mobile_v3_visual_asset_library" },
    },
  });
  await request(created.upload_url || `${mobileV3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/content`, {
    method: "PUT",
    body: { content_base64: await fileToBase64(file), mime_type: file.type || created.mime_type || "image/png" },
  });
  return mobileV3Request(`/uploads/${encodeURIComponent(created.asset_id)}/complete`, { method: "POST" });
}

async function createMobileV3VisualAsset() {
  if (mobileV3State.visualAssetBusy) return;
  const displayName = String(document.querySelector("#mobileV3VisualAssetNameInput")?.value || "").trim();
  const preparationIntent = String(document.querySelector("#mobileV3VisualAssetIntentInput")?.value || "").trim();
  const consent = Boolean(document.querySelector("#mobileV3VisualAssetConsentInput")?.checked);
  const files = mobileV3State.visualAssetSourceFiles;
  const missing = [];
  if (!displayName) missing.push("资产名称");
  if (!files.length) missing.push("人物源图");
  if (!preparationIntent) missing.push("建模说明");
  if (!consent) missing.push("使用授权确认");
  if (missing.length) {
    setMobileV3VisualAssetCreateFeedback(`还需完成：${missing.join("、")}。`);
    return;
  }
  mobileV3State.visualAssetBusy = true;
  setMobileV3VisualAssetCreateFeedback("正在保存源图，请不要重复点击。");
  try {
    const readySources = [];
    for (const file of files) {
      const ready = await uploadMobileV3VisualAssetRoot(file);
      if (!ready?.asset_id) throw new Error("人物源图没有保存成功。");
      readySources.push(ready);
    }
    await mobileV3Request("/visual-assets", {
      method: "POST",
      body: {
        display_name: displayName,
        asset_type: "people",
        root_source_asset_id: readySources[0].asset_id,
        supplementary_source_asset_ids: readySources.slice(1).map((item) => item.asset_id),
        consent_reference: "user_confirmed_visual_asset_use",
        preparation_intent: preparationIntent,
      },
    });
    document.querySelector("#mobileV3VisualAssetNameInput").value = "";
    document.querySelector("#mobileV3VisualAssetIntentInput").value = "";
    document.querySelector("#mobileV3VisualAssetConsentInput").checked = false;
    mobileV3State.visualAssetSourcePreviewUrls.forEach((url) => URL.revokeObjectURL(url));
    mobileV3State.visualAssetSourceFiles = [];
    mobileV3State.visualAssetSourcePreviewUrls = [];
    renderMobileV3VisualAssetSourceFiles();
    await loadMobileV3VisualAssets({ silent: true, force: true });
    updateMobileV3Status("人物资产已保存。下一步请在资产内容中继续角色卡流程并确认启用。");
    closeMobileSurface({ silent: true, fromHistory: true, preserveV3Workspace: true });
    openMobileV3VisualAssetLibrary();
  } catch (error) {
    setMobileV3VisualAssetCreateFeedback(`保存失败：${friendlyError(error)}`);
  } finally {
    mobileV3State.visualAssetBusy = false;
  }
}


function ensureMobileV3GallerySurface() {
  if (document.querySelector("#mobileV3ProjectGalleryPanel")) return;
  const panel = document.createElement("section");
  panel.id = "mobileV3ProjectGalleryPanel";
  panel.className = "panel flow-section v3-mobile-gallery-panel";
  panel.innerHTML = `
    <div class="v3-mobile-gallery-summary">
      <strong id="mobileV3GalleryTitle">项目图片</strong>
      <span id="mobileV3GalleryCount">0 张</span>
    </div>
    <p id="mobileV3GalleryGoal" class="section-subcopy">这个项目生成过的图片会显示在这里。</p>
    <div id="mobileV3GalleryGrid" class="v3-mobile-gallery-grid empty-v2-list" aria-live="polite"></div>
    <button id="mobileV3OpenProjectBtn" class="button primary full-width" type="button">进入项目主页</button>
  `;
  document.querySelector("#v3Tab .v3-mobile-workbench")?.appendChild(panel);
}

async function mobileV3Request(path, options = {}) {
  return await request(`${mobileV3ApiBase}${path}`, options);
}

function mobileV3CacheOwnerId(account = veyraState.account) {
  const user = veyraAccountUser(account);
  const value = Number(user?.user_id ?? user?.id);
  return Number.isInteger(value) && value > 0 ? String(value) : "";
}

function mobileV3CacheStorageKey(baseKey) {
  const ownerId = mobileV3CacheOwnerId();
  if (ownerId) return `${baseKey}:account:${ownerId}`;
  if (getVeyraToken()) return "";
  return baseKey;
}

function clearMobileV3Caches() {
  try {
    const keys = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (!key) continue;
      if (
        key === mobileV3ProjectsCacheKey
        || key === mobileV3OutputsCacheKey
        || key === mobileV3OutputsSurfaceCacheKey
        || key === mobileV3PreviewProjectIdsCacheKey
        || key.startsWith(`${mobileV3ProjectsCacheKey}:account:`)
        || key.startsWith(`${mobileV3OutputsCacheKey}:account:`)
        || key.startsWith(`${mobileV3OutputsSurfaceCacheKey}:account:`)
        || key.startsWith(`${mobileV3PreviewProjectIdsCacheKey}:account:`)
      ) {
        keys.push(key);
      }
    }
    keys.forEach((key) => window.localStorage.removeItem(key));
  } catch (_error) {
    // The server response remains authoritative when browser storage is unavailable.
  }
}

function hydrateMobileV3Caches() {
  try {
    const projectsKey = mobileV3CacheStorageKey(mobileV3ProjectsCacheKey);
    const outputsKey = mobileV3CacheStorageKey(mobileV3OutputsCacheKey);
    const outputsSurfaceKey = mobileV3CacheStorageKey(mobileV3OutputsSurfaceCacheKey);
    const previewProjectIdsKey = mobileV3CacheStorageKey(mobileV3PreviewProjectIdsCacheKey);
    if (!projectsKey && !outputsKey && !outputsSurfaceKey && !previewProjectIdsKey) return;
    const projects = JSON.parse(window.localStorage.getItem(projectsKey) || "[]");
    const outputs = JSON.parse(window.localStorage.getItem(outputsKey) || "[]");
    const outputsSurface = String(window.localStorage.getItem(outputsSurfaceKey) || "").trim();
    const previewProjectIds = JSON.parse(window.localStorage.getItem(previewProjectIdsKey) || "[]");
    if (Array.isArray(projects) && projects.length) {
      mobileV3State.projects = projects;
    }
    if (Array.isArray(outputs) && outputs.length) {
      mobileV3State.outputs = outputs;
      mobileV3State.outputsLoaded = true;
      mobileV3State.outputsSurface = outputsSurface === "home_preview" ? "home_preview" : "full";
      mobileV3State.previewProjectIds = outputsSurface === "home_preview" && Array.isArray(previewProjectIds)
        ? new Set(previewProjectIds.map((item) => String(item || "")).filter(Boolean))
        : new Set();
    }
    if (mobileV3State.projects.length) {
      renderMobileV3ProjectCards();
      updateMobileV3Status(mobileV3ProjectCountLabel(mobileV3VisibleProjects().length));
    }
  } catch (_error) {
  }
}

function persistMobileV3Caches() {
  try {
    const projectsKey = mobileV3CacheStorageKey(mobileV3ProjectsCacheKey);
    const outputsKey = mobileV3CacheStorageKey(mobileV3OutputsCacheKey);
    const outputsSurfaceKey = mobileV3CacheStorageKey(mobileV3OutputsSurfaceCacheKey);
    const previewProjectIdsKey = mobileV3CacheStorageKey(mobileV3PreviewProjectIdsCacheKey);
    if (!projectsKey || !outputsKey || !outputsSurfaceKey || !previewProjectIdsKey) return;
    window.localStorage.setItem(projectsKey, JSON.stringify((mobileV3State.projects || []).slice(0, mobileV3ProjectCacheLimit)));
    window.localStorage.setItem(outputsKey, JSON.stringify((mobileV3State.outputs || []).slice(0, 80)));
    window.localStorage.setItem(outputsSurfaceKey, mobileV3State.outputsSurface || "none");
    window.localStorage.setItem(previewProjectIdsKey, JSON.stringify([...mobileV3State.previewProjectIds]));
  } catch (_error) {
  }
}

function appendMobileV3ProjectItems(existingItems, incomingItems) {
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

function mergeMobileV3ProjectItems(primaryItems, fallbackItems) {
  const fallbackById = new Map(
    (Array.isArray(fallbackItems) ? fallbackItems : [])
      .filter((item) => item?.project_id)
      .map((item) => [String(item.project_id), item]),
  );
  return (Array.isArray(primaryItems) ? primaryItems : [])
    .filter((item) => item?.project_id)
    .map((item) => {
      const cached = fallbackById.get(String(item.project_id)) || {};
      const merged = { ...cached, ...item };
      const cachedThumbnails = Array.isArray(cached.latest_thumbnail_urls)
        ? cached.latest_thumbnail_urls.filter(Boolean)
        : [];
      const incomingThumbnails = Array.isArray(item.latest_thumbnail_urls)
        ? item.latest_thumbnail_urls.filter(Boolean)
        : [];
      if (!incomingThumbnails.length && cachedThumbnails.length) {
        merged.latest_thumbnail_urls = cachedThumbnails;
      }
      if (cached.visible_output_count_known === true && item.visible_output_count_known !== true) {
        merged.visible_output_count = cached.visible_output_count;
        merged.visible_output_count_known = true;
      }
      if (cached.history_output_count_known === true && item.history_output_count_known !== true) {
        merged.history_output_count = cached.history_output_count;
        merged.history_output_count_known = true;
      }
      if (cached.review_output_count_known === true && item.review_output_count_known !== true) {
        merged.review_output_count = cached.review_output_count;
        merged.review_output_count_known = true;
      }
      const cachedReviewThumbnails = Array.isArray(cached.latest_review_thumbnail_urls)
        ? cached.latest_review_thumbnail_urls.filter(Boolean)
        : [];
      const incomingReviewThumbnails = Array.isArray(item.latest_review_thumbnail_urls)
        ? item.latest_review_thumbnail_urls.filter(Boolean)
        : [];
      if (!incomingReviewThumbnails.length && cachedReviewThumbnails.length) {
        merged.latest_review_thumbnail_urls = cachedReviewThumbnails;
      }
      return merged;
    });
}

const mobileV3HomePreviewsPending = new Set();
let mobileV3HomeCountReads = Promise.resolve();

function queueMobileV3HomeProjectCounts(projectIds, token) {
  scheduleIdleTask(() => {
    mobileV3HomeCountReads = mobileV3HomeCountReads.then(async () => {
      for (let start = 0; start < projectIds.length; start += 2) {
        if (token !== getVeyraToken() || activePanelName() !== "v3") return;
        const batch = projectIds.slice(start, start + 2);
        const projects = mobileV3State.projects.filter((project) => batch.includes(project.project_id)
          && !mobileV3HomePreviewsPending.has(project.project_id)
          && !(mobileV3ProjectVisibleOutputCountKnown(project) && mobileV3ProjectHistoryOutputCountKnown(project)
            && mobileV3ProjectReviewOutputCountKnown(project)));
        if (!projects.length) continue;
        const ids = projects.map((project) => project.project_id);
        const path = `/project-outputs?limit=${ids.length}&compact=true&surface=home_preview&project_ids=${encodeURIComponent(ids.join(","))}`;
        const payload = await withRequestDeadline((signal) => mobileV3Request(path, { signal, priority: "low" })).catch(() => null);
        if (!payload || token !== getVeyraToken()) continue;
        const unchanged = new Set(mobileV3State.projects.filter((project) => projects.includes(project)).map((project) => project.project_id));
        const scopedCounts = (counts) => Object.fromEntries(Object.entries(counts || {}).filter(([id]) => unchanged.has(id)));
        syncMobileV3HomeProjectCounts(scopedCounts(payload.project_output_counts));
        syncMobileV3HomeProjectHistoryCounts(scopedCounts(payload.project_history_counts));
        syncMobileV3HomeProjectReviewCounts(scopedCounts(payload.project_review_counts));

        const groups = new Map(mobileV3ProjectGroupsFromProjects().map((group) => [group.projectId, group]));
        for (const card of document.querySelectorAll("#mobileV3ProjectGrid article[data-mobile-v3-project-id]")) {
          const id = card.dataset.mobileV3ProjectId;
          const label = card.querySelector("[data-v3-home-image-count]");
          if (label && unchanged.has(id) && groups.has(id)) label.textContent = mobileV3ProjectImageCountLabel(groups.get(id));
        }
      }
    }).catch(() => {});
  });
}

async function loadMobileV3HomePreviews(projectIds) {
  const ids = [...new Set(projectIds)].filter((id) => id && !mobileV3HomePreviewsPending.has(id));
  if (!ids.length) return;
  const token = getVeyraToken();
  const ownsRead = () => token === getVeyraToken();
  ids.forEach((id) => mobileV3HomePreviewsPending.add(id));
  const readBatch = async (batch) => {
    try {
      await loadMobileV3HomePreviewBatch(batch, ownsRead);
    } catch (error) {
      if (!ownsRead()) return;
      if (batch.length > 1 && v3TransientReadError(error)) {
        for (const id of batch) {
          if (ownsRead()) await readBatch([id]);
        }
      } else {
        markMobileV3HomePreviewStale(batch);
        mobileV3State.outputError = friendlyError(error);
        renderMobileV3ProjectCards();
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
    ids.forEach((id) => mobileV3HomePreviewsPending.delete(id));
  }
  if (ownsRead()) queueMobileV3HomeProjectCounts(ids, token);
}

async function loadMobileV3HomePreviewBatch(projectIds, ownsRead) {
  const payload = await mobileV3RequestWithTimeout(
    `/project-outputs?limit=${projectIds.length}&compact=true&surface=home_preview&project_ids=${encodeURIComponent(projectIds.join(","))}&cover_only=true`,
    mobileV3HomePreviewRequestTimeoutMs,
  );
  if (!ownsRead()) return;
  const incoming = Array.isArray(payload?.items) ? payload.items : [];
  const historyItems = Array.isArray(payload?.history_items) ? payload.history_items : [];
  const displayItems = [...incoming, ...historyItems];
  const detailId = document.body.dataset.mobileActiveSurface?.startsWith("v3-")
    ? mobileV3State.currentProject?.project_id
    : null;
  const covered = new Set(projectIds.filter((id) => id !== detailId));
  const belongsToBatch = (item) => covered.has(item?.project_id || item?.metadata?.project_id);
  mobileV3State.outputError = "";
  mobileV3State.outputsLoaded = true;
  mobileV3State.outputsSurface = "home_preview";
  mobileV3State.outputs = [
    ...mobileV3State.outputs.filter((item) => !belongsToBatch(item)),
    ...displayItems.filter(belongsToBatch),
  ];
  covered.forEach((id) => mobileV3State.previewProjectIds.add(id));
  syncMobileV3HomeProjectProjection({
    projectIds,
    formalCounts: payload?.project_output_counts,
    historyCounts: payload?.project_history_counts,
    reviewCounts: payload?.project_review_counts,
    displayItems,
    reviewPreviewItems: payload?.project_review_preview_items,
  });
  persistMobileV3Caches();
  renderMobileV3ProjectCards();
}

function resumeMobileV3HomePreviews() {
  if (!mobileV3State.loaded || document.body.dataset.mobileActiveSurface) return;
  // The workspace transition can leave placeholders even with a known cover URL.
  renderMobileV3ProjectCards();
  const staleIds = mobileV3ProjectGroupsFromProjects()
    .slice(0, mobileV3State.projectRenderLimit)
    .filter((group) => group.project.home_preview_stale === true
      || (group.count > 0 && !mobileV3HomeThumbUrl(group.latestItem)))
    .map((group) => group.projectId);
  if (staleIds.length) void loadMobileV3HomePreviews(staleIds);
}

function syncMobileV3HomeProjectCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(mobileV3State.projects)) return;
  let changed = false;
  mobileV3State.projects = mobileV3State.projects.map((project) => {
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
  if (changed) persistMobileV3Caches();
}

function syncMobileV3HomeProjectHistoryCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(mobileV3State.projects)) return;
  let changed = false;
  mobileV3State.projects = mobileV3State.projects.map((project) => {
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
  if (changed) persistMobileV3Caches();
}

function syncMobileV3HomeProjectReviewCounts(counts) {
  if (!counts || typeof counts !== "object" || !Array.isArray(mobileV3State.projects)) return;
  let changed = false;
  mobileV3State.projects = mobileV3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || !Object.prototype.hasOwnProperty.call(counts, projectId)) return project;
    const value = Number(counts[projectId]);
    if (!Number.isFinite(value) || value < 0) return project;
    changed = true;
    return {
      ...project,
      review_output_count: Math.floor(value),
      review_output_count_known: true,
      // The response evaluated this project.  Drop stale review artwork;
      // the cover sync below will attach the current safe pointer if any.
      latest_review_thumbnail_urls: [],
    };
  });
  if (changed) persistMobileV3Caches();
}

function syncMobileV3HomeProjectReviewCovers(items) {
  if (!Array.isArray(items) || !Array.isArray(mobileV3State.projects)) return;
  const covers = new Map();
  items.forEach((item) => {
    const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
    const thumbnail = item?.thumbnail_url || item?.metadata?.thumbnail_url
      || item?.preview_url || item?.metadata?.preview_url || "";
    if (!projectId || !thumbnail || covers.has(projectId)) return;
    covers.set(projectId, thumbnail);
  });
  if (!covers.size) return;
  mobileV3State.projects = mobileV3State.projects.map((project) => {
    const projectId = String(project?.project_id || "").trim();
    const thumbnail = covers.get(projectId);
    if (!thumbnail) return project;
    return { ...project, latest_review_thumbnail_urls: [thumbnail] };
  });
  persistMobileV3Caches();
}

function syncMobileV3HomeProjectProjection({
  projectIds = null,
  formalCounts = null,
  historyCounts = null,
  reviewCounts = null,
  displayItems = [],
  reviewPreviewItems = [],
} = {}) {
  if (!Array.isArray(mobileV3State.projects)) return;
  const displayCovers = new Map();
  const reviewCovers = new Map();
  const collectCovers = (items, target) => {
    (Array.isArray(items) ? items : []).forEach((item) => {
      const projectId = String(item?.project_id || item?.metadata?.project_id || "").trim();
      const thumbnail = item?.thumbnail_url || item?.metadata?.thumbnail_url
        || item?.preview_url || item?.metadata?.preview_url || "";
      if (projectId && thumbnail && !target.has(projectId)) {
        target.set(projectId, { thumbnail, home_cover: item.home_cover });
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
  const readCount = (map, projectId) => {
    if (!map || typeof map !== "object" || !Object.prototype.hasOwnProperty.call(map, projectId)) {
      return { known: false, value: 0 };
    }
    const value = Number(map[projectId]);
    return Number.isFinite(value) && value >= 0
      ? { known: true, value: Math.floor(value) }
      : { known: false, value: 0 };
  };
  mobileV3State.projects = mobileV3State.projects.map((project) => {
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
      latest_thumbnail_urls: displayCover ? [displayCover.thumbnail] : [],
      latest_review_thumbnail_urls: reviewCover ? [reviewCover.thumbnail] : [],
      home_cover: (displayCover || reviewCover)?.home_cover || null,
      home_preview_stale: false,
    };
  });
  persistMobileV3Caches();
}

function markMobileV3HomePreviewStale(projectIds = null) {
  if (!Array.isArray(mobileV3State.projects)) return;
  const targetIds = new Set(
    Array.isArray(projectIds)
      ? projectIds.map((value) => String(value || "").trim()).filter(Boolean)
      : mobileV3State.projects.map((project) => String(project?.project_id || "").trim()).filter(Boolean),
  );
  if (!targetIds.size) return;
  mobileV3State.projects = mobileV3State.projects.map((project) => (
    targetIds.has(String(project?.project_id || "").trim())
      ? { ...project, home_preview_stale: true }
      : project
  ));
  persistMobileV3Caches();
}

function expandMobileV3ProjectRenderWindow() {
  const currentLimit = Math.max(1, Number(mobileV3State.projectRenderLimit) || mobileV3ProjectPageSize);
  const loadedProjectCount = Array.isArray(mobileV3State.projects) ? mobileV3State.projects.length : 0;
  const groups = mobileV3ProjectGroupsFromProjects();
  const loadedHistoryCount = groups.length;
  const availableCount = Math.max(loadedProjectCount, loadedHistoryCount);
  if (availableCount <= currentLimit) return false;
  mobileV3State.projectRenderLimit = Math.min(availableCount, currentLimit + mobileV3ProjectPageSize);
  renderMobileV3ProjectCards();
  void loadMobileV3HomePreviews(groups.slice(currentLimit, mobileV3State.projectRenderLimit).map((group) => group.projectId));
  return true;
}

function mobileV3ProjectWithResponseMetadata(project, payload) {
  if (!project) return project;
  const metadata = payload?.metadata && typeof payload.metadata === "object" ? payload.metadata : {};
  const responsePreferences = payload?.generation_preferences && typeof payload.generation_preferences === "object"
    ? payload.generation_preferences
    : metadata.generation_preferences && typeof metadata.generation_preferences === "object"
      ? metadata.generation_preferences
      : null;
  const hasEcommerceView = metadata.ecommerce_project_view && typeof metadata.ecommerce_project_view === "object";
  const hasCurrentOperation = Object.prototype.hasOwnProperty.call(metadata, "current_operation");
  const hasWorkspace = Object.prototype.hasOwnProperty.call(metadata, "v3_workspace");
  if (!hasEcommerceView && !hasCurrentOperation && !responsePreferences && !hasWorkspace) return project;
  const nextMetadata = { ...(project.metadata || {}) };
  if (hasWorkspace) nextMetadata.v3_workspace = metadata.v3_workspace;
  if (hasEcommerceView) nextMetadata.ecommerce_project_view = metadata.ecommerce_project_view;
  if (hasCurrentOperation && metadata.current_operation && typeof metadata.current_operation === "object") {
    nextMetadata.current_operation = metadata.current_operation;
  } else if (hasCurrentOperation || hasEcommerceView) {
    delete nextMetadata.current_operation;
  }
  return {
    ...project,
    ...(responsePreferences
      ? { generation_preferences: responsePreferences }
      : {}),
    metadata: nextMetadata,
  };
}

function applyMobileV3GenerationPreferences(project = mobileV3State.currentProject) {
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
  const scenarioId = mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id || "general_template");
  mobileV3State.selectedMode = "auto";
  mobileV3State.selectedPhotographyMode = "single_hero";
  mobileV3State.selectedPhotographyScene = "portrait";
  mobileV3State.selectedPhotographyReferenceRole = "face_reference";
  mobileV3State.generationCount = scenarioId === "photography" ? 1 : 2;
  mobileV3State.selectedSize = "";
  const legacyVariationMode = metadata.variation_mode
    || metadata.effective_variation_mode
    || "auto";
  const mode = mobileV3CanonicalVariationMode(
    general.general_variation_mode
      || stored.general_variation_mode
      || general.variation_mode
      || stored.variation_mode
      || legacyVariationMode
      || "auto",
  );
  mobileV3State.selectedMode = mode;
  const presets = [
    photography.photography_selected_mode,
    stored.photography_selected_mode,
    photography.photography_preset,
    stored.photography_preset,
    photography.selected_mode_id,
    stored.selected_mode_id,
    photography.selected_preset_id,
    stored.selected_preset_id,
  ];
  const allowedPresets = new Set(["single_hero", "reference_reshoot", "professional_set"]);
  const preset = presets.find((value) => allowedPresets.has(String(value || "").trim()));
  if (preset) mobileV3State.selectedPhotographyMode = String(preset).trim();
  const scenes = new Set(["portrait", "landscape", "still_life", "animal"]);
  const scene = String(
    photography.photography_scene
      || stored.photography_scene
      || photography.scene_domain
      || stored.scene_domain
      || "portrait",
  ).trim();
  if (scenes.has(scene)) mobileV3State.selectedPhotographyScene = scene;
  const roles = new Set([
    "face_reference",
    "nonhuman_identity_reference",
    "background_reference",
    "subject_reference",
  ]);
  const role = String(
    photography.photography_reference_role
      || stored.photography_reference_role
      || photography.reference_role
      || stored.reference_role
      || "",
  ).trim();
  if (roles.has(role)) mobileV3State.selectedPhotographyReferenceRole = role;
  const restoredCount = [
    stored.requested_count,
    stored.requested_image_count,
    general.requested_count,
    general.requested_image_count,
    photography.requested_count,
    photography.requested_image_count,
  ]
    .map((value) => Number.parseInt(String(value ?? ""), 10))
    .find((value) => Number.isFinite(value) && value > 0);
  if (restoredCount) mobileV3State.generationCount = restoredCount;
  const allowedSizes = new Set(["1024x1536", "1024x1024", "1536x1024"]);
  const restoredSize = [
    stored.requested_image_size,
    general.requested_image_size,
    photography.requested_image_size,
    metadata.requested_image_size,
  ].find((value) => allowedSizes.has(String(value || "").trim()));
  mobileV3State.selectedSize = restoredSize ? String(restoredSize).trim() : "";
}

async function loadMobileV3Projects({ silent = true, force = false, loadMore = false } = {}) {
  const requestingMore = Boolean(loadMore && !force);
  if (requestingMore && !mobileV3State.projectsLoadingMore && expandMobileV3ProjectRenderWindow()) return;
  if (mobileV3State.loading || mobileV3State.projectsLoadingMore) {
    if (requestingMore && !silent) updateMobileV3Status("项目仍在同步，请稍后再加载更多。");
    return;
  }
  if (requestingMore && (!mobileV3State.projectsHasMore || !mobileV3State.projectsNextCursor)) {
    if (!silent) updateMobileV3Status("没有更多项目可以加载了。");
    return;
  }
  if (!requestingMore && mobileV3State.loaded && !force) {
    renderMobileV3ProjectCards();
    resumeMobileV3HomePreviews();
    return;
  }
  if (requestingMore) {
    mobileV3State.projectsLoadingMore = true;
    renderMobileV3ProjectCards();
  } else {
    mobileV3State.loading = true;
    mobileV3State.projectsLoadError = "";
    if (force) {
      mobileV3State.projectsNextCursor = null;
      mobileV3State.projectsHasMore = false;
      mobileV3State.projectsTotal = null;
      mobileV3State.projectRenderLimit = mobileV3ProjectPageSize;
    }
  }
  if (!mobileV3State.projects.length) renderMobileV3ProjectSkeletons(6);
  if (!mobileV3ProjectDetailLoadingActive()) {
    setMobileV3LoadingLayer(
      !mobileV3State.projects.length && !requestingMore,
      "正在同步项目",
      "先显示项目框架，再分批加载图片预览。",
    );
  }
  updateMobileV3Status("同步中");
  try {
    const cursor = requestingMore ? `&cursor=${encodeURIComponent(mobileV3State.projectsNextCursor)}` : "";
    const projectsPayload = await readWithTimeout(mobileV3Request, `/projects?limit=${mobileV3ProjectFetchLimit}&view=summary${cursor}`, { retry: true });
    if (!Array.isArray(projectsPayload?.templates)) {
      throw new Error("template_catalog_unavailable");
    }
    mobileV3State.templates = projectsPayload.templates;
    mobileV3State.templatesLoaded = true;
    mobileV3State.templatesError = "";
    if (!mobileV3TemplateById(mobileV3State.selectedTemplate)) {
      mobileV3State.selectedTemplate = "";
    }
    normalizeMobileV3HomeSurface();
    const apiProjects = Array.isArray(projectsPayload.projects) ? projectsPayload.projects : [];
    if (requestingMore) {
      mobileV3State.projects = appendMobileV3ProjectItems(mobileV3State.projects, apiProjects);
      mobileV3State.projectRenderLimit = Math.max(mobileV3State.projectRenderLimit, mobileV3State.projects.length);
    } else {
      mobileV3State.projects = mergeMobileV3ProjectItems(apiProjects, mobileV3State.projects);
      mobileV3State.outputError = "";
    }
    const previewProjectIds = (requestingMore ? apiProjects : mobileV3State.projects.slice(0, mobileV3ProjectPageSize))
      .map((project) => String(project?.project_id || "").trim())
      .filter(Boolean);
    mobileV3State.projectsNextCursor = projectsPayload.next_cursor || null;
    mobileV3State.projectsHasMore = Boolean(projectsPayload.has_more && mobileV3State.projectsNextCursor);
    const serverTotal = Number(projectsPayload.total);
    mobileV3State.projectsTotal = Number.isFinite(serverTotal) && serverTotal >= 0
      ? Math.floor(serverTotal)
      : mobileV3State.projects.length;
    mobileV3State.projectsLoadError = "";
    mobileV3State.loaded = true;
    persistMobileV3Caches();
    renderMobileV3ProjectCards();
    // The project catalog is enough to navigate. Preview delivery and image
    // decoding must not keep a full-screen mask over already visible cards.
    if (!mobileV3ProjectDetailLoadingActive()) setMobileV3LoadingLayer(false);
    const projectCount = mobileV3VisibleProjects().length;
    updateMobileV3Status(mobileV3ProjectCountLabel(projectCount));
    void loadMobileV3HomePreviews(previewProjectIds);
  } catch (error) {
    if (!mobileV3ProjectDetailLoadingActive()) setMobileV3LoadingLayer(false);
    if (requestingMore) {
      mobileV3State.projectsLoadError = friendlyError(error);
      renderMobileV3ProjectCards();
      updateMobileV3Status(`更多项目加载失败：${friendlyError(error)}`);
      return;
    }
    if (error.name === "TimeoutError" && mobileV3State.projects.length) {
      updateMobileV3Status("项目同步超时，已保留当前项目。");
      return;
    }
    mobileV3State.loaded = false;
    mobileV3State.templates = [];
    mobileV3State.templatesLoaded = false;
    mobileV3State.templatesError = "模板目录暂时无法读取";
    mobileV3State.projectsLoadError = friendlyError(error);
    mobileV3State.projects = [];
    mobileV3State.projectsNextCursor = null;
    mobileV3State.projectsHasMore = false;
    mobileV3State.projectsTotal = null;
    mobileV3State.outputs = [];
    mobileV3State.reviewOutputs = [];
    mobileV3State.outputsLoaded = false;
    mobileV3State.outputsSurface = "none";
    mobileV3State.previewProjectIds = new Set();
    mobileV3State.outputError = "";
    clearMobileV3Caches();
    normalizeMobileV3HomeSurface();
    renderMobileV3ProjectCards();
    updateMobileV3Status("V3 项目暂时无法读取，请重试项目列表");
    if (!silent) updateMobileV3Status(`V3 项目加载失败：${friendlyError(error)}`);
    return;
  } finally {
    mobileV3State.loading = false;
    mobileV3State.projectsLoadingMore = false;
    if (!mobileV3ProjectDetailLoadingActive()) setMobileV3LoadingLayer(false);
    renderMobileV3ProjectCards();
    if (mobileV3State.projects.length && !mobileV3State.projectsLoadError && !mobileV3State.outputError) {
      updateMobileV3Status(mobileV3ProjectCountLabel(mobileV3VisibleProjects().length));
    }
  }
}

function setMobileV3LoadingLayer(visible, title = "", detail = "") {
  const layer = document.querySelector("#mobileV3LoadingLayer");
  if (!layer) return;
  layer.hidden = !visible;
  document.body.classList.toggle("v3-mobile-loading-active", Boolean(visible));
  setText("#mobileV3LoadingTitle", title || "正在同步项目");
  setText("#mobileV3LoadingDetail", detail || "先显示框架，再分批加载项目和图片。");
}

function mobileV3ProjectDetailLoadingActive() {
  return ["v3-project-detail", "v3-compose"].includes(
    String(document.body?.dataset?.mobileActiveSurface || ""),
  );
}

function mobileV3ImageLoaded(image) {
  return Boolean(image?.complete && image.naturalWidth > 0);
}

function renderMobileV3ProjectSkeletons(count = 6) {
  const grid = document.querySelector("#mobileV3ProjectGrid");
  if (!grid) return;
  grid.innerHTML = "";
  grid.classList.remove("empty-v2-list");
  for (let index = 0; index < count; index += 1) {
    const card = document.createElement("article");
    card.className = "v3-mobile-project-card is-skeleton";
    card.innerHTML = `
      <div class="v3-mobile-project-preview"></div>
      <div class="v3-mobile-project-copy">
        <strong>加载中</strong>
        <span>加载中</span>
        <small>加载中</small>
      </div>
    `;
    grid.appendChild(card);
  }
}

function mobileV3OutputTime(item) {
  return Date.parse(item?.created_at || item?.updated_at || item?.metadata?.created_at || "") || 0;
}

function mobileV3FailureArtifactExpired(item) {
  if (item?.metadata?.expired_failure_artifact === true) return true;
  const status = String(item?.status || item?.latest_job_status || item?.metadata?.status || "").trim().toLowerCase();
  if (!["failed", "blocked", "not_found"].includes(status)) return false;
  const expiry = item?.failure_expires_at || item?.metadata?.failure_expires_at;
  const updatedAt = item?.updated_at || item?.metadata?.updated_at;
  const timestamp = Date.parse(expiry || updatedAt || "");
  return Boolean(timestamp && (expiry ? timestamp <= Date.now() : Date.now() - timestamp >= 7 * 24 * 60 * 60 * 1000));
}

function mobileV3ExpiredFailureOnlyProject(project) {
  const thumbnails = [
    ...(Array.isArray(project?.latest_thumbnail_urls) ? project.latest_thumbnail_urls : []),
    ...(Array.isArray(project?.latest_review_thumbnail_urls) ? project.latest_review_thumbnail_urls : []),
  ];
  return mobileV3FailureArtifactExpired(project) && !thumbnails.some(Boolean);
}

function mobileV3HistoryOnlyOutputVisible(item) {
  if (mobileV3FailureArtifactExpired(item)) return false;
  if (!item?.history_only && !item?.metadata?.history_only && !item?.metadata?.legacy_history_only) return false;
  return Boolean(mobileV3ThumbUrl(item) || mobileV3PreviewUrl(item) || mobileV3FullUrl(item));
}

function mobileV3HistoryOutputVisible(item) {
  return mobileV3HistoryOnlyOutputVisible(item) || mobileV3CanonicalFinalDelivery(item);
}

function mobileV3ProjectFromOutputGroup(projectId, latestItem) {
  const existing = (mobileV3State.projects || []).find((project) => project?.project_id === projectId);
  if (existing) return existing;
  const goal = latestItem?.project_goal || latestItem?.metadata?.project_goal || "";
  return {
    project_id: projectId,
    title: mobileV3ReadableText(latestItem?.project_title, latestItem?.metadata?.project_title),
    user_goal: goal,
    short_summary: mobileV3ReadableText(latestItem?.project_goal, latestItem?.metadata?.project_goal),
    primary_template_id: latestItem?.template_id || latestItem?.metadata?.template_id || null,
    latest_thumbnail_urls: [mobileV3HomeThumbUrl(latestItem)].filter(Boolean),
    created_at: latestItem?.created_at || "",
    updated_at: latestItem?.created_at || latestItem?.updated_at || "",
  };
}

function mobileV3RecentProjectGroups() {
  const grouped = new Map();
  (mobileV3State.outputs || []).forEach((item) => {
    if (!mobileV3HistoryOutputVisible(item)) return;
    const projectId = item?.project_id || item?.metadata?.project_id;
    if (!projectId) return;
    const group = grouped.get(projectId) || { projectId, items: [], latestItem: null, latestAt: "" };
    group.items.push(item);
    if (!group.latestItem || mobileV3OutputTime(item) >= mobileV3OutputTime(group.latestItem)) {
      group.latestItem = item;
      group.latestAt = item?.created_at || item?.updated_at || "";
    }
    grouped.set(projectId, group);
  });
  return Array.from(grouped.values())
    .map((group) => ({
      ...group,
      items: group.items.sort((a, b) => mobileV3OutputTime(b) - mobileV3OutputTime(a)),
      project: mobileV3ProjectFromOutputGroup(group.projectId, group.latestItem),
      count: group.items.length,
      formalCount: group.items.filter((item) => !mobileV3HistoryOnlyOutputVisible(item)).length,
      historyCount: group.items.filter((item) => mobileV3HistoryOnlyOutputVisible(item)).length,
    }))
    .filter((group) => group.project?.status !== "archived" && !mobileV3ExpiredFailureOnlyProject(group.project))
    .sort((a, b) => mobileV3OutputTime(b.latestItem) - mobileV3OutputTime(a.latestItem));
}

function mobileV3RecentProjectGroupMap() {
  return new Map(mobileV3RecentProjectGroups().map((group) => [String(group.projectId), group]));
}

function mobileV3HistoryOutputsForProject(projectId) {
  return mobileV3DedupeOutputItems(mobileV3OutputsForProject(projectId)).filter(
    (item) => mobileV3HistoryOutputVisible(item),
  );
}

function mobileV3HistoryOnlyOutputsForProject(projectId) {
  return mobileV3HistoryOutputsForProject(projectId).filter(
    (item) => mobileV3HistoryOnlyOutputVisible(item),
  );
}

function mobileV3GroupFromProject(project, outputGroup = null) {
  const latestItem = outputGroup?.latestItem || mobileV3ProjectThumbnailItem(project);
  const visibleOutputCount = mobileV3ProjectVisibleOutputCount(project);
  const historyOutputCount = mobileV3ProjectHistoryOutputCount(project);
  const reviewOutputCount = mobileV3ProjectReviewOutputCount(project);
  const previewOnly = mobileV3State.previewProjectIds.has(String(project?.project_id || ""))
    && Boolean(outputGroup?.items?.length);
  return {
    projectId: String(project.project_id || ""),
    project,
    items: outputGroup?.items || [],
    latestItem,
    latestAt: outputGroup?.latestAt || latestItem?.created_at || project.updated_at || project.created_at || "",
    formalCount: Math.max(outputGroup?.formalCount || 0, visibleOutputCount),
    historyCount: Math.max(outputGroup?.historyCount || 0, historyOutputCount),
    reviewCount: Math.max(outputGroup?.reviewCount || 0, reviewOutputCount),
    count: Math.max(outputGroup?.count || 0, visibleOutputCount, historyOutputCount, reviewOutputCount),
    previewOnly,
  };
}

function mobileV3ProjectImageCountLabel(group) {
  const cover = mobileV3State.outputsSurface === "home_preview" ? group?.project?.home_cover : null;
  const formalKnown = mobileV3ProjectVisibleOutputCountKnown(group?.project);
  const formalCount = mobileV3ProjectVisibleOutputCount(group?.project);
  const historyCount = mobileV3ProjectHistoryOutputCount(group?.project);
  const historyKnown = mobileV3ProjectHistoryOutputCountKnown(group?.project);
  const reviewKnown = mobileV3ProjectReviewOutputCountKnown(group?.project);
  const reviewCount = mobileV3ProjectReviewOutputCount(group?.project);
  const fullSurface = mobileV3State.outputsSurface === "full" && mobileV3State.outputsLoaded;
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
  if (mobileV3State.outputError && !hasKnownCount) {
    return "图片暂时无法读取";
  }
  const parts = [];
  if (mobileV3State.outputsSurface === "full" && mobileV3State.outputsLoaded) {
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
  if (group?.previewOnly && group?.items?.length) {
    return "已有封面 · 数量同步中";
  }
  return Number(group?.project?.job_count || 0) > 0 ? "图片数量未同步" : "尚未出图";
}

function mobileV3ProjectVisibleOutputCount(project) {
  const raw = project?.visible_output_count ?? project?.memory_summary?.visible_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function mobileV3ProjectVisibleOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "visible_output_count_known"),
  );
  return hasDirectValue
    ? project.visible_output_count_known === true
    : project?.memory_summary?.visible_output_count_known === true;
}

function mobileV3ProjectHistoryOutputCount(project) {
  const raw = project?.history_output_count ?? project?.memory_summary?.history_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function mobileV3ProjectHistoryOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "history_output_count_known"),
  );
  return hasDirectValue
    ? project.history_output_count_known === true
    : project?.memory_summary?.history_output_count_known === true;
}

function mobileV3ProjectReviewOutputCount(project) {
  const raw = project?.review_output_count ?? project?.memory_summary?.review_output_count;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function mobileV3ProjectReviewOutputCountKnown(project) {
  const hasDirectValue = Boolean(
    project
    && Object.prototype.hasOwnProperty.call(project, "review_output_count_known"),
  );
  return hasDirectValue
    ? project.review_output_count_known === true
    : project?.memory_summary?.review_output_count_known === true;
}

function mobileV3ProjectGroupsFromProjects() {
  const professional = mobileV3State.workspaceMode === "professional";
  const matchesWorkspace = (project) =>
    mobileV3ProjectUsesProfessionalWorkspace(project) === professional;
  const outputGroups = mobileV3RecentProjectGroupMap();
  const projects = (mobileV3State.projects || [])
    .filter((project) => project?.project_id
      && project.status !== "archived"
      && !mobileV3ExpiredFailureOnlyProject(project)
      && matchesWorkspace(project));
  if (!projects.length) return mobileV3RecentProjectGroups()
    .filter((group) => matchesWorkspace(group.project));
  return projects.map((project) => mobileV3GroupFromProject(project, outputGroups.get(String(project.project_id))));
}

function mobileV3VisibleProjects() {
  return mobileV3ProjectGroupsFromProjects().map((group) => group.project);
}

function mobileV3FindProject(projectId) {
  const requestedId = String(projectId || "").trim();
  if (!requestedId) return null;
  return (mobileV3State.projects || []).find((project) => String(project?.project_id || "").trim() === requestedId)
    || mobileV3RecentProjectGroups().find((group) => String(group.projectId || "").trim() === requestedId)?.project
    || null;
}

function renderMobileV3ProjectCards({ deferImages = false } = {}) {
  const grid = document.querySelector("#mobileV3ProjectGrid");
  if (!grid) return;
  const previousImages = new Map([...grid.querySelectorAll("[data-mobile-v3-project-id] img[data-cover-url]")]
    .map((image) => [image.closest("[data-mobile-v3-project-id]").dataset.mobileV3ProjectId, image]));
  const groups = mobileV3ProjectGroupsFromProjects();
  const visibleGroups = groups.slice(0, mobileV3State.projectRenderLimit || mobileV3ProjectPageSize);
  setText("#mobileV3ProjectCount", mobileV3ProjectCountLabel(groups.length));
  grid.innerHTML = "";
  grid.classList.toggle("empty-v2-list", groups.length === 0 && !mobileV3State.projectsHasMore);
  if (!groups.length) {
    grid.textContent = mobileV3State.projectsLoadError
      ? "V3 项目暂时无法读取，请重试项目列表。"
      : mobileV3State.outputError
        ? "项目已加载，图片暂时无法读取，请进入项目后重试。"
        : mobileV3State.outputsLoaded
          ? "还没有生成过图片的项目。"
          : mobileV3State.projectsHasMore
            ? "当前页暂时没有这个工作区的项目，继续加载查看更多。"
            : "正在整理最近项目。";
  }
  visibleGroups.forEach((group) => {
    const project = group.project;
    const projectId = String(project?.project_id || "").trim();
    if (!projectId) return;
    const finalOutputs = group.items;
    const latest = group.latestItem
      || finalOutputs[0]
      || mobileV3ProjectThumbnailItem(project)
      || (mobileV3ProjectHomeThumbnailUrls(project).length ? mobileV3SummaryThumbOutputs(project)[0] : null)
      || null;
    const thumb = deferImages ? "" : mobileV3HomeThumbUrl(latest) || "";
    const visualCount = Math.max(
      Number(group.formalCount || 0),
      Number(group.historyCount || 0),
      Number(group.reviewCount || 0),
      Number(group.count || 0),
      finalOutputs.length,
    );
    const visualCountLabel = mobileV3ProjectImageCountLabel(group);
    const hasImageStack = Boolean(thumb && (visualCount > 1 || project.home_cover?.has_stack));
    const card = document.createElement("article");
    card.className = "v3-mobile-project-card v3-mobile-project-stack-card";
    card.dataset.mobileV3ProjectId = projectId;
    card.innerHTML = `
      <button class="v3-mobile-project-preview${hasImageStack ? " has-image-stack" : ""}" type="button" data-mobile-v3-open-project="${escapeHtml(projectId)}" aria-label="查看项目图片：${escapeHtml(mobileV3ProjectTitle(project))}">
        ${thumb ? `<img alt="${escapeHtml(mobileV3ProjectTitle(project))}" loading="lazy" decoding="async" data-mobile-v3-home-thumb="true" />` : `<span class="v3-mobile-empty-thumb">${visualCount ? "封面待加载" : "新项目"}</span>`}
      </button>
      <button class="v3-mobile-project-copy v3-mobile-project-open" type="button" data-mobile-v3-open-project-detail="${escapeHtml(projectId)}" aria-label="打开项目主页：${escapeHtml(mobileV3ProjectTitle(project))}">
        <strong>${escapeHtml(mobileV3ProjectTitle(project))}</strong>
        <span${project.user_goal || project.goal || project.project_goal ? " data-alchemy-preserve" : ""}>${escapeHtml(mobileV3ProjectDisplayGoal(project))}</span>
        <small><span data-v3-home-image-count>${visualCountLabel}</span> · 生成方式：${escapeHtml(generatedImageSourceText(latest, project))} · ${formatDate(latest?.created_at || project.updated_at || project.created_at)}</small>
      </button>
      <button class="button compact secondary" type="button" data-mobile-v3-open-project="${escapeHtml(projectId)}">查看图片</button>
    `;
    grid.appendChild(card);
    const image = card.querySelector("img");
    const previous = previousImages.get(projectId);
    if (image && previous?.dataset.coverUrl === thumb && !previous.classList.contains("image-load-failed")) {
      image.replaceWith(previous);
      previousImages.delete(projectId);
    } else if (image) {
      image.dataset.coverUrl = thumb;
      bindImageWithFallback(image, [thumb], { emptyAlt: image.alt });
    }
  });
  for (const image of previousImages.values()) {
    authenticatedImageLoadControllers.get(image)?.abort();
    cancelDeferredAuthenticatedImage(image);
    releaseImageObjectUrl(image);
  }
  if (mobileV3State.projectsHasMore || groups.length > visibleGroups.length) {
    const card = document.createElement("article");
    card.className = "v3-mobile-project-card v3-mobile-project-load-more";
    card.innerHTML = `
      <button class="v3-mobile-project-preview v3-mobile-load-more-preview" type="button" data-mobile-v3-load-more-projects aria-label="加载更多项目">
        <span>${mobileV3State.projectsHasMore ? "…" : Math.max(0, groups.length - visibleGroups.length)}</span>
      </button>
      <div class="v3-mobile-project-copy">
        <strong>查看更多项目</strong>
        <span>首页只加载项目封面缩略图</span>
        <small>点进去后再加载整组图片</small>
      </div>
      <button class="button compact secondary" type="button" data-mobile-v3-load-more-projects${mobileV3State.projectsLoadingMore ? " disabled" : ""}>${mobileV3State.projectsLoadingMore ? "加载中..." : "加载更多"}</button>
    `;
    grid.appendChild(card);
  }
}

function handleMobileV3Click(event) {
  if (event.target.closest("#mobileV3ShowFullPromptBtn")) {
    openMobileV3FullPrompt();
    return;
  }
  const projectActionButton = event.target.closest("[data-mobile-v3-project-action]");
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_generation_history") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    setMobileV3Busy(false);
    clearMobileV3Progress();
    renderMobileV3ReferenceBoard(project);
    openMobileSurface("v3-project-detail", projectActionButton);
    document.querySelector("#mobileV3ReferenceBoard")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_project_request") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    setMobileV3Busy(false);
    clearMobileV3Progress();
    updateMobileV3Status("请确认项目需求和参考图后，再明确点击生成。系统不会自动重复提交。");
    openMobileSurface("v3-compose", projectActionButton);
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_delivery_options") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    mobileV3SettleEcommerceDeliveryRouteUnavailable(project);
    renderMobileV3ReferenceBoard(project);
    document.body.dataset.mobileV3DeliveryOptionsSurface = "open";
    openMobileSurface("v3-project-detail", projectActionButton);
    document.querySelector("#mobileV3ReferenceBoard")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_generation_conditions") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    mobileV3SettleEcommerceAmbiguousProviderRequestHold(project);
    renderMobileV3ReferenceBoard(project);
    document.body.dataset.mobileV3GenerationConditionsSurface = "open";
    openMobileSurface("v3-project-detail", projectActionButton);
    document.querySelector("#mobileV3ReferenceBoard")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_continuation_references") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    setMobileV3Busy(false);
    setMobileV3Progress("failed", mobileV3EcommerceContinuationReferenceMessage());
    updateMobileV3Status("请在项目参考区重新确认可用的已选成片。系统不会自动重新提交生成。");
    renderMobileV3ReferenceBoard(project);
    openMobileSurface("v3-project-detail", projectActionButton);
    document.querySelector("#mobileV3ReferenceBoard")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "review_product_inputs") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    setMobileV3Busy(false);
    clearMobileV3Progress();
    renderMobileV3ReferenceBoard(project);
    openMobileSurface("v3-project-detail", projectActionButton);
    document.querySelector("#mobileV3ReferenceBoard")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "retry_source_analysis") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    setMobileV3Busy(false);
    clearMobileV3Progress();
    updateMobileV3Status("原图分析暂时不可用。本次没有发送生图请求；确认需求后可手动再次生成。");
    openMobileSurface("v3-compose", projectActionButton);
    return;
  }
  if (projectActionButton?.dataset.mobileV3ProjectAction === "continue_recovery") {
    const project = mobileV3State.currentProject;
    if (!project?.project_id) return;
    event.preventDefault();
    event.stopPropagation();
    const operation = mobileV3EcommerceCurrentOperation(project, mobileV3State.currentJob);
    const needsInput = operation?.state === "needs_input";
    setMobileV3Busy(false);
    setMobileV3Progress("failed", needsInput ? mobileV3EcommerceNeedsInputMessage() : "已打开编辑区。确认后点击生成才会创建新的续作。");
    updateMobileV3Status(needsInput ? "已打开编辑区。请先检查原始商品图，删除失效或重复的商品图，重新上传正确商品图后再生成。" : "已打开恢复编辑区。确认原始商品图和需求后，再点击生成。");
    openMobileSurface("v3-compose", projectActionButton);
    return;
  }
  const referenceActionButton = event.target.closest("[data-mobile-v3-reference-action]");
  if (referenceActionButton) {
    if (referenceActionButton.dataset.mobileV3ReferenceAction === "bind_auto_identity_anchor") {
      void bindMobileV3AutoIdentityAnchor({
        output_id: referenceActionButton.dataset.mobileV3OutputId || "",
      });
    } else if (referenceActionButton.dataset.mobileV3ReferenceAction === "remove") {
      void removeMobileV3ProjectReference(
        referenceActionButton.dataset.mobileV3ReferenceId || "",
        referenceActionButton.dataset.mobileV3OutputId || "",
        referenceActionButton.dataset.mobileV3ReferenceSource || "",
      );
    }
    return;
  }
  const outputActionButton = event.target.closest("[data-mobile-v3-output-action]");
  if (outputActionButton) {
    const index = Number(outputActionButton.dataset.mobileV3OutputIndex || 0);
    const item = mobileV3DisplayOutputsForProject(mobileV3State.currentProject)[index];
    if (!item) return;
    if (outputActionButton.dataset.mobileV3OutputAction === "select_continuation") {
      void selectMobileV3OutputItem(item, outputActionButton);
    } else if (outputActionButton.dataset.mobileV3OutputAction === "remove_from_project") {
      void removeMobileV3OutputFromProject(item, outputActionButton);
    }
    return;
  }
  const outputPromptButton = event.target.closest("[data-mobile-v3-output-prompt]");
  if (outputPromptButton) {
    const index = Number(outputPromptButton.dataset.mobileV3OutputPrompt || 0);
    const item = mobileV3DisplayOutputsForProject(mobileV3State.currentProject)[index];
    if (item) openMobileV3OutputLightbox(item, { promptOpen: true });
    return;
  }
  if (event.target.closest("[data-mobile-v3-gallery-preview]")) {
    handleMobileV3GalleryPreviewClick(event);
    return;
  }
  if (event.target.closest("#mobileV3OpenVisualAssetLibraryBtn")) {
    openMobileV3VisualAssetLibrary(event.target.closest("button"));
    return;
  }
  if (event.target.closest("#mobileV3CreateVisualAssetShortcutBtn") || event.target.closest("#mobileV3VisualAssetCreateFromListBtn")) {
    openMobileV3VisualAssetCreate(event.target.closest("button"));
    return;
  }
  if (event.target.closest("#mobileV3RefreshVisualAssetsBtn")) {
    loadMobileV3VisualAssets({ silent: false, force: true }).catch(() => {});
    return;
  }
  if (event.target.closest("#mobileV3VisualAssetCreateSubmitBtn")) {
    createMobileV3VisualAsset();
    return;
  }
  const visualAssetOpenButton = event.target.closest("[data-mobile-v3-visual-asset-open]");
  if (visualAssetOpenButton) {
    openMobileV3VisualAssetDetail(visualAssetOpenButton.dataset.mobileV3VisualAssetOpen || "");
    return;
  }
  const characterCardPreviewButton = event.target.closest("[data-mobile-v3-character-card-preview]");
  if (characterCardPreviewButton) {
    openMobileV3CharacterCardPreview(Number(characterCardPreviewButton.dataset.mobileV3CharacterCardPreview || 0));
    return;
  }
  const visualAssetPrepareButton = event.target.closest("[data-mobile-v3-visual-asset-prepare-module]");
  if (visualAssetPrepareButton) {
    prepareMobileV3VisualAssetModule(visualAssetPrepareButton.dataset.mobileV3VisualAssetPrepareModule || "");
    return;
  }
  const visualAssetActivateButton = event.target.closest("[data-mobile-v3-visual-asset-activate-module]");
  if (visualAssetActivateButton) {
    activateMobileV3VisualAssetModule(visualAssetActivateButton.dataset.mobileV3VisualAssetActivateModule || "");
    return;
  }
  const modeButton = event.target.closest("[data-mobile-v3-mode]");
  if (modeButton) {
    setMobileV3Mode(modeButton.dataset.mobileV3Mode || "auto");
    return;
  }
  const photographyModeButton = event.target.closest("[data-mobile-v3-photography-mode]");
  if (photographyModeButton) {
    setMobileV3PhotographyMode(photographyModeButton.dataset.mobileV3PhotographyMode || "single_hero");
    return;
  }
  const sizeButton = event.target.closest("[data-mobile-v3-size]");
  if (sizeButton) {
    setMobileV3Size(sizeButton.dataset.mobileV3Size || "");
    return;
  }
  const removeUploadButton = event.target.closest("[data-mobile-v3-remove-upload]");
  if (removeUploadButton) {
    removeMobileV3ReferenceUpload(Number(removeUploadButton.dataset.mobileV3RemoveUpload));
    return;
  }
  if (event.target.closest("#mobileV3GenerateBtn")) {
    generateMobileV3Job();
    return;
  }
  if (event.target.closest("#mobileV3DeleteProjectBtn")) {
    deleteMobileV3Project(mobileV3State.currentProject?.project_id);
    return;
  }
  const templateButton = event.target.closest("[data-mobile-v3-template]");
  if (templateButton) {
    if (templateButton.disabled) {
      updateMobileV3Status("这个模板当前不能创建项目。不会自动改用通用模板。");
      return;
    }
    document.querySelectorAll("[data-mobile-v3-template]").forEach((item) => item.classList.remove("active"));
    templateButton.classList.add("active");
    mobileV3State.selectedTemplate = templateButton.dataset.mobileV3Template || "general_template";
    setText("#mobileV3CreateProjectBtn", mobileV3State.selectedTemplate === "ecommerce_template" ? "创建电商图片项目" : "创建通用创意项目");
    updateMobileV3ControlState();
    mobileV3State.selectedTemplate = templateButton.dataset.mobileV3Template || "";
    normalizeMobileV3HomeSurface();
    return;
  }
  const openProjectButton = event.target.closest("[data-mobile-v3-open-project]");
  if (openProjectButton) {
    const project = mobileV3FindProject(openProjectButton.dataset.mobileV3OpenProject);
    if (project) openMobileV3ProjectGallery(project);
    else updateMobileV3Status("这个项目已不在当前列表中，请刷新项目列表后重试。");
    return;
  }
  const openProjectDetailButton = event.target.closest("[data-mobile-v3-open-project-detail]");
  if (openProjectDetailButton) {
    const project = mobileV3FindProject(openProjectDetailButton.dataset.mobileV3OpenProjectDetail);
    if (project) openMobileV3ProjectDetail(project);
    else updateMobileV3Status("这个项目已不在当前列表中，请刷新项目列表后重试。");
    return;
  }
  if (event.target.closest("[data-mobile-v3-load-more-projects]")) {
    loadMobileV3Projects({ silent: false, loadMore: true }).catch((error) => {
      updateMobileV3Status(`更多项目加载失败：${friendlyError(error)}`);
    });
    return;
  }
  if (event.target.closest("#mobileV3RefreshBtn")) {
    loadMobileV3Projects({ silent: false, force: true }).catch((error) => updateMobileV3Status(`刷新失败：${friendlyError(error)}`));
    return;
  }
  if (event.target.closest("#mobileV3CreateProjectBtn")) {
    createMobileV3ProjectFromHome();
    return;
  }
}

function mobileV3CanonicalVariationMode(mode) {
  const value = String(mode || "").trim().toLowerCase();
  const canonical = MOBILE_V3_VARIATION_MODE_ALIASES[value] || value;
  return mobileV3CanonicalVariationModes.includes(canonical) ? canonical : "auto";
}

function setMobileV3Mode(mode) {
  mobileV3State.selectedMode = mobileV3CanonicalVariationMode(mode);
  document.querySelectorAll("[data-mobile-v3-mode]").forEach((button) => {
    const active = button.dataset.mobileV3Mode === mobileV3State.selectedMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

function setMobileV3Size(size) {
  mobileV3State.selectedSize = String(size || "");
  document.querySelectorAll("[data-mobile-v3-size]").forEach((button) => {
    const active = (button.dataset.mobileV3Size || "") === mobileV3State.selectedSize;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

function handleMobileV3CountInput(event) {
  try {
    const value = mobileV3BoundedCount(event.target?.value || 1);
    mobileV3State.generationCount = value;
    if (event.target) event.target.value = String(value);
    setText("#mobileV3CountValue", String(value));
  } catch (error) {
    updateMobileV3Status(friendlyError(error));
    syncMobileV3GenerationCountControl();
  }
}

const mobileV3EcommerceExactCountContract = Object.freeze([1, 2, 4, 7]);

function mobileV3ActiveTemplateId() {
  return mobileV3State.currentProject?.primary_template_id || mobileV3State.selectedTemplate || "general_template";
}

function mobileV3SupportedGenerationCounts(templateId = mobileV3ActiveTemplateId()) {
  if (templateId === "ecommerce_template") return [...mobileV3EcommerceExactCountContract];
  // Photography owns its own count contract; it must not inherit E-Commerce counts.
  if (templateId === "photographer_template") {
    return mobileV3State.selectedPhotographyMode === "professional_set" ? [3] : [1];
  }
  return [1, 2, 3, 4];
}

function mobileV3BoundedCount(value, templateId = mobileV3ActiveTemplateId()) {
  const parsed = Number.parseInt(String(value ?? ""), 10);
  const supported = mobileV3SupportedGenerationCounts(templateId);
  if (Number.isFinite(parsed) && supported.includes(parsed)) return parsed;
  throw new Error(`当前模板支持 ${supported.join("、")} 张，请重新选择。`);
}

function syncMobileV3GenerationCountControl() {
  const input = document.querySelector("#mobileV3CountInput");
  const supported = mobileV3SupportedGenerationCounts();
  const current = Number.parseInt(String(mobileV3State.generationCount ?? ""), 10);
  const requiresNewSelection = Number.isFinite(current) && !supported.includes(current);
  const selected = supported.includes(current) ? current : (supported.includes(2) ? 2 : supported[0]);
  if (input) {
    input.innerHTML = supported.map((count) => `<option value="${count}">${count}</option>`).join("");
    input.value = String(selected);
  }
  mobileV3State.generationCount = selected;
  setText("#mobileV3CountValue", String(selected));
  if (requiresNewSelection) {
    updateMobileV3Status(`当前模板支持 ${supported.join("、")} 张，已切换为 ${selected} 张；请确认数量后再提交。`);
  }
  return selected;
}

function updateMobileV3ControlState() {
  setMobileV3Mode(mobileV3State.selectedMode || "auto");
  setMobileV3Size(mobileV3State.selectedSize || "");
  syncMobileV3GenerationCountControl();
  const countInput = document.querySelector("#mobileV3CountInput");
  if (countInput) countInput.value = String(mobileV3State.generationCount || 1);
  setText("#mobileV3CountValue", String(mobileV3State.generationCount || 1));
  renderMobileV3PhotographyControls();
  updateMobileV3FullPromptButton();
}

function mobileV3PhotographySceneLabel(sceneId = mobileV3State.selectedPhotographyScene) {
  return { portrait: "人像", landscape: "风景", still_life: "静物", animal: "动物" }[sceneId] || "摄影";
}

function setMobileV3PhotographyScene(sceneId) {
  const allowed = new Set(["portrait", "landscape", "still_life", "animal"]);
  mobileV3State.selectedPhotographyScene = allowed.has(sceneId) ? sceneId : "portrait";
  mobileV3State.selectedPhotographyReferenceRole = {
    portrait: "face_reference",
    landscape: "background_reference",
    still_life: "subject_reference",
    animal: "nonhuman_identity_reference",
  }[mobileV3State.selectedPhotographyScene];
  renderMobileV3PhotographyControls();
}

function setMobileV3PhotographyMode(mode) {
  const allowed = new Set(["single_hero", "reference_reshoot", "professional_set"]);
  mobileV3State.selectedPhotographyMode = allowed.has(mode) ? mode : "single_hero";
  renderMobileV3PhotographyControls();
}

function renderMobileV3PhotographyControls() {
  const scenarioId = mobileV3ScenarioForTemplate(mobileV3State.currentProject?.primary_template_id || mobileV3State.selectedTemplate);
  const visible = scenarioId === "photography";
  const fields = document.querySelector("#mobileV3PhotographyFields");
  if (fields) fields.hidden = !visible;
  if (visible) loadMobileV3PhotographerProfiles();
  const scene = document.querySelector("#mobileV3PhotographySceneInput");
  if (scene) scene.value = mobileV3State.selectedPhotographyScene;
  const role = document.querySelector("#mobileV3PhotographyReferenceRoleInput");
  if (role) role.value = mobileV3State.selectedPhotographyReferenceRole;
  document.querySelectorAll("[data-mobile-v3-photography-mode]").forEach((button) => {
    const active = button.dataset.mobileV3PhotographyMode === mobileV3State.selectedPhotographyMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  const hint = document.querySelector("#mobileV3PhotographyReferenceHint");
  if (hint) hint.textContent = mobileV3State.selectedPhotographyReferenceRole === "nonhuman_identity_reference"
    ? "要保留同一只动物/宠物，请上传清晰原图；高保真参考不支持时本次会停止，不会改成纯文字。"
    : `当前是${mobileV3PhotographySceneLabel()}摄影；请用参考图用途说明需要保留什么。`;
  const fixedCount = visible ? (mobileV3State.selectedPhotographyMode === "professional_set" ? 3 : 1) : null;
  const countInput = document.querySelector("#mobileV3CountInput");
  if (fixedCount !== null) {
    mobileV3State.generationCount = fixedCount;
    if (countInput) {
      countInput.value = String(fixedCount);
      countInput.disabled = true;
    }
    setText("#mobileV3CountValue", String(fixedCount));
  } else if (countInput) {
    countInput.disabled = false;
  }
}

async function loadMobileV3PhotographerProfiles() {
  if (mobileV3State.photographerProfilesLoaded || mobileV3State.photographerProfilesError) {
    renderMobileV3PhotographerProfiles();
    return;
  }
  try {
    const payload = await mobileV3Request("/scenarios/photography/photographer-profiles");
    mobileV3State.photographerProfiles = Array.isArray(payload?.profiles) ? payload.profiles : [];
    mobileV3State.photographerProfilesLoaded = true;
  } catch (_error) {
    mobileV3State.photographerProfiles = [];
    mobileV3State.photographerProfilesError = "摄影师档案暂时无法读取";
  }
  renderMobileV3PhotographerProfiles();
}

function renderMobileV3PhotographerProfiles() {
  const input = document.querySelector("#mobileV3PhotographerProfileInput");
  const hint = document.querySelector("#mobileV3PhotographerProfileHint");
  const confirm = document.querySelector("#mobileV3ConfirmPhotographerProfileBtn");
  if (!input) return;
  if (mobileV3State.photographerProfilesError) {
    input.innerHTML = '<option value="">档案暂时无法读取</option>';
    input.disabled = true;
    if (hint) hint.textContent = "为避免误绑档案，现在不能创建摄影任务。请刷新后重试。";
    if (confirm) confirm.hidden = true;
    return;
  }
  const profiles = mobileV3State.photographerProfiles.length
    ? mobileV3State.photographerProfiles
    : [{ profile_id: "general_photography", display_name: "通用摄影", binding_mode: "general" }];
  if (!profiles.some((profile) => profile.profile_id === mobileV3State.selectedPhotographerProfileId)) {
    mobileV3State.selectedPhotographerProfileId = "general_photography";
  }
  input.disabled = false;
  input.innerHTML = profiles.map((profile) => `<option value="${escapeHtml(profile.profile_id)}">${escapeHtml(profile.display_name || profile.profile_id)}${profile.profile_version ? ` · 版本 ${escapeHtml(profile.profile_version)}` : ""}</option>`).join("");
  input.value = mobileV3State.selectedPhotographerProfileId;
  const profile = profiles.find((item) => item.profile_id === input.value);
  const named = profile?.binding_mode === "named";
  if (confirm) confirm.hidden = !named;
  if (hint) hint.textContent = named
    ? (mobileV3State.confirmedPhotographerProfileId === profile.profile_id && mobileV3State.confirmedPhotographerProfileVersion === (profile.profile_version || "")
      ? `已确认版本 ${profile.profile_version || "待确认"}，将固定到本次任务。`
      : `具名档案版本 ${profile.profile_version || "待确认"}；请先明确确认。`)
    : "通用摄影不会自动套用或模仿具名摄影师。";
}

function mobileV3FullPrompt(project = mobileV3State.currentProject) {
  return String(project?.user_goal || project?.goal || project?.short_summary || "").trim();
}

function syncMobileV3PromptFromProject(project = mobileV3State.currentProject, { force = false } = {}) {
  const promptInput = document.querySelector("#mobileV3PromptInput");
  if (!promptInput) return;
  const fullPrompt = mobileV3FullPrompt(project);
  if (!fullPrompt) return;
  const previousProjectPrompt = promptInput.dataset.projectPrompt || "";
  const current = promptInput.value.trim();
  const canReplace = force || !mobileV3State.promptEdited || !current || current === previousProjectPrompt;
  if (canReplace) {
    promptInput.value = fullPrompt;
    promptInput.dataset.projectPrompt = fullPrompt;
    mobileV3State.promptEdited = false;
  }
  updateMobileV3FullPromptButton();
}

function updateMobileV3FullPromptButton() {
  const button = document.querySelector("#mobileV3ShowFullPromptBtn");
  const promptInput = document.querySelector("#mobileV3PromptInput");
  if (!button || !promptInput) return;
  const prompt = (promptInput.value || mobileV3FullPrompt()).trim();
  const overflow = promptInput.scrollHeight > promptInput.clientHeight + 4;
  button.hidden = !(prompt.length > 120 || overflow);
}

function openMobileV3FullPrompt() {
  const dialog = document.querySelector("#mobileV3FullPromptDialog");
  const text = document.querySelector("#mobileV3FullPromptText");
  if (!dialog || !text) return;
  const promptInput = document.querySelector("#mobileV3PromptInput");
  const prompt = (promptInput?.value || mobileV3FullPrompt() || "").trim();
  globalThis.AlchemyLocale?.preserve(text, Boolean(prompt));
  text.textContent = prompt || "还没有可查看的完整提示词。";
  dialog.hidden = false;
  document.body.classList.add("modal-open");
  document.querySelector("#mobileV3FullPromptCloseBtn")?.focus({ preventScroll: true });
}

function closeMobileV3FullPrompt() {
  const dialog = document.querySelector("#mobileV3FullPromptDialog");
  if (dialog) dialog.hidden = true;
  document.body.classList.remove("modal-open");
}

function clearMobileV3PendingUploads({ render = false } = {}) {
  mobileV3State.files = [];
  mobileV3State.uploadedAssets = [];
  mobileV3State.uploadFingerprints = {};
  const input = document.querySelector("#mobileV3ReferenceInput");
  if (input) input.value = "";
  if (render) renderMobileV3ReferenceUploads();
}

function handleMobileV3ReferenceFiles(event) {
  const files = Array.from(event.target?.files || []).filter((file) => file?.type?.startsWith("image/"));
  if (!files.length) {
    updateMobileV3Status("没有选中可用图片");
    return;
  }
  mobileV3State.files = [...mobileV3State.files, ...files].slice(0, 6);
  mobileV3State.uploadedAssets = [];
  mobileV3State.uploadFingerprints = {};
  renderMobileV3ReferenceUploads();
  updateMobileV3Status(`已加入 ${mobileV3State.files.length} 张参考图`);
  if (event.target) event.target.value = "";
}

function removeMobileV3ReferenceUpload(index) {
  if (!Number.isInteger(index) || index < 0 || index >= mobileV3State.files.length) return;
  mobileV3State.files = mobileV3State.files.filter((_, itemIndex) => itemIndex !== index);
  mobileV3State.uploadedAssets = [];
  mobileV3State.uploadFingerprints = {};
  const input = document.querySelector("#mobileV3ReferenceInput");
  if (input) input.value = "";
  renderMobileV3ReferenceUploads();
  updateMobileV3Status(
    mobileV3State.files.length
      ? `已移除这张参考图，当前还有 ${mobileV3State.files.length} 张`
      : "参考图已清空",
  );
}

function renderMobileV3ReferenceUploads() {
  const list = document.querySelector("#mobileV3ReferenceUploadList");
  if (!list) return;
  list.innerHTML = "";
  list.classList.remove("empty-v2-list");
  list.classList.toggle("is-empty", mobileV3State.files.length === 0);
  updateMobileV3ReferencePriorityStatus();
  if (!mobileV3State.files.length) {
    list.textContent = "还没有上传参考图";
    return;
  }
  mobileV3State.files.forEach((file, index) => {
    const row = document.createElement("article");
    row.className = "v3-mobile-upload-row";
    const objectUrl = URL.createObjectURL(file);
    row.innerHTML = `
      <div class="v3-mobile-upload-thumb"><img src="${escapeHtml(objectUrl)}" alt="参考图 ${index + 1}" loading="lazy" decoding="async" /></div>
      <div>
        <strong>${escapeHtml(file.name || `参考图 ${index + 1}`)}</strong>
        <small>${escapeHtml(mobileV3FormatBytes(file.size || 0))}</small>
      </div>
      <button type="button" data-mobile-v3-remove-upload="${index}">移除</button>
    `;
    list.appendChild(row);
  });
}

function mobileV3FormatBytes(bytes) {
  const value = Number(bytes || 0);
  if (!Number.isFinite(value) || value <= 0) return "-";
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

async function createMobileV3ProjectFromHome() {
  const goalInput = document.querySelector("#mobileV3GoalInput");
  const goal = (goalInput?.value || "").trim();
  if (!goal) {
    updateMobileV3Status("先写一句这个项目想做什么。");
    goalInput?.focus();
    return;
  }
  updateMobileV3Status("正在创建项目");
  try {
    const template = mobileV3TemplateById(mobileV3State.selectedTemplate);
    if (!mobileV3State.templatesLoaded || mobileV3State.templatesError || !template?.project_can_create_jobs) {
      throw new Error("模板目录尚未确认，暂时不能创建项目。请刷新后重试。");
    }
    const payload = await mobileV3Request("/projects", {
      method: "POST",
      body: {
        user_goal: goal,
        title: goal.slice(0, 32),
        primary_template_id: template.template_id,
        metadata: {
          frontend_surface: "mobile_v3_project_mode",
          interaction_style: "mobile_project_card",
          v3_workspace: mobileV3State.workspaceMode === "professional" ? "professional" : "standard",
          selected_template_id: template.template_id,
          selected_scenario_id: mobileV3ScenarioForTemplate(template.template_id),
        },
      },
    });
    const project = mobileV3ProjectWithResponseMetadata(payload.project || payload, payload);
    applyMobileV3GenerationPreferences(project);
    mobileV3State.projects = [project, ...mobileV3State.projects.filter((item) => item.project_id !== project.project_id)];
    mobileV3State.loaded = true;
    renderMobileV3ProjectCards();
    openMobileV3ProjectDetail(project, { openComposer: true });
  } catch (error) {
    updateMobileV3Status(`创建失败：${friendlyError(error)}`);
  }
}

async function deleteMobileV3Project(projectId) {
  if (!projectId) return;
  const project = mobileV3FindProject(projectId) || mobileV3State.currentProject;
  const title = mobileV3ProjectTitle(project);
  const confirmationText = `确定删除「${title}」吗？\n\n这个项目和项目里的 V3 图片会被删除，用来释放服务器空间。此操作不可恢复。`;
  const ok = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!ok) return;
  try {
    setMobileV3LoadingLayer(true, "正在删除项目", "正在清理项目记录和对应图片。");
    await mobileV3Request(`/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
    mobileV3State.projects = (mobileV3State.projects || []).filter((item) => item?.project_id !== projectId);
    mobileV3State.outputs = (mobileV3State.outputs || []).filter((item) => String(item?.project_id || item?.metadata?.project_id || "") !== projectId);
    if (mobileV3State.currentProject?.project_id === projectId) {
      mobileV3State.currentProject = null;
      mobileV3State.currentTimeline = [];
      mobileV3State.activeGalleryProjectId = "";
      mobileV3State.files = [];
      mobileV3State.uploadedAssets = [];
      mobileV3State.uploadFingerprints = {};
    }
    persistMobileV3Caches();
    renderMobileV3ProjectCards();
    closeMobileSurface({ silent: true, fromHistory: true });
    updateMobileV3Status("项目已删除，相关图片已清理。");
  } catch (error) {
    updateMobileV3Status(`项目删除失败：${friendlyError(error)}`);
  } finally {
    setMobileV3LoadingLayer(false);
  }
}

function mobileV3ScenarioForTemplate(templateId) {
  if (templateId === "ecommerce_template") return "ecommerce";
  if (templateId === "photographer_template") return "photography";
  return "general_creative";
}

function mobileV3EcommerceReceiptForProject(project = mobileV3State.currentProject) {
  const receipt = mobileV3State.ecommerceSubmissionReceipt;
  const projectId = String(project?.project_id || "").trim();
  const isEcommerce = mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce";
  if (!isEcommerce || !projectId || receipt?.projectId !== projectId || !receipt?.jobId) return null;
  return receipt;
}

function mobileV3EcommerceSubmissionErrorForProject(project = mobileV3State.currentProject) {
  return Boolean(
    mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce"
      && project?.project_id
      && mobileV3State.ecommerceSubmissionErrorProjectId === project.project_id,
  );
}

function mobileV3SetEcommerceSubmissionReceipt(projectId, jobId) {
  if (!projectId || !jobId) return;
  mobileV3State.ecommerceSubmissionReceipt = { projectId: String(projectId), jobId: String(jobId) };
}

function mobileV3StartEcommerceGenerationSession(projectId) {
  const normalizedProjectId = String(projectId || "").trim();
  const receipt = {
    projectId: normalizedProjectId,
    epoch: Number(mobileV3State.ecommerceGenerationEpoch || 0) + 1,
  };
  mobileV3State.ecommerceGenerationEpoch = receipt.epoch;
  mobileV3State.ecommerceGenerationSession = receipt;
  mobileV3State.ecommerceRecoveryEpoch += 1;
  mobileV3State.ecommerceSubmissionReceipt = null;
  mobileV3State.ecommerceSubmissionDiagnostic = "";
  mobileV3State.ecommerceSubmissionErrorProjectId = "";
  mobileV3State.currentJob = null;
  mobileV3State.selectedResult = null;
  clearMobileV3Progress();
  setMobileV3Busy(false);
  updateMobileV3Status("");
  if (String(mobileV3State.currentProject?.project_id || "") === normalizedProjectId) {
    mobileV3State.currentProject = {
      ...mobileV3State.currentProject,
      metadata: {
        ...(mobileV3State.currentProject.metadata || {}),
        current_operation: {
          state: "planning",
          terminal: false,
          pending: true,
          next_actions: [],
        },
      },
    };
  }
  renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
  return receipt;
}

function mobileV3EcommerceGenerationSessionOwns(receipt) {
  return Boolean(
    receipt
      && mobileV3State.ecommerceGenerationSession
      && mobileV3State.ecommerceGenerationEpoch === receipt.epoch
      && mobileV3State.ecommerceGenerationSession.projectId === receipt.projectId
      && String(mobileV3State.currentProject?.project_id || "") === receipt.projectId,
  );
}

function mobileV3GenerationSessionOwns(shouldContinue) {
  return typeof shouldContinue !== "function" || shouldContinue();
}

function mobileV3StartEcommerceRecovery(projectId, jobId) {
  const existing = mobileV3State.ecommerceGenerationSession;
  const receipt = (
    existing && String(existing.projectId || "") === String(projectId || "")
      ? existing
      : mobileV3StartEcommerceGenerationSession(projectId)
  );
  const normalizedJobId = String(jobId || "").trim();
  if (normalizedJobId) mobileV3SetEcommerceSubmissionReceipt(receipt.projectId, normalizedJobId);
  return { ...receipt, jobId: normalizedJobId };
}

function mobileV3RecoveryOwns(receipt) {
  return Boolean(
    receipt
      && mobileV3EcommerceGenerationSessionOwns(receipt)
      && (
        !receipt.jobId
        || (
          mobileV3State.ecommerceSubmissionReceipt?.projectId === receipt.projectId
          && mobileV3State.ecommerceSubmissionReceipt?.jobId === receipt.jobId
        )
      )
      && !mobileV3IsActiveEcommerceTerminalReceipt(),
  );
}

function mobileV3IsTerminalJob(job) {
  return ["blocked", "failed", "not_found"].includes(String(job?.status || "").trim().toLowerCase());
}

function mobileV3IsActiveEcommerceTerminalReceipt(job = mobileV3State.currentJob, project = mobileV3State.currentProject) {
  const receipt = mobileV3EcommerceReceiptForProject(project);
  return Boolean(receipt && String(job?.job_id || "") === receipt.jobId && mobileV3IsTerminalJob(job));
}

function mobileV3EcommerceTerminalMessage(job) {
  if (job?.metadata?.image_billing?.status === "blocked") return mobileV3ImageBillingNotice(job);
  if (mobileV3JobNeedsProductInputReview(job)) return mobileV3EcommerceNeedsInputMessage();
  return "本次没有交付图片。项目和原始参考已保留，请确认需求后再手动生成。";
}

function mobileV3SettleEcommerceTerminalReceipt(job) {
  if (!mobileV3IsActiveEcommerceTerminalReceipt(job)) return false;
  mobileV3State.ecommerceRecoveryEpoch += 1;
  mobileV3State.currentJob = job;
  const message = mobileV3EcommerceTerminalMessage(job);
  setMobileV3Busy(false);
  setMobileV3Progress("failed", message);
  updateMobileV3Status(message);
  return true;
}

function mobileV3SettleEcommerceDeliveryRouteUnavailable(project = mobileV3State.currentProject) {
  if (!mobileV3EcommerceDeliveryRouteUnavailableOperation(project)) return false;
  mobileV3State.ecommerceRecoveryEpoch += 1;
  mobileV3State.ecommerceSubmissionReceipt = null;
  mobileV3State.currentJob = null;
  mobileV3State.selectedResult = null;
  setMobileV3Busy(false);
  setMobileV3Progress("failed", "当前交付路线不可用。项目和原始参考已保留，请查看交付选项。");
  updateMobileV3Status("当前交付路线不可用。项目和原始参考已保留，请查看交付选项。");
  return true;
}

function mobileV3SettleEcommerceAmbiguousProviderRequestHold(project = mobileV3State.currentProject) {
  if (!mobileV3EcommerceAmbiguousProviderRequestHoldOperation(project)) return false;
  mobileV3State.ecommerceRecoveryEpoch += 1;
  mobileV3State.ecommerceSubmissionReceipt = null;
  mobileV3State.currentJob = null;
  mobileV3State.selectedResult = null;
  setMobileV3Busy(false);
  clearMobileV3Progress();
  mobileV3State.progressStage = "failed";
  mobileV3State.progressStageKey = "failed";
  setMobileV3Progress("failed", "本次请求未进入交付。项目原图和人物绑定已保留，请查看生成条件。");
  updateMobileV3Status("请确认项目原图、人物绑定和需求后，再明确点击生成。系统不会自动重新提交。");
  return true;
}

function mobileV3SettleEcommerceSubmissionError(error) {
  mobileV3State.ecommerceSubmissionDiagnostic = String(error?.message || error || "");
  mobileV3State.ecommerceRecoveryEpoch += 1;
  mobileV3State.ecommerceSubmissionReceipt = null;
  mobileV3State.ecommerceSubmissionErrorProjectId = mobileV3State.currentProject?.project_id || "";
  mobileV3State.currentJob = null;
  setMobileV3Busy(false);
  setMobileV3Progress("failed", "本次提交未完成。项目和原始参考已保留，请确认需求后再次尝试。");
  updateMobileV3Status("本次提交未完成。项目和原始参考已保留，请确认需求后再次尝试。");
  renderMobileV3ProjectCurrentOperation();
  renderMobileV3ProjectOutputs();
}

function mobileV3TemplateIdForScenario(scenarioId) {
  if (scenarioId === "ecommerce") return "ecommerce_template";
  if (scenarioId === "photography") return "photographer_template";
  return "general_template";
}

function mobileV3BackendVariationMode(mode, prompt = "", options = {}) {
  const canonical = mobileV3CanonicalVariationMode(mode);
  if (canonical !== "auto") return canonical;
  return mobileV3InferVariationMode(prompt, options);
}

function mobileV3InferVariationMode(prompt, { requestedCount = null, hasReference = false, selectedSize = "" } = {}) {
  return alchemyGeneralVariationMode(prompt, {
    requestedCount: requestedCount ?? mobileV3State.generationCount, hasReference, selectedSize,
  });
}

function mobileV3VariationModeLabel(mode) {
  const labels = {
    selection_candidates: "相似备选",
    delivery_suite: "套图扩展",
    creative_exploration: "创意探索",
    format_layout_adaptation: "尺寸/版式适配",
  };
  return labels[mobileV3CanonicalVariationMode(mode)] || "自动判断";
}

function mobileV3FileFingerprint(file) {
  return `${file.name || "asset"}|${file.size || 0}|${file.lastModified || 0}`;
}

function mobileV3UploadRole(file = null) {
  const scenarioId = mobileV3ScenarioForTemplate(mobileV3State.currentProject?.primary_template_id || mobileV3State.selectedTemplate);
  if (scenarioId === "ecommerce") return "product_reference";
  if (scenarioId === "photography") return mobileV3State.selectedPhotographyReferenceRole || "unknown_reference";
  const text = [document.querySelector("#mobileV3PromptInput")?.value, mobileV3ProjectGoal(mobileV3State.currentProject), file?.name].filter(Boolean).join(" ");
  if (/(portrait|person|woman|girl|man|model|face|beauty|headshot|人物|人像|真人|写真|模特|美女|女性|女生|男性|脸)/i.test(text)) return "face_reference";
  return "unknown_reference";
}

function mobileV3AdvancedReferenceControlsPayload() {
  return {
    preserve_person_identity: Boolean(document.querySelector("#mobileV3PreservePersonIdentityInput")?.checked),
    preserve_product_appearance: Boolean(document.querySelector("#mobileV3PreserveProductAppearanceInput")?.checked),
    preserve_scene_consistency: Boolean(document.querySelector("#mobileV3PreserveSceneConsistencyInput")?.checked),
  };
}

function updateMobileV3ReferencePriorityStatus() {
  const status = document.querySelector("#mobileV3ReferencePriorityStatus");
  if (!status) return;
  const hasReference = Boolean(
    mobileV3State.files?.length
      || mobileV3State.uploadedAssets?.length
      || mobileV3UsefulReferences(mobileV3State.currentProject).length
  );
  const controls = mobileV3AdvancedReferenceControlsPayload();
  if (!hasReference) {
    status.textContent = "上传参考图后，可优先保持人物、物品或场景一致";
    return;
  }
  if (controls.preserve_person_identity) {
    status.textContent = "已保持同一个人的长相，造型和场景按本次要求";
    return;
  }
  if (controls.preserve_product_appearance || controls.preserve_scene_consistency) {
    status.textContent = "已开启参考图一致性";
    return;
  }
  status.textContent = "参考图会作为普通画面参考";
}

async function uploadMobileV3Files() {
  if (!mobileV3State.files.length) {
    mobileV3State.uploadedAssets = [];
    mobileV3State.uploadFingerprints = {};
    return [];
  }
  const uploaded = [];
  const cache = { ...mobileV3State.uploadFingerprints };
  for (const file of mobileV3State.files) {
    const fingerprint = mobileV3FileFingerprint(file);
    if (cache[fingerprint]) {
      uploaded.push(cache[fingerprint]);
      continue;
    }
    setMobileV3Progress("uploading", `正在上传 ${file.name || "参考图"}`);
    const role = mobileV3UploadRole(file);
    const created = await mobileV3Request("/uploads", {
      method: "POST",
      body: {
        filename: file.name || "reference.png",
        mime_type: file.type || "image/png",
        size_bytes: file.size || 0,
        role,
        metadata: {
          frontend_surface: "mobile_v3_project_mode",
          frontend_fingerprint: fingerprint,
          selected_upload_role: role,
        },
      },
    });
    await request(created.upload_url || `${mobileV3ApiBase}/uploads/${encodeURIComponent(created.asset_id)}/content`, {
      method: "PUT",
      body: {
        content_base64: await fileToBase64(file),
        mime_type: file.type || created.mime_type || "image/png",
      },
    });
    const ready = await mobileV3Request(`/uploads/${encodeURIComponent(created.asset_id)}/complete`, { method: "POST" });
    cache[fingerprint] = ready;
    uploaded.push(ready);
  }
  mobileV3State.uploadFingerprints = cache;
  mobileV3State.uploadedAssets = uploaded;
  return uploaded;
}

function buildMobileV3JobPayload(uploadedAssets = mobileV3State.uploadedAssets) {
  const project = mobileV3State.currentProject;
  if (!project?.project_id) throw new Error("请先打开一个 V3 项目");
  const promptInput = document.querySelector("#mobileV3PromptInput");
  const userInput = (promptInput?.value || mobileV3ProjectGoal(project) || "").trim();
  if (!userInput) throw new Error("请先写一句这次想继续做什么");
  const projectTemplateId = String(project.primary_template_id || project.template_id || "").trim();
  if (!projectTemplateId) throw new Error("项目类型还没有确认。请返回项目列表重新打开。 ");
  const scenarioId = mobileV3ScenarioForTemplate(projectTemplateId);
  const templateId = mobileV3TemplateIdForScenario(scenarioId);
  if (templateId !== projectTemplateId) throw new Error("项目类型与当前页面不一致。请重新打开项目。 ");
  const requestedCount = scenarioId === "photography"
    ? (mobileV3State.selectedPhotographyMode === "professional_set" ? 3 : 1)
    : mobileV3BoundedCount(
        Number.isFinite(Number.parseInt(String(mobileV3State.generationCount ?? ""), 10))
          ? mobileV3State.generationCount
          : document.querySelector("#mobileV3CountInput")?.value || 1,
        project.primary_template_id || mobileV3State.selectedTemplate || "general_template",
      );
  const count = requestedCount;
  const selectedMode = mobileV3CanonicalVariationMode(mobileV3State.selectedMode || "auto");
  const size = mobileV3State.selectedSize || "";
  const existingReferences = mobileV3UsefulReferences(mobileV3State.currentProject);
  const hasReferenceForVariation = Boolean(
    uploadedAssets.length || existingReferences.length,
  );
  const variationInferenceOptions = {
    requestedCount: count,
    hasReference: hasReferenceForVariation,
    selectedSize: size,
  };
  const inferredMode = scenarioId === "general_creative"
    ? mobileV3InferVariationMode(userInput, variationInferenceOptions)
    : "";
  const effectiveMode = scenarioId === "general_creative"
    ? mobileV3BackendVariationMode(selectedMode, userInput, variationInferenceOptions)
    : "";
  const generationPreferences = scenarioId === "general_creative"
    ? {
        variation_mode: selectedMode,
        variation_mode_override: selectedMode !== "auto" ? selectedMode : null,
        inferred_variation_mode: inferredMode,
        effective_variation_mode: effectiveMode,
        variation_mode_source: selectedMode === "auto" ? "auto" : "manual",
        requested_image_count: count,
        requested_image_size: size || null,
      }
    : scenarioId === "photography"
      ? {
          selected_mode_id: mobileV3State.selectedPhotographyMode,
          selected_preset_id: mobileV3State.selectedPhotographyMode,
          scene_domain: mobileV3State.selectedPhotographyScene,
          reference_role: mobileV3State.selectedPhotographyReferenceRole,
          requested_image_count: count,
          requested_image_size: size || null,
        }
      : undefined;
  const advancedReferenceControls = ["general_creative", "ecommerce"].includes(scenarioId)
    ? mobileV3AdvancedReferenceControlsPayload()
    : undefined;
  const photographerProfile = scenarioId === "photography"
    ? (mobileV3State.photographerProfiles.find((item) => item.profile_id === mobileV3State.selectedPhotographerProfileId)
      || (mobileV3State.photographerProfilesLoaded && mobileV3State.selectedPhotographerProfileId === "general_photography"
        ? { profile_id: "general_photography", binding_mode: "general" }
        : null))
    : null;
  const namedProfileConfirmed = photographerProfile?.binding_mode === "named"
    && mobileV3State.confirmedPhotographerProfileId === photographerProfile.profile_id
    && mobileV3State.confirmedPhotographerProfileVersion === (photographerProfile.profile_version || "");
  if (scenarioId === "photography" && mobileV3State.photographerProfilesError) {
    throw new Error("摄影师档案暂时无法读取。为避免误绑档案，请刷新后重试。 ");
  }
  if (scenarioId === "photography" && photographerProfile?.binding_mode === "named" && !namedProfileConfirmed) {
    throw new Error("请先确认要使用的摄影师档案及其版本，或改选通用摄影。 ");
  }
  if (scenarioId === "photography" && !photographerProfile) {
    throw new Error("请等待摄影师档案加载完成后再生成。 ");
  }
  const hasPhotographyReference = Boolean(uploadedAssets.length || existingReferences.length);
  if (scenarioId === "photography" && mobileV3State.selectedPhotographyMode === "reference_reshoot" && !hasPhotographyReference) {
    throw new Error("参考重拍需要先上传一张参考图。 ");
  }
  return {
    user_input: userInput,
    template_id: templateId,
    photographer_profile_id: scenarioId === "photography" ? photographerProfile.profile_id : undefined,
    photographer_profile_selection_source: namedProfileConfirmed ? "user_explicit_ui" : undefined,
    uploaded_asset_ids: uploadedAssets.map((asset) => asset.asset_id).filter(Boolean),
    use_project_context: true,
    advanced_reference_controls: advancedReferenceControls,
    metadata: {
      frontend_surface: "mobile_v3_project_mode",
      interaction_style: "mobile_project_card",
      advanced_reference_controls: advancedReferenceControls,
      selected_mode_id: scenarioId === "photography" ? mobileV3State.selectedPhotographyMode : undefined,
      selected_preset_id: scenarioId === "photography" ? mobileV3State.selectedPhotographyMode : undefined,
      variation_mode: scenarioId === "general_creative" ? selectedMode : undefined,
      variation_mode_override: scenarioId === "general_creative" && selectedMode !== "auto"
        ? selectedMode
        : undefined,
      inferred_variation_mode: scenarioId === "general_creative" ? inferredMode : undefined,
      effective_variation_mode: scenarioId === "general_creative" ? effectiveMode : undefined,
      variation_mode_source: scenarioId === "general_creative" ? (selectedMode === "auto" ? "auto" : "manual") : undefined,
      variation_mode_label: scenarioId === "general_creative" ? mobileV3VariationModeLabel(effectiveMode) : undefined,
      generation_preferences: generationPreferences,
      requested_image_count: count,
      requested_image_size: size || undefined,
      requested_aspect_label: mobileV3SizeLabel(size),
      v3_user_initiated_generation: true,
      v3_retry_after_terminal_job_id: (
        mobileV3State.currentJob?.job_id
        && ["generated", "selected", "ready", "blocked", "failed", "not_found"].includes(
          String(mobileV3State.currentJob?.status || "").trim().toLowerCase(),
        )
        && !(
          (Array.isArray(mobileV3State.currentJob?.candidates) && mobileV3State.currentJob.candidates.length)
          || (Array.isArray(mobileV3State.currentJob?.asset_series) && mobileV3State.currentJob.asset_series.length)
        )
          ? mobileV3State.currentJob.job_id
          : undefined
      ),
      scene_domain: scenarioId === "photography" ? mobileV3State.selectedPhotographyScene : undefined,
      photography_reference_role: scenarioId === "photography" && hasPhotographyReference ? mobileV3State.selectedPhotographyReferenceRole : undefined,
      reference_files: uploadedAssets.map((asset) => ({
        asset_id: asset.asset_id,
        name: asset.filename,
        type: asset.mime_type,
        size: asset.size_bytes,
        role: asset.role,
        content_url: asset.content_url,
      })),
    },
    auto_generate: {
      quality_mode: "standard",
      metadata: {
        frontend_surface: "mobile_v3_project_mode",
        require_real_images: true,
        requested_image_count: count,
        requested_image_size: size || null,
        advanced_reference_controls: advancedReferenceControls,
        variation_mode: scenarioId === "general_creative" ? selectedMode : undefined,
        variation_mode_override: scenarioId === "general_creative" && selectedMode !== "auto"
          ? selectedMode
          : undefined,
        inferred_variation_mode: scenarioId === "general_creative" ? inferredMode : undefined,
        effective_variation_mode: scenarioId === "general_creative" ? effectiveMode : undefined,
        variation_mode_source: scenarioId === "general_creative" ? (selectedMode === "auto" ? "auto" : "manual") : undefined,
        generation_preferences: generationPreferences,
      },
    },
  };
}

function mobileV3SizeLabel(size) {
  const labels = { "1024x1536": "竖版", "1024x1024": "方图", "1536x1024": "横版" };
  return labels[size] || "自动";
}

function mobileV3PlanningOperation(project = mobileV3State.currentProject) {
  const operation = mobileV3ProjectCurrentOperation(project);
  return ["planning", "planning_failed"].includes(String(operation?.state || "").trim().toLowerCase())
    ? operation
    : null;
}

function mobileV3PlanningFailureMessage(operation) {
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

async function recoverMobileV3PlannedJob(projectId, operationId, { shouldContinue = null } = {}) {
  const cleanOperationId = String(operationId || "").trim();
  if (!cleanOperationId) return { operation: null, job: null };
  const operationEndpoint = `/projects/${encodeURIComponent(projectId)}/planning-operations/${encodeURIComponent(cleanOperationId)}`;
  for (let attempt = 1; mobileV3GenerationSessionOwns(shouldContinue); attempt += 1) {
    const delay = attempt === 1 ? 450 : attempt <= 12 ? 2500 : 10000;
    await new Promise((resolve) => window.setTimeout(resolve, delay));
    if (!mobileV3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
    try {
      const operation = await readWithTimeout(mobileV3Request, operationEndpoint);
      if (!mobileV3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
      if (operation?.state === "planning_failed") {
        if (operation.operation_id !== cleanOperationId) continue;
        const payload = await mobileV3Request(`/projects/${encodeURIComponent(projectId)}`).catch(() => null);
        if (!mobileV3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
        if (payload) {
          const project = mobileV3ProjectWithResponseMetadata(payload.project || payload, payload);
          if (project?.project_id === projectId) {
            mobileV3State.currentProject = project;
            applyMobileV3GenerationPreferences(project);
            mobileV3MergeProjectOutputs(projectId, payload?.metadata?.project_outputs || []);
            renderMobileV3ProjectCurrentOperation(project);
          }
        }
        return { operation, job: null };
      }
      if (operation?.state === "completed" && operation.operation_id === cleanOperationId) {
        const jobId = String(operation.job_id || "").trim();
        if (!jobId) throw new Error("v3_planning_operation_job_missing");
        const job = await readWithTimeout(mobileV3Request, `/jobs/${encodeURIComponent(jobId)}`);
        if (!mobileV3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
        if ((job?.job_id || job?.job?.job_id || job?.id) !== jobId) continue;
        return { operation: null, job };
      }
      if (operation?.operation_id !== cleanOperationId || operation?.state !== "planning") continue;
      setMobileV3Progress("planning", `V3 正在整理本次画面方向，已刷新 ${attempt} 次`);
    } catch (_error) {
      if (!mobileV3GenerationSessionOwns(shouldContinue)) return { operation: null, job: null };
      setMobileV3Progress("planning", `正在核对后台规划进度，已刷新 ${attempt} 次`);
    }
  }
  return { operation: null, job: null };
}

async function generateMobileV3Job() {
  if (mobileV3State.busy) return;
  if (!mobileV3State.currentProject?.project_id) {
    updateMobileV3Status("请先打开一个项目");
    return;
  }
  if (!String(mobileV3State.currentProject.primary_template_id || mobileV3State.currentProject.template_id || "").trim()) {
    updateMobileV3Status("项目类型待确认；当前只能查看项目内容，不能继续生成。");
    return;
  }
  const projectId = mobileV3State.currentProject.project_id;
  if (mobileV3State.followingGeneration?.projectId === projectId) return;
  if (globalThis.AlchemyReceipts?.original?.("v3", projectId)) {
    globalThis.AlchemyReceipts.renderOriginals();
    return;
  }
  const scenarioId = mobileV3ScenarioForTemplate(mobileV3State.currentProject?.primary_template_id || mobileV3State.selectedTemplate);
  let ecommerceSession = null;
  if (scenarioId === "ecommerce") {
    ecommerceSession = mobileV3StartEcommerceGenerationSession(projectId);
  }
  const follow = { projectId };
  mobileV3State.followingGeneration = follow;
  const shouldContinue = () => mobileV3State.followingGeneration === follow
    && mobileV3State.currentProject?.project_id === projectId
    && (!ecommerceSession || mobileV3EcommerceGenerationSessionOwns(ecommerceSession));
  const count = scenarioId === "photography"
    ? (mobileV3State.selectedPhotographyMode === "professional_set" ? 3 : 1)
    : mobileV3BoundedCount(
        Number.isFinite(Number.parseInt(String(mobileV3State.generationCount ?? ""), 10))
          ? mobileV3State.generationCount
          : document.querySelector("#mobileV3CountInput")?.value || 1,
      );
  try {
    setMobileV3Busy(true);
    mobileV3State.progressStartedAt = Date.now();
    setMobileV3Progress("uploading", mobileV3State.files.length ? "正在上传参考图" : "正在准备项目上下文");
    const uploadedAssets = await uploadMobileV3Files();
    if (!shouldContinue()) return;
    setMobileV3Progress("planning", "V3 正在理解需求并整理画面方向");
    const payload = buildMobileV3JobPayload(uploadedAssets);
    let created = await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/jobs`, { method: "POST", body: payload, taskSubmission: "v3" });
    if (!shouldContinue()) return;
    if (uploadedAssets.length && (created?.job_id || created?.job?.job_id || created?.id || created?.metadata?.current_operation?.operation_id)) clearMobileV3PendingUploads({ render: true });
    mobileV3State.currentJob = created;
    mobileV3State.currentProject = mobileV3ProjectWithResponseMetadata(mobileV3State.currentProject, created);
    if (String(created?.status || "").trim().toLowerCase() === "planning" && !String(created?.job_id || created?.job?.job_id || created?.id || "").trim()) {
      const operationId = String(created?.metadata?.current_operation?.operation_id || "").trim();
      mobileV3State.currentJob = null;
      renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
      if (!operationId) {
        updateMobileV3Status("后台已接受规划请求，但没有返回本次操作编号。项目已保留，请刷新项目状态后再试。");
        return;
      }
      const planningResult = await recoverMobileV3PlannedJob(projectId, operationId, { shouldContinue });
      if (!shouldContinue()) return;
      if (!planningResult?.job) {
        if (planningResult?.operation?.state === "planning_failed") {
          globalThis.AlchemyReceipts?.observe?.("v3", projectId, planningResult.operation, operationId);
          updateMobileV3Status(mobileV3PlanningFailureMessage(planningResult.operation));
        }
        return;
      }
      created = planningResult.job;
      globalThis.AlchemyReceipts?.observe?.("v3", projectId, created, operationId);
      mobileV3State.currentJob = created;
      mobileV3State.currentProject = mobileV3ProjectWithResponseMetadata(mobileV3State.currentProject, created);
      const pendingOperation = mobileV3State.currentProject?.metadata?.current_operation;
      if (pendingOperation?.operation_id === operationId && pendingOperation.state === "planning") {
        mobileV3State.currentProject = mobileV3ProjectWithResponseMetadata(mobileV3State.currentProject, {
          metadata: { current_operation: null },
        });
      }
      renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
    }
    const jobId = created.job_id || created.job?.job_id || created.id;
    if (scenarioId === "ecommerce" && jobId) mobileV3SetEcommerceSubmissionReceipt(projectId, jobId);
    if (mobileV3JobNeedsProductInputReview(created)) {
      mobileV3MergeProjectOutputs(projectId, created?.metadata?.project_outputs || []);
      renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
      renderMobileV3ProjectOutputs(mobileV3State.currentProject);
      const message = mobileV3EcommerceNeedsInputMessage();
      setMobileV3Progress("failed", message);
      updateMobileV3Status(message);
      return;
    }
    mobileV3MergeProjectOutputs(projectId, created?.metadata?.project_outputs || []);
    renderMobileV3ProjectOutputs(mobileV3State.currentProject);
    if (mobileV3IsTerminalJob(created)) {
      renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
      mobileV3SettleEcommerceTerminalReceipt(created);
      if (created.metadata?.image_billing?.status === "blocked") {
        const message = mobileV3ImageBillingNotice(created);
        setMobileV3Progress("failed", message);
        updateMobileV3Status(message);
        return;
      }
      await showMobileV3FinishedResults(projectId, created, shouldContinue);
      return;
    }
    let finalJob = created;
    if (!mobileV3JobHasTerminalOutcome(created)) {
      setMobileV3Progress("generating", `已提交生成，正在等待 ${count} 张图片`);
      const recoveryReceipt = scenarioId === "ecommerce" ? mobileV3StartEcommerceRecovery(projectId, jobId) : null;
      finalJob = await recoverMobileV3GeneratedJob(projectId, jobId, {
        expectedCount: count, initialJob: created, recoveryReceipt, shouldContinue, followToTerminal: true,
      });
    }
    if (!shouldContinue()) return;
    if (!finalJob) return;
    globalThis.AlchemyReceipts?.observe?.("v3", projectId, finalJob);
    mobileV3State.currentJob = finalJob;
    renderMobileV3ProjectCurrentOperation(mobileV3State.currentProject);
    renderMobileV3ProjectOutputs(mobileV3State.currentProject);
    const deliveryWithheld = mobileV3JobDeliveryWithheld(finalJob);
    const partialDeliveryNotice = mobileV3FormalPartialDeliveryNotice(finalJob);
    const terminalFailure = mobileV3IsTerminalJob(finalJob);
    const billingNotice = finalJob?.metadata?.image_billing ? mobileV3ImageBillingNotice(finalJob) : "";
    const paidDeliveryNotice = !terminalFailure && !deliveryWithheld && billingNotice
      ? [partialDeliveryNotice, billingNotice].filter(Boolean).join(" ")
      : "";
    const progressNotice = terminalFailure
      ? (billingNotice || "本次没有交付图片，项目记录已保留。")
      : deliveryWithheld
        ? mobileV3JobFinalDeliveryNotice(finalJob)
        : partialDeliveryNotice || "生成完成";
    const statusNotice = terminalFailure
      ? mobileV3EcommerceTerminalMessage(finalJob)
      : deliveryWithheld
        ? mobileV3JobFinalDeliveryNotice(finalJob)
        : partialDeliveryNotice || "生成完成";
    if (terminalFailure) mobileV3SettleEcommerceTerminalReceipt(finalJob);
    setMobileV3Progress(
      terminalFailure ? "failed" : deliveryWithheld ? "review_blocked" : "completed",
      paidDeliveryNotice || progressNotice,
    );
    updateMobileV3Status(paidDeliveryNotice || statusNotice);
    await showMobileV3FinishedResults(projectId, finalJob, shouldContinue);
  } catch (error) {
    if (!shouldContinue()) return;
    if (error?.pendingReceipt) {
      updateMobileV3Status(error.message);
      return;
    }
    if (error?.status === 409 && error.message.includes("workbench_project_planning_in_progress")) {
      if (scenarioId === "ecommerce") mobileV3SettleEcommerceSubmissionError(error);
      const message = "项目正在规划，本次需求尚未提交。草稿和参考图已保留，请稍后重试。";
      setMobileV3Progress("failed", message);
      updateMobileV3Status(message);
      return;
    }
    if (scenarioId === "ecommerce") {
      mobileV3SettleEcommerceSubmissionError(error);
      return;
    }
    setMobileV3Progress("failed", `生成失败：${friendlyError(error)}`);
    updateMobileV3Status(`生成失败：${friendlyError(error)}`);
  } finally {
    if (mobileV3State.followingGeneration === follow) {
      mobileV3State.followingGeneration = null;
      if (!ecommerceSession || mobileV3EcommerceGenerationSessionOwns(ecommerceSession)) setMobileV3Busy(false);
      globalThis.AlchemyReceipts?.renderOriginals?.();
    }
  }
}

async function showMobileV3FinishedResults(projectId, job, shouldContinue) {
  const delivery = job?.metadata?.final_delivery;
  const billing = job?.metadata?.image_billing?.status;
  const ready = delivery?.automatic_delivery_available === true
    && ["generated", "selected"].includes(job.status)
    && !["blocked", "pending", "checking"].includes(billing);
  if (ready && mobileV3GenerationSessionOwns(shouldContinue)
    && mobileV3State.currentProject?.project_id === projectId) {
    // The terminal status already applies review and settlement to its public candidates.
    const batch = mobileV3DedupeOutputItems((job.candidates || [])
      .filter((item) => item.output_id && item.thumbnail_url));
    if (batch.length && batch.length === delivery.final_delivery_output_count) {
      const ids = new Set(batch.map((item) => item.output_id));
      mobileV3State.outputs = [
        ...batch.map((item) => ({ ...item, project_id: projectId, job_id: job.job_id, delivery_state: "final_delivery" })),
        ...mobileV3State.outputs.filter((item) => !ids.has(item.output_id)),
      ];
      renderMobileV3ProjectOutputs(mobileV3State.currentProject);
      renderMobileV3ProjectCards();
      persistMobileV3Caches();
      focusMobileV3FinishedResult(projectId, job, shouldContinue);
      if (!delivery.partial_delivery && !delivery.manual_confirmation_required) return;
    }
  }
  await loadMobileV3ProjectOutputs(projectId, { limit: 120, shouldContinue, preserveOnError: ready });
  focusMobileV3FinishedResult(projectId, job, shouldContinue);
}

function focusMobileV3FinishedResult(projectId, job, shouldContinue) {
  if (!mobileV3GenerationSessionOwns(shouldContinue)
    || mobileV3State.currentProject?.project_id !== projectId
    || document.body.dataset.mobileActiveSurface !== "v3-compose") return;

  const jobId = String(job?.job_id || "").trim();
  if (!jobId) return;
  const outputId = (item) => item?.output_id || item?.metadata?.output_id || "";
  const outputIds = new Set([
    ...(job.candidates || []),
    ...(job.asset_series || []),
  ].map(outputId).filter(Boolean));
  const buttons = [...document.querySelectorAll("#mobileV3OutputGrid [data-mobile-v3-gallery-preview]")];
  const results = buttons.filter((button) => {
    if (button.closest(".v3-mobile-output-card.history-only")) return false;
    const item = button.__mobileV3OutputItem;
    const itemJobId = String(item?.job_id || item?.metadata?.job_id || item?.related_job_id || "").trim();
    return itemJobId ? itemJobId === jobId : outputIds.has(outputId(item));
  });
  const target = results.find((button) => button.dataset.mobileV3ReviewOnly !== "true") || results[0];
  if (!target) return;
  openMobileSurface("v3-project-detail");
  target.closest(".v3-mobile-output-card")?.scrollIntoView({ block: "start" });
  target.focus({ preventScroll: true });
}

async function recoverMobileV3GeneratedJob(
  projectId, jobId,
  { expectedCount = 1, initialJob = null, recoveryReceipt = null, shouldContinue = null, followToTerminal = false } = {},
) {
  if (!jobId) return initialJob || {};
  const ownsRecovery = () => mobileV3GenerationSessionOwns(shouldContinue)
    && (!recoveryReceipt || mobileV3RecoveryOwns(recoveryReceipt));
  let lastJob = initialJob || {};
  // Preserve the former five-minute foreground observation window with adaptive polling.
  let recoveryAttemptLimit = 66;
  for (let attempt = 1; followToTerminal || attempt <= recoveryAttemptLimit || lastJob?.metadata?.image_billing?.status === "pending"; attempt += 1) {
    if (!ownsRecovery()) return null;
    await new Promise((resolve) => window.setTimeout(resolve, mobileV3RecoveryDelayMs(attempt)));
    if (!ownsRecovery()) return null;
    let statusReadFailed = true;
    try {
      const job = await readWithTimeout(mobileV3Request, `/jobs/${encodeURIComponent(jobId)}`);
      if (!ownsRecovery()) return null;
      if (followToTerminal && (job?.job_id || job?.job?.job_id || job?.id) !== jobId) continue;
      lastJob = job;
      if (globalThis.syncAlchemySettlement?.("V3", job, mobileV3Request)) {
        await globalThis.waitForAlchemySettlement("V3", job);
        continue;
      }
      statusReadFailed = false;
      if (mobileV3JobHasTerminalOutcome(lastJob)) {
        if (Array.isArray(lastJob?.metadata?.project_outputs)) {
          mobileV3MergeProjectOutputs(projectId, lastJob.metadata.project_outputs);
        }
        if (!followToTerminal) {
          await loadMobileV3ProjectOutputs(projectId, { limit: 120, shouldContinue: ownsRecovery });
          if (!ownsRecovery()) return null;
        }
        mobileV3SettleEcommerceTerminalReceipt(lastJob);
        return lastJob;
      }
      if (lastJob?.metadata?.image_billing?.status === "pending"
        || ["generating", "finalizing", "planned", "queued"].includes(lastJob?.status)) {
        recoveryAttemptLimit = Math.max(
          recoveryAttemptLimit,
          mobileV3RecoveryAttemptLimitForServerWatchdog(lastJob, attempt),
        );
        const progress = mobileV3RecoveryProgressPresentation(lastJob, attempt);
        setMobileV3Progress(progress.stageKey, progress.detail);
        continue;
      }
      if (followToTerminal) continue;
      mobileV3MergeProjectOutputs(projectId, lastJob?.metadata?.project_outputs || []);
      await loadMobileV3ProjectOutputs(projectId, {
        limit: 120,
        shouldContinue: ownsRecovery,
      });
      if (!ownsRecovery()) return null;
      const jobOutputs = mobileV3FinalOutputsForProject(projectId).filter((item) => item?.job_id === jobId || item?.metadata?.job_id === jobId);
      if (jobOutputs.length >= expectedCount) return { ...lastJob, metadata: { ...(lastJob?.metadata || {}), project_outputs: jobOutputs } };
      if (["blocked", "failed", "not_found"].includes(lastJob?.status)) {
        const recovered = mobileV3RecoveredJobFromProjectOutputs(projectId, jobId, lastJob, { allowPartial: true });
        if (recovered) return recovered;
        return lastJob;
      }
    } catch (_error) {
      // Keep polling project outputs; the job endpoint can lag behind.
    }
    if (!ownsRecovery()) return null;
    const progress = mobileV3RecoveryProgressPresentation(lastJob, attempt, { statusReadFailed });
    setMobileV3Progress(progress.stageKey, progress.detail);
  }
  throw new Error("后台暂时没有返回完整图片，请稍后刷新项目");
}

function mobileV3RecoveryDelayMs(attempt) {
  const poll = Math.max(1, Number.parseInt(String(attempt ?? ""), 10) || 1);
  if (poll === 1) return 1200;
  if (poll <= 25) return 2500;
  if (poll <= 61) return 5000;
  return 10000;
}

function mobileV3RecoveryProgressPresentation(job, attempt, { statusReadFailed = false } = {}) {
  const status = String(job?.status || "").trim().toLowerCase();
  const pollCount = Math.max(0, Number.parseInt(String(attempt ?? ""), 10) || 0);
  const checked = pollCount ? `后台状态查询已尝试 ${pollCount} 次。` : "";
  const billing = job?.metadata?.image_billing;
  if (["pending", "blocked"].includes(billing?.status) || (billing?.status === "checking" && !billing.unit_price)) {
    return {
      stageKey: billing.status === "blocked" ? "failed" : billing.status === "pending" ? "billing" : "recovering",
      detail: mobileV3ImageBillingNotice(job),
    };
  }
  if (statusReadFailed || !status) {
    return {
      stageKey: "recovering",
      detail: `暂时无法读取最新任务状态。${checked}系统没有重复提交任务。`,
    };
  }
  if (status === "generating" && job?.metadata?.canvas_recovery_active === true) {
    return { stageKey: "regenerating", detail: "上游返回的画布尺寸不符，正在按原要求重新生成这一张。" };
  }
  if (status === "finalizing") {
    const phase = job?.metadata?.review_stage;
    if (phase === "replanning") {
      return { stageKey: phase, detail: "正在根据审核结果重新规划需要修正的图片。" };
    }
    if (phase === "regenerating") {
      return { stageKey: phase, detail: "正在原任务内重新生成需要修正的图片。" };
    }
    if (phase === "reviewing") {
      return { stageKey: phase, detail: "正在审核图片，核对主体、画面和你的要求。" };
    }
  }
  if (status !== "generating" && mobileV3JobAwaitingFinalDelivery(job)) {
    return {
      stageKey: "recovering",
      detail: `图片已返回，正在完成质量复检和最终交付。${checked}`,
    };
  }
  if (status === "planned") {
    return { stageKey: "recovering", detail: `任务已提交，后台正在准备生成。${checked}` };
  }
  if (status === "queued") {
    return { stageKey: "recovering", detail: `任务已进入后台队列。${checked}` };
  }
  if (status === "generating") {
    return { stageKey: "recovering", detail: `后台正在生成图片。${checked}` };
  }
  return { stageKey: "recovering", detail: `后台任务仍在处理，页面会继续核对结果。${checked}` };
}

function mobileV3RecoveryAttemptLimitForServerWatchdog(job, completedAttempt) {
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
    budgetMs += mobileV3RecoveryDelayMs(attemptLimit);
  }
  return attemptLimit + completionBufferAttempts;
}

function setMobileV3Busy(isBusy) {
  mobileV3State.busy = Boolean(isBusy);
  if (!mobileV3State.busy) mobileV3State.loading = false;
  const generateBtn = document.querySelector("#mobileV3GenerateBtn");
  if (generateBtn) {
    generateBtn.disabled = mobileV3State.busy;
    generateBtn.textContent = mobileV3State.busy ? "生成中..." : (mobileV3IsActiveEcommerceTerminalReceipt() ? "再次尝试" : "生成图片");
  }
}

const mobileV3ProgressStages = [
  { key: "uploading", percent: 18, label: "准备素材" },
  { key: "planning", percent: 36, label: "理解需求" },
  { key: "generating", percent: 68, label: "生成图片" },
  { key: "recovering", percent: 86, label: "核对结果" },
  { key: "reviewing", percent: 88, label: "图片审核" },
  { key: "replanning", percent: 90, label: "重新规划" },
  { key: "regenerating", percent: 93, label: "重新生成" },
  { key: "rechecking", percent: 95, label: "再次审核" },
  { key: "billing", percent: 96, label: "确认扣费" },
  { key: "completed", percent: 100, label: "完成" },
  { key: "review_blocked", percent: 100, label: "未交付" },
  { key: "failed", percent: 100, label: "需重试" },
];

function setMobileV3Progress(stageKey, detail = "") {
  const panel = document.querySelector("#mobileV3ProgressPanel");
  if (!panel) return;
  const rechecking = stageKey === "reviewing" && ["regenerating", "rechecking"].includes(mobileV3State.progressStageKey);
  const stage = mobileV3ProgressStages.find((item) => item.key === (rechecking ? "rechecking" : stageKey)) || mobileV3ProgressStages[0];
  mobileV3State.progressStage = stage.key;
  mobileV3State.progressStageKey = stage.key;
  mobileV3State.progressDetail = detail || stage.label;
  if (stage.key === "billing" && mobileV3State.busy) setText("#mobileV3GenerateBtn", "确认扣费中…");
  panel.hidden = false;
  setText("#mobileV3ProgressTitle", stage.label);
  const elapsed = progressElapsedLabel(mobileV3State.progressStartedAt);
  setText("#mobileV3ProgressElapsed", elapsed ? `累计用时 ${elapsed}` : (["completed", "review_blocked", "failed"].includes(stage.key) ? "已结束" : "刚开始"));
  const fill = document.querySelector("#mobileV3ProgressFill");
  if (fill) fill.style.width = `${stage.percent}%`;
  const steps = document.querySelector("#mobileV3ProgressSteps");
  if (steps) {
    // Reuse the fourth slot for the current review/repair or final outcome.
    const visibleSteps = mobileV3ProgressStages.slice(0, 3);
    visibleSteps.push(visibleSteps.includes(stage) ? mobileV3ProgressStages[3] : stage);
    const activeIndex = visibleSteps.findIndex((item) => item.key === stage.key);
    steps.innerHTML = visibleSteps
      .map((item, index) => `<span class="${index <= activeIndex ? "active" : ""}">${escapeHtml(item.label)}</span>`)
      .join("");
  }
  setText("#mobileV3ProgressDetail", detail || stage.label);
}

function clearMobileV3Progress() {
  if (mobileV3State.progressTimer !== null && mobileV3State.progressTimer !== undefined) {
    window.clearInterval(mobileV3State.progressTimer);
  }
  mobileV3State.progressTimer = null;
  mobileV3State.progressStartedAt = null;
  mobileV3State.progressStage = "queued";
  mobileV3State.progressStageKey = "queued";
  mobileV3State.progressDetail = "";
  const panel = document.querySelector("#mobileV3ProgressPanel");
  if (panel) panel.hidden = true;
  setText("#mobileV3ProgressTitle", "");
  setText("#mobileV3ProgressElapsed", "");
  setText("#mobileV3ProgressDetail", "");
  const fill = document.querySelector("#mobileV3ProgressFill");
  if (fill) fill.style.width = "0%";
  const steps = document.querySelector("#mobileV3ProgressSteps");
  if (steps) steps.innerHTML = "";
}

function openMobileV3ProjectGallery(project) {
  if (mobileV3State.currentProject?.project_id !== project?.project_id) {
    mobileV3InvalidateProjectDetail();
    mobileV3State.ecommerceSubmissionReceipt = null;
    mobileV3State.ecommerceSubmissionErrorProjectId = "";
    mobileV3State.currentJob = null;
    mobileV3State.selectedResult = null;
  }
  mobileV3State.currentProject = project;
  setMobileV3WorkspaceMode(
    mobileV3ProjectUsesProfessionalWorkspace(project) ? "professional" : "standard",
  );
  applyMobileV3GenerationPreferences(project);
  mobileV3State.activeGalleryProjectId = project?.project_id || "";
  renderMobileV3ProjectGallery(project);
  openMobileSurface("v3-gallery", document.querySelector("#mobileV3ProjectGrid"));
  loadMobileV3ProjectOutputs(project.project_id, { limit: 80 })
    .then(() => {
      if (mobileV3State.activeGalleryProjectId === project.project_id) renderMobileV3ProjectGallery(project);
    })
    .catch(() => {});
}

function renderMobileV3ProjectGallery(project) {
  const grid = document.querySelector("#mobileV3GalleryGrid");
  if (!grid) return;
  const reviewItems = mobileV3ReviewOutputsForProject(project?.project_id).filter(
    (item) => Boolean(mobileV3ThumbUrl(item) || mobileV3PreviewUrl(item) || mobileV3FullUrl(item)),
  );
  const outputs = mobileV3DedupeOutputItems([
    ...mobileV3HistoryOutputsForProject(project?.project_id),
    ...reviewItems,
  ]);
  const reviewOnlyIds = new Set(reviewItems.map(mobileV3OutputId));
  const group = mobileV3ProjectGroupsFromProjects().find(
    (candidate) => candidate.projectId === String(project?.project_id || ""),
  );
  globalThis.AlchemyLocale?.preserve(document.querySelector("#mobileV3GalleryGoal"), Boolean(project?.user_goal || project?.goal || project?.project_goal));
  setText("#mobileV3GalleryTitle", mobileV3ProjectTitle(project));
  setText("#mobileV3GalleryGoal", mobileV3ProjectDisplayGoal(project));
  setText(
    "#mobileV3GalleryCount",
    group ? mobileV3ProjectImageCountLabel(group) : `${outputs.length} 张图片`,
  );
  grid.innerHTML = "";
  grid.classList.toggle("empty-v2-list", outputs.length === 0);
  if (!outputs.length) {
    grid.textContent = "这个项目还没有可查看的图片，进入项目主页后可以生成第一组。";
  } else {
    outputs.forEach((item, index) => {
      const thumb = mobileV3ThumbUrl(item);
      const button = document.createElement("button");
      button.type = "button";
      const reviewOnly = reviewOnlyIds.has(mobileV3OutputId(item)) || item?.review_only === true || item?.metadata?.review_only === true;
      button.className = `v3-mobile-gallery-image${reviewOnly ? " review-only" : mobileV3HistoryOnlyOutputVisible(item) ? " history-only" : ""}`;
      button.dataset.mobileV3GalleryPreview = mobileV3OutputId(item);
      const label = reviewOnly ? "复核图" : mobileV3HistoryOnlyOutputVisible(item) ? "历史图片" : "项目图片";
      button.innerHTML = `${thumb ? `<img data-mobile-media-url="${escapeHtml(thumb)}" alt="${label} ${index + 1}" loading="lazy" decoding="async" />` : `<span>${label} ${index + 1}</span>`}${reviewOnly ? '<span class="v3-mobile-gallery-review-badge">复核图 · 非交付</span>' : ""}<span class="v3-mobile-gallery-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, project))}</span>`;
      button.__mobileV3OutputItem = item;
      if (reviewOnly) button.dataset.mobileV3ReviewOnly = "true";
      const image = button.querySelector("img[data-mobile-media-url]");
      if (image) bindImageWithFallback(image, [image.dataset.mobileMediaUrl], { emptyAlt: image.alt });
      grid.appendChild(button);
    });
  }
  const openButton = document.querySelector("#mobileV3OpenProjectBtn");
  if (openButton && openButton.dataset.mobileV3Bound !== "true") {
    openButton.dataset.mobileV3Bound = "true";
    openButton.addEventListener("click", () => {
      const projectId = mobileV3State.activeGalleryProjectId;
      const target = mobileV3FindProject(projectId);
      if (target) openMobileV3ProjectDetail(target);
      else updateMobileV3Status("这个项目已不在当前列表中，请返回项目列表并刷新后重试。");
    });
  }
  if (grid.dataset.mobileV3Bound !== "true") {
    grid.dataset.mobileV3Bound = "true";
    grid.addEventListener("click", handleMobileV3GalleryPreviewClick);
  }
}

function openMobileV3ProjectDetail(project, { openComposer = false } = {}) {
  const projectId = String(project?.project_id || "").trim();
  const detailEpoch = mobileV3InvalidateProjectDetail();
  if (mobileV3State.currentProject?.project_id !== project?.project_id) {
    mobileV3State.ecommerceSubmissionReceipt = null;
    mobileV3State.ecommerceSubmissionErrorProjectId = "";
    mobileV3State.currentJob = null;
    mobileV3State.selectedResult = null;
  }
  mobileV3State.currentProject = project;
  setMobileV3WorkspaceMode(
    mobileV3ProjectUsesProfessionalWorkspace(project) ? "professional" : "standard",
  );
  applyMobileV3GenerationPreferences(project);
  clearMobileV3PendingUploads({ render: true });
  const templateId = String(project?.primary_template_id || project?.template_id || "").trim();
  mobileV3State.selectedTemplate = templateId;
  mobileV3State.promptEdited = false;
  const advancedPanel = document.querySelector("#mobileV3AdvancedReferenceControls");
  if (advancedPanel) {
    const scenarioId = mobileV3ScenarioForTemplate(mobileV3State.selectedTemplate);
    const supportsAdvancedReference = scenarioId === "general_creative" || scenarioId === "ecommerce";
    advancedPanel.hidden = !supportsAdvancedReference;
    if (!supportsAdvancedReference) advancedPanel.open = false;
  }
  const detailPanel = document.querySelector("#mobileV3ProjectDetail");
  if (detailPanel) detailPanel.hidden = false;
  mobileV3State.currentTimeline = [];
  const title = mobileV3ProjectTitle(project);
  const goal = mobileV3ProjectDisplayGoal(project);
  setText("#mobileV3ProjectTitle", title);
  const goalNode = document.querySelector("#mobileV3ProjectGoal");
  if (goalNode) {
    globalThis.AlchemyLocale?.preserve(goalNode, Boolean(project?.user_goal || project?.goal || project?.project_goal));
    goalNode.textContent = goal;
    goalNode.hidden = !goal || goal === title;
  }
  const deleteButton = document.querySelector("#mobileV3DeleteProjectBtn");
  if (deleteButton) deleteButton.disabled = !project?.project_id;
  setMobileV3ProjectComposeAvailability(project);
  simplifyMobileV3ProjectHome();
  renderMobileV3ProjectMeta(project);
  renderMobileV3ProjectSnapshot(project);
  renderMobileV3ProjectCurrentOperation(project);
  renderMobileV3ProjectOutputs(project);
  renderMobileV3PhotographyRoleBoard(mobileV3State.currentJob, project);
  renderMobileV3ReferenceBoard(project);
  renderMobileV3Timeline([]);
  updateMobileV3ReferencePriorityStatus();
  updateMobileV3ControlState();
  openMobileSurface("v3-project-detail", document.querySelector("#mobileV3ProjectGrid"));
  syncMobileV3PromptFromProject(project, { force: true });
  setMobileV3LoadingLayer(true, "正在进入项目", "正在读取项目图片、记录和完整提示词。");
  if (!templateId) updateMobileV3Status("项目已打开为只读详情；项目类型确认后才能继续生成。");
  refreshMobileV3ProjectDetail(projectId, { detailEpoch })
    .catch((error) => {
      if (mobileV3ProjectDetailIsCurrent(projectId, detailEpoch)) {
        mobileV3State.outputError = friendlyError(error);
        renderMobileV3ProjectOutputs(mobileV3State.currentProject);
        updateMobileV3Status(`项目详情加载失败：${friendlyError(error)}`);
      }
    })
    .finally(() => {
      if (mobileV3ProjectDetailIsCurrent(projectId, detailEpoch)) {
        setMobileV3LoadingLayer(false);
      }
    });
  if (openComposer && templateId) {
    window.setTimeout(() => {
      if (mobileV3ProjectDetailIsCurrent(projectId, detailEpoch)) {
        openMobileSurface("v3-compose", document.querySelector("#mobileV3ProjectDetail"));
      }
    }, 160);
  }
}

function setMobileV3ProjectComposeAvailability(project = mobileV3State.currentProject) {
  const composeCard = document.querySelector('#mobileV3ProjectDetail [data-mobile-open="v3-compose"]');
  if (!composeCard) return;
  const templateId = String(project?.primary_template_id || project?.template_id || "").trim();
  const available = Boolean(templateId);
  composeCard.disabled = !available;
  composeCard.setAttribute("aria-disabled", String(!available));
  const summary = composeCard.querySelector("#mobileV3ComposeSummary");
  if (summary) {
    summary.hidden = available;
    summary.textContent = available ? "" : "项目类型待确认";
  }
}

function mobileV3InvalidateProjectDetail() {
  mobileV3State.projectDetailEpoch = Number(mobileV3State.projectDetailEpoch || 0) + 1;
  return mobileV3State.projectDetailEpoch;
}

function mobileV3ProjectDetailIsCurrent(projectId, detailEpoch) {
  return (
    String(mobileV3State.currentProject?.project_id || "") === String(projectId || "")
    && mobileV3State.projectDetailEpoch === detailEpoch
  );
}

function mobileV3ProjectDetailRequestIsCurrent(projectId, detailEpoch, shouldContinue = null) {
  return (
    mobileV3ProjectDetailIsCurrent(projectId, detailEpoch)
    && mobileV3GenerationSessionOwns(shouldContinue)
  );
}

function mobileV3ProjectPreviewImages() {
  const grid = document.querySelector("#mobileV3OutputGrid");
  if (!grid) return [];
  return Array.from(grid.querySelectorAll("img[data-mobile-v3-project-first-preview='true']"));
}

function mobileV3RequestWithTimeout(path, timeoutMs = 6000) {
  return new Promise((resolve, reject) => {
    const controller = new AbortController();
    let settled = false;
    const timer = window.setTimeout(() => {
      if (settled) return;
      settled = true;
      reject(new Error("项目首屏读取超时"));
      controller.abort();
    }, timeoutMs);
    mobileV3Request(path, { signal: controller.signal }).then(
      (value) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        reject(error);
      },
    );
  });
}

function waitForMobileV3FirstProjectPreviewImage({ projectId = "", detailEpoch = null, timeoutMs = 8000 } = {}) {
  if (!mobileV3ProjectDetailRequestIsCurrent(projectId, detailEpoch)) return Promise.resolve(false);
  const images = mobileV3ProjectPreviewImages();
  if (!images.length || images.some(mobileV3ImageLoaded)) return Promise.resolve(true);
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
      if (!mobileV3ProjectDetailRequestIsCurrent(projectId, detailEpoch)) return finish(false);
      if (images.some(mobileV3ImageLoaded)) return finish(true);
      if (images.every((image) => image.complete)) finish(false);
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

async function refreshMobileV3ProjectDetail(projectId, options = {}) {
  const detailEpoch = options?.detailEpoch;
  const shouldContinue = options?.shouldContinue || null;
  if (!Number.isInteger(detailEpoch)) {
    return syncMobileV3ProjectDetailFull(projectId, options);
  }
  const requestedProjectId = String(projectId || "").trim();
  if (!requestedProjectId || !mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) return false;
  mobileV3State.outputError = "";
  const [projectResult, previewResult] = await Promise.allSettled([
    mobileV3RequestWithTimeout(`/projects/${encodeURIComponent(requestedProjectId)}?view=summary`),
    mobileV3RequestWithTimeout(`/project-outputs?limit=1&compact=true&project_id=${encodeURIComponent(requestedProjectId)}&surface=delivery_preview`),
  ]);
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) return false;
  if (projectResult.status !== "fulfilled") throw projectResult.reason;
  const projectPayload = projectResult.value;
  const project = mobileV3ProjectWithResponseMetadata(
    projectPayload.project || projectPayload,
    projectPayload,
  );
  if (String(project?.project_id || "") !== requestedProjectId) return false;
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) return false;
  const templateId = String(project?.primary_template_id || project?.template_id || "").trim();
  mobileV3State.currentProject = project;
  setMobileV3WorkspaceMode(
    mobileV3ProjectUsesProfessionalWorkspace(project) ? "professional" : "standard",
  );
  applyMobileV3GenerationPreferences(project);
  mobileV3State.selectedTemplate = templateId;
  setMobileV3ProjectComposeAvailability(project);
  const previewPayload = previewResult.status === "fulfilled" ? previewResult.value : null;
  mobileV3State.outputError = previewResult.status === "rejected" ? friendlyError(previewResult.reason) : "";
  const previewItems = Array.isArray(previewPayload?.items) ? previewPayload.items : [];
  const previewHistoryItems = Array.isArray(previewPayload?.history_items) ? previewPayload.history_items : [];
  if (previewPayload) mobileV3MergeProjectOutputs(requestedProjectId, previewItems, [], previewHistoryItems);
  mobileV3State.projects = [project, ...mobileV3State.projects.filter((item) => item.project_id !== requestedProjectId)];
  persistMobileV3Caches();
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) return false;
  renderMobileV3ProjectCards();
  renderMobileV3ProjectMeta(project);
  renderMobileV3ProjectSnapshot(project);
  renderMobileV3ProjectCurrentOperation(project);
  renderMobileV3ProjectOutputs(project);
  renderMobileV3PhotographyRoleBoard(mobileV3State.currentJob, project);
  renderMobileV3ReferenceBoard(project);
  renderMobileV3Timeline([]);
  updateMobileV3ReferencePriorityStatus();
  updateMobileV3ControlState();
  syncMobileV3PromptFromProject(project, { force: true });
  await waitForMobileV3FirstProjectPreviewImage({
    projectId: requestedProjectId,
    detailEpoch,
    timeoutMs: 8000,
  });
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) return false;
  setMobileV3LoadingLayer(false);
  updateMobileV3Status(
    templateId
      ? "项目已打开，正在后台同步完整记录。"
      : "项目已打开为只读详情；项目类型确认后才能继续生成。",
  );
  void syncMobileV3ProjectDetailFull(requestedProjectId, {
    detailEpoch,
    shouldContinue,
  }).catch((error) => {
    if (mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, detailEpoch, shouldContinue)) {
      mobileV3State.outputError = friendlyError(error);
      renderMobileV3ProjectOutputs(mobileV3State.currentProject);
      updateMobileV3Status(`项目记录后台同步失败：${friendlyError(error)}`);
    }
  });
  return true;
}

async function syncMobileV3ProjectDetailFull(projectId, { detailEpoch = null, shouldContinue = null, restoreJob = true } = {}) {
  const requestedProjectId = String(projectId || "").trim();
  const requestEpoch = Number.isInteger(detailEpoch) ? detailEpoch : mobileV3InvalidateProjectDetail();
  const ownsDetail = () => mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue);
  if (!requestedProjectId || !ownsDetail()) return false;
  void loadMobileV3ProjectOutputs(requestedProjectId, { shouldContinue: ownsDetail, preserveOnError: true });
  const [projectPayload, timelinePayload] = await Promise.all([
    mobileV3Request(`/projects/${encodeURIComponent(requestedProjectId)}`),
    mobileV3Request(`/projects/${encodeURIComponent(requestedProjectId)}/timeline`),
  ]);
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
  const project = mobileV3ProjectWithResponseMetadata(projectPayload.project || projectPayload, projectPayload);
  if (String(project?.project_id || "") !== requestedProjectId) return false;
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
  mobileV3State.currentProject = project;
  setMobileV3WorkspaceMode(
    mobileV3ProjectUsesProfessionalWorkspace(project) ? "professional" : "standard",
  );
  applyMobileV3GenerationPreferences(project);
  const templateId = String(project?.primary_template_id || project?.template_id || "").trim();
  mobileV3State.selectedTemplate = templateId;
  setMobileV3ProjectComposeAvailability(project);
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
  mobileV3State.currentTimeline = Array.isArray(timelinePayload.items) ? timelinePayload.items : Array.isArray(timelinePayload.timeline) ? timelinePayload.timeline : [];
  mobileV3State.projects = [project, ...mobileV3State.projects.filter((item) => item.project_id !== project.project_id)];
  persistMobileV3Caches();
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
  renderMobileV3ProjectCards();
  renderMobileV3ProjectMeta(project);
  renderMobileV3ProjectSnapshot(project);
  renderMobileV3ProjectCurrentOperation(project);
  renderMobileV3ProjectOutputs(project);
  const latestJobId = Array.isArray(project?.job_ids) ? project.job_ids[project.job_ids.length - 1] : "";
  const receipt = mobileV3EcommerceReceiptForProject(project);
  if (restoreJob && receipt) {
    try {
      const receiptJob = await readWithTimeout(mobileV3Request, `/jobs/${encodeURIComponent(receipt.jobId)}`);
      if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
      const recovered = mobileV3IsTerminalJob(receiptJob)
        ? mobileV3RecoveredJobFromProjectOutputs(project.project_id, receipt.jobId, receiptJob, { allowPartial: true })
        : null;
      mobileV3State.currentJob = recovered || receiptJob;
      mobileV3SettleEcommerceTerminalReceipt(mobileV3State.currentJob);
    } catch (_error) {
      if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
      if (mobileV3State.currentJob?.job_id !== receipt.jobId) mobileV3State.currentJob = null;
    }
  } else if (restoreJob && latestJobId) {
    try {
      const latestJob = await readWithTimeout(mobileV3Request, `/jobs/${encodeURIComponent(latestJobId)}`);
      if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
      const recovered = ["blocked", "failed", "not_found"].includes(String(latestJob?.status || "").trim().toLowerCase())
        ? mobileV3RecoveredJobFromProjectOutputs(project.project_id, latestJobId, latestJob, { allowPartial: true })
        : null;
      mobileV3State.currentJob = recovered || latestJob;
    } catch (_error) {
      if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
      mobileV3State.currentJob = null;
    }
  } else if (restoreJob) {
    if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
    mobileV3State.currentJob = null;
  }
  if (!mobileV3ProjectDetailRequestIsCurrent(requestedProjectId, requestEpoch, shouldContinue)) return false;
  renderMobileV3ProjectOutputs(project);
  renderMobileV3ProjectCurrentOperation(project);
  renderMobileV3PhotographyRoleBoard(mobileV3State.currentJob, project);
  renderMobileV3ReferenceBoard(project);
  renderMobileV3Timeline(mobileV3State.currentTimeline);
  updateMobileV3ReferencePriorityStatus();
  updateMobileV3ControlState();
  syncMobileV3PromptFromProject(project);
  if (restoreJob) resumeMobileV3ImageBilling(requestedProjectId, requestEpoch);
  return true;
}

function resumeMobileV3ImageBilling(projectId, detailEpoch) {
  const job = mobileV3State.currentJob;
  if (job?.metadata?.image_billing?.status === "blocked") {
    const message = mobileV3ImageBillingNotice(job);
    setMobileV3Progress("failed", message);
    updateMobileV3Status(message);
    return;
  }
  if (job?.metadata?.image_billing?.status !== "pending" || !job.job_id) return;
  const active = mobileV3State.followingGeneration;
  if (active?.projectId === projectId && (!active.billingJobId || active.detailEpoch === detailEpoch)) return;
  const follow = { projectId, billingJobId: job.job_id, detailEpoch };
  mobileV3State.followingGeneration = follow;
  const shouldContinue = () => mobileV3State.followingGeneration === follow
    && mobileV3ProjectDetailRequestIsCurrent(projectId, detailEpoch);
  setMobileV3Busy(true);
  setMobileV3Progress("billing", mobileV3ImageBillingNotice(job));
  void recoverMobileV3GeneratedJob(projectId, job.job_id, { initialJob: job, shouldContinue, followToTerminal: true })
    .then(async (finalJob) => {
      if (!finalJob || !shouldContinue()) return;
      mobileV3State.currentJob = finalJob;
      renderMobileV3ProjectOutputs();
      const terminalFailure = mobileV3IsTerminalJob(finalJob);
      const deliveryWithheld = mobileV3JobDeliveryWithheld(finalJob);
      const message = terminalFailure
        ? mobileV3EcommerceTerminalMessage(finalJob)
        : deliveryWithheld
          ? mobileV3JobFinalDeliveryNotice(finalJob)
          : [mobileV3FormalPartialDeliveryNotice(finalJob), mobileV3ImageBillingNotice(finalJob)].filter(Boolean).join(" ") || "生成完成";
      setMobileV3Progress(terminalFailure ? "failed" : deliveryWithheld ? "review_blocked" : "completed", message);
      updateMobileV3Status(message);
      await showMobileV3FinishedResults(projectId, finalJob, shouldContinue);
    })
    .catch(() => {
      if (shouldContinue()) updateMobileV3Status(mobileV3ImageBillingNotice(job));
    })
    .finally(() => {
      if (mobileV3State.followingGeneration !== follow) return;
      mobileV3State.followingGeneration = null;
      setMobileV3Busy(false);
    });
}

let mobileV3ReviewReasonObserver;

function updateMobileV3ReviewReasonToggle(reason) {
  const toggle = reason.nextElementSibling;
  if (toggle.getAttribute("aria-expanded") === "false") {
    toggle.hidden = reason.scrollHeight <= reason.clientHeight + 1;
  }
}

function bindMobileV3ReviewReason(reason, toggle, expanded) {
  if (typeof ResizeObserver !== "function") {
    reason.classList.add("is-expanded");
    return;
  }

  const setExpanded = (open) => {
    reason.classList.toggle("is-expanded", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.textContent = open ? "收起原因" : "展开原因";
  };
  setExpanded(expanded);
  toggle.hidden = !expanded;
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") === "false";
    setExpanded(open);
    if (!open) updateMobileV3ReviewReasonToggle(reason);
  });
  mobileV3ReviewReasonObserver ||= new ResizeObserver((entries) => {
    for (const { target } of entries) updateMobileV3ReviewReasonToggle(target);
  });
  mobileV3ReviewReasonObserver.observe(reason);
}

function renderMobileV3ProjectOutputs(project = mobileV3State.currentProject) {
  const grid = document.querySelector("#mobileV3OutputGrid");
  if (!grid || !project?.project_id) return;
  const reviewFinalizationWithheld = mobileV3EcommerceReviewWithheldFinalizationOperation(project);
  const outputs = reviewFinalizationWithheld ? [] : mobileV3DisplayOutputsForProject(project);
  const historyItems = mobileV3HistoryOnlyOutputsForProject(project.project_id);
  const reviewById = new Map();
  [...mobileV3ReviewOutputsForProject(project.project_id), ...mobileV3ReviewOnlyJobImageItems()]
    .forEach((item) => {
      const identity = mobileV3OutputId(item);
      if (identity && !reviewById.has(identity)) reviewById.set(identity, item);
    });
  const reviewItems = Array.from(reviewById.values());
  setText("#mobileV3OutputCount", `${outputs.length} 张`);
  const expandedReviewIds = grid.dataset.reviewReasonProject === project.project_id
    ? new Set(Array.from(grid.querySelectorAll('.v3-mobile-review-reason-toggle[aria-expanded="true"]'),
      (toggle) => toggle.dataset.reviewOutputId))
    : new Set();
  const focusedReviewId = document.activeElement?.dataset?.reviewOutputId;
  grid.dataset.reviewReasonProject = project.project_id;
  mobileV3ReviewReasonObserver?.disconnect();
  grid.innerHTML = "";
  grid.classList.toggle("empty-v2-list", outputs.length === 0 && reviewItems.length === 0 && historyItems.length === 0);
  if (mobileV3JobDeliveryWithheld()) {
    const notice = document.createElement("article");
    const lines = mobileV3JobReviewLines();
    notice.className = "v3-mobile-review-hold";
    notice.innerHTML = `
      <strong>图片已生成 · ${escapeHtml(mobileV3JobFinalDeliveryHoldLabel())}</strong>
      <span>${escapeHtml(mobileV3JobFinalDeliveryNotice())}</span>
      ${lines.length ? `<small>${escapeHtml(lines.join("；"))}</small>` : ""}
    `;
    grid.appendChild(notice);
  }
  if (reviewFinalizationWithheld) {
    const notice = document.createElement("article");
    notice.className = "v3-mobile-review-hold history-only";
    notice.innerHTML = `
      <strong>图片保留在复核区</strong>
      <span>最终审核闭环尚未完成。下面的图片仅供查看，不属于正式交付，也不能设为后续参考。</span>
    `;
    grid.appendChild(notice);
  }
  if (!outputs.length && !reviewItems.length && !historyItems.length) {
    if (!mobileV3JobDeliveryWithheld() && !reviewFinalizationWithheld) {
      grid.textContent = "还没有图片，点击「继续生成」开始。";
      return;
    }
    const emptyState = document.createElement("article");
    emptyState.className = "v3-mobile-review-hold review-empty";
    const loadingLayer = document.querySelector("#mobileV3LoadingLayer");
    const isLoading = Boolean(loadingLayer && !loadingLayer.hidden);
    const message = mobileV3State.outputError
      ? `复核图片暂时读取失败：${mobileV3State.outputError}。可刷新后重试；读取失败不代表图片质量不合格。`
      : isLoading
        ? "正在读取复核图片；审核状态已保留，请稍后查看。"
        : "当前没有可显示的复核图片；项目和审核状态仍已保留，可以稍后刷新查看。";
    emptyState.innerHTML = `<strong>尚无可显示的复核图片</strong><span>${escapeHtml(message)}</span>`;
    grid.appendChild(emptyState);
    return;
  }
  if (reviewItems.length) {
    const reviewNotice = document.createElement("article");
    reviewNotice.className = "v3-mobile-review-hold";
    reviewNotice.innerHTML = `
      <strong>复核记录 ${reviewItems.length} 张</strong>
      <span>这些图片没有进入首页正式预览，也不能设为后续参考。</span>
    `;
    grid.appendChild(reviewNotice);
  }
  reviewItems.forEach((item, index) => {
    const thumb = mobileV3ThumbUrl(item);
    const outputId = String(mobileV3OutputId(item));
    const reasonId = `mobile-v3-review-reason-${index}`;
    const reason = item?.review_reason || item?.metadata?.review_reason || "未进入正式交付，保留供复核。";
    const card = document.createElement("article");
    card.className = "v3-mobile-output-card review-only";
    card.innerHTML = `
      <button class="v3-mobile-output-preview" type="button" data-mobile-v3-gallery-preview="${escapeHtml(outputId)}">
        ${thumb ? `<img data-mobile-media-url="${escapeHtml(thumb)}" alt="复核图 ${index + 1}" loading="lazy" decoding="async" />` : `<span>复核图</span>`}
      </button>
      <div class="v3-mobile-output-copy">
        <strong>复核图 ${index + 1}</strong>
        <span id="${reasonId}" class="v3-mobile-review-reason">${escapeHtml(reason)}</span>
        <button class="button compact ghost v3-mobile-review-reason-toggle" type="button"
          data-review-output-id="${escapeHtml(outputId)}" aria-controls="${reasonId}" aria-expanded="false" hidden>展开原因</button>
        <small class="v3-mobile-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, mobileV3State.currentJob))}</small>
      </div>
    `;
    grid.appendChild(card);
    const toggle = card.querySelector(".v3-mobile-review-reason-toggle");
    const expanded = expandedReviewIds.has(outputId);
    bindMobileV3ReviewReason(card.querySelector(".v3-mobile-review-reason"), toggle, expanded);
    if (expanded && focusedReviewId === outputId) toggle.focus({ preventScroll: true });
    const reviewPreview = card.querySelector("[data-mobile-v3-gallery-preview]");
    if (reviewPreview) {
      reviewPreview.__mobileV3OutputItem = item;
      reviewPreview.dataset.mobileV3ReviewOnly = "true";
    }
    const reviewImage = card.querySelector("img[data-mobile-media-url]");
    if (reviewImage) bindImageWithFallback(reviewImage, [reviewImage.dataset.mobileMediaUrl], { emptyAlt: reviewImage.alt });
  });
  if (historyItems.length) {
    const historyNotice = document.createElement("article");
    historyNotice.className = "v3-mobile-review-hold history-only";
    historyNotice.innerHTML = `
      <strong>历史图片 ${historyItems.length} 张</strong>
      <span>这些旧项目图片已找回，可查看，但未进入正式交付或后续参考。</span>
    `;
    grid.appendChild(historyNotice);
  }
  historyItems.forEach((item, index) => {
    const thumb = mobileV3ThumbUrl(item);
    const card = document.createElement("article");
    card.className = "v3-mobile-output-card history-only";
    card.innerHTML = `
      <button class="v3-mobile-output-preview" type="button" data-mobile-v3-gallery-preview="${escapeHtml(mobileV3OutputId(item))}">
        ${thumb ? `<img data-mobile-media-url="${escapeHtml(thumb)}" alt="历史图片 ${index + 1}" loading="lazy" decoding="async" />` : `<span>历史图片</span>`}
      </button>
      <div class="v3-mobile-output-copy">
        <strong>历史图片 ${index + 1}</strong>
        <span>仅供查看，不可设为后续参考。</span>
        <small class="v3-mobile-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, project))}</small>
      </div>
    `;
    grid.appendChild(card);
    const historyPreview = card.querySelector("[data-mobile-v3-gallery-preview]");
    if (historyPreview) historyPreview.__mobileV3OutputItem = item;
    const historyImage = card.querySelector("img[data-mobile-media-url]");
    if (historyImage) bindImageWithFallback(historyImage, [historyImage.dataset.mobileMediaUrl], { emptyAlt: historyImage.alt });
  });
  outputs.forEach((item, index) => {
    const thumb = mobileV3ThumbUrl(item);
    const anchorState = project?.metadata?.continuity_anchor;
    const isSelected = anchorState
      ? anchorState.state === "active" && anchorState.active_continuity_anchor?.output_id === item.output_id
      : mobileV3IsOutputItemSelected(item, project);
    const card = document.createElement("article");
    card.className = "v3-mobile-output-card";
    card.innerHTML = `
      <button class="v3-mobile-output-preview" type="button" data-mobile-v3-gallery-preview="${escapeHtml(mobileV3OutputId(item))}">
        ${thumb ? `<img data-mobile-media-url="${escapeHtml(thumb)}" alt="项目图片 ${index + 1}" loading="${index === 0 ? "eager" : "lazy"}" decoding="async" ${index === 0 ? "fetchpriority=\"high\" data-mobile-v3-project-first-preview=\"true\"" : ""} />` : `<span>图片</span>`}
      </button>
      <div class="v3-mobile-output-copy">
        <strong>项目图片 ${index + 1}</strong>
        <span>${escapeHtml(mobileV3OutputSummary(item))}</span>
        <small class="v3-mobile-source-badge">生成方式：${escapeHtml(generatedImageSourceText(item, project))}</small>
        <button class="v3-mobile-output-prompt" type="button" data-mobile-v3-output-prompt="${index}">提示词</button>
        <div class="v3-mobile-output-actions">
          <button type="button" data-mobile-v3-output-action="select_continuation" data-mobile-v3-output-index="${index}" ${isSelected ? "disabled" : ""}>${isSelected ? "已设为主图" : "设为主图"}</button>
          <button type="button" data-mobile-v3-output-action="remove_from_project" data-mobile-v3-output-index="${index}">从项目成果移除</button>
        </div>
      </div>
    `;
    grid.appendChild(card);
    const outputPreview = card.querySelector("[data-mobile-v3-gallery-preview]");
    if (outputPreview) outputPreview.__mobileV3OutputItem = item;
    const outputImage = card.querySelector("img[data-mobile-media-url]");
    if (outputImage) bindImageWithFallback(outputImage, [outputImage.dataset.mobileMediaUrl], { emptyAlt: outputImage.alt });
    const selectButton = card.querySelector('[data-mobile-v3-output-action="select_continuation"]');
    if (selectButton) window.AlchemyContinuity?.showPending(selectButton, project.project_id, String(item.output_id || ""));
  });
}

function renderMobileV3ProcessOutputs(project = mobileV3State.currentProject) {
  const grid = document.querySelector("#mobileV3OutputGrid");
  if (!grid || !project?.project_id) return;
  document.querySelector("#mobileV3ProcessDetails")?.remove();
  const processItems = mobileV3ProcessOutputsForProject(project.project_id);
  if (!processItems.length) return;
  const details = document.createElement("details");
  details.id = "mobileV3ProcessDetails";
  details.className = "v3-mobile-process-details";
  details.innerHTML = `
    <summary>
      <span>过程记录 ${processItems.length} 张</span>
      <small>被 V3 替换的图片，不进主结果</small>
    </summary>
    <div class="v3-mobile-process-grid"></div>
  `;
  const processGrid = details.querySelector(".v3-mobile-process-grid");
  processItems.forEach((item, index) => {
    const thumb = mobileV3ThumbUrl(item);
    const tile = document.createElement("div");
    tile.className = "v3-mobile-process-item";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "v3-mobile-process-tile";
    button.dataset.mobileV3GalleryPreview = mobileV3OutputId(item);
    button.setAttribute("aria-label", `过程图 ${index + 1}，生成方式：${generatedImageSourceText(item, project)}`);
    button.innerHTML = thumb ? `<img data-mobile-media-url="${escapeHtml(thumb)}" alt="过程图 ${index + 1}" loading="lazy" decoding="async" />` : `<span>过程图</span>`;
    const source = document.createElement("small");
    source.className = "v3-mobile-source-badge";
    source.textContent = `生成方式：${generatedImageSourceText(item, project)}`;
    const processImage = button.querySelector("img[data-mobile-media-url]");
    if (processImage) bindImageWithFallback(processImage, [processImage.dataset.mobileMediaUrl], { emptyAlt: processImage.alt });
    tile.append(button, source);
    processGrid?.appendChild(tile);
  });
  grid.insertAdjacentElement("afterend", details);
}

function renderMobileV3ProjectMeta(project = mobileV3State.currentProject) {
  const chips = document.querySelector("#mobileV3ProjectStyleChips");
  if (!chips) return;
  const styleChips = Array.isArray(project?.memory_summary?.confirmed_style_chips)
    ? project.memory_summary.confirmed_style_chips
    : Array.isArray(project?.latest_context?.confirmed_visual_tone)
      ? project.latest_context.confirmed_visual_tone
      : [];
  chips.innerHTML = "";
  const source = styleChips.length ? styleChips.slice(0, 5) : [mobileV3TemplateLabel(project?.primary_template_id || mobileV3State.selectedTemplate)];
  source.forEach((chip) => {
    const span = document.createElement("span");
    span.textContent = chip;
    chips.appendChild(span);
  });
}

function simplifyMobileV3ProjectHome() {
  const workflowCard = document.querySelector('#mobileV3ProjectDetail [data-mobile-open="v3-workflow"]');
  if (workflowCard) workflowCard.remove();
  const composeCard = document.querySelector('#mobileV3ProjectDetail [data-mobile-open="v3-compose"]');
  if (composeCard) composeCard.classList.add("v3-mobile-primary-entry");
}

function renderMobileV3ProjectSnapshot(project = mobileV3State.currentProject) {
  const node = document.querySelector("#mobileV3ProjectSnapshot");
  if (!node) return;
  if (!project?.project_id) {
    node.classList.add("empty-v2-list");
    node.textContent = "打开项目后，这里会用最简单的方式说明当前状态。";
    return;
  }
  node.classList.remove("empty-v2-list");
  node.innerHTML = "";
  const referenceGroups = mobileV3ProjectReferenceGroups(project);
  const outputs = mobileV3FinalOutputsForProject(project.project_id);
  const reviewWithheldFinalization = mobileV3EcommerceReviewWithheldFinalizationOperation(project);
  const items = [
    { label: "项目类型", value: mobileV3TemplateLabel(project.primary_template_id || mobileV3State.selectedTemplate), note: "项目中途不切换模板" },
    { label: "项目目标", value: mobileV3ShortText(mobileV3ReadableText(project.short_summary) || mobileV3ProjectDisplayGoal(project), 34), note: "后续生成都会围绕这个目标" },
    { label: "原始参考", value: `${referenceGroups.original_inputs.length} 个`, note: referenceGroups.original_inputs.length ? "作为本次生成依据" : "可上传商品、构图或风格原图" },
    { label: "延续方向", value: `${referenceGroups.continuation_outputs.length} 个`, note: referenceGroups.continuation_outputs.length ? "来自你选中的项目成片" : "满意成片可作为下一步方向" },
    {
      label: reviewWithheldFinalization ? "复核状态" : "当前进度",
      value: reviewWithheldFinalization ? "等待人工确认" : (outputs.length ? `${outputs.length} 张图片` : "还未出图"),
      note: reviewWithheldFinalization ? "图片已保留在项目复核记录中，未进入正式交付" : (outputs.length ? "可以继续沿当前方向生成" : "进入工作台生成第一组图片"),
    },
  ];
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "v3-mobile-snapshot-card";
    card.innerHTML = `<span>${escapeHtml(item.label)}</span><strong>${escapeHtml(item.value)}</strong><small>${escapeHtml(item.note)}</small>`;
    node.appendChild(card);
  });
}

function mobileV3ProjectCurrentOperation(project = mobileV3State.currentProject) {
  const operation = project?.metadata?.current_operation;
  return operation && typeof operation === "object" ? operation : null;
}

function mobileV3EcommerceCurrentOperation(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  const projectOperation = mobileV3ProjectCurrentOperation(project);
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

function mobileV3EcommerceReviewWithheldFinalizationOperation(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  const operation = mobileV3EcommerceCurrentOperation(project, job);
  return mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce"
    && operation?.state === "review_withheld_finalization_failed"
    && operation?.terminal === true
    && operation?.pending === false;
}

function mobileV3EcommerceDeliveryRouteUnavailableOperation(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  const operation = mobileV3EcommerceCurrentOperation(project, job);
  return mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce"
    && operation?.state === "delivery_route_unavailable"
    && operation?.terminal === true
    && operation?.pending === false;
}

function mobileV3EcommerceAmbiguousProviderRequestHoldOperation(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  const operation = mobileV3EcommerceCurrentOperation(project, job);
  return mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce"
    && operation?.state === "ambiguous_provider_request_hold"
    && operation?.terminal === true
    && operation?.pending === false;
}

function mobileV3FaceIntegrityReviewWithheldOperation(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  const operation = mobileV3EcommerceCurrentOperation(project, job);
  return operation?.state === "review_withheld_face_integrity"
    && operation?.terminal === true
    && operation?.pending === false;
}

function mobileV3SettleFaceIntegrityReviewWithheld(project = mobileV3State.currentProject, job = mobileV3State.currentJob) {
  if (!mobileV3FaceIntegrityReviewWithheldOperation(project, job)) return false;
  mobileV3State.ecommerceRecoveryEpoch += 1;
  setMobileV3Busy(false);
  clearMobileV3Progress();
  mobileV3State.progressStageKey = null;
  updateMobileV3Status("图片已保留在项目复核记录中，未进入正式交付。");
  return true;
}

function mobileV3EcommerceNeedsInputMessage() {
  return "商品原图需要重新确认：当前项目里的商品参考图缺少可验证的文件、角色或授权记录，尚未发送生图请求。请检查原始参考图，删除失效或重复的商品图，重新上传正确商品图后再生成。";
}

function mobileV3EcommerceContinuationReferenceMessage() {
  return "已选延续方向需要重新确认：某张已选生成图不能作为这次续作方向。请回到项目参考区重新选择可用成片；原始商品图不会被要求重新上传。";
}

function mobileV3JobNeedsProductInputReview(job) {
  const operation = job?.metadata?.current_operation;
  return Boolean(
    operation
      && typeof operation === "object"
      && String(operation.state || "").trim().toLowerCase() === "needs_input"
  );
}

function renderMobileV3ProjectCurrentOperation(project = mobileV3State.currentProject) {
  globalThis.AlchemyReceipts?.renderOriginals?.();
  const node = document.querySelector("#mobileV3ProjectCurrentOperation");
  if (!node) return;
  const terminalOperation = project?.metadata?.current_operation;
  if (terminalOperation?.terminal === true && terminalOperation?.pending === false) {
    setMobileV3Busy(false);
    clearMobileV3Progress();
  }
  const isEcommerce = mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "ecommerce";
  const faceIntegrityWithheld = mobileV3FaceIntegrityReviewWithheldOperation(project, mobileV3State.currentJob);
  if (faceIntegrityWithheld) {
    mobileV3SettleFaceIntegrityReviewWithheld(project, mobileV3State.currentJob);
    openMobileSurface("v3-project-detail");
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>图片已保留，等待人工确认</strong>
        <span>这次图片没有进入正式交付。请查看项目复核记录后再决定下一步。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="review_generation_history">查看复核记录</button>
    `;
    return;
  }
  const planningOperation = mobileV3PlanningOperation(project);
  if (planningOperation?.state === "planning") {
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>正在整理本次需求</strong>
        <span>V3 中枢正在规划画面。页面刷新或短暂断开后会继续核对同一项工作，不会重复提交。</span>
      </div>
    `;
    return;
  }
  if (planningOperation?.state === "planning_failed" && planningOperation?.terminal === true) {
    setMobileV3Busy(false);
    clearMobileV3Progress();
    mobileV3State.progressStage = "failed";
    mobileV3State.progressStageKey = "failed";
    setMobileV3Progress(
      "failed",
      mobileV3PlanningFailureMessage(planningOperation),
    );
    openMobileSurface("v3-project-detail");
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>本次规划未完成</strong>
        <span>${mobileV3PlanningFailureMessage(planningOperation)}</span>
        <span>项目历史已保留，不会自动重新提交。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="review_project_request">查看项目需求</button>
    `;
    return;
  }
  const operation = mobileV3EcommerceCurrentOperation(project);
  const reviewWithheldFinalization = mobileV3EcommerceReviewWithheldFinalizationOperation(project, mobileV3State.currentJob);
  const deliveryRouteUnavailable = mobileV3EcommerceDeliveryRouteUnavailableOperation(project, mobileV3State.currentJob);
  const ambiguousProviderRequestHold = mobileV3EcommerceAmbiguousProviderRequestHoldOperation(project, mobileV3State.currentJob);
  const needsInput = isEcommerce && operation?.state === "needs_input";
  const phase4NoJobNeedsInput = needsInput && !String(mobileV3State.currentJob?.job_id || "").trim();
  const continuationReferenceUnavailable = isEcommerce && operation?.state === "continuation_reference_unavailable";
  const sourceAnalysisUnavailable = isEcommerce && operation?.state === "source_analysis_unavailable";
  const sourceFailureMessage = sourceAnalysisUnavailable && globalThis.AlchemyReceipts?.sourcePlanningMessage?.(operation.failure_code);
  const terminalJob = isEcommerce && mobileV3IsTerminalJob(mobileV3State.currentJob) && !mobileV3JobDeliveryWithheld(mobileV3State.currentJob);
  const failedNoDelivery = isEcommerce && (operation?.state === "failed_no_delivery" || terminalJob);
  if (
    mobileV3EcommerceSubmissionErrorForProject(project)
    && !mobileV3EcommerceCurrentOperation(project, mobileV3State.currentJob)
    && !String(mobileV3State.currentJob?.job_id || "").trim()
  ) {
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>本次提交未完成</strong>
        <span>项目记录和历史图片已保留。确认需求后可再次尝试，系统不会自动重新提交。</span>
      </div>
    `;
    return;
  }
  const hasServerTerminalOperation = Boolean(
    operation
      && operation.terminal === true
      && operation.pending === false
  );
  if (isEcommerce && mobileV3EcommerceReceiptForProject(project) && !hasServerTerminalOperation) {
    if (!mobileV3IsActiveEcommerceTerminalReceipt(mobileV3State.currentJob, project)) {
      node.hidden = true;
      node.innerHTML = "";
      return;
    }
    const message = mobileV3EcommerceTerminalMessage(mobileV3State.currentJob);
    setMobileV3Busy(false);
    setMobileV3Progress("failed", message);
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>这次暂时没有交付图片</strong>
        <span>项目和原始参考已保留。确认需求后可再次点击生成，系统不会自动重新提交。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="continue_recovery">继续</button>
    `;
    return;
  }
  if (deliveryRouteUnavailable) {
    mobileV3SettleEcommerceDeliveryRouteUnavailable(project);
    openMobileSurface("v3-project-detail");
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>当前交付路线不可用</strong>
        <span>项目和原始参考已保留。请查看交付选项后再决定下一步，系统不会自动重新提交。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="review_delivery_options">查看交付选项</button>
    `;
    return;
  }
  if (ambiguousProviderRequestHold) {
    mobileV3SettleEcommerceAmbiguousProviderRequestHold(project);
    openMobileSurface("v3-project-detail");
    node.hidden = false;
    node.innerHTML = `
      <div>
        <strong>需要确认生成条件</strong>
        <span>项目原图、人物绑定和历史记录已保留。请查看生成条件后再决定是否调整，系统不会自动重新提交。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="review_generation_conditions">查看生成条件</button>
    `;
    return;
  }
  node.hidden = !(reviewWithheldFinalization || needsInput || continuationReferenceUnavailable || sourceAnalysisUnavailable || failedNoDelivery);
  node.innerHTML = "";
  if (!reviewWithheldFinalization && !needsInput && !continuationReferenceUnavailable && !sourceAnalysisUnavailable && !failedNoDelivery) return;
  if (reviewWithheldFinalization) {
    setMobileV3Busy(false);
    clearMobileV3Progress();
    node.innerHTML = `
      <div>
        <strong>图片已保留，等待人工确认</strong>
        <span>这次图片没有进入正式交付。请查看项目复核记录后再决定下一步。</span>
      </div>
      <button class="button primary compact" type="button" data-mobile-v3-project-action="review_generation_history">查看复核记录</button>
    `;
    return;
  }
  setMobileV3Busy(false);
  setMobileV3Progress(
    "failed",
    needsInput
      ? mobileV3EcommerceNeedsInputMessage()
      : continuationReferenceUnavailable
        ? mobileV3EcommerceContinuationReferenceMessage()
        : sourceAnalysisUnavailable
          ? sourceFailureMessage || "原图分析暂时不可用。本次没有发送生图请求；请稍后手动再次生成。"
        : "本次没有交付图片。项目原图和记录已保留，确认后可继续。",
  );
  const action = sourceAnalysisUnavailable
    ? "retry_source_analysis"
    : continuationReferenceUnavailable
    ? "review_continuation_references"
    : phase4NoJobNeedsInput
      ? "review_product_inputs"
      : "continue_recovery";
  node.innerHTML = `
    <div>
      <strong>${needsInput ? "商品原图需要重新确认" : sourceAnalysisUnavailable ? "原图分析暂时不可用" : continuationReferenceUnavailable ? "已选延续方向需要确认" : "这次暂时没有交付图片"}</strong>
      <span>${needsInput ? "请先检查原始商品图，删除失效或重复的商品图，重新上传正确商品图后再生成。" : sourceAnalysisUnavailable ? sourceFailureMessage || "本次没有发送生图请求。请稍后回到编辑区，确认需求后手动再次生成。" : continuationReferenceUnavailable ? "请回到项目参考区重新选择可用成片。系统不会自动重新提交生成。" : "请先确认原始商品图和需求。继续只会打开编辑区，不会自动重新提交。"}</span>
    </div>
    <button class="button primary compact" type="button" data-mobile-v3-project-action="${action}">${needsInput ? "检查原图" : sourceAnalysisUnavailable ? "稍后重试" : continuationReferenceUnavailable ? "检查延续方向" : "继续"}</button>
  `;
}

function renderMobileV3EcommerceProjectViewReferences(project, ecommerceView) {
  const board = document.querySelector("#mobileV3ReferenceBoard");
  if (!board) return;
  const originalInputs = mobileV3EcommerceProjectViewItems(ecommerceView, "original_product_inputs");
  const lockedIdentity = mobileV3EcommerceProjectViewItems(ecommerceView, "locked_person_identity");
  const selectedDirections = mobileV3EcommerceProjectViewItems(ecommerceView, "selected_continuation_directions");
  const history = mobileV3EcommerceProjectViewHistory(ecommerceView);
  const sourceLibrary = mobileV3ProjectSourceLibraryEntries(project);
  const autoAnchor = mobileV3ProjectAutoIdentityAnchor(project);
  const historyCount = history.delivered_outputs.length + history.review_withheld_outputs.length + history.failed_attempts.length;
  const totalCount = originalInputs.length + lockedIdentity.length + selectedDirections.length + historyCount + (autoAnchor ? 1 : 0);
  setText("#mobileV3ReferenceCount", `原图 ${originalInputs.length} · 人物 ${lockedIdentity.length} · 成片 ${selectedDirections.length} · 锚点 ${autoAnchor ? 1 : 0}`);
  board.innerHTML = "";
  board.classList.toggle("empty-v2-list", totalCount === 0);
  if (!totalCount) {
    board.textContent = "还没有原始商品图、人物资产、延续方向或复核记录。";
    return;
  }

  const renderImageGroup = ({ key, title, description, refs, sourceKind }) => {
    if (!refs.length) return;
    const group = document.createElement("section");
    group.className = `v3-mobile-reference-group ${escapeHtml(key)}`;
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>${escapeHtml(title)}</strong>
          <small>${escapeHtml(description)}</small>
        </div>
        <span>${refs.length} 张</span>
      </div>
      <div class="v3-mobile-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-mobile-reference-group-grid");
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
      const isGeneratedReference = sourceKind === "selected_continuation_directions";
      const sourceEntry = !isGeneratedReference
        ? sourceLibrary.find((entry) => entry.association_reference_id === String(item.reference_id || "").trim())
        : null;
      const sourceState = sourceEntry?.availability_state || "";
      const sourceUnavailable = Boolean(sourceEntry && sourceState !== "ready_verified");
      const thumb = mobileV3ReferenceThumb(ref);
      const referenceId = String(ref?.reference_id || "").trim();
      const outputId = mobileV3ReferenceContinuationIdentity(ref);
      const removalLabel = isGeneratedReference ? "取消沿用" : "不再作为商品依据";
      const note = isGeneratedReference
        ? "项目成片只作为延续方向；项目成片不会进入原始商品图。"
        : sourceUnavailable
          ? "这张项目原图需要处理后才能作为商品事实依据。"
          : "用户上传的原始商品图，作为当前商品事实依据。";
      const tile = document.createElement("article");
      tile.className = "v3-mobile-reference-tile";
      tile.innerHTML = `
        <div class="v3-mobile-reference-thumb">${thumb ? `<img alt="${escapeHtml(title)} ${index + 1}" loading="lazy" decoding="async" />` : `<span>${isGeneratedReference ? "方向" : "商品图"}</span>`}</div>
        <div class="v3-mobile-reference-copy">
          <span class="v3-mobile-reference-origin">${isGeneratedReference ? "已选成片方向" : "原始商品图"}</span>
          <strong>${escapeHtml(item.label || (isGeneratedReference ? "已选延续方向" : "上传商品图"))}</strong>
          <small>${escapeHtml(sourceUnavailable ? "需处理" : sourceEntry ? "已验证" : note)}</small>
          <div class="v3-mobile-reference-actions">
            <button type="button" data-mobile-v3-reference-action="remove" data-mobile-v3-reference-id="${escapeHtml(referenceId)}" data-mobile-v3-output-id="${escapeHtml(outputId)}" data-mobile-v3-reference-source="${escapeHtml(ref.source_type)}">${removalLabel}</button>
          </div>
        </div>
      `;
      grid?.appendChild(tile);
      const image = tile.querySelector("img");
      if (image) bindImageWithFallback(image, [thumb], { emptyAlt: `${title} ${index + 1}` });
    });
    board.appendChild(group);
  };

  renderImageGroup({
    key: "original_product_inputs",
    title: "原始商品图",
    description: "只放用户上传并被服务器确认为商品事实的原图。",
    refs: originalInputs,
    sourceKind: "original_product_inputs",
  });

  if (lockedIdentity.length) {
    const group = document.createElement("section");
    group.className = "v3-mobile-reference-group locked_person_identity";
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>人物视觉资产</strong>
          <small>人物资产负责一致性，不会被当作商品原图。</small>
        </div>
        <span>${lockedIdentity.length} 个</span>
      </div>
      <div class="v3-mobile-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-mobile-reference-group-grid");
    lockedIdentity.forEach((item) => {
      const tile = document.createElement("article");
      tile.className = "v3-mobile-reference-tile";
      tile.innerHTML = `
        <div class="v3-mobile-reference-thumb"><span>人物</span></div>
        <div class="v3-mobile-reference-copy">
          <span class="v3-mobile-reference-origin">锁定人物资产</span>
          <strong>${escapeHtml(item.display_name || "已绑定人物资产")}</strong>
          <small>${escapeHtml(mobileV3ShortText(item.visual_asset_id || item.selected_version_id || "已绑定当前启用版本", 56))}</small>
        </div>
      `;
      grid?.appendChild(tile);
    });
    board.appendChild(group);
  }

  if (autoAnchor) {
    const bound = String(autoAnchor.state || "bound").trim().toLowerCase() === "bound";
    const group = document.createElement("section");
    group.className = "v3-mobile-reference-group auto_identity_anchor";
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>人物身份锚点</strong>
          <small>${bound ? "本项目首张真实成片，用于保持后续人物一致性。" : "已识别本项目的人物锚点，当前暂不用于后续生成。"}</small>
        </div>
        <span>${bound ? "已绑定" : "未绑定"}</span>
      </div>
      <div class="v3-mobile-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-mobile-reference-group-grid");
    const tile = document.createElement("article");
    tile.className = "v3-mobile-reference-tile v3-mobile-auto-identity-anchor-tile";
    const thumb = mobileV3ReferenceThumb(autoAnchor);
    tile.innerHTML = `
      <div class="v3-mobile-reference-thumb">${thumb ? `<img alt="人物身份锚点" loading="lazy" decoding="async" />` : "<span>锚点图</span>"}</div>
      <div class="v3-mobile-reference-copy">
        <span class="v3-mobile-reference-origin">自动连续性</span>
        <strong>人物身份锚点</strong>
        <small>${bound ? "后续生图会优先保持人物一致性。" : "解绑后，后续生图不会再使用这张图。"}</small>
        <div class="v3-mobile-reference-actions">
          <button type="button" data-mobile-v3-reference-action="${bound ? "remove" : "bind_auto_identity_anchor"}" data-mobile-v3-reference-id="" data-mobile-v3-output-id="${escapeHtml(autoAnchor.output_id)}" data-mobile-v3-reference-source="auto_identity_anchor">${bound ? "解除人物锚点" : "绑定人物锚点"}</button>
        </div>
      </div>
    `;
    grid?.appendChild(tile);
    const anchorImage = tile.querySelector("img");
    if (anchorImage) bindImageWithFallback(anchorImage, [thumb], { emptyAlt: "人物身份锚点" });
    board.appendChild(group);
  }

  renderImageGroup({
    key: "selected_continuation_directions",
    title: "已选延续方向",
    description: "只来自确认过的项目成片，不覆盖原始商品事实。",
    refs: selectedDirections,
    sourceKind: "selected_continuation_directions",
  });

  if (historyCount) {
    const group = document.createElement("section");
    group.className = "v3-mobile-reference-group generated_and_review_history";
    const rows = [
      { label: "正式成果", value: `${history.delivered_outputs.length} 张`, note: "下方项目成果查看" },
      { label: "复核记录", value: `${history.review_withheld_outputs.length} 张`, note: "仅供人工确认" },
      { label: "失败尝试", value: `${history.failed_attempts.length} 次`, note: "不展示内部细节" },
    ];
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>生成与复核历史</strong>
          <small>正式图、复核图和失败尝试分开记录。</small>
        </div>
        <span>${historyCount} 条</span>
      </div>
      <div class="v3-mobile-ecommerce-history-summary">
        ${rows.map((row) => `
          <article>
            <span>${escapeHtml(row.label)}</span>
            <strong>${escapeHtml(row.value)}</strong>
            <small>${escapeHtml(row.note)}</small>
          </article>
        `).join("")}
      </div>
    `;
    board.appendChild(group);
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
    note.className = "v3-mobile-reference-used-source";
    note.textContent = `${String(disclosure.output_label || "Output").trim()}: ${labels.join("; ")}`;
    board.appendChild(note);
  });
}

function renderMobileV3ReferenceBoard(project = mobileV3State.currentProject) {
  const board = document.querySelector("#mobileV3ReferenceBoard");
  if (!board) return;
  if (window.AlchemyContinuity?.render(board, {
      project, request: (path, options) => mobileV3Request(path, options),
      refresh: () => refreshMobileV3ProjectDetail(project.project_id),
      isCurrent: (id) => mobileV3State.currentProject?.project_id === id,
      notify: (text, tone) => updateMobileV3Status(text),
    })) return;
  const ecommerceView = mobileV3EcommerceProjectView(project);
  if (project && ecommerceView) {
    renderMobileV3EcommerceProjectViewReferences(project, ecommerceView);
    return;
  }
  const groups = mobileV3ProjectReferenceGroups(project);
  const sourceLibrary = mobileV3ProjectSourceLibraryEntries(project);
  const autoAnchor = mobileV3ProjectAutoIdentityAnchor(project);
  const referenceCount = (sourceLibrary.length || groups.original_inputs.length)
    + groups.continuation_outputs.length
    + (autoAnchor ? 1 : 0);
  setText("#mobileV3ReferenceCount", `原图 ${groups.original_inputs.length} · 成片 ${groups.continuation_outputs.length} · 锚点 ${autoAnchor ? 1 : 0}`);
  board.innerHTML = "";
  board.classList.toggle("empty-v2-list", referenceCount === 0);
  if (!referenceCount) {
    board.textContent = "还没有原始参考图或已选延续方向。满意成片可以单独作为下一步方向。";
    return;
  }

  renderMobileV3ProjectSourceLibraryGroup(board, sourceLibrary);
  if (autoAnchor) {
    const bound = String(autoAnchor.state || "bound").trim().toLowerCase() === "bound";
    const group = document.createElement("section");
    group.className = "v3-mobile-reference-group auto_identity_anchor";
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>人物身份锚点</strong>
          <small>${bound ? "本项目首张真实成片，用于保持后续人物一致性。" : "已识别本项目的人物锚点，当前暂不用于后续生成。"}</small>
        </div>
        <span>${bound ? "已绑定" : "未绑定"}</span>
      </div>
      <div class="v3-mobile-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-mobile-reference-group-grid");
    const tile = document.createElement("article");
    tile.className = "v3-mobile-reference-tile v3-mobile-auto-identity-anchor-tile";
    const thumb = mobileV3ReferenceThumb(autoAnchor);
    tile.innerHTML = `
      <div class="v3-mobile-reference-thumb">${thumb ? `<img alt="人物身份锚点" loading="lazy" decoding="async" />` : "<span>锚点图</span>"}</div>
      <div class="v3-mobile-reference-copy">
        <span class="v3-mobile-reference-origin">自动连续性</span>
        <strong>人物身份锚点</strong>
        <small>${bound ? "后续生图会优先保持人物一致性。" : "解绑后，后续生图不会再使用这张图。"}</small>
        <div class="v3-mobile-reference-actions">
          <button type="button" data-mobile-v3-reference-action="${bound ? "remove" : "bind_auto_identity_anchor"}" data-mobile-v3-reference-id="" data-mobile-v3-output-id="${escapeHtml(autoAnchor.output_id)}" data-mobile-v3-reference-source="auto_identity_anchor">${bound ? "解除人物锚点" : "绑定人物锚点"}</button>
        </div>
      </div>
    `;
    grid?.appendChild(tile);
    const anchorImage = tile.querySelector("img");
    if (anchorImage) bindImageWithFallback(anchorImage, [thumb], { emptyAlt: "人物身份锚点" });
    board.appendChild(group);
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
    group.className = `v3-mobile-reference-group ${sourceKind}`;
    group.innerHTML = `
      <div class="v3-mobile-reference-group-head">
        <div>
          <strong>${escapeHtml(title)}</strong>
          <small>${escapeHtml(description)}</small>
        </div>
        <span>${refs.length} 张</span>
      </div>
      <div class="v3-mobile-reference-group-grid"></div>
    `;
    const grid = group.querySelector(".v3-mobile-reference-group-grid");
    refs.forEach((ref, index) => {
      const tile = document.createElement("article");
      tile.className = "v3-mobile-reference-tile";
      const thumb = mobileV3ReferenceThumb(ref);
      const isGeneratedReference = sourceKind === "continuation_outputs";
      const purpose = usePolicyLabels[String(ref.use_policy || "").trim().toLowerCase()] || "生成依据";
      const referenceId = String(ref?.reference_id || "").trim();
      const outputId = mobileV3ReferenceContinuationIdentity(ref);
      const defaultNote = isGeneratedReference
        ? `来自项目成片，延续${purpose}；不替代原图或人物资产。`
        : `原始输入，用于${purpose}。`;
      const removalLabel = isGeneratedReference ? "取消沿用" : "不再作为生成依据";
      tile.innerHTML = `
        <div class="v3-mobile-reference-thumb">${thumb ? `<img alt="${escapeHtml(title)} ${index + 1}" loading="lazy" decoding="async" />` : `<span>参考</span>`}</div>
        <div class="v3-mobile-reference-copy">
          <span class="v3-mobile-reference-origin">${isGeneratedReference ? "项目成片" : "用户原图"}</span>
          <strong>${escapeHtml(ref.label || (isGeneratedReference ? "已选成片方向" : "上传参考图"))}</strong>
          <small>${escapeHtml(ref.user_note || ref.selection_reason || defaultNote)}</small>
          <div class="v3-mobile-reference-actions">
            <button type="button" data-mobile-v3-reference-action="remove" data-mobile-v3-reference-id="${escapeHtml(referenceId)}" data-mobile-v3-output-id="${escapeHtml(outputId)}" data-mobile-v3-reference-source="${escapeHtml(isGeneratedReference ? "generated_selected" : "uploaded")}">${removalLabel}</button>
          </div>
        </div>
      `;
      grid?.appendChild(tile);
      const image = tile.querySelector("img");
      if (image) bindImageWithFallback(image, [thumb], { emptyAlt: `${title} ${index + 1}` });
    });
    board.appendChild(group);
  };

  if (!sourceLibrary.length) {
    renderGroup("原始参考图", "来自你的上传，是本次生成依据。", groups.original_inputs, "original_inputs");
  }
  renderGroup("已选延续方向", "来自项目成片，只沿用允许继承的方向。", groups.continuation_outputs, "continuation_outputs");
  const usedSources = Array.isArray(project?.metadata?.doc281_used_source_disclosures)
    ? project.metadata.doc281_used_source_disclosures : [];
  usedSources.forEach((disclosure) => {
    const labels = (Array.isArray(disclosure?.sources) ? disclosure.sources : [])
      .filter((source) => source && typeof source === "object" && source.category === "project_original" && source.label === "Selected original")
      .map(() => "Selected original");
    if (!labels.length) return;
    const note = document.createElement("p");
    note.className = "v3-mobile-reference-used-source";
    note.textContent = `${String(disclosure.output_label || "Output").trim()}: ${labels.join("; ")}`;
    board.appendChild(note);
  });
}

async function selectMobileV3OutputItem(item, actionButton = null) {
  const projectId = mobileV3State.currentProject?.project_id;
  const jobId = item?.job_id || mobileV3State.currentJob?.job_id || "";
  const outputId = mobileV3OutputId(item);
  if (!projectId || !jobId || !outputId) {
    updateMobileV3Status("这张图片暂时不能设为主图。");
    return;
  }
  const project = mobileV3State.currentProject;
  if (project?.metadata?.continuity_anchor && window.AlchemyContinuity) {
    const outputId = String(item?.output_id || "");
    if (!outputId || !jobId) return;
    await window.AlchemyContinuity.bind({
      project, request: (path, options) => mobileV3Request(path, options),
      refresh: () => refreshMobileV3ProjectDetail(project.project_id),
      isCurrent: (id) => mobileV3State.currentProject?.project_id === id,
      notify: (text, tone) => updateMobileV3Status(text),
    }, {output_id: outputId, job_id: jobId}, actionButton);
    return;
  }
  try {
    setMobileV3Busy(true);
    const payload = await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/jobs/${encodeURIComponent(jobId)}/select`, {
      method: "POST",
      body: {
        selected_candidate_id: item?.candidate_id || null,
        selected_asset_id: item?.candidate_id ? null : (item?.asset_id || null),
        apply_memory_update: false,
        metadata: { frontend_surface: "commercial_v3_project_mode", selected_from: "mobile_project_output" },
      },
    });
    mobileV3State.currentProject = payload.project || mobileV3State.currentProject;
    mobileV3State.currentJob = payload.job_status || mobileV3State.currentJob;
    await refreshMobileV3ProjectDetail(projectId);
    updateMobileV3Status("已设为主图。原始参考图和人物资产仍然优先。");
  } catch (error) {
    updateMobileV3Status(`设为主图失败：${friendlyError(error)}`);
  } finally {
    setMobileV3Busy(false);
  }
}

async function removeMobileV3OutputFromProject(item, actionButton = null) {
  const projectId = mobileV3State.currentProject?.project_id;
  const outputId = mobileV3OutputId(item);
  if (!projectId || !outputId) {
    updateMobileV3Status("这张图片暂时没有可移除的记录。");
    return;
  }
  const confirmationText = "从当前项目成果中移除这张图？\n\n它不会删除服务器中的图片文件或项目历史，只会停止把这张图作为当前项目成果和后续生成方向。";
  const confirmed = window.confirm(globalThis.AlchemyLocale?.translate(confirmationText) ?? confirmationText);
  if (!confirmed) return;
  const originalButtonContent = actionButton?.innerHTML || "";
  try {
    if (actionButton) {
      actionButton.disabled = true;
      actionButton.setAttribute("aria-busy", "true");
      actionButton.innerHTML = '<span class="v3-continuity-loading-spinner" aria-hidden="true"></span><span class="v3-continuity-loading-label">正在移除</span>';
    }
    setMobileV3Busy(true);
    const payload = await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/unselect`, {
      method: "POST",
      body: {
        plain_text: "用户从当前项目成果中移除了这张图。",
        metadata: { frontend_surface: "commercial_v3_project_mode", removed_from: "mobile_project_output" },
      },
    });
    const updatedProject = payload.project || mobileV3State.currentProject;
    mobileV3State.currentProject = updatedProject;
    mobileV3State.projects = [updatedProject, ...mobileV3State.projects.filter((item) => item.project_id !== projectId)];
    renderMobileV3ProjectOutputs(updatedProject);
    try {
      await refreshMobileV3ProjectDetail(projectId);
    } catch (error) {
      updateMobileV3Status(`已从当前项目成果中移除；项目详情刷新失败：${friendlyError(error)}`);
      return;
    }
    updateMobileV3Status("已从当前项目成果中移除。这张图仍保留在项目历史里。");
  } catch (error) {
    updateMobileV3Status(`移除失败：${friendlyError(error)}`);
  } finally {
    if (actionButton?.isConnected && actionButton.getAttribute("aria-busy") === "true") {
      actionButton.disabled = false;
      actionButton.removeAttribute("aria-busy");
      actionButton.innerHTML = originalButtonContent;
    }
    setMobileV3Busy(false);
  }
}

async function bindMobileV3AutoIdentityAnchor(anchor) {
  const projectId = mobileV3State.currentProject?.project_id;
  const outputId = String(anchor?.output_id || "").trim();
  const projectAnchor = mobileV3ProjectAutoIdentityAnchor(mobileV3State.currentProject);
  const jobId = String(anchor?.job_id || projectAnchor?.job_id || "").trim();
  if (!projectId || !outputId || !jobId) {
    updateMobileV3Status("这张锚点图暂时不能绑定。");
    return;
  }
  try {
    setMobileV3Busy(true);
    const payload = await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/jobs/${encodeURIComponent(jobId)}/select`, {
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
    mobileV3State.currentProject = payload.project || mobileV3State.currentProject;
    mobileV3State.currentJob = payload.job_status || mobileV3State.currentJob;
    await refreshMobileV3ProjectDetail(projectId);
    updateMobileV3Status("已绑定人物身份锚点。");
  } catch (error) {
    updateMobileV3Status(`绑定失败：${friendlyError(error)}`);
  } finally {
    setMobileV3Busy(false);
  }
}

async function removeMobileV3ProjectReference(referenceId, outputId, sourceType = "") {
  const projectId = mobileV3State.currentProject?.project_id;
  if (!projectId) return;
  try {
    setMobileV3Busy(true);
    if (referenceId) {
      await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/references/${encodeURIComponent(referenceId)}/remove`, {
        method: "POST",
        body: {
          plain_text: "用户移除了项目参考",
          metadata: { frontend_surface: "commercial_v3_project_mode", removed_from: "mobile_reference_board" },
        },
      });
    } else if (outputId) {
      await mobileV3Request(`/projects/${encodeURIComponent(projectId)}/outputs/${encodeURIComponent(outputId)}/unselect`, {
        method: "POST",
        body: {
          plain_text: "用户取消了项目延续方向",
          metadata: { frontend_surface: "commercial_v3_project_mode", removed_from: "mobile_reference_board" },
        },
      });
    } else {
      updateMobileV3Status("这条参考暂时没有可更新的记录。");
      return;
    }
    await refreshMobileV3ProjectDetail(projectId);
    updateMobileV3Status(
      sourceType === "auto_identity_anchor"
        ? "已解绑人物身份锚点。这张图仍保留在项目成果和历史里。"
        : sourceType === "generated_selected"
          ? "已取消沿用这张成片。它仍保留在项目历史里。"
          : "已停止把这张原图作为后续生成依据。上传记录仍会保留。",
    );
  } catch (error) {
    updateMobileV3Status(`更新参考失败：${friendlyError(error)}`);
  } finally {
    setMobileV3Busy(false);
  }
}

function renderMobileV3Timeline(items = mobileV3State.currentTimeline) {
  const node = document.querySelector("#mobileV3Timeline");
  if (!node) return;
  node.innerHTML = "";
  node.classList.toggle("empty-v2-list", !items.length);
  if (!items.length) {
    node.textContent = "项目开始后，关键动作会显示在这里。";
    return;
  }
  items.slice(0, 12).forEach((item) => {
    const row = document.createElement("article");
    row.className = "v3-mobile-timeline-row";
    row.innerHTML = `
      <strong>${escapeHtml(mobileV3TimelineTitle(item))}</strong>
      <span>${escapeHtml(mobileV3TimelineNote(item))}</span>
      <small>${escapeHtml(formatDate(item.created_at || item.timestamp || item.updated_at))}</small>
    `;
    node.appendChild(row);
  });
}

function handleMobileV3GalleryPreviewClick(event) {
  const button = event.target.closest("[data-mobile-v3-gallery-preview]");
  if (!button) return;
  event.preventDefault();
  event.stopPropagation();
  const item = button.__mobileV3OutputItem || [...(mobileV3State.outputs || []), ...(mobileV3State.reviewOutputs || [])]
    .find((output) => mobileV3OutputId(output) === button.dataset.mobileV3GalleryPreview);
  if (!item) return;
  const reviewOnly = button.dataset.mobileV3ReviewOnly === "true"
    || button.classList.contains("review-only")
    || item?.review_only === true
    || item?.metadata?.review_only === true;
  const thumbnail = button.querySelector("img");
  const loadedThumbnailUrl = thumbnail?.complete && thumbnail.naturalWidth > 0 ? thumbnail.currentSrc : "";
  openMobileV3OutputLightbox(item, { reviewOnly, loadedThumbnailUrl });
}

function mobileV3ReviewImageReason(item) {
  const direct = String(item?.review_reason || item?.metadata?.review_reason || "").trim();
  if (direct) return direct;
  const review = mobileV3State.currentJob?.metadata?.post_generation_review_package
    || mobileV3State.currentJob?.metadata?.post_generation_review
    || {};
  const metadata = item?.metadata && typeof item.metadata === "object" ? item.metadata : {};
  const outputId = String(item?.output_id || metadata.output_id || "").trim();
  const candidateId = String(item?.candidate_id || metadata.candidate_id || "").trim();
  const assetId = String(item?.asset_id || metadata.asset_id || "").trim();
  const inspections = Array.isArray(review.inspections) ? review.inspections : [];
  const inspection = (outputId && inspections.find((row) => String(row?.output_id || "") === outputId))
    || (candidateId && inspections.find((row) => String(row?.candidate_id || "") === candidateId))
    || (assetId && inspections.find((row) => String(row?.asset_id || "") === assetId));
  const issues = Array.isArray(inspection?.detected_issues)
    ? inspection.detected_issues.map((issue) => issue?.message || issue?.code || "").filter(Boolean)
    : [];
  return String(inspection?.review_reason || issues.join("；") || "仅供复核，不属于正式交付。").trim();
}

function openMobileV3OutputLightbox(item, { promptOpen = false, reviewOnly = false, loadedThumbnailUrl = "" } = {}) {
  const isReviewOnly = reviewOnly || item?.review_only === true || item?.metadata?.review_only === true;
  openImageLightbox({
    id: mobileV3OutputId(item),
    title: isReviewOnly ? "复核图 · 非正式交付" : "V3 项目图片",
    url: mobileV3FullUrl(item),
    downloadUrl: mobileV3DownloadUrl(item),
    thumbnailUrl: mobileV3ThumbUrl(item),
    loadedThumbnailUrl,
    previewUrl: mobileV3PreviewUrl(item),
    format: item?.metadata?.format || "png",
    meta: isReviewOnly
      ? `${mobileV3ReviewImageReason(item)}\n仅供复核，不属于正式交付。`
      : mobileV3OutputSummary(item),
    promptText: item?.metadata?.final_prompt || item?.prompt || "",
  });
  if (promptOpen && els.lightboxPromptPanel?.hidden) toggleLightboxPrompt();
}

function mobileV3OutputsByProject() {
  const map = new Map();
  (mobileV3State.outputs || []).forEach((item) => {
    if (mobileV3FailureArtifactExpired(item)) return;
    const projectId = item.project_id || item.metadata?.project_id;
    if (!projectId) return;
    const list = map.get(projectId) || [];
    list.push(item);
    map.set(projectId, list);
  });
  for (const list of map.values()) list.sort((a, b) => new Date(b.created_at || b.updated_at || 0) - new Date(a.created_at || a.updated_at || 0));
  return map;
}

function mobileV3OutputsForProject(projectId) {
  return mobileV3OutputsByProject().get(projectId) || [];
}

function mobileV3ReviewOutputsForProject(projectId) {
  return (mobileV3State.reviewOutputs || [])
    .filter((item) => String(item?.project_id || item?.metadata?.project_id || "") === String(projectId || "") && !mobileV3FailureArtifactExpired(item));
}

function mobileV3OutputDeliveryState(item) {
  return String(item?.delivery_state || item?.metadata?.delivery_state || "final_delivery").trim() || "final_delivery";
}

function mobileV3FinalDeliveryProjection(job = mobileV3State.currentJob) {
  const projection = job?.metadata?.final_delivery;
  return projection && typeof projection === "object" ? projection : null;
}

function mobileV3JobDeliveryWithheld(job = mobileV3State.currentJob) {
  if (job?.metadata?.image_billing?.status === "pending") return false;
  const projection = mobileV3FinalDeliveryProjection(job);
  return Boolean(
    projection?.delivery_gate_applies === true
      && projection?.automatic_delivery_available !== true,
  );
}

function mobileV3FormalPartialDeliveryNotice(job = mobileV3State.currentJob) {
  const projection = mobileV3FinalDeliveryProjection(job);
  const eligibleCount = Number(projection?.final_delivery_output_count || 0);
  if (
    projection?.partial_delivery !== true
    || projection?.automatic_delivery_available !== true
    || !Number.isSafeInteger(eligibleCount)
    || eligibleCount <= 0
  ) return "";
  const failedCount = Number(projection.generation_failed_count || 0);
  if (failedCount > 0) return `已交付 ${eligibleCount} 张合格图片，另有 ${failedCount} 张生成失败。`;
  return `已交付 ${eligibleCount} 张合格图片；其余图片未通过审核或需要人工确认。`;
}

function mobileV3JobReviewLines(job = mobileV3State.currentJob) {
  const review = job?.metadata?.post_generation_review || job?.metadata?.post_generation_review_package || {};
  const summary = Array.isArray(review?.user_visible_summary) ? review.user_visible_summary : [];
  const inspections = Array.isArray(review?.inspections) ? review.inspections : [];
  const retrySummary = job?.metadata?.visual_auto_retry || {};
  const executedCount = Number(retrySummary.executed_count || 0);
  const maxAttempts = Number(retrySummary.max_attempts || 0);
  const issueLines = inspections
    .flatMap((item) => (Array.isArray(item?.detected_issues) ? item.detected_issues : []))
    .map((issue) => {
      const code = String(issue?.code || "").trim().toLowerCase();
      if (code.includes("exhausted_refine_budget")) return "自动精修次数已用完";
      if (code.includes("reject_recommendation") || code === "reject") return "自动审查建议暂不交付这张图片";
      return issue?.message || "";
    })
    .filter(Boolean);
  return [...new Set([
    ...summary,
    ...issueLines,
    ...(maxAttempts > 0 && executedCount >= maxAttempts ? ["自动精修次数已用完，系统没有继续重复提交。"] : []),
  ])].slice(0, 5);
}

function mobileV3UniversalReviewHoldKind(job = mobileV3State.currentJob) {
  const review = job?.metadata?.post_generation_review || job?.metadata?.post_generation_review_package || {};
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

function mobileV3JobFinalDeliveryHoldLabel(job = mobileV3State.currentJob) {
  const kind = mobileV3UniversalReviewHoldKind(job);
  if (kind === "evidence_incomplete") return "审核证据需确认";
  if (kind === "review_uncertain") return "自动审核需确认";
  if (kind === "quality_failure") return "视觉问题需处理";
  return "自动审查未通过";
}

function mobileV3JobFinalDeliveryNotice(job = mobileV3State.currentJob) {
  const lines = mobileV3JobReviewLines(job);
  const kind = mobileV3UniversalReviewHoldKind(job);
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

function mobileV3JobAwaitingFinalDelivery(job) {
  return job?.status === "finalizing" || Boolean(job?.metadata?.delivery_settling)
    || job?.metadata?.image_billing?.status === "pending";
}

function mobileV3ImageBillingNotice(job) {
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

function mobileV3JobHasTerminalOutcome(job = mobileV3State.currentJob) {
  const status = String(job?.status || "").trim().toLowerCase();
  if (["blocked", "failed", "not_found"].includes(status)) return true;
  if (!["generated", "selected"].includes(status)) return false;
  return !mobileV3JobAwaitingFinalDelivery(job);
}

function mobileV3ReviewOnlyJobImageItems(job = mobileV3State.currentJob) {
  if (!job || mobileV3FailureArtifactExpired(job) || !mobileV3JobDeliveryWithheld(job)) return [];
  const candidates = Array.isArray(job.candidates) ? job.candidates : [];
  const assets = Array.isArray(job.asset_series) ? job.asset_series : [];
  const review = job?.metadata?.post_generation_review || job?.metadata?.post_generation_review_package || {};
  const reviewOutputIds = new Set(
    (Array.isArray(review?.review_output_ids) ? review.review_output_ids : [])
      .map((item) => String(item || "").trim())
      .filter(Boolean),
  );
  const projectReviewItems = mobileV3ReviewOutputsForProject(mobileV3State.currentProject?.project_id)
    .filter((item) => {
      const itemJobId = String(item?.job_id || item?.metadata?.job_id || item?.related_job_id || "").trim();
      return itemJobId === String(job.job_id || "").trim()
        || (!itemJobId && reviewOutputIds.has(mobileV3OutputId(item)));
    });
  const source = mergeMobileV3ReviewImageSources(projectReviewItems, candidates, assets);
  return source.filter((item) => {
    const identity = mobileV3OutputId(item);
    const selectionState = String(item?.selection_state || "").trim().toLowerCase();
    return (
      selectionState !== "rejected"
      && Boolean(mobileV3ThumbUrl(item) || mobileV3PreviewUrl(item) || mobileV3FullUrl(item))
    );
  });
}

function mergeMobileV3ReviewImageSources(...sources) {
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

function mobileV3DedupeOutputItems(items) {
  const seen = new Set();
  return (Array.isArray(items) ? items : []).filter((item) => {
    const identity = String(mobileV3OutputId(item) || "").trim();
    if (!identity) return true;
    if (seen.has(identity)) return false;
    seen.add(identity);
    return true;
  });
}

function mobileV3FinalOutputsForProject(projectId) {
  const outputs = mobileV3OutputsForProject(projectId);
  const project = mobileV3State.currentProject?.project_id === projectId
    ? mobileV3State.currentProject
    : mobileV3State.projects.find((item) => item?.project_id === projectId);
  const selectionStates = new Map(
    (Array.isArray(project?.selected_output_states) ? project.selected_output_states : [])
      .map((item) => [String(item?.output_id || ""), String(item?.selection_state || "selected")]),
  );
  return mobileV3DedupeOutputItems(outputs).filter((item) => {
    const outputId = mobileV3OutputId(item);
    const selectionState = String(selectionStates.get(outputId) || item?.selection_state || item?.metadata?.selection_state || "selected");
    return selectionState !== "unselected" && selectionState !== "rejected" && mobileV3CanonicalFinalDelivery(item);
  });
}

function mobileV3ExpectedImageCountForJob(job = mobileV3State.currentJob, explicitCount = null) {
  const metadata = job?.metadata || {};
  const autoGenerateMetadata = job?.auto_generate?.metadata || {};
  const candidates = [explicitCount, metadata.requested_image_count, autoGenerateMetadata.requested_image_count, mobileV3State.generationCount];
  for (const value of candidates) {
    const number = Number.parseInt(String(value ?? ""), 10);
    if (Number.isFinite(number) && number > 0) return number;
  }
  return null;
}

function mobileV3RecoveredJobFromProjectOutputs(projectId, jobId, baseJob = mobileV3State.currentJob, { allowPartial = false } = {}) {
  if (["pending", "blocked"].includes(baseJob?.metadata?.image_billing?.status)) return null;
  const targetJobId = String(jobId || "").trim();
  if (!projectId || !targetJobId) return null;
  const outputs = mobileV3FinalOutputsForProject(projectId).filter((item) => item?.job_id === targetJobId || item?.metadata?.job_id === targetJobId || item?.related_job_id === targetJobId);
  if (!outputs.length) return null;
  const expectedCount = mobileV3ExpectedImageCountForJob(baseJob);
  const partialRecovery = allowPartial && Number.isFinite(expectedCount) && outputs.length < expectedCount;
  const missingCount = partialRecovery ? Math.max(0, expectedCount - outputs.length) : 0;
  return {
    ...(baseJob || {}),
    job_id: targetJobId,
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
              source_record_status: String(baseJob?.status || "blocked"),
              requested_image_count: expectedCount,
              delivered_output_count: outputs.length,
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

function mobileV3CanonicalFinalDelivery(item) {
  if (!item || mobileV3OutputDeliveryState(item) !== "final_delivery") return false;
  const sourceType = String(item?.source_type || item?.metadata?.source_type || "").trim().toLowerCase();
  if (sourceType === "selected_output" || sourceType === "generated_selected") return false;
  return Boolean(mobileV3ThumbUrl(item) || mobileV3PreviewUrl(item) || mobileV3FullUrl(item));
}

function mobileV3ProcessOutputsForProject(projectId) {
  return mobileV3OutputsForProject(projectId).filter((item) => {
    const state = mobileV3OutputDeliveryState(item);
    return state === "superseded" || state === "process_only" || item?.metadata?.retry_superseded;
  });
}

async function loadMobileV3ProjectOutputs(projectId, { limit = 80, shouldContinue = null, preserveOnError = false } = {}) {
  if (!projectId || !mobileV3GenerationSessionOwns(shouldContinue)) return [];
  const token = getVeyraToken();
  const detailEpoch = mobileV3State.projectDetailEpoch;
  const jobId = mobileV3State.currentJob?.job_id;
  const generation = mobileV3State.followingGeneration;
  const reads = mobileV3State.projectGalleryReads ||= new Map();
  const receipt = {};
  reads.set(projectId, receipt);
  const ownsView = () => reads.get(projectId) === receipt
    && mobileV3State.currentProject?.project_id === projectId
    && mobileV3State.projectDetailEpoch === detailEpoch
    && getVeyraToken() === token;
  const owns = () => ownsView()
    && (!jobId || mobileV3State.currentJob?.job_id === jobId)
    && (!mobileV3State.followingGeneration || mobileV3State.followingGeneration === generation);
  const finishRead = () => {
    if (reads.get(projectId) === receipt) reads.delete(projectId);
  };
  const path = `/project-outputs?limit=${encodeURIComponent(String(limit))}&compact=true&project_id=${encodeURIComponent(projectId)}`;
  const applyPayload = (payload) => {
    const outputs = Array.isArray(payload.items) ? payload.items : [];
    const reviewOutputs = Array.isArray(payload.review_items) ? payload.review_items : [];
    const historyOutputs = Array.isArray(payload.history_items) ? payload.history_items : [];
    mobileV3MergeProjectOutputs(projectId, outputs, reviewOutputs, historyOutputs);
    mobileV3State.outputError = "";
    mobileV3State.previewProjectIds.delete(String(projectId));
    persistMobileV3Caches();
    renderMobileV3ProjectCards();
    if (mobileV3State.currentProject?.project_id === projectId) {
      renderMobileV3ProjectOutputs(mobileV3State.currentProject);
      renderMobileV3ProjectGallery(mobileV3State.currentProject);
    }
    return outputs;
  };
  let background = false;
  try {
    const payload = await readWithTimeout(mobileV3Request, path, { retry: true });
    if (!ownsView() || !mobileV3GenerationSessionOwns(shouldContinue)) return [];
    return applyPayload(payload);
  } catch (error) {
    if (!ownsView() || !mobileV3GenerationSessionOwns(shouldContinue)) return [];
    if (v3TransientReadError(error) && owns()) {
      background = true;
      void retryV3Read(() => readWithTimeout(mobileV3Request, path), owns, { delayFirst: true })
        .then((payload) => { if (payload && owns()) applyPayload(payload); })
        .catch((retryError) => { if (owns()) mobileV3State.outputError = friendlyError(retryError); })
        .finally(finishRead);
      return [];
    }
    mobileV3State.outputError = friendlyError(error);
    if (preserveOnError || error.name === "TimeoutError") return [];
    mobileV3MergeProjectOutputs(projectId, [], []);
    mobileV3State.outputsLoaded = false;
    clearMobileV3Caches();
    persistMobileV3Caches();
    renderMobileV3ProjectCards();
    if (mobileV3State.currentProject?.project_id === projectId) {
      renderMobileV3ProjectOutputs(mobileV3State.currentProject);
      renderMobileV3ProjectGallery(mobileV3State.currentProject);
    }
    return [];
  } finally {
    if (!background) finishRead();
  }
}

function mobileV3MergeProjectOutputs(projectId, outputs = [], reviewOutputs = null, historyOutputs = null) {
  if (!projectId || !Array.isArray(outputs)) return;
  const nextOutputs = [
    ...outputs,
    ...(Array.isArray(historyOutputs) ? historyOutputs : []),
  ].filter(Boolean);
  const rest = (mobileV3State.outputs || []).filter((item) => {
    const itemProjectId = item.project_id || item.metadata?.project_id;
    return itemProjectId !== projectId;
  });
  mobileV3State.outputs = [...nextOutputs, ...rest];
  if (Array.isArray(reviewOutputs)) {
    const nextReviewOutputs = reviewOutputs.filter(Boolean);
    const reviewRest = (mobileV3State.reviewOutputs || []).filter((item) => {
      const itemProjectId = item.project_id || item.metadata?.project_id;
      return itemProjectId !== projectId;
    });
    mobileV3State.reviewOutputs = [...nextReviewOutputs, ...reviewRest];
  }
}

function mobileV3DisplayOutputsForProject(project = mobileV3State.currentProject) {
  if (!project?.project_id) return [];
  return mobileV3FinalOutputsForProject(project.project_id);
}

function mobileV3SummaryThumbs(project) {
  const direct = Array.isArray(project?.latest_thumbnail_urls) ? project.latest_thumbnail_urls : [];
  const memory = Array.isArray(project?.memory_summary?.latest_thumbnail_urls) ? project.memory_summary.latest_thumbnail_urls : [];
  return [...direct, ...memory].map((url) => mobileV3MediaUrl(url)).filter(Boolean);
}

function mobileV3SummaryThumbOutputs(project) {
  return mobileV3SummaryThumbs(project).map((url, index) => ({
    output_id: `summary-thumb-${project?.project_id || "project"}-${index}`,
    project_id: project?.project_id || "",
    thumbnail_url: url,
    preview_url: url,
    download_url: url,
    summary: "项目图片",
    created_at: project?.updated_at || project?.created_at || "",
    metadata: { summary_only: true },
  }));
}

function mobileV3ProjectThumbnailItem(project) {
  const thumbnails = mobileV3ProjectHomeThumbnailUrls(project);
  const formalThumbnails = mobileV3ProjectHomeFormalThumbnailUrls(project);
  const reviewThumbnails = Array.isArray(project?.latest_review_thumbnail_urls)
    ? project.latest_review_thumbnail_urls.filter(Boolean)
    : [];
  const reviewOnly = !formalThumbnails.length && reviewThumbnails.length > 0;
  const thumbnailUrl = thumbnails[0] || "";
  if (!thumbnailUrl) return null;
  return {
    project_id: project.project_id,
    project_title: mobileV3ProjectTitle(project),
    project_goal: mobileV3ProjectDisplayGoal(project),
    template_id: project?.primary_template_id || project?.template_id || "general_template",
    thumbnail_url: thumbnailUrl,
    preview_url: thumbnailUrl,
    download_url: thumbnailUrl,
    created_at: project.updated_at || project.created_at || "",
    updated_at: project.updated_at || project.created_at || "",
    ...(reviewOnly ? { review_only: true } : {}),
    metadata: {
      project_id: project.project_id,
      template_id: project?.primary_template_id || project?.template_id || "general_template",
      thumbnail_url: thumbnailUrl,
      display_only_project_cover: true,
      ...(reviewOnly ? { review_only: true, home_review_preview: true } : {}),
    },
  };
}

function mobileV3ProjectHomeFormalThumbnailUrls(project) {
  const thumbnails = Array.isArray(project?.latest_thumbnail_urls)
    ? project.latest_thumbnail_urls.map(mobileV3HomeThumbnailUrl).filter(Boolean)
    : [];
  const formalEmpty = mobileV3ProjectVisibleOutputCountKnown(project)
    && mobileV3ProjectVisibleOutputCount(project) === 0
    && mobileV3ProjectHistoryOutputCountKnown(project)
    && mobileV3ProjectHistoryOutputCount(project) === 0;
  return formalEmpty ? [] : thumbnails;
}

function mobileV3ProjectHomeThumbnailUrls(project) {
  const formalThumbnails = mobileV3ProjectHomeFormalThumbnailUrls(project);
  const reviewThumbnails = Array.isArray(project?.latest_review_thumbnail_urls)
    ? project.latest_review_thumbnail_urls.map(mobileV3HomeThumbnailUrl).filter(Boolean)
    : [];
  return [...formalThumbnails, ...reviewThumbnails];
}

function mobileV3ReadableText(...values) {
  for (const value of values) {
    if (typeof value !== "string") continue;
    const text = value.trim();
    const compact = text.replace(/\s/g, "");
    if (!compact) continue;
    const replacements = (compact.match(/[?\uFFFD]/g) || []).length;
    if (compact.length < 4 || replacements / compact.length < 0.35) return text;
  }
  return "";
}

function mobileV3ProjectTitle(project) {
  return mobileV3ReadableText(project?.title, project?.project_title, project?.short_summary)
    || mobileV3ReadableText(project?.user_goal, project?.goal, project?.project_goal).slice(0, 32)
    || "V3 项目图片";
}

function mobileV3ProjectGoal(project) {
  return project?.user_goal || project?.goal || project?.short_summary || "继续生成项目图片";
}

function mobileV3ProjectDisplayGoal(project) {
  return mobileV3ReadableText(project?.user_goal, project?.goal, project?.short_summary, project?.project_goal)
    || "继续这个项目";
}

function mobileV3TemplateLabel(templateId) {
  const map = {
    general_template: "通用模板",
    ecommerce_template: "电商模板",
    photographer_template: "摄影师模板",
    brand_ip_template: "品牌 IP",
    new_media_template: "新媒体模板",
    private_domain_template: "私域模板",
  };
  return map[templateId] || "项目类型待确认";
}

function mobileV3PhotographyRoleLabel(roleKey) {
  return {
    hero_photograph: "单张作品",
    session_hero: "主作品",
    environmental_context: "环境场景",
    detail_or_moment: "细节 / 瞬间",
  }[String(roleKey || "")] || "摄影作品";
}

function renderMobileV3PhotographyRoleBoard(job, project = mobileV3State.currentProject) {
  const board = document.querySelector("#mobileV3PhotographyRoleBoard");
  if (!board) return;
  const isPhotography = mobileV3ScenarioForTemplate(project?.primary_template_id || project?.template_id) === "photography";
  const summary = job?.metadata?.specialized_execution_summary;
  const roles = Array.isArray(summary?.roles) ? summary.roles : [];
  board.hidden = !isPhotography || !roles.length;
  if (!isPhotography || !roles.length) {
    board.innerHTML = "";
    return;
  }
  const held = Boolean(summary?.final_delivery_withheld || job?.metadata?.review_certification?.final_delivery_withheld);
  board.innerHTML = `
    <strong>${roles.length === 3 ? "三张专业套图进度" : "单张摄影进度"}</strong>
    <p>${held ? "本次暂不自动交付；请先查看未完成或需要确认的作品。" : "每张作品会独立生成和检查。"}</p>
    <div class="v3-mobile-photo-role-grid">
      ${roles.map((role) => {
        const blocked = Boolean(role?.provider_failure) || ["blocked", "failed"].includes(String(role?.status || ""));
        const manual = ["manual_confirmation", "manual_confirmation_required"].includes(String(role?.verification_state || role?.review_status || ""));
        const ready = role?.real_pixel_certified === true || String(role?.verification_state || "") === "verified";
        const state = blocked ? "暂时不能交付" : manual ? "需要确认" : ready ? "已完成" : ["generated", "selected", "ready"].includes(String(role?.status || "")) ? "检查中" : "生成中";
        const note = blocked ? "本次未生成可交付图片，可稍后从项目继续尝试。" : manual ? "需要人工确认，暂不会自动交付。" : ready ? "已作为当前交付保留。" : "正在独立处理这张作品。";
        return `<article class="${blocked ? "blocked" : manual ? "attention" : ""}"><strong>${escapeHtml(mobileV3PhotographyRoleLabel(role?.role_key))}</strong><span>${escapeHtml(state)}</span><small>${escapeHtml(note)}</small></article>`;
      }).join("")}
    </div>
  `;
}

function mobileV3ShortText(value, limit = 36) {
  const text = String(value || "").trim();
  if (!text) return "";
  return text.length > limit ? `${text.slice(0, Math.max(0, limit - 1))}…` : text;
}

function mobileV3OutputId(item) {
  return item?.output_id || item?.metadata?.output_id || item?.id || item?.asset_id || item?.candidate_id || "";
}

function mobileV3ProjectOutputStateMap(project = mobileV3State.currentProject) {
  const states = new Map();
  if (!Array.isArray(project?.selected_output_states)) return states;
  project.selected_output_states.forEach((item) => {
    const outputId = mobileV3OutputId(item);
    if (outputId) states.set(String(outputId), String(item?.selection_state || "selected"));
  });
  return states;
}

function mobileV3IsOutputItemSelected(item, project = mobileV3State.currentProject) {
  const outputId = mobileV3OutputId(item);
  if (!outputId) return false;
  const state = mobileV3ProjectOutputStateMap(project).get(String(outputId));
  if (state) return state === "selected";
  if (item?.selected === true || String(item?.selection_state || "") === "selected") return true;
  return Array.isArray(project?.selected_output_refs)
    && project.selected_output_refs.some((ref) => String(mobileV3OutputId(ref)) === String(outputId));
}

function mobileV3OutputSummary(item) {
  return mobileV3ReadableText(item?.summary, item?.user_input, item?.metadata?.user_input, item?.metadata?.prompt_summary)
    || "可继续使用";
}

function mobileV3ReferenceSourceType(ref) {
  const source_type = String(ref?.source_type || "").trim().toLowerCase();
  if (source_type === "generated_selected" || ref?.created_from_output_id) return "generated_selected";
  return "uploaded";
}

function mobileV3ReferenceContinuationIdentity(ref) {
  return String(ref?.created_from_output_id || ref?.output_id || ref?.asset_ref_id || ref?.reference_id || "").trim();
}

function mobileV3ReferenceContentDigest(ref) {
  return String(ref?.content_sha256 || ref?.metadata?.content_sha256 || "").trim().toLowerCase();
}

function mobileV3UploadedProductReference(ref) {
  if (mobileV3ReferenceSourceType(ref) !== "uploaded") return false;
  return ["product", "product_identity"].includes(String(ref?.use_policy || "").trim().toLowerCase());
}

function mobileV3EcommerceProjectView(project = mobileV3State.currentProject) {
  const view = project?.metadata?.ecommerce_project_view;
  if (!view || typeof view !== "object") return null;
  if (view.schema_version !== "doc263_ecommerce_project_view_v1") return null;
  if (!view.groups || typeof view.groups !== "object") return null;
  return view;
}

function mobileV3EcommerceProjectViewGroup(view, key) {
  const group = view?.groups?.[key];
  return group && typeof group === "object" ? group : {};
}

function mobileV3EcommerceProjectViewItems(view, key) {
  const items = mobileV3EcommerceProjectViewGroup(view, key).items;
  return Array.isArray(items) ? items.filter(Boolean) : [];
}

function mobileV3EcommerceProjectViewHistory(view) {
  const group = mobileV3EcommerceProjectViewGroup(view, "generated_and_review_history");
  return {
    delivered_outputs: Array.isArray(group.delivered_outputs) ? group.delivered_outputs.filter(Boolean) : [],
    review_withheld_outputs: Array.isArray(group.review_withheld_outputs) ? group.review_withheld_outputs.filter(Boolean) : [],
    failed_attempts: Array.isArray(group.failed_attempts) ? group.failed_attempts.filter(Boolean) : [],
  };
}

function mobileV3EcommerceProjectReferenceGroups(project = mobileV3State.currentProject) {
  const view = mobileV3EcommerceProjectView(project);
  if (!view) return null;
  const original_inputs = mobileV3EcommerceProjectViewItems(view, "original_product_inputs").map((item) => ({
    ...item,
    source_type: "uploaded",
    use_policy: "product",
    label: item.label || "原始商品图",
  }));
  const continuation_outputs = mobileV3EcommerceProjectViewItems(view, "selected_continuation_directions").map((item) => ({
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

function mobileV3ProjectSourceLibraryEntries(project = mobileV3State.currentProject) {
  if (project?.primary_template_id !== "ecommerce_template") return [];
  const library = project?.metadata?.ecommerce_product_truth_inputs || project?.metadata?.project_source_library;
  if (!library || typeof library !== "object" || library.schema_version !== "doc270_project_source_library_public_v1") return [];
  return Array.isArray(library.entries)
    ? library.entries.filter((entry) => entry && typeof entry === "object" && entry.association_reference_id)
    : [];
}

function renderMobileV3ProjectSourceLibraryGroup(board, entries) {
  if (!entries.length) return;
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
  group.className = "v3-mobile-reference-group project_source_library";
  group.innerHTML = `
    <div class="v3-mobile-reference-group-head">
      <div>
        <strong>项目原始素材</strong>
        <small>当前项目上传的原图目录；人物资产、延续方向和历史记录保持分开。</small>
      </div>
      <span>${entries.length} 张</span>
    </div>
    <div class="v3-mobile-reference-group-grid"></div>
  `;
  const grid = group.querySelector(".v3-mobile-reference-group-grid");
  entries.forEach((entry, index) => {
    const available = entry.availability_state === "ready_verified";
    const tile = document.createElement("article");
    tile.className = "v3-mobile-reference-tile v3-mobile-source-library-tile";
    tile.dataset.mobileV3SourceLibraryAssociation = String(entry.association_reference_id);
    tile.innerHTML = `
      <div class="v3-mobile-reference-thumb"><span>原图</span></div>
      <div class="v3-mobile-reference-copy">
        <span class="v3-mobile-reference-origin">${available ? "已验证原始素材" : "原始素材需处理"}</span>
        <strong>${escapeHtml(entry.label || `项目原始素材 ${index + 1}`)}</strong>
        <small>${escapeHtml(states[entry.availability_state] || "需处理")}</small>
      </div>
    `;
    grid?.appendChild(tile);
  });
  board.appendChild(group);
}

function mobileV3LegacyContinuationReference(ref) {
  return {
    reference_id: ref.output_ref_id,
    source_type: "generated_selected",
    asset_ref_id: mobileV3OutputId(ref),
    preview_url: ref.thumbnail_url || ref.preview_url,
    label: "已选成片方向",
    user_note: ref.selection_reason,
    use_policy: "style",
    created_from_job_id: ref.job_id,
    created_from_output_id: ref.output_id || mobileV3OutputId(ref),
    _legacyOutputRef: ref,
  };
}

function mobileV3ProjectReferenceGroups(project = mobileV3State.currentProject) {
  const ecommerceGroups = mobileV3EcommerceProjectReferenceGroups(project);
  if (ecommerceGroups) return ecommerceGroups;
  const original_inputs = [];
  const continuation_outputs = [];
  const continuation_ids = new Set();
  const uploaded_product_digests = new Set();
  const active = Array.isArray(project?.reference_assets) ? project.reference_assets.filter((item) => item && item.status !== "inactive") : [];

  active.forEach((ref) => {
    if (mobileV3ReferenceSourceType(ref) === "generated_selected") {
      const identity = mobileV3ReferenceContinuationIdentity(ref);
      if (identity) continuation_ids.add(identity);
      continuation_outputs.push(ref);
      return;
    }
    const contentDigest = mobileV3ReferenceContentDigest(ref);
    if (mobileV3UploadedProductReference(ref) && contentDigest) {
      if (uploaded_product_digests.has(contentDigest)) return;
      uploaded_product_digests.add(contentDigest);
    }
    original_inputs.push(ref);
  });

  (Array.isArray(project?.selected_output_refs) ? project.selected_output_refs : []).filter(Boolean).forEach((ref) => {
    const identity = mobileV3OutputId(ref);
    if (!identity || continuation_ids.has(identity)) return;
    continuation_outputs.push(mobileV3LegacyContinuationReference(ref));
    continuation_ids.add(identity);
  });

  return { original_inputs, continuation_outputs };
}

function mobileV3UsefulReferences(project = mobileV3State.currentProject) {
  const ecommerceGroups = mobileV3EcommerceProjectReferenceGroups(project);
  if (ecommerceGroups) return [...ecommerceGroups.original_inputs, ...ecommerceGroups.continuation_outputs];
  const active = Array.isArray(project?.reference_assets) ? project.reference_assets.filter((item) => item && item.status !== "inactive") : [];
  if (active.length) return active;
  return (Array.isArray(project?.selected_output_refs) ? project.selected_output_refs : []).filter(Boolean).map(mobileV3LegacyContinuationReference);
}

function mobileV3ReferenceThumb(ref) {
  return mobileV3MediaUrl(
    ref?.thumbnail_url ||
    ref?.preview_url ||
    ref?.download_url ||
    ref?._legacyOutputRef?.thumbnail_url ||
    ref?._legacyOutputRef?.preview_url ||
    ""
  );
}

function mobileV3ProjectAutoIdentityAnchor(project = mobileV3State.currentProject) {
  const anchor = project?.metadata?.doc73_auto_identity_anchor;
  if (!anchor || typeof anchor !== "object" || !String(anchor.output_id || "").trim()) return null;
  return anchor;
}

function mobileV3ReferenceMeta(ref) {
  return ref?.user_note || ref?.selection_reason || ref?.use_policy || ref?.source_type || "项目参考";
}

function mobileV3TimelineTitle(item) {
  return item?.title || item?.label || item?.action || item?.event_type || "项目动作";
}

function mobileV3TimelineNote(item) {
  return item?.summary || item?.note || item?.detail || item?.description || "项目记录";
}

function mobileV3MediaUrl(url) {
  const value = String(url || "").trim();
  if (!value) return "";
  if (value.startsWith("/api/v3/creative-agent")) return `${mobileV3ApiBase}${value.slice("/api/v3/creative-agent".length)}`;
  return value;
}

function mobileV3ThumbUrl(item) {
  return mobileV3MediaUrl(item?.thumbnail_url || item?.metadata?.thumbnail_url || item?.preview_url || item?.metadata?.preview_url || "");
}

function mobileV3HomeThumbUrl(item) {
  return [
    item?.thumbnail_url,
    item?.metadata?.thumbnail_url,
    item?.preview_url,
    item?.metadata?.preview_url,
  ].map(mobileV3HomeThumbnailUrl).find(Boolean) || "";
}

function mobileV3HomeThumbnailUrl(value) {
  const url = String(value || "").trim();
  const match = url.match(/^((?:https?:\/\/[^/]+)?\/api\/v3\/creative-agent\/outputs\/[^/?#]+\/)(thumbnail|preview(?:\.webp)?|download|original)(?:[?#].*)?$/);
  return match ? mobileV3MediaUrl(match[2] === "thumbnail" ? url : `${match[1]}thumbnail`) : "";
}

function mobileV3PreviewUrl(item) {
  return mobileV3MediaUrl(item?.preview_url || item?.metadata?.preview_url || item?.thumbnail_url || item?.download_url || "");
}

function mobileV3FullUrl(item) {
  return mobileV3MediaUrl(item?.download_url || item?.metadata?.download_url || item?.preview_url || item?.thumbnail_url || "");
}

function mobileV3DownloadUrl(item) {
  return mobileV3MediaUrl(item?.download_url || item?.metadata?.download_url || mobileV3FullUrl(item));
}

function updateMobileV3Status(message) {
  setText("#mobileV3Notice", message);
}

function setText(selector, value) {
  const node = document.querySelector(selector);
  if (node) node.textContent = value;
}

function openMobileSurface(id, opener = null) {
  const view = document.querySelector(`[data-mobile-view="${id}"]`);
  const sheet = document.querySelector(`[data-mobile-sheet="${id}"]`);
  const surface = view || sheet;
  if (!surface) return;
  if (els.imageLightbox && !els.imageLightbox.hidden) closeImageLightbox();
  if (els.sampleGuideModal && !els.sampleGuideModal.hidden) closeSampleGuide();
  closeMobileSurface({
    silent: true,
    fromHistory: true,
    preserveV3Workspace: id.startsWith("v3-"),
  });
  updateMobileSummaries();
  if (view) {
    els.mobileViewLayer.hidden = false;
    view.hidden = false;
  } else {
    els.mobileSheetLayer.hidden = false;
    sheet.hidden = false;
  }
  document.body.classList.add("mobile-surface-open");
  document.body.dataset.mobileActiveSurface = id;
  if (id === "account") {
    window.AlchemyAccountAccess?.setView(opener?.dataset.accountOpen || "overview");
    loadVeyraAccountPanel({ silent: true }).catch((error) => console.warn("Mobile account unavailable", error));
  }
  if (id === "v1-history") ensureHistoryDemand("v1").catch((error) => showNotice(friendlyError(error), "error"));
  if (id === "v2-history") ensureHistoryDemand("v2").catch((error) => updateV2Notice(friendlyError(error), "error"));
  if (id === "v2-cases") renderV2Templates(v2State.visibleTemplates);
  if (opener) document.body.dataset.mobileSurfaceOpener = opener.id || "";
  surface.scrollTop = 0;
  surface.scrollLeft = 0;
  const focusTarget = surface.querySelector("button, input, textarea, select, a[href]");
  focusTarget?.focus({ preventScroll: true });
  if (id === "v3-compose") {
    syncMobileV3PromptFromProject(mobileV3State.currentProject);
    window.requestAnimationFrame(updateMobileV3FullPromptButton);
  }
  window.history.pushState(
    { ...(window.history.state || {}), mobileSurface: id, mobileToken: ++mobileHistoryToken },
    "",
    window.location.href
  );
}

function closeMobileSurface(options = {}) {
  const closeOptions = options && typeof options === "object" && "type" in options && "target" in options ? {} : options;
  const silent = Boolean(closeOptions?.silent);
  const fromHistory = Boolean(closeOptions?.fromHistory);
  const preserveV3Workspace = Boolean(closeOptions?.preserveV3Workspace);
  const activeId = document.body.dataset.mobileActiveSurface;
  if (activeId?.startsWith("v3-") && !preserveV3Workspace) {
    setMobileV3WorkspaceMode("standard");
  }
  document.querySelectorAll(".mobile-view, .mobile-sheet").forEach((surface) => {
    surface.hidden = true;
  });
  if (els.mobileViewLayer) els.mobileViewLayer.hidden = true;
  if (els.mobileSheetLayer) els.mobileSheetLayer.hidden = true;
  if (activeId === "v2-cases") v2StructuredLibrary?.suspend?.();
  document.body.classList.remove("mobile-surface-open");
  const openerId = document.body.dataset.mobileSurfaceOpener;
  document.body.dataset.mobileActiveSurface = "";
  document.body.dataset.mobileSurfaceOpener = "";
  if (!silent && activeId?.startsWith("v3-")) resumeMobileV3HomePreviews();
  const historyModule = activePanelName() === "v2" ? "v2" : "v1";
  window.requestAnimationFrame(() => {
    if (!document.body.dataset.mobileActiveSurface && historyDemandVisible(historyModule)) {
      renderHeroHistory(historyModule === "v2" ? v2State.history : state.historyItems, { source: historyModule });
    }
  });
  updateMobileSummaries();
  if (!silent && openerId) document.getElementById(openerId)?.focus({ preventScroll: true });
  if (!silent && !fromHistory && activeId && window.history.state?.mobileSurface === activeId) {
    window.history.back();
  }
}

function scheduleMobileSummaryUpdate() {
  window.clearTimeout(mobileSummaryTimer);
  mobileSummaryTimer = window.setTimeout(updateMobileSummaries, 50);
}

function setSummaryText(id, text) {
  const node = document.getElementById(id);
  if (node) node.textContent = text;
}

function v2MobileHistorySummaryText() {
  const renderableItems = v2State.history.filter(isRenderableV2HistoryImage);
  if (!v2State.history.length || !renderableItems.length) return "暂无历史";

  const totalCount = Math.max(v2State.historyTotal || 0, v2State.history.length, renderableItems.length);
  const loadedLabel = totalCount > renderableItems.length ? `${renderableItems.length}/${totalCount} 张历史` : `${renderableItems.length} 张历史`;
  const favoriteCount = renderableItems.filter((item) => item.favorite).length;
  const suffix = favoriteCount > 0 ? `${favoriteCount} 星标` : v2State.historyFavoritesOnly ? "只看星标" : "点进查看星标";
  return `${loadedLabel} · ${suffix}`;
}

function updateMobileSummaries() {
  setSummaryText(
    "mobileV1ParamsSummary",
    `${els.countInput?.value || defaultImageCount} 张 · ${sizeLabel(state.selectedSize)} · ${(state.selectedFormat || "png").toUpperCase()} · ${qualityMap[state.selectedQuality] || "高"}`
  );
  const v1Roles = state.selectedAssetRoles.map(assetRoleLabel).slice(0, 3).join("/");
  setSummaryText(
    "mobileV1MaterialSummary",
    state.assetIds.length ? `${state.assetIds.length} 张 · ${v1Roles || "高级素材"}` : "未上传素材"
  );
  const v1FavoriteCount = state.historyItems.filter((item) => item.favorite).length;
  setSummaryText(
    "mobileV1HistorySummary",
    state.historyItems.length ? `${state.historyItems.length} 张历史 · ${v1FavoriteCount} 星标` : "暂无历史"
  );
  setSummaryText("mobileV1RevisionSummary", state.selectedOutputId ? "已选择参考图，可继续修改" : "可从星标图选择");
  setSummaryText("mobileV1SettingsSummary", `${providerLabel(state.selectedProvider)} · ${thinkingProviderLabel(state.selectedLlmProvider)}`);
  setSummaryText("mobileV1EventsSummary", els.eventCount?.textContent ? `${els.eventCount.textContent} 条事件` : "暂无事件");

  const template = findV2TemplateInCache(v2State.selectedTemplateId);
  setSummaryText("mobileV2TemplateSummary", v2State.selectedTemplateId
    ? `${template?.title || "已选模板"} · 框架锁定` : "未选择模板");
  const v2Roles = v2SelectedAssetRoles().map(assetRoleLabel).slice(0, 3).join("/");
  setSummaryText(
    "mobileV2AssetSummary",
    v2State.favoriteReferenceItem
      ? `星标参考 · ${shortOutputId(v2State.favoriteReferenceItem.output_id)}`
      : v2State.uploadedAssets.length
        ? `${v2State.uploadedAssets.length} 张 · ${v2Roles || "素材约束"}`
        : "未选择"
  );
  setSummaryText(
    "mobileV2ParamsSummary",
    `${els.v2CountInput?.value || "1"} 张 · ${sizeLabel(v2State.selectedRatio)}`
  );
  const runStatus = v2State.currentRun?.status || v2State.progressStageKey;
  setSummaryText("mobileV2RunSummary", v2State.currentRun ? v2RunStatusLabel(runStatus) : "生成后可查看");
  setSummaryText("mobileV2HistorySummary", v2MobileHistorySummaryText());
  const v2Provider = v2EffectiveImageProvider(v2State.modelSettings || {});
  setSummaryText("mobileV2SettingsSummary", `${v2ImageChannelLabel(v2Provider)} · GPT-6.3 Astra`);
  updateMobileLabSummaries();
  updateMobileAccountSummary();
  updateV2HomeContextSummary(template);
}

function updateMobileLabSummaries() {
  const total = Math.max(1, Number(labState.targetCount || 4));
  const aspect = labAspectLabel(labState.aspectRatio);
  const interval = Math.max(0, Number(labState.generationIntervalSeconds || 0));
  const selectedCount = labState.selectedStyleIds.length;
  const totalStyles = labState.styles.length || 620;
  setSummaryText("mobileLabRunSummary", `${total} 张 · ${aspect} · 间隔 ${interval} 秒`);
  setSummaryText(
    "mobileLabExploreSummary",
    `${labModeLabel(labState.mode)} · ${labFamilyLabel(labState.styleFamily)}`
  );
  setSummaryText(
    "mobileLabReferenceSummary",
    labState.referenceAssets.length
      ? `${labState.referenceAssets.length} 张 · ${labReferenceRoleLabels[labState.referenceRole] || "参考图"}`
      : "未添加参考图"
  );
  setSummaryText(
    "mobileLabStyleSummary",
    selectedCount ? `已选 ${selectedCount} 个风格` : `${labState.search ? "搜索中" : "自动抽样"} · ${totalStyles} 个风格`
  );
}

function labAspectLabel(value) {
  const labels = { square: "方图", portrait: "竖版", landscape: "横版" };
  return labels[value || "square"] || "方图";
}

function labModeLabel(value) {
  const labels = {
    minimal: "快速探索",
    product: "产品图",
    character: "人物角色",
    poster: "海报封面",
    scene: "叙事场景",
    "material-series": "材质系列",
  };
  return labels[value || "minimal"] || "快速探索";
}

function labFamilyLabel(value) {
  const labels = {
    "": "全部风格",
    film: "电影/影像",
    fashion: "时装/人物",
    product: "产品/材质",
    photography: "摄影/缺陷",
    illustration: "插画/动画",
    graphic: "平面/海报",
    craft: "工艺/地域",
    digital: "数字/UI",
    space: "建筑/空间",
    material: "表面材质",
  };
  return labels[value || ""] || "全部风格";
}

function updateMobileAccountSummary() {
  const user = veyraAccountUser();
  if (!user) {
    setSummaryText("mobileAccountSummary", "登录后查看");
    return;
  }
  const balance = formatVeyraMoney(user.balance);
  const historyCount = veyraState.history.length || 0;
  setSummaryText("mobileAccountSummary", `${balance} 资金 · ${historyCount} 张记录`);
}

function updateV2HomeContextSummary(template = null) {
  const summary = document.getElementById("mobileV2ContextSummary");
  const thumb = document.getElementById("mobileV2AssetThumb");
  if (summary) summary.innerHTML = v2RenderContextChips(template);
  if (!thumb) return;
  const asset = v2State.uploadedAssets[0];
  thumb.classList.toggle("empty", !asset);
  thumb.style.backgroundImage = asset?.preview_url || asset?.url ? `url("${escapeCssUrl(asset.preview_url || asset.url)}")` : "";
  thumb.textContent = asset ? "" : "+";
  thumb.title = asset ? "查看或更换素材" : "上传素材";
}

function escapeCssUrl(value = "") {
  return String(value).replaceAll("\\", "\\\\").replaceAll('"', '\\"');
}

function sizeLabel(value) {
  const labels = {
    "": "自动画幅",
    "1024x1536": "竖版",
    "1024x1024": "方图",
    "1536x1024": "横版",
  };
  return labels[value || ""] || value;
}

function v2RunStatusLabel(value) {
  const labels = {
    queued: "排队中",
    planning: "规划中",
    retrieving_cases: "匹配案例",
    composing_prompt: "组合提示词",
    safety_checking: "安全检查",
    generating: "生成中",
    reviewing: "复检中",
    completed: "已完成",
    failed: "失败",
    cancelled: "已取消",
    blocked_by_policy: "已阻断",
    waiting_for_user: "待确认",
  };
  return labels[value] || value || "待命";
}

function createH5AdvancedPanel({ mode, stack, after, eyebrow, title, summary, targets }) {
  if (!stack || !targets.length || document.querySelector(`.h5-advanced-panel[data-h5-mode="${mode}"]`)) return;
  const panel = document.createElement("section");
  panel.className = "panel flow-section h5-advanced-panel h5-advanced-collapsed";
  panel.dataset.h5Mode = mode;
  panel.innerHTML = `
    <div class="panel-head section-title h5-advanced-head">
      <div>
        <p class="eyebrow">${escapeHtml(eyebrow)}</p>
        <h3>${escapeHtml(title)}</h3>
        <p class="h5-advanced-summary">${escapeHtml(summary)}</p>
      </div>
      <button class="button compact ghost h5-advanced-toggle" type="button" aria-expanded="false">展开</button>
    </div>
    <div class="h5-advanced-body" hidden></div>
  `;
  const body = panel.querySelector(".h5-advanced-body");
  targets.forEach((target) => {
    target.classList.add("h5-advanced-item");
    body.appendChild(target);
  });
  const toggle = panel.querySelector(".h5-advanced-toggle");
  toggle.addEventListener("click", () => {
    setH5AdvancedExpanded(panel, panel.classList.contains("h5-advanced-collapsed"));
  });
  if (after?.parentElement === stack) {
    after.insertAdjacentElement("afterend", panel);
  } else {
    stack.appendChild(panel);
  }
}

function setH5AdvancedExpanded(panel, expanded) {
  if (!panel) return;
  panel.classList.toggle("h5-advanced-collapsed", !expanded);
  const body = panel.querySelector(".h5-advanced-body");
  const toggle = panel.querySelector(".h5-advanced-toggle");
  if (body) body.hidden = !expanded;
  if (toggle) {
    toggle.textContent = expanded ? "收起" : "展开";
    toggle.setAttribute("aria-expanded", String(expanded));
  }
}

function expandH5AdvancedPanel(mode) {
  const panel = document.querySelector(`.h5-advanced-panel[data-h5-mode="${mode}"]`);
  setH5AdvancedExpanded(panel, true);
  return panel;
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
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  if (version === "v2") updateH5QuickGuide("v2");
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
  updateSimpleNotice(version, version === "v2" ? "已清空极简输入；专业设置未变。" : "已清空极简输入。", "info");
}

function renderSimpleFileList(version) {
  const refs = simpleModeEls(version);
  const files = simpleModeState[version]?.files || [];
  if (refs.summary) {
    refs.summary.textContent = files.length ? `${files.length} 张图片待使用` : version === "v2" ? "可选，V2 自动判断用途" : "可选，支持多张图片";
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
      ? "思考模型会从案例库提炼视觉结构。"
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
  scheduleMobileSummaryUpdate();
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
    : "";
  restorePreview(els.v2AssetPreview, els.v2AssetPreviewLabel, snapshot.assetPreview);
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
  updateV2FavoriteReferenceLabel();
  scheduleMobileSummaryUpdate();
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
      els.v2SelectedTemplateLabel.textContent = "";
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
  scheduleMobileSummaryUpdate();
}

function setFormat(format) {
  const button = document.querySelector(`[data-format="${format}"]`);
  if (!button) return;
  setActive(button, "[data-format]");
  state.selectedFormat = format;
  scheduleMobileSummaryUpdate();
}

function setQuality(quality) {
  const button = document.querySelector(`[data-quality="${quality}"]`);
  if (!button) return;
  setActive(button, "[data-quality]");
  state.selectedQuality = quality;
  els.qualityValue.textContent = qualityMap[quality] || quality;
  scheduleMobileSummaryUpdate();
}

function setIntensity(value) {
  const button = document.querySelector(`[data-intensity="${value}"]`);
  if (!button) return;
  setActive(button, "[data-intensity]");
  state.selectedIntensity = value;
  els.intensityValue.textContent = intensityMap[value].label;
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  const active = activePanelName();
  try {
    if (active === "v2") {
      resetV2SessionState();
      switchTab("v2");
      els.v2PromptInput?.focus();
      updateV2Notice("已创建新的 V2.0 创作上下文。", "success");
      showGlobalToast("新的 V2.0 会话已准备好。");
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
    scheduleMobileSummaryUpdate();
  } catch (error) {
    showNotice(`新会话创建失败：${friendlyError(error)}`, "error");
    showGlobalToast("新会话创建失败。", "error");
  } finally {
    els.newSessionBtn.disabled = false;
    els.newSessionBtn.textContent = originalText;
  }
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
    showNotice("");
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
  const from = fallback?.from || requestedProvider;
  const to = fallback?.to || actualProvider;
  const actual = providerLabel(to || actualProvider || "image");
  const model = actualModel ? ` · ${actualModel}` : "";
  if (from && to && from !== to) {
    return `${providerLabel(from)} → ${actual} 兜底${model}`;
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

async function initV2({ force = false } = {}) {
  if (v2State.loading) return;
  if (!force && v2State.loaded) {
    renderV2ProviderInheritance();
    renderV2AssetPanel();
    return;
  }
  v2State.loading = true;
  toggleV2Loading(true);
  // Keep navigation stable under a finger. Only the case grid is waiting for cases.
  const sequence = v2State.templatePageSequence;
  v2State.templateBootstrap = "loading";
  if (force) invalidateHistoryDemand("v2");
  ensureHistoryDemand("v2").catch((error) => updateV2Notice(`2.0 历史加载失败：${v2HistoryLoadErrorMessage(error)}`, "error"));
  try {
    const catalog = Promise.all([
      loadV2TemplateBootstrap("/templates/index", null),
      loadV2TemplateBootstrap(v2TemplatePageEndpoint(), null),
    ]).then(([index, page]) => {
      if (sequence !== v2State.templatePageSequence) return;
      v2State.templateBootstrap = page ? "" : "failed";
      if (index) applyV2TemplateIndex(index);
      if (page) applyV2TemplatePage(page, { reset: true });
      renderV2CaseFacets();
      renderV2Templates(v2State.visibleTemplates);
      if (page) scheduleV2TemplatePrefetch();
    });
    const [
      health,
      providersResponse,
      imageProviderCapabilities,
      orchestratorStatus,
      modelSettings,
    ] = await Promise.all([
      loadV2OptionalResource("/health", { agents_sdk_available: false }),
      loadV2OptionalResource("/resource-providers", { providers: [] }),
      loadV2OptionalResource("/provider-capabilities", { providers: [] }),
      loadV2OptionalResource("/orchestrator/status", null),
      loadV2OptionalResource("/runtime/model-settings", null),
      catalog,
    ]);
    v2State.health = health;
    v2State.providers = providersResponse?.providers || [];
    v2State.imageProviderCapabilities = imageProviderCapabilities?.providers || [];
    v2State.orchestratorStatus = orchestratorStatus;
    v2State.modelSettings = modelSettings;
    v2State.loaded = true;
    renderV2Health(health);
    renderV2Providers(v2State.providers);
    renderV2ModelSettings();
    renderV2ProviderInheritance();
    renderV2Brain(null, orchestratorStatus);
    renderV2AssetPanel();
  } catch (error) {
    v2State.loaded = false;
    if (els.v2HealthState) els.v2HealthState.textContent = "离线";
    updateV2Notice(`2.0 初始化失败：${friendlyError(error)}`, "error");
    throw error;
  } finally {
    v2State.loading = false;
    toggleV2Loading(false);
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
    v2State.templateBootstrap = "";
    applyV2TemplatePage(page, { reset });
    pageLoaded = true;
    scheduleV2TemplatePrefetch();
    if (!silent) {
      updateV2Notice(`已加载 ${v2State.templates.length} / ${v2State.templateTotal || v2State.templates.length} 个案例。`, "success");
    }
    return true;
  } catch (error) {
    if (signal.aborted || error.name === "AbortError") return false;
    if (sequence === v2State.templatePageSequence) {
      if (v2State.templateBootstrap) v2State.templateBootstrap = "failed";
      updateV2Notice(`案例加载失败：${friendlyError(error)}`, "error");
    }
    return false;
  } finally {
    if (sequence === v2State.templatePageSequence) {
      v2State.templatePageController = null;
      v2State.templateLoadingMore = false;
      if (pageLoaded || !reset || v2State.templateBootstrap === "failed") {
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
    if (historyDemandVisible("v2")) updateV2Notice(`2.0 历史加载失败：${v2HistoryLoadErrorMessage(error)}`, "error");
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
    if (historyDemandVisible("v2")) updateV2Notice(`更多 2.0 历史加载失败：${v2HistoryLoadErrorMessage(error)}`, "error");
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
    if (v2State.templateBootstrap === "loading") {
      empty.setAttribute("role", "status");
      empty.textContent = "正在加载";
    } else if (v2State.templateBootstrap === "failed") {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "button secondary";
      retry.textContent = "重试";
      retry.addEventListener("click", () => {
        retry.disabled = true;
        loadV2TemplatePage({ reset: true, refreshIndex: true });
      });
      empty.appendChild(retry);
    } else {
      empty.textContent = v2State.caseSearchQuery
        ? `没有匹配“${v2State.caseSearchQuery}”的案例。`
        : "暂无案例数据。";
    }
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
    card.dataset.v2TemplateId = template.case_id || "";
    card.addEventListener("click", (event) => {
      if (!event.target.closest("button")) selectTemplate();
    });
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
  scheduleMobileSummaryUpdate();
  try {
    const detail = await v2Request(`/prompt-cases/${encodeURIComponent(caseId)}`);
    if (v2State.selectedTemplateId !== caseId) return;
    v2State.selectedTemplateDetail = detail;
    els.v2SelectedTemplateLabel.textContent = `模板：${detail.title || caseId}`;
    hydrateV2TemplateVariables(detail);
    updateV2Notice(`已选择模板：${detail.title || caseId}，可以继续修改定制项。`, "success");
    scheduleMobileSummaryUpdate();
  } catch (error) {
    if (v2State.selectedTemplateId !== caseId) return;
    updateV2Notice(`模板详情加载失败：${friendlyError(error)}`, "warning");
  }
}

function clearV2Template(options = {}) {
  v2State.selectedTemplateId = null;
  v2State.selectedTemplateDetail = null;
  v2State.templateAutoFields = { subject: "", style: "", useCase: "" };
  els.v2SelectedTemplateLabel.textContent = "";
  if (!options.keepFavoriteReference) {
    clearV2FavoriteReference({ keepNotice: true });
  }
  renderV2Templates(v2State.visibleTemplates);
  renderV2AssetPanel();
  if (!options.keepNotice) updateV2Notice("已清空模板选择。", "info");
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  if (run?.status === "failed") return run.next_actions?.[0] || "任务失败，已停止生成。";
  if (run?.status === "blocked_by_policy") return "安全策略要求停止本次生成。";
  if (run?.status === "waiting_for_user") return "需要用户确认后继续。";
  if (run?.status === "completed") return outputs.length ? `流程完成，共得到 ${outputs.length} 张输出。` : "流程结束。";
  const bridgeWaitMessage = v2BridgeWaitMessage(run);
  if (bridgeWaitMessage) return bridgeWaitMessage;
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
  if (v2BridgeWaitMessage(run)) return "warning";
  if (run?.orchestrator_decision?.fallback_reason) return "warning";
  return "info";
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
    updateV2Notice("信息不全：请先填写提示词，或选择案例模板/星标参考图/上传素材后再生成。", "warning");
    showGlobalToast("请先补全生图信息。", "error");
    els.v2PromptInput?.focus();
    return;
  }
  const imageProvider = v2RequestedImageProvider(v2State.modelSettings || {});
  if (!receiptOnly && imageProvider === "mock_image") {
    updateV2Notice("当前选择的是 Mock 测试通道，会快速生成占位图；需要真实生图请切换到 OpenAI 或 Gemini。", "warning");
  }
  if (shouldShowV2ProfessionalProgress(options)) {
    expandH5AdvancedPanel("v2");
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
  scheduleMobileSummaryUpdate();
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

function hydrateV2AspectButtons() {
  document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
    const value = button.dataset.v2Ratio || "";
    const hints = {
      "": "不锁定尺寸，可能随模板、生图引擎或探索模式变化。",
      "1024x1536": "锁定竖版输出：1024x1536。探索模式只改变创意路径，不改变画幅。",
      "1024x1024": "锁定方图输出：1024x1024。探索模式只改变创意路径，不改变画幅。",
      "1536x1024": "锁定横版输出：1536x1024。探索模式只改变创意路径，不改变画幅。",
    };
    button.textContent = sizeLabel(value).replace("画幅", "");
    button.title = hints[value] || value;
    button.setAttribute("aria-label", `${sizeLabel(value)}：${hints[value] || "手动画幅锁定。"}`);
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
  scheduleMobileSummaryUpdate();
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
  const empty = outputs.length === 0 && !job?.error;
  els.v2Outputs.textContent = empty ? "本次暂未返回图片。" : "";
  els.v2Outputs.classList.toggle("empty-v2-list", empty);
  outputs.forEach((output, index) => {
    const card = document.createElement("article");
    card.className = "v2-output-card";
    const preview = document.createElement(output.metadata?.mock ? "div" : "button");
    preview.className = output.metadata?.mock ? "v2-mock-preview" : "v2-live-preview";
    if (output.metadata?.mock) {
      preview.textContent = `V2 ${index + 1}`;
    } else {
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
    }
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
  scheduleMobileSummaryUpdate();
}

function renderV2History(items) {
  if (!historyDemandVisible("v2") || els.v2HistoryGrid?.closest("[hidden]")) return;
  if (!els.v2HistoryGrid) return;
  clearHistoryMedia(els.v2HistoryGrid);
  if (historyDemandState("v2").mode !== (historyFavoritesDemanded("v2") ? "favorites" : "all")) items = [];
  const renderableItems = items.filter(isRenderableV2HistoryImage);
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

    card.append(preview, favoriteButton, meta);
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

function isRenderableV2HistoryImage(item) {
  if (!item) return false;
  if (item.metadata?.mock || item.provider_id === "mock_image") return false;
  if (String(item.url || "").includes("/mock-outputs/")) return false;
  return Boolean(item.thumbnail_url || item.url);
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
    if (v2State.favoriteReferenceItem?.output_id === item.output_id) {
      clearV2FavoriteReference({ keepNotice: true });
    }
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

function v2HistoryImageUrl(item, { thumbnail = true } = {}) {
  return v2HistoryImageCandidates(item, { thumbnail })[0] || "";
}

function v2OutputImageUrl(output, { thumbnail = true } = {}) {
  return v2OutputImageCandidates(output, { thumbnail })[0] || "";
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
  for (const base of [v2ApiBase, v2MediaDisplayBase, mobileV3ApiBase]) {
    try {
      allowedOrigins.add(new URL(base, window.location.href).origin);
    } catch {
      // Ignore an optional external base that is not a valid URL.
    }
  }
  return allowedOrigins.has(parsed.origin);
}

const protectedMediaQueue = [];
const protectedMediaInflight = new Map();
const authenticatedImageLoadControllers = new WeakMap();
let protectedMediaActive = 0;
let v2ActiveNeighborReads = 0;
let protectedMediaPreviewActive = false;
const protectedMediaConcurrency = 2;
const deferredAuthenticatedImages = new Map();
let deferredAuthenticatedImageObserver = null;

function protectedMediaAbortError() {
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
  if (slot !== "lead") scheduleProtectedMediaFetches();
}

function scheduleProtectedMediaFetches() {
  while (protectedMediaActive < protectedMediaConcurrency && protectedMediaQueue.length) {
    // Use the next free slot. Never interrupt a reader or exceed the shared cap.
    const leadIndex = protectedMediaQueue.findIndex((entry) => entry.leadWaiters > 0);
    // Keep the last slot available during the handoff from old cards to a
    // new result. The other slot continues to serve normal media in order.
    const reserved = v2SearchSlotReserved && protectedMediaActive === protectedMediaConcurrency - 1;
    // Keep one lane free for the next lead while a reusable neighbor finishes.
    const visibleIndex = leadIndex >= 0 ? leadIndex : protectedMediaQueue.findIndex(
      (entry) => !entry.preview && !(v2ActiveNeighborReads && entry.gridRead) &&
        (!reserved || (v2SearchSlotReserved === "tile" && entry.tileWaiters > 0)),
    );
    if (reserved && visibleIndex < 0) return;
    if (visibleIndex < 0 && protectedMediaPreviewActive) return;
    const next = visibleIndex >= 0 ? visibleIndex : protectedMediaQueue.findIndex(entry => entry.preview);
    if (next < 0) return;
    const [entry] = protectedMediaQueue.splice(next, 1);
    if (!entry || entry.waiters <= 0) {
      if (entry) {
        if (protectedMediaInflight.get(entry.key) === entry) protectedMediaInflight.delete(entry.key);
        entry.reject(protectedMediaAbortError());
      }
      continue;
    }
    entry.started = true;
    protectedMediaActive += 1;
    if (entry.gridRead) v2ActiveNeighborReads += 1;
    if (entry.preview) protectedMediaPreviewActive = true;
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
      if (!response.ok) throw Object.assign(new Error(`Media request failed (${response.status})`), { status: response.status });
      const blob = await response.blob();
      if (!blob.size || !String(blob.type || "").toLowerCase().startsWith("image/")) throw new Error("Media response did not contain an image.");
      return blob;
    })().then(entry.resolve, entry.reject).finally(() => {
      clearTimeout(mediaDeadline);
      protectedMediaActive = Math.max(0, protectedMediaActive - 1);
      if (entry.gridRead) v2ActiveNeighborReads -= 1;
      if (entry.preview) protectedMediaPreviewActive = false;
      if (protectedMediaInflight.get(entry.key) === entry) protectedMediaInflight.delete(entry.key);
      scheduleProtectedMediaFetches();
    });
  }
}

function fetchProtectedMediaBlob(url, signal, { preview = false, searchLead = false, searchTile = false, recovering = false, gridRead, timeoutMs = 30000 } = {}) {
  if (signal?.aborted) return Promise.reject(protectedMediaAbortError());
  const token = getVeyraToken();
  const epoch = globalThis.isV2CardGrid?.(url) ? (state.historyAuthEpoch || 0) : undefined;
  const key = JSON.stringify(epoch === undefined ? [url, token] : [url, token, epoch]);
  let entry = protectedMediaInflight.get(key);
  if (!entry) {
    let resolveEntry;
    let rejectEntry;
    const promise = new Promise((resolve, reject) => { resolveEntry = resolve; rejectEntry = reject; });
    promise.catch(() => {});
    entry = { key, url, token, epoch, controller: new AbortController(), promise, resolve: resolveEntry, reject: rejectEntry,
      waiters: 0, leadWaiters: 0, tileWaiters: 0, started: false, preview, gridRead, timeoutMs };
    protectedMediaInflight.set(key, entry);
    protectedMediaQueue.push(entry);
  }
  if (gridRead) gridRead.started = () => entry.started;
  if (!preview && !entry.started) entry.preview = false;
  if (recovering && !entry.started) entry.recovering = true;
  if (!entry.started) entry.timeoutMs = Math.max(entry.timeoutMs, timeoutMs);
  if (searchLead && !preview) entry.leadWaiters += 1;
  if (searchTile && !preview) entry.tileWaiters += 1;
  entry.waiters += 1;
  scheduleProtectedMediaFetches();
  return new Promise((resolve, reject) => {
    let settled = false;
    const release = () => {
      if (settled) return false;
      settled = true;
      entry.waiters = Math.max(0, entry.waiters - 1);
      if (searchLead && !preview) entry.leadWaiters -= 1;
      if (searchTile && !preview) entry.tileWaiters -= 1;
      signal?.removeEventListener("abort", onAbort);
      if (!entry.waiters) {
        if (!entry.started) {
          const index = protectedMediaQueue.indexOf(entry);
          if (index >= 0) protectedMediaQueue.splice(index, 1);
          if (protectedMediaInflight.get(key) === entry) protectedMediaInflight.delete(key);
          entry.reject(protectedMediaAbortError());
        } else {
          entry.controller.abort();
          if (protectedMediaInflight.get(key) === entry) protectedMediaInflight.delete(key);
        }
      }
      return true;
    };
    const onAbort = () => { if (release()) reject(protectedMediaAbortError()); };
    signal?.addEventListener("abort", onAbort, { once: true });
    entry.promise.then((blob) => { if (release()) resolve(blob); }, (error) => { if (release()) reject(error); });
    if (signal?.aborted) onAbort();
  });
}

function cancelDeferredAuthenticatedImage(image) {
  const pending = deferredAuthenticatedImages.get(image);
  if (!pending) return;
  deferredAuthenticatedImages.delete(image);
  deferredAuthenticatedImageObserver?.unobserve(image);
  pending.signal?.removeEventListener("abort", pending.onAbort);
}

function deferAuthenticatedImageUntilVisible(image, start, signal) {
  if (signal?.aborted) return;
  if (typeof IntersectionObserver !== "function") { start(); return; }
  if (!deferredAuthenticatedImageObserver) {
    deferredAuthenticatedImageObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const pending = deferredAuthenticatedImages.get(entry.target);
        if (!pending) continue;
        if (!entry.target.isConnected) { cancelDeferredAuthenticatedImage(entry.target); continue; }
        if (!entry.isIntersecting && entry.intersectionRatio <= 0) continue;
        cancelDeferredAuthenticatedImage(entry.target);
        pending.start();
      }
    }, { rootMargin: "240px 0px" });
  }
  const onAbort = () => cancelDeferredAuthenticatedImage(image);
  deferredAuthenticatedImages.set(image, { start, signal, onAbort });
  signal?.addEventListener("abort", onAbort, { once: true });
  deferredAuthenticatedImageObserver.observe(image);
}

async function resolveAuthenticatedMediaSource(url, { signal = null, preview = false, searchLead = false, searchTile = false, recovering = false, gridRead, timeoutMs = 30000 } = {}) {
  const source = String(url || "").trim();
  if (!mediaUrlNeedsAuthenticatedFetch(source)) return { url: source, objectUrl: false };
  const value = globalThis.v2ThumbnailTransportUrl?.(source) ?? source;
  const blob = await fetchProtectedMediaBlob(value, signal, { preview, searchLead, searchTile, recovering, gridRead, timeoutMs });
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

function bindImageWithFallback(image, candidates, { emptyAlt = "图片暂不可用", preview = false, shouldContinue = () => true } = {}) {
  if (!image || !shouldContinue()) return;
  authenticatedImageLoadControllers.get(image)?.abort();
  authenticatedImageLoadControllers.delete(image);
  cancelDeferredAuthenticatedImage(image);
  const urls = uniqueNonEmpty(candidates || []);
  const loadToken = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  image.dataset.mediaLoadToken = loadToken;
  releaseImageObjectUrl(image);
  image.dataset.fallbackIndex = "0";
  if (!urls.length) {
    image.removeAttribute("src");
    image.alt = image.alt || emptyAlt;
    image.classList.add("image-load-missing");
    return;
  }
  const imageController = new AbortController();
  const signal = imageController.signal;
  authenticatedImageLoadControllers.set(image, imageController);
  const deferAuthenticated = image.loading === "lazy";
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
    authenticatedImageLoadControllers.get(image)?.abort();
    authenticatedImageLoadControllers.delete(image);
    releaseImageObjectUrl(image);
    image.classList.add("image-load-failed");
  };
  const loadCandidate = async (index) => {
    if (image.dataset.mediaLoadToken !== loadToken || !shouldContinue()) return;
    const candidate = urls[index];
    if (!candidate) {
      fail();
      return;
    }
    image.dataset.fallbackIndex = String(index);
    try {
      const resolved = await resolveAuthenticatedMediaSource(candidate, { signal, preview });
      if (image.dataset.mediaLoadToken !== loadToken || !shouldContinue()) {
        if (resolved.objectUrl) URL.revokeObjectURL(resolved.url);
        return;
      }
      releaseImageObjectUrl(image);
      if (resolved.objectUrl) image.dataset.authenticatedObjectUrl = resolved.url;
      image.src = resolved.url;
    } catch {
      if (signal?.aborted) return;
      await loadCandidate(index + 1);
    }
  };
  image.onerror = () => { void loadCandidate(Number(image.dataset.fallbackIndex || 0) + 1); };
  // Preserve synchronous first paint for public/static media. Protected API
  // media still resolves through an authenticated Blob before entering the
  // DOM, so this branch cannot expose a raw protected URL.
  if (!mediaUrlNeedsAuthenticatedFetch(urls[0])) {
    image.src = urls[0];
    return;
  }
  if (deferAuthenticated) {
    deferAuthenticatedImageUntilVisible(image, () => { void loadCandidate(0); }, signal);
    return;
  }
  void loadCandidate(0);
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

function bindProgressiveLightboxImage(image, { displayUrl = "", thumbnailUrl = "", loadedThumbnailUrl = "", emptyAlt = "图片暂不可用", recoverPreview = false, recoverV3Preview = false, originalUrl = "" } = {}) {
  if (!image) return;
  lightboxPreviewController?.abort();
  const display = String(displayUrl || "").trim();
  const thumbnail = String(thumbnailUrl || "").trim();
  const token = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  image.dataset.lightboxLoadToken = token;
  const hasSeparateThumbnail = Boolean(thumbnail && thumbnail !== display);
  const initialUrl = hasSeparateThumbnail ? thumbnail : display;
  const recover = recoverPreview || recoverV3Preview;
  // The gallery owns its loaded thumbnail URL. Keep the normal URL as a fallback.
  const initialCandidates = recover && !hasSeparateThumbnail ? [] : [loadedThumbnailUrl, initialUrl];
  bindImageWithFallback(image, initialCandidates, { emptyAlt, preview: !hasSeparateThumbnail });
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
  els.v2Outputs.textContent = "生成后的图片会显示在这里。";
  els.v2Outputs.classList.add("empty-v2-list");
  scheduleMobileSummaryUpdate();
}

function resetV2SessionState() {
  v2State.selectedTemplateId = null;
  v2State.selectedTemplateDetail = null;
  v2State.templateAutoFields = { subject: "", style: "", useCase: "" };
  v2State.selectedRatio = "";
  v2State.uploadedAssets = [];
  v2State.currentRun = null;
  v2State.favoriteReferenceItem = null;
  v2State.favoriteReferenceAsset = null;
  resetV2Progress();
  if (els.v2PromptInput) els.v2PromptInput.value = "";
  if (els.v2CountInput) {
    els.v2CountInput.value = "1";
    els.v2CountValue.textContent = "1";
  }
  document.querySelectorAll("[data-v2-ratio]").forEach((button) => {
    button.classList.toggle("active", (button.dataset.v2Ratio || "") === "");
  });
  if (els.v2SubjectInput) els.v2SubjectInput.value = "";
  if (els.v2StyleInput) els.v2StyleInput.value = "";
  if (els.v2UseCaseInput) els.v2UseCaseInput.value = "";
  if (els.v2SelectedTemplateLabel) els.v2SelectedTemplateLabel.textContent = "";
  updateV2FavoriteReferenceLabel();
  clearV2Asset({ keepNotice: true });
  clearV2RunResult();
  renderV2Templates(v2State.visibleTemplates);
  scheduleMobileSummaryUpdate();
}

function toggleV2Loading(isLoading) {
  isLoading = isLoading || v2State.loading || els.v2SearchThinking?.hidden === false;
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

function veyraLoginUrl(target = "alchemy-mobile") {
  const policy = veyraState.authPolicy || {};
  const base = String(policy.login_base_url || defaultVeyraLoginBaseUrl).replace(/\/+$/, "");
  const callback = `/_veyra/return?target=${encodeURIComponent(target)}`;
  const login = new URL("/login", base);
  login.searchParams.set("redirect", callback);
  return login.toString();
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

async function hasValidVeyraSession() {
  if (getVeyraToken()) return true;
  try {
    const account = await v2Request("/veyra/me", { skipVeyraAuth: true });
    setVeyraAccount(account);
    try {
      localStorage.setItem(veyraAccountStorageKey, JSON.stringify(account));
    } catch {
      // Ignore storage failures; display state will refresh from the backend.
    }
    updateMobileAccountSummary();
    return true;
  } catch {
    setVeyraToken("");
    return false;
  }
}

async function enforceVeyraUiAuth({ target = "alchemy-mobile" } = {}) {
  const policy = await loadVeyraAuthPolicy();
  if (!policy.enabled || !policy.require_ui_auth) return false;
  if (await hasValidVeyraSession()) return false;
  persistPendingModuleRouteForLogin();
  window.location.replace(veyraLoginUrl(target));
  return true;
}

function redirectToVeyraLogin(target = "alchemy-mobile") {
  persistPendingModuleRouteForLogin();
  window.location.replace(veyraLoginUrl(target));
}

function persistPendingModuleRouteForLogin() {
  const requestedRoute = initialModuleRoute() || activePanelName();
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
    redirectToVeyraLogin("alchemy-mobile");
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
  const init = {
    method,
    headers: Object.keys(headers).length ? headers : undefined,
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "include",
    signal: options.signal,
  };
  const catalog = globalThis.isV2CatalogQuery?.(url, method);
  const epoch = catalog && state.historyAuthEpoch;
  const response = await (catalog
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
      throw buildError(v2ErrorMessageFromPayload(payload, detail));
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
  if (nextToken !== previousToken || !nextToken) clearHistoryDemandCaches();
  if (nextToken !== previousToken) clearMobileV3Caches();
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
      updateMobileAccountSummary();
    }
  } catch {
    // Ignore unavailable storage; the backend remains the source of truth.
  }
  if (nextToken !== previousToken) globalThis.AlchemyReceipts?.bind("", getVeyraToken);
}

function setVeyraAccount(account) {
  const previousOwnerId = mobileV3CacheOwnerId();
  veyraState.account = account;
  const nextOwnerId = mobileV3CacheOwnerId(account);
  globalThis.AlchemyReceipts?.bind(nextOwnerId, getVeyraToken);
  if (previousOwnerId && previousOwnerId !== nextOwnerId) clearHistoryDemandCaches();
  if (previousOwnerId && nextOwnerId && previousOwnerId !== nextOwnerId) clearMobileV3Caches();
}

function hydrateCachedVeyraAccount() {
  if (!getVeyraToken()) {
    updateMobileAccountSummary();
    return;
  }
  try {
    const cached = localStorage.getItem(veyraAccountStorageKey);
    if (cached) veyraState.account = JSON.parse(cached);
  } catch {
    veyraState.account = null;
  }
  updateMobileAccountSummary();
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
    updateMobileAccountSummary();
    return account;
  } catch (error) {
    if (token !== getVeyraToken() || epoch !== (state.historyAuthEpoch || 0)) return null;
    if (String(error?.message || error).includes("401")) setVeyraToken("");
    updateMobileAccountSummary();
    return null;
  }
}

function veyraAccountUser(account = veyraState.account) {
  return account?.user || account || null;
}

function isVeyraAdmin(account = veyraState.account) {
  const user = veyraAccountUser(account);
  return String(user?.role || "").toLowerCase() === "admin";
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
  updateMobileAccountSummary();
}

function renderVeyraAccountSummary() {
  const user = veyraAccountUser();
  if (!user) {
    if (!hasVeyraClientSession()) {
      renderVeyraSignedOut();
      return;
    }
    if (els.veyraAccountState) els.veyraAccountState.textContent = "暂时不可用";
    if (els.veyraAccountEmail) els.veyraAccountEmail.textContent = "账户信息暂时无法读取";
    if (els.veyraAccountBalance) els.veyraAccountBalance.textContent = "-";
    if (els.veyraAccountStatus) els.veyraAccountStatus.textContent = "请稍后刷新";
    if (els.veyraAccountUserId) els.veyraAccountUserId.textContent = "已保留当前登录状态";
    return;
  }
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
  updateMobileAccountSummary();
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
      () => {
        closeMobileSurface({ silent: true, fromHistory: true });
        switchTab("v2");
      }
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
      formatDate(item.created_at || item.updated_at)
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
    renderAccountEmpty(els.veyraTemplateHistoryList, "还没有 V2.0 模板使用记录。", "去 V2.0 生图", () => {
      closeMobileSurface({ silent: true, fromHistory: true });
      switchTab("v2");
    });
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
      bindImageWithFallback(image, [previewUrl], { emptyAlt: image.alt, shouldContinue: accountMediaDemand(els.veyraTemplateHistoryList) });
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
    scheduleMobileSummaryUpdate();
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
  const roles = v2SelectedAssetRoles();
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
  if (els.v2AssetState) {
    els.v2AssetState.textContent = hasFailed ? "有素材未上传" : v2State.favoriteReferenceItem ? "续作图" : hasAsset ? "已就绪" : "可选";
  }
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
    els.v2AssetLockHint.textContent = v2State.favoriteReferenceItem
      ? "星标参考已启用，会替代模板。"
      : v2State.selectedTemplateId
        ? "已选案例优先锁定画面；上传素材只填入主体、Logo、人脸等可替换位置。"
        : "未选案例时，中枢会自由结合素材与案例库。";
  }
  scheduleMobileSummaryUpdate();
}

function clearV2Asset(options = {}) {
  v2State.uploadedAssets = [];
  v2State.pendingAssetUploads = new Set();
  v2State.failedAssetUploads = new Map();
  v2State.editSourceAssetId = null;
  if (els.v2AssetInput) els.v2AssetInput.value = "";
  if (els.v2AssetName) els.v2AssetName.textContent = "PNG / JPEG / WebP";
  resetV2AssetPreview();
  renderV2AssetPanel();
  if (!options.keepNotice) updateV2Notice("已清空 V2 上传素材。", "info");
  scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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
    scheduleMobileSummaryUpdate();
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

function renderAssetPanel() {
  const hasAssets = state.assets.length > 0;
  if (els.assetState) els.assetState.textContent = hasAssets ? "高级" : "空";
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
  scheduleMobileSummaryUpdate();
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
    bindImageWithFallback(image, [item.thumbnail_url, item.preview_url], { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v1", els.historyGallery, false) });
    preview.appendChild(image);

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

    const diagnostics = document.createElement("details");
    diagnostics.className = "output-diagnostics";
    const diagnosticsSummary = document.createElement("summary");
    diagnosticsSummary.textContent = "图片 ID";
    const id = document.createElement("span");
    id.className = "output-id";
    id.textContent = item.id;
    diagnostics.append(diagnosticsSummary, id);
    const favoriteButton = createFavoriteButton({
      favorite: item.favorite,
      label: item.favorite ? "取消星标" : "星标收藏",
      onToggle: (next) => toggleV1Favorite(item, next),
    });

    preview.addEventListener("click", () => selectHistoryItem(item, card));
    meta.append(prompt, details, diagnostics);
    card.append(preview, favoriteButton, meta);
    els.historyGallery.appendChild(card);
  });
  renderHistoryWindowNavigation("v1", els.historyGallery, sortedItems.length, renderLimit);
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
  return (v2State.history || []).filter((item) => item.favorite && isRenderableV2HistoryImage(item)).sort(compareHistoryItems);
}

function openV2FavoriteReferencePicker() {
  if (!els.v2FavoriteReferenceModal) return;
  els.v2FavoriteReferenceModal.hidden = false;
  renderV2FavoriteReferencePicker();
  document.body.classList.add("modal-open");
  els.closeV2FavoriteReferenceBtn?.focus();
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
    action.textContent = v2State.favoriteReferenceItem?.output_id === item.output_id ? "已选为参考" : "用作参考";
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
  renderV2AssetPanel();
  closeV2FavoriteReferencePicker();
  closeMobileSurface({ silent: true });
  openMobileSurface("v2-assets", els.v2FavoriteReferenceLabel || null);
  updateV2Notice("已选择星标图作为可选参考；本次会用它替代模板。", "success");
  scheduleMobileSummaryUpdate();
}

function clearV2FavoriteReference(options = {}) {
  v2State.favoriteReferenceItem = null;
  v2State.favoriteReferenceAsset = null;
  updateV2FavoriteReferenceLabel();
  renderV2AssetPanel();
  scheduleMobileSummaryUpdate();
  if (!options.keepNotice) updateV2Notice("已清除星标参考；本次会继续使用当前模板或文字需求。", "info");
}

function updateV2FavoriteReferenceLabel() {
  const item = v2State.favoriteReferenceItem;
  const selected = Boolean(item);
  els.v2FavoriteReferenceCard?.classList.toggle("is-empty", !selected);
  els.v2FavoriteReferenceCard?.classList.toggle("has-selection", selected);
  if (els.v2FavoriteReferenceLabel) {
    els.v2FavoriteReferenceLabel.textContent = item ? `已选 ${shortOutputId(item.output_id)}` : "未选择";
    els.v2FavoriteReferenceLabel.title = item ? (v2HistoryCardPrompt(item) || item.output_id || "已选择") : "";
  }
  if (els.v2FavoriteReferenceState) {
    els.v2FavoriteReferenceState.textContent = item ? "替代模板" : "可选";
  }
  if (els.v2FavoriteReferenceHint) {
    els.v2FavoriteReferenceHint.textContent = item
      ? "本次会以这张星标图作参考；想继续用模板请先清除。"
      : "不选也能生成；选择后会以星标图作为本次参考，并替代当前模板。";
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
  state.historyItems = state.historyItems.map((entry) => (entry.id === item.id ? { ...entry, favorite } : entry));
  if (!favorite && state.selectedRevisionSource?.sourceType === "favorite" && state.selectedRevisionSource.outputId === item.id) {
    clearRevisionSelection({ keepNotice: true });
  }
  renderHistory(state.historyItems);
  if (els.favoritePickerModal && !els.favoritePickerModal.hidden) renderFavoritePicker();
  if (activePanelName() === "image") renderHeroHistory(state.historyItems, { source: "v1" });
  state.historyHeroItems = (state.historyHeroItems || []).map((entry) => entry.id === item.id ? { ...entry, favorite } : entry);
  invalidateHistoryDemand("v1", { refreshHero: false });
  await ensureHistoryDemand("v1");
  showGlobalToast(favorite ? "已加入星标。" : "已取消星标。");
}

function editableFavoriteHistoryItems() {
  return state.historyItems.filter((item) => item.favorite).sort(compareHistoryItems);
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
    bindImageWithFallback(image, [item.thumbnail_url, item.preview_url], { emptyAlt: image.alt, shouldContinue: historyMediaDemand("v1", els.favoritePickerGrid, true) });
    preview.appendChild(image);
    const meta = document.createElement("div");
    meta.className = "favorite-picker-meta";
    const title = document.createElement("strong");
    globalThis.AlchemyLocale?.preserve(title, true);
    title.textContent = item.original_prompt || item.prompt || item.id;
    const detail = document.createElement("span");
    detail.textContent = favoriteRevisionDetail(item);
    const action = document.createElement("em");
    action.className = "favorite-picker-action";
    action.textContent = "用这张";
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
    sourceType: "favorite",
  });
  closeFavoritePicker();
  closeMobileSurface({ silent: true });
  openMobileSurface("v1-revision", els.revisionSelectedCard || null);
  showNotice("已选中星标图片，将以原图作为参考继续修改。", "success");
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

function setRevisionSelection({ outputId, job, imageUrl, title, meta, prompt, sourceType }) {
  state.currentJob = job || null;
  state.selectedOutputId = outputId || null;
  state.selectedRevisionSource = {
    outputId,
    imageUrl,
    title,
    meta,
    prompt,
    sourceType,
  };
  if (els.selectedOutputLabel) els.selectedOutputLabel.textContent = outputId ? "已选" : "未选";
  renderRevisionSelection();
  updateRevisionState();
  scheduleMobileSummaryUpdate();
}

function clearRevisionSelection(options = {}) {
  state.currentJob = null;
  state.selectedOutputId = null;
  state.selectedRevisionSource = null;
  if (els.selectedOutputLabel) els.selectedOutputLabel.textContent = options.label || "未选";
  renderRevisionSelection();
  updateRevisionState();
  scheduleMobileSummaryUpdate();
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
      bindImageWithFallback(image, [selected.imageUrl], { emptyAlt: image.alt });
      preview.appendChild(image);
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
    .filter((item) => (source === "v2" ? isRenderableV2HistoryImage(item) : item.url || item.thumbnail_url))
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
  scheduleMobileSummaryUpdate();
}

function openActiveHeroHistorySlide() {
  if (!state.heroHistoryItems.length || !els.heroHistoryCarousel) return;
  const slides = Array.from(els.heroHistoryCarousel.querySelectorAll(".case-slide"));
  const activeIndex = Math.max(0, slides.findIndex((slide) => slide.classList.contains("active")));
  const item = state.heroHistoryItems[activeIndex];
  if (!item) return;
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
  const value = item.created_at || item.updated_at;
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
  const actions = [];
  if (item.source === "repository") {
    actions.push({
      label: "用于继续修改",
      tone: "secondary",
      run: () => {
        closeImageLightbox();
        openMobileSurface("v1-revision", card);
      },
    });
  }
  if (historyItemCanDelete(item)) {
    actions.push({
      label: "删除",
      tone: "danger",
      run: () => deleteHistoryItem(item, card),
    });
  }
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
    showNotice("这张历史图来自本地历史清单，可查看和下载；当前会话缺少任务上下文，不能直接继续修改。", "warning");
    return;
  }
  setRevisionSelection({
    outputId: item.id,
    job: { id: item.job_id, trace_id: item.trace_id || "" },
    imageUrl: item.thumbnail_url || item.url,
    title: "历史图片",
    meta: `${shortOutputId(item.id)} · ${historyMetaText(item)}`,
    prompt: promptTextFromHistoryItem(item),
  });
  showNotice("历史图片已选中，可以在“继续修改”里生成新版本。", "success");
}

function openImageLightbox({ id, title, historyTitle, url, downloadUrl, thumbnailUrl, loadedThumbnailUrl, previewUrl, v2Preview = false, v2Review, format, meta, promptText, catalogPreview = false, actions = [] }) {
  const promptTitle = Boolean(title && !catalogPreview && promptText?.includes(title));
  // The full history caption is private to the viewer. Keep share titles short.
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
    loadedThumbnailUrl,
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
  els.lightboxPromptBtn.disabled = !fullPrompt;
  els.copyPromptBtn.disabled = !fullPrompt;
  setPromptCopyState("复制");
  els.lightboxPromptBtn.classList.toggle("available", Boolean(fullPrompt));
  closeLightboxPrompt();
  resetLightboxZoom();
  bindDownloadLink(els.lightboxDownload, originalDownloadUrl, `${id || "image"}.${format === "jpeg" ? "jpg" : format || "png"}`);
  renderLightboxActions([{ label: "分享", tone: "primary", run: shareCurrentLightboxImage }, ...actions]);
  els.imageLightbox.hidden = false;
  document.body.classList.add("modal-open");
  // Hidden elements have no scroll box. Reset only once the new preview is visible.
  els.lightboxTitle.scrollTop = 0;
  els.lightboxInfo.scrollTop = 0;
  els.closeImageLightboxBtn.focus();
}

function closeImageLightbox() {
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
  document.body.classList.remove("modal-open");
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
    desc: "长按保存，扫码打开。",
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
        <button class="button primary share-poster-copy-link" type="button">分享链接</button>
        <button class="button ghost share-poster-close" type="button">关闭</button>
      </div>
    </article>
  `;
  sheet.querySelector("strong").textContent = title || "Alchemy Media Agent";
  sheet.querySelector("p").textContent = desc || "长按保存，扫码打开。";
  sheet.querySelector(".share-poster-note").textContent = isWeChatBrowser() ? "微信内请用右上角分享" : "二维码进入分享页";
  const image = sheet.querySelector("img");
  image.src = posterUrl;
  sheet.querySelector(".share-poster-backdrop").addEventListener("click", () => sheet.remove());
  sheet.querySelector(".share-poster-close").addEventListener("click", () => sheet.remove());
  sheet.querySelector(".share-poster-copy-link").addEventListener("click", async () => {
    await shareOrCopyLink(shareUrl, "Alchemy Media Agent");
  });
  els.imageLightbox.appendChild(sheet);
  if (!isWeChatBrowser()) {
    showGlobalToast("长按保存分享图。");
  }
}

function shareThumbFromImageUrl(url = "") {
  if (!url) return "/mobile-static/showcase/city-poster.jpg";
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
  if (!url) return `${window.location.origin}/mobile-static/showcase/city-poster.jpg`;
  try {
    return new URL(url, window.location.origin).href;
  } catch {
    return `${window.location.origin}/mobile-static/showcase/city-poster.jpg`;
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

function showWeChatShareGuide() {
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
  event.stopPropagation();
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
  prepareNativeDownloadLink(link, url, filename);
  if (link.dataset.downloadBound !== "true") {
    link.addEventListener("click", handleDownloadLinkClick);
    link.dataset.downloadBound = "true";
  }
}

function prepareNativeDownloadLink(link, url, filename) {
  if (!link) return;
  const downloadUrl = normalizeOriginalDownloadUrl(url);
  const downloadFilename = filename || "image.png";
  link.href = downloadUrl || "#";
  link.download = downloadFilename;
  link.dataset.downloadUrl = downloadUrl || "";
  link.dataset.downloadFilename = downloadFilename;
  link.rel = "noopener";
}

function handleDownloadLinkClick(event) {
  event.stopPropagation();
  const link = event.currentTarget;
  const url = normalizeOriginalDownloadUrl(link?.dataset?.downloadUrl || link?.href);
  const filename = link?.dataset?.downloadFilename || link?.download || "image.png";
  if (!url || url === "#") {
    event.preventDefault();
    return;
  }
  event.preventDefault();
  downloadImageFile(url, filename, link);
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
  if (link) prepareNativeDownloadLink(link, url, filename);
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

function showDownloadStartHint(link) {
  const originalText = globalThis.AlchemyLocale?.sourceText(link) ?? link?.textContent;
  if (link) {
    link.dataset.downloading = "true";
    link.textContent = "已开始";
    window.setTimeout(() => {
      link.dataset.downloading = "false";
      link.textContent = originalText || "下载原图";
    }, 1200);
  }
  showGlobalToast("已交给浏览器下载原图，大图可能需要几秒。");
}

function bindLightboxPromptButton(button) {
  // Chromium can consume the compatibility click when a tap stops momentum
  // scrolling. Complete a stationary single touch here and cancel only its
  // synthetic click. Mouse, keyboard and assistive technology use native click.
  let start = null;
  const moved = (touch) => !touch || touch.identifier !== start.identifier ||
    Math.hypot(touch.clientX - start.clientX, touch.clientY - start.clientY) > 10;
  button.addEventListener("touchstart", (event) => {
    start = event.touches.length === 1 && !button.disabled ? event.touches[0] : null;
  }, { passive: true });
  button.addEventListener("touchmove", (event) => {
    if (start && (event.touches.length !== 1 || moved(event.touches[0]))) start = null;
  }, { passive: true });
  button.addEventListener("touchcancel", () => { start = null; });
  button.addEventListener("touchend", (event) => {
    const end = event.changedTouches[0];
    const tap = start && !event.touches.length && !moved(end);
    start = null;
    if (!tap || !event.cancelable || event.defaultPrevented || button.disabled) return;
    if (!button.contains(document.elementFromPoint(end.clientX, end.clientY))) return;
    event.preventDefault();
    button.click();
  }, { passive: false });
  button.addEventListener("click", toggleLightboxPrompt);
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
  scheduleMobileSummaryUpdate();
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
  scheduleMobileSummaryUpdate();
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
  return product === "v1" ? els.generateBtn?.disabled : Boolean(mobileV3State.followingGeneration?.projectId === receiptProjectId());
}

function receiptProjectId() {
  return mobileV3State.currentProject?.project_id || "";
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
    updateMobileV3Status(job.state === "planning_failed" ? mobileV3PlanningFailureMessage(job) : active);
    return;
  }
  mobileV3State.currentJob = job;
  renderMobileV3ProjectOutputs(mobileV3State.currentProject);
  void loadMobileV3ProjectOutputs(receiptProjectId());
  updateMobileV3Status(mobileV3JobHasTerminalOutcome(job) ? found : active);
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
  const response = await fetch(path, {
    method: options.method || "GET",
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
