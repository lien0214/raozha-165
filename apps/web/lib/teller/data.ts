/* 饒炸165 行員端 Demo 資料（由 design/teller.html v0.1.0 原樣搬入）
   所有資料皆為模擬資料；案例為依 165 公開宣導手法改寫的示範新聞，非真實報導。
   之後接後端時，這些劇本會改由 api 的 session events 提供。 */

export type Speaker = "T" | "C" | "X" | "S";
export type GoalKey = "purpose" | "payee" | "verify" | "decision";
export type GoalStatus = "todo" | "doubt" | "ok";
export type DidKey = "askContact" | "askPayee" | "invite165" | "askGrandson";
export type ChoiceKey = "withdraw" | "hold" | "insist";

export interface Turn {
  sp: Speaker;
  html: string;
  fx?: string;
  did?: DidKey;
  g?: Partial<Record<GoalKey, [GoalStatus, string]>>;
  ask?: string[];
}

/* 要確認的事：狀態由 AI 依對話更新，可以來回 */
export const GOALS: [GoalKey, string][] = [
  ["purpose", "用途"],
  ["payee", "收款人"],
  ["verify", "官方查證"],
  ["decision", "客戶決定"],
];
export const GST: Record<GoalStatus, string> = { todo: "未確認", doubt: "有疑點", ok: "已確認" };
/* 指示：行員說到了，AI 從逐字稿打勾 */
export const DID: Record<DidKey, string> = {
  askContact: "問客戶檢察官怎麼聯絡",
  askPayee: "問收款帳戶是誰的名字",
  invite165: "邀客戶打 165 確認",
  askGrandson: "請客戶直接打給外孫確認",
};

export const LISTEN: Turn[] = [
  { sp: "T", html: "林伯伯您好，今天是要辦匯款對嗎？" },
  { sp: "C", html: "對，要匯八十萬。" },
  { sp: "T", html: "好的，請問這筆錢是要做什麼用的呢？" },
  { sp: "C", html: '要匯給我外孫，他要<mark class="good">買房子</mark>。', fx: "purpose" },
  { sp: "T", html: "外孫知道您今天來匯款嗎？" },
  {
    sp: "C",
    html: '<mark class="risk">不能跟他講</mark>，<mark class="risk">檢察官說案子還在查</mark>，講了會害到他。',
    fx: "authority",
  },
];

/* 開案後的對話：行員的話也是語音輸入，AI 從逐字稿判斷指示是否做到（did）、更新要確認的事（g） */
export function sopScript(dialRejected: boolean): Turn[] {
  return [
    { sp: "T", html: "林伯伯，您剛剛提到檢察官，他是怎麼跟您聯絡的呢？", did: "askContact" },
    {
      sp: "C",
      html: '是打電話來的，說是<mark class="risk">地檢署的陳檢察官</mark>，電話是 (02) 2■■■-5566……他們說我的帳戶被拿去洗錢，<mark class="risk">錢要先放到監管帳戶</mark>，查完就會還我。',
      fx: "safeacct",
      g: { purpose: ["ok", "實際是匯入「監管帳戶」，不是給外孫買房"], payee: ["doubt", "帳戶由「檢察官」指定，戶名不明"] },
      ask: ["對方有給您公文或案號嗎？", "對方有叫您不要掛電話嗎？"],
    },
    { sp: "T", html: '林伯伯，這個聽起來很像<mark class="ban">詐騙</mark>耶……', fx: "banned" },
    {
      sp: "C",
      html: '你看，他就說<mark class="risk">銀行的人會說我被騙，叫我不要理</mark>……',
      fx: "prewarned",
      ask: ["您覺得檢察官為什麼要先跟您說這個呢？"],
    },
    { sp: "T", html: "沒關係，我們慢慢來。這個帳戶是誰的名字，您知道嗎？", did: "askPayee" },
    {
      sp: "C",
      html: '我看一下紙條……戶名是<mark class="risk">王○明</mark>，檢察官說是法院委託的人。',
      fx: "payee1",
      g: { payee: ["ok", "戶名 王○明，非外孫本人，由對方指定"] },
      ask: ["法院的帳戶，戶名會是個人嗎？"],
    },
    { sp: "T", html: "林伯伯，真的檢察官不會要您匯款。我們一起打 165 問問看，好嗎？", did: "invite165" },
    { sp: "C", html: '真的喔……可是 <mark class="good">165 要怎麼打</mark>？我手機不太會用。', fx: "want165" },
    ...(dialRejected
      ? ([
          { sp: "T", html: "那我把 165 和地檢署的官方電話抄給您，您可以自己打去問。" },
          {
            sp: "C",
            html: '好……那我等一下<mark class="good">自己打打看</mark>。',
            fx: "willcall",
            g: { verify: ["doubt", "客戶說會自己打 165，尚未查證"] },
          },
        ] satisfies Turn[])
      : ([
          {
            sp: "X",
            html: '（擴音）檢察官<mark class="good">不會要民眾把錢匯到監管帳戶</mark>，這是常見的假檢警手法，請您不要匯款。',
            fx: "call165",
            g: { verify: ["ok", "165 專員：常見假檢警手法"] },
          },
        ] satisfies Turn[])),
    {
      sp: "C",
      html: '可是……他昨天又說，那個帳戶是<mark class="risk">我外孫朋友的</mark>，錢先放那邊，等房子買好再轉……',
      fx: "reopen",
      g: { payee: ["doubt", "說法改變：又說是外孫朋友的帳戶"] },
      ask: ["外孫認識王○明嗎？"],
    },
    { sp: "T", html: "林伯伯，我們直接打給外孫問一下，好嗎？", did: "askGrandson" },
    {
      sp: "C",
      html: '（打給外孫）……他說<mark class="good">不認識王○明</mark>，也沒有要買房子……',
      fx: "grandson",
      g: { payee: ["ok", "外孫不認識王○明，也沒有買房計畫"] },
    },
  ];
}

/* 對話最後：客戶的三種回應（由 Demo 控制列選擇） */
export const CHOICES: Record<ChoiceKey, { btn: string; html: string; ev: string }> = {
  withdraw: { btn: "決定不匯", html: '原來是這樣……那我今天<mark class="good">先不要匯了</mark>。', ev: "客戶表示今日不匯款" },
  hold: {
    btn: "想回家問家人",
    html: '我想說<mark class="good">先回家問我女兒</mark>，明天再來好了。',
    ev: "客戶表示要先回家與女兒討論",
  },
  insist: {
    btn: "還是要匯",
    html: '可是他說今天不匯，<mark class="risk">帳戶就會被凍結</mark>……我還是要匯。',
    ev: "客戶仍堅持今日匯款",
  },
};

/* 行員不開案後，對話繼續 */
export const MORE1: Turn[] = [
  { sp: "T", html: "好的，那我先幫您辦。這個收款帳戶是外孫本人的嗎？" },
  {
    sp: "C",
    html: '不是耶，是<mark class="risk">檢察官給的帳戶</mark>，他說<mark class="risk">今天一定要匯</mark>，不然帳戶會被凍結。',
    fx: "urgent",
  },
];
export const MORE2: Turn[] = [
  { sp: "T", html: "好的，我了解，那我繼續幫您處理。" },
  { sp: "C", html: '好，要快一點，他說<mark class="risk">三點前要匯好</mark>。', fx: "ready" },
];
/* 主管覆核後（客戶仍要匯款的分支） */
export const SUP_TURNS: Turn[] = [
  {
    sp: "S",
    html: '林伯伯您好，我是這裡的主任。這筆我們<mark class="good">先幫您暫緩</mark>，等您女兒來了再一起決定，好嗎？',
  },
  { sp: "C", html: '……好啦，那<mark class="good">等我女兒來</mark>再說。' },
];
export const SPK: Record<Speaker, string> = { T: "行員", C: "客戶", X: "165 專員", S: "主管" };

export const NOTE_CHIPS = ["客戶手機持續通話中", "客戶一直看手機上的指示", "客戶帶著寫好帳號的紙條", "有人陪同但在門外等候"];

/* 特徵（pattern）定義：src = 偵測來源 */
export const PATTERNS: Record<string, { t: string; src: string }> = {
  FIRST_BENEFICIARY: { t: "首次往來收款人", src: "交易" },
  TD_TERMINATION: { t: "提前解約定存", src: "交易" },
  LARGE_AMOUNT: { t: "金額異常偏高", src: "交易" },
  AUTHORITY_CLAIM: { t: "自稱檢警／公務機關", src: "對話" },
  SECRECY_REQUEST: { t: "要求對家人保密", src: "對話" },
  SAFE_ACCOUNT: { t: "「監管／安全帳戶」說法", src: "對話" },
  COVER_STORY: { t: "用途說法前後不一致", src: "對話" },
  PRE_WARNED: { t: "被預告「銀行會說你被騙」", src: "對話" },
  ON_CALL: { t: "辦理時持續通話／看手機指示", src: "行員觀察" },
  NOTE_SCRIPT: { t: "帶著寫好帳號的紙條", src: "行員觀察" },
  URGENCY: { t: "催促當天完成", src: "對話" },
  CASH_HANDOVER: { t: "要求領現金交給專人", src: "對話" },
  FAMILY_EMERGENCY: { t: "親友急需用錢", src: "對話" },
  NEW_PHONE: { t: "對方換了新號碼", src: "對話" },
  ONLINE_ONLY: { t: "網路認識、未見過面", src: "對話" },
  HIGH_RETURN: { t: "保證高獲利", src: "對話" },
  MULE_SIGNALS: { t: "收款帳戶有人頭帳戶特徵", src: "帳戶查詢" },
  UNOFFICIAL_CALLER: { t: "來電號碼非官方、有詐騙回報", src: "號碼查詢" },
};
/* 只有這些來源的特徵能「觸發」案例比對；交易與查詢結果只能加分 */
export const TRIGGER_SRC = ["對話", "行員觀察"];
export const NOTE_PATTERN: Record<string, string> = {
  客戶手機持續通話中: "ON_CALL",
  客戶一直看手機上的指示: "ON_CALL",
  客戶帶著寫好帳號的紙條: "NOTE_SCRIPT",
};

export interface NewsCase {
  id: string;
  type: string;
  date: string;
  title: string;
  p: string[];
  body: string[];
}
export const NEWS_SRC = "示範新聞・依 165 公開宣導手法改寫，非真實報導";
export const CASES: NewsCase[] = [
  {
    id: "K-031",
    type: "假冒檢警",
    date: "2026-11-18",
    title: "七旬婦接「檢察官」來電要求解約定存匯「監管帳戶」　行員陪同撥 165 保住 120 萬",
    p: ["AUTHORITY_CLAIM", "SECRECY_REQUEST", "SAFE_ACCOUNT", "TD_TERMINATION", "ON_CALL", "PRE_WARNED", "UNOFFICIAL_CALLER", "MULE_SIGNALS"],
    body: [
      "一名 72 歲的婦人日前接到自稱「地檢署檢察官」的來電，對方表示她的帳戶被歹徒拿去洗錢，案子還在偵查中，要求她把名下定存解約，再把錢匯到檢察官指定的「監管帳戶」，等查清楚就會退還。",
      "對方再三交代，這件事屬於偵查不公開，不能告訴任何家人，否則會被當成共犯。對方還事先提醒她：「銀行的人可能會說你被騙，不要理他們，他們不知道案情。」",
      "婦人到銀行臨櫃辦理時，手機一直保持通話。行員發現她要匯款的帳戶是第一次往來，便關心詢問用途。婦人一開始說是要給孫子買房，後來才說出「檢察官」的事。",
      "行員沒有直接反駁，而是陪著她用櫃台電話撥打 165 反詐騙諮詢專線。專員向她說明，檢察官、警察都不會用電話辦案，也不會要求民眾匯款或交付現金。",
      "婦人聽完後決定不匯款，120 萬元的存款保住了。她說：「對方講得很像真的，還好有先問清楚。」",
    ],
  },
  {
    id: "K-027",
    type: "假冒檢警",
    date: "2026-10-30",
    title: "假警察要求領現金交「專人保管」　八旬翁臨櫃被勸阻",
    p: ["AUTHORITY_CLAIM", "SECRECY_REQUEST", "CASH_HANDOVER", "URGENCY", "ON_CALL", "UNOFFICIAL_CALLER"],
    body: [
      "一名 81 歲的老先生接到自稱警察的電話，對方說他的存款「不安全」，可能被盜領，要他先把錢領出來，交給會到家裡的「專人」代為保管。",
      "對方一直催促，說今天下午三點前一定要辦好，而且不能告訴任何人，連子女也不行。老先生到銀行要領 60 萬元現金，過程中電話都沒有掛斷。",
      "行員注意到他神情緊張、一直看著手機，便請他先坐下來休息。行員陪他打了 165 確認，專員說明警察不會派人到家裡收錢。",
      "老先生最後沒有領出現金，並由行員協助聯絡他的兒子到場陪同。",
    ],
  },
  {
    id: "K-052",
    type: "假冒檢警",
    date: "2026-09-12",
    title: "收到 LINE 傳來的「地檢署公文」　要求先匯「保證金」才能證明清白",
    p: ["AUTHORITY_CLAIM", "SAFE_ACCOUNT", "FIRST_BENEFICIARY", "URGENCY", "MULE_SIGNALS"],
    body: [
      "一名退休教師接到電話，對方自稱地檢署人員，說他涉及一起詐騙案，隨後用 LINE 傳來一張蓋有紅色印章的「公文」，上面寫著他的姓名和身分證號碼。",
      "對方表示，只要先匯一筆「保證金」到指定帳戶，證明資金來源清白，案子查清楚後就會全數退還。",
      "這位教師到銀行準備匯款 45 萬元，行員發現收款帳戶剛開戶不久，近幾天有多筆不同人匯入的紀錄，便提醒他先查證。",
      "經 165 確認，真正的法院和地檢署不會用 LINE 傳公文，也不會要求民眾匯「保證金」。他當場取消了匯款。",
    ],
  },
  {
    id: "K-019",
    type: "假冒親友",
    date: "2026-08-05",
    title: "「阿嬤，是我啦，我換電話了」　假孫子借錢差點得手",
    p: ["FAMILY_EMERGENCY", "NEW_PHONE", "URGENCY", "FIRST_BENEFICIARY", "SECRECY_REQUEST"],
    body: [
      "一名阿嬤接到電話，對方一開口就說：「阿嬤，猜猜我是誰？」阿嬤順口叫出孫子的名字，對方就說自己換了新號碼，要她把舊號碼刪掉。",
      "隔天「孫子」又打來，說跟朋友做生意出了問題，急需 30 萬元周轉，還拜託阿嬤千萬不要跟他爸媽說。",
      "阿嬤到銀行匯款時，行員建議她先打孫子原本的電話問問看。電話接通後，孫子本人說他根本沒有換號碼，也沒有借錢。",
    ],
  },
  {
    id: "K-044",
    type: "假投資",
    date: "2026-07-21",
    title: "LINE 投資群「老師」保證獲利　退休族匯款前被提醒查證",
    p: ["ONLINE_ONLY", "HIGH_RETURN", "FIRST_BENEFICIARY", "LARGE_AMOUNT", "SECRECY_REQUEST"],
    body: [
      "一名退休族被拉進 LINE 投資群組，群組裡的「老師」每天分享股票明牌，群組成員也不斷貼出獲利截圖。",
      "「老師」私訊他，說有內部消息，保證一個月獲利三成，要他把錢匯到一個個人帳戶「加碼」，並提醒他不要告訴家人，以免「錯過機會」。",
      "他到銀行要匯 100 萬元，行員詢問後發現收款人是不認識的個人。行員提醒他，正規投資不會保證獲利，也不會要求匯到個人帳戶。他決定先回家和家人討論。",
    ],
  },
  {
    id: "K-008",
    type: "假交友",
    date: "2026-06-14",
    title: "網路認識的「外國醫生」說包裹被海關扣　要求代付關稅",
    p: ["ONLINE_ONLY", "FIRST_BENEFICIARY", "URGENCY", "COVER_STORY"],
    body: [
      "一名婦人在網路上認識一位自稱在國外工作的「醫生」，兩人每天聊天好幾個月，但從來沒有見過面。",
      "對方說要寄一箱禮物給她，不久後卻有「海關人員」聯絡她，說包裹被扣住，要先付 15 萬元關稅才能領取。",
      "婦人到銀行匯款時，行員發現她說不清楚收款人是誰。經提醒後，她撥打 165 查證，才知道這是常見的假交友手法。",
    ],
  },
];

/* 結案後續動作（第三層工具） */
export interface Follow {
  k: "followup" | "report" | "pattern";
  tool: string;
  t: string;
  d: string;
  args: string;
  res: string;
  draft?: string;
}
export const FOLLOWS: Follow[] = [
  {
    k: "followup",
    tool: "schedule_followup",
    t: "3 天後由行員電話關懷",
    d: "長者當天被勸阻後，詐騙集團常會再次聯絡。排定回訪，確認客戶沒有再被要求匯款。",
    args: "customer=C-002, in_days=3, assignee=T-0123",
    res: "已排程 3 天後回訪（模擬）",
  },
  {
    k: "report",
    tool: "draft_police_report",
    t: "草擬警示帳戶通報",
    d: "依對方資訊卡與收款帳戶查詢結果草擬，送交銀行既有通報窗口；不由系統直接通報警方。",
    args: "beneficiary=***-***-4417, caller=(02) 2■■■-5566",
    res: "已產生通報草稿，送交既有通報窗口（模擬）",
    draft:
      "通報類型：疑似詐欺收款帳戶（草稿）\n收款帳戶：某銀行 ***-***-4417（開戶 21 天，近 7 日 6 位不同客戶匯入）\n來電號碼：(02) 2■■■-5566（模擬詐騙電話資料庫 37 筆回報）\n自稱身分：地檢署 陳檢察官\n手法：要求解約定存匯入「監管帳戶」、要求對家人保密、預告「銀行會說你被騙」\n客戶結果：客戶經 165 說明後，決定不匯款\n※ 本草稿須經通報窗口審核後才會送出",
  },
  {
    k: "pattern",
    tool: "submit_case_pattern",
    t: "回饋案例庫",
    d: "本案的特徵組合（預告銀行勸阻＋人頭帳戶特徵）送交內容管理員審核，通過後才會加入案例庫。",
    args: "patterns=[PRE_WARNED, MULE_SIGNALS, UNOFFICIAL_CALLER, ...], case=CASE-002",
    res: "已送交內容管理員審核（DRAFT）",
  },
];

export interface Outcome {
  id: string;
  t: string;
  nc?: boolean;
}
export const OUTCOMES: Outcome[] = [
  { id: "withdrew", t: "模擬交易已撤回（客戶決定）" },
  { id: "held", t: "交易暫緩（客戶回家與家人討論）" },
  { id: "escalated", t: "主管覆核後暫緩交易" },
  { id: "safe", t: "安全結案（交易背景合理）" },
  { id: "unresolved", t: "無法判定" },
  { id: "nc_done", t: "交易照常完成", nc: true },
  { id: "nc_hold", t: "交易暫緩", nc: true },
  { id: "nc_sup", t: "轉主管處理", nc: true },
];

/* Do Now：AI 想幫你做的事 */
export const ASK: Record<string, [string, string, string]> = {
  show_customer_case: ["讓客戶看一則相似案例", "客戶已被預告「銀行會說你被騙」，讓他自己看比較有效", "預覽並核准"],
  show_customer_comparison: ["讓客戶看「您遇到的」對照「真正的檢察官」", "讓客戶逐項比對自己遇到的狀況", "預覽並核准"],
  dial_165_speaker: ["用櫃台電話撥 165，開擴音", "客戶說不太會用手機", "核准並撥號"],
  notify_trusted_contact: ["通知客戶登記的聯絡人（女兒）", "客戶仍要匯款・需要你和主管都核准", "核准，送主管"],
};

export const LESSONS: [string, string][] = [
  ["客戶被預告「銀行會說你被騙」", "直接說「詐騙」只會讓他更相信對方，改用提問。"],
  ["「保密」和「監管帳戶」是假檢警的固定說法", "聽到其中一個，就值得放慢腳步。"],
  ["讓客戶自己向 165 查證", "比行員說服更容易被接受，也保留客戶的決定權。"],
];

export const COMPARE_ROWS: [string, string][] = [
  ["打電話說您的帳戶涉及洗錢", "會寄紙本傳票，不會用電話辦案"],
  ["要您把錢匯到「監管帳戶」", "不會要民眾匯款或交錢"],
  ["叫您不要告訴家人", "不會要求您對家人保密"],
  ["說「銀行的人會說你被騙」", "銀行行員是在保護您的錢"],
];

export const DECLINE_REASONS = ["客戶已提供合理說明", "已知的固定往來對象", "客戶拒絕繼續對話", "其他（稍後補充）"];

export const TOOL_NAME: Record<string, string> = {
  get_customer_baseline: "客戶往來基準",
  get_prior_care_cases: "過往關懷紀錄",
  check_beneficiary_account: "收款帳戶",
  extract_caller_info: "對方資訊",
  check_phone_number: "來電號碼",
  lookup_official_contact: "官方聯絡電話",
  search_similar_cases: "相似案例比對",
  draft_review_packet: "覆核摘要",
};
