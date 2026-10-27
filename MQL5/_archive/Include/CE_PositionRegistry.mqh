//=================================================================================
// Position Registry MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_POSITION_REGISTRY_MQH
#define CORR_ENGINE_POSITION_REGISTRY_MQH

#include <CorrEngine/CE_Defines.mqh>

//=================================================================================
// CPositionRegistry Class
//=================================================================================
class CPositionRegistry
{
private:
   // Registry parameters
   ulong   m_maxPositions;              // Maximum positions allowed
   double   m_maxRiskPerPosition;       // Maximum risk per position
   double   m_maxExposurePerSymbol;      // Maximum exposure per symbol
   bool     m_enableRollback;            // Enable rollback feature
   bool     m_enableReconstruction;      // Enable reconstruction after restart
   
   // Position tracking
   PositionInfo m_positions[];          // Array of positions
   ulong   m_nextTicket;                 // Next ticket number
   bool    m_dirty;                      // Dirty flag for reconstruction
   
   // Position management
   bool     AddPosition(TradeIntent intent);
   bool     UpdatePosition(ulong ticket, TradeIntent updates);
   bool     RemovePosition(ulong ticket);
   bool     ReconstructPositions();
   bool     ValidatePosition(TradeIntent intent);
   bool     CheckPositionConflicts(TradeIntent intent);
   
public:
   // Constructor
   CPositionRegistry()
   {
      m_maxPositions = 50;
      m_maxRiskPerPosition = 0.1;
      m_maxExposurePerSymbol = 0.3;
      m_enableRollback = true;
      m_enableReconstruction = true;
      
      m_nextTicket = 1000;
      m_dirty = false;
   }
   
   // Public methods
   bool     Initialize();
   bool     Update();
   bool     SubmitIntent(TradeIntent intent);
   bool     UpdatePosition(ulong ticket, TradeIntent updates);
   bool     ClosePosition(ulong ticket, double price);
   bool     CloseAllPositions();
   
   PositionInfo GetPosition(ulong ticket);
   PositionInfo[] GetPositions();
   PositionInfo[] GetPositionsForSymbol(string symbol);
   int        GetPositionCount();
   int        GetPositionCountForSymbol(string symbol);
   
   bool     SetRegistryParameters(ulong maxPositions, double maxRiskPerPosition);
   
   // Registry state
   bool     IsDirty();
   bool     MarkDirty();
   bool     Reconstruct();
   
   // Position helpers
   PositionInfo FindPosition(ulong ticket);
   PositionInfo FindPositionByMagic(ulong magic);
   bool     HasOpenPosition(string symbol);
};

//=================================================================================
#endif // CORR_ENGINE_POSITION_REGISTRY_MQH

//=================================================================================
// End of File
//=================================================================================