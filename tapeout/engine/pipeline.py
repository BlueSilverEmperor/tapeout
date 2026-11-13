"""
Tapeout: Unit V 5-Stage RISC Pipeline, Hazard Detection & Branch Prediction
Course Code: 25CSE211
Implements:
- IF, ID, EX, MEM, WB pipeline registers and cycle-accurate stepping
- Data Forwarding Unit (EX->EX, MEM->EX)
- Hazard Detection Unit (Load-Use interlocks and stalls)
- Branch Prediction (Static, 2-bit Saturating BTB, Branch Delay Slot)
"""

from typing import List, Dict, Optional, Tuple, Any
from tapeout.engine.types import (
    BranchPredictionMode,
    PipelineState,
    PipelineStageState,
)

class BranchTargetBuffer:
    """2-bit saturating counter Branch Target Buffer."""
    def __init__(self):
        self.table: Dict[int, int] = {}
        self.target_table: Dict[int, int] = {}

    def predict(self, pc: int) -> Tuple[bool, Optional[int]]:
        state = self.table.get(pc, 1) # Default weakly not taken
        predict_taken = state >= 2
        target = self.target_table.get(pc, None)
        return predict_taken, target

    def update(self, pc: int, actually_taken: bool, target_address: int):
        state = self.table.get(pc, 1)
        if actually_taken:
            self.table[pc] = min(3, state + 1)
            self.target_table[pc] = target_address
        else:
            self.table[pc] = max(0, state - 1)

class PipelineEngine:
    """
    Simulates the 5-Stage RISC Pipeline with hazards, forwarding, and branch resolution.
    """

    def __init__(
        self,
        data_forwarding_enabled: bool = True,
        hazard_detection_enabled: bool = True,
        branch_prediction: BranchPredictionMode = BranchPredictionMode.STATIC_NOT_TAKEN
    ):
        self.forwarding_enabled = data_forwarding_enabled
        self.hazard_detection_enabled = hazard_detection_enabled
        self.branch_prediction = branch_prediction
        self.btb = BranchTargetBuffer()

        self.state = PipelineState()
        self.stall_cycles = 0
        self.flush_cycles = 0
        self.branch_mispredictions = 0
        self.instructions_retired = 0

    def step(
        self,
        fetch_inst: Optional[Dict[str, Any]]
    ) -> Tuple[PipelineState, bool]:
        """
        Steps pipeline forward by 1 cycle.
        Returns: (pipeline_state, is_stalled)
        """
        # Extract metadata from current pipeline stages
        id_inst = self.state.ID
        ex_inst = self.state.EX
        mem_inst = self.state.MEM

        hazard_detected = False
        stall_reason = None

        # Check Hazard Detection Unit in ID stage
        if self.hazard_detection_enabled and id_inst.decoded_mnemonic:
            id_src1 = getattr(id_inst, "src1_reg", None)
            id_src2 = getattr(id_inst, "src2_reg", None)

            ex_dest = getattr(ex_inst, "dest_reg", None)
            mem_dest = getattr(mem_inst, "dest_reg", None)

            is_ex_load = (ex_inst.decoded_mnemonic == "LOAD")

            if self.forwarding_enabled:
                # With forwarding, only Load-Use causes a 1-cycle stall
                if is_ex_load and ex_dest and (ex_dest == id_src1 or ex_dest == id_src2):
                    hazard_detected = True
                    stall_reason = f"Load-Use RAW Hazard on {ex_dest} (1-cycle stall)"
            else:
                # Without forwarding, ANY pending write from EX or MEM causes stall
                if ex_dest and (ex_dest == id_src1 or ex_dest == id_src2):
                    hazard_detected = True
                    stall_reason = f"RAW Hazard on {ex_dest} (Forwarding Disabled)"
                elif mem_dest and (mem_dest == id_src1 or mem_dest == id_src2):
                    hazard_detected = True
                    stall_reason = f"RAW Hazard on {mem_dest} (Forwarding Disabled)"

        if hazard_detected:
            self.stall_cycles += 1

            # WB advances
            new_wb = PipelineStageState(
                pc=self.state.MEM.pc,
                instruction_raw=self.state.MEM.instruction_raw,
                decoded_mnemonic=self.state.MEM.decoded_mnemonic
            )
            setattr(new_wb, "dest_reg", getattr(self.state.MEM, "dest_reg", None))

            # MEM advances
            new_mem = PipelineStageState(
                pc=self.state.EX.pc,
                instruction_raw=self.state.EX.instruction_raw,
                decoded_mnemonic=self.state.EX.decoded_mnemonic
            )
            setattr(new_mem, "dest_reg", getattr(self.state.EX, "dest_reg", None))

            # EX gets a Bubble (NOP)
            new_ex = PipelineStageState(
                pc=0,
                instruction_raw="NOP [BUBBLE]",
                decoded_mnemonic="NOP",
                is_bubbled=True,
                stall_reason=stall_reason
            )

            # ID stalls (holds current instruction)
            new_id = PipelineStageState(
                pc=self.state.ID.pc,
                instruction_raw=self.state.ID.instruction_raw,
                decoded_mnemonic=self.state.ID.decoded_mnemonic,
                is_stalled=True,
                stall_reason=stall_reason
            )
            setattr(new_id, "dest_reg", getattr(self.state.ID, "dest_reg", None))
            setattr(new_id, "src1_reg", getattr(self.state.ID, "src1_reg", None))
            setattr(new_id, "src2_reg", getattr(self.state.ID, "src2_reg", None))

            # IF stalls (holds current instruction)
            new_if = PipelineStageState(
                pc=self.state.IF.pc,
                instruction_raw=self.state.IF.instruction_raw,
                decoded_mnemonic=self.state.IF.decoded_mnemonic,
                is_stalled=True,
                stall_reason=stall_reason
            )
            setattr(new_if, "dest_reg", getattr(self.state.IF, "dest_reg", None))
            setattr(new_if, "src1_reg", getattr(self.state.IF, "src1_reg", None))
            setattr(new_if, "src2_reg", getattr(self.state.IF, "src2_reg", None))

            self.state = PipelineState(IF=new_if, ID=new_id, EX=new_ex, MEM=new_mem, WB=new_wb)
            return self.state, True

        # No stall: advance all stages forward
        if self.state.MEM.decoded_mnemonic:
            self.instructions_retired += 1

        new_wb = PipelineStageState(
            pc=self.state.MEM.pc,
            instruction_raw=self.state.MEM.instruction_raw,
            decoded_mnemonic=self.state.MEM.decoded_mnemonic
        )
        setattr(new_wb, "dest_reg", getattr(self.state.MEM, "dest_reg", None))

        new_mem = PipelineStageState(
            pc=self.state.EX.pc,
            instruction_raw=self.state.EX.instruction_raw,
            decoded_mnemonic=self.state.EX.decoded_mnemonic
        )
        setattr(new_mem, "dest_reg", getattr(self.state.EX, "dest_reg", None))

        # Forwarding check for EX stage
        fwd_info = None
        if self.forwarding_enabled and self.state.ID.decoded_mnemonic:
            src1 = getattr(self.state.ID, "src1_reg", None)
            dest_mem = getattr(self.state.EX, "dest_reg", None)
            dest_wb = getattr(self.state.MEM, "dest_reg", None)
            if dest_mem and src1 and dest_mem == src1:
                fwd_info = {"source": "EX_MEM", "targetRegister": src1, "stage": "EX"}
            elif dest_wb and src1 and dest_wb == src1:
                fwd_info = {"source": "MEM_WB", "targetRegister": src1, "stage": "EX"}

        new_ex = PipelineStageState(
            pc=self.state.ID.pc,
            instruction_raw=self.state.ID.instruction_raw,
            decoded_mnemonic=self.state.ID.decoded_mnemonic,
            forwarding_active=fwd_info
        )
        setattr(new_ex, "dest_reg", getattr(self.state.ID, "dest_reg", None))
        setattr(new_ex, "src1_reg", getattr(self.state.ID, "src1_reg", None))
        setattr(new_ex, "src2_reg", getattr(self.state.ID, "src2_reg", None))

        new_id = PipelineStageState(
            pc=self.state.IF.pc,
            instruction_raw=self.state.IF.instruction_raw,
            decoded_mnemonic=self.state.IF.decoded_mnemonic
        )
        setattr(new_id, "dest_reg", getattr(self.state.IF, "dest_reg", None))
        setattr(new_id, "src1_reg", getattr(self.state.IF, "src1_reg", None))
        setattr(new_id, "src2_reg", getattr(self.state.IF, "src2_reg", None))

        # IF gets new instruction from fetch
        if fetch_inst:
            new_if = PipelineStageState(
                pc=fetch_inst.get("address", 0),
                instruction_raw=fetch_inst.get("raw_text", ""),
                decoded_mnemonic=fetch_inst.get("mnemonic", "")
            )
            ops = fetch_inst.get("operands", [])
            dest = ops[0]["info"].get("reg") if len(ops) > 0 and "info" in ops[0] and ops[0]["mode"].value == "REGISTER" else None
            src1 = None
            src2 = None
            if len(ops) > 1 and "info" in ops[1] and ops[1]["mode"].value == "REGISTER":
                src1 = ops[1]["info"].get("reg")
            elif len(ops) > 1 and ops[1]["mode"].value in ("REGISTER_INDIRECT", "DISPLACEMENT", "AUTOINCREMENT"):
                src1 = ops[1]["info"].get("reg")

            if len(ops) > 2 and "info" in ops[2] and ops[2]["mode"].value == "REGISTER":
                src2 = ops[2]["info"].get("reg")

            setattr(new_if, "dest_reg", dest)
            setattr(new_if, "src1_reg", src1)
            setattr(new_if, "src2_reg", src2)
        else:
            new_if = PipelineStageState()

        self.state = PipelineState(IF=new_if, ID=new_id, EX=new_ex, MEM=new_mem, WB=new_wb)
        return self.state, False

    def flush(self):
        """Flushes IF and ID stages on branch misprediction."""
        self.flush_cycles += 2
        self.branch_mispredictions += 1
        self.state.IF = PipelineStageState(instruction_raw="FLUSHED [BUBBLE]", is_bubbled=True)
        self.state.ID = PipelineStageState(instruction_raw="FLUSHED [BUBBLE]", is_bubbled=True)
