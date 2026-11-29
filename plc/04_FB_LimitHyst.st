// =====================================================================
// OBJECT: POU > Function Block, language Structured Text   NAME: FB_LimitHyst
// Paste the DECLARATION part into the top editor pane and the
// IMPLEMENTATION part into the bottom pane.
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
FUNCTION_BLOCK FB_LimitHyst
VAR_INPUT
    rValue      : REAL;
    rLimit      : REAL;
    rDeadband   : REAL;
    xHigh       : BOOL := TRUE;     // TRUE = high limit, FALSE = low limit
END_VAR
VAR_OUTPUT
    xOut        : BOOL;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
// Limit detector with deadband so alarms don't chatter around the limit.
IF xHigh THEN
    IF rValue > rLimit THEN
        xOut := TRUE;
    ELSIF rValue < rLimit - rDeadband THEN
        xOut := FALSE;
    END_IF
ELSE
    IF rValue < rLimit THEN
        xOut := TRUE;
    ELSIF rValue > rLimit + rDeadband THEN
        xOut := FALSE;
    END_IF
END_IF
