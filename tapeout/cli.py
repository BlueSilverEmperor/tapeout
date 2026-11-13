"""
Tapeout CLI: Terminal Silicon Simulator & Benchmark Runner
"""

import sys
import argparse
from tapeout.engine.types import HardwareConfig
from tapeout.engine.simulator import Simulator
from tapeout.engine.physics import calculate_physical_metrics
from tapeout.isa.assembler import Assembler
from tapeout.workloads.benchmarks import CAMPAIGN_WORKLOADS
from tapeout.workloads.scenarios import FAULT_SCENARIOS

def run_workload_cli(name: str):
    workload = CAMPAIGN_WORKLOADS.get(name) or FAULT_SCENARIOS.get(name)
    if not workload:
        print(f"Error: Unknown workload '{name}'. Choose from: {list(CAMPAIGN_WORKLOADS.keys()) + list(FAULT_SCENARIOS.keys())}")
        sys.exit(1)

    print(f"\n[+] Loading Workload: {workload['name']} ({workload['unit']})")
    
    # Configure silicon with all necessary addressing modes enabled for benchmark
    cfg = HardwareConfig(
        enabled_addressing_modes={
            "IMMEDIATE": True,
            "REGISTER": True,
            "DIRECT": True,
            "INDIRECT": True,
            "REGISTER_INDIRECT": True,
            "DISPLACEMENT": True,
            "AUTOINCREMENT": True,
        }
    )
    metrics = calculate_physical_metrics(cfg)
    print(f"[+] Silicon Specs: Area={metrics.total_area_mm2} mm², TDP={metrics.total_tdp_w} W, R={metrics.clock_rate_ghz} GHz")

    assembler = Assembler(cfg.enabled_addressing_modes)
    mem_img, warnings = assembler.assemble(workload["code"])
    if warnings:
        print("[!] Warnings:")
        for w in warnings:
            print(f"    • {w}")

    print(f"[+] Assembled {len(mem_img.instructions)} instructions. Executing simulation...")
    sim = Simulator(cfg, mem_img)
    snapshots = sim.run_to_completion(max_cycles=1000)

    final = snapshots[-1]
    m = final.metrics
    print("\n" + "=" * 60)
    print(f"  BASIC PERFORMANCE EQUATION RESULTS: T = (N * S) / R")
    print("=" * 60)
    print(f"  Total Cycles:       {final.cycle}")
    print(f"  Instruction Count:  N = {m.N}")
    print(f"  Average CPI:        S = {m.S:.3f}")
    print(f"  Clock Frequency:    R = {m.R:.3f} GHz")
    print(f"  Execution Time:     T = {m.T:.3f} ns")
    print(f"  Halt Reason:        {sim.halt_reason}")
    print("=" * 60)
    print("  Architectural Registers:")
    for i in range(0, 16, 4):
        line = "  " + " | ".join(f"R{r:2d}: {sim.registers[r]:8d}" for r in range(i, min(i+4, 16)))
        print(line)
    print("=" * 60 + "\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tapeout Co-Design CLI")
    parser.add_argument("workload", nargs="?", default="image_blur", help="Workload name to simulate")
    args = parser.parse_args()
    run_workload_cli(args.workload)
