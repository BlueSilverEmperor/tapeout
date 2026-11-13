"""
Tapeout: 2-Pass Deterministic RISC Assembler & ISA Linter
Course Code: 25CSE211
"""

import re
from typing import List, Dict, Tuple, Any, Optional
from tapeout.engine.types import MemoryImage, DmaDescriptor
from tapeout.isa.instructions import OPCODES, REG_MAP
from tapeout.isa.addressing import AddressingModeParser, IsaValidationError, AddressingMode

class Assembler:
    """
    Assembles simplified RISC assembly code into a deterministic MemoryImage.
    Enforces hardware configuration rules and addressing mode validation.
    """

    def __init__(self, enabled_addressing_modes: Dict[str, bool]):
        self.enabled_modes = enabled_addressing_modes

    def assemble(self, source_code: str) -> Tuple[MemoryImage, List[str]]:
        """
        Assembles source code.
        Returns: (MemoryImage, lint_warnings)
        Raises: IsaValidationError if syntax or addressing mode rules are broken.
        """
        lines = source_code.splitlines()
        labels: Dict[str, int] = {}
        parsed_instructions: List[Dict[str, Any]] = []
        data_segments: List[Dict[str, Any]] = []
        dma_descriptors: List[DmaDescriptor] = []
        lint_warnings: List[str] = []

        current_section = "text"
        current_pc = 0x0000
        current_data_addr = 0x1000

        # PASS 1: Identify sections, collect labels, parse operands and validate modes
        for line_idx, raw_line in enumerate(lines, start=1):
            line = raw_line.split("//")[0].split(";")[0].strip()
            if not line:
                continue

            # Directives
            if line.startswith("."):
                dir_lower = line.lower()
                if dir_lower.startswith(".data"):
                    current_section = "data"
                elif dir_lower.startswith(".text"):
                    current_section = "text"
                elif dir_lower.startswith(".word"):
                    parts = line.split()[1:]
                    words = [int(p.strip(","), 0) for p in parts]
                    data_segments.append({"address": current_data_addr, "values": words})
                    current_data_addr += len(words) * 4
                elif dir_lower.startswith(".dma"):
                    # .dma ch, src, dst, len
                    parts = [p.strip() for p in line[4:].split(",")]
                    if len(parts) >= 4:
                        dma_descriptors.append(DmaDescriptor(
                            channel_id=int(parts[0], 0),
                            source_address=int(parts[1], 0),
                            destination_address=int(parts[2], 0),
                            length_words=int(parts[3], 0),
                            active=True,
                            words_transferred=0,
                            completed=False
                        ))
                continue

            # Labels (e.g. LOOP: or START:)
            if ":" in line:
                parts = line.split(":", 1)
                lbl = parts[0].strip()
                target_addr = current_pc if current_section == "text" else current_data_addr
                labels[lbl] = target_addr
                line = parts[1].strip()
                if not line:
                    continue

            if current_section == "text":
                # Tokenize mnemonic and operands safely without splitting inside brackets or parentheses
                first_space = re.search(r"\s+", line)
                if not first_space:
                    mnemonic = line.upper()
                    operands = []
                else:
                    mnemonic = line[:first_space.start()].upper()
                    operands_str = line[first_space.end():].strip()
                    # Split operands by comma, but not commas inside brackets (if any)
                    # Simple regex matching commas outside brackets
                    raw_operands = re.split(r",(?![^\[]*\])", operands_str)
                    operands = [op.strip() for op in raw_operands if op.strip()]

                if mnemonic not in OPCODES:
                    raise IsaValidationError(f"Line {line_idx}: Unknown opcode '{mnemonic}'")

                parsed_ops = []

                for op_str in operands:
                    mode, info = AddressingModeParser.parse_operand(op_str)
                    AddressingModeParser.validate_operand(mode, self.enabled_modes, line_idx)
                    parsed_ops.append({"mode": mode, "raw": op_str, "info": info})

                parsed_instructions.append({
                    "line_idx": line_idx,
                    "address": current_pc,
                    "raw_text": raw_line.strip(),
                    "mnemonic": mnemonic,
                    "operands": parsed_ops
                })
                current_pc += 4

        # Linting: check for RAW hazard dependencies (Load followed immediately by use)
        for i in range(len(parsed_instructions) - 1):
            inst1 = parsed_instructions[i]
            inst2 = parsed_instructions[i + 1]
            if inst1["mnemonic"] == "LOAD" and len(inst1["operands"]) > 0:
                dest_op = inst1["operands"][0]
                if dest_op["mode"] == AddressingMode.REGISTER:
                    loaded_reg = dest_op["info"]["reg"]
                    # Check if next instruction uses loaded_reg as source
                    for op in inst2["operands"][1:]:
                        if op["mode"] == AddressingMode.REGISTER and op["info"]["reg"] == loaded_reg:
                            lint_warnings.append(
                                f"Line {inst2['line_idx']}: Load-Use RAW Hazard on {loaded_reg}. "
                                f"Without Data Forwarding, this will inject a 1-cycle stall bubble."
                            )

        # PASS 2: Encode machine words & resolve label references
        machine_instructions = []
        for inst in parsed_instructions:
            opcode_num = OPCODES[inst["mnemonic"]]
            encoded_word = (opcode_num & 0x3F) << 26

            # Resolve labels or numeric constants in operands
            for op in inst["operands"]:
                if op["mode"] in (AddressingMode.DIRECT, AddressingMode.INDIRECT) and "target" in op["info"]:
                    target = op["info"]["target"]
                    if target in labels:
                        op["info"]["resolved_address"] = labels[target]
                    else:
                        try:
                            op["info"]["resolved_address"] = int(target, 0)
                        except ValueError:
                            pass

            machine_instructions.append({
                "address": inst["address"],
                "raw_text": inst["raw_text"],
                "mnemonic": inst["mnemonic"],
                "operands": inst["operands"],
                "machine_code": encoded_word
            })

        mem_image = MemoryImage(
            instructions=machine_instructions,
            data_segments=data_segments,
            dma_descriptors=dma_descriptors
        )
        return mem_image, lint_warnings
