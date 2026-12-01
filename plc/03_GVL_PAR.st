// =====================================================================
// OBJECT: Global Variable List   NAME: GVL_PAR
// Engineering parameters: alarm limits, sequence settings, trip limits.
// =====================================================================
{attribute 'qualified_only'}
VAR_GLOBAL
    // ---------- Logic revision ----------
    iLogicRev           : INT := 3;         // increment on every logic change; run_fat.py refuses to
                                            // test a PLC that reports a different revision

    // ---------- LT-101 ----------
    rLevelSpan          : REAL := 4.0;      // m   calibrated range 0-4 m
    rLevelBadLow        : REAL := -0.2;     // m   below = signal failure (open circuit / <3.6 mA)
    rLevelBadHigh       : REAL := 4.2;      // m   above = signal failure (>20.8 mA)

    // ---------- Level alarm limits (see alarm rationalization table) ----------
    rLAHH               : REAL := 3.6;      // m   high-high: divert inlet XV-100
    rLAH                : REAL := 3.2;      // m
    rLAL                : REAL := 0.8;      // m
    rLALL               : REAL := 0.5;      // m   low-low: dry-run interlock stops pumps
    rLevelDB            : REAL := 0.1;      // m   alarm deadband

    // ---------- Lead / lag sequence ----------
    rLeadStart          : REAL := 1.5;      // m   lead pump start level
    rLeadStop           : REAL := 0.9;      // m   lead pump stop level
    rLagStartOffset     : REAL := 0.3;      // m   above SP, with lead at >=95 %, to start lag
    tLagStartDelay      : TIME := T#20S;
    tLagStopDelay       : TIME := T#30S;
    rRotateTime_s       : REAL := 600.0;    // s   duty rotation (10 min for demo; 24 h in a real plant)
    rLagStartSpeed      : REAL := 95.0;     // %   LIC-101 output above which the lag pump may start
    rLagStopSpeed       : REAL := 60.0;     // %   LIC-101 output below which the lag pump stops
                                            //     (FAT finding F1: was 55 %, too close to the ~51-55 %
                                            //      two-pump operating point, so the lag never stopped)

    // ---------- LT-101 signal conditioning ----------
    rLevelFilterTime    : REAL := 3.0;      // s   first-order PV filter for LIC-101
                                            //     (FAT finding F2: unfiltered noise x Kp gave +/-2 % VFD jitter)

    // ---------- Pumps ----------
    rMinSpeed           : REAL := 30.0;     // %   VFD minimum speed
    rStartSpeed         : REAL := 60.0;     // %   speed on start before PID takes over
    rFAL                : REAL := 150.0;    // m3/h low discharge flow (plugged line)
    rCurrentTrip        : REAL := 100.0;    // A   motor overcurrent trip

    // ---------- Alarm on-delays, index = alarm number ----------
    atAlmDelay          : ARRAY[1..12] OF TIME := [T#1S, T#2S, T#2S, T#1S, T#1S, T#5S,
                                                   T#0S, T#0S, T#2S, T#2S, T#1S, T#5S];
END_VAR
