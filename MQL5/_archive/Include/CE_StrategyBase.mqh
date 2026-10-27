//=================================================================================
// Strategy Base MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_STRATEGY_BASE_MQH
#define CORR_ENGINE_STRATEGY_BASE_MQH

#include <CorrEngine/CE_Defines.mqh>
#include <CorrEngine/CE_CorrelationEngine.mqh>
#include <CorrEngine/CE_RegimeDetector.mqh>
#include <CorrEngine/CE_ClusterEngine.mqh>

//=================================================================================
// CStrategyBase Abstract Class
//=================================================================================
class CStrategyBase
{
protected:
   string   m_strategyName;      // Strategy name
   bool     m_enabled;           // Strategy enabled flag
   int      m_minSymbols;        // Minimum symbols required
   double   m_maxRiskPerTrade;   // Maximum risk per trade
   
   // Reference to core components (dependency injection)
   CCorrelationEngine* m_corrEngine;
   CRegimeDetector*    m_regimeDetector;
   CClusterEngine*     m_clusterEngine;
   
public:
   // Constructor
   CStrategyBase(string name)
   {
      m_strategyName = name;
      m_enabled = false;
      m_minSymbols = 2;
      m_maxRiskPerTrade = 0.02;
      m_corrEngine = NULL;
      m_regimeDetector = NULL;
      m_clusterEngine = NULL;
   }
   
   // Destructor
   virtual ~CStrategyBase()
   {
      // Cleanup
   }
   
   // Public interface methods (to be overridden by derived classes)
   virtual bool     Initialize(CCorrelationEngine* corrEngine, 
                               CRegimeDetector* regimeDetector,
                               CClusterEngine* clusterEngine) = 0;
   
   virtual bool     GenerateSignals(TradeIntent intents[]) = 0;
   
   virtual bool     ValidateSignal(TradeIntent intent) = 0;
   
   virtual void     OnMarketDataUpdate() = 0;
   
   // Common helper methods
   string   GetStrategyName();
   bool     IsEnabled();
   void     Enable();
   void     Disable();
   bool     SetRiskParameters(double maxRiskPerTrade);
   
   // Utility methods
   bool     IsSymbolInCluster(string symbol, int clusterId);
   ENUM_REGIME_TYPE GetCurrentRegime();
   double   GetSymbolCorrelation(string symbolA, string symbolB);
   bool     GetClusterLabels(int labels[]);
};

//=================================================================================
#endif // CORR_ENGINE_STRATEGY_BASE_MQH

//=================================================================================
// End of File
//=================================================================================