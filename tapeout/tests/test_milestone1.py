"""
Milestone 1: Deterministic CPU, Datapath, ALU & ISA Tests
Audit Gates:
1. Signed multiplication & division bit-exact parity with cycle latency hierarchy.
2. 3-Bus completes register-to-register ops in fewer micro-steps than Single-Bus.
3. Disabled addressing modes raise IsaValidationError during assembly.
4. RTN strings emitted deterministically.
"""

import pytest
from tapeout.engine.types import (
    HardwareConfig,
    BusTopology,
    ControlUnitType,
    MultiplierAlgorithm,
    DividerAlgorithm,
    AddressingMode,
)
from tapeout.engine.alu import AluEngine
from tapeout.engine.datapath import DatapathEngine
from tapeout.engine.physics import calculate_physical_metrics
from tapeout.isa.assembler import Assembler
from tapeout.isa.addressing import IsaValidationError

def test_signed_multiplication_bit_exact_parity():
    test_cases = [
        (-7, 6, -42),
        (-12, -12, 144),
        (15, -3, -45),
        (1234, 5678, 7006652),
        (-1, -1, 1),
        (0, 999, 0),
    ]

    for m, q, expected in test_cases:
        res_shift, cyc_shift, _ = AluEngine.execute_mul(MultiplierAlgorithm.SHIFT_ADD, m, q)
        res_booth, cyc_booth, _ = AluEngine.execute_mul(MultiplierAlgorithm.BOOTH, m, q)
        res_radix4, cyc_radix4, _ = AluEngine.execute_mul(MultiplierAlgorithm.RADIX4_BIT_PAIR, m, q)

        # All 3 algorithms produce bit-exact signed mathematical product
        assert res_shift == expected
        assert res_booth == expected
        assert res_radix4 == expected

        # Latency hierarchy invariant: Shift-Add (32) > Booth (16) > Radix-4 (8)
        assert cyc_shift == 32
        assert cyc_booth == 16
        assert cyc_radix4 == 8

def test_integer_division_restoring_and_non_restoring():
    test_cases = [
        (42, 6, 7, 0),
        (-100, 7, -14, -2),
        (100, -7, -14, 2),
        (-50, -5, 10, 0),
        (7, 10, 0, 7),
    ]

    for dvd, dvs, exp_q, exp_r in test_cases:
        q_rest, r_rest, cyc_rest, _ = AluEngine.execute_div(DividerAlgorithm.RESTORING, dvd, dvs)
        q_non, r_non, cyc_non, _ = AluEngine.execute_div(DividerAlgorithm.NON_RESTORING, dvd, dvs)

        assert q_rest == exp_q
        assert r_rest == exp_r
        assert q_non == exp_q
        assert r_non == exp_r

        # Restoring takes 32 cycles, non-restoring takes 16 cycles
        assert cyc_rest == 32
        assert cyc_non == 16

def test_datapath_single_bus_vs_three_bus_microsteps():
    dp_single = DatapathEngine(BusTopology.SINGLE_BUS, ControlUnitType.HARDWIRED)
    dp_three = DatapathEngine(BusTopology.THREE_BUS, ControlUnitType.HARDWIRED)

    # ALU ADD operation: R1 = R2 + R3
    steps_1, cyc_1, trace_1 = dp_single.generate_execute_rtn("ADD", "R1", "R2", "R3")
    steps_3, cyc_3, trace_3 = dp_three.generate_execute_rtn("ADD", "R1", "R2", "R3")

    # Single-Bus requires 3 serialized steps (R2->Y, R3+Y->Z, Z->R1)
    assert cyc_1 == 3
    assert len(steps_1) == 3
    assert "Y_in" in steps_1[0]
    assert "Z_in" in steps_1[1]
    assert "R1_in" in steps_1[2]

    # Three-Bus executes in 1 single concurrent step via Bus A, B, and C
    assert cyc_3 == 1
    assert len(steps_3) == 1
    assert "BusA=R2" in steps_3[0]
    assert "BusB=R3" in steps_3[0]
    assert "BusC=R1" in steps_3[0]

    # Verify physical trade-off: 3-Bus has lower clock rate R despite fewer microsteps
    m1 = calculate_physical_metrics(HardwareConfig(bus_topology=BusTopology.SINGLE_BUS))
    m3 = calculate_physical_metrics(HardwareConfig(bus_topology=BusTopology.THREE_BUS))
    assert m3.clock_rate_ghz < m1.clock_rate_ghz

def test_rtn_fetch_emission():
    dp = DatapathEngine(BusTopology.SINGLE_BUS, ControlUnitType.HARDWIRED)
    steps, cycles = dp.generate_fetch_rtn(0x100)
    assert cycles == 3
    assert any("MAR_in" in s for s in steps)
    assert any("IR_in" in s for s in steps)

def test_disabled_addressing_mode_assembly_validation():
    # Only Immediate and Register enabled
    modes = {
        AddressingMode.IMMEDIATE.value: True,
        AddressingMode.REGISTER.value: True,
        AddressingMode.DIRECT.value: False,
        AddressingMode.INDIRECT.value: False,
        AddressingMode.REGISTER_INDIRECT.value: False,
        AddressingMode.DISPLACEMENT.value: False,
        AddressingMode.AUTOINCREMENT.value: False,
    }

    assembler = Assembler(modes)

    valid_code = """
    .text
    MOV R1, #42
    ADD R2, R1, #8
    HLT
    """
    image, warnings = assembler.assemble(valid_code)
    assert len(image.instructions) == 3

    # Attempting to use displacement [R1 + 4] when disabled must raise IsaValidationError
    invalid_code = """
    .text
    LOAD R3, [R1 + 4]
    HLT
    """
    with pytest.raises(IsaValidationError) as exc_info:
        assembler.assemble(invalid_code)
    assert "DISPLACEMENT' is DISABLED" in str(exc_info.value)

    # Attempting to use autoincrement (R1)+ when disabled must raise IsaValidationError
    autoinc_code = """
    .text
    LOAD R3, (R1)+
    HLT
    """
    with pytest.raises(IsaValidationError) as exc_info2:
        assembler.assemble(autoinc_code)
    assert "AUTOINCREMENT' is DISABLED" in str(exc_info2.value)

def test_assembler_linting_detects_load_use_hazard():
    modes = {k: True for k in AddressingMode}
    assembler = Assembler({m.value: True for m in AddressingMode})

    code_with_hazard = """
    .text
    LOAD R1, [100]
    ADD R2, R1, #5
    HLT
    """
    _, warnings = assembler.assemble(code_with_hazard)
    assert len(warnings) > 0
    assert any("Load-Use RAW Hazard" in w for w in warnings)

