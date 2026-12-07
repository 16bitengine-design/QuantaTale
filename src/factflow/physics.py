"""Real behaviour behind the pictures: small physics models that decide what a simulated part is doing.

A model's visuals are driven by numbers worked out here, not painted to suit the story: the colour of a pipe's flow is the
temperature of the fluid in it, and the speed of the dots follows whether that fluid is gas or liquid. Each model keeps its
``SOURCES`` and ``SIMPLIFICATIONS`` so the system never claims more accuracy than the equations give, and the tests check the
numbers against published values.

Models are simplified on purpose (straight-line fits to refrigerant tables, no pressure drops); they are right in shape and
order of magnitude, and labelled as simplified, never as engineering-grade.
"""
from __future__ import annotations

import math
from typing import Any

# --- Temperature to colour (shared by every model that shows heat) -------------------------------------------------------
_SCALE = [(-25.0, (47, 128, 237)), (0.0, (159, 224, 255)), (25.0, (255, 209, 102)), (45.0, (255, 140, 60)), (65.0, (255, 59, 48))]


def temperature_colour(celsius: float) -> str:
    """Cold blue through warm yellow to hot red, as ``#rrggbb``."""
    t = max(_SCALE[0][0], min(_SCALE[-1][0], celsius))
    for (t0, c0), (t1, c1) in zip(_SCALE, _SCALE[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            return "#" + "".join(f"{round(a + (b - a) * k):02x}" for a, b in zip(c0, c1))
    return "#%02x%02x%02x" % _SCALE[-1][1]


# --- Refrigerant R-134a vapour-compression cycle ---------------------------------------------------------------------------
SOURCES = {
    "refrigeration_cycle": [
        "Saturation pressures of R-134a: 101.3 kPa at -26.4 C, 292.8 kPa at 0 C, 571.7 kPa at 20 C, 1016.6 kPa at 40 C "
        "(standard refrigerant property tables, e.g. NIST REFPROP / ASHRAE Fundamentals).",
        "Cycle: ideal vapour-compression refrigeration cycle (evaporator, compressor, condenser, expansion valve) as in "
        "Cengel & Boles, Thermodynamics, chapter on refrigeration cycles.",
    ],
}
SIMPLIFICATIONS = {
    "refrigeration_cycle": "Enthalpies are straight-line fits to the R-134a tables; compression uses an isentropic-efficiency "
                           "of 0.75 and a constant vapour heat capacity; no pressure drops or heat leaks in the pipes.",
}

_SAT_POINTS = [(-26.4, 101.3), (0.0, 292.8), (20.0, 571.7), (40.0, 1016.6)]  # (C, kPa)


def _fit_saturation() -> tuple[float, float]:
    """Least-squares line for ln(P) against 1/T(K): the Clausius-Clapeyron form, which fits the table points closely."""
    xs = [1 / (c + 273.15) for c, _ in _SAT_POINTS]
    ys = [math.log(p) for _, p in _SAT_POINTS]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - b * mx, b


_A, _B = _fit_saturation()


def saturation_pressure_kpa(celsius: float) -> float:
    """R-134a saturation pressure (kPa) at a temperature (C)."""
    return math.exp(_A + _B / (celsius + 273.15))


def _hf(c: float) -> float:  # saturated liquid enthalpy, kJ/kg (IIR reference: 200 at 0 C)
    return 200.0 + 1.41 * c


def _hg(c: float) -> float:  # saturated vapour enthalpy, kJ/kg
    return 398.6 + 0.52 * c


def refrigeration_cycle(evaporator_c: float = -10.0, condenser_c: float = 40.0, superheat_k: float = 5.0,
                        isentropic_efficiency: float = 0.75, cp_vapour: float = 0.95) -> dict[str, Any]:
    """The four points of the cycle and what each part of the machine is doing.

    Returns state per point (temperature, pressure, phase), heat moved, work, COP, and ``parts``: for each model part the
    temperature of the fluid entering and leaving it, its phase and a relative flow speed.
    """
    if not evaporator_c < condenser_c:
        raise ValueError("The evaporator must be colder than the condenser.")
    p_low, p_high = saturation_pressure_kpa(evaporator_c), saturation_pressure_kpa(condenser_c)
    t_low_k = evaporator_c + superheat_k + 273.15
    h1 = _hg(evaporator_c) + cp_vapour * superheat_k  # leaves the evaporator as slightly superheated vapour
    work_s = cp_vapour * t_low_k * ((p_high / p_low) ** 0.1 - 1)  # ideal gas, k about 1.11: (k-1)/k = 0.1
    work = work_s / isentropic_efficiency
    t_discharge = evaporator_c + superheat_k + work / cp_vapour
    h3 = _hf(condenser_c)  # leaves the condenser as saturated liquid
    h4 = h3  # the valve does no work and takes no heat: enthalpy is unchanged while pressure drops
    quality = (h4 - _hf(evaporator_c)) / (_hg(evaporator_c) - _hf(evaporator_c))
    q_cold, q_hot = h1 - h4, h1 + work - h3
    return {
        "pressure_kpa": {"low": p_low, "high": p_high},
        "points": {"1_evaporator_exit": {"c": evaporator_c + superheat_k, "phase": "gas"},
                   "2_compressor_exit": {"c": t_discharge, "phase": "gas"},
                   "3_condenser_exit": {"c": condenser_c, "phase": "liquid"},
                   "4_valve_exit": {"c": evaporator_c, "phase": "mix", "vapour_fraction": quality}},
        "heat_taken_in": q_cold, "heat_given_out": q_hot, "work": work, "cop": q_cold / work,
        "parts": {
            "hot_pipe": {"from_c": t_discharge, "to_c": t_discharge - 2, "phase": "gas", "speed": 1.3},
            "condenser": {"from_c": t_discharge - 2, "to_c": condenser_c, "phase": "gas to liquid", "speed": 0.9},
            "liquid_pipe": {"from_c": condenser_c, "to_c": condenser_c, "phase": "liquid", "speed": 0.6},
            "cold_pipe": {"from_c": evaporator_c, "to_c": evaporator_c, "phase": "mix", "speed": 0.6},
            "evaporator": {"from_c": evaporator_c, "to_c": evaporator_c + superheat_k, "phase": "liquid to gas", "speed": 0.9},
            "return_pipe": {"from_c": evaporator_c + superheat_k, "to_c": evaporator_c + superheat_k + 6, "phase": "gas", "speed": 1.3},
        },
    }


def cabinet_temperature(minutes: float, start_c: float = 25.0, target_c: float = 4.0, time_constant_min: float = 90.0) -> float:
    """Food/cabinet temperature after running for ``minutes``: exponential approach (Newton's law of cooling)."""
    return target_c + (start_c - target_c) * math.exp(-minutes / time_constant_min)


# What a model's parts do over time (one entry per physics name): food that cools by Newton's law. The video runs the
# cooling as a time-lapse so that "hours later" can be seen in a minute: TIMELAPSE_MINUTES of real time over the whole video.
THERMAL = {"refrigeration_cycle": {"food": (25.0, 4.0, 90.0), "milk": (25.0, 4.0, 90.0), "jar": (25.0, 4.0, 90.0)}}
TIMELAPSE_MINUTES = 180.0


def _mix(a: str, b: str, k: float) -> str:
    ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(ca, cb))


def apply_thermal(name: str | None, objects: list[dict[str, Any]], t: float, duration: float,
                  starts: dict[str, float] | None = None) -> None:
    """Tint thermal parts by their temperature in the time-lapse: warm when the part is first explained, cold and bluish by the end."""
    for o in objects:
        spec = THERMAL.get(name or "", {}).get(o["id"])
        if spec:
            start, target, tau = spec
            t0 = (starts or {}).get(o["id"], 0.0)
            c = cabinet_temperature(max(0.0, t - t0) / max(duration - t0, 1e-6) * TIMELAPSE_MINUTES, start, target, tau)
            k = (start - c) / (start - target)  # 0 = still warm, 1 = fully cold
            o["color"] = _mix(_mix(o["color"], "#ffb066", 0.45), _mix(o["color"], "#8fd0ff", 0.45), k)


PHYSICS = {"refrigeration_cycle": refrigeration_cycle}


def apply_physics(name: str, objects: dict[str, dict[str, Any]]) -> None:
    """Set each part's flow colours and speed from the model's physics (in place). Unknown names change nothing."""
    run = PHYSICS.get(name)
    if run is None:
        return
    for pid, st in run()["parts"].items():
        if pid in objects:
            objects[pid]["flow"] = {"from": temperature_colour(st["from_c"]), "to": temperature_colour(st["to_c"])}
            objects[pid]["flow_speed"] = st["speed"]
