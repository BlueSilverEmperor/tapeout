"""
Tapeout: Unit IV I/O Arbitration & Direct Memory Access (DMA) Controller
Course Code: 25CSE211
Implements:
- Programmed I/O (Polling)
- Interrupt-Driven I/O
- Multi-Channel DMA Controller (Burst vs Cycle-Stealing)
- Memory Bus Contention & Arbitration Stalls
"""

from typing import List, Optional, Tuple, Dict, Any
from tapeout.engine.types import (
    IoMode,
    DmaMode,
    DmaDescriptor,
    DmaState,
)

class DmaController:
    """
    Simulates DMA transfers and bus contention against CPU memory requests.
    """

    def __init__(
        self,
        io_mode: IoMode = IoMode.DMA,
        dma_mode: DmaMode = DmaMode.BURST,
        num_channels: int = 1
    ):
        self.io_mode = io_mode
        self.dma_mode = dma_mode
        self.num_channels = num_channels
        self.descriptors: List[DmaDescriptor] = []
        self.contention_stalls = 0
        self.total_words_transferred = 0
        self.active_channel: Optional[int] = None
        self.bus_owned_by_dma = False

    def load_descriptors(self, descriptors: List[DmaDescriptor]):
        self.descriptors = [
            DmaDescriptor(
                channel_id=d.channel_id,
                source_address=d.source_address,
                destination_address=d.destination_address,
                length_words=d.length_words,
                active=True,
                words_transferred=0,
                completed=False
            ) for d in descriptors
        ]

    def step(self, cpu_requesting_memory: bool) -> Tuple[bool, int]:
        """
        Steps the DMA controller by 1 cycle.
        Returns: (cpu_stalled_by_dma, words_transferred_this_cycle)
        """
        if self.io_mode != IoMode.DMA or not self.descriptors:
            self.bus_owned_by_dma = False
            return False, 0

        # Find active descriptor
        desc = next((d for d in self.descriptors if d.active and not d.completed), None)
        if not desc:
            self.bus_owned_by_dma = False
            self.active_channel = None
            return False, 0

        self.active_channel = desc.channel_id
        cpu_stalled = False
        words_transferred = 0

        if self.dma_mode == DmaMode.BURST:
            # DMA gains bus grant and transfers continuously until block completes
            self.bus_owned_by_dma = True
            desc.words_transferred += 1
            words_transferred = 1
            self.total_words_transferred += 1

            if cpu_requesting_memory:
                # Contention: CPU MEM stage wants bus, but DMA holds it
                self.contention_stalls += 1
                cpu_stalled = True

            if desc.words_transferred >= desc.length_words:
                desc.completed = True
                desc.active = False
                self.bus_owned_by_dma = False

        elif self.dma_mode == DmaMode.CYCLE_STEALING:
            # Steals every alternate cycle
            is_steal_cycle = (desc.words_transferred % 2 == 0)
            if is_steal_cycle:
                self.bus_owned_by_dma = True
                desc.words_transferred += 1
                words_transferred = 1
                self.total_words_transferred += 1

                if cpu_requesting_memory:
                    self.contention_stalls += 1
                    cpu_stalled = True

                if desc.words_transferred >= desc.length_words:
                    desc.completed = True
                    desc.active = False
                    self.bus_owned_by_dma = False
            else:
                self.bus_owned_by_dma = False

        return cpu_stalled, words_transferred

    def get_state(self) -> DmaState:
        return DmaState(
            descriptors=self.descriptors,
            bus_owned_by_dma=self.bus_owned_by_dma,
            contention_stalls=self.contention_stalls,
            active_channel=self.active_channel
        )

