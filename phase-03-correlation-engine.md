# فاز ۳ — موتور همبستگی، تشخیص رژیم و خوشه‌بندی

| شناسه | فاز | نسخه سند | تاریخ | وضعیت | سند مادر |
|---|---|---|---|---|---|
| `PHS-003` | فاز ۳ از ۸ | `1.0.0` | 2026-10-26 | آماده اجرا | [`SANAD-MADAR.md`](SANAD-MADAR.md) |

**هدف یک‌خطی:** ساخت قلب سیستم — یک موتور که در هر لحظه پاسخ می‌دهد: «همبستگی بین این نمادها چقدر است، چقدر قابل اتکاست، و بازار در چه رژیمی است؟»

**دروازه خروج:** `G2` — خروجی پایتون و MQL5 روی داده یکسان، با اختلاف < `1e-6` منطبق باشند.

**پیش‌نیاز:** فاز ۲ (دیتاست) + فاز ۱ (تأیید H1).

---

## ۱. سه سؤالی که این موتور پاسخ می‌دهد

| سؤال | مؤلفه | خروجی |
|---|---|---|
| همبستگی چقدر است؟ | `CorrelationCalculator` | ماتریس `N×N` |
| آیا می‌توان به آن اعتماد کرد؟ | `RegimeDetector` | امتیاز پایداری `[0,1]` + برچسب رژیم |
| کدام نمادها یک گروه‌اند؟ | `ClusterEngine` | برچسب خوشه برای هر نماد |

---

## ۲. `CorrelationCalculator` — محاسبه همبستگی

### ۲.۱ ورودی و خروجی

```
ورودی : ماتریس بازده R  (T × N)   ← T کندل، N نماد
خروجی : ماتریس همبستگی C (N × N)  ← متقارن، قطر = ۱
```

### ۲.۲ روش پایه: پیرسون غلتان روی بازده لگاریتمی

```
r_i,t = ln( Close_i,t / Close_i,t-1 )
```

```
C_ij = Σ(r_i - r̄_i)(r_j - r̄_j) / sqrt( Σ(r_i - r̄_i)² · Σ(r_j - r̄_j)² )
```

**قواعد اجباری:**
1. فقط کندل **بسته‌شده**. `Close[0]` (کندل جاری) ممنوع.
2. حداقل `min_periods = 0.8 × W` برای جلوگیری از محاسبه روی نمونه ناکافی.
3. اگر `σ_i = 0` (سری ثابت، مثلاً نماد متوقف) → `C_ij = NaN` و نماد از تحلیل حذف شود.

### ۲.۳ روش‌های تکمیلی

| روش | فرمول / روش | چه زمانی استفاده شود |
|---|---|---|
| **پیرسون** | بالا | پیش‌فرض |
| **اسپیرمن** | همبستگی رتبه‌ای | وقتی نقطه پرت وجود دارد (کندل خبری) |
| **کندال** | `(C - D) / (n(n-1)/2)` | نمونه کوچک، رابطه غیرخطی یکنوا |
| **EWMA** | `σ²_t = λσ²_{t-1} + (1-λ)r²_t` سپس همبستگی وزنی | واکنش سریع‌تر به تغییر رژیم |
| **DCC-GARCH** | مدل شرطی پویا | تحلیل آفلاین در پایتون (نه در EA) |

**پارامتر `λ` در EWMA:**

| افق | `λ` پیشنهادی |
|---|---|
| روزانه (RiskMetrics) | ۰٫۹۴ |
| ساعتی | ۰٫۹۷ |
| ۱۵ دقیقه | ۰٫۹۸ |

### ۲.۴ انتخاب پنجره — تصمیم کلیدی

| پنجره `W` | مزیت | عیب | کاربرد |
|---|---|---|---|
| ۵۰ | واکنش سریع | ناپایدار، نویزی | هشدار زودهنگام |
| ۱۰۰ | تعادل | — | **پیش‌فرض M15** |
| ۲۰۰ | پایدار | کند در چرخش رژیم | مرجع تصمیم |
| ۵۰۰ | بسیار پایدار | ممکن است رژیم قدیمی را نشان دهد | پایش بلندمدت |

**راهبرد پیشنهادی: دو پنجره هم‌زمان**

```
ρ_fast = ρ(W = 100)     ← برای تشخیص چرخش
ρ_slow = ρ(W = 500)     ← برای مرجع
اگر |ρ_fast - ρ_slow| > 0.35  →  هشدار «رژیم در حال تغییر»
```

این تفاضل، ساده‌ترین و مؤثرترین شاخص ناپایداری همبستگی است.

### ۲.۵ محاسبه `β` (نسبت پوشش) برای جفت‌ها

برای ماژول M3 (بازگشت به میانگین) به نسبت پوشش نیاز است:

```
β = Cov(r_A, r_B) / Var(r_B)
```

**در پایتون:**
```python
beta = np.cov(r_A, r_B)[0,1] / np.var(r_B, ddof=1)
```

**در MQL5:** با استفاده از `matrix.LstSq()` (حل حداقل مربعات) یا مستقیماً `Cov` و `Var`:

```mql5
// روش ۱: مستقیم
double cov = 0, varB = 0;
// ... محاسبه دستی یا با vector
vector va, vb;
double beta = va.Cov(vb)[0][1] / vb.Var();

// روش ۲: حداقل مربعات (توصیه‌شده برای پایداری عددی)
matrix X;  // T×1
X.Col(vb, 0);
vector coef = X.LstSq(va);   // coef[0] = beta
```

> **نکته:** `LstSq` از نظر عددی پایدارتر از فرمول بسته است، خصوصاً وقتی `Var(B)` کوچک باشد.

### ۲.۶ پیاده‌سازی در MQL5 — کارایی

**مسئله:** محاسبه ماتریس ۹×۹ روی ۵۰۰ کندل در هر تیک = ۹ × ۵۰۰ = ۴٬۵۰۰ عملیات فقط برای خواندن، به‌علاوه ساخت ماتریس. در `M1` با ۱۰۰ تیک در ثانیه، غیرقابل قبول.

**راه‌حل: معماری سه‌لایه کش**

| لایه | چه چیزی کش می‌شود | زمان بازسازی |
|---|---|---|
| L1: داده خام | آرایه `Close` هر نماد | فقط وقتی کندل جدید بسته شود |
| L2: بازده | ماتریس بازده `R` | با هر کندل جدید (افزودن یک ردیف) |
| L3: ماتریس همبستگی | `C` | هر `recalc_interval_sec` ثانیه (پیش‌فرض ۶۰) یا با کندل جدید |

**ساختار داده: بافر حلقه‌ای (Ring Buffer)**

```mql5
class CReturnBuffer
{
private:
   matrix  m_data;        // T × N
   int     m_head;        // اندیس نوشتن بعدی
   int     m_size;        // ظرفیت
   int     m_count;       // تعداد معتبر
public:
   bool     Init(int capacity, int symbols);
   void     Push(const vector &row);   // O(N)
   matrix   GetMatrix();               // O(T·N) — فقط هنگام نیاز
};
```

**الگوریتم به‌روزرسانی:**

```
OnTick:
   if (NewBar(symbol)) → push new returns row → mark dirty
OnTimer(60s):
   if (dirty) → rebuild correlation matrix → run regime detection → evaluate strategies
```

> **اصل:** منطق معاملاتی هرگز در `OnTick` اجرا نمی‌شود. `OnTick` فقط داده را به‌روز می‌کند. کل چرخه تصمیم در `OnTimer` اجرا می‌شود. این کار هم بار محاسباتی را کنترل می‌کند و هم رفتار را در بک‌تست و اجرا یکسان نگه می‌دارد.

### ۲.۷ کد مرجع پایتون

```python
# research/corr_engine/correlation.py
import numpy as np
import pandas as pd

def log_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return np.log(prices / prices.shift(1)).dropna(how="all")

def rolling_corr(returns: pd.DataFrame, window: int, min_periods: int | None = None) -> pd.DataFrame:
    """همبستگی غلتان هر جفت؛ خروجی: DataFrame با MultiIndex (time, pair)."""
    mp = min_periods or int(window * 0.8)
    return returns.rolling(window, min_periods=mp).corr()

def corr_matrix(returns: pd.DataFrame, window: int) -> pd.DataFrame:
    """ماتریس همبستگی لحظه آخر."""
    tail = returns.tail(window).dropna(axis=1, how="any")
    return tail.corr(method="pearson")

def ewm_corr(r_a: pd.Series, r_b: pd.Series, lam: float = 0.97) -> pd.Series:
    """همبستگی EWMA (RiskMetrics)."""
    cov = r_a.ewm(alpha=1-lam, adjust=False).cov(r_b)
    va  = r_a.ewm(alpha=1-lam, adjust=False).var()
    vb  = r_b.ewm(alpha=1-lam, adjust=False).var()
    return cov / np.sqrt(va * vb)

def stability_score(rho_series: pd.Series) -> float:
    """امتیاز پایداری ۰..۱ — هرچه std کمتر، پایدارتر."""
    std = rho_series.std()
    return float(np.clip(1.0 - std / 0.30, 0.0, 1.0))
```

---

## ۳. `RegimeDetector` — تشخیص قابل‌اتکا بودن

### ۳.۱ چهار سنجه رژیم

| شناسه | سنجه | فرمول | تفسیر |
|---|---|---|---|
| `RG1` | امتیاز پایداری | `1 - clip(std(ρ_t)/0.30, 0, 1)` | ۱ = کاملاً پایدار |
| `RG2` | شکست همبستگی | `|ρ_fast - ρ_slow|` | > ۰٫۳۵ = هشدار |
| `RG3` | پراکندگی بازار | `mean(|ρ_ij|)` برای همه جفت‌ها | بالا = بازار یکپارچه (Risk-On/Off) |
| `RG4` | تغییر رژیم CUSUM | `S_t = max(0, S_{t-1} + (ρ_t - μ - k))` | عبور از آستانه `h` = نقطه تغییر |

### ۳.۲ برچسب‌گذاری رژیم

```
اگر RG2 > 0.35              →  REGIME_UNSTABLE   (عدم اقدام / کاهش ریسک)
اگر RG3 > 0.55              →  REGIME_CORRELATED (بازار یکپارچه، ریسک خوشه‌ای بالا)
اگر RG3 < 0.25              →  REGIME_DISPERSED  (بازار پراکنده، فرصت تنوع)
در غیر این صورت            →  REGIME_NORMAL
```

**قاعده اجرایی:** در `REGIME_UNSTABLE`، ماژول‌های M2/M3/M4 غیرفعال می‌شوند اما M1 (محافظ ریسک) همیشه فعال است.

### ۳.۳ چرا `RG3` مهم است

`RG3` (میانگین قدر مطلق همه همبستگی‌ها) یک شاخص ساده اما قدرتمند است:

- `RG3` بالا → همه ارزها با هم حرکت می‌کنند → تنوع بی‌اثر است → **ریسک واقعی سبد چند برابر ریسک اسمی است**
- `RG3` پایین → هر نماد مستقل حرکت می‌کند → تنوع کار می‌کند → می‌توان ریسک بیشتری گرفت

این عدد مستقیماً به `RiskEngine` فاز ۵ تغذیه می‌شود.

### ۳.۴ کد مرجع

```python
# research/corr_engine/regime.py
import numpy as np
import pandas as pd
from enum import Enum

class Regime(Enum):
    NORMAL     = "NORMAL"
    UNSTABLE   = "UNSTABLE"
    CORRELATED = "CORRELATED"
    DISPERSED  = "DISPERSED"

def market_dispersion(corr: pd.DataFrame) -> float:
    """میانگین قدر مطلق همبستگی‌های غیرقطری."""
    m = corr.values
    n = m.shape[0]
    if n < 2:
        return 0.0
    iu = np.triu_indices(n, k=1)
    return float(np.nanmean(np.abs(m[iu])))

def cusum_change_point(series: pd.Series, k: float = 0.5, h: float = 5.0) -> pd.Series:
    """CUSUM دوطرفه برای تشخیص نقطه تغییر میانگین."""
    mu = series.mean()
    s_pos = np.zeros(len(series)); s_neg = np.zeros(len(series))
    for i in range(1, len(series)):
        d = series.iloc[i] - mu
        s_pos[i] = max(0.0, s_pos[i-1] + d - k * series.std())
        s_neg[i] = min(0.0, s_neg[i-1] + d + k * series.std())
    return pd.Series(s_pos + s_neg, index=series.index)

def classify(score_stability: float, breakdown: float, dispersion: float) -> Regime:
    if breakdown > 0.35:      return Regime.UNSTABLE
    if dispersion > 0.55:     return Regime.CORRELATED
    if dispersion < 0.25:     return Regime.DISPERSED
    return Regime.NORMAL
```

---

## ۴. `ClusterEngine` — خوشه‌بندی همبستگی

### ۴.۱ چرا خوشه‌بندی لازم است

با ۹ نماد، ۳۶ جفت وجود دارد. کنترل دستی همه غیرممکن است. خوشه‌بندی، نمادها را به گروه‌هایی تقسیم می‌کند که **درون گروه همبستگی بالا** و **بین گروه‌ها همبستگی پایین** دارند. سپس ریسک در سطح «خوشه» کنترل می‌شود، نه در سطح «جفت».

### ۴.۲ تبدیل همبستگی به فاصله

همبستگی یک «شباهت» است، نه «فاصله». برای خوشه‌بندی باید تبدیل شود:

```
d_ij = sqrt( 2 · (1 - ρ_ij) )
```

| ρ | d | تفسیر |
|---|---|---|
| `+1.0` | `0.00` | یکسان |
| `+0.5` | `1.00` | نسبتاً نزدیک |
| `0.0` | `1.41` | مستقل |
| `-0.5` | `1.73` | دور |
| `-1.0` | `2.00` | متضاد کامل |

این تبدیل، فاصله اقلیدسی معتبر می‌سازد (شرط مثلث را ارضا می‌کند) و اجازه می‌دهد از الگوریتم‌های استاندارد خوشه‌بندی استفاده شود.

### ۴.۳ الگوریتم

**پایتون (فاز پژوهشی):**
```python
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform

d = np.sqrt(2 * (1 - corr.values))
np.fill_diagonal(d, 0)
condensed = squareform(d, checks=False)
Z = linkage(condensed, method="average")
labels = fcluster(Z, t=0.8, criterion="distance")   # آستانه فاصله
```

**MQL5 (فاز اجرا):** چون `scipy` در MQL5 نیست، از الگوریتم **Union-Find ساده** استفاده می‌شود:

```
۱. همه جفت‌های با |ρ| ≥ threshold را در لیست «یال» قرار بده
۲. یال‌ها را بر اساس |ρ| نزولی مرتب کن
۳. با Union-Find، نمادها را به هم متصل کن
۴. هر مؤلفه همبند = یک خوشه
```

این روش `O(N² log N)` است و برای `N = 20` در چند میکروثانیه اجرا می‌شود — بسیار سریع‌تر از پیاده‌سازی سلسله‌مراتبی در MQL5.

> **نکته طراحی:** نتیجه Union-Find با `average linkage` یکسان نیست، اما برای هدف ما (گروه‌بندی برای کنترل ریسک) کافی و حتی محافظه‌کارانه‌تر است.

### ۴.۴ خوشه‌های مورد انتظار در فارکس

| خوشه | نمادها | منطق اقتصادی |
|---|---|---|
| بلوک دلار | `EURUSD`, `GBPUSD`, `AUDUSD`, `NZDUSD` | همه «دلار در مخرج» |
| آینه دلار | `USDCHF`, `USDCAD` | «دلار در صورت» — معکوس بلوک اول |
| بلوک ین | `USDJPY`, `EURJPY` | حساس به نرخ بهره ژاپن |
| فلزات | `XAUUSD` | رژیم وابسته |

**نتیجه عملی:** پوزیشن هم‌زمان Long روی `EURUSD` + `GBPUSD` + `AUDUSD` = یک پوزیشن سه‌برابر، نه سه پوزیشن مستقل. `ClusterEngine` این را تشخیص می‌دهد و `RiskEngine` جلوی آن را می‌گیرد.

---

## ۵. رابط برنامه‌نویسی (API) نهایی

### ۵.۱ نسخه پایتون

```python
class CorrelationEngine:
    def __init__(self, symbols: list[str], window: int = 100, method: str = "pearson"):
        ...
    def update(self, closes: pd.DataFrame) -> None:
        """افزودن کندل جدید به بافر."""
    def matrix(self) -> pd.DataFrame:
        """ماتریس همبستگی N×N."""
    def pair(self, a: str, b: str) -> float:
        """همبستگی یک جفت."""
    def beta(self, a: str, b: str) -> float:
        """نسبت پوشش."""
    def regime(self) -> dict:
        """{"label": Regime, "stability": float, "breakdown": float, "dispersion": float}"""
    def clusters(self, threshold: float = 0.7) -> dict[str, int]:
        """نقشه نماد → شماره خوشه."""
    def export_state(self, path: str) -> None:
        """ذخیره وضعیت برای بازتولید."""
```

### ۵.۲ نسخه MQL5 (آینه دقیق API)

```mql5
class CCorrelationEngine
{
public:
   bool     Init(const string &symbols[], int window, ENUM_CORR_METHOD method);
   void     OnNewBar(const string &symbol);
   bool     Rebuild();                              // بازسازی ماتریس
   double   Corr(const string a, const string b);
   double   Beta(const string a, const string b);
   bool     GetMatrix(matrix &out);
   RegimeInfo GetRegime();
   bool     GetClusters(int &labels[]);
private:
   string   m_symbols[];
   matrix   m_returns;      // T × N
   matrix   m_corr;         // N × N
   int      m_window;
   bool     m_dirty;
};
```

**قاعده:** امضای متدها در پایتون و MQL5 باید یکسان باشد تا انتقال منطق بدون بازنویسی ممکن شود.

---

## ۶. آزمون تطابق (Golden File Testing)

**مسئله:** چگونه مطمئن شویم MQL5 همان چیزی را محاسبه می‌کند که پایتون محاسبه کرد؟

**راه‌حل: فایل طلایی**

```
۱. پایتون: روی دیتاست ثابت، ماتریس همبستگی را محاسبه و در tests/golden/corr_expected.csv ذخیره کن
۲. MQL5: همان دیتاست را بارگذاری کن، محاسبه کن، در corr_actual.csv ذخیره کن
۳. مقایسه: max|C_expected - C_actual| < 1e-6
```

**نمونه فایل آزمون:**

```csv
symbol_a,symbol_b,window,corr_expected
EURUSD,GBPUSD,100,0.842137
EURUSD,USDCHF,100,-0.913402
AUDUSD,NZDUSD,100,0.871203
```

> **چرا `1e-6` و نه صفر؟** تفاوت در ترتیب جمع اعشار و دقت `double` طبیعی است. اختلاف بزرگ‌تر از `1e-6` نشانه باگ منطقی است (مثلاً استفاده از `Close[0]` یا پنجره اشتباه).

---

## ۷. بهینه‌سازی عملکرد

| بهینه‌سازی | اثر |
|---|---|
| ذخیره ماتریس بازده به‌صورت ستونی (column-major) | دسترسی بهتر به سری هر نماد |
| محاسبه فقط نیمه بالای ماتریس | ۵۰٪ صرفه‌جویی |
| `CorrCoef()` بومی MQL5 به‌جای حلقه دستی | ۱۰–۵۰ برابر سریع‌تر |
| بازسازی فقط در کندل جدید | کاهش بار از O(تیک) به O(کندل) |
| کش `vector` به‌جای آرایه `double[]` | استفاده از SIMD داخلی |

**استفاده از تابع بومی MQL5:**

```mql5
// ماتریس بازده: سطر = زمان، ستون = نماد
matrix R = GetReturnsMatrix();   // T × N
matrix C = R.CorrCoef();         // N × N  ← بومی و سریع
```

---

## ۸. معیارهای پذیرش فاز

| # | معیار | آستانه |
|---|---|---|
| `AC3.1` | ماتریس همبستگی پایتون و MQL5 منطبق | `max diff < 1e-6` |
| `AC3.2` | زمان بازسازی ماتریس ۹×۹ روی ۵۰۰ کندل در MQL5 | < ۵۰ms |
| `AC3.3` | `RegimeDetector` چهار برچسب را روی داده تاریخی تولید می‌کند | هر برچسب حداقل ۵٪ زمان |
| `AC3.4` | `ClusterEngine` خوشه‌های منطقی تولید می‌کند | بلوک دلار در یک خوشه |
| `AC3.5` | هیچ `NaN` در خروجی برای نمادهای معتبر | صفر |
| `AC3.6` | رفتار با نماد متوقف (سری ثابت) بدون کرش | تست واحد |
| `AC3.7` | پوشش تست واحد | > ۸۰٪ |

---

## ۹. ریسک‌های این فاز

| ریسک | نشانه | اقدام |
|---|---|---|
| اختلاف محاسباتی پایتون/MQL5 | `diff > 1e-6` | بررسی پنجره، `ddof`، و ترتیب بازده |
| همبستگی روی داده ناهم‌تراز | اعداد غیرمنطقی | بازگشت به فاز ۲ و بازبینی `align.py` |
| ناپایداری `β` | `β` منفی یا بزرگ‌تر از ۵ | مهاجرت به فیلتر کالمن در فاز ۴ |
| خوشه‌بندی ناپایدار | تغییر خوشه در هر کندل | افزایش پنجره یا افزودن هیسترزیس (تغییر فقط با تأیید ۳ کندل) |
| بار محاسباتی در تیک | تأخیر در اجرا | اجرای چرخه تصمیم در `OnTimer` |

---

## ۱۰. تعریف «انجام‌شده» (DoD)

- [ ] `correlation.py` با ۵ روش محاسبه
- [ ] `regime.py` با ۴ سنجه و ۴ برچسب
- [ ] `clustering.py` با Union-Find و سلسله‌مراتبی
- [ ] API پایتون مستند شده
- [ ] معادل MQL5 با API یکسان پیاده‌سازی شده
- [ ] فایل طلایی تولید و آزمون تطابق پاس شده
- [ ] آزمون عملکرد: < ۵۰ms برای ۹×۹
- [ ] نمودار ماتریس همبستگی (Heatmap) برای ۴ تایم‌فریم تولید شده
- [ ] نمودار سری زمانی `ρ` برای ۵ جفت کلیدی تولید شده
- [ ] سند مشخصات پورت MQL5 نوشته شده

---

*فاز بعدی: [`phase-04-strategy-models.md`](phase-04-strategy-models.md)*
