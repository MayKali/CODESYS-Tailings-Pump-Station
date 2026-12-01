// =====================================================================
// OBJECT: POU > Function Block, Structured Text   NAME: FB_PI
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
FUNCTION_BLOCK FB_PI
VAR_INPUT
    xEnable         : BOOL;
    rPV             : REAL;             // process variable, % of span
    rSP             : REAL;             // setpoint, % of span
    rKp             : REAL := 5.0;      // proportional gain, %out per %error
    rTi             : REAL := 120.0;    // integral time, s (0 = P only)
    xDirectActing   : BOOL := TRUE;     // TRUE: output rises when PV > SP (pump-out level control)
    rOutMin         : REAL := 0.0;
    rOutMax         : REAL := 100.0;
    rTrackValue     : REAL;             // output to hold while disabled (bumpless transfer)
    rDt             : REAL := 0.1;      // s, call interval
END_VAR
VAR_OUTPUT
    rOut            : REAL;
    xAtLimit        : BOOL;
END_VAR
VAR
    rError          : REAL;
    rP              : REAL;
    rIntegral       : REAL;
    rIncrement      : REAL;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
// PI controller with conditional-integration anti-windup and bumpless transfer.
IF xDirectActing THEN
    rError := rPV - rSP;
ELSE
    rError := rSP - rPV;
END_IF
rP := rKp * rError;

IF NOT xEnable THEN
    // Preload the integral so the output equals the track value when enabled.
    // Clamped to the output range: with a large error the transfer is then not bumpless,
    // but the controller acts on the real error instead of carrying a huge negative integral
    // (FAT finding F3: unclamped preload of about -115 % drove the pumps to minimum speed
    //  while the level was 0.85 m above setpoint after a high-high event).
    rIntegral := LIMIT(rOutMin, LIMIT(rOutMin, rTrackValue, rOutMax) - rP, rOutMax);
    rOut := LIMIT(rOutMin, rP + rIntegral, rOutMax);
    xAtLimit := FALSE;
    RETURN;
END_IF

IF rTi > 0.0 THEN
    rIncrement := rKp * rError * rDt / rTi;
    // Anti-windup: stop integrating if it would push further into saturation
    IF NOT (((rP + rIntegral + rIncrement) > rOutMax AND rIncrement > 0.0)
         OR ((rP + rIntegral + rIncrement) < rOutMin AND rIncrement < 0.0)) THEN
        rIntegral := rIntegral + rIncrement;
    END_IF
END_IF
rIntegral := LIMIT(rOutMin, rIntegral, rOutMax);    // integrator clamping

rOut := LIMIT(rOutMin, rP + rIntegral, rOutMax);
xAtLimit := (rOut >= rOutMax) OR (rOut <= rOutMin);
