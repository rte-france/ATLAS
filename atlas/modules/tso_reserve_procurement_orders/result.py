from atlas.abstract_class.dataset import ModuleResult
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.order import Order
from atlas.orchestrator.change_set import AddObject, ChangeSet


class TSOReserveProcurementOrdersResult(ModuleResult[TSOReserveProcurementParameters]):
    def __init__(self, input_dataset: TSOReserveProcurementOrdersInputDataset):
        self.parameters: TSOReserveProcurementParameters = input_dataset.parameters
        self.change_sets: list[ChangeSet] = []
        self.orders: list[Order] = []

    def build_change_sets(self) -> list[ChangeSet]:
        return [
            *(AddObject.from_object(order) for order in self.orders),
        ]
