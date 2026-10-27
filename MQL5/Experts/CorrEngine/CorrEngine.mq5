//+------------------------------------------------------------------+
//|                                                    CorrEngine.mq5|
//|  Correlation Engine EA - risk assistant (M1 only, per CR-001)     |
//|                                                                  |
//|  This slice wires the verified core to the live book: it measures |
//|  currency exposure, cluster risk and portfolio heat every closed  |
//|  H1 bar and reports them. It does NOT send orders yet.            |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, Expert Bot Core"
#property link      "https://github.com/expert-bot/core/expert-bot-coreltion"
#property version   "1.30"
#property description "Correlation Engine - exposure guard for a multi-symbol book"

#include <CorrEngine/CE_Defines.mqh>
#include <CorrEngine/CE_RiskCore.mqh>
#include <CorrEngine/CE_Governor.mqh>
#include <CorrEngine/CE_Correlation.mqh>
#include <CorrEngine/CE_PositionRegistry.mqh>

input string InpSymbols                = "EURUSD,GBPUSD,AUDUSD,NZDUSD,USDCHF,USDCAD,USDJPY,EURJPY,XAUUSD";
input double InpRiskPerTradePct        = 0.5;
input double InpMaxClusterRiskPct      = 1.0;
input double InpMaxCurrencyExposurePct = 150.0;
input double InpMaxPortfolioHeatPct    = 2.0;
input double InpMarginBufferPct        = 0.30;
input double InpEwmaLambda             = 0.99;   // measured in R-02 for daily bars
input int    InpCorrBars               = 200;
input double InpClusterThreshold       = 0.6;
input bool   InpVerbose                = true;
input string InpLogFile                = "corr_engine_risk.csv";

CCRiskCore          g_risk;
CCGovernor          g_governor;
CCCorrelation       g_corr;
CCPositionRegistry  g_registry;

string   g_symbols[];
CESymbolSpec g_specs[];
int      g_count = 0;
datetime g_last_bar = 0;
int      g_breach_bars = 0;

//+------------------------------------------------------------------+
//| Account-currency conversion for one currency.                     |
//| Direct pair first (EURUSD for EUR), then the inverse (USDCAD for  |
//| CAD). Returns 0 when no route exists, which the caller must treat |
//| as a hard error rather than silently assuming 1.0.                |
//+------------------------------------------------------------------+
double RateToAccount(const string currency)
{
   string account = AccountInfoString(ACCOUNT_CURRENCY);
   if(currency == account)
      return 1.0;

   string direct = currency + account;
   if(SymbolSelect(direct, true))
   {
      double bid = SymbolInfoDouble(direct, SYMBOL_BID);
      if(bid > 0.0)
         return bid;
   }
   string inverse = account + currency;
   if(SymbolSelect(inverse, true))
   {
      double bid = SymbolInfoDouble(inverse, SYMBOL_BID);
      if(bid > 0.0)
         return 1.0 / bid;
   }
   return 0.0;
}

//+------------------------------------------------------------------+
bool IsNewBar(void)
{
   datetime times[];
   if(CopyTime(_Symbol, PERIOD_H1, 0, 1, times) != 1)
      return false;
   if(times[0] == g_last_bar)
      return false;
   g_last_bar = times[0];
   return true;
}

//+------------------------------------------------------------------+
//| Align a symbol's closes to the reference bar times.               |
//+------------------------------------------------------------------+
bool AlignedCloses(const string symbol, const datetime &reference[], double &out[])
{
   int n = ArraySize(reference);
   ArrayResize(out, n);
   ArrayInitialize(out, 0.0);

   datetime times[];
   double   closes[];
   int available = CopyTime(symbol, PERIOD_H1, 0, n, times);
   if(available <= 0)
      return false;
   if(CopyClose(symbol, PERIOD_H1, 0, available, closes) != available)
      return false;

   int j = 0;
   for(int i = 0; i < n; i++)
   {
      while(j < available && times[j] < reference[i])
         j++;
      if(j >= available)
         return false;
      if(times[j] != reference[i])
         return false;
      out[i] = closes[j];
   }
   return true;
}

//+------------------------------------------------------------------+
//| Build the returns panel; a missing bar fails the whole panel.     |
//+------------------------------------------------------------------+
bool BuildReturns(double &returns[], int &n_bars, int &n_syms)
{
   n_syms = g_count;
   datetime reference[];
   if(CopyTime(g_symbols[0], PERIOD_H1, 0, InpCorrBars, reference) != InpCorrBars)
      return false;
   n_bars = InpCorrBars - 1;
   ArrayResize(returns, n_bars * n_syms);

   for(int s = 0; s < n_syms; s++)
   {
      double closes[];
      if(!AlignedCloses(g_symbols[s], reference, closes))
         return false;
      for(int t = 1; t < InpCorrBars; t++)
      {
         double previous = closes[t - 1];
         returns[(t - 1) * n_syms + s] = (previous > 0.0) ? MathLog(closes[t] / previous) : 0.0;
      }
   }
   return true;
}

//+------------------------------------------------------------------+
//| One evaluation pass: refresh the book, measure, report.           |
//+------------------------------------------------------------------+
void Evaluate(void)
{
   CEPosition positions[];
   string   position_symbols[];
   int count = g_registry.Refresh(positions, position_symbols, 64);

   //--- correlation -> clusters
   double returns[];
   int n_bars = 0, n_syms = 0;
   double corr_matrix[];
   int labels[];
   bool have_clusters = false;

   if(BuildReturns(returns, n_bars, n_syms))
   {
      g_corr.EwmaMatrix(returns, n_bars, n_syms, InpEwmaLambda, corr_matrix);
      g_corr.ClusterByThreshold(corr_matrix, n_syms, InpClusterThreshold, labels);
      have_clusters = true;
   }

   //--- stamp the cluster on every position (locked once, never drifts)
   for(int i = 0; i < count; i++)
   {
      ulong ticket = PositionGetTicket(i);
      int fallback = 0;
      if(have_clusters)
      {
         for(int s = 0; s < n_syms; s++)
            if(g_symbols[s] == positions[i].symbol)
               fallback = labels[s];
      }
      positions[i].cluster = g_registry.ClusterOf(ticket, fallback);
      g_registry.LockCluster(ticket, positions[i].cluster);
   }

   //--- prices and rates for the risk core
   string ccy_names[];
   double ccy_rates[];
   for(int s = 0; s < g_count; s++)
   {
      string needed[2];
      needed[0] = g_specs[s].base;
      needed[1] = g_specs[s].quote;
      for(int k = 0; k < 2; k++)
      {
         bool exists = false;
         for(int c = 0; c < ArraySize(ccy_names); c++)
            if(ccy_names[c] == needed[k])
               exists = true;
         if(exists)
            continue;
         int size = ArraySize(ccy_names);
         ArrayResize(ccy_names, size + 1);
         ArrayResize(ccy_rates, size + 1);
         ccy_names[size] = needed[k];
         ccy_rates[size] = RateToAccount(needed[k]);
      }
   }

   string symbol_names[];
   double prices[];
   ArrayResize(symbol_names, g_count);
   ArrayResize(prices, g_count);
   for(int s = 0; s < g_count; s++)
   {
      symbol_names[s] = g_symbols[s];
      prices[s] = SymbolInfoDouble(g_symbols[s], SYMBOL_BID);
   }

   //--- measure
   string exposure_names[];
   double exposure_values[];
   g_risk.CurrencyExposure(positions, ccy_names, ccy_rates, symbol_names, prices, exposure_names, exposure_values);

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double heat = 0.0;
   for(int i = 0; i < count; i++)
      heat += g_risk.PositionRisk(positions[i], ccy_names, ccy_rates);

   double worst_exposure = 0.0;
   string worst_currency = "-";
   for(int c = 0; c < ArraySize(exposure_names); c++)
   {
      double pct = MathAbs(exposure_values[c]) / equity * 100.0;
      if(pct > worst_exposure)
      {
         worst_exposure = pct;
         worst_currency = exposure_names[c];
      }
   }

   double heat_pct = heat / equity * 100.0;
   bool breached = (worst_exposure > InpMaxCurrencyExposurePct) || (heat_pct > InpMaxPortfolioHeatPct);
   g_breach_bars = breached ? g_breach_bars + 1 : 0;

   if(InpVerbose)
      PrintFormat("book=%d | exposure %.1f%% (%s) | heat %.2f%% | clusters=%s",
                  count, worst_exposure, worst_currency, heat_pct,
                  have_clusters ? "ok" : "n/a");

   if(breached)
      PrintFormat("WARNING: cap breached (%d consecutive bars) — exposure %.1f%% / heat %.2f%%",
                  g_breach_bars, worst_exposure, heat_pct);

   //--- structured log for post-hoc analysis (phase-05 §8)
   int handle = FileOpen(InpLogFile, FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(handle != INVALID_HANDLE)
   {
      if(FileSize(handle) == 0)
         FileWrite(handle, "timestamp_utc", "equity", "book", "max_exposure_pct", "worst_currency",
                   "heat_pct", "clusters_ok", "breached", "breach_bars");
      FileSeek(handle, 0, SEEK_END);
      FileWrite(handle, TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES),
                DoubleToString(equity, 2), IntegerToString(count),
                DoubleToString(worst_exposure, 2), worst_currency,
                DoubleToString(heat_pct, 3), have_clusters ? "1" : "0",
                breached ? "1" : "0", IntegerToString(g_breach_bars));
      FileClose(handle);
   }
}

//+------------------------------------------------------------------+
int OnInit()
{
   CERiskParams params;
   params.risk_per_trade_pct        = InpRiskPerTradePct;
   params.max_cluster_risk_pct      = InpMaxClusterRiskPct;
   params.max_currency_exposure_pct = InpMaxCurrencyExposurePct;
   params.max_portfolio_heat_pct    = InpMaxPortfolioHeatPct;
   params.margin_buffer_pct         = InpMarginBufferPct;
   g_risk.SetParams(params);

   g_risk.ClearSpecs();
   string parts[];
   int total = StringSplit(InpSymbols, ',', parts);
   for(int i = 0; i < total; i++)
   {
      string symbol = parts[i];
      StringTrimLeft(symbol);
      StringTrimRight(symbol);
      if(StringLen(symbol) == 0)
         continue;

      CESymbolSpec spec;
      if(!CCPositionRegistry::ReadSpec(symbol, spec))
      {
         PrintFormat("symbol %s unavailable — skipped", symbol);
         continue;
      }
      g_risk.AddSpec(spec);
      int size = ArraySize(g_symbols);
      ArrayResize(g_symbols, size + 1);
      ArrayResize(g_specs, size + 1);
      g_symbols[size] = symbol;
      g_specs[size]   = spec;
   }
   g_count = ArraySize(g_symbols);

   ENUM_ACCOUNT_MARGIN_MODE mode = (ENUM_ACCOUNT_MARGIN_MODE)AccountInfoInteger(ACCOUNT_MARGIN_MODE);
   PrintFormat("CorrEngine %s | build %d | account %I64d | %s | symbols %d",
               CORR_ENGINE_VERSION_STRING, (int)TerminalInfoInteger(TERMINAL_BUILD),
               AccountInfoInteger(ACCOUNT_LOGIN),
               (mode == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING) ? "hedging" : "netting", g_count);
   PrintFormat("risk: per-trade %.2f%% | cluster %.2f%% | currency %.2f%% | heat %.2f%%",
               params.risk_per_trade_pct, params.max_cluster_risk_pct,
               params.max_currency_exposure_pct, params.max_portfolio_heat_pct);

   if(g_count < 2)
   {
      Print("ERROR: fewer than two symbols available");
      return(INIT_FAILED);
   }
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
void OnTick()
{
   if(!IsNewBar())
      return;
   Evaluate();
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   PrintFormat("CorrEngine stopped, reason=%d", reason);
}
//+------------------------------------------------------------------+
