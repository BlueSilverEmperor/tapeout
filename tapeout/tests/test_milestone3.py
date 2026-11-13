"""
Milestone 3: 3-Phase Gauntlet UI & API Server Verification Tests
Audit Gate:
- All REST endpoints for Floorplanning, Assembly, Memory Mapping, and Simulation Telemetry
  execute with 100% parity against engine invariants.
"""

import pytest
from starlette.testclient import TestClient
from tapeout.ui.server import app

@pytest.fixture
def client():
    return TestClient(app)

def test_api_get_workloads(client):
    response = client.get("/api/workloads")
    assert response.status_code == 200
    data = response.json()
    assert "benchmarks" in data
    assert "image_blur" in data["benchmarks"]
    assert "matrix_multiply" in data["benchmarks"]
    assert "scenarios" in data
    assert "cache_thrashing" in data["scenarios"]

def test_api_floorplan_metrics_calculation(client):
    payload = {
        "maxDieAreaMm2": 120.0,
        "maxTdpW": 40.0,
        "busTopology": "THREE_BUS",
        "controlUnit": "HARDWIRED",
        "enabledAddressingModes": {
            "IMMEDIATE": True,
            "REGISTER": True,
            "DIRECT": True,
            "INDIRECT": False,
            "REGISTER_INDIRECT": True,
            "DISPLACEMENT": True,
            "AUTOINCREMENT": False,
        },
        "multiplier": "BOOTH",
        "divider": "RESTORING",
        "cacheEnabled": True,
        "cacheCapacityBytes": 1024,
        "cacheBlockSizeBytes": 16,
        "cacheMapping": "SET_ASSOCIATIVE_4",
        "cacheReplacement": "LRU",
        "cacheWritePolicy": "WRITE_BACK",
        "pipelineEnabled": True,
        "dataForwardingEnabled": True,
        "hazardDetectionUnitEnabled": True,
        "branchPrediction": "BTB_2BIT_SATURATING",
        "ioMode": "DMA",
        "dmaMode": "BURST",
        "dmaChannels": 1
    }
    response = client.post("/api/floorplan/metrics", json=payload)
    assert response.status_code == 200
    metrics = response.json()
    assert metrics["totalAreaMm2"] > 0
    assert metrics["totalTdpW"] > 0
    assert metrics["clockRateGhz"] > 0
    assert "areaBreakdown" in metrics
    assert "delayBreakdown" in metrics

def test_api_assemble_and_cache_set_mapping(client):
    payload = {
        "sourceCode": """
        .data
        .word 10, 20, 30, 40
        .text
        MOV R1, #0x1000
        LOAD R2, [R1]
        HLT
        """,
        "enabledAddressingModes": {
            "IMMEDIATE": True,
            "REGISTER": True,
            "DIRECT": True,
            "INDIRECT": False,
            "REGISTER_INDIRECT": True,
            "DISPLACEMENT": True,
            "AUTOINCREMENT": False,
        }
    }
    response = client.post("/api/assemble", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["instructionCount"] == 3
    assert len(data["cacheAllocationMap"]) == 4

def test_api_simulation_full_lifecycle(client):
    # 1. Initialize simulation with Fibonacci
    init_payload = {
        "config": {
            "busTopology": "SINGLE_BUS",
            "controlUnit": "HARDWIRED",
            "enabledAddressingModes": {
                "IMMEDIATE": True,
                "REGISTER": True,
                "DIRECT": True,
                "INDIRECT": False,
                "REGISTER_INDIRECT": True,
                "DISPLACEMENT": False,
                "AUTOINCREMENT": False,
            },
            "multiplier": "SHIFT_ADD",
            "divider": "RESTORING",
            "cacheEnabled": True,
            "cacheCapacityBytes": 1024,
            "cacheBlockSizeBytes": 16,
            "cacheMapping": "DIRECT_MAPPED",
            "cacheReplacement": "LRU",
            "cacheWritePolicy": "WRITE_BACK",
            "pipelineEnabled": True,
            "dataForwardingEnabled": True,
            "hazardDetectionUnitEnabled": True,
            "branchPrediction": "STATIC_NOT_TAKEN",
            "ioMode": "PROGRAMMED_POLLING",
            "dmaMode": "BURST",
            "dmaChannels": 1
        },
        "sourceCode": """
        .text
        MOV R1, #5
        MOV R2, #10
        ADD R3, R1, R2
        HLT
        """
    }
    res_init = client.post("/api/simulation/init", json=init_payload)
    assert res_init.status_code == 200
    init_data = res_init.json()
    assert init_data["success"] is True
    assert init_data["snapshot"]["cycle"] == 0

    # 2. Step 1 cycle
    res_step = client.post("/api/simulation/step")
    assert res_step.status_code == 200
    step_data = res_step.json()
    assert step_data["snapshot"]["cycle"] == 1
    assert step_data["halted"] is False

    # 3. Run to completion
    res_run = client.post("/api/simulation/run")
    assert res_run.status_code == 200
    run_data = res_run.json()
    assert run_data["halted"] is True
    assert run_data["finalSnapshot"]["registers"][3] == 15 # R3 = R1 + R2 = 5 + 10 = 15

    # 4. Reset simulation
    res_reset = client.post("/api/simulation/reset")
    assert res_reset.status_code == 200
    reset_data = res_reset.json()
    assert reset_data["success"] is True
    assert reset_data["snapshot"]["cycle"] == 0

