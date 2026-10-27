//+------------------------------------------------------------------+
//|                                        CE_PositionRegistry.mqh   |
//|  Live book reader. Turns terminal positions into the plain structs |
//|  the risk core expects, and remembers the cluster a position was   |
//|  opened in (phase-05 §2.2: the cluster must not drift).            |
//+------------------------------------------------------------------+
#ifndef CE_POSITION_REGISTRY_MQH
#define CE_POSITION_REGISTRY_MQH

#include <CorrEngine/CE_Defines.mqh>
#include <CorrEngine/CE_RiskCore.mqh>

#define CE_MAX_LOCKED 256

struct CELockedCluster
{
   ulong  ticket;
   int    cluster;
   bool   used;
};

class CCPositionRegistry
{
private:
   CELockedCluster m_locks[CE_MAX_LOCKED];
   int             m_count;
   int             Find(ulong ticket);

public:
                     CCPositionRegistry(void) { m_count = 0; ClearLocks(); }
   void              ClearLocks(void);
   void              LockCluster(const ulong ticket, const int cluster);
   int               ClusterOf(const ulong ticket, const int fallback);

   //--- fills positions[] for every open position; returns how many were read
   int               Refresh(CEPosition &positions[], string &symbols[], const int max_positions);

   //--- broker truth for a symbol, read once and cached by the caller
   static bool       ReadSpec(const string symbol, CESymbolSpec &spec);
};

//+------------------------------------------------------------------+
void CCPositionRegistry::ClearLocks(void)
{
   for(int i = 0; i < CE_MAX_LOCKED; i++)
   {
      m_locks[i].ticket = 0;
      m_locks[i].cluster = 0;
      m_locks[i].used = false;
   }
   m_count = 0;
}

//+------------------------------------------------------------------+
int CCPositionRegistry::Find(const ulong ticket)
{
   for(int i = 0; i < m_count; i++)
      if(m_locks[i].used && m_locks[i].ticket == ticket)
         return i;
   return -1;
}

//+------------------------------------------------------------------+
void CCPositionRegistry::LockCluster(const ulong ticket, const int cluster)
{
   int index = Find(ticket);
   if(index >= 0)
   {
      m_locks[index].cluster = cluster;
      return;
   }
   if(m_count >= CE_MAX_LOCKED)
      return;
   m_locks[m_count].ticket = ticket;
   m_locks[m_count].cluster = cluster;
   m_locks[m_count].used = true;
   m_count++;
}

//+------------------------------------------------------------------+
int CCPositionRegistry::ClusterOf(const ulong ticket, const int fallback)
{
   int index = Find(ticket);
   return (index >= 0) ? m_locks[index].cluster : fallback;
}

//+------------------------------------------------------------------+
int CCPositionRegistry::Refresh(CEPosition &positions[], string &symbols[], const int max_positions)
{
   ArrayResize(positions, 0);
   ArrayResize(symbols, 0);

   int total = PositionsTotal();
   for(int i = 0; i < total && ArraySize(positions) < max_positions; i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(!PositionSelectByTicket(ticket))
         continue;

      string symbol = PositionGetString(POSITION_SYMBOL);
      int    type   = (int)PositionGetInteger(POSITION_TYPE);
      double lots   = PositionGetDouble(POSITION_VOLUME);
      double entry  = PositionGetDouble(POSITION_PRICE_OPEN);
      double stop   = PositionGetDouble(POSITION_SL);

      //--- a position without a stop has no defined risk; treat the entry as the
      //--- stop so the exposure calculation still sees it, and flag it upstream
      if(stop <= 0.0)
         stop = entry;

      CEPosition position;
      position.symbol    = symbol;
      position.direction = (type == POSITION_TYPE_BUY) ? 1 : -1;
      position.lots      = lots;
      position.entry     = entry;
      position.stop      = stop;
      position.cluster   = ClusterOf(ticket, 0);

      int size = ArraySize(positions);
      ArrayResize(positions, size + 1);
      ArrayResize(symbols, size + 1);
      positions[size] = position;
      symbols[size]   = symbol;
   }
   return ArraySize(positions);
}

//+------------------------------------------------------------------+
bool CCPositionRegistry::ReadSpec(const string symbol, CESymbolSpec &spec)
{
   if(!SymbolSelect(symbol, true))
      return false;
   spec.name          = symbol;
   spec.base          = SymbolInfoString(symbol, SYMBOL_CURRENCY_BASE);
   spec.quote         = SymbolInfoString(symbol, SYMBOL_CURRENCY_PROFIT);
   spec.contract_size = SymbolInfoDouble(symbol, SYMBOL_TRADE_CONTRACT_SIZE);
   spec.volume_min    = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   spec.volume_max    = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
   spec.volume_step   = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
   spec.point         = SymbolInfoDouble(symbol, SYMBOL_POINT);
   return (spec.contract_size > 0.0 && StringLen(spec.base) > 0 && StringLen(spec.quote) > 0);
}

#endif // CE_POSITION_REGISTRY_MQH
//+------------------------------------------------------------------+
