"""
Tapeout: Fault Injection Scenarios & Architectural Stress Tests
Course Code: 25CSE211
"""

from typing import Dict, Any

FAULT_SCENARIOS: Dict[str, Dict[str, Any]] = {
    "cache_thrashing": {
        "id": "cache_thrashing",
        "name": "Cache Thrashing Storm (Conflict Misses)",
        "unit": "Unit III (Memory Hierarchy)",
        "description": "Executes memory accesses with power-of-2 stride aliasing to the exact same cache set.",
        "code": """// Cache Thrashing Scenario: 4 aliased addresses contending for 1 direct-mapped set
.text
START:
    MOV R1, #0
    MOV R2, #4         // Loop count
THRASH_LOOP:
    LOAD R3, [0x0000]  // Set 0
    LOAD R4, [0x0100]  // Set 0 (Evicts 0x0000)
    LOAD R5, [0x0200]  // Set 0 (Evicts 0x0100)
    LOAD R6, [0x0300]  // Set 0 (Evicts 0x0200)
    ADD R1, R1, #1
    BLT R1, R2, THRASH_LOOP
    HLT
"""
    },

    "load_use_hazard": {
        "id": "load_use_hazard",
        "name": "Load-Use Pipeline Interlock Hazard",
        "unit": "Unit V (Pipeline Stalls)",
        "description": "Loads data from memory and immediately uses it in arithmetic instruction, triggering interlock stalls.",
        "code": """// Load-Use RAW Hazard Stress
.text
START:
    LOAD R1, [0x1000]
    ADD R2, R1, #5     // Dependent on R1!
    LOAD R3, [0x1004]
    SUB R4, R3, #2     // Dependent on R3!
    LOAD R5, [0x1008]
    MUL R6, R5, #3     // Dependent on R5!
    HLT
"""
    },

    "dma_contention": {
        "id": "dma_contention",
        "name": "DMA Bus Collisions & CPU Memory Stalls",
        "unit": "Unit IV (I/O Arbitration)",
        "description": "Initiates high-priority DMA burst transfer while CPU simultaneously executes memory accesses.",
        "code": """// Concurrent DMA Burst Transfer Contention
.dma 0, 0x2000, 0x3000, 16
.text
START:
    MOV R1, #0x1000
    LOAD R2, [R1]      // CPU memory request collides with active DMA
    LOAD R3, [R1 + 4]
    LOAD R4, [R1 + 8]
    LOAD R5, [R1 + 12]
    STORE R2, [0x1020]
    HLT
"""
    }
}

