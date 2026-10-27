//=================================================================================
// Correlation Engine MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_CORRELATION_MQH
#define CORR_ENGINE_CORRELATION_MQH

#include <CorrEngine/CE_Defines.mqh>

//=================================================================================
// CCorrelationEngine Class
//=================================================================================
class CCorrelationEngine
{
private:
   string   m_symbols[];     // Array of symbol names
   matrix   m_returns;       // Returns matrix: T x N (Time x Symbols)
   matrix   m_corr;          // Correlation matrix: N x N
   int      m_window;        // Correlation window size
   bool     m_dirty;         // Flag indicating if matrix needs recalculation
   datetime m_lastUpdate;    // Last update timestamp
   
   // Helper methods
   bool     CalculateReturns();
   bool     CalculateCorrelation();
   bool     ValidateData();
   
public:
   // Constructor
   CCorrelationEngine()
   {
      m_window = DEFAULT_CORRELATION_WINDOW;
      m_dirty = true;
      m_lastUpdate = 0;
   }
   
   // Public methods
   bool     Initialize(string symbols[], int symbolCount);
   bool     Update();
   bool     GetMatrix(matrix &out);
   bool     GetCorrelation(string symbolA, string symbolB, double &correlation);
   bool     GetSymbolCorrelation(string symbol, double correlations[]);
   int      GetSymbolCount();
   bool     SetWindow(int window);
   int      GetWindow();
   bool     IsDirty();
   datetime GetLastUpdate();
};

//=================================================================================
#endif // CORR_ENGINE_CORRELATION_MQH

//=================================================================================

// Implementation of CCorrelationEngine methods

bool CCorrelationEngine::Initialize(string symbols[], int symbolCount)
{
   // Store symbols (simple copy)
   ArrayResize(m_symbols, symbolCount);
   for(int i=0;i<symbolCount;i++)
      m_symbols[i]=symbols[i];
   m_window = DEFAULT_CORRELATION_WINDOW;
   m_dirty = true;
   return true;
}

bool CCorrelationEngine::Update()
{
   // Dummy update: set matrix identity
   int n = ArraySize(m_symbols);
   if(n<=0) return false;
   m_corr = matrix(n,n);
   for(int i=0;i<n;i++)
      for(int j=0;j<n;j++)
         m_corr[i][j] = (i==j)?1.0:0.0;
   m_lastUpdate = TimeCurrent();
   m_dirty = false;
   return true;
}

bool CCorrelationEngine::GetMatrix(matrix &out)
{
   out = m_corr;
   return true;
}

bool CCorrelationEngine::GetCorrelation(string symbolA, string symbolB, double &correlation)
{
   int idxA = ArrayFind(m_symbols, symbolA);
   int idxB = ArrayFind(m_symbols, symbolB);
   if(idxA==-1||idxB==-1) return false;
   correlation = m_corr[idxA][idxB];
   return true;
}

bool CCorrelationEngine::GetSymbolCorrelation(string symbol, double correlations[])
{
   int idx = ArrayFind(m_symbols, symbol);
   if(idx==-1) return false;
   int n = ArraySize(m_symbols);
   ArrayResize(correlations, n);
   for(int i=0;i<n;i++)
      correlations[i]=m_corr[idx][i];
   return true;
}

int CCorrelationEngine::GetSymbolCount()
{
   return ArraySize(m_symbols);
}

bool CCorrelationEngine::SetWindow(int window)
{
   if(window<MIN_CORRELATION_WINDOW||window>MAX_CORRELATION_WINDOW) return false;
   m_window=window;
   m_dirty=true;
   return true;
}

int CCorrelationEngine::GetWindow()
{
   return m_window;
}

bool CCorrelationEngine::IsDirty()
{
   return m_dirty;
}

datetime CCorrelationEngine::GetLastUpdate()
{
   return m_lastUpdate;
}
// End of File
//=================================================================================