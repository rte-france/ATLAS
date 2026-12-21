"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from loguru import logger

from atlas.enums import BusinessModelName, ReservesTypes
from atlas.log import configure_logging
from atlas.objects.business_model import BusinessModel
from atlas.objects.equipment.equipment import Equipment
from atlas.objects.equipment.hydro import Hydro
from atlas.objects.equipment.load import Load
from atlas.objects.equipment.other_non_dispatchable import OtherNonDispatchable
from atlas.objects.equipment.solar import Solar
from atlas.objects.equipment.storage import Storage
from atlas.objects.equipment.thermal import Thermal
from atlas.objects.equipment.wind import Wind
from atlas.objects.market.critical_branch import CriticalBranch
from atlas.objects.market.market_area import MarketArea
from atlas.objects.market.market_area_ptdf import MarketAreaPtdf
from atlas.objects.market.market_border import MarketBorder
from atlas.objects.market.node_ptdf import NodePtdf
from atlas.objects.market.order import Order
from atlas.objects.market.order_coupling import OrderCoupling
from atlas.objects.market_operator.portfolio import Portfolio
from atlas.objects.network.node import Node
from atlas.objects.network_operator.control_block import ControlBlock

configure_logging()

__all__ = ["logger"]


MODEL_MAPPING_NAME: dict[BusinessModelName, type[BusinessModel]] = {
    BusinessModelName.CONTROL_BLOCK: ControlBlock,
    BusinessModelName.CRITICAL_BRANCH: CriticalBranch,
    BusinessModelName.EQUIPMENT: Equipment,
    BusinessModelName.HYDRO: Hydro,
    BusinessModelName.LOAD: Load,
    BusinessModelName.MARKET_AREA: MarketArea,
    BusinessModelName.MARKET_AREA_PTDF: MarketAreaPtdf,
    BusinessModelName.MARKET_BORDER: MarketBorder,
    BusinessModelName.NODE: Node,
    BusinessModelName.NODE_PTDF: NodePtdf,
    BusinessModelName.ORDER: Order,
    BusinessModelName.ORDER_COUPLING: OrderCoupling,
    BusinessModelName.OTHER_NON_DISPATCHABLE: OtherNonDispatchable,
    BusinessModelName.SOLAR: Solar,
    BusinessModelName.PORTFOLIO: Portfolio,
    BusinessModelName.STORAGE: Storage,
    BusinessModelName.THERMAL: Thermal,
    BusinessModelName.WIND: Wind,
}


INVERSE_MODEL_MAPPING_NAME: dict[type[BusinessModel], BusinessModelName] = {
    model: name for name, model in MODEL_MAPPING_NAME.items()
}


EQUIPMENT_MODELS = [
    BusinessModelName.WIND,
    BusinessModelName.STORAGE,
    BusinessModelName.HYDRO,
    BusinessModelName.SOLAR,
    BusinessModelName.THERMAL,
    BusinessModelName.OTHER_NON_DISPATCHABLE,
    BusinessModelName.LOAD,
]


MODEL_ORDER_INSTANTIATION = (
    [
        BusinessModelName.CONTROL_BLOCK,
        BusinessModelName.MARKET_AREA,
        BusinessModelName.MARKET_AREA_PTDF,
        BusinessModelName.MARKET_BORDER,
        BusinessModelName.NODE,
        BusinessModelName.NODE_PTDF,
        BusinessModelName.PORTFOLIO,
    ]
    + EQUIPMENT_MODELS
    + [
        BusinessModelName.ORDER,
        BusinessModelName.ORDER_COUPLING,
    ]
    + [BusinessModelName.CRITICAL_BRANCH]
)


DEFAULT_VALUE_IO = {
    BusinessModelName.EQUIPMENT: {
        "setup_delay": 0,
        "unit_count": 1,
        "maximum_gradient": 0,
    },
    BusinessModelName.STORAGE: {
        "transition_duration": "P0D",
    },
    BusinessModelName.MARKET_BORDER: {
        "coupling_type": "ATC",
    },
}


DEFAULT_RESERVE_REQUIRED: dict[ReservesTypes, dict[str, dict[str, float]]] = {
    ReservesTypes.aFRR: {
        "AT": {"up": 200.0, "down": 200.0},
        "BE": {"up": 150.0, "down": 150.0},
        "CH": {"up": 400.0, "down": 400.0},
        "CZ": {"up": 200.0, "down": 200.0},
        "DE": {"up": 1900.0, "down": 1900.0},
        "DEKF": {"up": 0.0, "down": 0.0},
        "DKE": {"up": 20.0, "down": 20.0},
        "DKKF": {"up": 0.0, "down": 0.0},
        "DKW": {"up": 19.0, "down": 19.0},
        "ES": {"up": 600.0, "down": 500.0},
        "FR": {"up": 7000.0, "down": 700.0},
        "IE": {"up": 0.0, "down": 0.0},
        "ITCA": {"up": 35.0, "down": 35.0},
        "ITCN": {"up": 39.0, "down": 39.0},
        "ITCS": {"up": 108.0, "down": 108.0},
        "ITN": {"up": 312.0, "down": 312.0},
        "ITS": {"up": 116.0, "down": 116.0},
        "ITSAR": {"up": 28.0, "down": 28.0},
        "ITSIC": {"up": 63.0, "down": 63.0},
        "LU": {"up": 0.0, "down": 0.0},
        "NL": {"up": 300.0, "down": 300.0},
        "NOM": {"up": 46.0, "down": 43.0},
        "NON": {"up": 46.0, "down": 43.0},
        "NOS": {"up": 46.0, "down": 43.0},
        "PT": {"up": 150.0, "down": 150.0},
        "SE1": {"up": 20.0, "down": 21.0},
        "SE2": {"up": 20.0, "down": 21.0},
        "SE3": {"up": 19.0, "down": 21.0},
        "SE4": {"up": 19.0, "down": 21.0},
        "UKGB": {"up": 0.0, "down": 0.0},
        "UKNI": {"up": 0.0, "down": 0.0},
    },
    ReservesTypes.mFRR: {
        "AT": {"up": 500.0, "down": 500.0},
        "BE": {"up": 500.0, "down": 500.0},
        "CH": {"up": 500.0, "down": 500.0},
        "CZ": {"up": 500.0, "down": 500.0},
        "DE": {"up": 1500.0, "down": 1000.0},
        "DEKF": {"up": 0.0, "down": 0.0},
        "DKE": {"up": 200.0, "down": 200.0},
        "DKKF": {"up": 0.0, "down": 0.0},
        "DKW": {"up": 200.0, "down": 200.0},
        "ES": {"up": 1500.0, "down": 1000.0},
        "FR": {"up": 1500.0, "down": 1000.0},
        "IE": {"up": 500.0, "down": 500.0},
        "ITCA": {"up": 200.0, "down": 200.0},
        "ITCN": {"up": 200.0, "down": 200.0},
        "ITCS": {"up": 200.0, "down": 200.0},
        "ITN": {"up": 200.0, "down": 200.0},
        "ITS": {"up": 200.0, "down": 200.0},
        "ITSAR": {"up": 200.0, "down": 200.0},
        "ITSIC": {"up": 200.0, "down": 200.0},
        "LU": {"up": 0.0, "down": 0.0},
        "NL": {"up": 500.0, "down": 500.0},
        "NOM": {"up": 200.0, "down": 200.0},
        "NON": {"up": 200.0, "down": 200.0},
        "NOS": {"up": 200.0, "down": 200.0},
        "PL": {"up": 500.0, "down": 500.0},
        "PT": {"up": 200.0, "down": 200.0},
        "SE1": {"up": 200.0, "down": 200.0},
        "SE2": {"up": 200.0, "down": 200.0},
        "SE3": {"up": 200.0, "down": 200.0},
        "SE4": {"up": 200.0, "down": 200.0},
        "UKGB": {"up": 1500.0, "down": 1000.0},
        "UKNI": {"up": 100.0, "down": 100.0},
    },
    ReservesTypes.RR: {
        "AT": {"up": 0.0, "down": 0.0},
        "BE": {"up": 0.0, "down": 0.0},
        "CH": {"up": 0.0, "down": 0.0},
        "CZ": {"up": 0.0, "down": 0.0},
        "DE": {"up": 0.0, "down": 0.0},
        "DEKF": {"up": 0.0, "down": 0.0},
        "DKE": {"up": 0.0, "down": 0.0},
        "DKKF": {"up": 0.0, "down": 0.0},
        "DKW": {"up": 0.0, "down": 0.0},
        "ES": {"up": 0.0, "down": 0.0},
        "FR": {"up": 500.0, "down": 0.0},
        "IE": {"up": 0.0, "down": 0.0},
        "ITCA": {"up": 0.0, "down": 0.0},
        "ITCN": {"up": 0.0, "down": 0.0},
        "ITCS": {"up": 0.0, "down": 0.0},
        "ITN": {"up": 0.0, "down": 0.0},
        "ITS": {"up": 0.0, "down": 0.0},
        "ITSAR": {"up": 0.0, "down": 0.0},
        "ITSIC": {"up": 0.0, "down": 0.0},
        "LU": {"up": 0.0, "down": 0.0},
        "NL": {"up": 0.0, "down": 0.0},
        "NOM": {"up": 0.0, "down": 0.0},
        "NON": {"up": 0.0, "down": 0.0},
        "NOS": {"up": 0.0, "down": 0.0},
        "PL": {"up": 0.0, "down": 0.0},
        "PT": {"up": 0.0, "down": 0.0},
        "SE1": {"up": 0.0, "down": 0.0},
        "SE2": {"up": 0.0, "down": 0.0},
        "SE3": {"up": 0.0, "down": 0.0},
        "SE4": {"up": 0.0, "down": 0.0},
        "UKGB": {"up": 0.0, "down": 0.0},
        "UKNI": {"up": 0.0, "down": 0.0},
    },
    ReservesTypes.FCR: {
        "AT": {"up": 74.0, "down": 74.0},
        "BE": {"up": 94.0, "down": 94.0},
        "CH": {"up": 79.0, "down": 79.0},
        "CZ": {"up": 80.0, "down": 80.0},
        "DE": {"up": 582.0, "down": 582.0},
        "DEKF": {"up": 0.0, "down": 0.0},
        "DKE": {"up": 21.0, "down": 21.0},
        "DKKF": {"up": 0.0, "down": 0.0},
        "DKW": {"up": 21.0, "down": 21.0},
        "ES": {"up": 353.0, "down": 353.0},
        "FR": {"up": 608.0, "down": 608.0},
        "IE": {"up": 0.0, "down": 0.0},
        "ITCA": {"up": 17.0, "down": 17.0},
        "ITCN": {"up": 18.0, "down": 18.0},
        "ITCS": {"up": 51.0, "down": 51.0},
        "ITN": {"up": 147.0, "down": 147.0},
        "ITS": {"up": 55.0, "down": 55.0},
        "ITSAR": {"up": 13.0, "down": 13.0},
        "ITSIC": {"up": 30.0, "down": 30.0},
        "LU": {"up": 0.0, "down": 0.0},
        "NL": {"up": 136.0, "down": 136.0},
        "NOM": {"up": 114.0, "down": 114.0},
        "NON": {"up": 114.0, "down": 114.0},
        "NOS": {"up": 114.0, "down": 114.0},
        "PL": {"up": 197.0, "down": 197.0},
        "PT": {"up": 60.0, "down": 60.0},
        "SE1": {"up": 85.0, "down": 85.0},
        "SE2": {"up": 85.0, "down": 85.0},
        "SE3": {"up": 85.0, "down": 85.0},
        "SE4": {"up": 85.0, "down": 85.0},
        "UKGB": {"up": 0.0, "down": 0.0},
        "UKNI": {"up": 0.0, "down": 0.0},
    },
}
