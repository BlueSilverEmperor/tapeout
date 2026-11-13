"""
Test GUI instantiation and tab interactions in headless mode
"""

import pytest
from PySide6.QtWidgets import QApplication
from tapeout.gui import TapeoutWindow

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app

def test_gui_window_initialization(qapp):
    win = TapeoutWindow()
    assert win.tabs.count() == 3

    # Check Phase 1 floorplan update
    win.cb_bus.setCurrentText("THREE_BUS")
    win.update_floorplan_metrics()
    assert "THREE_BUS" in win.block_dp.text()

    # Check Phase 2 preset load
    win.load_preset_workload("matrix_multiply")
    assert "Matrix Multiplication" in win.txt_code.toPlainText()

    # Check Phase 2 assembly
    win.assemble_and_flash()
    assert win.simulator is not None
    assert win.tabs.currentIndex() == 2

    # Check Phase 3 step execution
    initial_cycle = win.simulator.cycle
    win.step_one_cycle()
    assert win.simulator.cycle == initial_cycle + 1

    # Check fast forward
    win.run_fast_forward()
    assert win.simulator.halted is True

    win.close()

