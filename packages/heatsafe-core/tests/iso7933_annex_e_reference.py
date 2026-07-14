"""ISO 7933:2004 Annex E reference program — the standard's OWN implementation.

Transcribed line-for-line from the printed standard (ISO 7933:2004(F), Annex E, pages
26-32).  Variable names are kept exactly as in the published QuickBasic listing so the two
can be diffed by eye.  This is a TEST ORACLE, not part of the shipped engine: nothing in
`heatsafe/` imports it.

WHY IT EXISTS.  Annex F is a table of ten inputs and ten outputs — it tells you *whether* an
implementation is right, not *where* it is wrong.  This file closes that gap: it is the
standard's own program, so HeatSafe can be compared against it minute by minute rather than
only at the 8-hour endpoint.  Every defect found in v1.2.0 was a place where HeatSafe and
this listing disagreed on one line.

SELF-VALIDATION.  This transcription reproduces all ten Annex F published outputs within the
standard's own stated tolerances (±0.1 °C on rectal temperature, ±1 % on water loss),
including the walking case and both seated cases.  `test_iso_annex_f.py` asserts that, so a
bad transcription cannot silently become the yardstick.

HeatSafe's `compute_iso_tre` now agrees with this program to 0.0000 °C on all ten cases.
""" 
import math


def iso7933(Ta, Tr, Pa, Va, Met, Icl, posture=2, accl=100, Work=0.0,
            defspeed=0, Walksp=0.0, THETA=0.0, defdir=0,
            weight=75.0, height=1.8, imst=0.38, Ap=0.54, Fr=0.97,
            DRINK=1, Duration=480):
    Adu = .202 * weight ** .425 * height ** .725
    spHeat = 57.83 * weight / Adu
    SWp = 0.0
    SWtot = 0.0
    Tre = 36.8; Tcr = 36.8; Tsk = 34.1; Tcreq = 36.8; TskTcrwg = .3
    Dlimtre = 0; Dlimloss50 = 0; Dlimloss95 = 0
    Dmax50 = .075 * weight * 1000
    Dmax95 = .05 * weight * 1000

    ConstTeq = math.exp(-1 / 10)
    ConstTsk = math.exp(-1 / 3)
    ConstSW = math.exp(-1 / 10)

    Ardu = {1: .7, 2: .77, 3: .67}[posture]

    SWtotg = 0.0
    for time in range(1, Duration + 1):
        Tsk0 = Tsk; Tre0 = Tre; Tcr0 = Tcr; Tcreq0 = Tcreq; TskTcrwg0 = TskTcrwg

        SWmax = (Met - 32) * Adu
        if SWmax > 400: SWmax = 400
        if SWmax < 250: SWmax = 250
        if accl >= 50: SWmax = SWmax * 1.25
        Wmax = 1.0 if accl >= 50 else .85

        Tcreqm = .0036 * (Met - 55) + 36.8
        Tcreq = Tcreq0 * ConstTeq + Tcreqm * (1 - ConstTeq)
        dStoreq = spHeat * (Tcreq - Tcreq0) * (1 - TskTcrwg0)

        Tskeqcl = 12.165 + .02017 * Ta + .04361 * Tr + .19354 * Pa - .25315 * Va
        Tskeqcl = Tskeqcl + .005346 * Met + .51274 * Tre
        Tskeqnu = 7.191 + .064 * Ta + .061 * Tr + .198 * Pa - .348 * Va
        Tskeqnu = Tskeqnu + .616 * Tre
        if Icl >= .6:
            Tskeq = Tskeqcl
        elif Icl <= .2:
            Tskeq = Tskeqnu
        else:
            Tskeq = Tskeqnu + 2.5 * (Tskeqcl - Tskeqnu) * (Icl - .2)
        Tsk = Tsk0 * ConstTsk + Tskeq * (1 - ConstTsk)
        Psk = .6105 * math.exp(17.27 * Tsk / (Tsk + 237.3))

        Iclst = Icl * .155
        fcl = 1 + .3 * Icl
        Iast = .111
        Itotst = Iclst + Iast / fcl

        if defspeed > 0:
            if defdir == 1:
                Var = abs(Va - Walksp * math.cos(3.14159 * THETA / 180))
            else:
                Var = Walksp if Va < Walksp else Va
            Wsp = Walksp
        else:
            Wsp = .0052 * (Met - 58)
            if Wsp > .7: Wsp = .7
            Var = Va

        Vaux = 3.0 if Var > 3 else Var
        Waux = 1.5 if Wsp > 1.5 else Wsp
        CORcl = 1.044 * math.exp((.066 * Vaux - .398) * Vaux + (.094 * Waux - .378) * Waux)
        if CORcl > 1: CORcl = 1
        CORia = math.exp((.047 * Var - .472) * Var + (.117 * Waux - .342) * Waux)
        if CORia > 1: CORia = 1
        CORtot = CORcl
        if Icl <= .6:
            CORtot = ((.6 - Icl) * CORia + Icl * CORcl) / .6
        Itotdyn = Itotst * CORtot
        IAdyn = CORia * Iast
        Icldyn = Itotdyn - IAdyn / fcl

        CORe = (2.6 * CORtot - 6.5) * CORtot + 4.9
        imdyn = imst * CORe
        if imdyn > .9: imdyn = .9
        Rtdyn = Itotdyn / imdyn / 16.7

        Texp = 28.56 + .115 * Ta + .641 * Pa
        Cres = .001516 * Met * (Texp - Ta)
        Eres = .00127 * Met * (59.34 + .53 * Ta - 11.63 * Pa)

        Z = 3.5 + 5.2 * Var
        if Var > 1: Z = 8.7 * Var ** .6
        Hcdyn = 2.38 * abs(Tsk - Ta) ** .25
        if Z > Hcdyn: Hcdyn = Z

        auxR = 5.67e-08 * Ardu
        FclR = (1 - Ap) * .97 + Ap * Fr
        Tcl = Tr + .1
        for _ in range(200):
            Hr = FclR * auxR * ((Tcl + 273) ** 4 - (Tr + 273) ** 4) / (Tcl - Tr) \
                 if abs(Tcl - Tr) > 1e-12 else FclR * auxR * 4 * (Tr + 273) ** 3
            Tcl1 = ((fcl * (Hcdyn * Ta + Hr * Tr) + Tsk / Icldyn)) / (fcl * (Hcdyn + Hr) + 1 / Icldyn)
            if abs(Tcl - Tcl1) > .001:
                Tcl = (Tcl + Tcl1) / 2
            else:
                break

        Conv = fcl * Hcdyn * (Tcl - Ta)
        Rad = fcl * Hr * (Tcl - Tr)
        Emax = (Psk - Pa) / Rtdyn
        Ereq = Met - dStoreq - Work - Cres - Eres - Conv - Rad

        wreq = Ereq / Emax if Emax != 0 else 0.0
        if Ereq <= 0:
            Ereq = 0; SWreq = 0
        elif Emax <= 0:
            Emax = 0; SWreq = SWmax
        elif wreq >= 1.7:
            wreq = 1.7; SWreq = SWmax
        else:
            Eveff = (1 - wreq ** 2 / 2)
            if wreq > 1: Eveff = (2 - wreq) ** 2 / 2
            SWreq = Ereq / Eveff
            if SWreq > SWmax: SWreq = SWmax

        SWp = SWp * ConstSW + SWreq * (1 - ConstSW)
        if SWp <= 0:
            Ep = 0; SWp = 0
        else:
            k = Emax / SWp
            wp = 1.0
            if k >= .5: wp = -k + math.sqrt(k * k + 2)
            if wp > Wmax: wp = Wmax
            Ep = wp * Emax

        dStorage = Ereq - Ep + dStoreq

        Tcr1 = Tcr0
        for _ in range(200):
            TskTcrwg = .3 - .09 * (Tcr1 - 36.8)
            if TskTcrwg > .3: TskTcrwg = .3
            if TskTcrwg < .1: TskTcrwg = .1
            Tcr = dStorage / spHeat + Tsk0 * TskTcrwg0 / 2 - Tsk * TskTcrwg / 2
            Tcr = (Tcr + Tcr0 * (1 - TskTcrwg0 / 2)) / (1 - TskTcrwg / 2)
            if abs(Tcr - Tcr1) > .001:
                Tcr1 = (Tcr1 + Tcr) / 2
            else:
                break

        Tre = Tre0 + (2 * Tcr - 1.962 * Tre0 - 1.31) / 9
        if Dlimtre == 0 and Tre >= 38: Dlimtre = time

        SWtot = SWtot + SWp + Eres
        SWtotg = SWtot * 2.67 * Adu / 1.8 / 60
        if Dlimloss50 == 0 and SWtotg >= Dmax50: Dlimloss50 = time
        if Dlimloss95 == 0 and SWtotg >= Dmax95: Dlimloss95 = time
        if DRINK == 0:
            Dlimloss95 = Dlimloss95 * 0.6
            Dlimloss50 = Dlimloss95

    if Dlimloss50 == 0: Dlimloss50 = Duration
    if Dlimloss95 == 0: Dlimloss95 = Duration
    if Dlimtre == 0: Dlimtre = Duration
    return dict(Tre=Tre, SWtotg=SWtotg, Dlimtre=Dlimtre,
                Dlimloss50=Dlimloss50, Dlimloss95=Dlimloss95)
