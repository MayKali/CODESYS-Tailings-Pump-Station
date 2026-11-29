// =====================================================================
// OBJECT: Global Variable List   NAME: GVL_HMI
// Operator interface tags. Command bits (xCmd...) are set TRUE by the HMI
// and cleared by the PLC at the end of every scan (one-shot pushbuttons).
// =====================================================================
{attribute 'qualified_only'}
VAR_GLOBAL
    // ---------- Operator commands (pulses) ----------
    xCmdAuto            : BOOL;
    xCmdManual          : BOOL;
    xCmdStartA          : BOOL;
    xCmdStopA           : BOOL;
    xCmdStartB          : BOOL;
    xCmdStopB           : BOOL;
    xCmdReset           : BOOL;     // reset pump trips and XV-100 diversion
    xCmdAck             : BOOL;     // acknowledge all alarms

    // ---------- Operator settings ----------
    rLevelSP            : REAL := 2.0;      // m     LIC-101 level setpoint
    rKp                 : REAL := 5.0;      // %/%   LIC-101 proportional gain
    rTi                 : REAL := 120.0;    // s     LIC-101 integral time
    rManSpeedA          : REAL := 60.0;     // %     manual speed P-101A
    rManSpeedB          : REAL := 60.0;     // %     manual speed P-101B

    // ---------- Status ----------
    xAutoMode           : BOOL := TRUE;
    iLeadPump           : INT := 1;         // 1 = P-101A lead, 2 = P-101B lead
    iStateA             : INT;              // 0 stopped,1 starting,2 running,3 stopping,4 tripped,5 not available
    iStateB             : INT;
    iTripA              : INT;              // 0 none,1 motor fault,2 overcurrent,3 fail to start,4 low flow
    iTripB              : INT;
    rRunHoursA          : REAL;
    rRunHoursB          : REAL;
    rPidOut             : REAL;             // %     LIC-101 output
    xInletDiverted      : BOOL;             // XV-100 high-high interlock active
    xDryRunIlk          : BOOL;             // LALL dry-run interlock active
    axAlmActive         : ARRAY[1..12] OF BOOL;
    axAlmUnacked        : ARRAY[1..12] OF BOOL;
    iAlmCountActive     : INT;
    iAlmCountUnacked    : INT;

    // ---------- Simulation / fault injection ----------
    xInternalSim        : BOOL := TRUE;     // TRUE = PRG_Sim drives inputs; Python sim sets FALSE
    xSimPlugLine        : BOOL;             // plugged discharge line
    xSimMotorFaultA     : BOOL;             // P-101A VFD fault
    xSimOverloadA       : BOOL;             // P-101A overload (dense slurry / bearing)
    xSimLT101Fail       : BOOL;             // LT-101 open-circuit signal failure
    xSimHighInflow      : BOOL;             // upstream surge (needs lag pump)
    xSimCloseSuctionB   : BOOL;             // P-101B suction valve closed
END_VAR
