"""
Tapeout: Unit I Addressing Modes Parser & Hardware Validator
Supports:
- IMMEDIATE: #123, #-5, #0x20
- REGISTER: R0 to R15
- DIRECT: [100] or [label]
- INDIRECT: [[100]] or [[label]]
- REGISTER_INDIRECT: [R1]
- DISPLACEMENT: [R1 + 4] or 4[R1]
- AUTOINCREMENT: (R1)+
"""

import re
from typing import Tuple, Dict, Any, Optional
from tapeout.engine.types import AddressingMode

class IsaValidationError(Exception):
    """Raised when an instruction or addressing mode violates hardware configuration."""
    pass

class AddressingModeParser:
    @staticmethod
    def parse_operand(operand_str: str) -> Tuple[AddressingMode, Dict[str, Any]]:
        s = operand_str.strip()

        # Immediate: #value
        if s.startswith("#"):
            val_str = s[1:].strip()
            val = int(val_str, 0)
            return AddressingMode.IMMEDIATE, {"value": val}

        # Autoincrement: (R1)+
        if re.match(r"^\((R\d+|SP|LR)\)\+$", s, re.IGNORECASE):
            reg = s[1:-2].upper()
            return AddressingMode.AUTOINCREMENT, {"reg": reg, "increment": 4}

        # Indirect: [[address]] or [[label]]
        if s.startswith("[[") and s.endswith("]]"):
            inner = s[2:-2].strip()
            return AddressingMode.INDIRECT, {"target": inner}

        # Displacement: [R1 + 4] or [R1 - 4]
        disp_match = re.match(r"^\[\s*(R\d+|SP|LR)\s*([\+\-])\s*(\d+|0x[0-9a-fA-F]+)\s*\]$", s, re.IGNORECASE)
        if disp_match:
            reg = disp_match.group(1).upper()
            sign = 1 if disp_match.group(2) == "+" else -1
            offset = int(disp_match.group(3), 0) * sign
            return AddressingMode.DISPLACEMENT, {"reg": reg, "offset": offset}

        # Displacement alternate: 4[R1]
        disp_alt_match = re.match(r"^([\+\-]?\d+|0x[0-9a-fA-F]+)\[\s*(R\d+|SP|LR)\s*\]$", s, re.IGNORECASE)
        if disp_alt_match:
            offset = int(disp_alt_match.group(1), 0)
            reg = disp_alt_match.group(2).upper()
            return AddressingMode.DISPLACEMENT, {"reg": reg, "offset": offset}

        # Register Indirect: [R1]
        reg_ind_match = re.match(r"^\[\s*(R\d+|SP|LR)\s*\]$", s, re.IGNORECASE)
        if reg_ind_match:
            reg = reg_ind_match.group(1).upper()
            return AddressingMode.REGISTER_INDIRECT, {"reg": reg}

        # Direct: [100] or [label]
        if s.startswith("[") and s.endswith("]"):
            inner = s[1:-1].strip()
            return AddressingMode.DIRECT, {"target": inner}

        # Register: R0 to R15, SP, LR, PC
        if re.match(r"^(R\d+|SP|LR|PC|ZERO)$", s, re.IGNORECASE):
            return AddressingMode.REGISTER, {"reg": s.upper()}

        # Label or immediate symbol without brackets in branch / jump: treated as direct/immediate
        return AddressingMode.DIRECT, {"target": s}

    @staticmethod
    def validate_operand(mode: AddressingMode, enabled_modes: Dict[str, bool], line_num: int = 1):
        mode_key = mode.value
        if not enabled_modes.get(mode_key, False):
            raise IsaValidationError(
                f"Line {line_num}: Addressing mode '{mode_key}' is DISABLED in active HardwareConfig. "
                f"Upgrade silicon AGU in Phase 1 Floorplanning to enable this mode."
            )

