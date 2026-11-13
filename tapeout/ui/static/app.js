/**
 * TAPEOUT: COMPUTER ARCHITECTURE & ORGANIZATION (25CSE211)
 * EDA Client Dashboard Controller
 */

let activePhase = 2;
let campaignWorkloads = {};
let campaignScenarios = {};
let isRunning = false;
let runInterval = null;
let debounceTimer = null;

// Initialize Dashboard
document.addEventListener("DOMContentLoaded", async () => {
  renderInitialRegisters();
  await fetchWorkloads();
  await updateFloorplan();
  loadSelectedWorkload();

  // Attach real-time live linter to code textarea
  const textarea = document.getElementById("asmCode");
  if (textarea) {
    textarea.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(liveLintAndMap, 250);
    });
  }
});

// Phase Switching
function switchPhase(phaseNum) {
  activePhase = phaseNum;
  document.querySelectorAll(".phase-btn").forEach((btn, idx) => {
    btn.classList.toggle("active", idx + 1 === phaseNum);
  });
  document.querySelectorAll(".tab-pane").forEach((pane, idx) => {
    pane.classList.toggle("active", idx + 1 === phaseNum);
  });
}

// Fetch Preset Workloads
async function fetchWorkloads() {
  try {
    const res = await fetch("/api/workloads");
    const data = await res.json();
    campaignWorkloads = data.benchmarks;
    campaignScenarios = data.scenarios;
  } catch (err) {
    console.error("Failed to load workloads:", err);
  }
}

function loadSelectedWorkload() {
  const select = document.getElementById("selectWorkload");
  const key = select.value;
  let code = "";
  if (campaignWorkloads[key]) {
    code = campaignWorkloads[key].code;
  } else if (campaignScenarios[key]) {
    code = campaignScenarios[key].code;
  }
  document.getElementById("asmCode").value = code.trim();
  liveLintAndMap();
}

// Extract active floorplan configuration
function getFloorplanConfig() {
  return {
    maxDieAreaMm2: 120.0,
    maxTdpW: 40.0,
    busTopology: document.getElementById("cfgBus").value,
    controlUnit: document.getElementById("cfgControl").value,
    enabledAddressingModes: {
      IMMEDIATE: true,
      REGISTER: true,
      DIRECT: document.getElementById("modeDirect").checked,
      INDIRECT: document.getElementById("modeInd").checked,
      REGISTER_INDIRECT: document.getElementById("modeRegInd").checked,
      DISPLACEMENT: document.getElementById("modeDisp").checked,
      AUTOINCREMENT: document.getElementById("modeAutoinc").checked,
    },
    multiplier: document.getElementById("cfgMul").value,
    divider: document.getElementById("cfgDiv").value,
    cacheEnabled: true,
    cacheCapacityBytes: parseInt(document.getElementById("cfgCacheCap").value, 10),
    cacheBlockSizeBytes: 16,
    cacheMapping: document.getElementById("cfgCacheMapping").value,
    cacheReplacement: "LRU",
    cacheWritePolicy: document.getElementById("cfgCacheWrite").value,
    pipelineEnabled: true,
    dataForwardingEnabled: document.getElementById("cfgForwarding").checked,
    hazardDetectionUnitEnabled: true,
    branchPrediction: document.getElementById("cfgBranch").value,
    ioMode: document.getElementById("cfgIoMode").value,
    dmaMode: document.getElementById("cfgDmaMode").value,
    dmaChannels: 1
  };
}

// Update floorplanning metrics
async function updateFloorplan() {
  const cfg = getFloorplanConfig();
  try {
    const res = await fetch("/api/floorplan/metrics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    const metrics = await res.json();

    document.getElementById("valArea").innerText = `${metrics.totalAreaMm2.toFixed(2)} mm²`;
    document.getElementById("valTdp").innerText = `${metrics.totalTdpW.toFixed(2)} W`;
    document.getElementById("valDelay").innerText = `${metrics.criticalPathDelayNs.toFixed(3)} ns`;
    document.getElementById("valClockRate").innerText = `${metrics.clockRateGhz.toFixed(3)} GHz`;

    const budgetArea = document.getElementById("budgetArea");
    if (metrics.totalAreaMm2 > cfg.maxDieAreaMm2) {
      budgetArea.innerText = `OVER BUDGET: > ${cfg.maxDieAreaMm2} mm²`;
      budgetArea.classList.add("danger");
    } else {
      budgetArea.innerText = `Budget: ≤ ${cfg.maxDieAreaMm2} mm² (Compliant)`;
      budgetArea.classList.remove("danger");
    }

    const budgetTdp = document.getElementById("budgetTdp");
    if (metrics.totalTdpW > cfg.maxTdpW) {
      budgetTdp.innerText = `OVER TDP: > ${cfg.maxTdpW} W`;
      budgetTdp.classList.add("danger");
    } else {
      budgetTdp.innerText = `Budget: ≤ ${cfg.maxTdpW} W (Compliant)`;
      budgetTdp.classList.remove("danger");
    }

    // Update block labels
    document.getElementById("labelBus").innerText = cfg.busTopology === "SINGLE_BUS" ? "1-BUS" : "3-BUS (TRI)";
    document.getElementById("labelControl").innerText = cfg.controlUnit;
    document.getElementById("labelAlu").innerText = cfg.multiplier;
    document.getElementById("labelCache").innerText = `${cfg.cacheCapacityBytes}B ${cfg.cacheMapping}`;
    document.getElementById("labelDma").innerText = cfg.ioMode;

    // Refresh linter in case addressing modes changed
    liveLintAndMap();

  } catch (err) {
    console.error("Failed to update floorplan metrics:", err);
  }
}

// Tape Out & Lock Silicon
function lockSiliconTapeout() {
  switchPhase(2);
  liveLintAndMap();
}

// Live Linter & Cache Map Preview
async function liveLintAndMap() {
  const code = document.getElementById("asmCode").value;
  const cfg = getFloorplanConfig();
  const lintBox = document.getElementById("lintResults");
  const tableBody = document.getElementById("cacheSetTableBody");

  if (!code.trim()) {
    lintBox.innerHTML = `<span style="color: #64748B;">Enter RISC assembly instructions above to begin.</span>`;
    tableBody.innerHTML = `<tr><td colspan="4" style="color: #64748B; text-align: center; padding: 16px;">No code entered.</td></tr>`;
    return;
  }

  try {
    const res = await fetch("/api/assemble", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sourceCode: code,
        enabledAddressingModes: cfg.enabledAddressingModes,
      }),
    });
    const data = await res.json();

    if (!data.success) {
      lintBox.innerHTML = `<span style="color: #F43F5E; font-weight: bold;">✕ ERROR:</span> <span style="color: #FDA4AF;">${data.error}</span>`;
      return;
    }

    if (data.warnings && data.warnings.length > 0) {
      lintBox.innerHTML = `<span style="color: #F59E0B; font-weight: bold;">⚠ LINT WARNINGS (${data.warnings.length}):</span><br>` +
        data.warnings.map(w => `<span style="color: #FDE68A;">• ${w}</span>`).join("<br>");
    } else {
      lintBox.innerHTML = `<span style="color: #10B981; font-weight: bold;">✓ VALID ISA:</span> ${data.instructionCount} instructions encoded cleanly.`;
    }

    // Populate Cache Allocation Table
    if (data.cacheAllocationMap && data.cacheAllocationMap.length > 0) {
      tableBody.innerHTML = data.cacheAllocationMap.map((entry, idx) => `
        <tr>
          <td style="color: #E2E8F0; font-weight: 600;">${entry.address}</td>
          <td style="color: #94A3B8;">${entry.value}</td>
          <td><span style="color: #38BDF8; font-weight: bold; background: rgba(56, 189, 248, 0.1); padding: 2px 6px; border-radius: 3px;">Set ${entry.targetSet}</span></td>
          <td style="color: #10B981; font-size: 10px;">Mapped</td>
        </tr>
      `).join("");
    } else {
      tableBody.innerHTML = `<tr><td colspan="4" style="color: #64748B; text-align: center; padding: 16px;">No .data segments or .word arrays mapped.</td></tr>`;
    }

  } catch (err) {
    console.error("Live lint error:", err);
  }
}

// Assemble Code & Flash Memory
async function assembleAndFlash() {
  const code = document.getElementById("asmCode").value;
  const cfg = getFloorplanConfig();
  const btn = document.getElementById("btnAssembleText");

  btn.innerText = "Flashing...";

  try {
    await liveLintAndMap();

    // Initialize Simulation
    const initRes = await fetch("/api/simulation/init", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ config: cfg, sourceCode: code }),
    });
    const initData = await initRes.json();
    if (initData.success) {
      updateTelemetryUI(initData.snapshot);
      switchPhase(3);
    } else {
      alert("Assembly or initialization error: " + (initData.detail || "Check linter"));
    }

  } catch (err) {
    console.error("Assembly failed:", err);
  } finally {
    btn.innerText = "Assemble & Flash Memory";
  }
}

// Render Initial Empty Register Table
function renderInitialRegisters() {
  const grid = document.getElementById("regGrid");
  if (!grid) return;
  grid.innerHTML = "";
  for (let i = 0; i < 16; i++) {
    const cell = document.createElement("div");
    cell.className = "reg-cell";
    cell.id = `regCell_${i}`;
    cell.innerText = `R${i}: 0`;
    grid.appendChild(cell);
  }
}

// Simulation Stepping
async function stepSimulation() {
  try {
    const res = await fetch("/api/simulation/step", { method: "POST" });
    const data = await res.json();
    updateTelemetryUI(data.snapshot);
    if (data.halted) {
      pauseSimulation();
      document.getElementById("haltBadge").innerText = `HALTED: ${data.haltReason}`;
      document.getElementById("haltBadge").style.color = "#F43F5E";
      document.getElementById("haltBadge").style.borderColor = "#F43F5E";
    }
  } catch (err) {
    console.error("Step error:", err);
  }
}

// Run / Pause Loop
function togglePlayPause() {
  if (isRunning) {
    pauseSimulation();
  } else {
    isRunning = true;
    document.getElementById("btnPlayPause").innerText = "Pause";
    runInterval = setInterval(async () => {
      await stepSimulation();
    }, 120);
  }
}

function pauseSimulation() {
  isRunning = false;
  if (runInterval) clearInterval(runInterval);
  document.getElementById("btnPlayPause").innerText = "Run";
}

async function runToEnd() {
  pauseSimulation();
  try {
    const res = await fetch("/api/simulation/run?max_cycles=1000", { method: "POST" });
    const data = await res.json();
    updateTelemetryUI(data.finalSnapshot);
    const badge = document.getElementById("haltBadge");
    badge.innerText = data.halted ? `HALTED (${data.haltReason})` : "MAX CYCLES REACHED";
    badge.style.color = data.halted ? "#F43F5E" : "#F59E0B";
    badge.style.borderColor = data.halted ? "#F43F5E" : "#F59E0B";
  } catch (err) {
    console.error("Run error:", err);
  }
}

async function resetSimulation() {
  pauseSimulation();
  try {
    const res = await fetch("/api/simulation/reset", { method: "POST" });
    const data = await res.json();
    if (data.success) {
      updateTelemetryUI(data.snapshot);
      const badge = document.getElementById("haltBadge");
      badge.innerText = "READY";
      badge.style.color = "#10B981";
      badge.style.borderColor = "#10B981";
      document.getElementById("rtnLogStream").innerHTML = "";
    }
  } catch (err) {
    console.error("Reset error:", err);
  }
}

// Update Telemetry UI
function updateTelemetryUI(snap) {
  if (!snap) return;

  // Ticker: T = (N * S) / R
  const m = snap.metrics;
  if (m) {
    document.getElementById("eqT").innerText = `${m.T.toFixed(2)} ns`;
    document.getElementById("eqN").innerText = m.N;
    document.getElementById("eqS").innerText = m.S.toFixed(2);
    document.getElementById("eqR").innerText = `${m.R.toFixed(2)} GHz`;
  }
  document.getElementById("simCycle").innerText = snap.cycle;

  // Program Counter & Flags
  document.getElementById("valPC").innerText = `0x${snap.pc.toString(16).padStart(4, "0").toUpperCase()}`;
  if (snap.status_flags) {
    document.getElementById("flagZ").innerText = `Z: ${snap.status_flags.zero ? 1 : 0}`;
    document.getElementById("flagN").innerText = `N: ${snap.status_flags.negative ? 1 : 0}`;
    document.getElementById("flagC").innerText = `C: ${snap.status_flags.carry ? 1 : 0}`;
    document.getElementById("flagV").innerText = `V: ${snap.status_flags.overflow ? 1 : 0}`;
  }

  // Registers
  if (snap.registers) {
    snap.registers.forEach((val, idx) => {
      const cell = document.getElementById(`regCell_${idx}`);
      if (cell) {
        cell.innerText = `R${idx}: ${val}`;
      }
    });
  }

  // Pipeline Stages
  if (snap.pipeline) {
    updatePipelineCard("IF", snap.pipeline.IF);
    updatePipelineCard("ID", snap.pipeline.ID);
    updatePipelineCard("EX", snap.pipeline.EX);
    updatePipelineCard("MEM", snap.pipeline.MEM);
    updatePipelineCard("WB", snap.pipeline.WB);
  }

  // Silicon Thermal Heatmap
  if (snap.thermal) {
    document.getElementById("valTempAlu").innerText = `${snap.thermal.alu_temp_c.toFixed(1)}°C`;
    document.getElementById("valTempCache").innerText = `${snap.thermal.cache_temp_c.toFixed(1)}°C`;
    const heatAlu = document.getElementById("heatAlu");
    if (heatAlu) {
      heatAlu.className = `silicon-block ${snap.thermal.alu_temp_c > 45 ? "hot" : snap.thermal.alu_temp_c > 38 ? "warm" : ""}`;
    }
  }

  // DMA & Contention
  if (snap.dma) {
    document.getElementById("valBusOwner").innerText = snap.dma.bus_owned_by_dma ? "DMA BUS BURST" : "CPU Bus Idle";
    document.getElementById("statDmaContention").innerText = `Contention Stalls: ${snap.dma.contention_stalls}`;
  }

  // Cache Telemetry
  if (snap.cache) {
    const c = snap.cache;
    document.getElementById("cacheHits").innerText = c.hits;
    document.getElementById("cacheMisses").innerText = c.misses;
    const total = c.hits + c.misses;
    const rate = total > 0 ? ((c.hits / total) * 100).toFixed(1) : "0.0";
    document.getElementById("cacheHitRate").innerText = `${rate}%`;
    document.getElementById("missCompulsory").innerText = c.compulsory_misses;
    document.getElementById("missConflict").innerText = c.conflict_misses;
    document.getElementById("missCapacity").innerText = c.capacity_misses;
  }

  // RTN Stream
  if (snap.rtn_micro_ops && snap.rtn_micro_ops.length > 0) {
    const stream = document.getElementById("rtnLogStream");
    snap.rtn_micro_ops.forEach(op => {
      const line = document.createElement("div");
      line.innerText = `[Cycle ${snap.cycle}] ${op}`;
      stream.appendChild(line);
    });
    stream.scrollTop = stream.scrollHeight;
  }
}

function updatePipelineCard(stage, stageData) {
  const card = document.getElementById(`card${stage}`);
  const text = document.getElementById(`text${stage}`);
  if (!card || !text || !stageData) return;

  if (stageData.is_bubbled || stageData.is_stalled) {
    card.classList.add("stall");
    text.innerText = stageData.stall_reason || stageData.instruction_raw || "BUBBLE";
  } else {
    card.classList.remove("stall");
    text.innerText = stageData.instruction_raw || "-";
  }
}
