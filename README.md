# TAPEOUT // Computer Architecture & Organization (25CSE211) Sandbox

## Live Deployment

- **Deployed App:** [https://tapeout-five.vercel.app](https://tapeout-five.vercel.app)

**Tapeout** is a cycle-accurate, deterministic Computer Architecture and Organization (Course Code: **25CSE211**) hardware-software co-design sandbox implemented in pure **Python**.

It models genuine silicon physical trade-offs across all 5 syllabus units, enforces the **Basic Performance Equation** ($T = (N \times S) / R$), and provides both a headless deterministic engine and a high-contrast dark-mode Electronic Design Automation (EDA) interface.

---

## Architecture Overview

```
tapeout/
├── engine/                # Pure deterministic headless simulation core
│   ├── types.py           # Dataclasses & enumerations for 25CSE211
│   ├── physics.py         # Area (mm²), TDP (W), Critical Path Delay (ns), Clock Rate R (GHz)
│   ├── alu.py             # Multi-cycle ALU (Shift-Add, Booth, Radix-4, Restoring & Non-Restoring Div)
│   ├── datapath.py        # Single-Bus vs 3-Bus micro-ops & RTN string generator
│   ├── cache.py           # L1 SRAM Cache (Direct, 2/4/8-way, Full; LRU/FIFO/Random; WT/WB; 3Cs)
│   ├── pipeline.py        # 5-Stage RISC Pipeline (IF, ID, EX, MEM, WB), Forwarding & 2-bit BTB
│   ├── dma.py             # I/O Arbitration & DMA Controller (Burst vs Cycle-Stealing)
│   └── simulator.py       # Master orchestration state machine
├── isa/                   # 25CSE211 ISA & Assembler
│   ├── instructions.py    # RISC instruction set & opcode definitions
│   ├── addressing.py      # Addressing modes parser & hardware configuration validator
│   └── assembler.py       # 2-pass deterministic assembler with live hazard linting
├── workloads/             # Course Campaign Benchmarks & Fault Scenarios
│   ├── benchmarks.py      # Image Blur, Matrix Multiply, Fibonacci, FIR Filter, Binary Search
│   └── scenarios.py       # Cache Thrashing, Load-Use Hazard Stalls, DMA Contention
├── ui/                    # FastAPI EDA Server & Web Dashboard
│   ├── server.py          # REST API endpoints
│   └── static/            # High-contrast EDA Dark-Mode (#0F172A, #38BDF8)
│       ├── index.html     # 3-Phase Gauntlet Workspace
│       ├── app.js         # Interactive EDA controller & telemetry visualizer
│       └── style.css      # Die-shot styling & glowing bus trace animations
├── tests/                 # 100% automated pytest audit suites
│   ├── test_milestone0.py # Silicon Physics & 25CSE211 Trade-off Invariant
│   ├── test_milestone1.py # ALU multi-cycle arithmetic, Datapath & ISA validation
│   ├── test_milestone2.py # Cache aliasing, Pipeline hazards & DMA arbitration
│   ├── test_milestone3.py # Gauntlet API endpoints & telemetry verification
│   └── test_milestone4.py # Campaign Workloads & Benchmark Verification
├── cli.py                 # Command-line simulator interface
└── main.py                # Server launcher script
```

---

## 25CSE211 Course Syllabus Alignment

| Unit | Title | Covered Engine Subsystems |
|---|---|---|
| **Unit I** | Instruction Set Architecture & Addressing Modes | Toggleable modes (`Immediate`, `Register`, `Direct`, `Indirect`, `Register-Indirect`, `Displacement`, `Autoincrement`). Assembler hardware validation rejects disabled modes. |
| **Unit II** | Datapath & Control Unit Design | `Single-Bus` (serialized transfers) vs `Three-Bus` (concurrent transfers), `Hardwired` vs `Microprogrammed` control stores, cycle-by-cycle Register Transfer Notation (`RTN`) stream. |
| **Unit III** | Memory System & Cache Hierarchy | L1 SRAM Cache (Direct, 2/4/8-Way, Fully Associative; LRU, FIFO, Random; Write-Through, Write-Back), tag comparator delay penalties, 3Cs miss breakdown (Compulsory, Capacity, Conflict). |
| **Unit IV** | Arithmetic & I/O Systems | Signed multiplication (`Shift-Add`, `Booth's Algorithm`, `Radix-4 Bit-Pair Recoding`), Integer division (`Restoring`, `Non-Restoring`), Multi-channel `DMA Controller` (Burst & Cycle-Stealing) with bus contention stalls. |
| **Unit V** | 5-Stage RISC Pipelining & Hazards | 5 stages (`IF -> ID -> EX -> MEM -> WB`), `Data Forwarding Unit` (EX->EX, MEM->EX), `Hazard Detection Unit` (Load-Use interlocks), `Branch Prediction` (`Static`, `2-bit Saturating BTB`, `Delay Slots`). |

---

## The Basic Performance Equation Invariant

$$\text{Execution Time } T = \frac{N \times S}{R}$$

Every hardware toggle enforces physical reality:
- $\text{TotalArea} = \sum \text{ModuleArea} \le \text{MaxDieArea } (120 \text{ mm}^2)$
- $\text{PeakTDP} = \sum \text{ModuleTDP} \le \text{MaxTDP } (40 \text{ W})$
- $\text{CriticalPathDelay} = \max(\text{ActiveCircuitDelays}) + \text{Margin}$
- $\text{ClockRate } R = \frac{1}{\text{CriticalPathDelay}}$

Upgrading hardware (e.g. 3-Bus datapath, Radix-4 multiplier, set-associative cache) consumes Area and TDP while increasing circuit delay (lowering $R$), but saves instruction count ($N$) or CPI ($S$).

---

## Quickstart & Launch Modes

### 1. Launch Native Desktop GUI Application (PySide6 / Qt6)
```bash
python app.py
```
Launches the dark-mode Electronic Design Automation (EDA) desktop window featuring:
- **Phase 1 (Floorplanning):** Silicon block layout with tactile toggles, physical gauges, and Tapeout Lock.
- **Phase 2 (Assembly & Mapping):** Split-pane editor, live ISA/hazard linter, and Cache Set Allocator.
- **Phase 3 (Telemetry & Heatmap):** Cycle stepping, live $T=(N \times S)/R$ ticker, 5-stage pipeline visualizer, RTN micro-step stream, and Silicon Thermal Heatmap.

### 2. Launch Web EDA Dashboard (Browser Mode)
```bash
python app.py --web
```
Runs the FastAPI EDA server and automatically launches the web interface at **[http://localhost:8000](http://localhost:8000)**.

### 3. Run Automated Pytest Suites
```bash
python -m pytest -p no:cacheprovider tapeout/tests/
```
All 25 automated tests pass with 100% parity.

### 4. Run Benchmark Workloads via CLI
```bash
python app.py --cli image_blur
python app.py --cli matrix_multiply
python app.py --cli fibonacci_recursive
python app.py --cli fir_filter_dma
python app.py --cli binary_search
```

