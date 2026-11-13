"""
Tapeout: FastAPI EDA Backend Server
Provides headless simulation engine API endpoints and serves the EDA Web Dashboard.
"""

import os
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Any, Optional, List

from tapeout.engine.types import (
    HardwareConfig,
    BusTopology,
    ControlUnitType,
    MultiplierAlgorithm,
    DividerAlgorithm,
    CacheMapping,
    CacheReplacement,
    CacheWritePolicy,
    BranchPredictionMode,
    DmaMode,
    IoMode,
)
from tapeout.engine.physics import calculate_physical_metrics
from tapeout.engine.simulator import Simulator
from tapeout.isa.assembler import Assembler
from tapeout.isa.addressing import IsaValidationError
from tapeout.workloads.benchmarks import CAMPAIGN_WORKLOADS
from tapeout.workloads.scenarios import FAULT_SCENARIOS

app = FastAPI(title="Tapeout Co-Design EDA Server", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active session state
active_simulator: Optional[Simulator] = None
active_config: Optional[HardwareConfig] = None

class FloorplanRequest(BaseModel):
    maxDieAreaMm2: float = 120.0
    maxTdpW: float = 40.0
    busTopology: str = "SINGLE_BUS"
    controlUnit: str = "HARDWIRED"
    enabledAddressingModes: Dict[str, bool] = {
        "IMMEDIATE": True,
        "REGISTER": True,
        "DIRECT": True,
        "INDIRECT": False,
        "REGISTER_INDIRECT": True,
        "DISPLACEMENT": False,
        "AUTOINCREMENT": False,
    }
    multiplier: str = "SHIFT_ADD"
    divider: str = "RESTORING"
    cacheEnabled: bool = True
    cacheCapacityBytes: int = 1024
    cacheBlockSizeBytes: int = 16
    cacheMapping: str = "DIRECT_MAPPED"
    cacheReplacement: str = "LRU"
    cacheWritePolicy: str = "WRITE_BACK"
    pipelineEnabled: bool = True
    dataForwardingEnabled: bool = True
    hazardDetectionUnitEnabled: bool = True
    branchPrediction: str = "STATIC_NOT_TAKEN"
    ioMode: str = "PROGRAMMED_POLLING"
    dmaMode: str = "BURST"
    dmaChannels: int = 1

class AssembleRequest(BaseModel):
    sourceCode: str
    enabledAddressingModes: Dict[str, bool]

class InitSimulationRequest(BaseModel):
    config: FloorplanRequest
    sourceCode: str

def parse_config(req: FloorplanRequest) -> HardwareConfig:
    return HardwareConfig(
        max_die_area_mm2=req.maxDieAreaMm2,
        max_tdp_w=req.maxTdpW,
        bus_topology=BusTopology(req.busTopology),
        control_unit=ControlUnitType(req.controlUnit),
        enabled_addressing_modes=req.enabledAddressingModes,
        multiplier=MultiplierAlgorithm(req.multiplier),
        divider=DividerAlgorithm(req.divider),
        cache_enabled=req.cacheEnabled,
        cache_capacity_bytes=req.cacheCapacityBytes,
        cache_block_size_bytes=req.cacheBlockSizeBytes,
        cache_mapping=CacheMapping(req.cacheMapping),
        cache_replacement=CacheReplacement(req.cacheReplacement),
        cache_write_policy=CacheWritePolicy(req.cacheWritePolicy),
        pipeline_enabled=req.pipelineEnabled,
        data_forwarding_enabled=req.dataForwardingEnabled,
        hazard_detection_unit_enabled=req.hazardDetectionUnitEnabled,
        branch_prediction=BranchPredictionMode(req.branchPrediction),
        io_mode=IoMode(req.ioMode),
        dma_mode=DmaMode(req.dmaMode),
        dma_channels=req.dmaChannels
    )

@app.get("/api/workloads")
def get_workloads():
    return {
        "benchmarks": CAMPAIGN_WORKLOADS,
        "scenarios": FAULT_SCENARIOS
    }

@app.post("/api/floorplan/metrics")
def get_floorplan_metrics(req: FloorplanRequest):
    cfg = parse_config(req)
    metrics = calculate_physical_metrics(cfg)
    return {
        "totalAreaMm2": metrics.total_area_mm2,
        "totalTdpW": metrics.total_tdp_w,
        "criticalPathDelayNs": metrics.critical_path_delay_ns,
        "clockRateGhz": metrics.clock_rate_ghz,
        "isWithinBudget": metrics.is_within_budget,
        "areaBreakdown": metrics.area_breakdown,
        "tdpBreakdown": metrics.tdp_breakdown,
        "delayBreakdown": metrics.delay_breakdown,
    }

@app.post("/api/assemble")
def assemble_code(req: AssembleRequest):
    try:
        assembler = Assembler(req.enabledAddressingModes)
        mem_img, warnings = assembler.assemble(req.sourceCode)

        # Generate cache set allocation previews for data addresses
        cache_mappings = []
        for seg in mem_img.data_segments:
            addr = seg["address"]
            for i, val in enumerate(seg["values"]):
                cur_addr = addr + (i * 4)
                set_idx = (cur_addr >> 4) % 64
                cache_mappings.append({
                    "address": f"0x{cur_addr:04X}",
                    "value": val,
                    "targetSet": set_idx
                })

        return {
            "success": True,
            "instructionCount": len(mem_img.instructions),
            "instructions": mem_img.instructions,
            "dataSegments": mem_img.data_segments,
            "dmaDescriptors": [d.__dict__ for d in mem_img.dma_descriptors],
            "warnings": warnings,
            "cacheAllocationMap": cache_mappings[:16],
        }
    except IsaValidationError as e:
        return {
            "success": False,
            "error": str(e),
            "warnings": [],
        }

@app.post("/api/simulation/init")
def init_simulation(req: InitSimulationRequest):
    global active_simulator, active_config
    cfg = parse_config(req.config)
    assembler = Assembler(cfg.enabled_addressing_modes)
    try:
        mem_img, warnings = assembler.assemble(req.sourceCode)
    except IsaValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    active_config = cfg
    active_simulator = Simulator(cfg, mem_img)
    initial_snap = active_simulator._build_snapshot(["System Reset Initialized"], None)

    return {
        "success": True,
        "snapshot": initial_snap.__dict__,
        "warnings": warnings,
    }

@app.post("/api/simulation/step")
def step_simulation():
    global active_simulator
    if not active_simulator:
        raise HTTPException(status_code=400, detail="Simulation not initialized")

    snap = active_simulator.step()
    return {
        "snapshot": snap.__dict__,
        "halted": active_simulator.halted,
        "haltReason": active_simulator.halt_reason,
    }

@app.post("/api/simulation/run")
def run_simulation(max_cycles: int = 500):
    global active_simulator
    if not active_simulator:
        raise HTTPException(status_code=400, detail="Simulation not initialized")

    snapshots = []
    while not active_simulator.halted and active_simulator.cycle < max_cycles:
        s = active_simulator.step()
        snapshots.append(s.__dict__)

    return {
        "cyclesRan": len(snapshots),
        "finalSnapshot": active_simulator._build_snapshot([], None).__dict__,
        "halted": active_simulator.halted,
        "haltReason": active_simulator.halt_reason,
    }

@app.post("/api/simulation/reset")
def reset_simulation():
    global active_simulator, active_config
    if active_simulator and active_config:
        mem_img = active_simulator.mem_image
        active_simulator = Simulator(active_config, mem_img)
        snap = active_simulator._build_snapshot(["System Reset"], None)
        return {"success": True, "snapshot": snap.__dict__}
    return {"success": False}

# Static file serving
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

