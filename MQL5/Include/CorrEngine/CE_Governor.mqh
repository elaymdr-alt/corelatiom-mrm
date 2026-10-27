//+------------------------------------------------------------------+
//|                                              CE_Governor.mqh     |
//|  Phase-05 §4-§5 - drawdown governor and kill switch.              |
//|  Mirrors check_governor() / kill_switch_reasons() in risk.py.      |
//+------------------------------------------------------------------+
#ifndef CE_GOVERNOR_MQH
#define CE_GOVERNOR_MQH

#include <CorrEngine/CE_Defines.mqh>

struct CEGovernorState
{
   string state;          // NORMAL | REDUCED | DAILY_STOP | HALTED
   double dd_daily;
   double dd_weekly;
   double dd_total;
};

class CCGovernor
{
public:
   CEGovernorState Check(const double equity,
                         const double equity_day_start,
                         const double equity_week_peak,
                         const double equity_peak,
                         const double max_daily_dd  = 3.0,
                         const double max_weekly_dd = 6.0,
                         const double max_total_dd  = 15.0);

   string          KillSwitchReasons(const double total_dd_pct,
                                     const int    consecutive_errors,
                                     const int    missing_bars,
                                     const int    exposure_breach_bars,
                                     const bool   manual_flag,
                                     const double margin_level_pct,
                                     const double spread_multiple);
};

//+------------------------------------------------------------------+
//| Percentages follow risk.py: daily and weekly are signed, total is  |
//| a positive loss magnitude. The order of checks decides precedence: |
//| a halted account is reported as HALTED even if the day was calm.   |
//+------------------------------------------------------------------+
CEGovernorState CCGovernor::Check(const double equity,
                                  const double equity_day_start,
                                  const double equity_week_peak,
                                  const double equity_peak,
                                  const double max_daily_dd,
                                  const double max_weekly_dd,
                                  const double max_total_dd)
{
   CEGovernorState result;
   result.dd_daily  = (equity_day_start > 0.0) ? (equity - equity_day_start) / equity_day_start * 100.0 : 0.0;
   result.dd_weekly = (equity_week_peak > 0.0) ? (equity - equity_week_peak) / equity_week_peak * 100.0 : 0.0;
   result.dd_total  = (equity_peak > 0.0) ? (equity_peak - equity) / equity_peak * 100.0 : 0.0;

   if(result.dd_total >= max_total_dd)
      result.state = "HALTED";
   else if(-result.dd_daily >= max_daily_dd)
      result.state = "DAILY_STOP";
   else if(-result.dd_weekly >= max_weekly_dd)
      result.state = "REDUCED";
   else
      result.state = "NORMAL";

   return result;
}

//+------------------------------------------------------------------+
//| Seven triggers from phase-05 §5.1, joined with '|' for the log.   |
//+------------------------------------------------------------------+
string CCGovernor::KillSwitchReasons(const double total_dd_pct,
                                     const int    consecutive_errors,
                                     const int    missing_bars,
                                     const int    exposure_breach_bars,
                                     const bool   manual_flag,
                                     const double margin_level_pct,
                                     const double spread_multiple)
{
   string reasons = "";

   if(total_dd_pct >= 15.0)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "TOTAL_DD_LIMIT";
   if(consecutive_errors >= 5)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "EXECUTION_ERRORS";
   if(missing_bars > 10)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "DATA_GAP";
   if(exposure_breach_bars >= 5)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "EXPOSURE_BREACH";
   if(manual_flag)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "MANUAL_FLAG";
   if(margin_level_pct < 200.0)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "MARGIN_LEVEL";
   if(spread_multiple > 3.0)
      reasons = reasons + ((StringLen(reasons) > 0) ? "|" : "") + "SPREAD_SPIKE";

   return reasons;
}

#endif // CE_GOVERNOR_MQH
//+------------------------------------------------------------------+
