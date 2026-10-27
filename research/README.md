# لایه پژوهشی (Python) — Correlation Engine EA

این پوشه، محیط **آفلاین پژوهش** است و هیچ‌گاه در زمان اجرا به EA متصل نمی‌شود
(قاعده `T0.5` در سند فاز ۰). داده‌ای که EA در لایو می‌بیند، از ترمینال MT5 می‌آید؛
همین ترمینال منبع داده پژوهش هم هست تا کالیبراسیون و اجرا روی یک داده انجام شود.

## نصب

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
```

## اجرا

```bash
# زنجیره کامل فاز ۲
python research/scripts/run_pipeline.py --all

# فقط یک بخش
python research/scripts/run_pipeline.py --steps align qa panel

# آزمون H1 (فاز ۱)
python research/scripts/phase1_h1.py --timeframes D1 H1 M15 --window 200
```

پیش‌نیاز: ترمینال MT5 باز و لاگین باشد. مسیر ترمینال در `config/pipeline.json` است.

## ساختار داده

```
research/data/
├── 1-raw/{SYMBOL}/{TF}.parquet        ← خام، فقط افزودنی
├── 2-staging/{SYMBOL}_{TF}_clean.parquet
├── 3-curated/panel_{TF}.parquet       ← هم‌تراز، ورودی همه تحلیل‌ها
└── _meta/{manifest.json, qa_report.md, fetch_log.jsonl}
```

## قواعد غیرقابل نقض

- `bfill` ممنوع است (نشت اطلاعات از آینده). آزمون `test_panel_has_no_bfill_behaviour` نگهبان این قاعده است.
- هر گزارش باید `dataset_version` و هش پنل را ذکر کند.
- بازه `Test` تا فاز ۷ باز نمی‌شود؛ `phase1_h1.py` بدون `--allow-test` آن را نمی‌خواند.
