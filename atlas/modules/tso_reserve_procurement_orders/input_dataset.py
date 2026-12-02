from pendulum import DateTime

from atlas.abstract_class.dataset import AbstractDataset
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.io_utils.container import Container
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.market_area import MarketArea
from atlas.objects.network_operator.control_block import ControlBlock
from atlas.timing import generate_datetimes


class TSOReserveProcurementOrdersInputDataset(AbstractDataset[TSOReserveProcurementParameters]):
    """Input dataset for the TSO Reserve procurment Orders module."""

    def __init__(self, input_data: AtlasDataset, parameters: TSOReserveProcurementParameters):
        self.parameters: TSOReserveProcurementParameters = parameters

        self.market_areas: dict[str, MarketArea] = self.get_market_areas(input_data.market_area)

        control_block_names = sorted({market_area.control_block.name for market_area in self.market_areas.values()})

        # bosser sur les control_blocks et pas les market_areas:
        self.control_blocks: dict[str, ControlBlock] = self.get_control_blocks(input_data.control_block)

        self.input_data = input_data.include_zones(control_block_names) if control_block_names else input_data

        # vais peut être en avoir besoin:
        self.target_times: list[DateTime] = generate_datetimes(
            parameters.temporal.start_date,
            parameters.temporal.end_date - parameters.temporal.timestep,
            parameters.temporal.timestep,
        )

    def get_market_areas(self, market_areas: Container[MarketArea]) -> dict[str, MarketArea]:
        """Filter and return market areas according to the 'market_area_names' parameter."""
        if self.parameters.market_area_names == "all":
            return {ma.name: ma for ma in market_areas}

        return {ma.name: ma for ma in market_areas if ma.name in self.parameters.market_area_names}

    def get_control_blocks(self, control_blocks: Container[ControlBlock]) -> dict[str, ControlBlock]:
        cb_names = {ma.control_block.name for ma in self.market_areas.values()}
        return {cb.name: cb for cb in control_blocks if cb.name in cb_names}
