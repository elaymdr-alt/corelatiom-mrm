//+------------------------------------------------------------------+
//|                                              CE_RiskCore.mqh     |
//|  Phase-05 risk engine, MQL5 port of research/corr_engine/risk.py  |
//|                                                                  |
//|  This file must stay numerically identical to the Python reference.|
//|  Order of operations matters: the parity test compares to 1e-6.   |
//+------------------------------------------------------------------+
#ifndef CE_RISK_CORE_MQH
#define CE_RISK_CORE_MQH

#include <CorrEngine/CE_Defines.mqh>

#define CE_MAX_CURRENCIES 12
#define CE_EPSILON        1e-9

//--- inputs
struct CESymbolSpec
{
   string name;
   string base;
   string quote;
   double contract_size;
   double volume_min;
   double volume_max;
   double volume_step;
   double point;
};

struct CEPosition
{
   string symbol;
   int    direction;      // +1 long, -1 short
   double lots;
   double entry;
   double stop;
   int    cluster;
};

struct CEIntent
{
   string symbol;
   int    direction;
   double entry;
   double stop;
};

struct CERiskParams
{
   double risk_per_trade_pct;
   double max_cluster_risk_pct;
   double max_currency_exposure_pct;
   double max_portfolio_heat_pct;
   double margin_buffer_pct;
};

//--- output
struct CESizingResult
{
   double lots;
   double raw;
   double after_cluster;
   double after_currency;
   double after_heat;
   double after_margin;
   string reject;
};

//+------------------------------------------------------------------+
//| Risk core                                                        |
//+------------------------------------------------------------------+
class CCRiskCore
{
private:
   CESymbolSpec  m_specs[];
   CERiskParams  m_params;

   int           FindSpec(const string symbol);
   int           FindCurrency(const string &names[], const string currency);
   double        RateOf(const string &names[], const double &rates[], const string currency);

public:
                     CCRiskCore(void);
   void              SetParams(const CERiskParams &params) { m_params = params; }
   CERiskParams      GetParams(void) const { return m_params; }
   bool              AddSpec(const CESymbolSpec &spec);
   void              ClearSpecs(void) { ArrayResize(m_specs, 0); }

   double            ValuePerUnit(const CESymbolSpec &spec, const string &names[], const double &rates[]);
   double            PositionRisk(const CEPosition &position, const string &names[], const double &rates[]);
   void              CurrencyExposure(const CEPosition &positions[], const string &ccy_names[],
                                      const double &rates[], const string &symbol_names[],
                                      const double &prices[],
                                      string &out_names[], double &out_values[]);
   double            ClusterRisk(const CEPosition &positions[], int cluster,
                                 const string &names[], const double &rates[]);

   CESizingResult    SizePosition(const CEIntent &intent, const CEPosition &positions[],
                                  double equity, const string &ccy_names[], const double &rates[],
                                  const string &symbol_names[], const double &prices[],
                                  int cluster, double free_margin, double leverage);
};

//+------------------------------------------------------------------+
CCRiskCore::CCRiskCore(void)
{
   m_params.risk_per_trade_pct        = 0.5;
   m_params.max_cluster_risk_pct      = 1.0;
   m_params.max_currency_exposure_pct = 150.0;
   m_params.max_portfolio_heat_pct    = 2.0;
   m_params.margin_buffer_pct         = 0.30;
}

//+------------------------------------------------------------------+
bool CCRiskCore::AddSpec(const CESymbolSpec &spec)
{
   int size = ArraySize(m_specs);
   ArrayResize(m_specs, size + 1);
   m_specs[size] = spec;
   return true;
}

//+------------------------------------------------------------------+
int CCRiskCore::FindSpec(const string symbol)
{
   for(int i = 0; i < ArraySize(m_specs); i++)
      if(m_specs[i].name == symbol)
         return i;
   return -1;
}

//+------------------------------------------------------------------+
int CCRiskCore::FindCurrency(const string &names[], const string currency)
{
   for(int i = 0; i < ArraySize(names); i++)
      if(names[i] == currency)
         return i;
   return -1;
}

//+------------------------------------------------------------------+
double CCRiskCore::RateOf(const string &names[], const double &rates[], const string currency)
{
   int index = FindCurrency(names, currency);
   if(index < 0)
      return 0.0;
   return rates[index];
}

//+------------------------------------------------------------------+
double CCRiskCore::ValuePerUnit(const CESymbolSpec &spec, const string &names[], const double &rates[])
{
   return spec.contract_size * RateOf(names, rates, spec.quote);
}

//+------------------------------------------------------------------+
double CCRiskCore::PositionRisk(const CEPosition &position, const string &names[], const double &rates[])
{
   int index = FindSpec(position.symbol);
   if(index < 0)
      return 0.0;
   CESymbolSpec spec = m_specs[index];
   double distance = MathAbs(position.entry - position.stop);
   return position.lots * distance * ValuePerUnit(spec, names, rates);
}

//+------------------------------------------------------------------+
//| Signed notional per currency, converted to the account currency.  |
//| A long EURUSD is +100k EUR and -110k USD: the legs live in         |
//| different currencies and are never netted against each other.      |
//+------------------------------------------------------------------+
void CCRiskCore::CurrencyExposure(const CEPosition &positions[], const string &ccy_names[],
                                  const double &rates[], const string &symbol_names[],
                                  const double &prices[],
                                  string &out_names[], double &out_values[])
{
   ArrayResize(out_names, 0);
   ArrayResize(out_values, 0);

   for(int i = 0; i < ArraySize(positions); i++)
   {
      int spec_index = FindSpec(positions[i].symbol);
      if(spec_index < 0)
         continue;
      CESymbolSpec spec = m_specs[spec_index];
      double notional = positions[i].direction * positions[i].lots * spec.contract_size;
      //--- the price is keyed by SYMBOL, never by currency name
      double price = 0.0;
      for(int p = 0; p < ArraySize(symbol_names); p++)
         if(symbol_names[p] == spec.name)
            price = prices[p];

      double base_value  = notional * RateOf(ccy_names, rates, spec.base);
      double quote_value = -notional * price * RateOf(ccy_names, rates, spec.quote);

      int index = FindCurrency(out_names, spec.base);
      if(index < 0)
      {
         int size = ArraySize(out_names);
         ArrayResize(out_names, size + 1);
         ArrayResize(out_values, size + 1);
         out_names[size] = spec.base;
         out_values[size] = 0.0;
         index = size;
      }
      out_values[index] += base_value;

      index = FindCurrency(out_names, spec.quote);
      if(index < 0)
      {
         int size = ArraySize(out_names);
         ArrayResize(out_names, size + 1);
         ArrayResize(out_values, size + 1);
         out_names[size] = spec.quote;
         out_values[size] = 0.0;
         index = size;
      }
      out_values[index] += quote_value;
   }
}

//+------------------------------------------------------------------+
double CCRiskCore::ClusterRisk(const CEPosition &positions[], int cluster,
                               const string &names[], const double &rates[])
{
   double total = 0.0;
   for(int i = 0; i < ArraySize(positions); i++)
      if(positions[i].cluster == cluster)
         total += PositionRisk(positions[i], names, rates);
   return total;
}

//+------------------------------------------------------------------+
//| Six-stage sizing chain. Mirrors size_position() in risk.py.       |
//+------------------------------------------------------------------+
CESizingResult CCRiskCore::SizePosition(const CEIntent &intent, const CEPosition &positions[],
                                        double equity, const string &ccy_names[], const double &rates[],
                                        const string &symbol_names[], const double &prices[],
                                        int cluster, double free_margin, double leverage)
{
   CESizingResult result;
   result.lots = 0.0;
   result.raw = 0.0;
   result.after_cluster = 0.0;
   result.after_currency = 0.0;
   result.after_heat = 0.0;
   result.after_margin = 0.0;
   result.reject = "";

   int spec_index = FindSpec(intent.symbol);
   if(spec_index < 0)
   {
      result.reject = "SIG_RISK_UNKNOWN_SYMBOL";
      return result;
   }
   CESymbolSpec spec = m_specs[spec_index];
   string base_ccy  = spec.base;
   string quote_ccy = spec.quote;

   double value_per_unit = ValuePerUnit(spec, ccy_names, rates);
   double stop_distance  = MathAbs(intent.entry - intent.stop);
   if(stop_distance <= 0.0 || value_per_unit <= 0.0)
   {
      result.reject = "SIG_RISK_BAD_STOP";
      return result;
   }

   //--- [1] risk based
   double risk_amount = equity * m_params.risk_per_trade_pct / 100.0;
   double lots = risk_amount / (stop_distance * value_per_unit);
   result.raw = lots;

   //--- [2] hard cluster cap
   double used = ClusterRisk(positions, cluster, ccy_names, rates);
   double remaining = m_params.max_cluster_risk_pct / 100.0 * equity - used;
   if(remaining <= CE_EPSILON)
   {
      result.reject = "SIG_RISK_CLUSTER_FULL";
      return result;
   }
   lots = MathMin(lots, remaining / (stop_distance * value_per_unit));
   result.after_cluster = lots;

   //--- [3] hard currency cap
   string ccy_out_names[];
   double ccy_values[];
   CurrencyExposure(positions, ccy_names, rates, symbol_names, prices, ccy_out_names, ccy_values);
   double cap = m_params.max_currency_exposure_pct / 100.0 * equity;

   double coefficients[2];
   string coefficient_names[2];
   coefficient_names[0] = base_ccy;
   coefficients[0] = intent.direction * spec.contract_size * RateOf(ccy_names, rates, base_ccy);
   coefficient_names[1] = quote_ccy;
   coefficients[1] = -intent.direction * spec.contract_size * intent.entry * RateOf(ccy_names, rates, quote_ccy);

   double allowed = lots;
   for(int c = 0; c < 2; c++)
   {
      if(MathAbs(coefficients[c]) < CE_EPSILON)
         continue;
      double start = 0.0;
      int index = FindCurrency(ccy_out_names, coefficient_names[c]);
      if(index >= 0)
         start = ccy_values[index];
      double headroom = (coefficients[c] > 0.0) ? (cap - start) : (-cap - start);
      allowed = MathMin(allowed, MathMax(0.0, headroom / coefficients[c]));
   }
   lots = allowed;
   result.after_currency = lots;
   if(lots <= CE_EPSILON)
   {
      result.reject = "SIG_RISK_CCY_FULL";
      return result;
   }

   //--- [4] portfolio heat
   double heat = 0.0;
   for(int i = 0; i < ArraySize(positions); i++)
      heat += PositionRisk(positions[i], ccy_names, rates);
   double heat_cap = m_params.max_portfolio_heat_pct / 100.0 * equity;
   if(heat_cap - heat <= CE_EPSILON)
   {
      result.reject = "SIG_RISK_HEAT_FULL";
      return result;
   }
   lots = MathMin(lots, (heat_cap - heat) / (stop_distance * value_per_unit));
   result.after_heat = lots;

   //--- [5] margin
   if(free_margin >= 0.0)
   {
      double usable = MathMax(0.0, free_margin * (1.0 - m_params.margin_buffer_pct));
      double margin_per_lot = intent.entry * spec.contract_size / MathMax(leverage, 1.0);
      margin_per_lot *= RateOf(ccy_names, rates, base_ccy);
      if(margin_per_lot > 0.0)
         lots = MathMin(lots, usable / margin_per_lot);
   }
   result.after_margin = lots;

   //--- [6] broker constraints
   if(spec.volume_step > 0.0)
      lots = MathFloor((lots + CE_EPSILON) / spec.volume_step) * spec.volume_step;
   lots = MathMin(lots, spec.volume_max);
   if(lots + CE_EPSILON < spec.volume_min)
   {
      result.reject = "SIG_RISK_BELOW_MIN_LOT";
      return result;
   }
   result.lots = lots;
   return result;
}

#endif // CE_RISK_CORE_MQH
//+------------------------------------------------------------------+
