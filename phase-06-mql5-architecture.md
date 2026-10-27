# فاز ۶ — معماری و پیاده‌سازی MQL5

| شناسه | فاز | نسخه سند | تاریخ | وضعیت | سند مادر |
|---|---|---|---|---|---|
| `PHS-006` | فاز ۶ از ۸ | `1.2.0` | 2026-10-27 | **در حال اجرا — برش اول (هسته ریسک)** | [`SANAD-MADAR.md`](SANAD-MADAR.md) |

> **بازنگری ۱٫۱٫۰:** الزام `R-07` (تفکیک مدل رویدادی تستر/زنده) و سه دام مستند `CopyRates` بر پایه [`RESEARCH-EVIDENCE.md`](RESEARCH-EVIDENCE.md) بخش ۹ افزوده شد.

> **بازنگری ۱٫۲٫۰ (`CR-001` + برش اول اجرا):** دامنه کد به `M1` کاهش یافت؛ ۹ ماژول اسکلت که کامپایل نمی‌شدند به `MQL5/_archive/` منتقل شدند. هسته ریسک به MQL5 پورت شد و **تطابق عددی با مدل مرجع پایتون تأیید شد: ۲۰۰ از ۲۰۰ سناریو، اختلاف صفر مطلق**. وضعیت کامل: [`reports/phase-06/mql5-port-status.md`](reports/phase-06/mql5-port-status.md).

**هدف یک‌خطی:** تبدیل مشخصات فازهای ۳ تا ۵ به یک برنامه MQL5 کامپایل‌شده، ساخت‌یافته، آزمون‌پذیر و مقاوم در برابر خطا.

**دروازه خروج:** `G4` — EA در تستر بدون خطای بحرانی اجرا شود، لاگ ساخت‌یافته تولید کند و تست‌های واحد پاس شوند.

**پیش‌نیاز:** فاز ۴ و ۵.

---

## ۱. ساختار فایل‌ها

```
MQL5/
├── Experts/
│   └── CorrEngine/
│       └── CorrEngine.mq5              ← نقطه ورود (فقط اتصال، بدون منطق)
│
└── Include/
    └── CorrEngine/
        ├── CE_Defines.mqh              ← ثابت‌ها، enumها، ساختارها
        ├── CE_SymbolContext.mqh        ← کش داده هر نماد
        ├── CE_DataFeed.mqh             ← خواندن و هم‌ترازی داده
        ├── CE_CorrelationEngine.mqh    ← فاز ۳
        ├── CE_RegimeDetector.mqh       ← فاز ۳
        ├── CE_ClusterEngine.mqh        ← فاز ۳
        ├── CE_StrategyBase.mqh         ← کلاس پایه ماژول‌ها
        ├── CE_M1_ExposureGuard.mqh     ← فاز ۴
        ├── CE_M2_SMTDivergence.mqh     ← فاز ۴
        ├── CE_M3_PairsMR.mqh           ← فاز ۴
        ├── CE_M4_LeadLag.mqh           ← فاز ۴
        ├── CE_RiskEngine.mqh           ← فاز ۵
        ├── CE_Governor.mqh             ← فاز ۵
        ├── CE_PositionRegistry.mqh     ← رجیستری پوزیشن‌ها
        ├── CE_Execution.mqh            ← لایه اجرا
        ├── CE_Logger.mqh               ← لاگ ساخت‌یافته
        └── CE_Utils.mqh                ← توابع کمکی
```

**قاعده:** فایل اصلی `CorrEngine.mq5` حداکثر ۱۵۰ خط. هر منطقی که بیشتر از ۲۰ خط باشد، به یک Include منتقل می‌شود.

---

## ۲. نمودار کلاس‌ها

```
                        ┌──────────────────┐
                        │   CCorrEngine    │  (Expert)
                        │  (Orchestrator)  │
                        └────────┬─────────┘
                                 │ owns
        ┌────────────────────────┼────────────────────────┐
        ▼                        ▼                        ▼
┌───────────────┐      ┌──────────────────┐     ┌────────────────┐
│  CDataFeed    │─────▶│ CCorrelationEngine│────▶│ CRegimeDetector│
└───────┬───────┘      └────────┬─────────┘     └────────────────┘
        │                       │
        ▼                       ▼
┌───────────────┐      ┌──────────────────┐
│CSymbolContext │      │  CClusterEngine  │
│   (per sym)   │      └──────────────────┘
└───────────────┘
                                 │
                                 ▼
                    ┌────────────────────────┐
                    │  CStrategyBase (abstract)│
                    └───────────┬────────────┘
        ┌───────────┬───────────┼───────────┬───────────┐
        ▼           ▼           ▼           ▼           ▼
    CM1_Exp    CM2_SMT     CM3_Pairs    CM4_LeadLag
        └───────────┴───────────┴───────────┘
                                 │ produces
                                 ▼
                        ┌──────────────────┐
                        │  TradeIntent[]   │
                        └────────┬─────────┘
                                 ▼
                        ┌──────────────────┐
                        │   CRiskEngine    │
                        └────────┬─────────┘
                                 ▼
                        ┌──────────────────┐
                        │  CExecution      │
                        └────────┬─────────┘
                                 ▼
                        ┌──────────────────┐
                        │CPositionRegistry │
                        └──────────────────┘

     ┌──────────────┐        ┌──────────────┐
     │ CGovernor    │───────▶│  CLogger     │
     └──────────────┘        └──────────────┘
```

---

## ۳. مدل رویدادی (Event Model)

### ۳.۱ سه حلقه مستقل

| حلقه | محرک | فرکانس | کار |
|---|---|---|---|
| **داده** | `OnTick` | هر تیک | فقط به‌روزرسانی کش و تشخیص کندل جدید |
| **تصمیم** | `OnTimer` | هر `DECISION_INTERVAL_SEC` (پیش‌فرض ۱۵) | بازسازی همبستگی، تشخیص رژیم، ارزیابی استراتژی‌ها |
| **پایش** | `OnTimer` (شمارنده) | هر ۶۰ ثانیه | Governor، VaR، لاگ ریسک، Kill Switch |

**چرا این تفکیک حیاتی است:**

1. `OnTick` در تستر فقط برای نماد چارت فراخوانی می‌شود. اگر منطق تصمیم در `OnTick` باشد، در بک‌تست چندنمادی، نمادهای دیگر هرگز به‌روز نمی‌شوند و نتیجه بی‌معناست.
2. `OnTick` می‌تواند صدها بار در ثانیه فراخوانی شود. اجرای ماتریس همبستگی در آن، تأخیر اجرایی ایجاد می‌کند.
3. `OnTimer` در تستر با زمان شبیه‌سازی‌شده کار می‌کند، بنابراین رفتار در بک‌تست و اجرا یکسان است.

### ۳.۱.۱ هزینه پنهان `OnTimer` — الزام اصلاحی `R-07`

`OnTimer` در تستر **به‌ازای هر ثانیه شبیه‌سازی‌شده** فراخوانی می‌شود، مستقل از `OnTick`. مستندات رسمی مثال می‌زند: تست روی `H4` با تایمر ۱ ثانیه‌ای → در هر کندل، `OnTick()` یک بار ولی `OnTimer()` **۱۴٬۴۰۰ بار** فراخوانی می‌شود.

محاسبه برای معماری فعلی (تایمر ۱۵ ثانیه، ۵ سال داده):

```
فراخوانی OnTimer ≈ (۵ × ۲۵۲ × ۲۴ × ۳۶۰۰) / ۱۵ ≈ ۷٬۲۵۷٬۶۰۰
```

هفت میلیون فراخوانی تصمیم‌گیری که در هر یک فقط بررسی می‌شود «آیا کندل جدیدی بسته شد؟» — در حالی که در `M15` حداکثر هر ۹۰۰ ثانیه یک کندل بسته می‌شود. این یعنی **۹۸٪ فراخوانی‌ها کار مفیدی انجام نمی‌دهند** و در تستر به ساعت‌ها زمان اضافی ترجمه می‌شوند.

**راه‌حل — دو حالت زمانی:**

| حالت | محرک تصمیم | محرک پایش | تشخیص |
|---|---|---|---|
| `LIVE` | تایمر ۱۵ ثانیه‌ای | تایمر ۶۰ ثانیه‌ای | پیش‌فرض |
| `TESTER` | **بسته‌شدن کندل نماد مرجع** | تایمر ۶۰ ثانیه‌ای | `MQLInfoInteger(MQL_TESTER)` |

```mql5
void OnTimer()
{
   // پایش ریسک در هر دو حالت، هر ۶۰ ثانیه
   if(++m_tick60 >= 60 / DECISION_INTERVAL_SEC)
   {
      m_risk.Monitor();
      m_tick60 = 0;
   }

   // تصمیم: در تستر روی رویداد کندل، در زنده روی تایمر
   if(m_isTester)
      return;                    // تصمیم در OnTick با تشخیص کندل جدید
   else
      m_engine.OnDecisionCycle();
}
```

> **قاعده:** این شاخه‌بندی **فقط در زمان‌بندی** مجاز است. هیچ منطق معاملاتی نباید بین دو حالت تفاوت داشته باشد، وگرنه نتیجه بک‌تست دیگر نماینده اجرای واقعی نیست.

### ۳.۱.۲ قید حالت `Open prices only`

اگر تست با حالت `Open prices only` اجرا شود، دو محدودیت مستند اعمال می‌شود:

1. دسترسی به تایم‌فریم **پایین‌تر** از تایم‌فریم تست ممنوع است.
2. تایم‌فریم بالاتر باید **مضرب** تایم‌فریم تست باشد.

چون این سیستم به `M15` (تصمیم) و `D1` (پایش رژیم) نیاز دارد، تست باید روی `M15` یا پایین‌تر اجرا شود و حالت `Every tick` ترجیح دارد. جزئیات در [`phase-07`](phase-07-validation-and-backtest.md) §۳.

### ۳.۱.۳ دام `CopyRates` که باید در `CSymbolContext` خنثی شود

| رفتار مستند | پیامد |
|---|---|
| اگر بازه درخواستی خارج از داده موجود باشد، `-1` برمی‌گرداند | `-1` یعنی «داده ندارم» — نه خطای مهلک. باید به حالت انتظار برود |
| در EA، اگر تاریخچه ناقص باشد دانلود آغاز می‌شود و تابع **داده آماده تا پایان مهلت** را برمی‌گرداند | **یک بار فراخوانی کافی نیست** — حلقه انتظار با `SeriesInfoInteger(..., SERIES_SYNCHRONIZED)` لازم است |
| داده مستقل از `as_series` طوری کپی می‌شود که **قدیمی‌ترین عنصر در ابتدای حافظه** باشد | شاخص‌گذاری دستی الزامی؛ اتکا به `ArraySetAsSeries` منبع باگ خاموش است |

### ۳.۲ کد نقطه ورود

```mql5
//+------------------------------------------------------------------+
//|                                                  CorrEngine.mq5  |
//+------------------------------------------------------------------+
#property copyright "Correlation Engine Project"
#property version   "1.00"
#property strict

#include <CorrEngine/CE_Defines.mqh>
#include <CorrEngine/CE_Core.mqh>

CCorrEngine *g_engine = NULL;

int OnInit()
{
   g_engine = new CCorrEngine();
   if(g_engine == NULL)
      return INIT_FAILED;

   ENUM_INIT_RETCODE rc = g_engine.Init();
   if(rc != INIT_SUCCEEDED)
   {
      delete g_engine;
      g_engine = NULL;
      return rc;
   }

   EventSetTimer(1);        // تیک داخلی ۱ ثانیه؛ شمارش در موتور
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   if(g_engine != NULL)
   {
      g_engine.Deinit(reason);
      delete g_engine;
      g_engine = NULL;
   }
}

void OnTick()
{
   if(g_engine != NULL)
      g_engine.OnTick();
}

void OnTimer()
{
   if(g_engine != NULL)
      g_engine.OnTimer();
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   if(g_engine != NULL)
      g_engine.OnTradeTransaction(trans, request, result);
}

double OnTester()
{
   return (g_engine != NULL) ? g_engine.CustomMetric() : 0.0;
}
```

> **`OnTester`:** معیار سفارشی بهینه‌سازی. استفاده از سود خالص خالی، مدل‌های پرریسک را برنده می‌کند. معیار پیشنهادی در فاز ۷ تعریف می‌شود.

---

## ۴. `CSymbolContext` — کش داده هر نماد

هر نماد یک شیء مستقل با کش خودش دارد. این کار از پیمایش مکرر `CopyRates` جلوگیری می‌کند.

```mql5
class CSymbolContext
{
private:
   string   m_name;
   string   m_broker_name;      // نام واقعی با پسوند
   int      m_digits;
   double   m_point;
   double   m_tick_size;
   double   m_tick_value;
   double   m_volume_min, m_volume_max, m_volume_step;
   int      m_stops_level;
   int      m_filling_mode;

   MqlRates m_rates[];
   datetime m_last_bar_time;
   bool     m_valid;

public:
   bool     Init(const string name, const ENUM_TIMEFRAMES tf);
   bool     Refresh();                        // بارگذاری مجدد در کندل جدید
   bool     IsNewBar();
   double   Close(const int shift);
   datetime Time(const int shift);
   int      Bars() const { return ArraySize(m_rates); }
   // ... getters
};
```

### ۴.۱ کشف نام واقعی نماد (پسوند)

```mql5
string ResolveSymbolName(const string base)
{
   if(SymbolSelect(base, true))
      return base;

   // جست‌وجوی پیشوندی در لیست نمادها
   int total = SymbolsTotal(false);
   for(int i = 0; i < total; i++)
   {
      string s = SymbolName(i, false);
      if(StringFind(s, base) == 0)
      {
         SymbolSelect(s, true);
         return s;
      }
   }
   return "";
}
```

> **چرا لازم است:** بروکرها نام‌ها را با پسوند `.a`، `.pro`، `_m`، `#` ارائه می‌دهند. کد با نام هاردکد در اجرای واقعی کرش می‌کند اما در تستر کار می‌کند (چون تستر از نماد چارت استفاده می‌کند). این باگ در تستر کشف نمی‌شود.

### ۴.۲ تشخیص کندل جدید

```mql5
bool CSymbolContext::IsNewBar()
{
   datetime t = (datetime)SeriesInfoInteger(m_broker_name,
                                            PERIOD_CURRENT,
                                            SERIES_LASTBAR_DATE);
   if(t == m_last_bar_time)
      return false;
   m_last_bar_time = t;
   return true;
}
```

> استفاده از `SeriesInfoInteger(SERIES_LASTBAR_DATE)` بسیار سریع‌تر از `CopyRates` در هر تیک است.

---

## ۵. هم‌ترازی داده در EA

### ۵.۱ مسئله

`CopyClose` برای `EURUSD` و `XAUUSD` ممکن است طول‌های متفاوت بدهد (یکی ۵۰۰ کندل، دیگری ۴۹۷ به دلیل شکاف).

### ۵.۲ الگوریتم هم‌ترازی

```
۱. تقویم مرجع = زمان‌های کندل نماد چارت (یا نماد با بیشترین داده)
۲. برای هر نماد: iBarShift(time) → shift
۳. اگر shift == -1  →  کندل گمشده → NaN
۴. اگر |time[shift] - time_ref| > tf_seconds/2  →  NaN (هم‌ترازی نامعتبر)
۵. ساخت ماتریس بازده فقط از ردیف‌های کامل
```

```mql5
bool BuildAlignedReturns(matrix &out_returns,
                         const int bars_needed)
{
   int n = ArraySize(m_symbols);
   int valid_rows = 0;

   // ۱. تعیین تقویم مرجع
   datetime cal[];
   if(CopyTime(m_ref_symbol, PERIOD_CURRENT, 0, bars_needed, cal) < bars_needed)
      return false;

   // ۲. ماتریس قیمت
   matrix prices(bars_needed, n);
   for(int j = 0; j < n; j++)
   {
      for(int i = 0; i < bars_needed; i++)
      {
         int shift = iBarShift(m_symbols[j], PERIOD_CURRENT, cal[i], false);
         if(shift < 0)
            prices[i][j] = EMPTY_VALUE;
         else
         {
            double c = iClose(m_symbols[j], PERIOD_CURRENT, shift);
            prices[i][j] = (c > 0.0) ? c : EMPTY_VALUE;
         }
      }
   }

   // ۳. بازده لگاریتمی و حذف ردیف ناقص
   // ... (ساخت ماتریس بازده و حذف سطر دارای EMPTY_VALUE)
   return true;
}
```

**قاعده:** حداقل ۹۰٪ ردیف‌ها باید کامل باشند، وگرنه محاسبه انجام نمی‌شود و در لاگ هشدار ثبت می‌گردد.

---

## ۶. `CPositionRegistry` — رجیستری پوزیشن‌ها

**مسئله:** MT5 وضعیت پوزیشن‌ها را نگه می‌دارد، اما «متادیتای استراتژی» (کدام ماژول، کدام گروه، کدام جفت پایه) را نه. بدون رجیستری، EA نمی‌داند کدام پوزیشن متعلق به M3 است.

### ۶.۱ ساختار

```mql5
struct SPositionMeta
{
   ulong    ticket;
   string   symbol;
   ENUM_POSITION_TYPE type;
   double   volume;
   double   open_price;
   double   stop_loss;
   double   take_profit;
   int      module_id;         // 1..4
   string   group_id;          // برای پوزیشن‌های دوپایه
   string   signal_id;
   double   initial_risk;      // ریسک اولیه به دلار
   datetime open_time;
   int      bars_held;
};
```

### ۶.۲ همگام‌سازی

```
OnInit:
   - پیمایش همه پوزیشن‌های با magic_number == MAGIC
   - بازسازی رجیستری از comment پوزیشن (فرمت: CE|M3|G123|S456)

OnTradeTransaction:
   - DEAL_ENTRY_IN   → افزودن به رجیستری
   - DEAL_ENTRY_OUT  → حذف از رجیستری
   - هر ۶۰ ثانیه: تطبیق (reconciliation) با PositionGetTotal()
```

**فرمت comment پوزیشن:**

```
CE|M3|G-20261026-001|S-0001
```

| بخش | معنی |
|---|---|
| `CE` | پیشوند سیستم |
| `M3` | شناسه ماژول |
| `G-...` | شناسه گروه (برای جفت‌کردن دوپایه) |
| `S-...` | شناسه سیگنال (برای ردیابی در لاگ) |

> **محدودیت:** طول `comment` در برخی بروکرها به ۳۱ کاراکتر محدود است. فرمت بالا در ۳۱ کاراکتر جا می‌شود. اگر بروکر اجازه نداد، از `magic` ترکیبی استفاده کنید: `MAGIC_BASE + module_id*1000 + sequence`.

---

## ۷. `CExecution` — لایه اجرا

### ۷.۱ اصول

1. **تنها این کلاس مجاز به `OrderSend` است.** هیچ ماژول دیگری.
2. **همه سفارش‌ها با magic number و comment مشخص.**
3. **هر سفارش باید idempotent باشد:** ارسال دوباره همان سیگنال، پوزیشن دوم نسازد.
4. **درخواست نامعتبر، تلاش مجدد نمی‌شود** — فقط خطاهای گذرا.

### ۷.۲ تشخیص حالت پر کردن (Filling Mode)

```mql5
ENUM_ORDER_TYPE_FILLING DetectFillingMode(const string symbol)
{
   long fill = SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE);

   if((fill & SYMBOL_FILLING_FOK) != 0) return ORDER_FILLING_FOK;
   if((fill & SYMBOL_FILLING_IOC) != 0) return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}
```

> **باگ کلاسیک:** استفاده از `ORDER_FILLING_FOK` روی بروکری که فقط `IOC` پشتیبانی می‌کند → خطای `TRADE_RETCODE_INVALID_FILL` در هر سفارش. این خطا در تستر ظاهر نمی‌شود (تستر معمولاً همه حالت‌ها را می‌پذیرد).

### ۷.۳ منطق تلاش مجدد

| کد خطا | معنی | اقدام |
|---|---|---|
| `TRADE_RETCODE_REQUOTE` (۱۰۰۰۴) | تغییر قیمت | تلاش مجدد با قیمت جدید (حداکثر ۳ بار) |
| `TRADE_RETCODE_PRICE_CHANGED` (۱۰۰۲۰) | تغییر قیمت | تلاش مجدد |
| `TRADE_RETCODE_PRICE_OFF` (۱۰۰۲۱) | قیمت موجود نیست | تلاش مجدد پس از ۵۰۰ms |
| `TRADE_RETCODE_INVALID_STOPS` (۱۰۰۱۶) | استاپ نامعتبر | **اصلاح استاپ** بر اساس `stops_level` |
| `TRADE_RETCODE_NO_MONEY` (۱۰۰۱۹) | مارجین ناکافی | **تلاش مجدد نکن** — کاهش حجم |
| `TRADE_RETCODE_MARKET_CLOSED` (۱۰۰۱۸) | بازار بسته | لغو |
| `TRADE_RETCODE_INVALID_FILL` (۱۰۰۳۰) | حالت پر کردن نامعتبر | تغییر حالت و تلاش مجدد |

```mql5
bool CExecution::SendWithRetry(MqlTradeRequest &req, MqlTradeResult &res,
                               const int max_attempts = 3)
{
   for(int attempt = 0; attempt < max_attempts; attempt++)
   {
      if(!OrderSend(req, res))
      {
         if(IsTransientError(res.retcode))
         {
            Sleep(RETRY_DELAY_MS * (attempt + 1));
            req.price = CurrentPrice(req.symbol, req.type);
            continue;
         }
         LogError("OrderSend failed", res.retcode, req.symbol);
         return false;
      }

      if(res.retcode == TRADE_RETCODE_DONE ||
         res.retcode == TRADE_RETCODE_PLACED)
         return true;

      if(IsTransientError(res.retcode))
      {
         Sleep(RETRY_DELAY_MS * (attempt + 1));
         req.price = CurrentPrice(req.symbol, req.type);
         continue;
      }
      return false;
   }
   return false;
}
```

> **هشدار:** `Sleep()` در تستر کار نمی‌کند و در تستر نادیده گرفته می‌شود. استفاده از آن در تستر باعث رفتار متفاوت می‌شود. راه‌حل: `if(!MQLInfoInteger(MQL_TESTER)) Sleep(...)`.

### ۷.۴ اجرای اتمیک دوپایه (M3)

**مسئله:** ارسال `Buy A` و `Sell B`. اگر اولی پر شود و دومی رد شود، یک پوزیشن تک‌پایه با ریسک جهت‌دار باقی می‌ماند.

**راه‌حل: الگوی «ارسال → بررسی → بازگشت»**

```
۱. ارسال پایه ۱ → انتظار تأیید (حداکثر ۵ ثانیه)
۲. اگر موفق:
      ارسال پایه ۲
      اگر موفق → ثبت گروه
      اگر ناموفق → بستن فوری پایه ۱ (rollback) → ثبت رویداد ROLLBACK
۳. اگر پایه ۱ ناموفق → پایان، بدون اقدام
```

```mql5
bool CExecution::ExecutePair(const TradeIntent &leg_a, const TradeIntent &leg_b,
                             const string group_id)
{
   ulong ticket_a = 0;
   if(!OpenPosition(leg_a, ticket_a))
      return false;

   ulong ticket_b = 0;
   if(!OpenPosition(leg_b, ticket_b))
   {
      // Rollback
      ClosePosition(ticket_a, "ROLLBACK_LEG_FAIL");
      LogEvent("PAIR_ROLLBACK", group_id);
      return false;
   }

   m_registry.AddPair(ticket_a, ticket_b, group_id, leg_a.module_id);
   return true;
}
```

**پارامتر ایمنی:** اگر تعداد rollback در یک روز از ۳ بیشتر شد، M3 برای بقیه روز غیرفعال می‌شود (نشانه مشکل اجرا یا نقدشوندگی).

---

## ۸. `CLogger` — لاگ ساخت‌یافته

### ۸.۱ چرا لاگ ساخت‌یافته

لاگ متنی ساده قابل تحلیل ماشینی نیست. برای تحلیل پس‌رویدادی باید CSV با ستون ثابت تولید شود.

### ۸.۲ فایل‌های لاگ

| فایل | محتوا | فرکانس |
|---|---|---|
| `ce_events.csv` | رویدادهای گسسته (سیگنال، سفارش، خطا) | در هر رویداد |
| `ce_risk.csv` | وضعیت ریسک | هر ۶۰ ثانیه |
| `ce_corr.csv` | ماتریس همبستگی (به‌صورت جفت‌ها) | هر `DECISION_INTERVAL` |
| `ce_trades.csv` | تاریخچه معاملات بسته‌شده | در هر بستن |

**ساختار `ce_events.csv`:**

```
timestamp_utc, level, module, signal_id, symbol, event, value1, value2, message
2026-10-26T13:45:12Z, INFO, M2, S-0001, EURUSD, SIGNAL_GENERATED, 0.82, 1.0, "SMT bearish"
```

**`level`:** `DEBUG | INFO | WARN | ERROR | CRITICAL`

### ۸.۳ کارایی نوشتن فایل

```mql5
// باز کردن یک بار و نگه‌داشتن هندل — نه باز/بستن در هر نوشتن
void CLogger::Init()
{
   m_h_events = FileOpen("ce_events.csv",
                         FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ,
                         ',');
   if(m_h_events != INVALID_HANDLE)
      FileWrite(m_h_events, "timestamp_utc", "level", "module", ...);
}
```

> **در تستر:** نوشتن فایل مجاز است و در `MQL5/Tester/.../Files/` ذخیره می‌شود. حجم لاگ را با سطح `LOG_LEVEL` کنترل کنید، وگرنه تستر چندساله، فایل چند گیگابایتی می‌سازد.

---

## ۹. پارامترهای ورودی

```mql5
//--- عمومی
input group "=== General ==="
input long     InpMagic            = 20261026;
input string   InpSymbols          = "EURUSD,GBPUSD,AUDUSD,NZDUSD,USDCHF,USDCAD,USDJPY,EURJPY,XAUUSD";
input string   InpRefSymbol        = "EURUSD";
input ENUM_LOG_LEVEL InpLogLevel   = LOG_INFO;
input int      InpDecisionSec      = 15;

//--- موتور همبستگی
input group "=== Correlation Engine ==="
input int      InpCorrWindow       = 100;
input int      InpCorrWindowSlow   = 500;
input ENUM_CORR_METHOD InpCorrMethod = CORR_PEARSON;
input double   InpBreakdownThresh  = 0.35;
input double   InpClusterThreshold = 0.70;

//--- ماژول‌ها
input group "=== Modules ==="
input bool     InpM1_Enabled       = true;
input bool     InpM2_Enabled       = true;
input bool     InpM3_Enabled       = true;
input bool     InpM4_Enabled       = false;

//--- ریسک
input group "=== Risk ==="
input double   InpRiskPerTrade     = 0.5;
input double   InpMaxHeat          = 2.0;
input double   InpMaxDailyDD       = 3.0;
input double   InpMaxTotalDD       = 15.0;
input double   InpMarginBuffer     = 0.30;

//--- اجرا
input group "=== Execution ==="
input int      InpSlippagePoints   = 20;
input int      InpMaxSpreadPoints  = 30;
input bool     InpCloseOnFriday    = false;
input int      InpFridayCloseHour  = 20;
```

**قاعده:** هر پارامتر باید `group` داشته باشد تا پنل تنظیمات قابل استفاده باشد. بیش از ۴۰ پارامتر = طراحی بد.

---

## ۱۰. تست واحد در MQL5

MQL5 فریم‌ورک تست ندارد. یک چارچوب ساده بسازید:

```mql5
// Include/CorrEngine/CE_Test.mqh
int g_pass = 0, g_fail = 0;

void AssertTrue(const bool cond, const string name)
{
   if(cond) { g_pass++; }
   else     { g_fail++; Print("FAIL: ", name); }
}

void AssertClose(const double a, const double b, const double tol, const string name)
{
   AssertTrue(MathAbs(a - b) <= tol, name + " (a=" + DoubleToString(a,8) +
                                      " b=" + DoubleToString(b,8) + ")");
}
```

**اسکریپت تست:**

```mql5
// Scripts/TestCorrEngine.mq5
#include <CorrEngine/CE_Test.mqh>
#include <CorrEngine/CE_CorrelationEngine.mqh>

void OnStart()
{
   Test_CorrelationKnownValues();
   Test_CorrelationDegenerate();
   Test_BetaRecovery();
   Test_ClusterUnionFind();
   Test_SizingRoundDown();
   Test_GovernorTriggers();

   PrintFormat("TESTS: %d passed, %d failed", g_pass, g_fail);
}
```

**تست با فایل طلایی:**

```mql5
void Test_CorrelationKnownValues()
{
   // بارگذاری tests/golden/returns_fixture.csv
   // محاسبه همبستگی
   // مقایسه با corr_expected.csv با تلورانس 1e-6
}
```

---

## ۱۱. ده باگ پرتکرار در EAهای چندنمادی

| # | باگ | نشانه | پیشگیری |
|---|---|---|---|
| ۱ | منطق در `OnTick` برای نمادهای دیگر | در تستر هیچ معامله‌ای روی نماد دوم رخ نمی‌دهد | همه منطق در `OnTimer` |
| ۲ | نام هاردکد نماد | کرش در اجرای واقعی، سالم در تستر | `ResolveSymbolName` |
| ۳ | `Close[0]` در محاسبه | نتایج بک‌تست عالی، اجرا فاجعه | فقط `Close[1]` و قبل‌تر |
| ۴ | حالت پر کردن اشتباه | `INVALID_FILL` در هر سفارش | `DetectFillingMode` |
| ۵ | عدم همگام‌سازی رجیستری پس از ری‌استارت | پوزیشن‌های یتیم | بازسازی از `comment`/`magic` |
| ۶ | `Sleep()` در تستر | رفتار متفاوت | `if(!MQL_TESTER)` |
| ۷ | فراموشی `SymbolSelect` | `CopyRates` خالی | انتخاب در `OnInit` |
| ۸ | گرد کردن حجم به بالا | ریسک بیشتر از محاسبه | گرد به پایین + لغو اگر < min |
| ۹ | باز کردن فایل در هر نوشتن لاگ | کندی شدید | هندل ماندگار |
| ۱۰ | نبود بازگشت (rollback) در پوزیشن دوپایه | پوزیشن تک‌پایه ناخواسته | الگوی بخش ۷.۴ |

---

## ۱۲. استانداردهای کد

| قاعده | جزئیات |
|---|---|
| نام‌گذاری کلاس | `C` + PascalCase → `CCorrelationEngine` |
| نام‌گذاری فایل | `CE_` + نام کلاس بدون `C` → `CE_CorrelationEngine.mqh` |
| متغیر عضو | `m_` + camelCase → `m_corrMatrix` |
| پارامتر ورودی | `Inp` + PascalCase → `InpRiskPerTrade` |
| ثابت | `UPPER_SNAKE` → `MAX_RETRY_COUNT` |
| Include guard | `#ifndef CE_X_MQH` |
| خطا | همیشه `res.retcode` را لاگ کن، نه فقط `GetLastError()` |
| حافظه | `new` فقط در `OnInit`؛ `delete` در `OnDeinit` |
| آرایه | `ArrayResize` با اندازه مشخص، نه در حلقه |

---

## ۱۳. کامپایل و استقرار

```
۱. MetaEditor → باز کردن CorrEngine.mq5
۲. Compile (F7) — باید صفر warning و صفر error
۳. کپی خودکار به MQL5/Experts/CorrEngine/
۴. اجرا در تستر با نماد و تایم‌فریم هدف
```

**چک‌لیست پیش از کامپایل:**

- [ ] همه Includeها با مسیر نسبی `<CorrEngine/...>`
- [ ] هیچ `#property strict` تکراری
- [ ] هیچ متغیر استفاده‌نشده
- [ ] همه `input`ها در `group` مناسب
- [ ] `OnInit` همیشه `INIT_SUCCEEDED` یا کد خطای مشخص برمی‌گرداند

---

## ۱۴. معیارهای پذیرش فاز

| # | معیار | آستانه |
|---|---|---|
| `AC6.1` | کامپایل بدون error و warning | صفر / صفر |
| `AC6.2` | EA در تستر ۱ ساله بدون خطای `CRITICAL` اجرا می‌شود | صفر |
| `AC6.3` | تست‌های واحد پاس می‌شوند | ۱۰۰٪ |
| `AC6.4` | لاگ `ce_events.csv` با ۹ ستون تولید می‌شود | بازبینی |
| `AC6.5` | بازسازی رجیستری پس از ری‌استارت درست کار می‌کند | تست دستی |
| `AC6.6` | اجرای دوپایه با rollback کار می‌کند | تست با رد مصنوعی |
| `AC6.7` | فایل اصلی < ۱۵۰ خط | شمارش |
| `AC6.8` | زمان پاسخ `OnTimer` | < ۱۰۰ms |

---

## ۱۵. ریسک‌های این فاز

| ریسک | نشانه | اقدام |
|---|---|---|
| منطق در `OnTick` | ناسازگاری تستر/اجرا | بازبینی کد با چک‌لیست |
| نشت حافظه | مصرف حافظه صعودی | `delete` در `OnDeinit`؛ تست ۲۴ ساعته |
| خطای هم‌ترازی | `NaN` در ماتریس | تست با داده ناقص |
| وابستگی به نام نماد | کرش در بروکر دیگر | `ResolveSymbolName` |
| حجم لاگ | فایل چند گیگابایتی | `LOG_LEVEL` قابل تنظیم |
| عدم تطابق `magic` | پوزیشن یتیم | بازسازی از `comment` |

---

## ۱۶. تعریف «انجام‌شده» (DoD)

- [ ] ساختار ۱۸ فایل Include ایجاد شده
- [ ] `CSymbolContext` با کشف نام و کش داده
- [ ] `CDataFeed` با هم‌ترازی و ساخت ماتریس بازده
- [ ] `CCorrelationEngine` + `CRegimeDetector` + `CClusterEngine`
- [ ] چهار ماژول استراتژی به‌صورت کلاس مستقل
- [ ] `CRiskEngine` با زنجیره ۵ مرحله‌ای سایزینگ
- [ ] `CGovernor` + `CKillSwitch`
- [ ] `CPositionRegistry` با بازسازی از `comment`
- [ ] `CExecution` با retry و rollback دوپایه
- [ ] `CLogger` با ۴ فایل CSV
- [ ] چارچوب تست واحد + ۶ تست پاس‌شده
- [ ] کامپایل بدون warning
- [ ] تست ۱ ساله در تستر بدون خطای بحرانی

---

*فاز بعدی: [`phase-07-validation-and-backtest.md`](phase-07-validation-and-backtest.md)*
