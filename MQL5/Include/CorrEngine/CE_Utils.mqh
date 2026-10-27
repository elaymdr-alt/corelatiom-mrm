//=================================================================================
// Utils MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_UTILS_MQH
#define CORR_ENGINE_UTILS_MQH

#include <CorrEngine/CE_Defines.mqh>

//=================================================================================
// CE_Utils Class (Utility Functions)
//=================================================================================
class CE_Utils
{
private:
   // Utility parameters
   double   m_pi;                       // Pi constant
   double   m_e;                        // Euler's number
   
public:
   // Constructor
   CE_Utils()
   {
      m_pi = 3.141592653589793;
      m_e = 2.718281828459045;
   }
   
   // Public utility methods
   double   GetPi();
   double   GetE();
   
   // Math utility functions
   double   Abs(double value);
   double   Sqrt(double value);
   double   Pow(double base, double exponent);
   double   Log(double value, double base = M_E);
   double   Exp(double value);
   double   Sin(double angle);
   double   Cos(double angle);
   double   Tan(double angle);
   double   Asin(double value);
   double   Acos(double value);
   double   Atan(double value);
   double   Atan2(double y, double x);
   
   // Statistical utility functions
   double   Mean(const double values[]);
   double   Variance(const double values[]);
   double   StdDev(const double values[]);
   double   Median(const double values[]);
   double   Percentile(const double values[], double percentile);
   
   // Array utility functions
   int      ArraySize(const string array[]);
   int      ArraySize(const double array[]);
   void     ArrayCopy(ref string dest, const string src[], int startDest = 0, int count = -1);
   void     ArrayCopy(ref double dest, const double src[], int startDest = 0, int count = -1);
   int      ArrayFind(const string array[], const string value);
   int      ArrayFind(const double array[], double value);
   void     ArrayFill(ref string array, string value, int size = -1);
   void     ArrayFill(ref double array, double value, int size = -1);
   void     ArraySort(ref string array, bool ascending = true);
   void     ArraySort(ref double array, bool ascending = true);
   
   // String utility functions
   string   StringFormat(const string format, ...);
   string   StringSubstr(string source, int start, int length = -1);
   string   StringToUpper(string source);
   string   StringToLower(string source);
   bool     StringEquals(string str1, string str2);
   bool     StringContains(string source, string search);
   int      StringFind(string source, string search);
   
   // Time utility functions
   datetime GetCurrentTime();
   int      GetYear(datetime time);
   int      GetMonth(datetime time);
   int      GetDay(datetime time);
   int      GetHour(datetime time);
   int      GetMinute(datetime time);
   int      GetSecond(datetime time);
   
   // Symbol utility functions
   bool     IsValidSymbol(string symbol);
   bool     IsTradableSymbol(string symbol);
   string   GetSymbolName(string symbol);
   ENUM_SYMBOL_TYPE GetSymbolType(string symbol);
   
   // Conversion utility functions
   string   DoubleToString(double value, int digits = 5);
   double   StringToDouble(string value);
   
   // File utility functions
   bool     FileExists(string filename);
   bool     CreateDirectory(string path);
   
   // Random utility functions
   double   Rand();
   double   RandRange(double min, double max);
   double   NormalDistribution();
};

//=================================================================================
#endif // CORR_ENGINE_UTILS_MQH

//=================================================================================
// End of File
//=================================================================================