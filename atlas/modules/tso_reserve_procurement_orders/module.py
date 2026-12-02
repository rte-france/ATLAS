import atlas.config as cfg
from atlas.abstract_class.module import AbstractModule
from atlas.enums import OrderType, Product, ReservesTypes
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.math.abstract_timeseries import AbstractTimeseries
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.modules.tso_reserve_procurement_orders.result import TSOReserveProcurementOrdersResult
from atlas.objects.market.market_area import MarketArea
from atlas.objects.market.order import Order
from atlas.objects.network_operator.control_block import ControlBlock


class TSOReserveProcurementOrdersModule(
    AbstractModule[
        TSOReserveProcurementParameters, TSOReserveProcurementOrdersInputDataset, TSOReserveProcurementOrdersResult
    ]
):
    """Module that formulates the TSO reserve procurement orders for different types of reserve"""

    @classmethod
    def get_parameters_class(cls) -> type[TSOReserveProcurementParameters]:
        return TSOReserveProcurementParameters

    def import_data(
        self,
        input_data: AtlasDataset,
        parameters: TSOReserveProcurementParameters,
    ) -> TSOReserveProcurementOrdersInputDataset:
        return TSOReserveProcurementOrdersInputDataset(
            input_data.set_frequency_all(parameters.temporal.timestep, inplace=True), parameters
        )

    def validate_data(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> bool:
        return True

    def execute(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> TSOReserveProcurementOrdersResult:

        # creation du fichier de resultats

        result = TSOReserveProcurementOrdersResult(input_dataset)

        reserve_types = parameters.reserve_types

        control_blocks = input_dataset.control_blocks

        market_areas = input_dataset.market_areas

        cfg.logger.info(
            f"Formulating procurement needs for reserves {reserve_types} for control blocks: {control_blocks}"
        )

        for reserve_type in reserve_types:
            for ma in market_areas:
                # double boucle fort FAUSSE CORRIGER. EST TEMPORAIRE
                for cb in control_blocks:
                    (needs_up, needs_down) = self.get_reserve_procurement(cb, reserve_type)  # qmax up and down
                    order_up = self.order_formulate(needs_up, ma, input_dataset, cb, reserve_type, "Up")
                    order_down = self.order_formulate(needs_down, ma, input_dataset, cb, reserve_type, "Down")

                    result.orders.extend(order_up)  # -> FAIRE CETTE FONCTION ?
                    result.orders.extend(order_down)
                cfg.logger.info(f"Formulated procurement needs for reserve {reserve_type}")

        return result

    def get_reserve_procurement(
        self, input_data: TSOReserveProcurementOrdersInputDataset, control_block, reserve_type: str
    ) -> tuple[float, float]:  # done: procurement_up et procurement_down

        procurement_down_name = reserve_type + "_procurement_down"  # récupérer le vrai nom depuis le atlas ds

        procurement_up_name = reserve_type + "_procurement_up"  # récupérer le vrai nom depuis le atlas ds
        reserve_procurement_up = getattr(input_data.market_areas.get(control_block), procurement_up_name)

        procurement_down_name = reserve_type + "_procurement_down"  # récupérer le vrai nom depuis le atlas ds
        reserve_procurement_down = getattr(input_data.market_areas.get(control_block), procurement_down_name)

        # work on reserve up first:
        if not isinstance(reserve_procurement_up, None):
            if isinstance(reserve_procurement_up, AbstractTimeseries):
                reserve_procurement_up_needs = 1
            else:  # then reserve_procurement is float
                reserve_procurement_up_needs = reserve_procurement_up
        # work on reserve up first:
        if not isinstance(reserve_procurement_down, None):
            if isinstance(reserve_procurement_down, AbstractTimeseries):
                reserve_procurement_down_needs = 1
            else:  # then reserve_procurement is float
                reserve_procurement_down_needs = reserve_procurement_down

        """if reserve procurement is a timeseries:
                            if ts of reserve_type has a value for the time index: take it
                            else: default
                        else: take the value
                            if val is None:
                                Default
        manual_reserves_down_procured = Timeseries.from_index(
                    self.parameters.temporal.start_date,
                    self.parameters.temporal.timestep,
                    self.parameters.temporal.end_date,
                    0,
                )
        """

        return (reserve_procurement_up_needs, reserve_procurement_down_needs)

    def order_formulate(
        needs, ma: MarketArea, input_data, cb: ControlBlock, reserve_type: ReservesTypes, up_or_down: str = "Up"
    ) -> Order:
        """take the up and down/ the up OR down"""
        product_name = str(reserve_type) + up_or_down + "Procurement"
        product = getattr(Product, product_name)
        qmin = 0
        qmax = needs
        is_agent_tso = True
        start_date = input_data.target_times[0]
        end_date = input_data.target_times[1]
        execution_date = input_data.target_times[2]
        order_type = OrderType("Buy")
        market_area = ma

        price = 100000  # to update

        order = Order(
            name=f"{cb.name}_{product_name}_{execution_date}_order",
            order_type=order_type,
            product=product,
            market_area=market_area,
            execution_date=execution_date,
            start_date=start_date,
            end_date=end_date,
            is_agent_tso=is_agent_tso,
            price=price,
            qmax=qmax,
            qmin=qmin,
        )

        return order

    def validates_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> bool:
        return True

    def export_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> None:
        pass
