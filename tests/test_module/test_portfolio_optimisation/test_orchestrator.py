"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pendulum
import pytest

from atlas.enums import MarketType, SolverStatus
from atlas.math.timeseries import Timeseries
from atlas.modules.portfolio_optimisation.input_objects.portfolio import PortfolioPO
from atlas.modules.portfolio_optimisation.utils.orchestration import (
    SinglePortfolioResult,
    optimise_portfolio_manual_activated,
    optimise_single_portfolio,
    run_parallel,
    run_sequential,
)
from atlas.solver.models import SolutionInfo

TIMES = [pendulum.datetime(2024, 1, 1), pendulum.datetime(2024, 1, 1, 1)]


class TestPortfolioOptimisationResult:
    """Test suite for SinglePortfolioResult dataclass."""

    def test_name_property(self):
        """Test that name property returns portfolio name."""
        portfolio = Mock(spec=PortfolioPO)
        portfolio.name = "test_portfolio"

        result = SinglePortfolioResult(
            portfolio=portfolio,
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )

        assert result.name == "test_portfolio"


class TestOptimiseSinglePortfolio:
    """Test suite for optimise_single_portfolio function."""

    @pytest.fixture
    def mock_portfolio(self):
        """Create a mock portfolio."""
        portfolio = Mock(spec=PortfolioPO)
        portfolio.name = "test_portfolio"
        return portfolio

    @pytest.fixture
    def mock_parameters(self):
        """Create mock parameters."""
        params = Mock()
        params.solver.use_presolve = False
        params.solver.duality_gap = 0.0001
        params.solver.timeout = pendulum.duration(seconds=300)
        params.market = MarketType.dayahead
        params.solver.export_lp = False
        params.portfolio_time_window = TIMES
        return params

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_successful_optimization(self, mock_model_class, mock_portfolio, mock_parameters):
        """Test successful portfolio optimization."""
        mock_portfolio.equipments = Mock()
        mock_portfolio.equipments.get_all_equipment.return_value = []

        mock_model = Mock()
        mock_model.portfolio = mock_portfolio
        mock_model.solution.return_value = {"var1": Timeseries({"time": TIMES, "value": [10.0, 20.0]})}
        mock_parameters.portfolio_time_window = TIMES[1:]
        mock_model.solve.return_value = SolutionInfo(status=SolverStatus.OPTIMAL)
        mock_model_class.return_value = mock_model

        result = optimise_single_portfolio(mock_portfolio, mock_parameters)

        assert result.name == "test_portfolio"
        assert isinstance(result, SinglePortfolioResult)
        assert result.portfolio == mock_portfolio
        # the solution is restricted to the portfolio time window
        assert result.solution["var1"].values == [20.0]
        assert result.solution_info.status == SolverStatus.OPTIMAL

        mock_model.set_direction.assert_called_once_with("minimize")
        mock_model.build.assert_called_once_with()
        mock_model.solve.assert_called_once()

    @pytest.mark.parametrize(
        "status", [SolverStatus.INFEASIBLE, SolverStatus.UNBOUNDED, SolverStatus.ABNORMAL, SolverStatus.NOT_SOLVED]
    )
    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.set_manual_activation")
    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_unsuccessful_solve_falls_back_to_manual_activation(
        self, mock_model_class, mock_set_manual_activation, mock_portfolio, mock_parameters, status
    ):
        """An unsuccessful solve falls back to manual activation and keeps the solver status."""
        mock_model = Mock()
        mock_model.solve.return_value = SolutionInfo(status=status)
        mock_model_class.return_value = mock_model

        mock_equipments = Mock()
        mock_equipments.get_all_equipment.return_value = []
        mock_portfolio.equipments = mock_equipments

        result = optimise_single_portfolio(mock_portfolio, mock_parameters)

        assert result.name == "test_portfolio"
        assert result.portfolio == mock_portfolio
        assert result.solution == {}
        assert result.is_manual_activation is True
        assert result.solution_info.status == status
        mock_set_manual_activation.assert_called_once()
        mock_model.solution.assert_not_called()

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.set_manual_activation")
    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_build_error_is_raised_without_fallback(
        self, mock_model_class, mock_set_manual_activation, mock_portfolio, mock_parameters
    ):
        """A failure while building the model is a code/data error: it is raised, not degraded."""
        mock_model = Mock()
        mock_model.build.side_effect = KeyError("missing timestep")
        mock_model_class.return_value = mock_model

        with pytest.raises(KeyError, match="missing timestep"):
            optimise_single_portfolio(mock_portfolio, mock_parameters)

        mock_model.solve.assert_not_called()
        mock_set_manual_activation.assert_not_called()

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.set_manual_activation")
    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_solver_exception_is_raised_without_fallback(
        self, mock_model_class, mock_set_manual_activation, mock_portfolio, mock_parameters
    ):
        """An exception raised by the solver call itself is not mistaken for an unsuccessful solve."""
        mock_model = Mock()
        mock_model.solve.side_effect = RuntimeError("Solver crashed")
        mock_model_class.return_value = mock_model

        with pytest.raises(RuntimeError, match="Solver crashed"):
            optimise_single_portfolio(mock_portfolio, mock_parameters)

        mock_set_manual_activation.assert_not_called()

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_solver_options_applied(self, mock_model_class, mock_portfolio, mock_parameters):
        """Test that solver options from parameters are correctly applied."""
        mock_parameters.solver.use_presolve = True
        mock_parameters.solver.duality_gap = 0.001
        mock_parameters.solver.timeout = pendulum.duration(seconds=600)

        mock_portfolio.equipments = Mock()
        mock_portfolio.equipments.get_all_equipment.return_value = []

        mock_model = Mock()
        mock_model.portfolio = mock_portfolio
        mock_model.solution.return_value = {}
        mock_model.solve.return_value = SolutionInfo(status=SolverStatus.OPTIMAL)
        mock_model_class.return_value = mock_model

        optimise_single_portfolio(mock_portfolio, mock_parameters)

        call_args = mock_model_class.call_args
        assert call_args[0][0] == mock_portfolio
        assert call_args[0][1] == mock_parameters
        solver_options = call_args[1]["solver_options"]
        assert solver_options.presolve is True
        assert solver_options.duality_gap == 0.001
        assert solver_options.time_limit == pendulum.duration(seconds=600)

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_lp_export_when_enabled(self, mock_model_class, mock_parameters):
        """Test that LP files are exported when export_lp is True."""
        mock_parameters.solver.export_lp = True
        mock_parameters.lp_dir = Path("tmp/lp_export")

        test_portfolio = Mock(spec=PortfolioPO)
        test_portfolio.name = "test_portfolio"
        test_portfolio.equipments = Mock()
        test_portfolio.equipments.get_all_equipment.return_value = []

        mock_model = Mock()
        mock_model.portfolio = test_portfolio
        mock_model.solution.return_value = {}
        mock_model.solve.return_value = SolutionInfo(status=SolverStatus.OPTIMAL)
        mock_model_class.return_value = mock_model

        with patch("pathlib.Path.mkdir"):
            optimise_single_portfolio(test_portfolio, mock_parameters)

        mock_model.export_model.assert_called_once_with(Path("tmp/lp_export/po_test_portfolio.lp"))

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.PortfolioOptimisationModel")
    def test_lp_export_when_disabled(self, mock_model_class, mock_portfolio, mock_parameters):
        """Test that LP files are not exported when export_lp is False."""
        mock_parameters.lp_dir = Path("tmp/lp_export")
        mock_parameters.solver.export_lp = False

        mock_portfolio.equipments = Mock()
        mock_portfolio.equipments.get_all_equipment.return_value = []

        mock_model = Mock()
        mock_model.portfolio = mock_portfolio
        mock_model.solution.return_value = {}
        mock_model.solve.return_value = SolutionInfo(status=SolverStatus.OPTIMAL)
        mock_model_class.return_value = mock_model

        optimise_single_portfolio(mock_portfolio, mock_parameters)

        mock_model.export_model.assert_not_called()


class TestRunSequential:
    """Test suite for run_sequential function."""

    @pytest.fixture
    def mock_parameters(self):
        """Create mock parameters."""
        params = Mock()
        params.solver.use_presolve = False
        params.solver.duality_gap = 0.0001
        params.solver.timeout = pendulum.duration(seconds=300)
        params.solver.export_lp = False
        return params

    @pytest.fixture
    def portfolios(self):
        """Create test portfolios."""
        portfolio1 = Mock(spec=PortfolioPO)
        portfolio1.name = "portfolio_1"
        portfolio1.equipments = Mock()
        portfolio1.equipments.get_all_equipment.return_value = []

        portfolio2 = Mock(spec=PortfolioPO)
        portfolio2.name = "portfolio_2"
        portfolio2.equipments = Mock()
        portfolio2.equipments.get_all_equipment.return_value = []

        return [portfolio1, portfolio2]

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.optimise_single_portfolio")
    def test_run_sequential_success(self, mock_optimise, portfolios, mock_parameters):
        """Test run_sequential processes all portfolios successfully."""
        result1 = SinglePortfolioResult(
            portfolio=portfolios[0],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )
        result2 = SinglePortfolioResult(
            portfolio=portfolios[1],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )

        mock_optimise.side_effect = [result1, result2]

        results = run_sequential(portfolios, mock_parameters)

        assert len(results) == 2
        assert result1 in results
        assert result2 in results
        assert mock_optimise.call_count == 2

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.optimise_single_portfolio")
    def test_run_sequential_propagates_errors(self, mock_optimise, portfolios, mock_parameters):
        """A failing portfolio raises instead of silently shrinking the result list."""
        result1 = SinglePortfolioResult(
            portfolio=portfolios[0],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )

        mock_optimise.side_effect = [result1, Exception("Optimization failed")]

        with pytest.raises(RuntimeError, match="portfolio_2: Optimization failed") as error:
            run_sequential(portfolios, mock_parameters)

        assert str(error.value.__cause__) == "Optimization failed"


class TestRunParallel:
    """Test suite for run_parallel function."""

    @pytest.fixture
    def mock_parameters(self):
        """Create mock parameters."""
        params = Mock()
        params.multiprocessing.max_workers = 2
        return params

    @pytest.fixture
    def portfolios(self):
        """Create test portfolios."""
        portfolio1 = Mock(spec=PortfolioPO)
        portfolio1.name = "portfolio_1"
        portfolio2 = Mock(spec=PortfolioPO)
        portfolio2.name = "portfolio_2"
        return [portfolio1, portfolio2]

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.ProcessPoolExecutor")
    def test_run_parallel_success(self, mock_executor_class, portfolios, mock_parameters):
        """Test run_parallel processes all portfolios successfully."""
        mock_executor = MagicMock()
        mock_executor_class.return_value.__enter__.return_value = mock_executor

        result1 = SinglePortfolioResult(
            portfolio=portfolios[0],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )
        result2 = SinglePortfolioResult(
            portfolio=portfolios[1],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )

        future1 = MagicMock()
        future1.result.return_value = result1
        future2 = MagicMock()
        future2.result.return_value = result2

        mock_executor.submit.side_effect = [future1, future2]

        with patch("atlas.modules.portfolio_optimisation.utils.orchestration.as_completed") as mock_as_completed:
            mock_as_completed.return_value = [future1, future2]

            results = run_parallel(portfolios, mock_parameters)

        assert len(results) == 2
        assert result1 in results
        assert result2 in results
        mock_executor_class.assert_called_once_with(max_workers=2)

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.ProcessPoolExecutor")
    def test_run_parallel_propagates_errors(self, mock_executor_class, portfolios, mock_parameters):
        """A crashed worker raises instead of silently shrinking the result list."""
        mock_executor = MagicMock()
        mock_executor_class.return_value.__enter__.return_value = mock_executor

        result1 = SinglePortfolioResult(
            portfolio=portfolios[0],
            solution_info=SolutionInfo(status=SolverStatus.OPTIMAL),
        )
        future1 = MagicMock()
        future1.result.return_value = result1

        future2 = MagicMock()
        future2.result.side_effect = Exception("Optimization failed")

        mock_executor.submit.side_effect = [future1, future2]

        with patch("atlas.modules.portfolio_optimisation.utils.orchestration.as_completed") as mock_as_completed:
            mock_as_completed.return_value = [future1, future2]

            with pytest.raises(RuntimeError, match="portfolio_2") as error:
                run_parallel(portfolios, mock_parameters)

        assert str(error.value.__cause__) == "Optimization failed"


class TestOptimisePortfolioManualActivated:
    """Test suite for optimise_portfolio_manual_activated function."""

    @pytest.fixture
    def mock_parameters(self):
        """Create mock parameters."""
        return Mock()

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.set_manual_activation")
    def test_manual_activation(self, mock_set_manual, mock_parameters):
        """Test manual activation of portfolio."""
        portfolio = Mock(spec=PortfolioPO)
        portfolio.name = "manual_portfolio"
        portfolio.equipments = Mock()
        portfolio.equipments.get_all_equipment.return_value = []

        result = optimise_portfolio_manual_activated(portfolio, mock_parameters)

        # Assertions
        assert isinstance(result, SinglePortfolioResult)
        assert result.portfolio == portfolio
        assert result.solution == {}
        assert result.solution_info is None
        mock_set_manual.assert_called_once_with([], mock_parameters)

    @patch("atlas.modules.portfolio_optimisation.utils.orchestration.set_manual_activation")
    def test_log_names_the_number_of_excluded_equipments(self, mock_set_manual, mock_parameters):
        """The log must not read as an optimisation fallback: it states how many equipments are excluded."""
        portfolio = Mock(spec=PortfolioPO)
        portfolio.name = "generator_fr"
        portfolio.equipments = Mock()
        portfolio.equipments.get_all_equipment.return_value = [Mock(), Mock()]

        with patch("atlas.modules.portfolio_optimisation.utils.orchestration.cfg.logger") as mock_logger:
            optimise_portfolio_manual_activated(portfolio, mock_parameters)

        message = mock_logger.info.call_args.args[0]
        assert "2 equipment(s) of portfolio generator_fr" in message
        assert "excluded" in message
