// =====================================================================
// OBJECT: POU > Program, Structured Text   NAME: PRG_Main
// TK-101 tailings sump: level control LIC-101, lead/lag P-101A/B,
// interlocks, alarms. Called from PLC_PRG (MainTask, 100 ms).
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
PROGRAM PRG_Main
VAR CONSTANT
    cfDt            : REAL := 0.1;      // s, MainTask interval must be T#100MS
    ciNumAlarms     : INT := 12;
END_VAR
VAR
    // Equipment
    fbP101A         : FB_Pump;
    fbP101B         : FB_Pump;
    fbLIC101        : FB_PI;

    // Limit detectors
    fbLimLAHH       : FB_LimitHyst;
    fbLimLAH        : FB_LimitHyst;
    fbLimLAL        : FB_LimitHyst;
    fbLimLALL       : FB_LimitHyst;
    fbLimFAL        : FB_LimitHyst;

    // Alarms
    afbAlm          : ARRAY[1..12] OF FB_Alarm;
    axAlmCond       : ARRAY[1..12] OF BOOL;
    i               : INT;
    iCntActive      : INT;
    iCntUnacked     : INT;

    // Level
    rLevel          : REAL;
    rLevelFilt      : REAL;     // filtered level for LIC-101
    xFiltInit       : BOOL;
    rLevelPct       : REAL;
    xLevelBad       : BOOL;

    // Interlocks
    xDryRunIlk      : BOOL;     // LALL - stop pumps, auto-clears on recovery
    xHighHighIlk    : BOOL;     // LAHH - divert inlet, latched until reset

    // Sequence
    xLeadRunReq     : BOOL;
    xLagRunReq      : BOOL;
    tonLagStart     : TON;
    tonLagStop      : TON;
    rLeadRunSinceSwap : REAL;   // s
    xLeadAvail      : BOOL;
    xLagAvail       : BOOL;
    xLeadRunning    : BOOL;
    xAnyRunning     : BOOL;
    xReqA           : BOOL;
    xReqB           : BOOL;
    rTrack          : REAL;
    rAutoSpeed      : REAL;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
// ================= 0. Plant model (fallback, inside PLC) =================
IF GVL_HMI.xInternalSim THEN
    PRG_Sim();
END_IF

// ================= 1. Mode selection =================
IF GVL_HMI.xCmdAuto THEN
    GVL_HMI.xAutoMode := TRUE;
END_IF
IF GVL_HMI.xCmdManual THEN
    GVL_HMI.xAutoMode := FALSE;
END_IF

// ================= 2. LT-101 level measurement and validation =================
rLevel := GVL_IO.AI_LT101_Level;
xLevelBad := (rLevel < GVL_PAR.rLevelBadLow) OR (rLevel > GVL_PAR.rLevelBadHigh);
// First-order filter for the control PV (held at last good value while the signal is bad)
IF NOT xLevelBad THEN
    IF NOT xFiltInit THEN
        rLevelFilt := rLevel;
        xFiltInit := TRUE;
    ELSE
        rLevelFilt := rLevelFilt + (rLevel - rLevelFilt) * cfDt / (GVL_PAR.rLevelFilterTime + cfDt);
    END_IF
END_IF
rLevelPct := rLevelFilt / GVL_PAR.rLevelSpan * 100.0;

// ================= 3. Limit detection with deadband =================
fbLimLAHH(rValue := rLevel, rLimit := GVL_PAR.rLAHH, rDeadband := GVL_PAR.rLevelDB, xHigh := TRUE);
fbLimLAH (rValue := rLevel, rLimit := GVL_PAR.rLAH,  rDeadband := GVL_PAR.rLevelDB, xHigh := TRUE);
fbLimLAL (rValue := rLevel, rLimit := GVL_PAR.rLAL,  rDeadband := GVL_PAR.rLevelDB, xHigh := FALSE);
fbLimLALL(rValue := rLevel, rLimit := GVL_PAR.rLALL, rDeadband := GVL_PAR.rLevelDB, xHigh := FALSE);
fbLimFAL (rValue := GVL_IO.AI_FT101_Flow, rLimit := GVL_PAR.rFAL, rDeadband := 20.0, xHigh := FALSE);

// ================= 4. Interlocks =================
// Dry-run protection: stop both pumps on low-low level (clears when level recovers)
xDryRunIlk := fbLimLALL.xOut AND NOT xLevelBad;

// High-high: close XV-100 to divert inflow; latched until operator reset below LAH
IF fbLimLAHH.xOut AND NOT xLevelBad THEN
    xHighHighIlk := TRUE;
ELSIF GVL_HMI.xCmdReset AND NOT fbLimLAH.xOut THEN
    xHighHighIlk := FALSE;
END_IF

// ================= 5. Lead / lag selection and duty rotation =================
xAnyRunning := GVL_IO.DI_P101A_RunFbk OR GVL_IO.DI_P101B_RunFbk;

IF GVL_HMI.iLeadPump = 1 THEN
    xLeadAvail := fbP101A.xAvailable;
    xLagAvail := fbP101B.xAvailable;
    xLeadRunning := GVL_IO.DI_P101A_RunFbk;
ELSE
    xLeadAvail := fbP101B.xAvailable;
    xLagAvail := fbP101A.xAvailable;
    xLeadRunning := GVL_IO.DI_P101B_RunFbk;
END_IF

IF xLeadRunning THEN
    rLeadRunSinceSwap := rLeadRunSinceSwap + cfDt;
END_IF

// Swap lead on failure (failover) or when duty-rotation time has elapsed
IF GVL_HMI.xAutoMode AND xLagAvail
   AND ((NOT xLeadAvail) OR (rLeadRunSinceSwap >= GVL_PAR.rRotateTime_s AND NOT xLagRunReq)) THEN
    IF GVL_HMI.iLeadPump = 1 THEN
        GVL_HMI.iLeadPump := 2;
    ELSE
        GVL_HMI.iLeadPump := 1;
    END_IF
    rLeadRunSinceSwap := 0.0;
END_IF

// Lead pump start / stop on level (hysteresis); hold last state on bad measurement
IF NOT xLevelBad THEN
    IF rLevel > GVL_PAR.rLeadStart THEN
        xLeadRunReq := TRUE;
    ELSIF rLevel < GVL_PAR.rLeadStop THEN
        xLeadRunReq := FALSE;
    END_IF
END_IF

// Lag pump: start when lead is near max and level still high; stop when demand falls
tonLagStart(IN := xLeadRunning AND (fbLIC101.rOut >= GVL_PAR.rLagStartSpeed)
                  AND (rLevel > GVL_HMI.rLevelSP + GVL_PAR.rLagStartOffset),
            PT := GVL_PAR.tLagStartDelay);
tonLagStop(IN := xLagRunReq AND (fbLIC101.rOut < GVL_PAR.rLagStopSpeed) AND NOT xHighHighIlk,
           PT := GVL_PAR.tLagStopDelay);
IF tonLagStart.Q OR xHighHighIlk THEN
    xLagRunReq := TRUE;
ELSIF tonLagStop.Q OR NOT xLeadRunReq THEN
    xLagRunReq := FALSE;
END_IF

IF GVL_HMI.iLeadPump = 1 THEN
    xReqA := xLeadRunReq;
    xReqB := xLagRunReq;
ELSE
    xReqA := xLagRunReq;
    xReqB := xLeadRunReq;
END_IF

// ================= 6. Level control LIC-101 =================
IF xLevelBad THEN
    rTrack := fbLIC101.rOut;                // freeze output on bad PV
ELSIF NOT GVL_HMI.xAutoMode THEN
    IF GVL_HMI.iLeadPump = 1 THEN           // bumpless manual -> auto
        rTrack := GVL_HMI.rManSpeedA;
    ELSE
        rTrack := GVL_HMI.rManSpeedB;
    END_IF
ELSE
    rTrack := GVL_PAR.rStartSpeed;          // start speed until lead pump proves running
END_IF

fbLIC101(
    xEnable := GVL_HMI.xAutoMode AND xLeadRunning AND NOT xLevelBad,
    rPV := rLevelPct,
    rSP := GVL_HMI.rLevelSP / GVL_PAR.rLevelSpan * 100.0,
    rKp := GVL_HMI.rKp,
    rTi := GVL_HMI.rTi,
    xDirectActing := TRUE,
    rOutMin := GVL_PAR.rMinSpeed,
    rOutMax := 100.0,
    rTrackValue := rTrack,
    rDt := cfDt);

IF xHighHighIlk THEN
    rAutoSpeed := 100.0;                    // high-high: all available pumps at full speed
ELSE
    rAutoSpeed := fbLIC101.rOut;
END_IF

// ================= 7. Pumps =================
fbP101A(
    xAutoCmd := xReqA, rAutoSpeed := rAutoSpeed,
    xManualMode := NOT GVL_HMI.xAutoMode,
    xManStart := GVL_HMI.xCmdStartA, xManStop := GVL_HMI.xCmdStopA,
    rManSpeed := GVL_HMI.rManSpeedA,
    xRunFbk := GVL_IO.DI_P101A_RunFbk, xSuctionOpen := GVL_IO.DI_HV101A_Open,
    xMotorFault := GVL_IO.DI_P101A_Fault, rCurrent := GVL_IO.AI_P101A_Current,
    rFlow := GVL_IO.AI_FT101_Flow,
    xInterlock := xDryRunIlk, xReset := GVL_HMI.xCmdReset,
    rDt := cfDt, rMinSpeed := GVL_PAR.rMinSpeed,
    rCurrentTrip := GVL_PAR.rCurrentTrip, rLowFlowTrip := GVL_PAR.rFAL);

fbP101B(
    xAutoCmd := xReqB, rAutoSpeed := rAutoSpeed,
    xManualMode := NOT GVL_HMI.xAutoMode,
    xManStart := GVL_HMI.xCmdStartB, xManStop := GVL_HMI.xCmdStopB,
    rManSpeed := GVL_HMI.rManSpeedB,
    xRunFbk := GVL_IO.DI_P101B_RunFbk, xSuctionOpen := GVL_IO.DI_HV101B_Open,
    xMotorFault := GVL_IO.DI_P101B_Fault, rCurrent := GVL_IO.AI_P101B_Current,
    rFlow := GVL_IO.AI_FT101_Flow,
    xInterlock := xDryRunIlk, xReset := GVL_HMI.xCmdReset,
    rDt := cfDt, rMinSpeed := GVL_PAR.rMinSpeed,
    rCurrentTrip := GVL_PAR.rCurrentTrip, rLowFlowTrip := GVL_PAR.rFAL);

// In auto, manual speed setpoints track the running speed (bumpless auto -> manual)
IF GVL_HMI.xAutoMode THEN
    IF fbP101A.xRunCmd THEN GVL_HMI.rManSpeedA := fbP101A.rSpeedCmd; END_IF
    IF fbP101B.xRunCmd THEN GVL_HMI.rManSpeedB := fbP101B.rSpeedCmd; END_IF
END_IF

// ================= 8. Alarms (numbering matches alarm rationalization table) =================
axAlmCond[1]  := fbLimLAHH.xOut AND NOT xLevelBad;                  // LAHH-101
axAlmCond[2]  := fbLimLAH.xOut AND NOT xLevelBad;                   // LAH-101
axAlmCond[3]  := fbLimLAL.xOut AND NOT xLevelBad;                   // LAL-101
axAlmCond[4]  := fbLimLALL.xOut AND NOT xLevelBad;                  // LALL-101
axAlmCond[5]  := xLevelBad;                                         // LT-101 signal failure
axAlmCond[6]  := fbLimFAL.xOut AND xAnyRunning
                 AND ((fbP101A.rSpeedCmd >= 60.0) OR (fbP101B.rSpeedCmd >= 60.0)); // FAL-101
axAlmCond[7]  := fbP101A.xTripped;                                  // P-101A trip
axAlmCond[8]  := fbP101B.xTripped;                                  // P-101B trip
axAlmCond[9]  := NOT GVL_IO.DI_HV101A_Open;                         // HV-101A not open
axAlmCond[10] := NOT GVL_IO.DI_HV101B_Open;                         // HV-101B not open
axAlmCond[11] := NOT fbP101A.xAvailable AND NOT fbP101B.xAvailable
                 AND NOT xDryRunIlk;                                // no pump available
axAlmCond[12] := GVL_IO.DO_XV100_Close AND NOT GVL_IO.DI_XV100_Closed; // XV-100 failed to close

iCntActive := 0;
iCntUnacked := 0;
FOR i := 1 TO ciNumAlarms DO
    afbAlm[i](xCondition := axAlmCond[i], tOnDelay := GVL_PAR.atAlmDelay[i], xAck := GVL_HMI.xCmdAck);
    GVL_HMI.axAlmActive[i] := afbAlm[i].xActive;
    GVL_HMI.axAlmUnacked[i] := afbAlm[i].xUnacked;
    IF afbAlm[i].xActive THEN iCntActive := iCntActive + 1; END_IF
    IF afbAlm[i].xUnacked THEN iCntUnacked := iCntUnacked + 1; END_IF
END_FOR

// ================= 9. Outputs =================
GVL_IO.DO_P101A_Run   := fbP101A.xRunCmd;
GVL_IO.AO_P101A_Speed := fbP101A.rSpeedCmd;
GVL_IO.DO_P101B_Run   := fbP101B.xRunCmd;
GVL_IO.AO_P101B_Speed := fbP101B.rSpeedCmd;
GVL_IO.DO_XV100_Close := xHighHighIlk;

// ================= 10. Status to HMI =================
GVL_HMI.iStateA := fbP101A.iState;
GVL_HMI.iStateB := fbP101B.iState;
GVL_HMI.iTripA := fbP101A.iTripCode;
GVL_HMI.iTripB := fbP101B.iTripCode;
GVL_HMI.rRunHoursA := fbP101A.rRunHours;
GVL_HMI.rRunHoursB := fbP101B.rRunHours;
GVL_HMI.rPidOut := fbLIC101.rOut;
GVL_HMI.xInletDiverted := xHighHighIlk;
GVL_HMI.xDryRunIlk := xDryRunIlk;
GVL_HMI.iAlmCountActive := iCntActive;
GVL_HMI.iAlmCountUnacked := iCntUnacked;

// ================= 11. Clear one-shot HMI commands =================
GVL_HMI.xCmdAuto := FALSE;
GVL_HMI.xCmdManual := FALSE;
GVL_HMI.xCmdStartA := FALSE;
GVL_HMI.xCmdStopA := FALSE;
GVL_HMI.xCmdStartB := FALSE;
GVL_HMI.xCmdStopB := FALSE;
GVL_HMI.xCmdReset := FALSE;
GVL_HMI.xCmdAck := FALSE;
