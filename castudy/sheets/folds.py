"""Units whose sheet also covers other units (R1 plan P2).

A fold lends its pages and topics to the host unit's sheet: `brief` includes them (marked as
folded) and checks K2, K5 and K6 treat them as part of the unit. The same mechanism serves a
chapter that needs one sheet over several units.
"""

FOLDS: dict[str, list[str]] = {
    # Chapter 13: units 1 (introduction) and 2 (definitions), 5 pages, fold into unit 3
    "P1/M5/C13/U3": ["P1/M5/C13/U1", "P1/M5/C13/U2"],
}
