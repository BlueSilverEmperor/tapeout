"""
Milestone 4: Campaign Workloads & Benchmark Verification Tests
Audit Gates:
1. 2D Image Blur Filter: executes convolution stencil, sums to 540, averages to 60.
2. 2x2 Matrix Multiplication: evaluates signed MAC, yields exact product C[0][0] = -1.
3. Fibonacci: computes Fib(8) = 21 with iterative displacement updates.
4. FIR Filter & DMA Audio Streamer: streams memory concurrently with CPU execution.
5. Binary Search: successfully locates key in sorted array with 2-bit saturating BTB.
"""

import pytest
from tapeout.engine.types import (
    HardwareConfig,
    AddressingMode,
    MultiplierAlgorithm,
    DividerAlgorithm,
    CacheMapping,
    BranchPredictionMode,
)
from tapeout.engine.simulator import Simulator
from tapeout.isa.assembler import Assembler
from tapeout.workloads.benchmarks import CAMPAIGN_WORKLOADS
from tapeout.workloads.scenarios import FAULT_SCENARIOS

def test_workload_image_blur_filter():
    workload = CAMPAIGN_WORKLOADS["image_blur"]
    assembler = Assembler({m.value: True for m in AddressingMode})
    mem_img, warnings = assembler.assemble(workload["code"])

    cfg = HardwareConfig(
        multiplier=MultiplierAlgorithm.RADIX4_BIT_PAIR,
        divider=DividerAlgorithm.NON_RESTORING,
        cache_enabled=True
    )
    sim = Simulator(cfg, mem_img)
    sim.run_to_completion(max_cycles=1000)

    # 9 pixels: 12 + 24 + 36 + 48 + 60 + 72 + 84 + 96 + 108 = 540
    # Average = 540 / 9 = 60
    assert sim.registers[2] == 540 # Sum accumulator
    assert sim.registers[7] == 60  # Average pixel quotient
    assert sim.halted is True

def test_workload_matrix_multiplication():
    workload = CAMPAIGN_WORKLOADS["matrix_multiply"]
    assembler = Assembler({m.value: True for m in AddressingMode})
    mem_img, warnings = assembler.assemble(workload["code"])

    cfg = HardwareConfig(
        multiplier=MultiplierAlgorithm.BOOTH,
        cache_enabled=True
    )
    sim = Simulator(cfg, mem_img)
    sim.run_to_completion(max_cycles=500)

    # C[0][0] = (2 * 1) + (3 * -1) = 2 - 3 = -1
    assert sim.registers[5] == 2   # A[0][0] * B[0][0] = 2 * 1 = 2
    assert sim.registers[8] == -3  # A[0][1] * B[1][0] = 3 * -1 = -3
    assert sim.registers[9] == -1  # C[0][0] = -1
    assert sim.memory[0x1020] == -1
    assert sim.halted is True

def test_workload_fibonacci_sequence():
    workload = CAMPAIGN_WORKLOADS["fibonacci_recursive"]
    assembler = Assembler({m.value: True for m in AddressingMode})
    mem_img, warnings = assembler.assemble(workload["code"])

    cfg = HardwareConfig(pipeline_enabled=True)
    sim = Simulator(cfg, mem_img)
    sim.run_to_completion(max_cycles=500)

    # Fib(8) = 21 (sequence: 0, 1, 1, 2, 3, 5, 8, 13, 21)
    assert sim.registers[5] == 21
    assert sim.memory[0x1000] == 21
    assert sim.halted is True

def test_workload_fir_filter_dma():
    workload = CAMPAIGN_WORKLOADS["fir_filter_dma"]
    assembler = Assembler({m.value: True for m in AddressingMode})
    mem_img, warnings = assembler.assemble(workload["code"])

    cfg = HardwareConfig(
        multiplier=MultiplierAlgorithm.RADIX4_BIT_PAIR,
        cache_enabled=True
    )
    sim = Simulator(cfg, mem_img)
    sim.run_to_completion(max_cycles=500)

    # Filter: (5 * 2) + (10 * 3) = 10 + 30 = 40
    assert sim.registers[2] == 40
    assert sim.memory[0x1040] == 40
    assert sim.halted is True

def test_workload_binary_search():
    workload = CAMPAIGN_WORKLOADS["binary_search"]
    assembler = Assembler({m.value: True for m in AddressingMode})
    mem_img, warnings = assembler.assemble(workload["code"])

    cfg = HardwareConfig(
        pipeline_enabled=True,
        branch_prediction=BranchPredictionMode.BTB_2BIT_SATURATING
    )
    sim = Simulator(cfg, mem_img)
    sim.run_to_completion(max_cycles=500)

    # Array: [10, 20, 30, 42, 50, 60, 70, 80]
    # Key 42 is located at index 3
    assert sim.registers[10] == 3
    assert sim.memory[0x1050] == 3
    assert sim.halted is True

