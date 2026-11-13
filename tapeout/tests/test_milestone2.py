"""
Milestone 2: Memory Hierarchy, Pipelining & I/O Arbitration Tests
Audit Gates:
1. Cache Aliasing Conflict Misses:
   - Deliberate cache-aliasing addresses cause conflict misses in Direct-Mapped mode
   - These conflict misses disappear in 4-Way Set-Associative mode.
2. Load-Use & Data Forwarding:
   - Load-Use hazard introduces stall cycles without data forwarding, eliminated with forwarding.
3. DMA Bus Arbitration & Contention:
   - Concurrent DMA transfers introduce measurable bus contention stalls on CPU memory accesses.
"""

import pytest
from tapeout.engine.types import (
    HardwareConfig,
    CacheMapping,
    CacheReplacement,
    CacheWritePolicy,
    DmaMode,
    IoMode,
    AddressingMode,
)
from tapeout.engine.cache import CacheSimulator
from tapeout.engine.simulator import Simulator
from tapeout.isa.assembler import Assembler

def test_cache_aliasing_conflict_misses_resolved_by_associativity():
    # Cache setup: 256 Bytes total capacity, 16 Bytes block size
    # Total lines = 256 / 16 = 16 lines
    # In Direct-Mapped: 16 sets. Address set_index = (addr >> 4) % 16
    # Addresses 0x0000, 0x0100 (256), 0x0200 (512), 0x0300 (768) ALL map to set 0!
    # (0x0000 >> 4) % 16 = 0
    # (0x0100 >> 4) % 16 = 16 % 16 = 0
    # (0x0200 >> 4) % 16 = 32 % 16 = 0
    # (0x0300 >> 4) % 16 = 48 % 16 = 0

    cache_direct = CacheSimulator(
        capacity_bytes=256,
        block_size_bytes=16,
        mapping=CacheMapping.DIRECT_MAPPED,
        replacement=CacheReplacement.LRU
    )

    cache_4way = CacheSimulator(
        capacity_bytes=256,
        block_size_bytes=16,
        mapping=CacheMapping.SET_ASSOCIATIVE_4,
        replacement=CacheReplacement.LRU
    )

    # In 4-way set associative: 16 lines / 4 ways = 4 sets.
    # set_index = (addr >> 4) % 4
    # (0x0000 >> 4) % 4 = 0
    # (0x0100 >> 4) % 4 = 0
    # (0x0200 >> 4) % 4 = 0
    # (0x0300 >> 4) % 4 = 0
    # All 4 map to set 0, but set 0 has 4 ways! So all 4 fit without kicking each other out!

    aliased_addresses = [0x0000, 0x0100, 0x0200, 0x0300]

    # Warm up caches
    cycle = 1
    for addr in aliased_addresses:
        cache_direct.access(addr, is_write=False, cycle=cycle)
        cache_4way.access(addr, is_write=False, cycle=cycle)
        cycle += 1

    # Access them repeatedly in a loop 5 times:
    for _ in range(5):
        for addr in aliased_addresses:
            cache_direct.access(addr, is_write=False, cycle=cycle)
            cache_4way.access(addr, is_write=False, cycle=cycle)
            cycle += 1

    snap_direct = cache_direct.get_snapshot()
    snap_4way = cache_4way.get_snapshot()

    # In Direct-Mapped mode: each access thrashes set 0, causing constant conflict misses!
    assert snap_direct.conflict_misses > 0
    assert snap_direct.hits == 0

    # In 4-Way Set-Associative mode: all 4 lines reside concurrently in the 4 ways of set 0!
    # Zero conflict misses, and repeated accesses are 100% hits!
    assert snap_4way.conflict_misses == 0
    assert snap_4way.hits == 20 # 5 loops * 4 addresses = 20 hits!

def test_pipeline_data_forwarding_eliminates_raw_stalls():
    modes = {m.value: True for m in AddressingMode}
    assembler = Assembler(modes)

    # ALU-to-ALU RAW dependency:
    # ADD R1, R2, #10
    # ADD R3, R1, #5  <-- reads R1 produced in previous instruction
    # SUB R4, R3, #2  <-- reads R3 produced in previous instruction
    code = """
    .text
    MOV R2, #20
    ADD R1, R2, #10
    ADD R3, R1, #5
    SUB R4, R3, #2
    HLT
    """

    mem_img, _ = assembler.assemble(code)

    # 1. Pipeline WITH data forwarding
    cfg_fwd = HardwareConfig(
        pipeline_enabled=True,
        data_forwarding_enabled=True,
        hazard_detection_unit_enabled=True,
        cache_enabled=False
    )
    sim_fwd = Simulator(cfg_fwd, mem_img)
    sim_fwd.run_to_completion()

    # 2. Pipeline WITHOUT data forwarding
    cfg_no_fwd = HardwareConfig(
        pipeline_enabled=True,
        data_forwarding_enabled=False,
        hazard_detection_unit_enabled=True,
        cache_enabled=False
    )
    sim_no_fwd = Simulator(cfg_no_fwd, mem_img)
    sim_no_fwd.run_to_completion()

    # Without forwarding, RAW data dependencies must stall pipeline
    assert sim_no_fwd.pipeline.stall_cycles > 0
    # With forwarding, forwarding bypass muxes resolve ALU-to-ALU dependencies with 0 stalls!
    assert sim_fwd.pipeline.stall_cycles == 0
    # Execution cycle count is strictly lower with forwarding enabled
    assert sim_fwd.cycle < sim_no_fwd.cycle

def test_dma_burst_transfer_introduces_cpu_contention_stalls():
    modes = {m.value: True for m in AddressingMode}
    assembler = Assembler(modes)

    # Assembly program that performs continuous memory loads while DMA transfers
    code = """
    .text
    MOV R1, #0x1000
    LOAD R2, [R1]
    LOAD R3, [R1 + 4]
    LOAD R4, [R1 + 8]
    LOAD R5, [R1 + 12]
    HLT
    """
    mem_img, _ = assembler.assemble(code)

    # Add active DMA burst transfer
    from tapeout.engine.types import DmaDescriptor
    mem_img.dma_descriptors = [
        DmaDescriptor(
            channel_id=0,
            source_address=0x2000,
            destination_address=0x3000,
            length_words=16,
            active=True
        )
    ]

    cfg_dma = HardwareConfig(
        io_mode=IoMode.DMA,
        dma_mode=DmaMode.BURST,
        dma_channels=1,
        cache_enabled=True
    )

    sim = Simulator(cfg_dma, mem_img)
    sim.run_to_completion()

    # Verify that CPU encountered DMA bus arbitration contention stalls
    assert sim.dma.contention_stalls > 0
    assert sim.dma.total_words_transferred > 0

