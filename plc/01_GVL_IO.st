// =====================================================================
// OBJECT: Global Variable List   NAME: GVL_IO
// Create: right-click Application > Add Object > Global Variable List
// Paste everything below this header, replacing the template text.
// ---------------------------------------------------------------------
// Field I/O image for TK-101 tailings sump pump station.
// Inputs are written by the plant simulator (Python over OPC UA, or the
// internal PRG_Sim fallback). Outputs are written by PRG_Main.
// =====================================================================
{attribute 'qualified_only'}
VAR_GLOBAL
    // ---------- Analog inputs ----------
    AI_LT101_Level      : REAL;     // m     TK-101 sump level, calibrated 0-4 m
    AI_FT101_Flow       : REAL;     // m3/h  common discharge header flow
    AI_PT101_Press      : REAL;     // kPa   discharge header pressure
    AI_P101A_Current    : REAL;     // A     P-101A motor current
    AI_P101B_Current    : REAL;     // A     P-101B motor current

    // ---------- Digital inputs ----------
    DI_P101A_RunFbk     : BOOL;     // P-101A running (VFD run status)
    DI_P101B_RunFbk     : BOOL;     // P-101B running
    DI_P101A_Fault      : BOOL;     // P-101A VFD / motor fault
    DI_P101B_Fault      : BOOL;     // P-101B VFD / motor fault
    DI_HV101A_Open      : BOOL;     // P-101A suction valve open limit switch
    DI_HV101B_Open      : BOOL;     // P-101B suction valve open limit switch
    DI_XV100_Closed     : BOOL;     // XV-100 inlet valve closed limit switch

    // ---------- Outputs ----------
    DO_P101A_Run        : BOOL;     // P-101A run command
    DO_P101B_Run        : BOOL;     // P-101B run command
    AO_P101A_Speed      : REAL;     // %     P-101A VFD speed reference
    AO_P101B_Speed      : REAL;     // %     P-101B VFD speed reference
    DO_XV100_Close      : BOOL;     // close XV-100 (divert inflow to emergency pond)
END_VAR
