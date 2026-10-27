//+------------------------------------------------------------------+
//|                                          CE_Correlation.mqh      |
//|  Phase-03 correlation engine - MQL5 port.                         |
//|  Mirrors ewma_corr_matrix() and ClusterEngine.union_find_labels()  |
//|  in research/corr_engine. Matrices are flat, row-major.            |
//+------------------------------------------------------------------+
#ifndef CE_CORRELATION_MQH
#define CE_CORRELATION_MQH

#include <CorrEngine/CE_Defines.mqh>

#define CE_CORR_EPSILON 1e-12

class CCCorrelation
{
public:
   //--- EWMA correlation matrix from a returns panel (rows = bars, cols = symbols)
   void   EwmaMatrix(const double &returns[], const int n_bars, const int n_syms,
                     const double lam, double &corr[]);

   //--- threshold graph + union-find, labels assigned by first appearance
   void   ClusterByThreshold(const double &corr[], const int n_syms,
                             const double threshold, int &labels[]);

private:
   int    Find(int &parent[], int index);
};

//+------------------------------------------------------------------+
//| RiskMetrics recursion, zero-mean. Rows containing a non-number are|
//| skipped entirely, exactly like the pandas version.                |
//+------------------------------------------------------------------+
void CCCorrelation::EwmaMatrix(const double &returns[], const int n_bars, const int n_syms,
                               const double lam, double &corr[])
{
   int size = n_syms * n_syms;
   double cov[];
   ArrayResize(cov, size);
   ArrayInitialize(cov, 0.0);
   ArrayResize(corr, size);
   ArrayInitialize(corr, 0.0);

   for(int t = 0; t < n_bars; t++)
   {
      bool usable = true;
      for(int s = 0; s < n_syms; s++)
      {
         if(!MathIsValidNumber(returns[t * n_syms + s]))
         {
            usable = false;
            break;
         }
      }
      if(!usable)
         continue;

      for(int i = 0; i < n_syms; i++)
      {
         double left = returns[t * n_syms + i];
         for(int j = 0; j < n_syms; j++)
         {
            double right = returns[t * n_syms + j];
            cov[i * n_syms + j] = lam * cov[i * n_syms + j] + (1.0 - lam) * left * right;
         }
      }
   }

   for(int i = 0; i < n_syms; i++)
   {
      for(int j = 0; j < n_syms; j++)
      {
         double denom = MathSqrt(cov[i * n_syms + i] * cov[j * n_syms + j]);
         double value = (denom > CE_CORR_EPSILON) ? cov[i * n_syms + j] / denom : 0.0;
         if(value > 1.0)
            value = 1.0;
         if(value < -1.0)
            value = -1.0;
         corr[i * n_syms + j] = value;
      }
      corr[i * n_syms + i] = 1.0;
   }
}

//+------------------------------------------------------------------+
int CCCorrelation::Find(int &parent[], int index)
{
   while(parent[index] != index)
   {
      parent[index] = parent[parent[index]];
      index = parent[index];
   }
   return index;
}

//+------------------------------------------------------------------+
//| Edge when |rho| >= threshold. Roots are merged towards the lower  |
//| index and labels are handed out in symbol order, so the output    |
//| does not depend on the order edges are visited.                   |
//+------------------------------------------------------------------+
void CCCorrelation::ClusterByThreshold(const double &corr[], const int n_syms,
                                       const double threshold, int &labels[])
{
   ArrayResize(labels, n_syms);
   if(n_syms <= 0)
      return;

   int parent[];
   ArrayResize(parent, n_syms);
   for(int i = 0; i < n_syms; i++)
      parent[i] = i;

   for(int i = 0; i < n_syms; i++)
   {
      for(int j = i + 1; j < n_syms; j++)
      {
         if(MathAbs(corr[i * n_syms + j]) >= threshold)
         {
            int root_i = Find(parent, i);
            int root_j = Find(parent, j);
            if(root_i != root_j)
               parent[MathMax(root_i, root_j)] = MathMin(root_i, root_j);
         }
      }
   }

   int roots[];
   int root_labels[];
   ArrayResize(roots, 0);
   ArrayResize(root_labels, 0);
   int next_label = 0;

   for(int i = 0; i < n_syms; i++)
   {
      int root = Find(parent, i);
      int found = -1;
      for(int k = 0; k < ArraySize(roots); k++)
         if(roots[k] == root)
         {
            found = k;
            break;
         }
      if(found < 0)
      {
         int size = ArraySize(roots);
         ArrayResize(roots, size + 1);
         ArrayResize(root_labels, size + 1);
         roots[size] = root;
         next_label++;
         root_labels[size] = next_label;
         found = size;
      }
      labels[i] = root_labels[found];
   }
}

#endif // CE_CORRELATION_MQH
//+------------------------------------------------------------------+
