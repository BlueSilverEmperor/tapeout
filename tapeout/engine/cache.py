"""
Tapeout: Unit III Memory Hierarchy & L1 SRAM Cache Simulator
Course Code: 25CSE211
Implements:
- Direct-Mapped, Set-Associative (2, 4, 8), and Fully Associative cache mapping
- LRU, FIFO, and Random replacement policies
- Write-Back and Write-Through write policies
- Compulsory, Conflict, and Capacity miss categorization
"""

import math
import random
from typing import List, Dict, Tuple, Optional, Any
from tapeout.engine.types import (
    CacheMapping,
    CacheReplacement,
    CacheWritePolicy,
    CacheLine,
    CacheSnapshot,
)

class CacheSimulator:
    """
    Cycle-accurate, deterministic L1 cache simulation engine with detailed telemetry.
    """

    def __init__(
        self,
        capacity_bytes: int = 1024,
        block_size_bytes: int = 16,
        mapping: CacheMapping = CacheMapping.DIRECT_MAPPED,
        replacement: CacheReplacement = CacheReplacement.LRU,
        write_policy: CacheWritePolicy = CacheWritePolicy.WRITE_BACK,
        dram_latency_cycles: int = 20,
        prng_seed: int = 42
    ):
        self.capacity_bytes = capacity_bytes
        self.block_size_bytes = block_size_bytes
        self.mapping = mapping
        self.replacement = replacement
        self.write_policy = write_policy
        self.dram_latency_cycles = dram_latency_cycles
        self.rng = random.Random(prng_seed)

        # Calculate structure geometry
        self.total_lines = capacity_bytes // block_size_bytes

        if mapping == CacheMapping.DIRECT_MAPPED:
            self.lines_per_set = 1
            self.num_sets = self.total_lines
        elif mapping == CacheMapping.SET_ASSOCIATIVE_2:
            self.lines_per_set = 2
            self.num_sets = max(1, self.total_lines // 2)
        elif mapping == CacheMapping.SET_ASSOCIATIVE_4:
            self.lines_per_set = 4
            self.num_sets = max(1, self.total_lines // 4)
        elif mapping == CacheMapping.SET_ASSOCIATIVE_8:
            self.lines_per_set = 8
            self.num_sets = max(1, self.total_lines // 8)
        elif mapping == CacheMapping.FULLY_ASSOCIATIVE:
            self.lines_per_set = self.total_lines
            self.num_sets = 1

        self.offset_bits = int(math.log2(self.block_size_bytes))
        self.set_bits = int(math.log2(self.num_sets)) if self.num_sets > 1 else 0

        # Initialize sets
        self.sets: List[List[CacheLine]] = [
            [CacheLine(valid=False, dirty=False, tag=0, data=[0] * (self.block_size_bytes // 4))
             for _ in range(self.lines_per_set)]
            for _ in range(self.num_sets)
        ]

        # Statistics
        self.hits = 0
        self.misses = 0
        self.read_count = 0
        self.write_count = 0
        self.compulsory_misses = 0
        self.conflict_misses = 0
        self.capacity_misses = 0
        self.seen_block_addresses: set = set()
        self.fifo_counter = 0
        self.last_access: Optional[Dict[str, Any]] = None

    def get_set_and_tag(self, byte_address: int) -> Tuple[int, int, int]:
        """Returns: (set_index, tag, block_address)"""
        block_address = byte_address >> self.offset_bits
        if self.num_sets == 1:
            set_index = 0
            tag = block_address
        else:
            set_index = block_address % self.num_sets
            tag = block_address // self.num_sets
        return set_index, tag, block_address

    def access(self, byte_address: int, is_write: bool, cycle: int) -> Tuple[bool, int]:
        """
        Simulates access to cache.
        Returns: (is_hit, memory_penalty_cycles)
        """
        if is_write:
            self.write_count += 1
        else:
            self.read_count += 1

        set_idx, tag, block_addr = self.get_set_and_tag(byte_address)
        cache_set = self.sets[set_idx]

        # Check for Hit
        hit_line_idx = -1
        for idx, line in enumerate(cache_set):
            if line.valid and line.tag == tag:
                hit_line_idx = idx
                break

        penalty_cycles = 1 # 1 cycle for SRAM cache access

        if hit_line_idx != -1:
            # HIT
            self.hits += 1
            line = cache_set[hit_line_idx]
            line.last_used_cycle = cycle

            if is_write:
                if self.write_policy == CacheWritePolicy.WRITE_BACK:
                    line.dirty = True
                else: # WRITE_THROUGH
                    # Write immediately through to DRAM
                    penalty_cycles += self.dram_latency_cycles

            self.last_access = {
                "address": byte_address,
                "hit": True,
                "set_index": set_idx,
                "tag": tag,
                "write": is_write,
                "penalty": penalty_cycles,
            }
            return True, penalty_cycles

        # MISS
        self.misses += 1
        penalty_cycles += self.dram_latency_cycles

        # Categorize Miss (3Cs: Compulsory, Capacity, Conflict)
        if block_addr not in self.seen_block_addresses:
            self.compulsory_misses += 1
            self.seen_block_addresses.add(block_addr)
        else:
            # Count total valid lines currently in entire cache
            total_valid = sum(sum(1 for line in s if line.valid) for s in self.sets)
            if total_valid >= self.total_lines:
                self.capacity_misses += 1
            else:
                self.conflict_misses += 1

        # Find victim line to replace
        victim_idx = -1
        # 1. Look for invalid line first
        for idx, line in enumerate(cache_set):
            if not line.valid:
                victim_idx = idx
                break

        # 2. If set is full, apply replacement policy
        if victim_idx == -1:
            if self.replacement == CacheReplacement.LRU:
                victim_idx = min(range(self.lines_per_set), key=lambda i: cache_set[i].last_used_cycle)
            elif self.replacement == CacheReplacement.FIFO:
                victim_idx = min(range(self.lines_per_set), key=lambda i: cache_set[i].fifo_seq)
            elif self.replacement == CacheReplacement.RANDOM:
                victim_idx = self.rng.randint(0, self.lines_per_set - 1)

        victim = cache_set[victim_idx]

        # Write-back dirty line eviction penalty
        if victim.valid and victim.dirty and self.write_policy == CacheWritePolicy.WRITE_BACK:
            penalty_cycles += self.dram_latency_cycles

        # Install new line
        self.fifo_counter += 1
        victim.valid = True
        victim.tag = tag
        victim.last_used_cycle = cycle
        victim.fifo_seq = self.fifo_counter
        victim.dirty = (is_write and self.write_policy == CacheWritePolicy.WRITE_BACK)

        self.last_access = {
            "address": byte_address,
            "hit": False,
            "set_index": set_idx,
            "tag": tag,
            "write": is_write,
            "penalty": penalty_cycles,
        }
        return False, penalty_cycles

    def get_snapshot(self) -> CacheSnapshot:
        return CacheSnapshot(
            num_sets=self.num_sets,
            lines_per_set=self.lines_per_set,
            sets=self.sets,
            hits=self.hits,
            misses=self.misses,
            read_count=self.read_count,
            write_count=self.write_count,
            conflict_misses=self.conflict_misses,
            compulsory_misses=self.compulsory_misses,
            capacity_misses=self.capacity_misses,
            last_access=self.last_access,
        )

