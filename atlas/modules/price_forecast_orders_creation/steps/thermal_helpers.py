"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Pure helpers for the thermal step, ported from Prometheus ``functions.py``.
"""

import math

from pendulum import DateTime, Duration, duration

from atlas import AbstractTimeseries
from atlas.enums import OrderType
from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.modules.price_forecast_orders_creation.input_objects.order import OrderPFOC
from atlas.modules.price_forecast_orders_creation.input_objects.thermal import ThermalPFOC


def value_or(timeseries: AbstractTimeseries | None, time: DateTime, default: float = 0.0) -> float:
    """
    Value of ``timeseries`` at ``time``, or ``default`` if the series is None or has no value there.

    Used for reads outside the orders time frame (previous day, next day), where Prometheus
    silently read whatever was there.
    """
    if timeseries is None:
        return default
    try:
        return timeseries.get_value(time)
    except (KeyError, ValueError):
        return default


# =============================================================================
# Online / shutdown sequences
# =============================================================================


def extract_online_sequences(
    dispatch: AbstractTimeseries, orders_time: list[DateTime], epsilon: float
) -> list[list[DateTime]]:
    """Consecutive timesteps of ``orders_time`` where the unit produces (``|dispatch| >= epsilon``)."""
    sequences: list[list[DateTime]] = []
    current: list[DateTime] = []
    for time in orders_time:
        if abs(dispatch.get_value(time)) < epsilon:
            if current:
                sequences.append(current)
            current = []
        else:
            current.append(time)
    if current:
        sequences.append(current)
    return sequences


def extract_shutdown_sequences(
    equipment: ThermalPFOC,
    online_sequences: list[list[DateTime]],
    orders_time: list[DateTime],
    timestep: Duration,
    epsilon: float,
) -> list[list[DateTime]]:
    """
    Offline sequences that follow a period where the unit was online:

    - any offline sequence after the unit has been online at least once in ``orders_time``;
    - the offline sequence starting at the first timestep, only if the unit produced at some
      point in the 24 hours before it.
    """
    online_times = {time for sequence in online_sequences for time in sequence}

    def was_online_previous_day(time: DateTime) -> bool:
        t = time - duration(hours=24)
        while t < time:
            if abs(value_or(equipment.antares_dispatch, t)) > epsilon:
                return True
            t = t + timestep
        return False

    sequences: list[list[DateTime]] = []
    current: list[DateTime] = []
    after_online = False  # "first_shutdown" in Prometheus

    for time in orders_time:
        if time in online_times:
            if current:
                sequences.append(current)
            after_online = True
            current = []
            continue

        if time == orders_time[0]:
            after_online = was_online_previous_day(time)
            if after_online:
                current.append(time)
        elif after_online:
            current.append(time)

    if current:
        sequences.append(current)
    return sequences


# =============================================================================
# Prices
# =============================================================================


def get_q_inflex_flex(
    inelastic: bool, minimum_power: float, antares_min_gen: float, antares_nodu: float, antares_dispatch: float
) -> tuple[float, float]:
    """(inflexible volume, flexible volume) of the dispatch."""
    q_inflex = antares_min_gen if inelastic else minimum_power * antares_nodu
    return q_inflex, antares_dispatch - q_inflex


def split_buy_sell(available_load: float, qmax: float) -> tuple[float, float]:
    """
    (q_buy, q_sell): the part of ``qmax`` that can still be netted from the area load is
    formulated as demand, the rest as a sell order.
    """
    # Prometheus did not clamp: a negative flexible volume (dispatch < Pmin * NODU) became a negative
    # demand, which gave load back to the area and reduced the thermal demand.
    qmax = max(qmax, 0.0)
    if available_load >= qmax:
        return qmax, 0.0
    if available_load > 0:
        return available_load, qmax - available_load
    return 0.0, qmax


def compute_base_inflex_price(
    equipment: ThermalPFOC, minimum_power: float, time: DateTime, horizon_hours: float
) -> float:
    """
    Inflexible price of a Base unit: assumed always online, so its startup cost is subtracted.
    Additional opportunity costs from shutting down are added later on in the module through another function.
    """
    denominator = minimum_power * horizon_hours if minimum_power != 0 else horizon_hours
    return equipment.variable_cost.get_value(time) - equipment.startup_cost.get_value(time) / denominator


def compute_peak_inflex_price(
    equipment: ThermalPFOC, minimum_power: float, time: DateTime, timestep_hours: float
) -> float:
    """Inflexible price of a Peak unit: the startup cost is paid on every single timestep."""
    denominator = minimum_power * timestep_hours if minimum_power != 0 else timestep_hours
    return equipment.variable_cost.get_value(time) + equipment.startup_cost.get_value(time) / denominator


def compute_intermediate_inflex_price(
    equipment: ThermalPFOC,
    online_sequence: list[DateTime],
    start_date: DateTime,
    penultimate_date: DateTime,
    timestep: Duration,
    epsilon: float,
) -> float:
    """
    Common inflexible price of an Intermediate unit over an online sequence.
    The startup cost is added if the sequence induces a startup, subtracted if it avoids one
    (unit already online before ``start_date``).
    """
    first_date = online_sequence[0]
    last_date = online_sequence[-1]
    timestep_hours = timestep.total_hours()
    minimum_power = equipment.minimum_power.get_value(first_date)

    def price(n_steps: int, sign: int) -> float:
        hours = n_steps * timestep_hours
        denominator = minimum_power * hours if minimum_power != 0 else hours
        return (
            equipment.variable_cost.get_value(first_date)
            + sign * equipment.startup_cost.get_value(first_date) / denominator
        )

    already_online = first_date == start_date and value_or(equipment.antares_dispatch, first_date - timestep) > epsilon
    if already_online:
        return price(len(online_sequence), -1)

    if last_date == penultimate_date:
        # The online sequence can spill over the next day (capped at 24h)
        added_length = 0
        still_online = True
        while still_online:
            added_length += 1
            next_time = last_date + timestep * (added_length - 1)
            if abs(value_or(equipment.antares_dispatch, next_time)) < epsilon:
                still_online = False
            if added_length * timestep_hours >= 24:
                still_online = False
        return price(len(online_sequence) + added_length, +1)

    return price(len(online_sequence), +1)


def apply_opportunity_cost(price: float, opportunity_cost: float, volume: float, sequence_hours: float) -> float:
    """Spreads ``opportunity_cost`` over ``volume`` and ``sequence_hours``."""
    if volume > 0 and sequence_hours > 0:
        return price - opportunity_cost / (volume * sequence_hours)
    return price


def compute_opportunity_cost_over_next_day(
    equipment: ThermalPFOC,
    sequence: list[DateTime],
    price_forecast: ForecastingMatrix | LazyForecastingMatrix | None,
    forecast_execution_date: DateTime,
    end_date: DateTime,
) -> float:
    """
    Gains lost the next day when stopping at the end of ``sequence`` forces the unit to stay off
    (because of its minimum time off) after ``end_date``.

    Hours with missing data are ignored.
    """
    minimum_time_off = equipment.minimum_time_off or duration()
    off_until = sequence[-1] + minimum_time_off
    if off_until < end_date or price_forecast is None:
        return 0.0

    prices = price_forecast.get_forecast(forecast_execution_date, end_date, off_until, "1h")

    potential_gain = 0.0
    time = end_date
    while time <= off_until:
        price = value_or(prices, time, default=float("nan"))
        variable_cost = value_or(equipment.variable_cost, time, default=float("nan"))
        maximum_power = value_or(equipment.maximum_power, time, default=float("nan"))
        gain = (price - variable_cost) * maximum_power
        if not math.isnan(gain):  # missing data
            potential_gain += gain
        time = time + duration(hours=1)

    return max(potential_gain, 0.0)


# =============================================================================
# Couplings
# =============================================================================


def build_idr_pair(
    inflex_orders: dict[DateTime, OrderPFOC],
    flex_orders: dict[DateTime, list[OrderPFOC]] | None,
    time_a: DateTime,
    time_b: DateTime,
) -> list[OrderPFOC] | None:
    """
    Orders to link with an IDENTICAL_RATIO coupling between ``time_a`` and ``time_b``: the inflexible
    order if any, else the first flexible one. None if a side is missing, or if one order is a
    demand (Buy) and the other a bid (Sell).
    """

    def pick(time: DateTime) -> OrderPFOC | None:
        if time in inflex_orders:
            return inflex_orders[time]
        if flex_orders and time in flex_orders:
            return flex_orders[time][0]
        return None

    order_a = pick(time_a)
    order_b = pick(time_b)
    if order_a is None or order_b is None:
        return None
    if (order_a.order_type == OrderType.Buy) != (order_b.order_type == OrderType.Buy):
        return None
    return [order_a, order_b]
