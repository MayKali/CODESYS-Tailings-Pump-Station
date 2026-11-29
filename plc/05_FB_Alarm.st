// =====================================================================
// OBJECT: POU > Function Block, Structured Text   NAME: FB_Alarm
// =====================================================================

// ------------------------- DECLARATION (top pane) -------------------------
FUNCTION_BLOCK FB_Alarm
VAR_INPUT
    xCondition  : BOOL;             // alarm condition
    tOnDelay    : TIME := T#2S;     // on-delay to filter nuisance alarms
    xAck        : BOOL;             // acknowledge (rising edge)
    xInhibit    : BOOL;             // suppress (e.g. equipment out of service)
END_VAR
VAR_OUTPUT
    xActive     : BOOL;             // alarm condition present
    xUnacked    : BOOL;             // not yet acknowledged by operator
    xNewAlarm   : BOOL;             // one-scan pulse on activation
END_VAR
VAR
    tonDelay    : TON;
    rtAck       : R_TRIG;
    xActivePrev : BOOL;
END_VAR

// ----------------------- IMPLEMENTATION (bottom pane) ---------------------
// ISA-18.2 style alarm: on-delay, latched unacknowledged state.
// An alarm that returns to normal stays "unacked" until the operator acks it.
tonDelay(IN := xCondition AND NOT xInhibit, PT := tOnDelay);
xActive := tonDelay.Q;

xNewAlarm := xActive AND NOT xActivePrev;
IF xNewAlarm THEN
    xUnacked := TRUE;
END_IF

rtAck(CLK := xAck);
IF rtAck.Q THEN
    xUnacked := FALSE;
END_IF

xActivePrev := xActive;
