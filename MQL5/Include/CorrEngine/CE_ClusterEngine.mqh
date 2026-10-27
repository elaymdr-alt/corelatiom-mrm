//=================================================================================
// Cluster Engine MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_CLUSTER_MQH
#define CORR_ENGINE_CLUSTER_MQH

#include <CorrEngine/CE_Defines.mqh>

//=================================================================================
// CClusterEngine Class
//=================================================================================
class CClusterEngine
{
private:
   string   m_symbols[];        // Array of symbol names
   matrix   m_correlationMatrix; // Correlation matrix between symbols
   int      m_clusterCount;      // Number of clusters detected
   int      m_labels[];          // Cluster labels for each symbol
   double   m_threshold;         // Clustering threshold
   ENUM_CLUSTER_ALGORITHM m_algorithm; // Clustering algorithm
   bool     m_dirty;             // Flag indicating if clustering needs recalculation
   datetime m_lastUpdate;        // Last update timestamp
   
   // Clustering algorithms
   bool     PerformHierarchicalClustering();
   bool     PerformDBSCANClustering();
   bool     PerformKMeansClustering();
   bool     ValidateClusters();
   
public:
   // Constructor
   CClusterEngine()
   {
      m_clusterCount = 0;
      m_threshold = 0.7;
      m_algorithm = CLUSTER_HIERARCHICAL;
      m_dirty = true;
      m_lastUpdate = 0;
   }
   
   // Public methods
   bool     Initialize(string symbols[], int symbolCount);
   bool     Update();
   bool     GetClusters(int labels[]);
   int      GetClusterCount();
   string   GetSymbolsInCluster(int clusterId);
   double   GetClusterCohesion(int clusterId);
   bool     SetAlgorithm(ENUM_CLUSTER_ALGORITHM algorithm);
   bool     SetThreshold(double threshold);
   bool     IsDirty();
   datetime GetLastUpdate();
};

//=================================================================================
#endif // CORR_ENGINE_CLUSTER_MQH

//=================================================================================
// End of File
//=================================================================================