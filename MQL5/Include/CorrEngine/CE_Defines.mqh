//=================================================================================
// Correlation Engine EA - Defines and Constants
// Version: 1.1.0
//=================================================================================

#ifndef CORR_ENGINE_DEFS_MQH
#define CORR_ENGINE_DEFS_MQH

//=================================================================================
// Version Information
//=================================================================================
#define CORR_ENGINE_VERSION_MAJOR 1
#define CORR_ENGINE_VERSION_MINOR 1
#define CORR_ENGINE_VERSION_PATCH 0
#define CORR_ENGINE_VERSION_STRING "1.1.0"

//=================================================================================
// Error Codes
// Prefix CE_ avoids collisions with the built-in ERR_* macros of MQL5
// (ERR_INVALID_PARAMETER is already defined by the terminal).
//=================================================================================
#define CE_ERR_OK                 0
#define CE_ERR_NOT_INITIALIZED   -1
#define CE_ERR_INVALID_SYMBOL    -2
#define CE_ERR_INVALID_PARAMETER -3
#define CE_ERR_OUT_OF_MEMORY     -4
#define CE_ERR_CALCULATION_FAILED -5
#define CE_ERR_FILE_ACCESS       -6
#define CE_ERR_NETWORK_ERROR     -7

//=================================================================================
// Enums
//=================================================================================
enum ENUM_LOG_LEVEL
{
   LOG_LEVEL_OFF = 0,
   LOG_LEVEL_CRITICAL = 1,
   LOG_LEVEL_ERROR = 2,
   LOG_LEVEL_WARNING = 3,
   LOG_LEVEL_EVENT = 4,
   LOG_LEVEL_DEBUG = 5
};

enum ENUM_EVENT_TYPE
{
   EVENT_INITIALIZATION = 0,
   EVENT_TICK = 1,
   EVENT_TRADE = 2,
   EVENT_RISK = 3,
   EVENT_ERROR = 4,
   EVENT_CLEANUP = 5
};

//=================================================================================
#endif // CORR_ENGINE_DEFS_MQH

//=================================================================================
// End of File
//=================================================================================