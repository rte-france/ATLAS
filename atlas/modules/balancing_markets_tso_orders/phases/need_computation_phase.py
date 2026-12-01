from pendulum import DateTime

import atlas.config as cfg
from atlas import ControlBlock, Node, Order, Timeseries
from atlas.enums import BusinessModelName, CouplingType, LoadType, OrderType, Product
from atlas.modules.balancing_markets_tso_orders.input_dataset import TSOOrdersInputDataset
from atlas.modules.balancing_markets_tso_orders.parameters import TSOOrdersParameters


class NeedComputationPhase:
    def __init__(self, parameters: TSOOrdersParameters, dataset: TSOOrdersInputDataset):
        self.parameters = parameters
        self.dataset = dataset

    def compute(
        self, control_block: ControlBlock, balancing_time_frame: list[DateTime], end_date: DateTime
    ) -> Timeseries:
        market_area = self.dataset.get_market_area_from_control_block(control_block)

        if self.parameters.verbose:
            cfg.logger.info("Studied ControlBlock: " + str(control_block))
            cfg.logger.info("*** Needs computation phase ***")

        total_needs_timeseries: Timeseries = Timeseries.from_index(
            self.parameters.temporal.start_date, self.parameters.temporal.timestep, end_date, default_value=0
        )

        for time in balancing_time_frame:
            if self.parameters.apply_tso_volume_limit:
                # Compute the sum of the Qmax of all BSP upward orders in the area. Repeat the process for BSP downward orders.
                # This will define boundaries for the need that can be asked by the TSO on balancing markets
                # Several exclusive orders may exist for the same equipment, on the same time.
                # Only the highest Qmax is considered in that case
                bsp_orders_upward_sum = 0
                bsp_orders_downward_sum = 0
                equipment_already_included_upward: dict[str, float] = {}
                equipment_already_included_downward: dict[str, float] = {}

                # First, get a list of all Orders included in Parent_Children couplings, to deal with startup orders
                # In addition, create a dictionary storing them in an explicit manner
                pc_orders: list[Order] = []
                pc_orders_dict: dict[str, list[Order]] = {}
                for coupling_instance in self.dataset.order_coupling:
                    if coupling_instance.coupling_type == CouplingType.PARENT_CHILDREN:
                        for order_idx, order in enumerate(coupling_instance.orders):
                            parent_order_name = order.name
                            pc_orders.append(order)
                            if order_idx == 0:
                                pc_orders_dict[parent_order_name] = []
                            else:
                                pc_orders_dict[parent_order_name].append(order)

                for bsp_order in self.dataset.bsp_order:
                    if (
                        not bsp_order.is_agent_tso
                        and bsp_order.market_area.name == market_area.name
                        and bsp_order.product == self.parameters.market
                        and bsp_order.start_date == self.parameters.temporal.start_date
                    ):
                        # First, deal with parent children orders, by spotting the parent
                        if bsp_order in pc_orders_dict.keys():
                            qmax_maximum_in_children = max(
                                [child_order.qmax for child_order in pc_orders_dict[bsp_order.name]]
                            )

                            if bsp_order.order_type == OrderType.Sell:
                                if bsp_order.equipment.name in equipment_already_included_upward.keys():
                                    bsp_orders_upward_sum += (
                                        bsp_order.qmax + qmax_maximum_in_children
                                    ) - equipment_already_included_upward[bsp_order.equipment.name]

                                else:
                                    equipment_already_included_upward[bsp_order.equipment.name] = (
                                        bsp_order.qmax + qmax_maximum_in_children
                                    )
                                    bsp_orders_upward_sum += bsp_order.qmax + qmax_maximum_in_children

                            if bsp_order.order_type == OrderType.Buy:
                                if bsp_order.equipment.name in equipment_already_included_downward.keys():
                                    bsp_orders_downward_sum += (
                                        bsp_order.qmax + qmax_maximum_in_children
                                    ) - equipment_already_included_downward[bsp_order.equipment.name]

                                else:
                                    equipment_already_included_downward[bsp_order.equipment.name] = (
                                        bsp_order.qmax + qmax_maximum_in_children
                                    )
                                    bsp_orders_downward_sum += bsp_order.qmax + qmax_maximum_in_children

                        # Do not consider parent children orders anymore
                        if bsp_order in pc_orders:
                            continue
                        else:
                            if bsp_order.order_type == OrderType.Sell:
                                if bsp_order.equipment.name in equipment_already_included_upward.keys():
                                    if bsp_order.qmax > equipment_already_included_upward[bsp_order.equipment.name]:
                                        bsp_orders_upward_sum += (
                                            bsp_order.qmax - equipment_already_included_upward[bsp_order.equipment.name]
                                        )
                                        equipment_already_included_upward[bsp_order.equipment.name] = bsp_order.qmax
                                else:
                                    equipment_already_included_upward[bsp_order.equipment.name] = bsp_order.qmax
                                    bsp_orders_upward_sum += bsp_order.qmax

                            if bsp_order.order_type == OrderType.Buy:
                                if bsp_order.equipment.name in equipment_already_included_downward.keys():
                                    if bsp_order.qmax > equipment_already_included_downward[bsp_order.equipment.name]:
                                        bsp_orders_downward_sum += (
                                            bsp_order.qmax
                                            - equipment_already_included_downward[bsp_order.equipment.name]
                                        )
                                        equipment_already_included_downward[bsp_order.equipment.name] = bsp_order.qmax
                                else:
                                    equipment_already_included_downward[bsp_order.equipment.name] = bsp_order.qmax
                                    bsp_orders_downward_sum += bsp_order.qmax
            # Creating empty variables to store the total load and total production of all Equipments in the ControlBlock
            total_production = 0
            total_load = 0

            # Find all Nodes that are within the ControlBlock
            nodes_in_control_block: list[Node] = [n for n in self.dataset.nodes if n.control_block == control_block]
            # on Nodes, to identify the Equipments within the ControlBlock
            for node in nodes_in_control_block:
                # TODO
                equipments_in_node = node.GetChildren("Equipment")

                # on Equipments within the node, to extract the forecasted power
                for equipment in equipments_in_node:
                    # Compute the projected power of the equipment for the studied time
                    # The MaximumPowerForecast is only taken as reference for the main load equipment of each node
                    if equipment.Class == BusinessModelName.LOAD:
                        if equipment.LoadType in [LoadType.POWER_TO_GAS, LoadType.OTHER_NON_DISPATCHABLE_LOAD]:
                            forecasted_power = Timeseries.from_values(
                                self.parameters.temporal.start_date, self.parameters.temporal.timestep, equipment.power
                            ).get_value(time)
                        else:
                            forecasted_power = equipment.maximum_power_forecast.get_forecast(
                                self.parameters.temporal.execution_date,
                                self.parameters.temporal.start_date,
                                self.parameters.temporal.end_date,
                            ).get_value(time)
                    else:
                        if equipment.Class in [BusinessModelName.WIND, "Photovoltaic"]:
                            if self.parameters.use_res_forecasts:
                                forecasted_power = equipment.maximum_power_forecast.get_forecast(
                                    self.parameters.temporal.execution_date,
                                    self.parameters.temporal.start_date,
                                    self.parameters.temporal.end_date,
                                ).get_value(time)
                            else:
                                forecasted_power = equipment.power.get_forecast(
                                    self.parameters.temporal.execution_date,
                                    self.parameters.temporal.start_date,
                                    self.parameters.temporal.end_date,
                                ).get_value(time)
                        else:
                            forecasted_power = equipment.power.get_forecast(
                                self.parameters.temporal.execution_date,
                                self.parameters.temporal.start_date,
                                self.parameters.temporal.end_date,
                            ).get_value(time)

                    # Add the forecasted_power_timeseries to the corresponding total timeseries (that can either be load or production)
                    if str(equipment.Class) == BusinessModelName.LOAD:
                        total_load = total_load + forecasted_power
                    else:
                        total_production = total_production + forecasted_power

                # Compute the total need for the ControlBlock, and store it in the total timeseries
                # Load is represented as negative production in ATLAS. Hence, we take its absolute value for the following computation
                total_need = (
                    abs(total_load)
                    - total_production
                    + (
                        market_area.da_balance.get_value(time)
                        + market_area.total_id_balance.get_value(time)
                        + market_area.rr_activation_balance.get_value(time)
                        + market_area.mfrr_activation_balance.get_value(time)
                    )
                )

                # Set up demand volume limits, if requested by the user
                if self.parameters.apply_tso_volume_limit:
                    if total_need >= 0:
                        total_need = min(total_need, bsp_orders_upward_sum)
                    else:
                        total_need = max(total_need, -bsp_orders_downward_sum)

                total_needs_timeseries.set_value(time, total_need)

        # Store the total_needs_timeseries in the output_marker
        if self.parameters.market == Product.RRActivation:
            control_block.rr_needs.add(total_needs_timeseries, self.parameters.temporal.execution_date)
        if self.parameters.market == Product.MFRRActivation:
            control_block.mfrr_needs.add(total_needs_timeseries, self.parameters.temporal.execution_date)

        return total_needs_timeseries
