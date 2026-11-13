"""
Tapeout: Master Deterministic Simulation Engine
Course Code: 25CSE211
Orchestrates:
- Datapath, ALU, Control Store, Cache, 5-Stage Pipeline, and DMA
- Emits bit-exact, cycle-accurate SimulationTickSnapshot on every cycle
- Computes Basic Performance Equation: T = (N * S) / R
"""

from typing import List, Dict, Optional, Tuple, Any
from tapeout.engine.types import (
    HardwareConfig,
    MemoryImage,
    FaultConfig,
    SimulationTickSnapshot,
    PerformanceEquationMetrics,
    ThermalState,
    BusActivityTrace,
    PipelineState,
    CacheSnapshot,
)
from tapeout.engine.physics import calculate_physical_metrics
from tapeout.engine.alu import AluEngine, to_int32
from tapeout.engine.datapath import DatapathEngine
from tapeout.engine.cache import CacheSimulator
from tapeout.engine.pipeline import PipelineEngine
from tapeout.engine.dma import DmaController
from tapeout.isa.instructions import REG_MAP

class Simulator:
    """
    Headless, deterministic simulation core.
    """

    def __init__(
        self,
        config: HardwareConfig,
        memory_image: MemoryImage,
        fault_config: Optional[FaultConfig] = None
    ):
        self.config = config
        self.mem_image = memory_image
        self.fault_config = fault_config or FaultConfig()

        self.physical_metrics = calculate_physical_metrics(config)
        self.clock_rate_ghz = self.physical_metrics.clock_rate_ghz

        # Subsystems
        self.datapath = DatapathEngine(config.bus_topology, config.control_unit)
        self.cache = CacheSimulator(
            capacity_bytes=config.cache_capacity_bytes,
            block_size_bytes=config.cache_block_size_bytes,
            mapping=config.cache_mapping,
            replacement=config.cache_replacement,
            write_policy=config.cache_write_policy,
            dram_latency_cycles=config.dram_latency_cycles,
            prng_seed=config.prng_seed
        ) if config.cache_enabled else None

        self.pipeline = PipelineEngine(
            data_forwarding_enabled=config.data_forwarding_enabled,
            hazard_detection_enabled=config.hazard_detection_unit_enabled,
            branch_prediction=config.branch_prediction
        ) if config.pipeline_enabled else None

        self.dma = DmaController(
            io_mode=config.io_mode,
            dma_mode=config.dma_mode,
            num_channels=config.dma_channels
        )
        if memory_image.dma_descriptors:
            self.dma.load_descriptors(memory_image.dma_descriptors)

        # Architectural Registers
        self.registers: List[int] = [0] * 16 # R0 to R15
        self.registers[13] = 0x7FFC # SP initial stack top
        self.status_flags = {
            "zero": False,
            "negative": False,
            "carry": False,
            "overflow": False,
        }

        # Memory mapping
        self.memory: Dict[int, int] = {}
        for seg in memory_image.data_segments:
            addr = seg["address"]
            for val in seg["values"]:
                self.memory[addr] = val
                addr += 4

        self.instruction_map: Dict[int, Dict[str, Any]] = {
            inst["address"]: inst for inst in memory_image.instructions
        }

        # Simulation state
        self.cycle = 0
        self.pc = 0x0000
        self.instruction_count = 0
        self.halted = False
        self.halt_reason: Optional[str] = None

        # Multi-cycle operation wait counters
        self.multi_cycle_busy_cycles = 0
        self.active_rtn_stream: List[str] = []

        # Thermal state
        self.thermal = ThermalState()

    def get_reg_val(self, reg_name: str) -> int:
        idx = REG_MAP.get(reg_name.upper(), 0)
        return self.registers[idx]

    def set_reg_val(self, reg_name: str, val: int):
        idx = REG_MAP.get(reg_name.upper(), 0)
        if idx != 0: # R0 is hardwired to 0 (or standard zero register)
            self.registers[idx] = to_int32(val)

    def evaluate_branch_condition(self, mnemonic: str, r1_val: int, r2_val: int) -> bool:
        diff = r1_val - r2_val
        if mnemonic == "BEQ":
            return diff == 0
        elif mnemonic == "BNE":
            return diff != 0
        elif mnemonic == "BLT":
            return diff < 0
        elif mnemonic == "BGE":
            return diff >= 0
        elif mnemonic == "BLE":
            return diff <= 0
        elif mnemonic == "BGT":
            return diff > 0
        return False

    def step(self) -> SimulationTickSnapshot:
        """
        Advances simulation by 1 cycle.
        """
        if self.halted:
            return self._build_snapshot([], BusActivityTrace())

        self.cycle += 1
        rtn_this_cycle: List[str] = []
        bus_trace = BusActivityTrace()

        # Step DMA
        cpu_requesting_mem = False # Updated when LOAD / STORE executes
        dma_stalled_cpu, _ = self.dma.step(cpu_requesting_memory=False)

        # Handle active multi-cycle stall (e.g. Multiplier or Divider running)
        if self.multi_cycle_busy_cycles > 0:
            self.multi_cycle_busy_cycles -= 1
            rtn_this_cycle.append(f"ALU_MultiCycle_Busy (cycles remaining: {self.multi_cycle_busy_cycles})")
            if self.pipeline:
                self.pipeline.step(None)
            return self._build_snapshot(rtn_this_cycle, bus_trace)

        # Fetch current instruction
        current_inst = self.instruction_map.get(self.pc)
        if not current_inst:
            # Drain remaining pipeline stages if any
            if self.pipeline and any(s.decoded_mnemonic for s in (self.pipeline.state.IF, self.pipeline.state.ID, self.pipeline.state.EX, self.pipeline.state.MEM)):
                self.pipeline.step(None)
                return self._build_snapshot(["PIPELINE_DRAIN"], bus_trace)
            self.halted = True
            self.halt_reason = f"Execution reached end of program or invalid PC 0x{self.pc:04X}"
            return self._build_snapshot(["HALT: End of Instructions"], bus_trace)

        # Step pipeline and check hazard stalls
        if self.pipeline:
            pipe_state, is_stalled = self.pipeline.step(current_inst)
            if is_stalled:
                rtn_this_cycle.append(f"PIPELINE_STALL: {pipe_state.EX.stall_reason or 'Interlock'}")
                return self._build_snapshot(rtn_this_cycle, bus_trace)

        # Generate Fetch RTN
        fetch_rtn, fetch_cycles = self.datapath.generate_fetch_rtn(self.pc)
        rtn_this_cycle.extend(fetch_rtn)

        mnemonic = current_inst["mnemonic"]
        operands = current_inst.get("operands", [])
        self.instruction_count += 1

        next_pc = self.pc + 4

        # Execute Instruction Logic
        if mnemonic == "HLT":
            self.halted = True
            self.halt_reason = "HLT instruction executed"
            rtn_this_cycle.append("HLT, End")

        elif mnemonic == "NOP":
            rtn_this_cycle.append("NOP, End")

        elif mnemonic == "MOV":
            dest_reg = operands[0]["info"]["reg"]
            src_op = operands[1]
            if src_op["mode"].value == "IMMEDIATE":
                val = src_op["info"]["value"]
            elif src_op["mode"].value == "REGISTER":
                val = self.get_reg_val(src_op["info"]["reg"])
            else:
                val = 0
            self.set_reg_val(dest_reg, val)
            rtn_this_cycle.append(f"{src_op['raw']}_out, {dest_reg}_in, End")

        elif mnemonic in ("ADD", "SUB", "AND", "OR", "XOR", "SLL", "SRL"):
            dest_reg = operands[0]["info"]["reg"]
            src1_reg = operands[1]["info"]["reg"]
            src1_val = self.get_reg_val(src1_reg)

            src2_op = operands[2]
            if src2_op["mode"].value == "REGISTER":
                src2_reg = src2_op["info"]["reg"]
                src2_val = self.get_reg_val(src2_reg)
                imm = None
            else:
                src2_reg = None
                src2_val = src2_op["info"]["value"]
                imm = src2_val

            if mnemonic == "ADD":
                res = src1_val + src2_val
            elif mnemonic == "SUB":
                res = src1_val - src2_val
            elif mnemonic == "AND":
                res = src1_val & src2_val
            elif mnemonic == "OR":
                res = src1_val | src2_val
            elif mnemonic == "XOR":
                res = src1_val ^ src2_val
            elif mnemonic == "SLL":
                res = src1_val << (src2_val & 0x1F)
            elif mnemonic == "SRL":
                res = (src1_val & 0xFFFFFFFF) >> (src2_val & 0x1F)

            self.set_reg_val(dest_reg, res)

            # Update status flags
            res_32 = to_int32(res)
            self.status_flags["zero"] = (res_32 == 0)
            self.status_flags["negative"] = (res_32 < 0)

            # Datapath RTN
            exec_rtn, _, b_trace = self.datapath.generate_execute_rtn(
                mnemonic, dest_reg, src1_reg, src2_reg, imm
            )
            rtn_this_cycle.extend(exec_rtn)
            bus_trace = b_trace

        elif mnemonic == "MUL":
            dest_reg = operands[0]["info"]["reg"]
            src1_reg = operands[1]["info"]["reg"]
            src1_val = self.get_reg_val(src1_reg)
            if operands[2]["mode"].value == "REGISTER":
                src2_val = self.get_reg_val(operands[2]["info"]["reg"])
            else:
                src2_val = operands[2]["info"]["value"]

            res, mul_latency, mul_trace = AluEngine.execute_mul(
                self.config.multiplier, src1_val, src2_val
            )
            self.set_reg_val(dest_reg, res)
            self.multi_cycle_busy_cycles = max(0, mul_latency - 1)
            rtn_this_cycle.extend(mul_trace[:2])

        elif mnemonic == "DIV":
            dest_reg = operands[0]["info"]["reg"]
            src1_reg = operands[1]["info"]["reg"]
            src1_val = self.get_reg_val(src1_reg)
            if operands[2]["mode"].value == "REGISTER":
                src2_val = self.get_reg_val(operands[2]["info"]["reg"])
            else:
                src2_val = operands[2]["info"]["value"]

            q, r, div_latency, div_trace = AluEngine.execute_div(
                self.config.divider, src1_val, src2_val
            )
            self.set_reg_val(dest_reg, q)
            self.multi_cycle_busy_cycles = max(0, div_latency - 1)
            rtn_this_cycle.extend(div_trace[:2])

        elif mnemonic == "LOAD":
            dest_reg = operands[0]["info"]["reg"]
            addr_op = operands[1]
            target_addr = 0

            if addr_op["mode"].value == "DIRECT":
                target_addr = addr_op["info"].get("resolved_address", 0)
            elif addr_op["mode"].value == "REGISTER_INDIRECT":
                target_addr = self.get_reg_val(addr_op["info"]["reg"])
            elif addr_op["mode"].value == "DISPLACEMENT":
                base = self.get_reg_val(addr_op["info"]["reg"])
                target_addr = base + addr_op["info"]["offset"]
            elif addr_op["mode"].value == "AUTOINCREMENT":
                reg_name = addr_op["info"]["reg"]
                target_addr = self.get_reg_val(reg_name)
                # Autoincrement by 4 bytes
                self.set_reg_val(reg_name, target_addr + 4)

            # Check DMA contention
            cpu_stalled_by_dma, _ = self.dma.step(cpu_requesting_memory=True)
            if cpu_stalled_by_dma:
                rtn_this_cycle.append("DMA_BUS_CONTENTION_STALL: CPU waiting for DMA bus release")
                self.multi_cycle_busy_cycles += 1

            # Access Cache
            if self.cache:
                is_hit, penalty = self.cache.access(target_addr, is_write=False, cycle=self.cycle)
                if not is_hit:
                    # Cache miss: stall pipeline / CPU for DRAM penalty
                    self.multi_cycle_busy_cycles += (penalty - 1)
                    rtn_this_cycle.append(f"CACHE_MISS: Loading block from DRAM (+{penalty} cycles)")
                else:
                    rtn_this_cycle.append(f"CACHE_HIT: L1 Hit at 0x{target_addr:04X}")

            val = self.memory.get(target_addr, 0)
            self.set_reg_val(dest_reg, val)
            bus_trace.system_bus = {"type": "READ", "address": target_addr, "data": val, "owner": "CPU"}
            rtn_this_cycle.append(f"MEM[0x{target_addr:04X}] -> {dest_reg} ({val})")

        elif mnemonic == "STORE":
            src_reg = operands[0]["info"]["reg"]
            addr_op = operands[1]
            src_val = self.get_reg_val(src_reg)
            target_addr = 0

            if addr_op["mode"].value == "DIRECT":
                target_addr = addr_op["info"].get("resolved_address", 0)
            elif addr_op["mode"].value == "REGISTER_INDIRECT":
                target_addr = self.get_reg_val(addr_op["info"]["reg"])
            elif addr_op["mode"].value == "DISPLACEMENT":
                base = self.get_reg_val(addr_op["info"]["reg"])
                target_addr = base + addr_op["info"]["offset"]
            elif addr_op["mode"].value == "AUTOINCREMENT":
                reg_name = addr_op["info"]["reg"]
                target_addr = self.get_reg_val(reg_name)
                self.set_reg_val(reg_name, target_addr + 4)

            # Check DMA contention
            cpu_stalled_by_dma, _ = self.dma.step(cpu_requesting_memory=True)
            if cpu_stalled_by_dma:
                rtn_this_cycle.append("DMA_BUS_CONTENTION_STALL: CPU waiting for DMA bus release")
                self.multi_cycle_busy_cycles += 1

            if self.cache:
                is_hit, penalty = self.cache.access(target_addr, is_write=True, cycle=self.cycle)
                if not is_hit:
                    self.multi_cycle_busy_cycles += (penalty - 1)
                    rtn_this_cycle.append(f"CACHE_WRITE_MISS (+{penalty} cycles)")

            self.memory[target_addr] = src_val
            bus_trace.system_bus = {"type": "WRITE", "address": target_addr, "data": src_val, "owner": "CPU"}
            rtn_this_cycle.append(f"{src_reg} -> MEM[0x{target_addr:04X}] ({src_val})")

        elif mnemonic in ("BEQ", "BNE", "BLT", "BGE", "BLE", "BGT"):
            r1_val = self.get_reg_val(operands[0]["info"]["reg"])
            r2_val = self.get_reg_val(operands[1]["info"]["reg"])
            target_addr = operands[2]["info"].get("resolved_address", self.pc)

            branch_taken = self.evaluate_branch_condition(mnemonic, r1_val, r2_val)

            if self.pipeline:
                predict_taken, _ = self.pipeline.btb.predict(self.pc)
                self.pipeline.btb.update(self.pc, branch_taken, target_addr)

                if branch_taken != predict_taken:
                    # Misprediction: flush pipeline!
                    self.pipeline.flush()
                    self.multi_cycle_busy_cycles += 2
                    rtn_this_cycle.append("BRANCH_MISPREDICT: Pipeline Flush (2 bubble cycles)")

            if branch_taken:
                next_pc = target_addr
                rtn_this_cycle.append(f"BRANCH_TAKEN -> 0x{target_addr:04X}")
            else:
                rtn_this_cycle.append("BRANCH_NOT_TAKEN")

        elif mnemonic == "JMP":
            target_addr = operands[0]["info"].get("resolved_address", self.pc)
            next_pc = target_addr
            rtn_this_cycle.append(f"JMP -> 0x{target_addr:04X}")

        elif mnemonic == "CALL":
            target_addr = operands[0]["info"].get("resolved_address", self.pc)
            self.registers[14] = self.pc + 4 # Store return address in LR (R14)
            next_pc = target_addr
            rtn_this_cycle.append(f"CALL -> 0x{target_addr:04X}, LR={self.registers[14]}")

        elif mnemonic == "RET":
            next_pc = self.registers[14]
            rtn_this_cycle.append(f"RET -> 0x{next_pc:04X}")

        self.pc = next_pc

        # Dynamic thermal simulation
        # Higher activity in ALU or Cache increases temperature, dissipated slowly
        active_heat = 0.8 if mnemonic in ("MUL", "DIV") else 0.3
        if self.cache and self.cache.last_access and not self.cache.last_access["hit"]:
            active_heat += 0.5
        self.thermal.alu_temp_c = round(35.0 + (active_heat * 18.0), 1)
        self.thermal.cache_temp_c = round(34.0 + (0.4 * 12.0), 1)
        self.thermal.peak_temp_c = max(self.thermal.alu_temp_c, self.thermal.cache_temp_c)

        return self._build_snapshot(rtn_this_cycle, bus_trace)

    def _build_snapshot(self, rtn_ops: List[str], bus_activity: BusActivityTrace) -> SimulationTickSnapshot:
        # Basic Performance Equation: T = (N * S) / R
        N = max(1, self.instruction_count)
        S = round(self.cycle / N, 3)
        R = self.clock_rate_ghz
        T = round((N * S) / R, 3) # nanoseconds

        metrics = PerformanceEquationMetrics(
            N=N,
            S=S,
            R=R,
            T=T,
            cycles=self.cycle
        )

        pipeline_state = self.pipeline.state if self.pipeline else None
        cache_snapshot = self.cache.get_snapshot() if self.cache else None
        dma_state = self.dma.get_state()

        return SimulationTickSnapshot(
            cycle=self.cycle,
            pc=self.pc,
            registers=list(self.registers),
            status_flags=dict(self.status_flags),
            rtn_micro_ops=rtn_ops,
            bus_activity=bus_activity,
            pipeline=pipeline_state,
            cache=cache_snapshot,
            dma=dma_state,
            thermal=self.thermal,
            metrics=metrics,
            halted=self.halted,
            halt_reason=self.halt_reason
        )

    def run_to_completion(self, max_cycles: int = 10000) -> List[SimulationTickSnapshot]:
        snapshots = []
        while not self.halted and self.cycle < max_cycles:
            snap = self.step()
            snapshots.append(snap)
        return snapshots
