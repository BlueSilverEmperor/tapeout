"""
Tapeout: Native Desktop EDA GUI Application (PySide6 / Qt6)
Course Code: 25CSE211
Implements:
- Phase 1: Silicon Floorplanning & Physical Metrics
- Phase 2: Assembly & Memory Mapping
- Phase 3: Telemetry, 5-Stage Pipeline Occupancy & Bottleneck Heatmap
"""

import sys
from typing import Optional, Dict, Any, List
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QComboBox, QCheckBox, QTextEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QFrame, QScrollArea,
    QSplitter, QGroupBox, QGridLayout, QMessageBox, QSlider
)
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont, QColor

from tapeout.engine.types import (
    HardwareConfig,
    BusTopology,
    ControlUnitType,
    MultiplierAlgorithm,
    DividerAlgorithm,
    CacheMapping,
    CacheReplacement,
    CacheWritePolicy,
    BranchPredictionMode,
    IoMode,
    DmaMode,
    SimulationTickSnapshot,
)
from tapeout.engine.physics import calculate_physical_metrics
from tapeout.engine.simulator import Simulator
from tapeout.isa.assembler import Assembler
from tapeout.isa.addressing import IsaValidationError
from tapeout.workloads.benchmarks import CAMPAIGN_WORKLOADS
from tapeout.workloads.scenarios import FAULT_SCENARIOS

DARK_STYLESHEET = """
QMainWindow {
    background-color: #0B0F19;
}
QWidget {
    background-color: #0B0F19;
    color: #F8FAFC;
    font-family: 'Segoe UI', Inter, sans-serif;
    font-size: 12px;
}
QTabWidget::pane {
    border: 1px solid #1E293B;
    background-color: #0B0F19;
}
QTabBar::tab {
    background-color: #0F172A;
    color: #94A3B8;
    padding: 8px 18px;
    font-weight: bold;
    border: 1px solid #1E293B;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #131D31;
    color: #38BDF8;
    border-color: #38BDF8;
}
QGroupBox {
    border: 1px solid #1E293B;
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 14px;
    font-weight: bold;
    color: #38BDF8;
    background-color: #0F172A;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
}
QPushButton {
    background-color: #1E293B;
    border: 1px solid #334155;
    color: #F8FAFC;
    padding: 6px 14px;
    border-radius: 4px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #334155;
    border-color: #38BDF8;
}
QPushButton#primaryBtn {
    background-color: #0284C7;
    border: 1px solid #38BDF8;
    color: #FFFFFF;
}
QPushButton#primaryBtn:hover {
    background-color: #0369A1;
}
QComboBox, QTextEdit, QTableWidget {
    background-color: #070B14;
    border: 1px solid #1E293B;
    color: #F8FAFC;
    border-radius: 4px;
    padding: 4px;
}
QComboBox:focus, QTextEdit:focus {
    border: 1px solid #38BDF8;
}
QTableWidget {
    gridline-color: #1E293B;
}
QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    border: 1px solid #1E293B;
    padding: 4px;
    font-weight: bold;
}
QLabel {
    background: transparent;
}
"""

class TapeoutWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TAPEOUT // Computer Architecture Co-Design Sandbox [25CSE211]")
        self.resize(1300, 850)
        self.setStyleSheet(DARK_STYLESHEET)

        # Simulation state
        self.active_config: HardwareConfig = HardwareConfig()
        self.simulator: Optional[Simulator] = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_timer_tick)
        self.is_running = False

        self.init_ui()
        self.update_floorplan_metrics()
        self.load_preset_workload("image_blur")

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # Top EDA Header Banner
        header = QFrame()
        header.setFixedHeight(48)
        header.setStyleSheet("background-color: #070B14; border: 1px solid #1E293B; border-radius: 6px;")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(12, 0, 12, 0)

        chip_label = QLabel("TAPEOUT")
        chip_label.setStyleSheet("background-color: #38BDF8; color: #000; font-weight: 900; padding: 3px 8px; border-radius: 3px;")
        title_label = QLabel("SILICON CO-DESIGN SANDBOX // 25CSE211 HARDWARE-SOFTWARE ARTIFACT")
        title_label.setStyleSheet("font-weight: 700; color: #F1F5F9; font-size: 13px;")

        h_layout.addWidget(chip_label)
        h_layout.addWidget(title_label)
        h_layout.addStretch()

        web_btn = QPushButton("Open Web EDA Dashboard")
        web_btn.clicked.connect(self.open_web_browser)
        h_layout.addWidget(web_btn)

        main_layout.addWidget(header)

        # 3-Phase Gauntlet Tabs
        self.tabs = QTabWidget()
        self.tab1 = QWidget()
        self.tab2 = QWidget()
        self.tab3 = QWidget()

        self.setup_phase1_tab()
        self.setup_phase2_tab()
        self.setup_phase3_tab()

        self.tabs.addTab(self.tab1, "01  SILICON FLOORPLANNING")
        self.tabs.addTab(self.tab2, "02  ASSEMBLY & MEMORY MAPPING")
        self.tabs.addTab(self.tab3, "03  TELEMETRY & BOTTLENECK HEATMAP")

        main_layout.addWidget(self.tabs)

    # --------------------------------------------------------------------------
    # PHASE 1: SILICON FLOORPLANNING
    # --------------------------------------------------------------------------
    def setup_phase1_tab(self):
        layout = QHBoxLayout(self.tab1)
        layout.setContentsMargins(10, 10, 10, 10)

        # Left: Die Layout & Physical Metrics
        left_pane = QWidget()
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # Gauge cards
        gauge_box = QFrame()
        gauge_box.setStyleSheet("background-color: #0F172A; border: 1px solid #1E293B; border-radius: 6px;")
        g_layout = QGridLayout(gauge_box)

        self.lbl_area = QLabel("0.00 mm²")
        self.lbl_area.setStyleSheet("font-size: 20px; font-weight: bold; color: #38BDF8;")
        self.lbl_tdp = QLabel("0.00 W")
        self.lbl_tdp.setStyleSheet("font-size: 20px; font-weight: bold; color: #38BDF8;")
        self.lbl_delay = QLabel("0.000 ns")
        self.lbl_delay.setStyleSheet("font-size: 20px; font-weight: bold; color: #38BDF8;")
        self.lbl_clock = QLabel("0.000 GHz")
        self.lbl_clock.setStyleSheet("font-size: 20px; font-weight: bold; color: #38BDF8;")

        g_layout.addWidget(QLabel("TOTAL DIE AREA:"), 0, 0)
        g_layout.addWidget(self.lbl_area, 1, 0)
        g_layout.addWidget(QLabel("PEAK TDP:"), 0, 1)
        g_layout.addWidget(self.lbl_tdp, 1, 1)
        g_layout.addWidget(QLabel("CRITICAL PATH:"), 0, 2)
        g_layout.addWidget(self.lbl_delay, 1, 2)
        g_layout.addWidget(QLabel("CLOCK RATE (R):"), 0, 3)
        g_layout.addWidget(self.lbl_clock, 1, 3)

        left_layout.addWidget(gauge_box)

        # Die shot layout visualizer
        die_frame = QGroupBox("SILICON FLOORPLAN BLOCKS (DIE-SHOT VIEW)")
        die_layout = QGridLayout(die_frame)

        self.block_dp = QLabel("Datapath\n(Unit II)")
        self.block_ctrl = QLabel("Control Store\n(Unit II)")
        self.block_alu = QLabel("ALU Core\n(Unit IV)")
        self.block_agu = QLabel("AGU Decoders\n(Unit I)")
        self.block_cache = QLabel("L1 SRAM Array\n(Unit III)")
        self.block_pipe = QLabel("5-Stage Pipeline\n(Unit V)")
        self.block_dma = QLabel("DMA Arbiter\n(Unit IV)")

        for b in (self.block_dp, self.block_ctrl, self.block_alu, self.block_agu, self.block_cache, self.block_pipe, self.block_dma):
            b.setAlignment(Qt.AlignCenter)
            b.setStyleSheet("background-color: #1E293B; border: 1px solid #38BDF8; border-radius: 6px; font-weight: bold; padding: 16px;")

        die_layout.addWidget(self.block_dp, 0, 0)
        die_layout.addWidget(self.block_ctrl, 0, 1)
        die_layout.addWidget(self.block_alu, 0, 2)
        die_layout.addWidget(self.block_agu, 0, 3)
        die_layout.addWidget(self.block_cache, 1, 0, 1, 2)
        die_layout.addWidget(self.block_pipe, 1, 2, 1, 2)
        die_layout.addWidget(self.block_dma, 2, 0, 1, 4)

        left_layout.addWidget(die_frame)

        # Tapeout button
        btn_tapeout = QPushButton("TAPE OUT & LOCK SILICON -> ADVANCE TO PHASE 2")
        btn_tapeout.setObjectName("primaryBtn")
        btn_tapeout.setFixedHeight(40)
        btn_tapeout.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        left_layout.addWidget(btn_tapeout)

        layout.addWidget(left_pane, 6)

        # Right: Hardware Controls Sidebar
        sidebar = QScrollArea()
        sidebar.setWidgetResizable(True)
        sidebar_content = QWidget()
        side_layout = QVBoxLayout(sidebar_content)

        # Unit II: Datapath & Control
        grp_dp = QGroupBox("UNIT II: DATAPATH & CONTROL")
        l_dp = QVBoxLayout(grp_dp)
        l_dp.addWidget(QLabel("Bus Topology:"))
        self.cb_bus = QComboBox()
        self.cb_bus.addItems(["SINGLE_BUS", "THREE_BUS"])
        self.cb_bus.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_dp.addWidget(self.cb_bus)

        l_dp.addWidget(QLabel("Control Unit:"))
        self.cb_ctrl = QComboBox()
        self.cb_ctrl.addItems(["HARDWIRED", "MICROPROGRAMMED"])
        self.cb_ctrl.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_dp.addWidget(self.cb_ctrl)
        side_layout.addWidget(grp_dp)

        # Unit IV: ALU
        grp_alu = QGroupBox("UNIT IV: ARITHMETIC UNITS")
        l_alu = QVBoxLayout(grp_alu)
        l_alu.addWidget(QLabel("Multiplier Algorithm:"))
        self.cb_mul = QComboBox()
        self.cb_mul.addItems(["SHIFT_ADD", "BOOTH", "RADIX4_BIT_PAIR"])
        self.cb_mul.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_alu.addWidget(self.cb_mul)

        l_alu.addWidget(QLabel("Divider Algorithm:"))
        self.cb_div = QComboBox()
        self.cb_div.addItems(["RESTORING", "NON_RESTORING"])
        self.cb_div.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_alu.addWidget(self.cb_div)
        side_layout.addWidget(grp_alu)

        # Unit I: Addressing Modes
        grp_modes = QGroupBox("UNIT I: ADDRESSING MODES")
        l_modes = QVBoxLayout(grp_modes)
        self.chk_direct = QCheckBox("Direct [addr]")
        self.chk_regind = QCheckBox("Register-Indirect [R1]")
        self.chk_disp = QCheckBox("Displacement [R1 + 4]")
        self.chk_autoinc = QCheckBox("Autoincrement (R1)+")
        self.chk_ind = QCheckBox("Indirect [[addr]]")

        self.chk_direct.setChecked(True)
        self.chk_regind.setChecked(True)
        self.chk_disp.setChecked(True)
        self.chk_autoinc.setChecked(True)

        for chk in (self.chk_direct, self.chk_regind, self.chk_disp, self.chk_autoinc, self.chk_ind):
            chk.stateChanged.connect(self.update_floorplan_metrics)
            l_modes.addWidget(chk)
        side_layout.addWidget(grp_modes)

        # Unit III: Cache
        grp_cache = QGroupBox("UNIT III: L1 SRAM CACHE")
        l_c = QVBoxLayout(grp_cache)
        l_c.addWidget(QLabel("Capacity:"))
        self.cb_cache_cap = QComboBox()
        self.cb_cache_cap.addItems(["512", "1024", "2048", "4096"])
        self.cb_cache_cap.setCurrentText("1024")
        self.cb_cache_cap.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_c.addWidget(self.cb_cache_cap)

        l_c.addWidget(QLabel("Associativity:"))
        self.cb_cache_map = QComboBox()
        self.cb_cache_map.addItems(["DIRECT_MAPPED", "SET_ASSOCIATIVE_2", "SET_ASSOCIATIVE_4", "SET_ASSOCIATIVE_8", "FULLY_ASSOCIATIVE"])
        self.cb_cache_map.setCurrentText("DIRECT_MAPPED")
        self.cb_cache_map.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_c.addWidget(self.cb_cache_map)
        side_layout.addWidget(grp_cache)

        # Unit V: Pipeline
        grp_pipe = QGroupBox("UNIT V: 5-STAGE PIPELINE")
        l_p = QVBoxLayout(grp_pipe)
        self.chk_fwd = QCheckBox("Data Forwarding (EX->EX, MEM->EX)")
        self.chk_fwd.setChecked(True)
        self.chk_fwd.stateChanged.connect(self.update_floorplan_metrics)
        l_p.addWidget(self.chk_fwd)

        l_p.addWidget(QLabel("Branch Prediction:"))
        self.cb_branch = QComboBox()
        self.cb_branch.addItems(["STATIC_NOT_TAKEN", "STATIC_TAKEN", "BTB_2BIT_SATURATING"])
        self.cb_branch.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_p.addWidget(self.cb_branch)
        side_layout.addWidget(grp_pipe)

        # Unit IV: DMA
        grp_dma = QGroupBox("UNIT IV: I/O & DMA")
        l_d = QVBoxLayout(grp_dma)
        l_d.addWidget(QLabel("I/O Mode:"))
        self.cb_io = QComboBox()
        self.cb_io.addItems(["PROGRAMMED_POLLING", "INTERRUPT_DRIVEN", "DMA"])
        self.cb_io.setCurrentText("DMA")
        self.cb_io.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_d.addWidget(self.cb_io)

        l_d.addWidget(QLabel("DMA Mode:"))
        self.cb_dma_mode = QComboBox()
        self.cb_dma_mode.addItems(["BURST", "CYCLE_STEALING"])
        self.cb_dma_mode.currentIndexChanged.connect(self.update_floorplan_metrics)
        l_d.addWidget(self.cb_dma_mode)
        side_layout.addWidget(grp_dma)

        sidebar.setWidget(sidebar_content)
        layout.addWidget(sidebar, 4)

    def get_hardware_config(self) -> HardwareConfig:
        return HardwareConfig(
            bus_topology=BusTopology(self.cb_bus.currentText()),
            control_unit=ControlUnitType(self.cb_ctrl.currentText()),
            enabled_addressing_modes={
                "IMMEDIATE": True,
                "REGISTER": True,
                "DIRECT": self.chk_direct.isChecked(),
                "REGISTER_INDIRECT": self.chk_regind.isChecked(),
                "DISPLACEMENT": self.chk_disp.isChecked(),
                "AUTOINCREMENT": self.chk_autoinc.isChecked(),
                "INDIRECT": self.chk_ind.isChecked(),
            },
            multiplier=MultiplierAlgorithm(self.cb_mul.currentText()),
            divider=DividerAlgorithm(self.cb_div.currentText()),
            cache_enabled=True,
            cache_capacity_bytes=int(self.cb_cache_cap.currentText()),
            cache_block_size_bytes=16,
            cache_mapping=CacheMapping(self.cb_cache_map.currentText()),
            pipeline_enabled=True,
            data_forwarding_enabled=self.chk_fwd.isChecked(),
            branch_prediction=BranchPredictionMode(self.cb_branch.currentText()),
            io_mode=IoMode(self.cb_io.currentText()),
            dma_mode=DmaMode(self.cb_dma_mode.currentText()),
            dma_channels=1
        )

    def update_floorplan_metrics(self):
        cfg = self.get_hardware_config()
        self.active_config = cfg
        m = calculate_physical_metrics(cfg)

        self.lbl_area.setText(f"{m.total_area_mm2:.2f} mm²")
        self.lbl_tdp.setText(f"{m.total_tdp_w:.2f} W")
        self.lbl_delay.setText(f"{m.critical_path_delay_ns:.3f} ns")
        self.lbl_clock.setText(f"{m.clock_rate_ghz:.3f} GHz")

        self.block_dp.setText(f"Datapath ({cfg.bus_topology.value})\n{m.area_breakdown.get('Datapath (Single-Bus)', m.area_breakdown.get('Datapath (3-Bus Tri-Channel)', 0))} mm²")
        self.block_ctrl.setText(f"Control ({cfg.control_unit.value})\n{m.area_breakdown.get('Control Unit (Hardwired)', m.area_breakdown.get('Control Unit (Microprogrammed ROM)', 0))} mm²")
        self.block_alu.setText(f"ALU ({cfg.multiplier.value})\n{m.area_breakdown.get('ALU Multiplier (' + cfg.multiplier.value.replace('_', '-').title() + ')', 8.0)} mm²")
        self.block_cache.setText(f"L1 Cache ({cfg.cache_capacity_bytes}B {cfg.cache_mapping.value})\n{m.area_breakdown.get('L1 SRAM Cache (' + str(cfg.cache_capacity_bytes) + 'B)', 9.0)} mm²")

    # --------------------------------------------------------------------------
    # PHASE 2: ASSEMBLY & MEMORY MAPPING
    # --------------------------------------------------------------------------
    def setup_phase2_tab(self):
        layout = QHBoxLayout(self.tab2)
        layout.setContentsMargins(10, 10, 10, 10)

        # Left: Editor
        editor_pane = QWidget()
        ed_layout = QVBoxLayout(editor_pane)
        ed_layout.setContentsMargins(0, 0, 0, 0)

        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("CAMPAIGN WORKLOAD PRESET:"))
        self.cb_workloads = QComboBox()
        self.cb_workloads.addItems([
            "image_blur", "matrix_multiply", "fibonacci_recursive",
            "fir_filter_dma", "binary_search", "cache_thrashing", "load_use_hazard"
        ])
        self.cb_workloads.currentTextChanged.connect(self.load_preset_workload)
        top_bar.addWidget(self.cb_workloads)
        top_bar.addStretch()

        btn_assemble = QPushButton("ASSEMBLE & FLASH TO SILICON -> ADVANCE TO PHASE 3")
        btn_assemble.setObjectName("primaryBtn")
        btn_assemble.clicked.connect(self.assemble_and_flash)
        top_bar.addWidget(btn_assemble)
        ed_layout.addLayout(top_bar)

        self.txt_code = QTextEdit()
        self.txt_code.setFont(QFont("Consolas", 11))
        ed_layout.addWidget(self.txt_code)
        layout.addWidget(editor_pane, 6)

        # Right: Linter & Cache Map Table
        side_pane = QWidget()
        s_layout = QVBoxLayout(side_pane)
        s_layout.setContentsMargins(0, 0, 0, 0)

        grp_lint = QGroupBox("LIVE ISA & HAZARD LINTER")
        l_lint = QVBoxLayout(grp_lint)
        self.lbl_lint = QLabel("Clean assembly. No hazard stalls detected.")
        self.lbl_lint.setWordWrap(True)
        l_lint.addWidget(self.lbl_lint)
        s_layout.addWidget(grp_lint)

        grp_map = QGroupBox("CACHE SET ALLOCATION PREVIEW")
        l_map = QVBoxLayout(grp_map)
        l_map.addWidget(QLabel("Maps data memory addresses to L1 cache set indices:"))
        self.tbl_cache_map = QTableWidget(0, 3)
        self.tbl_cache_map.setHorizontalHeaderLabels(["Address", "Value", "Target Set"])
        self.tbl_cache_map.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        l_map.addWidget(self.tbl_cache_map)
        s_layout.addWidget(grp_map)

        layout.addWidget(side_pane, 4)

    def load_preset_workload(self, name: str):
        w = CAMPAIGN_WORKLOADS.get(name) or FAULT_SCENARIOS.get(name)
        if w:
            self.txt_code.setPlainText(w["code"].strip())

    def assemble_and_flash(self):
        code = self.txt_code.toPlainText()
        cfg = self.get_hardware_config()
        assembler = Assembler(cfg.enabled_addressing_modes)

        try:
            mem_img, warnings = assembler.assemble(code)
            if warnings:
                self.lbl_lint.setStyleSheet("color: #F59E0B;")
                self.lbl_lint.setText("LINT WARNINGS:\n" + "\n".join(f"• {w}" for w in warnings))
            else:
                self.lbl_lint.setStyleSheet("color: #10B981;")
                self.lbl_lint.setText(f"Clean assembly! {len(mem_img.instructions)} instructions encoded.")

            # Update cache table
            self.tbl_cache_map.setRowCount(0)
            row = 0
            for seg in mem_img.data_segments:
                addr = seg["address"]
                for i, val in enumerate(seg["values"]):
                    cur_addr = addr + (i * 4)
                    set_idx = (cur_addr >> 4) % (cfg.cache_capacity_bytes // 16)
                    self.tbl_cache_map.insertRow(row)
                    self.tbl_cache_map.setItem(row, 0, QTableWidgetItem(f"0x{cur_addr:04X}"))
                    self.tbl_cache_map.setItem(row, 1, QTableWidgetItem(str(val)))
                    self.tbl_cache_map.setItem(row, 2, QTableWidgetItem(f"Set {set_idx}"))
                    row += 1

            # Initialize simulator
            self.simulator = Simulator(cfg, mem_img)
            init_snap = self.simulator._build_snapshot(["System Reset Initialized"], None)
            self.update_telemetry(init_snap)
            self.tabs.setCurrentIndex(2)

        except IsaValidationError as e:
            self.lbl_lint.setStyleSheet("color: #F43F5E;")
            self.lbl_lint.setText(f"ISA VALIDATION ERROR:\n{str(e)}")
            QMessageBox.critical(self, "ISA Validation Failed", str(e))

    # --------------------------------------------------------------------------
    # PHASE 3: TELEMETRY & BOTTLENECK HEATMAP
    # --------------------------------------------------------------------------
    def setup_phase3_tab(self):
        layout = QHBoxLayout(self.tab3)
        layout.setContentsMargins(10, 10, 10, 10)

        # Left: Main simulation dashboard
        left_pane = QWidget()
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # Performance Equation Ticker: T = (N * S) / R
        eq_frame = QFrame()
        eq_frame.setStyleSheet("background-color: #070B14; border: 1px solid #1E293B; border-radius: 6px;")
        eq_layout = QHBoxLayout(eq_frame)
        eq_layout.setContentsMargins(14, 10, 14, 10)

        self.lbl_eq_t = QLabel("0.00 ns")
        self.lbl_eq_t.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        self.lbl_eq_n = QLabel("0")
        self.lbl_eq_n.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        self.lbl_eq_s = QLabel("0.00")
        self.lbl_eq_s.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        self.lbl_eq_r = QLabel("0.00 GHz")
        self.lbl_eq_r.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        self.lbl_sim_cycles = QLabel("0")
        self.lbl_sim_cycles.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")

        eq_layout.addWidget(QLabel("TIME (T):"))
        eq_layout.addWidget(self.lbl_eq_t)
        eq_layout.addWidget(QLabel("="))
        eq_layout.addWidget(QLabel("INSTS (N):"))
        eq_layout.addWidget(self.lbl_eq_n)
        eq_layout.addWidget(QLabel("×"))
        eq_layout.addWidget(QLabel("CPI (S):"))
        eq_layout.addWidget(self.lbl_eq_s)
        eq_layout.addWidget(QLabel("/"))
        eq_layout.addWidget(QLabel("CLOCK (R):"))
        eq_layout.addWidget(self.lbl_eq_r)
        eq_layout.addStretch()
        eq_layout.addWidget(QLabel("CYCLES:"))
        eq_layout.addWidget(self.lbl_sim_cycles)

        left_layout.addWidget(eq_frame)

        # Control buttons
        ctrl_bar = QHBoxLayout()
        self.btn_step = QPushButton("Step Cycle")
        self.btn_step.clicked.connect(self.step_one_cycle)
        ctrl_bar.addWidget(self.btn_step)

        self.btn_run = QPushButton("Run / Pause")
        self.btn_run.setObjectName("primaryBtn")
        self.btn_run.clicked.connect(self.toggle_run_pause)
        ctrl_bar.addWidget(self.btn_run)

        self.btn_ff = QPushButton("Fast-Forward (Run to End)")
        self.btn_ff.clicked.connect(self.run_fast_forward)
        ctrl_bar.addWidget(self.btn_ff)

        self.btn_reset = QPushButton("Reset")
        self.btn_reset.clicked.connect(self.reset_sim)
        ctrl_bar.addWidget(self.btn_reset)

        ctrl_bar.addStretch()
        self.lbl_halt = QLabel("READY")
        self.lbl_halt.setStyleSheet("font-weight: bold; color: #10B981;")
        ctrl_bar.addWidget(self.lbl_halt)

        left_layout.addLayout(ctrl_bar)

        # 5-Stage Pipeline Visualizer
        pipe_box = QGroupBox("5-STAGE RISC PIPELINE OCCUPANCY (UNIT V)")
        p_layout = QGridLayout(pipe_box)
        self.card_if = QLabel("IF\n-")
        self.card_id = QLabel("ID\n-")
        self.card_ex = QLabel("EX\n-")
        self.card_mem = QLabel("MEM\n-")
        self.card_wb = QLabel("WB\n-")

        for idx, c in enumerate((self.card_if, self.card_id, self.card_ex, self.card_mem, self.card_wb)):
            c.setAlignment(Qt.AlignCenter)
            c.setStyleSheet("background-color: #131D31; border: 1px solid #1E293B; border-radius: 4px; padding: 10px; font-weight: bold;")
            p_layout.addWidget(c, 0, idx)

        left_layout.addWidget(pipe_box)

        # Thermal Heatmap & RTN Stream
        bot_layout = QHBoxLayout()

        heat_box = QGroupBox("SILICON THERMAL & ARBITRATION HEATMAP")
        h_l = QVBoxLayout(heat_box)
        self.lbl_temp_alu = QLabel("ALU Temperature: 35.0 °C")
        self.lbl_temp_cache = QLabel("L1 Cache Temperature: 35.0 °C")
        self.lbl_dma_stat = QLabel("DMA Bus Status: CPU Owned | Contention: 0")
        for lbl in (self.lbl_temp_alu, self.lbl_temp_cache, self.lbl_dma_stat):
            lbl.setStyleSheet("font-weight: 600; padding: 4px;")
            h_l.addWidget(lbl)
        bot_layout.addWidget(heat_box, 4)

        rtn_box = QGroupBox("REGISTER TRANSFER NOTATION (RTN) MICRO-OPS")
        r_l = QVBoxLayout(rtn_box)
        self.txt_rtn = QTextEdit()
        self.txt_rtn.setFont(QFont("Consolas", 10))
        self.txt_rtn.setReadOnly(True)
        r_l.addWidget(self.txt_rtn)
        bot_layout.addWidget(rtn_box, 6)

        left_layout.addLayout(bot_layout)
        layout.addWidget(left_pane, 7)

        # Right: Register File & Cache Telemetry Sidebar
        right_pane = QWidget()
        r_layout = QVBoxLayout(right_pane)
        r_layout.setContentsMargins(0, 0, 0, 0)

        reg_box = QGroupBox("ARCHITECTURAL REGISTERS (R0 – R15)")
        reg_l = QGridLayout(reg_box)
        self.reg_labels: List[QLabel] = []
        for i in range(16):
            lbl = QLabel(f"R{i}: 0")
            lbl.setStyleSheet("background-color: #070B14; border: 1px solid #1E293B; border-radius: 3px; padding: 3px; font-family: Consolas;")
            self.reg_labels.append(lbl)
            reg_l.addWidget(lbl, i // 2, i % 2)
        r_layout.addWidget(reg_box)

        cache_box = QGroupBox("L1 CACHE TELEMETRY & 3Cs")
        c_l = QGridLayout(cache_box)
        self.lbl_c_hits = QLabel("Hits: 0")
        self.lbl_c_misses = QLabel("Misses: 0")
        self.lbl_c_rate = QLabel("Hit Rate: 0.0%")
        self.lbl_c_comp = QLabel("Compulsory: 0")
        self.lbl_c_conf = QLabel("Conflict: 0")
        self.lbl_c_cap = QLabel("Capacity: 0")

        c_l.addWidget(self.lbl_c_hits, 0, 0)
        c_l.addWidget(self.lbl_c_misses, 0, 1)
        c_l.addWidget(self.lbl_c_rate, 1, 0, 1, 2)
        c_l.addWidget(self.lbl_c_comp, 2, 0)
        c_l.addWidget(self.lbl_c_conf, 2, 1)
        c_l.addWidget(self.lbl_c_cap, 3, 0)
        r_layout.addWidget(cache_box)

        layout.addWidget(right_pane, 3)

    def step_one_cycle(self):
        if not self.simulator or self.simulator.halted:
            return
        snap = self.simulator.step()
        self.update_telemetry(snap)

    def toggle_run_pause(self):
        if self.is_running:
            self.timer.stop()
            self.is_running = False
            self.btn_run.setText("Run")
        else:
            if not self.simulator or self.simulator.halted:
                return
            self.is_running = True
            self.btn_run.setText("Pause")
            self.timer.start(100) # 100 ms per cycle

    def on_timer_tick(self):
        if self.simulator and not self.simulator.halted:
            self.step_one_cycle()
        else:
            self.timer.stop()
            self.is_running = False
            self.btn_run.setText("Run")

    def run_fast_forward(self):
        if not self.simulator or self.simulator.halted:
            return
        self.timer.stop()
        self.is_running = False
        self.btn_run.setText("Run")
        snaps = self.simulator.run_to_completion(max_cycles=1000)
        if snaps:
            self.update_telemetry(snaps[-1])

    def reset_sim(self):
        self.timer.stop()
        self.is_running = False
        self.btn_run.setText("Run")
        if self.simulator:
            mem = self.simulator.mem_image
            cfg = self.simulator.config
            self.simulator = Simulator(cfg, mem)
            snap = self.simulator._build_snapshot(["System Reset"], None)
            self.update_telemetry(snap)
            self.txt_rtn.clear()

    def update_telemetry(self, snap: SimulationTickSnapshot):
        m = snap.metrics
        self.lbl_eq_t.setText(f"{m.T:.2f} ns")
        self.lbl_eq_n.setText(str(m.N))
        self.lbl_eq_s.setText(f"{m.S:.2f}")
        self.lbl_eq_r.setText(f"{m.R:.2f} GHz")
        self.lbl_sim_cycles.setText(str(snap.cycle))

        if snap.halted:
            self.lbl_halt.setStyleSheet("color: #F43F5E;")
            self.lbl_halt.setText(f"HALTED: {snap.halt_reason}")
        else:
            self.lbl_halt.setStyleSheet("color: #10B981;")
            self.lbl_halt.setText("RUNNING")

        # Registers
        for i, val in enumerate(snap.registers):
            self.reg_labels[i].setText(f"R{i}: {val}")

        # Pipeline stages
        if snap.pipeline:
            self.update_stage_card(self.card_if, "IF", snap.pipeline.IF)
            self.update_stage_card(self.card_id, "ID", snap.pipeline.ID)
            self.update_stage_card(self.card_ex, "EX", snap.pipeline.EX)
            self.update_stage_card(self.card_mem, "MEM", snap.pipeline.MEM)
            self.update_stage_card(self.card_wb, "WB", snap.pipeline.WB)

        # Thermal
        if snap.thermal:
            self.lbl_temp_alu.setText(f"ALU Temperature: {snap.thermal.alu_temp_c:.1f} °C")
            self.lbl_temp_cache.setText(f"L1 Cache Temperature: {snap.thermal.cache_temp_c:.1f} °C")

        # DMA
        if snap.dma:
            owner = "DMA BUS BURST" if snap.dma.bus_owned_by_dma else "CPU Bus Idle"
            self.lbl_dma_stat.setText(f"DMA Bus Status: {owner} | Contention: {snap.dma.contention_stalls}")

        # Cache
        if snap.cache:
            c = snap.cache
            tot = c.hits + c.misses
            rate = ((c.hits / tot) * 100.0) if tot > 0 else 0.0
            self.lbl_c_hits.setText(f"Hits: {c.hits}")
            self.lbl_c_misses.setText(f"Misses: {c.misses}")
            self.lbl_c_rate.setText(f"Hit Rate: {rate:.1f}%")
            self.lbl_c_comp.setText(f"Compulsory: {c.compulsory_misses}")
            self.lbl_c_conf.setText(f"Conflict: {c.conflict_misses}")
            self.lbl_c_cap.setText(f"Capacity: {c.capacity_misses}")

        # RTN micro-ops
        for op in snap.rtn_micro_ops:
            self.txt_rtn.append(f"[Cyc {snap.cycle}] {op}")

    def update_stage_card(self, lbl: QLabel, stage_name: str, stage_data):
        if stage_data.is_bubbled or stage_data.is_stalled:
            lbl.setStyleSheet("background-color: rgba(244, 63, 94, 0.2); border: 1px solid #F43F5E; border-radius: 4px; padding: 10px; font-weight: bold; color: #FDA4AF;")
            lbl.setText(f"{stage_name} [STALL]\n{stage_data.stall_reason or stage_data.instruction_raw or 'BUBBLE'}")
        else:
            lbl.setStyleSheet("background-color: #131D31; border: 1px solid #38BDF8; border-radius: 4px; padding: 10px; font-weight: bold; color: #F8FAFC;")
            lbl.setText(f"{stage_name}\n{stage_data.instruction_raw or '-'}")

    def open_web_browser(self):
        import webbrowser
        webbrowser.open("http://localhost:8000")

def run_gui():
    app = QApplication.instance() or QApplication(sys.argv)
    window = TapeoutWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    run_gui()

