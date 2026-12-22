"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from dataclasses import dataclass

from pendulum import DateTime, duration

from atlas import AbstractScenarioMatrix, AbstractTimeseries, Timeseries
from atlas.enums import CouplingType, LoadType, OrderType, ThermalStrategy
from atlas.modules.price_forecast_orders_creation.input_objects.order import OrderPFOC
from atlas.modules.price_forecast_orders_creation.input_objects.order_coupling import OrderCouplingPFOC
from atlas.modules.price_forecast_orders_creation.input_objects.thermal import ThermalPFOC
from atlas.modules.price_forecast_orders_creation.steps.abstract_step import AbstractOrderStep, StepResult
from atlas.modules.price_forecast_orders_creation.steps.thermal_helpers import (
    apply_opportunity_cost,
    build_idr_pair,
    compute_base_inflex_price,
    compute_intermediate_inflex_price,
    compute_opportunity_cost_over_next_day,
    compute_peak_inflex_price,
    extract_online_sequences,
    extract_shutdown_sequences,
    get_q_inflex_flex,
    split_buy_sell,
    value_or,
)

SATURATION_PRICE = -490.99
# Identical ratio coupling schema for Intermediate units: hour -> reference hour (offset from start_date)
INTERMEDIATE_COUPLING_SCHEMA: dict[int, int] = {
    1: 0, 2: 0, 3: 0,
    5: 4, 6: 4, 7: 4,
    9: 8, 10: 8, 11: 8,
    13: 12, 14: 12, 15: 12,
    17: 16, 18: 16, 19: 16,
    21: 20, 22: 20, 23: 20,
}  # fmt: skip

DATE_FORMAT = "DD_MM_YYYY_HH_mm_ss"


@dataclass
class Baselines:
    """
    Baseline generation timeseries of one (portfolio, fuel). They are shared and consumed
    (mutated) by all the units of the group, in merit order.
    """

    global_: AbstractTimeseries | None = None
    inflex: AbstractTimeseries | None = None
    flex: AbstractTimeseries | None = None
    max_modulation: AbstractTimeseries | None = None


class ThermalStep(AbstractOrderStep):

    def formulate(self) -> StepResult:
        """
        Creates all orders for thermal equipments. It reproduces in a simplified way the DayAhead Orders
        formulation process, taking into account unit strategies, potential startups and opportunity costs.
        Additionnaly, long term market commitments are included by formulating as 'Buy' orders thermal generation
        already sold in long term markets.
        """
        self._result = StepResult()
        self._remaining_load: dict[str, AbstractTimeseries] = {}
        self._init_area_load()

        # First of all, we identify all equipments subject to area-wide baseline generation
        # The following naming convention is assumed for all baseling generation timeseries in
        # the corresponding scenario matrix: {Fuel_type}_{additional_info}
        baseline_matrices = {}
        for portfolio in self.dataset.portfolio:
            if portfolio.baseline_generation is not None and len(portfolio.baseline_generation.index) > 0:
                baseline_matrices[portfolio.name] = portfolio.baseline_generation

        # Units subject to a baseline generation are formulated afterward, grouped by (portfolio, fuel)
        groups: dict[tuple[str, str], list[ThermalPFOC]] = {}
        for equipment in self.dataset.thermal:
            matrix = baseline_matrices.get(equipment.portfolio.name)

            # For the first case, the equipment is stored in baseline_generation_dict for the corresponding area and fuel
            if matrix is not None and equipment.fuel in {index.split("_")[0] for index in matrix.index}:
                groups.setdefault((equipment.portfolio.name, equipment.fuel), []).append(equipment)
                continue

            # Standard case
            self._formulate_unit(equipment, Baselines())

        for (portfolio_name, fuel), equipments in groups.items():
            matrix = baseline_matrices[portfolio_name]

            # Retrieve the existing baseline generation sub-timeseries
            baselines = Baselines(
                global_=self._baseline_timeseries(matrix, fuel),
                inflex=self._baseline_timeseries(matrix, f"{fuel}_Inflex"),
                flex=self._baseline_timeseries(matrix, f"{fuel}_Flex"),
                max_modulation=self._baseline_timeseries(matrix, f"{fuel}_Maximum_Modulation_Weekly"),
            )
            # Merit order: cheapest units consume the baseline first
            for equipment in sorted(equipments, key=lambda e: (self._average(e.variable_cost), e.name)):
                self._formulate_unit(equipment, baselines)

        return self._result

    # -------------------------------------------------------------------------
    # Area state: remaining Base load and thermal demand
    # -------------------------------------------------------------------------

    def _init_area_load(self) -> None:
        """Remaining Base load (positive) per market area, from which thermal demand is netted."""
        for load in self.dataset.load:
            if load.load_type != LoadType.BASE_LOAD or load.maximum_power_forecast is None:
                continue
            area = load.portfolio.market_area.name
            if area not in self.dataset.thermal_demand:
                self.dataset.thermal_demand[area] = Timeseries.from_index(
                    self.parameters.temporal.start_date,
                    self.parameters.temporal.timestep,
                    self.parameters.penultimate_date,
                    default_value=0,
                )

            forecast = -load.maximum_power_forecast.get_forecast(
                self.parameters.temporal.execution_date,
                self.parameters.temporal.start_date,
                self.parameters.penultimate_date,
                self.parameters.temporal.timestep,
            )
            self._remaining_load[area] = (
                forecast if area not in self._remaining_load else self._remaining_load[area] + forecast
            )

    def _remaining_load_for(self, area: str) -> AbstractTimeseries:
        """Areas without Base load have no load to net demand from."""
        if area not in self._remaining_load:
            self._remaining_load[area] = Timeseries.from_index(
                self.parameters.temporal.start_date,
                self.parameters.temporal.timestep,
                self.parameters.penultimate_date,
                default_value=0,
            )
        return self._remaining_load[area]

    def _net_from_load(self, area: str, time: DateTime, volume: float) -> None:
        """Moves ``volume`` from the area Base load to the thermal demand."""
        remaining_load = self._remaining_load_for(area)
        remaining_load.set_value(time, remaining_load.get_value(time) - volume)

        if area not in self.dataset.thermal_demand:
            self.dataset.thermal_demand[area] = Timeseries.from_index(
                self.parameters.temporal.start_date,
                self.parameters.temporal.timestep,
                self.parameters.penultimate_date,
                default_value=0,
            )
        thermal_demand = self.dataset.thermal_demand[area]
        thermal_demand.set_value(time, thermal_demand.get_value(time) + volume)

    # -------------------------------------------------------------------------
    # Unit formulation
    # -------------------------------------------------------------------------

    def _formulate_unit(self, equipment: ThermalPFOC, baselines: Baselines) -> None:
        """ Triggers the correct dispatch function, based on the equipment Strategy """
        strategy = equipment.strategy
        inelastic = self._is_inelastic(equipment)

        if strategy == ThermalStrategy.PEAK:
            online_sequences = [[time] for time in self.orders_time]
        else:
            online_sequences = extract_online_sequences(equipment.antares_dispatch, self.orders_time, self.parameters.epsilon)

        shutdown_sequences: list[list[DateTime]] = []
        if strategy != ThermalStrategy.PEAK and self.parameters.with_base_thermal_demand:
            shutdown_sequences = extract_shutdown_sequences(
                    equipment,
                    online_sequences,
                    self.orders_time,
                    self.parameters.temporal.timestep,
                    self.parameters.epsilon,
                )

        coupling_schema = None
        if strategy == ThermalStrategy.INTERMEDIATE:
            coupling_schema = INTERMEDIATE_COUPLING_SCHEMA

        for online_sequence in online_sequences:
            inflex_orders, flex_orders = self._formulate_online_sequence(
                equipment, online_sequence, baselines, inelastic
            )
            self._create_couplings(equipment, online_sequence, inflex_orders, flex_orders)

        # Only formulate shutdown demand if the unit has long term market commitments over the current day
        lt_commitment = equipment.long_term_markets_commitment
        if lt_commitment is not None and max(value_or(lt_commitment, t) for t in self.orders_time) > 0:
            self._formulate_shutdown_demand(equipment, shutdown_sequences, coupling_schema)

    def _formulate_online_sequence(
        self,
        equipment: ThermalPFOC,
        sequence: list[DateTime],
        baselines: Baselines,
        inelastic: bool,
    ) -> tuple[dict[DateTime, OrderPFOC], dict[DateTime, list[OrderPFOC]]]:
        parameters = self.parameters
        strategy = equipment.strategy
        area = equipment.portfolio.market_area.name
        remaining_load = self._remaining_load_for(area)
        timestep_hours = parameters.temporal.timestep.total_hours()

        inflex_orders: dict[DateTime, OrderPFOC] = {}
        flex_orders: dict[DateTime, list[OrderPFOC]] = {}

        # Opportunity costs, not applied to Peak units
        sequence_hours = (sequence[-1] - sequence[0]).total_hours()
        opportunity_cost = 0.0
        if strategy != ThermalStrategy.PEAK and parameters.with_opportunity_costs and sequence_hours > 0:
            opportunity_cost = self._opportunity_cost(equipment, sequence)

        # Inflexible price: common to the sequence for Intermediate units, computed per timestep otherwise
        inflex_price = 0.0

        # Compute the base inflex price for Intermediate units (Base units are dealt with later on)
        if strategy == ThermalStrategy.INTERMEDIATE:
            inflex_price = compute_intermediate_inflex_price(
                equipment,
                sequence,
                parameters.temporal.start_date,
                parameters.penultimate_date,
                parameters.temporal.timestep,
                parameters.epsilon,
            )

        base_ts = baselines.inflex if baselines.inflex is not None else baselines.global_

        # Before the loop on times, we check if the unit is subject to "Maximum_Modulation_Weekly"
        # (that needs to be worded in that way in BaselineGeneration matrix)
        is_full_capacity_week = (
            baselines.max_modulation is not None
            and value_or(baselines.max_modulation, parameters.temporal.start_date) == 1
        )

        # - Loop on times in online_sequence
        for time in sequence:

            # Compute time_specific variables to avoid excessive get_value calls
            dispatch = equipment.antares_dispatch.get_value(time)
            minimum_power = equipment.minimum_power.get_value(time)
            antares_mingen = equipment.antares_min_gen.get_value(time)
            nodu = equipment.antares_nodu.get_value(time)

            q_inflex, q_flex = get_q_inflex_flex(
                inelastic, minimum_power, antares_mingen, nodu, dispatch
            )

            # If the unit is subject to "Maximum_Modulation_Weekly", a simple formulation process is done
            if is_full_capacity_week:
                self._formulate_saturation(equipment, time, minimum_power, nodu, dispatch, base_ts, baselines.flex)
                continue

            # ---- Inflexible order (and baseline generation)
            if inelastic:
                inflex_order = self._order(
                    equipment, time, OrderType.Sell, parameters.thermal_inelastic_price, q_inflex, q_inflex, "_inflex"
                )
                if inflex_order is not None:
                    inflex_orders[time] = inflex_order
            else:
                if strategy == ThermalStrategy.BASE:
                    horizon_hours = (parameters.temporal.end_date - parameters.temporal.start_date).total_hours()
                    inflex_price = compute_base_inflex_price(equipment, minimum_power, time, horizon_hours)
                elif strategy == ThermalStrategy.PEAK:
                    inflex_price = compute_peak_inflex_price(equipment, minimum_power, time, timestep_hours)

                if base_ts is not None and base_ts.get_value(time) > 0:
                    # [0, AntaresDispatch] is split in 3 parts (some can be empty):
                    # - q_inflex [0, Pmin]: inflexible at the inelastic price, as long as the baseline is not 0
                    # - q_flex_baseline [Pmin, min(Baseline, AntaresDispatch)]: flexible at the inelastic price
                    # - q_flex [Baseline, AntaresDispatch]: goes through the usual formulation below
                    q_inflex = minimum_power * nodu

                    if baselines.flex is not None:
                        q_flex_baseline = max(0.0, min(dispatch - q_inflex, baselines.flex.get_value(time)))
                    else:
                        q_flex_baseline = max(0.0, min(dispatch, base_ts.get_value(time)) - q_inflex)
                    q_flex = max(0.0, dispatch - (q_inflex + q_flex_baseline))

                    if q_inflex > 0:
                        baseline_order = self._order(
                            equipment,
                            time,
                            OrderType.Sell,
                            parameters.thermal_inelastic_price,
                            q_inflex,
                            q_inflex,
                            "_inflex_baseline",
                        )
                        if baseline_order is not None:
                            inflex_orders[time] = baseline_order
                        base_ts.set_value(time, max(0.0, base_ts.get_value(time) - q_inflex))

                        # FIXME - can't we just call "continue"? on top of setting it to 0
                        # Reset q_inflex to 0, to avoid a duplication during the standard order formulation
                        q_inflex = 0

                    if q_flex_baseline > 0:
                        flex_baseline_order = self._order(
                            equipment,
                            time,
                            OrderType.Sell,
                            parameters.thermal_inelastic_price,
                            0,
                            q_flex_baseline,
                            "_flex_baseline",
                        )
                        if flex_baseline_order is not None:
                            flex_orders[time] = [flex_baseline_order]
                        if baselines.flex is not None:
                            baselines.flex.set_value(time, max(0.0, baselines.flex.get_value(time) - q_flex_baseline))

                # FIXME if q_inflex==0 - can't we just call "continue"?
                # Opportunity costs (only for Base units for now)
                if strategy == ThermalStrategy.BASE and parameters.with_opportunity_costs and q_inflex > 0:
                    inflex_price = apply_opportunity_cost(inflex_price, opportunity_cost, q_inflex, sequence_hours)

                if (
                    parameters.with_base_thermal_demand
                    and equipment.long_term_markets_commitment.get_value(time) > 0
                    and 0 < q_inflex <= remaining_load.get_value(time)
                ):
                    # The whole inflexible part is formulated as demand (indivisible),
                    # regardless of the actual LongTermMarketsCommitment value
                    inflex_order = self._order(
                        equipment, time, OrderType.Buy, inflex_price, q_inflex, q_inflex, "_inflex_demand"
                    )
                    self._net_from_load(area, time, q_inflex)
                else:
                    inflex_order = self._order(
                        equipment, time, OrderType.Sell, inflex_price, q_inflex, q_inflex, "_inflex"
                    )
                if inflex_order is not None:
                    inflex_orders[time] = inflex_order

            # ---- Flexible order
            flex_price = equipment.variable_cost.get_value(time)
            if parameters.with_base_thermal_demand:
                # LT markets commitment are updated according to the inflex part submitted
                q_buy, q_sell = split_buy_sell(remaining_load.get_value(time), q_flex)
                flex_buy = self._order(equipment, time, OrderType.Buy, flex_price, 0, q_buy, "_flex_demand")
                flex_sell = self._order(equipment, time, OrderType.Sell, flex_price, 0, q_sell, "_flex")
                self._net_from_load(area, time, q_buy)
                valid_orders = [order for order in (flex_sell, flex_buy) if order is not None]
                if valid_orders:
                    flex_orders[time] = valid_orders
            else:
                flex_sell = self._order(equipment, time, OrderType.Sell, flex_price, 0, q_flex, "_flex")
                if flex_sell is not None:
                    flex_orders[time] = [flex_sell]

        return inflex_orders, flex_orders

    def _formulate_saturation(
        self,
        equipment: ThermalPFOC,
        time: DateTime,
        minimum_power: float,
        nodu: float,
        dispatch: float,
        base_ts: AbstractTimeseries | None,
        flex_baseline: AbstractTimeseries | None,
    ) -> None:
        # If the unit is subject to "Maximum_Modulation_Weekly", a simple formulation process is done
        q_inflex = minimum_power * nodu;
        self._order(equipment, time, OrderType.Sell, SATURATION_PRICE, q_inflex, q_inflex, "_inflex_saturation")

        # We update base_ts similarly to the standard case
        base_ts.set_value(time, max(0.0, base_ts.get_value(time) - q_inflex))

        # - Flex order
        q_flex = dispatch - q_inflex
        self._order(equipment, time, OrderType.Sell, SATURATION_PRICE, 0, q_flex, "_flex_saturation")
        if flex_baseline is not None:
            flex_baseline.set_value(time, max(0.0, flex_baseline.get_value(time) - q_flex))

    def _formulate_shutdown_demand(
        self,
        equipment: ThermalPFOC,
        shutdown_sequences: list[list[DateTime]],
        coupling_schema: dict[int, int] | None,
    ) -> None:
        """
            Formulates shutdown demand orders, that occur in the following circumstances.
            For any time that the unit is not dispatched by Antares (which is defined by
            being part of a shutdown sequence), but still has positive LongTermMarketsCommitment,
            'Buy' orders are generated. They represent the equipment having sold energy in long term
            markets, and succesfully buying it back for cheaper on the day-ahead market (resulting in
            a null dispatch after the DA market).
            Theoretically, these orders should be in the money and accepted by the Clearing stage.
        """
        parameters = self.parameters
        area = equipment.portfolio.market_area.name
        remaining_load = self._remaining_load_for(area)
        timestep_hours = parameters.temporal.timestep.total_hours()

        shutdown_orders: dict[DateTime, OrderPFOC] = {}  # as in Prometheus, shared between sequences

        for sequence in shutdown_sequences:
            if not sequence:
                continue

            opportunity_cost = self._opportunity_cost(equipment, sequence) if parameters.with_opportunity_costs else 0.0
            sequence_hours = (sequence[-1] - sequence[0]).total_hours() + timestep_hours

            for time in sequence:
                qmax = max(
                    equipment.maximum_power.get_value(time),
                    value_or(equipment.long_term_markets_commitment, time),
                )
                if qmax <= 0 or remaining_load.get_value(time) < qmax:
                    continue

                price = equipment.variable_cost.get_value(time) - equipment.startup_cost.get_value(time) / (
                    qmax * sequence_hours
                )
                if parameters.with_opportunity_costs:
                    price = apply_opportunity_cost(price, opportunity_cost, qmax, sequence_hours)

                order = self._order(equipment, time, OrderType.Buy, price, qmax, qmax, "_shutdown_demand")
                if order is not None:
                    shutdown_orders[time] = order
                self._net_from_load(area, time, qmax)

            if equipment.strategy == ThermalStrategy.INTERMEDIATE:
                self._create_couplings(equipment, sequence, shutdown_orders, None, True, coupling_schema)
            elif equipment.strategy == ThermalStrategy.BASE:
                self._create_couplings(equipment, sequence, shutdown_orders, None, True, None)

    # -------------------------------------------------------------------------
    # Couplings
    # -------------------------------------------------------------------------

    def _create_couplings(
        self,
        equipment: ThermalPFOC,
        sequence: list[DateTime],
        inflex_orders: dict[DateTime, OrderPFOC],
        flex_orders: dict[DateTime, list[OrderPFOC]] | None,
        is_shutdown: bool = False,
        coupling_schema: dict[int, int] | None = None,
    ) -> None:
        """
        Creates all couplings, depending on the unit type:
        - Parent_Children (PC)
        - Identical_Ratio (IDR)
        - Exclusion (EXCL)

        coupling_ref_dict: if given as input, the corresponding schema is used for intermediate units.
        """
        parameters = self.parameters
        formated_execution_date = parameters.temporal.execution_date.format(DATE_FORMAT)
        first_date = sequence[0]
        last_date = sequence[-1]

        for index, time in enumerate(sequence):
            formatted_time = time.format(DATE_FORMAT)

            # ---- Identical ratio
            if equipment.strategy != ThermalStrategy.PEAK:
                if coupling_schema is not None:
                    # FIXME
                    # If the overall sequence is not exactly time_index, we may have issues when
                    # applying the coupling ref dict. In that case, we fall back to having no coupling_ref_dict.
                    # FC: c'est trop extreme, et surtout ça rsique d'arriver souvent pour des unites intermediate,
                    # celles pour lesquelles on veut precisement appliquer le coupling_ref_dict. A retravailler
                    if first_date != parameters.temporal.start_date or last_date != parameters.penultimate_date:
                        coupling_schema = None
                    elif time.hour not in coupling_schema:
                        continue

                if coupling_schema is not None:
                    reference_time = parameters.temporal.start_date + duration(hours=coupling_schema[time.hour])
                    order_list = build_idr_pair(inflex_orders, flex_orders, reference_time, time)
                else:
                    if index == 0:
                        continue
                    order_list = build_idr_pair(inflex_orders, flex_orders, time - parameters.temporal.timestep, time)

                if order_list is None:
                    continue

                # Formulate the order
                prefix = "IDR_shutdown_offer" if is_shutdown else "IDR"
                self._coupling(
                    f"{prefix}_{equipment.name}_{formatted_time}_{formated_execution_date}", CouplingType.IDENTICAL_RATIO, order_list
                )

            # ---- Parent children
            if is_shutdown or flex_orders is None:
                continue
            if time not in flex_orders or time not in inflex_orders:
                continue

            inflex_order = inflex_orders[time]
            for flex_index, flex_order in enumerate(flex_orders[time]):
                # No coupling involving a demand order
                if OrderType.Buy in (inflex_order.order_type, flex_order.order_type):
                    continue
                self._coupling(
                    f"PC_{equipment.name}_{formatted_time}_{formated_execution_date}_{flex_index}",
                    CouplingType.PARENT_CHILDREN,
                    [inflex_order, flex_order],
                )

    # -------------------------------------------------------------------------
    # Small helpers
    # -------------------------------------------------------------------------

    def _order(
        self,
        equipment: ThermalPFOC,
        time: DateTime,
        order_type: OrderType,
        price: float,
        qmin: float,
        qmax: float,
        suffix_name: str,
    ) -> OrderPFOC | None:
        """Creates the order and adds it to the step result (None if its rounded volume is 0)."""
        order = self.create_order(
            time=time,
            equipment=equipment,
            order_type=order_type,
            price=price,
            qmin=qmin,
            qmax=qmax,
            is_agent_tso=False,
            suffix_name=suffix_name,
        )
        if order is not None:
            self._result.orders.append(order)
        return order

    def _coupling(self, name: str, coupling_type: CouplingType, orders: list[OrderPFOC]) -> None:
        self._result.order_couplings.append(
            OrderCouplingPFOC(name=name, coupling_type=coupling_type, orders=orders)
        )

    def _opportunity_cost(self, equipment: ThermalPFOC, sequence: list[DateTime]) -> float:
        return compute_opportunity_cost_over_next_day(
            equipment,
            sequence,
            equipment.portfolio.market_area.price_forecast_medium,
            self.parameters.default_exec_date,
            self.parameters.temporal.end_date,
        )

    def _is_inelastic(self, equipment: ThermalPFOC) -> bool:
        """True if the unit has a non-zero AntaresMinGen over the orders time frame."""
        if equipment.antares_min_gen is None or len(equipment.antares_min_gen) == 0:
            return False
        return max(value_or(equipment.antares_min_gen, t) for t in self.orders_time) != 0

    def _baseline_timeseries(self, matrix: AbstractScenarioMatrix, name: str) -> AbstractTimeseries | None:
        """Copy of a baseline timeseries over the orders time frame (it is mutated afterwards)."""
        if name not in matrix.index:
            return None
        return matrix.select(name).slice(
            self.parameters.temporal.start_date, self.parameters.penultimate_date, inplace=False
        )

    @staticmethod
    def _average(timeseries: AbstractTimeseries) -> float:
        return timeseries.sum() / len(timeseries) if len(timeseries) > 0 else 0.0
