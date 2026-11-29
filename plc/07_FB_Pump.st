// =====================================================================
// OBJECT: POU > Function Block, Structured Text   NAME: FB_Pump
// Reusable VFD pump block: permissives, latched trips, auto/manual,
// state reporting, run hours. One instance per pump.
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
FUNCTION_BLOCK FB_Pump
VAR_INPUT
    xAutoCmd            : BOOL;             // run request from sequence
    rAutoSpeed          : REAL;             // % speed from sequence / PID
    xManualMode         : BOOL;
    xManStart           : BOOL;             // operator start (pulse)
    xManStop            : BOOL;             // operator stop (pulse)
    rManSpeed           : REAL := 60.0;     // % manual speed
    xRunFbk             : BOOL;             // VFD running
    xSuctionOpen        : BOOL;             // permissive: suction valve open
    xMotorFault         : BOOL;             // VFD / motor fault
    rCurrent            : REAL;             // A
    rFlow               : REAL;             // m3/h discharge header flow
    xInterlock          : BOOL;             // non-latching stop (e.g. LALL dry run)
    xReset              : BOOL;             // reset latched trips (pulse)
    rDt                 : REAL := 0.1;      // s
    rMinSpeed           : REAL := 30.0;     // %
    rCurrentTrip        : REAL := 100.0;    // A
    rLowFlowTrip        : REAL := 150.0;    // m3/h
    rLowFlowMinSpeed    : REAL := 60.0;     // % low-flow trip only armed above this speed
    tLowFlowDelay       : TIME := T#10S;
    tFailToStart        : TIME := T#5S;
END_VAR
VAR_OUTPUT
    xRunCmd             : BOOL;
    rSpeedCmd           : REAL;
    xAvailable          : BOOL;
    xTripped            : BOOL;
    iTripCode           : INT;      // 0 none,1 motor fault,2 overcurrent,3 fail to start,4 low discharge flow
    iState              : INT;      // 0 stopped,1 starting,2 running,3 stopping,4 tripped,5 not available
    rRunHours           : REAL;
END_VAR
VAR
    xManRun             : BOOL;
    xRequest            : BOOL;
    rSpeedReq           : REAL;
    tonFailStart        : TON;
    tonLowFlow          : TON;
    tonOverCurrent      : TON;
    rtManStart          : R_TRIG;
    rtManStop           : R_TRIG;
    rtReset             : R_TRIG;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
// ---------- 1. Trip detection (latched until reset) ----------
tonFailStart(IN := xRunCmd AND NOT xRunFbk, PT := tFailToStart);
tonLowFlow(IN := xRunFbk AND (rSpeedCmd >= rLowFlowMinSpeed) AND (rFlow < rLowFlowTrip), PT := tLowFlowDelay);
tonOverCurrent(IN := xRunFbk AND (rCurrent > rCurrentTrip), PT := T#1S);

IF NOT xTripped THEN
    IF xMotorFault THEN
        iTripCode := 1;
    ELSIF tonOverCurrent.Q THEN
        iTripCode := 2;
    ELSIF tonFailStart.Q THEN
        iTripCode := 3;
    ELSIF tonLowFlow.Q THEN
        iTripCode := 4;
    END_IF
    xTripped := (iTripCode <> 0);
END_IF

rtReset(CLK := xReset);
IF rtReset.Q AND xTripped AND NOT xMotorFault THEN
    xTripped := FALSE;
    iTripCode := 0;
END_IF

// ---------- 2. Availability (permissives) ----------
xAvailable := xSuctionOpen AND NOT xTripped AND NOT xInterlock;

// ---------- 3. Command source ----------
rtManStart(CLK := xManStart);
rtManStop(CLK := xManStop);
IF xManualMode THEN
    IF rtManStart.Q THEN
        xManRun := TRUE;
    END_IF
    IF rtManStop.Q THEN
        xManRun := FALSE;
    END_IF
    xRequest := xManRun;
    rSpeedReq := rManSpeed;
ELSE
    xRequest := xAutoCmd;
    rSpeedReq := rAutoSpeed;
    xManRun := xRunCmd;         // bumpless auto -> manual: pump keeps running
END_IF

IF NOT xAvailable THEN
    xManRun := FALSE;           // after a trip or interlock the operator must restart deliberately
END_IF

xRunCmd := xRequest AND xAvailable;
IF xRunCmd THEN
    rSpeedCmd := LIMIT(rMinSpeed, rSpeedReq, 100.0);
ELSE
    rSpeedCmd := 0.0;
END_IF

// ---------- 4. State and run hours ----------
IF xTripped THEN
    iState := 4;
ELSIF NOT xAvailable THEN
    iState := 5;
ELSIF xRunCmd AND xRunFbk THEN
    iState := 2;
ELSIF xRunCmd THEN
    iState := 1;
ELSIF xRunFbk THEN
    iState := 3;
ELSE
    iState := 0;
END_IF

IF xRunFbk THEN
    rRunHours := rRunHours + rDt / 3600.0;
END_IF
