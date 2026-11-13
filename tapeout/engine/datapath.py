"""
Tapeout: Unit II Datapath & Control Unit Engine
Models:
- Single-Bus vs. Three-Bus internal micro-architectures
- Hardwired vs. Microprogrammed control unit sequencing
- Cycle-by-cycle Register Transfer Notation (RTN) generation
"""

from typing import List, Dict, Optional, Tuple, Any
from tapeout.engine.types import BusTopology, ControlUnitType, BusActivityTrace

class DatapathEngine:
    """
    Simulates internal CPU datapath transfers, bus routing, and RTN sequence generation.
    """

    def __init__(self, topology: BusTopology, control_type: ControlUnitType):
        self.topology = topology
        self.control_type = control_type

    def generate_fetch_rtn(self, pc: int) -> Tuple[List[str], int]:
        """
        Generates cycle-by-cycle RTN for Instruction Fetch.
        Returns: (rtn_steps, cycles)
        """
        if self.topology == BusTopology.SINGLE_BUS:
            # Single-Bus fetch must serialize PC increment through ALU / temporary register Z
            steps = [
                "PC_out, MAR_in, Read, Select4, Add, Z_in",
                "Z_out, PC_in, WMFC",
                "MDR_out, IR_in"
            ]
            cycles = 3
        else:
            # Three-Bus has separate PC incrementer / multiple internal buses
            steps = [
                "PC_outA, DedicatedAdd4, PC_inC, MAR_inB, Read, WMFC",
                "MDR_out, IR_in"
            ]
            cycles = 2

        if self.control_type == ControlUnitType.MICROPROGRAMMED:
            # Microprogrammed control has an additional 1 cycle μPC lookup penalty per phase
            steps = [f"μPC_fetch -> {s}" for s in steps]
            cycles += 1

        return steps, cycles

    def generate_execute_rtn(
        self,
        opcode: str,
        dest_reg: str,
        src1_reg: str,
        src2_reg: Optional[str] = None,
        immediate: Optional[int] = None,
        address: Optional[int] = None,
        is_memory_op: bool = False
    ) -> Tuple[List[str], int, BusActivityTrace]:
        """
        Generates cycle-by-cycle RTN for instruction execution.
        Returns: (rtn_steps, cycles, bus_activity)
        """
        steps: List[str] = []
        cycles: int = 0
        trace = BusActivityTrace()

        if self.topology == BusTopology.SINGLE_BUS:
            if opcode in ("ADD", "SUB", "AND", "OR", "XOR"):
                # Single-Bus requires 3 distinct steps for ALU operations:
                # 1. First operand to temporary register Y
                # 2. Second operand to ALU, perform operation, store to temporary register Z
                # 3. Transfer temporary register Z to destination register
                steps.append(f"{src1_reg}_out, Y_in")
                if src2_reg:
                    steps.append(f"{src2_reg}_out, {opcode}, Z_in")
                else:
                    steps.append(f"#{immediate}_out, {opcode}, Z_in")
                steps.append(f"Z_out, {dest_reg}_in, End")
                cycles = 3

                trace.internal_bus_a = {"source": src1_reg, "destination": "Y", "value": 0}

            elif opcode == "LOAD":
                if address is not None:
                    steps.append(f"Address_{address}_out, MAR_in, Read, WMFC")
                else:
                    steps.append(f"{src1_reg}_out, MAR_in, Read, WMFC")
                steps.append(f"MDR_out, {dest_reg}_in, End")
                cycles = 2
                trace.system_bus = {"type": "READ", "address": address or 0, "data": 0, "owner": "CPU"}

            elif opcode == "STORE":
                if address is not None:
                    steps.append(f"Address_{address}_out, MAR_in")
                else:
                    steps.append(f"{src1_reg}_out, MAR_in")
                steps.append(f"{dest_reg}_out, MDR_in, Write, WMFC, End")
                cycles = 2
                trace.system_bus = {"type": "WRITE", "address": address or 0, "data": 0, "owner": "CPU"}

            elif opcode in ("BEQ", "BNE", "BLT", "BGE"):
                steps.append(f"{src1_reg}_out, Y_in")
                steps.append(f"{dest_reg}_out, Sub, Z_in")
                steps.append(f"Branch_Eval, Target_out, PC_in, End")
                cycles = 3

            elif opcode in ("JMP", "CALL"):
                steps.append(f"Target_out, PC_in, End")
                cycles = 1

            elif opcode == "RET":
                steps.append(f"LR_out, PC_in, End")
                cycles = 1

            elif opcode in ("MUL", "DIV"):
                steps.append(f"{src1_reg}_out, Y_in")
                steps.append(f"{src2_reg}_out, ALU_MultiCycle_Start")
                steps.append(f"ALU_MultiCycle_Wait, Z_in")
                steps.append(f"Z_out, {dest_reg}_in, End")
                cycles = 4
            else:
                steps.append(f"NOP, End")
                cycles = 1

        else: # THREE_BUS topology
            if opcode in ("ADD", "SUB", "AND", "OR", "XOR"):
                # Three-Bus topology completes ALU operations in a SINGLE cycle!
                # Bus A supplies src1, Bus B supplies src2, Bus C writes directly to dest.
                src2_str = src2_reg if src2_reg else f"#{immediate}"
                steps.append(f"BusA={src1_reg}, BusB={src2_str}, ALU_{opcode}, BusC={dest_reg}, End")
                cycles = 1

                trace.internal_bus_a = {"source": src1_reg, "destination": "ALU_IN_A", "value": 0}
                trace.internal_bus_b = {"source": src2_str, "destination": "ALU_IN_B", "value": 0}
                trace.internal_bus_c = {"source": "ALU_OUT", "destination": dest_reg, "value": 0}

            elif opcode == "LOAD":
                addr_str = f"Address_{address}" if address is not None else src1_reg
                steps.append(f"BusB={addr_str}, MAR_in, Read, WMFC")
                steps.append(f"MDR_out, BusC={dest_reg}, End")
                cycles = 2
                trace.system_bus = {"type": "READ", "address": address or 0, "data": 0, "owner": "CPU"}

            elif opcode == "STORE":
                addr_str = f"Address_{address}" if address is not None else src1_reg
                steps.append(f"BusA={dest_reg}, BusB={addr_str}, MAR_in, MDR_in, Write, WMFC, End")
                cycles = 1
                trace.system_bus = {"type": "WRITE", "address": address or 0, "data": 0, "owner": "CPU"}

            elif opcode in ("BEQ", "BNE", "BLT", "BGE"):
                steps.append(f"BusA={src1_reg}, BusB={dest_reg}, Sub, Status_in")
                steps.append(f"Branch_Eval, BusC=PC, End")
                cycles = 2

            elif opcode in ("JMP", "CALL"):
                steps.append(f"Target_out, BusC=PC, End")
                cycles = 1

            elif opcode == "RET":
                steps.append(f"BusA=LR, BusC=PC, End")
                cycles = 1

            elif opcode in ("MUL", "DIV"):
                src2_str = src2_reg if src2_reg else f"#{immediate}"
                steps.append(f"BusA={src1_reg}, BusB={src2_str}, ALU_{opcode}_Start")
                steps.append(f"ALU_MultiCycle_Wait, BusC={dest_reg}, End")
                cycles = 2
            else:
                steps.append("NOP, End")
                cycles = 1

        if self.control_type == ControlUnitType.MICROPROGRAMMED:
            steps = [f"μPC_exec -> {s}" for s in steps]
            # Control store ROM adds 1 microinstruction cycle
            cycles += 1

        return steps, cycles, trace

