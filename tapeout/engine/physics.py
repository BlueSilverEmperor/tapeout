"""
Tapeout: Silicon Physics & 25CSE211 Trade-off Invariant Engine
Calculates Area (mm²), TDP (W), Critical Path Delay (ns), Clock Rate R (GHz),
and validates physical budgets.
"""

from typing import Dict
from tapeout.engine.types import (
    HardwareConfig,
    PhysicalMetrics,
    BusTopology,
    ControlUnitType,
    MultiplierAlgorithm,
    DividerAlgorithm,
    CacheMapping,
    CacheReplacement,
    BranchPredictionMode,
    IoMode,
)

def calculate_physical_metrics(config: HardwareConfig) -> PhysicalMetrics:
    area_breakdown: Dict[str, float] = {}
    tdp_breakdown: Dict[str, float] = {}
    delay_breakdown: Dict[str, float] = {}

    # 1. Bus Topology (Unit II)
    if config.bus_topology == BusTopology.SINGLE_BUS:
        area_breakdown["Datapath (Single-Bus)"] = 8.50
        tdp_breakdown["Datapath (Single-Bus)"] = 2.40
        delay_breakdown["Datapath Bus Transfer"] = 0.45
    else:
        # 3-Bus: triplicated routing, 3 parallel ports on regfile, higher capacitive bus loading
        area_breakdown["Datapath (3-Bus Tri-Channel)"] = 22.00
        tdp_breakdown["Datapath (3-Bus Tri-Channel)"] = 6.80
        delay_breakdown["Datapath Bus Transfer"] = 0.85

    # 2. Control Unit (Unit II)
    if config.control_unit == ControlUnitType.HARDWIRED:
        area_breakdown["Control Unit (Hardwired)"] = 12.00
        tdp_breakdown["Control Unit (Hardwired)"] = 4.20
        delay_breakdown["Control Unit Logic"] = 0.50
    else:
        # Microprogrammed: Control Store ROM + sequencing micro-PC logic
        area_breakdown["Control Unit (Microprogrammed ROM)"] = 24.00
        tdp_breakdown["Control Unit (Microprogrammed ROM)"] = 7.50
        delay_breakdown["Control Unit Logic"] = 1.10

    # 3. Addressing Mode Decoder & AGU (Unit I)
    agu_area = 4.00
    agu_tdp = 1.00
    agu_delay = 0.20

    modes = config.enabled_addressing_modes
    if modes.get("DIRECT", False):
        agu_area += 1.50
        agu_tdp += 0.40
        agu_delay += 0.08
    if modes.get("REGISTER_INDIRECT", False):
        agu_area += 1.80
        agu_tdp += 0.50
        agu_delay += 0.10
    if modes.get("INDIRECT", False):
        agu_area += 3.20
        agu_tdp += 0.90
        agu_delay += 0.25
    if modes.get("DISPLACEMENT", False):
        agu_area += 3.50
        agu_tdp += 1.10
        agu_delay += 0.22
    if modes.get("AUTOINCREMENT", False):
        agu_area += 2.80
        agu_tdp += 0.80
        agu_delay += 0.18

    area_breakdown["Address Generation Unit (AGU)"] = round(agu_area, 2)
    tdp_breakdown["Address Generation Unit (AGU)"] = round(agu_tdp, 2)
    delay_breakdown["Address Generation Unit"] = round(agu_delay, 2)

    # 4. Multiplier (Unit IV)
    if config.multiplier == MultiplierAlgorithm.SHIFT_ADD:
        area_breakdown["ALU Multiplier (Shift-Add)"] = 3.50
        tdp_breakdown["ALU Multiplier (Shift-Add)"] = 1.20
        delay_breakdown["ALU Multiplier"] = 0.35
    elif config.multiplier == MultiplierAlgorithm.BOOTH:
        area_breakdown["ALU Multiplier (Booth)"] = 9.00
        tdp_breakdown["ALU Multiplier (Booth)"] = 3.50
        delay_breakdown["ALU Multiplier"] = 0.65
    elif config.multiplier == MultiplierAlgorithm.RADIX4_BIT_PAIR:
        area_breakdown["ALU Multiplier (Radix-4 Bit-Pair)"] = 18.50
        tdp_breakdown["ALU Multiplier (Radix-4 Bit-Pair)"] = 7.20
        delay_breakdown["ALU Multiplier"] = 1.05

    # 5. Divider (Unit IV)
    if config.divider == DividerAlgorithm.RESTORING:
        area_breakdown["ALU Divider (Restoring)"] = 4.00
        tdp_breakdown["ALU Divider (Restoring)"] = 1.50
        delay_breakdown["ALU Divider"] = 0.40
    elif config.divider == DividerAlgorithm.NON_RESTORING:
        area_breakdown["ALU Divider (Non-Restoring)"] = 8.50
        tdp_breakdown["ALU Divider (Non-Restoring)"] = 3.20
        delay_breakdown["ALU Divider"] = 0.70

    # 6. Cache Memory Hierarchy (Unit III)
    if config.cache_enabled:
        sram_area = round((config.cache_capacity_bytes * 0.006) + 3.0, 2)
        sram_tdp = round((config.cache_capacity_bytes / 1024.0) * 0.8 + 1.2, 2)
        area_breakdown[f"L1 SRAM Cache ({config.cache_capacity_bytes}B)"] = sram_area
        tdp_breakdown[f"L1 SRAM Cache ({config.cache_capacity_bytes}B)"] = sram_tdp

        # Cache comparator delay penalties based on associativity
        tag_delay = 0.25
        assoc_area = 1.00
        if config.cache_mapping == CacheMapping.DIRECT_MAPPED:
            tag_delay = 0.25
            assoc_area = 1.00
        elif config.cache_mapping == CacheMapping.SET_ASSOCIATIVE_2:
            tag_delay = 0.45
            assoc_area = 2.20
        elif config.cache_mapping == CacheMapping.SET_ASSOCIATIVE_4:
            tag_delay = 0.75
            assoc_area = 4.80
        elif config.cache_mapping == CacheMapping.SET_ASSOCIATIVE_8:
            tag_delay = 1.10
            assoc_area = 9.50
        elif config.cache_mapping == CacheMapping.FULLY_ASSOCIATIVE:
            tag_delay = 1.65
            assoc_area = 16.00

        area_breakdown["Cache Comparators & Muxes"] = assoc_area
        delay_breakdown["L1 Cache Tag Comparator & Access"] = tag_delay

        repl_area = 0.50
        repl_delay = 0.05
        if config.cache_replacement == CacheReplacement.FIFO:
            repl_area = 1.40
            repl_delay = 0.12
        elif config.cache_replacement == CacheReplacement.LRU:
            repl_area = 3.60
            repl_delay = 0.32
        area_breakdown["Cache Replacement Logic"] = repl_area
        delay_breakdown["Cache Replacement Update"] = repl_delay
    else:
        area_breakdown["DRAM Controller Interface"] = 3.00
        tdp_breakdown["DRAM Controller Interface"] = 1.00
        delay_breakdown["Memory Bus Interface"] = 0.30

    # 7. Pipeline & Hazards (Unit V)
    if config.pipeline_enabled:
        area_breakdown["5-Stage Pipeline Registers & Logic"] = 15.00
        tdp_breakdown["5-Stage Pipeline Registers & Logic"] = 5.00
        delay_breakdown["Pipeline Stage Interlock"] = 0.55

        if config.data_forwarding_enabled:
            area_breakdown["Data Forwarding Unit (Bypass Muxes)"] = 6.00
            tdp_breakdown["Data Forwarding Unit (Bypass Muxes)"] = 2.50
            delay_breakdown["Forwarding Bypass Multiplexers"] = 0.40

        if config.hazard_detection_unit_enabled:
            area_breakdown["Hazard Detection Unit (Load-Use)"] = 3.50
            tdp_breakdown["Hazard Detection Unit (Load-Use)"] = 1.20
            delay_breakdown["Hazard Detection Logic"] = 0.25

        if config.branch_prediction in (BranchPredictionMode.STATIC_NOT_TAKEN, BranchPredictionMode.STATIC_TAKEN):
            area_breakdown["Static Branch Predictor"] = 1.00
            tdp_breakdown["Static Branch Predictor"] = 0.30
            delay_breakdown["Branch Decision Logic"] = 0.05
        elif config.branch_prediction == BranchPredictionMode.BTB_2BIT_SATURATING:
            area_breakdown["2-bit Saturating BTB Cache"] = 8.50
            tdp_breakdown["2-bit Saturating BTB Cache"] = 3.00
            delay_breakdown["Branch Target Buffer Lookup"] = 0.45
        elif config.branch_prediction == BranchPredictionMode.BRANCH_DELAY_SLOT:
            area_breakdown["Branch Delay Slot Sequencer"] = 2.00
            tdp_breakdown["Branch Delay Slot Sequencer"] = 0.60
            delay_breakdown["Branch Delay Sequencer"] = 0.10
    else:
        area_breakdown["Single/Multi-Cycle Sequencer"] = 5.00
        tdp_breakdown["Single/Multi-Cycle Sequencer"] = 2.00
        delay_breakdown["Execution Sequencer"] = 0.40

    # 8. I/O & DMA Controller (Unit IV)
    if config.io_mode == IoMode.PROGRAMMED_POLLING:
        area_breakdown["I/O Status Register (Polling)"] = 2.00
        tdp_breakdown["I/O Status Register (Polling)"] = 0.60
        delay_breakdown["I/O Bus Interface"] = 0.10
    elif config.io_mode == IoMode.INTERRUPT_DRIVEN:
        area_breakdown["Vectored Interrupt Controller"] = 5.50
        tdp_breakdown["Vectored Interrupt Controller"] = 1.80
        delay_breakdown["Interrupt Arbiter"] = 0.25
    elif config.io_mode == IoMode.DMA:
        dma_area = 10.00 + (config.dma_channels * 3.00)
        dma_tdp = 3.50 + (config.dma_channels * 1.00)
        area_breakdown[f"DMA Controller ({config.dma_channels} ch, {config.dma_mode.value})"] = round(dma_area, 2)
        tdp_breakdown[f"DMA Controller ({config.dma_channels} ch, {config.dma_mode.value})"] = round(dma_tdp, 2)
        delay_breakdown["DMA Bus Arbiter"] = 0.50

    total_area_mm2 = round(sum(area_breakdown.values()), 2)
    total_tdp_w = round(sum(tdp_breakdown.values()), 2)

    # Critical path delay is maximum of circuit stage delays + clock setup/hold/jitter margin (0.15 ns)
    max_delay = max(delay_breakdown.values())
    critical_path_delay_ns = round(max_delay + 0.15, 3)
    clock_rate_ghz = round(1.0 / critical_path_delay_ns, 3)

    is_within_budget = (total_area_mm2 <= config.max_die_area_mm2) and (total_tdp_w <= config.max_tdp_w)

    return PhysicalMetrics(
        total_area_mm2=total_area_mm2,
        total_tdp_w=total_tdp_w,
        critical_path_delay_ns=critical_path_delay_ns,
        clock_rate_ghz=clock_rate_ghz,
        is_within_budget=is_within_budget,
        area_breakdown=area_breakdown,
        tdp_breakdown=tdp_breakdown,
        delay_breakdown=delay_breakdown,
    )

