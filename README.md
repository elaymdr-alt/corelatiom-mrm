# Correlation Engine EA — مستندات پروژه

ساخت Expert Advisor حرفه‌ای برای MetaTrader 5 بر پایه ساختار همبستگی در فارکس.

## از کجا شروع کنم؟

1. **[`SANAD-MADAR.md`](SANAD-MADAR.md)** — سند مادر. اول این را بخوانید: کلیات، معماری، ۹ فاز، KPI، ریسک‌ها، تصمیم‌های باز.
2. **[`RESEARCH-EVIDENCE.md`](RESEARCH-EVIDENCE.md)** — پیوست پژوهش. می‌گوید هر فرضیه چه پشتوانه علمی دارد و کدام‌ها فقط حدس‌اند.
3. سپس اسناد فازها را به ترتیب اجرا بخوانید.

## اسناد فازها

| فاز | سند | موضوع | دروازه خروج |
|---|---|---|---|
| ۰ | [`phase-00-scope-and-freeze.md`](phase-00-scope-and-freeze.md) | تثبیت دامنه و تصمیم‌های بنیادین | `G0` |
| ۱ | [`phase-01-concept-research.md`](phase-01-concept-research.md) | اعتبارسنجی آماری فرضیه‌های H1–H5 | `G1` |
| ۲ | [`phase-02-data-infrastructure.md`](phase-02-data-infrastructure.md) | زیرساخت داده و پایپ‌لاین پژوهشی | `G2` |
| ۳ | [`phase-03-correlation-engine.md`](phase-03-correlation-engine.md) | موتور همبستگی، رژیم، خوشه‌بندی | `G2` |
| ۴ | [`phase-04-strategy-models.md`](phase-04-strategy-models.md) | مدل‌های معاملاتی M1–M4 | `G3` |
| ۵ | [`phase-05-risk-engine.md`](phase-05-risk-engine.md) | موتور ریسک، سایزینگ، محافظ سرمایه | `G3` |
| ۶ | [`phase-06-mql5-architecture.md`](phase-06-mql5-architecture.md) | معماری و پیاده‌سازی MQL5 | `G4` |
| ۷ | [`phase-07-validation-and-backtest.md`](phase-07-validation-and-backtest.md) | اعتبارسنجی، WFO، مونت‌کارلو | `G5` |
| ۸ | [`phase-08-deployment-and-ops.md`](phase-08-deployment-and-ops.md) | استقرار، پایش، نگهداری | `G6` |

## چهار ماژول محصول

| ماژول | نام | کارکرد |
|---|---|---|
| `M1` | `ExposureGuard` | جلوگیری از ریسک مضاعف پنهان (مواجهه ارزی و خوشه‌ای) |
| `M2` | `SMTDivergence` | سیگنال از واگرایی دارایی‌های همبسته |
| `M3` | `PairsMeanReversion` | معامله بازگشت به میانگین اسپرد (دوپایه) |
| `M4` | `LeadLag` | بهره‌برداری از رابطه پیشرو–پیرو |

## قواعد کلیدی پروژه

- **هیچ کدی پیش از اعتبارسنجی آماری نوشته نمی‌شود.** (فاز ۱ دروازه اجباری است)
- **هیچ فازی بدون عبور از دروازه کیفیت خودش شروع نمی‌شود.**
- **همبستگی روی بازده محاسبه می‌شود، نه قیمت.**
- **همبستگی در همان تایم‌فریمی بررسی می‌شود که معامله می‌شود.**
- **ریسک در سطح سبد کنترل می‌شود، نه در سطح معامله.**

## وضعیت

| مورد | مقدار |
|---|---|
| نسخه مستندات | `1.2.0` |
| تاریخ | 2026-10-27 |
| فاز جاری | فاز ۱ بسته‌شده · `G2` بسته · دامنه به `M1` کاهش یافت (`CR-001`) |
| دیتاست | `0.1.0` — ۴ پنل (`D1`, `H1`, `H4`, `M15`) × ۹ نماد |
| تعداد اسناد | ۱۱ (سند مادر + پیوست پژوهش + ۹ فاز) |
| مراجع تأییدشده | ۱۸ (با DOI یا نشانی رسمی) |

## گزارش‌های اجرا

| گزارش | موضوع |
|---|---|
| [`reports/phase-00/g0-scope-freeze.md`](reports/phase-00/g0-scope-freeze.md) | بستن تصمیم‌های `D1`–`D7`، محیط، یافته‌های داده |
| [`reports/phase-02/g2-dataset-freeze.md`](reports/phase-02/g2-dataset-freeze.md) | تثبیت دیتاست، بازتولیدپذیری هش، `G2` |
| [`reports/phase-01/01-correlation-atlas.md`](reports/phase-01/01-correlation-atlas.md) | اطلس همبستگی سه تایم‌فریم |
| [`reports/phase-01/02-stability-report.md`](reports/phase-01/02-stability-report.md) | پایداری `ρ` برای همه جفت‌ها |
| [`reports/phase-01/03-cointegration-report.md`](reports/phase-01/03-cointegration-report.md) | `H3`: هم‌انباشتگی، نیمه‌عمر، Hurst، روند زمانی |
| [`reports/phase-01/05-leadlag-report.md`](reports/phase-01/05-leadlag-report.md) | `H4`: پیشرو–پیرو با فیلترهای `R-03` |
| [`reports/phase-01/07-h5-risk-adjustment.md`](reports/phase-01/07-h5-risk-adjustment.md) | `H5`: تعدیل ریسک با همبستگی + کنترل تصادفی |
| [`reports/phase-03/r02-ewma-vs-dcc.md`](reports/phase-03/r02-ewma-vs-dcc.md) | `R-02`: مقایسه اندازه‌گیری‌شده `EWMA` با `DCC` |
| [`reports/phase-05/g3-risk-verification.md`](reports/phase-05/g3-risk-verification.md) | `G3`: ۱۰۰۰ سناریوی سایزینگ، صفر نقض سقف |
| [`reports/phase-06/mql5-port-status.md`](reports/phase-06/mql5-port-status.md) | پورت MQL5 هسته ریسک: ۲۰۰/۲۰۰ تطابق عددی، اختلاف صفر |
| [`reports/phase-01/06-verdict.md`](reports/phase-01/06-verdict.md) | حکم `H1`–`H5` و وضعیت `G1` |
| [`reports/CR-001-scope-revision.md`](reports/CR-001-scope-revision.md) | کاهش دامنه نسخه ۱ به `M1` |
| [`research/data/_meta/qa_report.md`](research/data/_meta/qa_report.md) | کیفیت داده هر نماد |

## ترتیب پیشنهادی پیاده‌سازی ماژول‌ها

بر پایه قدرت شاهد علمی (نه جذابیت شهودی) — به [`RESEARCH-EVIDENCE.md`](RESEARCH-EVIDENCE.md) §۱۰ مراجعه کنید:

```
M1 (ExposureGuard)  →  M3 (PairsMR)  →  M4 (LeadLag)  →  M2 (SMT)
   شاهد سطح A           شاهد A با اخطار    شاهد B مشکوک     شاهد D
```
