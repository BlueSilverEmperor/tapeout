"""
Tapeout: Computer Architecture & Organization (Course Code: 25CSE211)
Hardware-Software Co-Design Sandbox - Engine Types & Invariants
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any

class BusTopology(str, Enum):
    SINGLE_BUS = "SINGLE_BUS"
    THREE_BUS = "THREE_BUS"

class ControlUnitType(str, Enum):
    HARDWIRED = "HARDWIRED"
    MICROPROGRAMMED = "MICROPROGRAMMED"

class AddressingMode(str, Enum):
    IMMEDIATE = "IMMEDIATE"
    DIRECT = "DIRECT"
    INDIRECT = "INDIRECT"
    REGISTER = "REGISTER"
    REGISTER_INDIRECT = "REGISTER_INDIRECT"
    DISPLACEMENT = "DISPLACEMENT"
    AUTOINCREMENT = "AUTOINCREMENT"

class MultiplierAlgorithm(str, Enum):
    SHIFT_ADD = "SHIFT_ADD"
    BOOTH = "BOOTH"
    RADIX4_BIT_PAIR = "RADIX4_BIT_PAIR"

class DividerAlgorithm(str, Enum):
    RESTORING = "RESTORING"
    NON_RESTORING = "NON_RESTORING"

class CacheMapping(str, Enum):
    DIRECT_MAPPED = "DIRECT_MAPPED"
    SET_ASSOCIATIVE_2 = "SET_ASSOCIATIVE_2"
    SET_ASSOCIATIVE_4 = "SET_ASSOCIATIVE_4"
    SET_ASSOCIATIVE_8 = "SET_ASSOCIATIVE_8"
    FULLY_ASSOCIATIVE = "FULLY_ASSOCIATIVE"

class CacheReplacement(str, Enum):
    LRU = "LRU"
    FIFO = "FIFO"
    RANDOM = "RANDOM"

class CacheWritePolicy(str, Enum):
    WRITE_THROUGH = "WRITE_THROUGH"
    WRITE_BACK = "WRITE_BACK"

class BranchPredictionMode(str, Enum):
    STATIC_NOT_TAKEN = "STATIC_NOT_TAKEN"
    STATIC_TAKEN = "STATIC_TAKEN"
    BTB_2BIT_SATURATING = "BTB_2BIT_SATURATING"
    BRANCH_DELAY_SLOT = "BRANCH_DELAY_SLOT"

class DmaMode(str, Enum):
    BURST = "BURST"
    CYCLE_STEALING = "CYCLE_STEALING"

class IoMode(str, Enum):
    PROGRAMMED_POLLING = "PROGRAMMED_POLLING"
    INTERRUPT_DRIVEN = "INTERRUPT_DRIVEN"
    DMA = "DMA"

@dataclass
class HardwareConfig:
    max_die_area_mm2: float = 120.0
    max_tdp_w: float = 40.0

    # Unit I & II
    bus_topology: BusTopology = BusTopology.SINGLE_BUS
    control_unit: ControlUnitType = ControlUnitType.HARDWIRED
    enabled_addressing_modes: Dict[str, bool] = field(default_factory=lambda: {
        AddressingMode.IMMEDIATE.value: True,
        AddressingMode.REGISTER.value: True,
        AddressingMode.DIRECT.value: True,
        AddressingMode.INDIRECT.value: False,
        AddressingMode.REGISTER_INDIRECT.value: True,
        AddressingMode.DISPLACEMENT.value: False,
        AddressingMode.AUTOINCREMENT.value: False,
    })

    # Unit IV (ALU)
    multiplier: MultiplierAlgorithm = MultiplierAlgorithm.SHIFT_ADD
    divider: DividerAlgorithm = DividerAlgorithm.RESTORING

    # Unit III (Memory & Cache)
    cache_enabled: bool = True
    cache_capacity_bytes: int = 1024  # 1 KB
    cache_block_size_bytes: int = 16  # 16 B
    cache_mapping: CacheMapping = CacheMapping.DIRECT_MAPPED
    cache_replacement: CacheReplacement = CacheReplacement.LRU
    cache_write_policy: CacheWritePolicy = CacheWritePolicy.WRITE_BACK
    dram_latency_cycles: int = 20

    # Unit V (Pipeline)
    pipeline_enabled: bool = True
    data_forwarding_enabled: bool = True
    hazard_detection_unit_enabled: bool = True
    branch_prediction: BranchPredictionMode = BranchPredictionMode.STATIC_NOT_TAKEN

    # Unit IV (I/O & DMA)
    io_mode: IoMode = IoMode.PROGRAMMED_POLLING
    dma_mode: DmaMode = DmaMode.BURST
    dma_channels: int = 1

    prng_seed: int = 42

@dataclass
class PhysicalMetrics:
    total_area_mm2: float
    total_tdp_w: float
    critical_path_delay_ns: float
    clock_rate_ghz: float
    is_within_budget: bool
    area_breakdown: Dict[str, float]
    tdp_breakdown: Dict[str, float]
    delay_breakdown: Dict[str, float]

@dataclass
class PerformanceEquationMetrics:
    N: int           # Dynamic instruction count
    S: float         # Average cycles per instruction (CPI) = cycles / N
    R: float         # Clock rate in GHz = 1 / CriticalPathDelay
    T: float         # Execution time in nanoseconds = (N * S) / R
    cycles: int      # Total simulation cycles

@dataclass
class PipelineStageState:
    pc: int = 0
    instruction_raw: str = ""
    decoded_mnemonic: Optional[str] = None
    is_stalled: bool = False
    is_bubbled: bool = False
    stall_reason: Optional[str] = None
    forwarding_active: Optional[Dict[str, str]] = None

@dataclass
class PipelineState:
    IF: PipelineStageState = field(default_factory=PipelineStageState)
    ID: PipelineStageState = field(default_factory=PipelineStageState)
    EX: PipelineStageState = field(default_factory=PipelineStageState)
    MEM: PipelineStageState = field(default_factory=PipelineStageState)
    WB: PipelineStageState = field(default_factory=PipelineStageState)

@dataclass
class CacheLine:
    valid: bool = False
    dirty: bool = False
    tag: int = 0
    data: List[int] = field(default_factory=list)
    last_used_cycle: int = 0
    fifo_seq: int = 0

@dataclass
class CacheSnapshot:
    num_sets: int
    lines_per_set: int
    sets: List[List[CacheLine]]
    hits: int
    misses: int
    read_count: int
    write_count: int
    conflict_misses: int
    compulsory_misses: int
    capacity_misses: int
    last_access: Optional[Dict[str, Any]] = None

@dataclass
class DmaDescriptor:
    channel_id: int
    source_address: int
    destination_address: int
    length_words: int
    active: bool = False
    words_transferred: int = 0
    completed: bool = False

@dataclass
class DmaState:
    descriptors: List[DmaDescriptor] = field(default_factory=list)
    bus_owned_by_dma: bool = False
    contention_stalls: int = 0
    active_channel: Optional[int] = None

@dataclass
class BusActivityTrace:
    internal_bus_a: Optional[Dict[str, Any]] = None
    internal_bus_b: Optional[Dict[str, Any]] = None
    internal_bus_c: Optional[Dict[str, Any]] = None
    system_bus: Optional[Dict[str, Any]] = None

@dataclass
class ThermalState:
    alu_temp_c: float = 35.0
    cache_temp_c: float = 35.0
    control_temp_c: float = 35.0
    pipeline_temp_c: float = 35.0
    bus_temp_c: float = 35.0
    peak_temp_c: float = 35.0

@dataclass
class SimulationTickSnapshot:
    cycle: int
    pc: int
    registers: List[int] # R0 to R15 (32-bit signed)
    status_flags: Dict[str, bool] # zero, negative, carry, overflow
    rtn_micro_ops: List[str]
    bus_activity: BusActivityTrace
    pipeline: Optional[PipelineState]
    cache: Optional[CacheSnapshot]
    dma: DmaState
    thermal: ThermalState
    metrics: PerformanceEquationMetrics
    halted: bool
    halt_reason: Optional[str] = None

@dataclass
class MemoryImage:
    instructions: List[Dict[str, Any]]
    data_segments: List[Dict[str, Any]]
    dma_descriptors: List[DmaDescriptor]

@dataclass
class FaultConfig:
    inject_cache_thrashing: bool = False
    inject_dma_contention: bool = False
    inject_branch_mispredict_storm: bool = False

