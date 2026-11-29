// =====================================================================
// OBJECT: POU > Program, Structured Text   NAME: PRG_Sim
// Fallback plant model inside the PLC. Used when GVL_HMI.xInternalSim
// is TRUE. The Python simulator uses the same equations plus noise.
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
PROGRAM PRG_Sim
VAR CONSTANT
    cfDt            : REAL := 0.1;      // s, must match MainTask interval
    cfArea          : REAL := 12.0;     // m2 sump cross-section
    cfQmaxPump      : REAL := 720.0;    // m3/h per pump at 100 % speed
    cfNoFlowSpeed   : REAL := 25.0;     // % speed needed to overcome static head
    cfInflowNom     : REAL := 430.0;    // m3/h nominal slurry inflow
END_VAR
VAR
    rLevel          : REAL := 1.8;      // m
    rT              : REAL;             // s, simulation time
    rInflow         : REAL;             // m3/h
    rQa             : REAL;
    rQb             : REAL;
    rQout           : REAL;
    rSa             : REAL;             // speed fraction 0-1
    rSb             : REAL;
    tonStartA       : TON;
    tonStartB       : TON;
    xRunA           : BOOL;
    xRunB           : BOOL;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
rT := rT + cfDt;

// ---------- Inflow: nominal with slow swing; diverted when XV-100 closed ----------
rInflow := cfInflowNom + 60.0 * SIN(rT / 120.0);
IF GVL_HMI.xSimHighInflow THEN
    rInflow := rInflow + 450.0;
END_IF
IF GVL_IO.DO_XV100_Close THEN
    rInflow := 0.0;
END_IF
GVL_IO.DI_XV100_Closed := GVL_IO.DO_XV100_Close;

// ---------- VFD / motor: running 1.5 s after command unless faulted ----------
GVL_IO.DI_P101A_Fault := GVL_HMI.xSimMotorFaultA;
GVL_IO.DI_P101B_Fault := FALSE;
tonStartA(IN := GVL_IO.DO_P101A_Run AND NOT GVL_IO.DI_P101A_Fault, PT := T#1500MS);
tonStartB(IN := GVL_IO.DO_P101B_Run AND NOT GVL_IO.DI_P101B_Fault, PT := T#1500MS);
xRunA := tonStartA.Q;
xRunB := tonStartB.Q;
GVL_IO.DI_P101A_RunFbk := xRunA;
GVL_IO.DI_P101B_RunFbk := xRunB;
GVL_IO.DI_HV101A_Open := TRUE;
GVL_IO.DI_HV101B_Open := NOT GVL_HMI.xSimCloseSuctionB;

// ---------- Pump flow (linear above static-head speed) ----------
rSa := LIMIT(0.0, (GVL_IO.AO_P101A_Speed - cfNoFlowSpeed) / (100.0 - cfNoFlowSpeed), 1.0);
rSb := LIMIT(0.0, (GVL_IO.AO_P101B_Speed - cfNoFlowSpeed) / (100.0 - cfNoFlowSpeed), 1.0);
rQa := SEL(xRunA, 0.0, cfQmaxPump * rSa);
rQb := SEL(xRunB AND GVL_IO.DI_HV101B_Open, 0.0, cfQmaxPump * rSb);
rQout := rQa + rQb;
IF xRunA AND xRunB THEN
    rQout := rQout * 0.85;          // shared header losses with two pumps
END_IF
IF GVL_HMI.xSimPlugLine THEN
    rQout := rQout * 0.1;
END_IF

// ---------- Mass balance: dh/dt = (Qin - Qout) / A ----------
rLevel := rLevel + (rInflow - rQout) / 3600.0 * cfDt / cfArea;
rLevel := LIMIT(0.0, rLevel, 4.0);

// ---------- Instruments ----------
IF GVL_HMI.xSimLT101Fail THEN
    GVL_IO.AI_LT101_Level := -0.5;  // under-range, as with a broken 4-20 mA loop
ELSE
    GVL_IO.AI_LT101_Level := rLevel;
END_IF
GVL_IO.AI_FT101_Flow := rQout;

// Motor current ~ speed cubed (affinity law)
rSa := GVL_IO.AO_P101A_Speed / 100.0;
rSb := GVL_IO.AO_P101B_Speed / 100.0;
GVL_IO.AI_P101A_Current := SEL(xRunA, 0.0, 15.0 + 75.0 * rSa * rSa * rSa);
GVL_IO.AI_P101B_Current := SEL(xRunB, 0.0, 15.0 + 75.0 * rSb * rSb * rSb);
IF GVL_HMI.xSimOverloadA AND xRunA THEN
    GVL_IO.AI_P101A_Current := GVL_IO.AI_P101A_Current + 70.0;
END_IF

IF xRunA OR xRunB THEN
    GVL_IO.AI_PT101_Press := 80.0 + 320.0 * MAX(rSa, rSb) * MAX(rSa, rSb);
    IF GVL_HMI.xSimPlugLine THEN
        GVL_IO.AI_PT101_Press := GVL_IO.AI_PT101_Press * 1.4;
    END_IF
ELSE
    GVL_IO.AI_PT101_Press := 0.0;
END_IF
