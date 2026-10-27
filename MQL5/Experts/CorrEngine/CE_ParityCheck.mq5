//+------------------------------------------------------------------+
//|                                              CE_ParityCheck.mq5  |
//|  Reads parity_fixtures.csv (Common\Files), runs the MQL5 risk core|
//|  on every row and writes parity_results.csv for the Python diff.  |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, Expert Bot Core"
#property version   "1.00"
#property description "Numerical parity harness for CE_RiskCore"

#include <CorrEngine/CE_RiskCore.mqh>
#include <CorrEngine/CE_Governor.mqh>
#include <CorrEngine/CE_Correlation.mqh>

#define FIXTURE_FILE  "parity_fixtures.csv"
#define RESULT_FILE   "parity_results.csv"
#define FIELD_COUNT   46
#define MAX_POS       4
#define SYMBOL_COUNT  5

CCRiskCore     g_core;
CCGovernor     g_governor;
CCCorrelation  g_corr;

//+------------------------------------------------------------------+
bool ReadRow(int handle, string &fields[])
{
   ArrayResize(fields, FIELD_COUNT);
   for(int i = 0; i < FIELD_COUNT; i++)
   {
      if(FileIsEnding(handle))
         return false;
      fields[i] = FileReadString(handle);
   }
   return true;
}

//+------------------------------------------------------------------+
void RunParity()
{
   int handle = FileOpen(FIXTURE_FILE, FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("cannot open %s (error %d)", FIXTURE_FILE, GetLastError());
      return;
   }

   //--- symbol specs, identical to the Python fixtures
   g_core.ClearSpecs();
   CESymbolSpec spec;
   spec.name = "EURUSD"; spec.base = "EUR"; spec.quote = "USD"; spec.contract_size = 100000; spec.volume_min = 0.01; spec.volume_max = 100; spec.volume_step = 0.01; spec.point = 0.00001; g_core.AddSpec(spec);
   spec.name = "GBPUSD"; spec.base = "GBP"; spec.quote = "USD"; spec.contract_size = 100000; spec.volume_min = 0.01; spec.volume_max = 100; spec.volume_step = 0.01; spec.point = 0.00001; g_core.AddSpec(spec);
   spec.name = "USDJPY"; spec.base = "USD"; spec.quote = "JPY"; spec.contract_size = 100000; spec.volume_min = 0.01; spec.volume_max = 100; spec.volume_step = 0.01; spec.point = 0.001; g_core.AddSpec(spec);
   spec.name = "EURJPY"; spec.base = "EUR"; spec.quote = "JPY"; spec.contract_size = 100000; spec.volume_min = 0.01; spec.volume_max = 100; spec.volume_step = 0.01; spec.point = 0.001; g_core.AddSpec(spec);
   spec.name = "XAUUSD"; spec.base = "XAU"; spec.quote = "USD"; spec.contract_size = 100; spec.volume_min = 0.01; spec.volume_max = 50; spec.volume_step = 0.01; spec.point = 0.01; g_core.AddSpec(spec);

   CERiskParams params;
   params.risk_per_trade_pct = 0.5;
   params.max_cluster_risk_pct = 1.0;
   params.max_currency_exposure_pct = 150.0;
   params.max_portfolio_heat_pct = 2.0;
   params.margin_buffer_pct = 0.30;
   g_core.SetParams(params);

   string fields[];
   if(!ReadRow(handle, fields))
   {
      Print("empty fixture file");
      FileClose(handle);
      return;
   }

   int out = FileOpen(RESULT_FILE, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(out == INVALID_HANDLE)
   {
      PrintFormat("cannot write %s (error %d)", RESULT_FILE, GetLastError());
      FileClose(handle);
      return;
   }
   FileWrite(out, "scenario", "lots", "reject", "after_cluster", "after_currency");

   int processed = 0;
   while(!FileIsEnding(handle))
   {
      if(!ReadRow(handle, fields))
         break;
      if(StringLen(fields[0]) == 0)
         continue;

      int scenario = (int)StringToInteger(fields[0]);
      CEIntent intent;
      intent.symbol = fields[1];
      intent.direction = (int)StringToInteger(fields[2]);
      intent.entry = StringToDouble(fields[3]);
      intent.stop = StringToDouble(fields[4]);
      double equity = StringToDouble(fields[5]);
      int cluster = (int)StringToInteger(fields[6]);
      double free_margin = StringToDouble(fields[7]);
      double leverage = StringToDouble(fields[8]);
      int npos = (int)StringToInteger(fields[9]);

      string symbol_names[SYMBOL_COUNT];
      double prices[SYMBOL_COUNT];
      symbol_names[0] = "EURUSD"; prices[0] = StringToDouble(fields[10]);
      symbol_names[1] = "GBPUSD"; prices[1] = StringToDouble(fields[11]);
      symbol_names[2] = "USDJPY"; prices[2] = StringToDouble(fields[12]);
      symbol_names[3] = "EURJPY"; prices[3] = StringToDouble(fields[13]);
      symbol_names[4] = "XAUUSD"; prices[4] = StringToDouble(fields[14]);

      string ccy_names[5];
      double ccy_rates[5];
      ccy_names[0] = "USD"; ccy_rates[0] = StringToDouble(fields[15]);
      ccy_names[1] = "EUR"; ccy_rates[1] = StringToDouble(fields[16]);
      ccy_names[2] = "GBP"; ccy_rates[2] = StringToDouble(fields[17]);
      ccy_names[3] = "JPY"; ccy_rates[3] = StringToDouble(fields[18]);
      ccy_names[4] = "XAU"; ccy_rates[4] = StringToDouble(fields[19]);

      CEPosition positions[];
      ArrayResize(positions, 0);
      for(int p = 0; p < MAX_POS; p++)
      {
         int base = 20 + p * 6;
         if(p >= npos || StringLen(fields[base]) == 0)
            continue;
         CEPosition position;
         position.symbol = fields[base];
         position.direction = (int)StringToInteger(fields[base + 1]);
         position.lots = StringToDouble(fields[base + 2]);
         position.entry = StringToDouble(fields[base + 3]);
         position.stop = StringToDouble(fields[base + 4]);
         position.cluster = (int)StringToInteger(fields[base + 5]);
         int size = ArraySize(positions);
         ArrayResize(positions, size + 1);
         positions[size] = position;
      }

      CESizingResult result = g_core.SizePosition(intent, positions, equity, ccy_names, ccy_rates,
                                                  symbol_names, prices, cluster, free_margin, leverage);
      FileWrite(out, IntegerToString(scenario), DoubleToString(result.lots, 10), result.reject,
                DoubleToString(result.after_cluster, 10), DoubleToString(result.after_currency, 10));
      processed++;
   }

   FileClose(out);
   FileClose(handle);
   PrintFormat("parity: %d scenarios processed", processed);
}

//+------------------------------------------------------------------+
//| Governor parity: equity path -> state + three drawdown numbers    |
//+------------------------------------------------------------------+
void RunGovernorParity()
{
   int handle = FileOpen("gov_fixtures.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("cannot open gov_fixtures.csv (error %d)", GetLastError());
      return;
   }
   int out = FileOpen("gov_results.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(out == INVALID_HANDLE)
   {
      FileClose(handle);
      return;
   }
   FileWrite(out, "scenario", "state_mq", "dd_daily_mq", "dd_weekly_mq", "dd_total_mq");

   //--- header
   for(int i = 0; i < 9; i++)
      FileReadString(handle);

   int processed = 0;
   while(!FileIsEnding(handle))
   {
      string scenario = FileReadString(handle);
      if(StringLen(scenario) == 0)
         break;
      double equity    = StringToDouble(FileReadString(handle));
      double day_start = StringToDouble(FileReadString(handle));
      double week_peak = StringToDouble(FileReadString(handle));
      double peak      = StringToDouble(FileReadString(handle));
      //--- skip the four expected columns
      for(int i = 0; i < 4; i++)
         FileReadString(handle);

      CEGovernorState state = g_governor.Check(equity, day_start, week_peak, peak);
      FileWrite(out, scenario, state.state,
                DoubleToString(state.dd_daily, 10),
                DoubleToString(state.dd_weekly, 10),
                DoubleToString(state.dd_total, 10));
      processed++;
   }
   FileClose(out);
   FileClose(handle);
   PrintFormat("governor parity: %d scenarios", processed);
}

//+------------------------------------------------------------------+
//| Kill-switch parity: state snapshot -> trigger list                |
//+------------------------------------------------------------------+
void RunKillSwitchParity()
{
   int handle = FileOpen("ks_fixtures.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("cannot open ks_fixtures.csv (error %d)", GetLastError());
      return;
   }
   int out = FileOpen("ks_results.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(out == INVALID_HANDLE)
   {
      FileClose(handle);
      return;
   }
   FileWrite(out, "scenario", "reasons_mq");

   for(int i = 0; i < 9; i++)
      FileReadString(handle);

   int processed = 0;
   while(!FileIsEnding(handle))
   {
      string scenario = FileReadString(handle);
      if(StringLen(scenario) == 0)
         break;
      double total_dd   = StringToDouble(FileReadString(handle));
      int    errors     = (int)StringToInteger(FileReadString(handle));
      int    missing    = (int)StringToInteger(FileReadString(handle));
      int    breach     = (int)StringToInteger(FileReadString(handle));
      bool   manual     = (StringToInteger(FileReadString(handle)) != 0);
      double margin_lvl = StringToDouble(FileReadString(handle));
      double spread_mul = StringToDouble(FileReadString(handle));
      FileReadString(handle);   // expected

      string reasons = g_governor.KillSwitchReasons(total_dd, errors, missing, breach, manual, margin_lvl, spread_mul);
      FileWrite(out, scenario, reasons);
      processed++;
   }
   FileClose(out);
   FileClose(handle);
   PrintFormat("kill-switch parity: %d scenarios", processed);
}

//+------------------------------------------------------------------+
//| EWMA correlation matrix parity                                    |
//+------------------------------------------------------------------+
void RunCorrelationParity()
{
   int handle = FileOpen("corr_fixtures.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("cannot open corr_fixtures.csv (error %d)", GetLastError());
      return;
   }
   int out = FileOpen("corr_results.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(out == INVALID_HANDLE)
   {
      FileClose(handle);
      return;
   }
   FileWrite(out, "scenario", "c0", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "c11", "c12",
             "c13", "c14", "c15", "c16", "c17", "c18", "c19", "c20", "c21", "c22", "c23", "c24");

   //--- header row
   for(int i = 0; i < 4 + 400; i++)
      FileReadString(handle);

   int processed = 0;
   while(!FileIsEnding(handle))
   {
      string scenario = FileReadString(handle);
      if(StringLen(scenario) == 0)
         break;
      double lam   = StringToDouble(FileReadString(handle));
      int    n_bars = (int)StringToInteger(FileReadString(handle));
      int    n_syms = (int)StringToInteger(FileReadString(handle));

      double returns[];
      ArrayResize(returns, n_bars * n_syms);
      for(int i = 0; i < n_bars * n_syms; i++)
         returns[i] = StringToDouble(FileReadString(handle));

      double corr[];
      g_corr.EwmaMatrix(returns, n_bars, n_syms, lam, corr);

      string cells[];
      ArrayResize(cells, n_syms * n_syms + 1);
      cells[0] = scenario;
      for(int i = 0; i < n_syms * n_syms; i++)
         cells[i + 1] = DoubleToString(corr[i], 10);
      FileWrite(out, cells[0], cells[1], cells[2], cells[3], cells[4], cells[5], cells[6], cells[7], cells[8],
                cells[9], cells[10], cells[11], cells[12], cells[13], cells[14], cells[15], cells[16], cells[17],
                cells[18], cells[19], cells[20], cells[21], cells[22], cells[23], cells[24], cells[25]);
      processed++;
   }
   FileClose(out);
   FileClose(handle);
   PrintFormat("correlation parity: %d panels", processed);
}

//+------------------------------------------------------------------+
//| Clustering parity                                                 |
//+------------------------------------------------------------------+
void RunClusterParity()
{
   int handle = FileOpen("cluster_fixtures.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("cannot open cluster_fixtures.csv (error %d)", GetLastError());
      return;
   }
   int out = FileOpen("cluster_results.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(out == INVALID_HANDLE)
   {
      FileClose(handle);
      return;
   }
   FileWrite(out, "scenario", "l0", "l1", "l2", "l3", "l4");

   for(int i = 0; i < 2 + 25; i++)
      FileReadString(handle);

   int processed = 0;
   while(!FileIsEnding(handle))
   {
      string scenario = FileReadString(handle);
      if(StringLen(scenario) == 0)
         break;
      double threshold = StringToDouble(FileReadString(handle));
      double corr[];
      ArrayResize(corr, 25);
      for(int i = 0; i < 25; i++)
         corr[i] = StringToDouble(FileReadString(handle));

      int labels[];
      g_corr.ClusterByThreshold(corr, 5, threshold, labels);
      FileWrite(out, scenario, IntegerToString(labels[0]), IntegerToString(labels[1]), IntegerToString(labels[2]),
                IntegerToString(labels[3]), IntegerToString(labels[4]));
      processed++;
   }
   FileClose(out);
   FileClose(handle);
   PrintFormat("cluster parity: %d matrices", processed);
}

//+------------------------------------------------------------------+
int OnInit()
{
   RunParity();
   RunGovernorParity();
   RunKillSwitchParity();
   RunCorrelationParity();
   RunClusterParity();
   return(INIT_SUCCEEDED);
}

void OnTick() { }
void OnDeinit(const int reason) { }
//+------------------------------------------------------------------+
