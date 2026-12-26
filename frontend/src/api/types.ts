/** 后端接口返回的数据结构（与 backend/app 的 to_public 保持一致）。 */

export interface ApiResponse<T> {
  success: boolean
  code: number
  message: string
  data: T
  details?: unknown
  request_id?: string
}

export interface User {
  id: number
  username: string
  display_name: string
  real_name?: string
  avatar?: string
  phone?: string
  email: string | null
  default_city?: string
  family_name?: string
  note?: string
  is_active: boolean
  is_demo: boolean
  role: 'admin' | 'user'
  supply_role?: 'store' | 'supplier' | null
  enterprise_portal?: 'store' | 'supplier' | null
  store_id?: number | null
  supplier_id?: number | null
  created_at: string
}

export interface UserProfilePayload {
  display_name: string
  real_name: string
  avatar?: string
  phone?: string
  email?: string
  default_city?: string
  family_name?: string
  note?: string
}

export interface AuthResult {
  token: string
  user: User
  expires_at: string | null
}

export interface UploadedImage {
  id: number
  original_name: string
  ext: string
  mime: string
  size_bytes: number
  width: number
  height: number
  url: string
}

export interface RecordSummary {
  id: number
  food_name: string
  food_name_raw?: string
  owner_name?: string
  data_complete?: boolean
  brand: string | null
  status: string
  status_label: string
  data_source: string
  analysis_mode: string | null
  is_demo: boolean
  ocr_provider: string | null
  overall_check: string | null
  summary: string | null
  created_at: string
  updated_at: string
  analyzed_at: string | null
  image_url: string | null
  image?: { width: number; height: number; size_bytes: number; mime: string } | null
  ingredient_count: number
  issue_count: number
  has_report: boolean
}

export interface FieldFlag {
  level: string
  status: string
  text: string
  note?: string | null
}

export interface OcrResult {
  id: number
  provider: string
  provider_label: string
  engine_version: string
  is_demo: boolean
  status: string
  raw_text: string
  corrected_text: string
  fields: Record<string, string>
  field_confidence: Record<string, number>
  field_flags: Record<string, FieldFlag>
  low_confidence_fields: string[]
  missing_fields: string[]
  duration_ms: number
  field_labels: Record<string, string>
  meta?: {
    preprocess?: { mode?: string; size?: number[]; grayscale?: boolean; autocontrast?: boolean; unsharp?: boolean } | null
    passes?: Array<{ pass: string; lines: number }> | null
    line_count?: number | null
    warning?: string | null
  }
  created_at: string
  updated_at: string
  corrected_at: string | null
}

export interface KnowledgeRef {
  id: number
  title: string
  verification_status?: string
  source_name?: string
}

export type Confidence = 'high' | 'medium' | 'low'
export type Evidence = 'knowledge_base' | 'general_knowledge' | 'unverified'

export interface IngredientExplain {
  name: string
  category: string
  role: string
  purpose: string
  simple_desc?: string
  explanation: string
  confidence: Confidence | string
  evidence: Evidence | string
  is_ai_generated?: boolean
  source_refs: string[]
  caution: string | null
  knowledge_refs?: KnowledgeRef[]
}

export interface Citation {
  knowledge_id: number
  title: string
  source_name: string
  source_url: string | null
  claim: string
  verified: boolean
  verified_label?: string
}

export interface IngredientTag {
  name: string
  value: string
  status: 'high' | 'medium' | 'low' | 'good' | 'neutral' | string
  label: string
}

export interface PersonalizationWarning {
  level: 'danger' | 'warning' | 'info' | 'none' | string
  title: string
  message: string
  reasons: string[]
}

export interface IngredientAnalysis {
  mode: 'ai' | 'rule' | 'demo'
  mode_label: string
  model: string | null
  prompt_version: string
  summary: string
  tags?: IngredientTag[]
  personalization?: PersonalizationWarning | null
  water_only?: boolean
  ingredients: IngredientExplain[]
  nutrition_notes: string[]
  unknown_items: string[]
  unconfirmed: string[]
  citations: Citation[]
  diff: Record<string, number> | null
  disclaimer: string
  error: string | null
  duration_ms: number
  created_at: string
}

export interface NutritionItem {
  key: string
  name: string
  value: number | null
  unit: string
  nrv_percent: number | null
  nrv_estimated?: boolean
  status: string
  status_label?: string
  nrv_percent_estimated?: number | null
  unit_inferred?: boolean
  value_kj?: number | null
  note?: string
}

export interface NutritionWarning {
  level: string
  message: string
  detail?: string
}

export interface Nutrition {
  basis: string
  basis_note?: string
  source: string
  items: NutritionItem[]
  warnings: NutritionWarning[]
  updated_at: string
}

export type CheckLevel = 'pass' | 'info' | 'review' | 'suspected' | 'skip'

export interface CheckSource {
  name: string
  type?: string
  note?: string
}

export interface CheckItem {
  rule_id: string
  title: string
  level_label: string
  rule_version: string
  rule_updated_at: string
  rule_name?: string
  category: string
  level: CheckLevel
  result: string
  reason: string
  basis?: string
  suggestion?: string
  todo?: string | null
  field?: string
  source?: CheckSource | null
}

export interface CheckResult {
  ruleset_version: string
  overall: string
  overall_label: string
  items: CheckItem[]
  counts: Record<string, number>
  coverage: Record<string, unknown>
  updated_at: string
}

export interface ReportMeta {
  report_no: string
  version: string
  generated_at: string
  generated_count: number
}

export interface DetailMeta {
  disclaimer?: string
  ruleset_version?: string
  is_demo?: boolean
  generated_at?: string
  demo_notice?: string
  mode_notice?: string
  app_name?: string
  app_subtitle?: string
  app_version?: string
  public_site_url?: string | null
  [key: string]: unknown
}

export interface HealthDimension {
  key: string
  label: string
  score: number
  max: number
  status?: 'ok' | 'unknown' | string
}

export interface HealthFinding {
  key: string
  title: string
  level: 'good' | 'watch' | 'info' | 'unknown' | string
  level_label: string
  summary: string
  detail: string
  basis: string
  confidence: string
}

export interface HealthAdditive {
  name: string
  ingredient_name: string
  role: string
  knowledge_id: number | null
  knowledge_title: string | null
  source_name: string | null
  risk_note: string | null
  compliance: string
}

export interface HealthAssessment {
  model_version: string
  score: number | null
  grade: string
  grade_label: string
  headline: string
  dimensions: HealthDimension[]
  score_note?: string
  unknown_dimensions?: string[]
  findings: HealthFinding[]
  additives: { count: number; items: HealthAdditive[] }
  sugar: { value_g: number | null; daily_ratio: number | null; package_sugar_g: number | null }
  trans_fat: { value_g: number | null; energy_ratio: number | null }
  sodium: { value_mg: number | null; nrv_percent: number | null }
  data_quality: {
    core_present: number
    core_total: number
    has_sugar: boolean
    has_trans_fat: boolean
    ingredient_count: number
    net_content_g: number | null
  }
  disclaimer: string
  generated_at: string
}

export interface RecordDetail {
  record: RecordSummary
  ocr: OcrResult | null
  ingredient: IngredientAnalysis | null
  nutrition: Nutrition | null
  check: CheckResult | null
  health: HealthAssessment | null
  report: ReportMeta | null
  meta: DetailMeta
}

export interface RecordListResult {
  items: RecordSummary[]
  total: number
  page: number
  per_page: number
  pages: number
  stats?: Record<string, number>
}

export interface UploadResult {
  record: RecordSummary
  image: UploadedImage
}

export interface OcrRunResult {
  record: RecordSummary
  ocr: OcrResult
  fields: Record<string, string>
  field_order?: string[]
  demo_warning: string | null
  ocr_warning?: string | null
  provider: {
    key: string
    label: string
    version: string
    is_demo: boolean
    duration_ms: number
  }
}

export interface AnalyzeResult {
  record: RecordSummary
  result: {
    analysis_mode: string
    mode_label?: string
    errors?: string[]
    [key: string]: unknown
  }
  detail: RecordDetail
  [key: string]: unknown
}

/** `POST /api/analyze` 的 multipart 上传响应（file + mode）。 */
export interface AnalyzeUploadResult {
  mode: 'packaging' | 'dish'
  record: RecordSummary
  image: UploadedImage
  limits: { max_mb: number; allowed: string }
  ocr?: OcrResult
  fields?: Record<string, string>
  field_order?: string[]
  demo_warning?: string | null
  ocr_warning?: string | null
  provider?: OcrRunResult['provider']
  result?: AnalyzeResult['result']
  detail?: RecordDetail
  stream_url?: string
}

export interface ReportSource {
  id: number | null
  title: string
  source_name: string
  source_url: string | null
  source_type: string
  verification_status: string
  version: string
  used_for?: string
  [key: string]: unknown
}

export interface RuleSource {
  name: string
  type?: string
  note?: string
  rule_ids: string[]
}

export interface ReportPayload {
  report: ReportMeta
  record: RecordSummary
  ocr: OcrResult | null
  ingredient: IngredientAnalysis | null
  nutrition: Nutrition | null
  check: CheckResult | null
  health: HealthAssessment | null
  check_overall_label: string
  sources: ReportSource[]
  rule_sources: RuleSource[]
  ruleset: {
    version: string
    updated_at: string
    disclaimer: string
  }
  meta: DetailMeta
}

export interface DashboardTotals {
  records: number
  analyzed: number
  demo_records: number
  demo_analyzed: number
  real_records: number
  real_analyzed: number
  ingredients_explained: number
  ingredients_real: number
  knowledge_citations: number
  suspected: number
  needs_review: number
  none_found: number
}

export interface ChartPoint {
  key?: string
  name?: string
  value?: number
  date?: string
  label?: string
  count?: number
}

export interface DashboardData {
  totals: DashboardTotals
  status_distribution: ChartPoint[]
  check_distribution: ChartPoint[]
  level_counts: Record<string, number>
  trend: ChartPoint[]
  top_ingredients: ChartPoint[]
  recent_records: RecordSummary[]
  featured_knowledge: KnowledgeEntry[]
  knowledge_stats: Record<string, unknown>
  service_status: {
    ocr_provider: string
    ocr_label: string
    ai_mode: string
    ai_configured: boolean
    ai_model: string | null
  }
  onboarding: {
    is_first_visit: boolean
    steps: Array<{ title: string; description: string }>
  }
  generated_at: string
}

export interface HealthResult {
  status: string
  app: string
  version: string
  env: string
  uptime_seconds: number
  server_time: string
  checks: {
    database: { status: string; engine: string }
    storage: { status: string; file_count: number }
    ocr: { status: string; provider: string; is_demo_possible: boolean }
    ai: { status: string; mode: string }
  }
}

export interface Ruleset {
  version: string
  updated_at: string
  rule_count: number
  disclaimer: string
  rules?: Array<Record<string, unknown>>
}

export interface SettingsStatus {
  app: {
    name: string
    subtitle: string
    version: string
    env: string
    public_site_url: string | null
  }
  ocr: {
    configured_provider: string
    active_provider: string
    active_label: string
    providers: Array<{ key: string; name: string; available: boolean; is_demo: boolean }>
    vision_base_url: string | null
    vision_endpoint: string | null
    vision_model: string | null
    vision_key: string
  }
  ai: {
    mode: string
    configured: boolean
    provider: string
    base_url: string
    model: string
    api_key: string
    prompt_version: string
  }
  assistant?: {
    mode: string
    fallback_enabled: string
    general_answer_enabled: string
    llm_base_url: string
    llm_model: string
    llm_key: string
    dedicated_llm: boolean
  }
  storage: {
    database: string
    upload_dir: string
    upload_dir_exists: boolean
    file_count: number
    total_bytes: number
    max_upload_mb: number
    allowed_formats: string[]
    image_max_edge: number
    [key: string]: unknown
  }
  security: {
    password_hashing: string
    session_days: number
    cors_origins: string[]
    demo_mode: boolean
    api_key_in_logs: boolean
  }
  demo_account: {
    exists: boolean
    username: string | null
    password_hint: string | null
  }
  ruleset: {
    version: string
    updated_at: string
    rule_count: number
  }
  limits: { page_size: number; max_page_size: number }
  runtime: { python: string; flask: string }
}

export interface KnowledgeEntry {
  id: number
  slug: string
  title: string
  status: string
  aliases: string[]
  keywords: string[]
  category: string
  category_label: string
  summary: string
  content?: string
  usage_note?: string
  scope?: string
  source_name: string
  source_url: string | null
  source_type: string
  source_type_label: string
  verification_status: string
  verification_label: string
  version: string
  updated_at: string | null
  is_featured: boolean
  calories?: number
  carbs?: number
  protein?: number
  fat?: number
  calories_per_100g?: number
  carbs_per_100g?: number
  protein_per_100g?: number
  fat_per_100g?: number
  typical_portion_g?: number
}

export interface KnowledgeListResult {
  items: KnowledgeEntry[]
  total: number
  page: number
  per_page: number
  pages: number
  categories: Array<{ value: string; label: string; count: number }>
  verification_labels: Record<string, string>
  retrieval?: {
    mode: string
    label: string
    query: string
    total_hits: number
    strategy: string
    channels: Array<{ name: string; weight: number; note: string }>
  }
}

// ---------------- 常见菜品营养库（热量字典） ----------------
export interface DishInfo {
  slug: string
  dish_name: string
  aliases: string[]
  category: string
  calories_per_100g: number
  protein_per_100g: number
  fat_per_100g: number
  carbs_per_100g: number
  typical_portion_g: number
  health_tip: string
  source: string
}

export interface DishNutritionTotals {
  weight_g: number
  calories: number
  protein_g: number
  fat_g: number
  carbs_g: number
}

export interface DishAnalysisInfo extends DishInfo {
  estimated_weight_g: number
  totals: DishNutritionTotals
  matched: boolean
  recognition_name?: string
  confidence?: string
}

export interface DishListResult {
  items: DishInfo[]
  total: number
  page: number
  per_page: number
  pages: number
  query: string
  category: string
  categories: Array<{ value: string; label: string; count: number }>
  source: string
}

export interface DishDetailResult {
  dish: DishInfo
  related: DishInfo[]
}

// ---------------- 食安科普与辟谣助手（RAG） ----------------
export interface AssistantSource {
  id: string
  name: string
  publisher: string
  year: string | null
  url: string | null
  kind: string
  kind_label: string
  verified: boolean
}

export interface AssistantSection {
  key: 'conclusion' | 'explanation' | 'evidence' | 'caution' | string
  label: string
  text: string
}

export interface AssistantEntryBrief {
  id: number
  slug: string
  title: string
  category: string
  category_label: string
  summary: string
  verification_status: 'verified' | 'pending'
  verification_label: string
  sources: AssistantSource[]
}

export interface AssistantRelated {
  slug: string
  title: string
  category_label: string
}

export type RecipeVersionKey = 'novice' | 'chef'

export interface RecipeVersion {
  steps: string[]
  tips: string[]
}

export interface RecipeVersions {
  novice: RecipeVersion
  chef: RecipeVersion
}

export interface RecipeSummary {
  title: string
  time: string
  difficulty: string
  main_ingredients: string[]
  safety: string
}

export interface RecipeOption {
  title: string
  time: string
  difficulty: string
  main_ingredients: string[]
  safety: string
}

export interface AssistantAnswer {
  session_id: number
  message_id: number
  matched: boolean
  coverage: 'direct' | 'related' | 'general' | 'profile' | 'context' | 'none' | 'recipe' | 'recipe_options' | 'pantry_recipe' | 'inventory'
  mode: 'retrieval' | 'ai' | 'ai_rerank' | 'ai_general' | string
  mode_label: string
  mode_note: string | null
  answer: string
  sections: AssistantSection[]
  evidence: string
  sources: AssistantSource[]
  entry: AssistantEntryBrief | null
  related: AssistantRelated[]
  disclaimer: string
  ai_check: { kept_sentences: number; dropped_sentences: number; citations: number } | null
  ai_error: string | null
  context_used?: boolean
  recipe_title?: string
  recipe_source?: string
  recipe_subject?: string
  recipe_options?: RecipeOption[]
  recipe_summary?: RecipeSummary
  recipe_versions?: RecipeVersions
  recipe_data?: Record<string, unknown>
  pantry_plan_id?: number | null
  pantry_dishes?: PantryRecommendationDish[]
  pantry_shopping?: string[]
  pantry_trace?: string[]
  pantry_servings?: number
  action?: string | null
  action_label?: string
  inventory_items?: Array<{ id: number; name: string; quantity: number; unit: string; status_text?: string; expires_at?: string | null }>
  used_items?: string[]
  safety_notes?: string[]
}

export interface AssistantMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  mode: string
  matched_slug: string | null
  sources: AssistantSource[]
  payload: {
    sections?: AssistantSection[]
    evidence?: string
    coverage?: 'direct' | 'related' | 'general' | 'profile' | 'none' | 'recipe' | 'recipe_options' | 'pantry_recipe' | 'inventory' | 'context'
    ai_error?: string | null
    matched?: boolean
    entry?: AssistantEntryBrief | null
    related?: AssistantRelated[]
    mode_note?: string | null
    ai?: { kept_sentences: number; dropped_sentences: number } | null
    retrieval?: Array<{ slug: string; score: number }>
    context_used?: boolean
    context_recipe?: Record<string, unknown>
    local_fallback?: boolean
    retrieval_query?: string
    recipe_title?: string
    recipe_source?: string
    recipe_subject?: string
    recipe_options?: RecipeOption[]
    recipe_summary?: RecipeSummary
    recipe_versions?: RecipeVersions
    recipe_data?: Record<string, unknown>
    pantry_plan_id?: number | null
    pantry_dishes?: PantryRecommendationDish[]
    pantry_shopping?: string[]
    pantry_trace?: string[]
    pantry_servings?: number
    action?: string | null
    action_label?: string
    inventory_items?: Array<{ id: number; name: string; quantity: number; unit: string; status_text?: string; expires_at?: string | null }>
    used_items?: string[]
    safety_notes?: string[]
  }
  created_at: string
}

export interface AssistantSession {
  id: number
  title: string
  created_at: string
  updated_at: string
  message_count?: number
  messages?: AssistantMessage[]
}

export interface AssistantOverview {
  stats: {
    entries: number
    verified: number
    pending: number
    categories: Array<{ key: string; label: string }>
    verification_labels: Record<string, string>
    mode: 'retrieval' | 'ai'
    mode_label: string
  }
  featured: Array<{ slug: string; title: string; question: string; category_label: string }>
  disclaimer: string
}

// ---------------- 家庭食材管家与食谱 Agent ----------------
export interface ShoppingCheckoutResult {
  purchased: Array<{ name: string; quantity: number; unit: string; remaining?: number; expires_at?: string; merged: boolean }>
  count: number
  fresh_count?: number
  staple_count?: number
  message: string
  delivery: string
  estimated_arrival?: string
  staples?: string[]
}

export interface PantryItem {
  id: number
  name: string
  category: string
  category_label: string
  quantity: number
  unit: string
  purchased_at: string | null
  expires_at: string | null
  days_left: number | null
  status: 'expired' | 'expiring' | 'fresh' | 'no_expiry'
  status_text: string
  note: string
  owner_id?: number
  owner_name?: string
  is_shared?: boolean
  created_at: string
  rescue_available?: boolean
  rescue?: {
    item_id: number
    item_name: string
    recipe_name: string
    steps: string[]
    source: string
    note: string
  }
}

export interface PantryParseItem {
  name: string
  quantity: number
  unit: string
  category: string
  purchased_at: string
  expires_at: string
  shelf_life_days: number | null
  shelf_life_confidence: number
  shelf_life_confidence_label: string
  shelf_life_alternatives: number[]
  shelf_life_basis: string
  storage: string
  shelf_life_source: string
  shelf_life_note: string
  shelf_life_warning: string | null
  note: string
}

export interface PantryShelfEstimate {
  name: string
  days: number | null
  storage: string
  note: string
  source: string
  confidence_percent: number
  confidence_label: string
  alternatives: number[]
  basis: string
  warning: string | null
}

export interface PantryRecommendationDish {
  meal_index: number
  meal_type: string
  name: string
  ingredients: RecipeIngredient[]
  main_ingredients?: RecipeIngredient[]
  auxiliary_ingredients?: RecipeIngredient[]
  steps: string[]
  nutrition: Record<string, number>
  missing: RecipeIngredient[]
  tips: string
  versions?: RecipeVersions
}

export interface PantryParseResult {
  mode: 'ai' | 'rule' | string
  source: string
  items: PantryParseItem[]
  warnings: string[]
  count: number
  ocr?: {
    provider: string
    provider_label: string
    is_demo: boolean
    line_count: number
    raw_text: string
    warning: string | null
  }
}

export interface PantryReminder {
  expiring: PantryItem[]
  expired: PantryItem[]
  urgent: PantryItem[]
  urgent_count: number
  counts: { expiring: number; expired: number; total: number }
  window_days: number
  message: string
}

export interface FamilyMember {
  id: number
  username: string
  display_name: string
  initial: string
  avatar_url: string | null
  is_self: boolean
  is_owner: boolean
  role: '户主' | '成员' | string
}

export interface FamilyInfo {
  family: {
    id: number
    invite_code: string
    name: string
    owner_id: number | null
    created_at: string | null
  }
  members: FamilyMember[]
  member_count: number
  is_owner: boolean
}

export interface FamilyAlert {
  message: string
  item_name: string
  owner_name: string
  item_id: number
  created_at: string | null
  source: string
}

export interface PantryListResult {
  items: PantryItem[]
  total: number
  categories: Array<{ value: string; label: string }>
  reminder: PantryReminder
}

export interface HealthProfile {
  conditions: string[]
  condition_labels: string[]
  goals: string[]
  goal_labels: string[]
  allergies: string[]
  notes: string
  updated_at: string | null
  options?: {
    conditions: Array<{ value: string; label: string }>
    goals: Array<{ value: string; label: string }>
  }
}

export interface RecipeIngredient {
  name: string
  amount: string
  from_pantry: boolean
  expiring: boolean
  role?: 'main' | 'auxiliary' | string
}

export interface RecipeMeal {
  meal_type: string
  name: string
  ingredients: RecipeIngredient[]
  main_ingredients?: RecipeIngredient[]
  auxiliary_ingredients?: RecipeIngredient[]
  steps: string[]
  nutrition: Record<string, number>
  suitability: Record<string, string>
  tips: string
  version?: RecipeVersionKey
  versions?: RecipeVersions
  missing?: RecipeIngredient[]
}

export interface FavoriteRecipe {
  id: number
  recipe_name: string
  recipe_data: Record<string, unknown>
  created_at: string
  main_ingredients: Array<{ name: string; amount: string; from_pantry?: boolean }>
  missing: Array<{ name: string; amount: string }>
  energy_kcal: number
  nutrition?: Record<string, number>
}

export interface FavoriteListResult {
  items: FavoriteRecipe[]
  total: number
}

export interface RecipePlan {
  plan_id: number
  mode: 'ai' | 'rule' | string
  mode_label: string
  model: string | null
  summary: string
  meals: RecipeMeal[]
  shopping_list: string[]
  agent_trace: string[]
  warnings: string[]
  nutrition_totals: { energy_kcal: number; protein_g: number; sodium_mg: number; sugar_g: number }
  servings?: number
  budget?: number
  weather?: Record<string, unknown> | null
  profile: HealthProfile
  focus_item?: PantryItem | null
  rule_vetoes?: string[]
  focus_in_final?: boolean
  requested_meals?: number
  actual_meals?: number
  pantry_count: number
  ai_error: string | null
  disclaimer: string
  model_version: string
  generated_at: string
}

export interface RecipeHistoryItem {
  id: number
  mode: string
  model: string | null
  request: Record<string, unknown>
  result: RecipePlan
  created_at: string
}

// ---------- 企业版「智膳云供」供应链协同 ----------

export type SupplyRole = 'store' | 'supplier' | 'admin'
export type SupplyRequestStatus = 'pending' | 'accepted' | 'allocating' | 'shipped' | 'received'
export type SupplyUrgency = 'normal' | 'urgent'
export type SupplyStockStatus = 'sufficient' | 'low' | 'shortage'

export interface SupplyStore {
  id: number
  name: string
  code: string
  address: string
  manager: string
  phone: string
  display_note?: string
  business_hours?: string
  receiving_note?: string
  unbind_requested_at?: string | null
  unbind_reason?: string
  status: string
  supplier_id?: number | null
  supplier_name?: string
  supplier_bound_at?: string | null
  collaboration_status?: 'bound' | 'unbound'
  collaboration_status_label?: string
  open_requests: number
  urgent_requests: number
  received_today: number
  created_at: string | null
  updated_at: string | null
}

export interface SupplyStoreOption {
  id: number
  name: string
  code: string
  manager: string
  supplier_id?: number | null
  supplier_name?: string
  collaboration_status?: 'bound' | 'unbound'
  collaboration_status_label?: string
}

export interface SupplyScope {
  role: SupplyRole
  role_label: string
  store_id: number | null
  store_name: string
  supplier_id: number | null
  supplier_name: string
  network_name?: string
  bound_store_count: number
  bound_store_names: string[]
  global_store_count?: number
  is_bound: boolean
  can_create_request: boolean
  permission_note: string
}

export interface SupplyInvite {
  id: number
  code: string
  code_type: 'store' | 'supplier'
  code_type_label: string
  supplier_id: number | null
  supplier_name: string
  network_name: string
  label: string
  expires_at: string | null
  is_expired: boolean
  max_uses: number
  single_use: boolean
  used_count: number
  remaining_uses: number | null
  usage_label: string
  remaining_time_label: string
  status: 'active' | 'revoked'
  status_label: string
  is_valid: boolean
  last_used_at: string | null
  revoked_at: string | null
  created_at: string | null
  updated_at: string | null
  /** 真实绑定目标；未使用时为“待绑定门店/网络”。 */
  binding_target?: string
  binding_target_label?: string
  binding_target_type?: 'store' | 'supplier'
  binding_target_id?: number | null
  binding_target_code?: string
  binding_target_state?: 'bound' | 'unused' | 'archived'
  binding_targets?: Array<{
    type: 'store' | 'supplier'
    id: number | null
    name: string
    code: string
    label: string
  }>
}

export interface SupplyStoreApplication {
  id: number
  store_id: number
  store_name: string
  store_code: string
  store_address: string
  store_manager: string
  store_phone: string
  supplier_id: number
  supplier_name: string
  invite_id: number | null
  invite_code: string
  status: 'pending' | 'approved' | 'rejected' | 'cancelled'
  status_label: string
  message: string
  review_note: string
  applied_by_user_id: number | null
  reviewed_by_user_id: number | null
  created_at: string | null
  reviewed_at: string | null
  updated_at: string | null
}

export type SupplyBindingRequestStatus = 'pending' | 'approved' | 'rejected' | 'withdrawn'

export interface SupplyBindingRequest {
  id: number
  request_no: string
  requester_role: 'store' | 'supplier'
  requester_role_label: string
  requester_user_id: number | null
  requester_name: string
  requester_phone_masked: string
  store_id: number | null
  store_name: string
  store_code: string
  supplier_id: number | null
  supplier_name: string
  request_type: 'unbind' | 'adjust'
  request_type_label: string
  reason: string
  status: SupplyBindingRequestStatus
  status_label: string
  approval_mode: 'command' | 'supplier_owner'
  approval_mode_label: string
  review_note: string
  reviewed_by_user_id: number | null
  reviewer_name: string
  reviewer_role: 'admin' | 'supplier_owner' | 'store_self_service' | ''
  reviewer_role_label: string
  supplier_note: string
  supplier_noted_by_user_id: number | null
  supplier_noted_by_name: string
  supplier_noted_at: string | null
  before_binding: string
  after_binding: string
  created_at: string | null
  reviewed_at: string | null
  updated_at: string | null
}

export interface SupplyBindingRequestSummary {
  total: number
  pending: number
  approved: number
  rejected: number
  withdrawn: number
  pending_count: number
}

export interface SupplyBindingRequestList {
  items: SupplyBindingRequest[]
  summary: SupplyBindingRequestSummary
  approval_mode: 'command' | 'supplier_owner'
  approval_mode_label: string
  reviewer_label: string
  owner_configured: boolean
  is_owner: boolean
  can_review: boolean
  can_comment: boolean
  can_self_unbind: boolean
  can_withdraw: boolean
  status_options: Array<{ value: SupplyBindingRequestStatus; label: string }>
  type_options: Array<{ value: 'unbind' | 'adjust'; label: string }>
}

export interface SupplySupplierSearchItem {
  id: number
  name: string
  contact_name: string
  phone: string
  address: string
  service_hours?: string
  supply_note?: string
  unbind_requested_at?: string | null
  unbind_reason?: string
  status: string
  bound_store_count: number
}

export interface SupplySupplierCollaboration {
  id: number
  name: string
  network_name: string
  network_bound?: boolean
  owner_user_id?: number | null
  is_owner?: boolean
  pending_application_count?: number
  invite_code: string
  invite_expires_at: string | null
  invite_valid: boolean
  invite_status: 'valid' | 'expired'
  invite_status_label: string
  contact_name: string
  phone: string
  address: string
  service_hours?: string
  supply_note?: string
  unbind_requested_at?: string | null
  unbind_reason?: string
  approval_mode?: 'command' | 'supplier_owner' | ''
  status: string
  bound_store_count: number
  bound_stores: SupplyStore[]
  created_at: string | null
  updated_at: string | null
  role?: 'supplier'
  can_manage?: boolean
  permission_note?: string
}

export interface SupplyStoreCollaboration {
  role: 'store'
  bound: boolean
  can_join: boolean
  can_create_request: boolean
  invite_type?: 'store'
  invite_hint?: string
  store: SupplyStore | null
  supplier: {
    id: number
    name: string
    contact_name: string
    phone: string
    address: string
  } | null
  application?: SupplyStoreApplication | null
  pending_application?: SupplyStoreApplication | null
  permission_note: string
}

export interface SupplyCollaborationPayload {
  role: SupplyRole
  supplier: SupplySupplierCollaboration | null
  store: SupplyStoreCollaboration | null
  invites?: SupplyInvite[]
  networks?: SupplySupplierOption[]
  permission_note: string
}

export interface SupplySupplierOption {
  id: number
  name: string
  contact_name: string
  phone: string
  status: string
  bound_store_count: number
}

export interface SupplyJoinResult {
  already_bound: boolean
  invite?: SupplyInvite
  supplier_id?: number
  collaboration: SupplyCollaborationPayload
  message: string
}

export interface SupplyScopeParams {
  role: SupplyRole
  store_id?: number | 'all' | null
  supplier_id?: number | null
}

export interface SupplySession {
  role: SupplyRole
  role_label: string
  portal: SupplyRole
  account_name: string
  username: string
  user: User
  store: SupplyStore | null
  supplier: SupplySupplierCollaboration | null
  store_id: number | null
  store_name: string
  supplier_id: number | null
  supplier_name: string
  network_name: string
  bound_store_count: number
  is_bound: boolean
  binding_status?: 'bound' | 'network_unbound' | 'unbound'
  onboarding_required?: boolean
  binding_notice?: string
  contact?: {
    contact_name?: string
    phone?: string
    business_hours?: string
    receiving_note?: string
    display_note?: string
    service_hours?: string
    supply_note?: string
  }
  can_edit_contact?: boolean
  unbind_requested_at?: string | null
  latest_binding_request?: SupplyBindingRequest | null
  is_network_owner?: boolean
  binding_approval_mode?: 'command' | 'supplier_owner'
  binding_approval_mode_label?: string
  binding_reviewer_label?: string
  supplier_owner_configured?: boolean
  can_review_binding_requests?: boolean
  can_comment_binding_requests?: boolean
  can_self_unbind?: boolean
  binding_blockers?: {
    open_requests?: number
    open_order_count: number
    locked_batches: number
    locked_quantity: number
    blocked: boolean
    message: string
    status_counts?: Record<string, number>
    stores?: Array<{
      store_id: number
      store_name: string
      open_order_count: number
      locked_batches: number
    }>
  } | null
  can_demo_switch: boolean
  demo_mode: boolean
  permission_note: string
}

export interface SupplyLoginPayload {
  portal: SupplyRole | 'auto'
  username: string
  password: string
  invite_code?: string
}

export interface SupplyRegisterPayload {
  portal: 'store' | 'supplier'
  username: string
  password: string
  company_name: string
  contact_name: string
  phone: string
  address?: string
  display_name?: string
  invite_code?: string
}

export interface SupplyLoginResult extends AuthResult {
  session: SupplySession
  binding_message?: string
}

export interface SupplyUnboundAccount {
  id: number
  username: string
  display_name: string
  real_name?: string
  phone?: string
  phone_tail?: string
  source?: string
  created_at: string
}

export interface SupplyOnboardingPayload {
  mode: 'store' | 'supplier'
  invite_code: string
  store_name?: string
  contact_name?: string
  phone?: string
}

export interface SupplyKnowledgeRef {
  entry_id: number | null
  id: number | null
  slug: string
  title: string
  summary: string
  source_name: string
  source_url: string | null
  reason: string
  ingredient_name?: string
}

export interface SupplyInventory {
  id: number
  store_id: number
  store_name: string
  supplier_name: string
  ingredient_name: string
  category: string
  category_label: string
  quantity: number
  reserved_quantity: number
  available_quantity: number
  unit: string
  unit_price: number
  min_stock: number
  batch_no: string
  trace_origin: string
  trace_code: string
  expiry_at?: string | null
  days_to_expiry?: number | null
  freshness_status?: 'fresh' | 'near_expiry' | 'expired' | 'unknown'
  freshness_label?: string
  knowledge_refs?: SupplyKnowledgeRef[]
  stock_status: SupplyStockStatus
  stock_status_label: string
  stock_ratio: number
  created_at: string | null
  updated_at: string | null
}

export interface SupplyRequest {
  id: number
  request_no: string
  store_id: number
  store_name: string
  store_code: string
  inventory_id: number | null
  ingredient_name: string
  category: string
  category_label: string
  ingredient_source?: 'standard' | 'custom'
  ingredient_source_label?: string
  ingredient_review_status?: 'pending' | 'approved' | 'rejected'
  ingredient_review_status_label?: string
  ingredient_review_note?: string
  ingredient_reviewed_at?: string | null
  quantity: number
  unit: string
  purchase_unit?: string
  /** 后台统一保留的 kg 标准量，用于库存、备货、批次与统计。 */
  standard_unit?: string
  unit_factor?: number
  standard_quantity?: number
  allocated_standard_quantity?: number
  /** 总部强制解绑后，原网络仍需继续处理的未完成单。 */
  reassign_required?: boolean
  expected_at: string | null
  expected_ship_at: string | null
  urgency: SupplyUrgency
  urgency_label: string
  note: string
  status: SupplyRequestStatus
  status_label: string
  supplier_id?: number | null
  supplier_name: string
  supplier_quantity: number | null
  batch_no: string
  trace_origin: string
  trace_code: string
  batch_expiry_at?: string | null
  days_to_expiry?: number | null
  near_expiry?: boolean
  knowledge_refs?: SupplyKnowledgeRef[]
  substitute_name: string
  shortage_reason: string
  stock_status: SupplyStockStatus
  stock_status_label: string
  carrier: string
  tracking_no: string
  estimated_arrival_at: string | null
  shipping_note: string
  logistics_label: string
  created_at: string | null
  updated_at: string | null
  accepted_at: string | null
  packed_at: string | null
  shipped_at: string | null
  received_at: string | null
  receipt_temperature?: number | null
  receipt_temperature_status?: 'normal' | 'abnormal' | ''
  receipt_temperature_status_label?: string
  receipt_diff_quantity?: number
  receipt_note?: string
}

export interface SupplyReceiptAcceptancePayload {
  temperature?: number | null
  temperature_status?: 'normal' | 'abnormal' | ''
  difference_quantity?: number
  receipt_note?: string
}

export interface SupplyTrend {
  current: number
  previous: number
  value: number
  display: string
  direction: 'up' | 'down' | 'flat'
  label: string
}

export interface SupplyMetrics {
  stores: number
  requests: number
  today_requests: number
  yesterday_requests: number
  today_received: number
  yesterday_received: number
  pending: number
  accepted: number
  allocating: number
  shipped: number
  received: number
  open_requests: number
  urgent_open: number
  shortage_open: number
  pending_warnings: number
  today_shortage: number
  yesterday_shortage: number
  inventory_alerts: number
  fulfillment_rate: number
  yesterday_fulfillment_rate: number
  status_distribution: Array<{ key: SupplyRequestStatus; label: string; count: number }>
  trends: {
    requests: SupplyTrend
    shortage: SupplyTrend
    fulfillment: SupplyTrend
    received: SupplyTrend
  }
  inventory_value: number
  updated_at: string
}

export interface SupplyAiFactor {
  label: string
  value: string
  impact: string
}

export interface SupplyNearExpiryBatch {
  inventory_id: number
  store_name: string
  ingredient_name: string
  batch_no: string
  quantity: number
  unit: string
  expiry_at: string
  days_to_expiry: number
}

export interface SupplyAiSubstitute {
  name: string
  available: number
  unit: string
  reason: string
  same_category: boolean
}

export interface SupplyAiGroup {
  key: string
  ingredient_name: string
  category: string
  category_label: string
  unit: string
  total_open: number
  pending_quantity: number
  pending_count: number
  demand_quantity?: number
  demand_count?: number
  urgent: boolean
  stock: number
  gap: number
  suggested_allocate: number
  recommended_order: number
  history_daily: number
  target: number
  coverage_days: number
  near_expiry_quantity: number
  near_expiry_batches: SupplyNearExpiryBatch[]
  substitute: SupplyAiSubstitute | null
  factors: SupplyAiFactor[]
  explanation: string
  knowledge_refs: SupplyKnowledgeRef[]
}

export interface SupplyAiInsight {
  key: 'gap' | 'urgent' | 'near_expiry' | string
  title: string
  value: string
  text: string
  tone: 'danger' | 'amber' | 'teal' | string
  group_keys: string[]
}

export interface SupplyAiContext {
  date: string
  weekday: string
  weekend: boolean
  cold_weather: boolean
  weather: string
  weather_note: string
  festival: string
  coverage_days: number
  data_note: string
}

export interface SupplyAiInsights {
  generated_at: string
  context: SupplyAiContext
  groups: SupplyAiGroup[]
  insights: SupplyAiInsight[]
  knowledge_sources: SupplyKnowledgeRef[]
  store_count: number
}

export interface SupplyDashboard {
  stores: SupplyStore[]
  store_options: SupplyStoreOption[]
  supplier_options: SupplySupplierOption[]
  scope: SupplyScope
  collaboration: SupplyCollaborationPayload
  binding_request_summary?: SupplyBindingRequestSummary
  invites: SupplyInvite[]
  audit_summary: {
    total: number
    today: number
    operations_today: number
    logins_today: number
    binding_operations: number
    revoked_invites: number
  }
  inventory: SupplyInventory[]
  requests: SupplyRequest[]
  metrics: SupplyMetrics
  ai?: SupplyAiInsights
  meta: {
    categories: Record<string, string>
    statuses: Record<string, string>
    urgencies: Record<string, string>
    substitutes?: Record<string, string[]>
    near_expiry_days?: number
    knowledge_note?: string
    demo_mode?: boolean
    permission_note?: string
    role_isolation?: string
  }
}

export interface SupplyCreateRequestPayload {
  store_id: number
  ingredient_name: string
  category: string
  quantity: number
  unit: string
  /** 采购单位对应的 kg 系数；后端会用标准库配置重新校验并计算。 */
  unit_factor?: number
  standard_unit?: string
  standard_quantity?: number
  expected_at: string
  urgency: SupplyUrgency
  note: string
  /** 门店在标准库未命中时显式走自定义录入；后端会标记待总部审核。 */
  custom_ingredient?: boolean
}

export type SupplyUpdateRequestPayload = SupplyCreateRequestPayload

export interface SupplyAllocatePayload {
  supplier_quantity: number
  batch_no: string
  trace_origin: string
  trace_code: string
  substitute_name: string
  expected_ship_at?: string
  note?: string
  inventory_id?: number | null
}

export interface SupplyBatchFailure {
  id: number
  request_no?: string
  reason: string
}

export interface SupplyShipPayload {
  carrier: string
  tracking_no: string
  estimated_arrival_at: string
  batch_no?: string
  note?: string
}

export interface SupplyBatchAllocateResult {
  allocated: SupplyRequest[]
  failed: SupplyBatchFailure[]
  count: number
}

export interface SupplyBatchAcceptResult {
  accepted: SupplyRequest[]
  failed: SupplyBatchFailure[]
  count: number
}

export interface SupplyBatchShipResult {
  shipped: SupplyRequest[]
  failed: SupplyBatchFailure[]
  count: number
}

export interface SupplyInvitePayload {
  code_type: 'store' | 'supplier'
  supplier_id?: number | null
  label?: string
  expires_days?: number
  max_uses?: number
  single_use?: boolean
}

export interface SupplyInviteList {
  items: SupplyInvite[]
  summary: {
    total: number
    store: number
    supplier: number
    active: number
    revoked: number
  }
}

export interface SupplyAuditLog {
  id: number
  user_id: number | null
  username: string
  role: 'store' | 'supplier' | 'admin' | string
  role_label: string
  store_id: number | null
  store_name: string
  supplier_id: number | null
  supplier_name: string
  action: string
  action_label: string
  object_type: string
  object_id: number | null
  object_no: string
  result: 'success' | 'failed' | string
  detail: string
  ip: string
  user_agent?: string
  created_at: string | null
}

export interface SupplyAuditSummary {
  total: number
  today: number
  operations_today: number
  logins_today: number
  binding_operations: number
  revoked_invites: number
}

export interface SupplyAuditList {
  items: SupplyAuditLog[]
  total: number
  page: number
  per_page: number
  pages: number
  action_counts: Record<string, number>
  actions: Record<string, string>
  summary: SupplyAuditSummary
}

export interface SupplyAuditQuery {
  audit_role?: string
  scope_type?: '' | 'global' | 'store' | 'supplier'
  store_id?: number | 'all' | null
  action?: string
  result?: string
  date_from?: string
  date_to?: string
  keyword?: string
  page?: number
  per_page?: number
}

export interface SupplyDemoResetResult {
  created: number
  stores: number
  inventory: number
  requests: number
  dashboard: SupplyDashboard
}
