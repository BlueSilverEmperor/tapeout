"""
Tapeout: Unit I Instruction Set Architecture (ISA) Definitions
Course Code: 25CSE211
"""

from typing import Dict, Set

OPCODES: Dict[str, int] = {
    "NOP": 0x00,
    "ADD": 0x01,
    "SUB": 0x02,
    "AND": 0x03,
    "OR":  0x04,
    "XOR": 0x05,
    "SLL": 0x06,
    "SRL": 0x07,
    "MUL": 0x08,
    "DIV": 0x09,
    "LOAD": 0x10,
    "STORE": 0x11,
    "MOV": 0x12,
    "BEQ": 0x20,
    "BNE": 0x21,
    "BLT": 0x22,
    "BGE": 0x23,
    "BLE": 0x24,
    "BGT": 0x25,
    "JMP": 0x26,
    "CALL": 0x27,
    "RET": 0x28,
    "IN":  0x30,
    "OUT": 0x31,
    "HLT": 0x3F,
}

REGISTER_NAMES: Set[str] = {
    f"R{i}" for i in range(16)
} | {"SP", "LR", "PC", "ZERO"}

REG_MAP: Dict[str, int] = {f"R{i}": i for i in range(16)}
REG_MAP["SP"] = 13
REG_MAP["LR"] = 14
REG_MAP["PC"] = 15
REG_MAP["ZERO"] = 0
