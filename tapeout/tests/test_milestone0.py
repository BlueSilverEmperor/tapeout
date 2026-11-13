"""
Milestone 0: Repository Scaffolding & Silicon Physics Trade-off Verification
Audit Gate: All physical metrics mutate in the expected direction according to 25CSE211.
"""

import pytest
from tapeout.engine.types import (
    HardwareConfig,
    BusTopology,
    ControlUnitType,
    MultiplierAlgorithm,
    CacheMapping,
    AddressingMode,
)
from tapeout.engine.physics import calculate_physical_metrics

def test_default_hardware_config_baseline():
    config = HardwareConfig()
    metrics = calculate_physical_metrics(config)

    assert 30.0 < metrics.total_area_mm2 < 120.0
    assert 10.0 < metrics.total_tdp_w < 40.0
    assert 0.2 < metrics.critical_path_delay_ns < 2.0
    assert 0.5 < metrics.clock_rate_ghz < 4.0
    assert metrics.is_within_budget is True

def test_single_bus_vs_three_bus_tradeoff():
    cfg_1bus = HardwareConfig(bus_topology=BusTopology.SINGLE_BUS)
    cfg_3bus = HardwareConfig(bus_topology=BusTopology.THREE_BUS)

    m1 = calculate_physical_metrics(cfg_1bus)
    m3 = calculate_physical_metrics(cfg_3bus)

    # 3-Bus consumes more Area and TDP, has higher bus delay, thus lower R
    assert m3.total_area_mm2 > m1.total_area_mm2
    assert m3.total_tdp_w > m1.total_tdp_w
    assert m3.critical_path_delay_ns > m1.critical_path_delay_ns
    assert m3.clock_rate_ghz < m1.clock_rate_ghz

def test_multiplier_algorithm_hierarchy():
    m_shift = calculate_physical_metrics(HardwareConfig(multiplier=MultiplierAlgorithm.SHIFT_ADD))
    m_booth = calculate_physical_metrics(HardwareConfig(multiplier=MultiplierAlgorithm.BOOTH))
    m_radix4 = calculate_physical_metrics(HardwareConfig(multiplier=MultiplierAlgorithm.RADIX4_BIT_PAIR))

    # Area, TDP, and delay scale up with complex hardware
    assert m_booth.total_area_mm2 > m_shift.total_area_mm2
    assert m_booth.total_tdp_w > m_shift.total_tdp_w
    assert m_booth.critical_path_delay_ns > m_shift.critical_path_delay_ns

    assert m_radix4.total_area_mm2 > m_booth.total_area_mm2
    assert m_radix4.total_tdp_w > m_booth.total_tdp_w
    assert m_radix4.critical_path_delay_ns > m_booth.critical_path_delay_ns

def test_cache_associativity_comparator_delay():
    m_direct = calculate_physical_metrics(HardwareConfig(cache_mapping=CacheMapping.DIRECT_MAPPED))
    m_4way = calculate_physical_metrics(HardwareConfig(cache_mapping=CacheMapping.SET_ASSOCIATIVE_4))
    m_8way = calculate_physical_metrics(HardwareConfig(cache_mapping=CacheMapping.SET_ASSOCIATIVE_8))

    assert m_4way.total_area_mm2 > m_direct.total_area_mm2
    assert m_4way.critical_path_delay_ns > m_direct.critical_path_delay_ns
    assert m_4way.clock_rate_ghz < m_direct.clock_rate_ghz

    assert m_8way.total_area_mm2 > m_4way.total_area_mm2
    assert m_8way.critical_path_delay_ns > m_4way.critical_path_delay_ns
    assert m_8way.clock_rate_ghz < m_4way.clock_rate_ghz

def test_addressing_modes_expansion_penalty():
    min_modes = {
        AddressingMode.IMMEDIATE.value: True,
        AddressingMode.REGISTER.value: True,
        AddressingMode.DIRECT.value: False,
        AddressingMode.INDIRECT.value: False,
        AddressingMode.REGISTER_INDIRECT.value: False,
        AddressingMode.DISPLACEMENT.value: False,
        AddressingMode.AUTOINCREMENT.value: False,
    }
    full_modes = {k: True for k in min_modes.keys()}

    m_min = calculate_physical_metrics(HardwareConfig(enabled_addressing_modes=min_modes))
    m_full = calculate_physical_metrics(HardwareConfig(enabled_addressing_modes=full_modes))

    assert m_full.total_area_mm2 > m_min.total_area_mm2
    assert m_full.total_tdp_w > m_min.total_tdp_w
    assert m_full.critical_path_delay_ns > m_min.critical_path_delay_ns

def test_control_unit_hardwired_vs_microprogrammed():
    m_hardwired = calculate_physical_metrics(HardwareConfig(control_unit=ControlUnitType.HARDWIRED))
    m_microprog = calculate_physical_metrics(HardwareConfig(control_unit=ControlUnitType.MICROPROGRAMMED))

    assert m_microprog.total_area_mm2 > m_hardwired.total_area_mm2
    assert m_microprog.total_tdp_w > m_hardwired.total_tdp_w
    assert m_microprog.critical_path_delay_ns > m_hardwired.critical_path_delay_ns
    assert m_microprog.clock_rate_ghz < m_hardwired.clock_rate_ghz

