//=================================================================================
// Logger MQL5 Implementation
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_LOGGER_MQH
#define CORR_ENGINE_LOGGER_MQH

#include <CorrEngine/CE_Defines.mqh>

//=================================================================================
// CLogger Class
//=================================================================================
class CLogger
{
private:
   // Logger parameters
   string   m_logFilePath;              // Log file path
   ENUM_LOG_LEVEL m_minLevel;            // Minimum log level
   bool     m_enableConsole;            // Enable console logging
   bool     m_enableFile;               // Enable file logging
   int      m_maxFileSize;              // Maximum file size (bytes)
   int      m_maxFiles;                 // Maximum log files to keep
   
   // Log management
   string   m_logBuffer[];              // Log buffer
   int      m_bufferSize;               // Buffer size
   bool     m_bufferFlushRequired;       // Buffer flush required flag
   
   // Log methods
   bool     WriteToBuffer(ENUM_EVENT_TYPE eventType, string message, ENUM_LOG_LEVEL level);
   bool     WriteToFile(string message);
   bool     WriteToConsole(string message);
   bool     FlushBuffer();
   bool     RotateLogFile();
   
public:
   // Constructor
   CLogger()
   {
      m_logFilePath = "\\MQL5\\Logs\\CorrelationEngine.log";
      m_minLevel = LOG_LEVEL_EVENT;
      m_enableConsole = true;
      m_enableFile = true;
      m_maxFileSize = 10 * 1024 * 1024;  // 10MB
      m_maxFiles = 10;
      
      m_bufferSize = 1000;
      m_bufferFlushRequired = false;
   }
   
   // Public methods
   bool     Initialize();
   bool     Write(ENUM_EVENT_TYPE eventType, string message, ENUM_LOG_LEVEL level = LOG_LEVEL_EVENT);
   bool     WriteEvent(string message);
   bool     WriteError(string message);
   bool     WriteWarning(string message);
   bool     WriteDebug(string message);
   bool     WriteCritical(string message);
   bool     Update();
   bool     Cleanup();
   
   bool     SetLoggerParameters(string logFilePath, ENUM_LOG_LEVEL minLevel, bool enableConsole, bool enableFile);
   
   // Logger state
   bool     IsInitialized();
   bool     IsBufferFull();
};

//=================================================================================
#endif // CORR_ENGINE_LOGGER_MQH

//=================================================================================
// End of File
//=================================================================================