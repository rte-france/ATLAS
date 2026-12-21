import time
from pathlib import Path

import pytest

from atlas.custom_errors import DirectoryStructureError
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.modules.tso_reserve_procurement_orders.module import TSOReserveProcurementOrdersModule
from tests.utils import check_execution_time

# TODO: the performance dataset is not available yet. Point INPUT_DIR to it and remove the xfail marker once added.
INPUT_DIR = Path("tests/dataset/reserves/tso_reserve_procurement_orders/perf_input")
PARAMETERS_PATH = Path("tests/dataset/parameters/reserves/tso_reserve_procurement_orders.yml")


@pytest.mark.perf
@pytest.mark.xfail(
    raises=DirectoryStructureError,
    strict=True,
    reason="Performance dataset of the TSO reserve procurement module not available yet",
)
def test_execution_time_within_threshold():
    module = TSOReserveProcurementOrdersModule()
    parameters = module.import_parameters(PARAMETERS_PATH)
    input_data = AtlasDataset.from_directory(INPUT_DIR)

    start = time.perf_counter()
    module.run(input_data, parameters)
    elapsed = time.perf_counter() - start

    check_execution_time("TSOReserveProcurementOrders", elapsed, "TSOReserveProcurementOrders")
