const stateEls = {
  txInput: document.getElementById("tx-input"),
  proposalNum: document.getElementById("proposal-number-display"),
  feedback: document.getElementById("feedback-bar"),
  phasePill: document.getElementById("phase-status-pill"),
  phaseExp: document.getElementById("phase-explanation"),
  activeScenario: document.getElementById("active-scenario-label"),
  headerHeight: document.getElementById("header-height-badge"),
  headerChain: document.getElementById("header-chain-badge"),
  acceptorsGrid: document.getElementById("acceptors-grid"),
  chainTrack: document.getElementById("chain-track"),
  logsList: document.getElementById("logs-list"),
  logCount: document.getElementById("log-count"),
  svg: document.getElementById("network-svg"),
  stage: document.getElementById("network-stage"),
};

async function apiRequest(url, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) {
    const err = new Error(data.message || "Request failed");
    err.state = data.result || null;
    throw err;
  }
  return data;
}

function setFeedback(msg, isError = false) {
  stateEls.feedback.textContent = msg;
  stateEls.feedback.classList.toggle("error", isError);
}

function nodeVisualClass(online, phase) {
  if (!online || phase === "OFFLINE" || phase === "FAILED" || phase === "REJECTED") {
    return "state-red";
  }
  if (phase === "PREPARE" || phase === "PROMISE" || phase === "ACCEPT") {
    return "state-blue";
  }
  return "state-green";
}

function renderStepper(phase) {
  const steps = document.querySelectorAll("#phase-stepper .step");
  const order = ["PREPARE", "PROMISE", "ACCEPT", "COMMITTED"];
  const idx = order.indexOf(phase);

  steps.forEach((el, i) => {
    el.classList.remove("active", "done", "failed");
    if (phase === "FAILED") {
      if (i <= 1) el.classList.add("failed");
      return;
    }
    if (phase === "COMMITTED") {
      el.classList.add("done");
      return;
    }
    if (idx === i) {
      el.classList.add("active");
    } else if (idx > i) {
      el.classList.add("done");
    }
  });
}

function renderProposersAndLearner(data) {
  const p1 = data.proposer;
  const p1Card = document.getElementById("card-proposer-1");
  p1Card.className = "node-card " + nodeVisualClass(true, p1.current_phase);
  document.getElementById("p1-prop").textContent = p1.current_proposal ? `#${p1.current_proposal}` : "0";
  document.getElementById("p1-val").textContent = p1.effective_value || p1.proposed_value || "—";
  document.getElementById("p1-phase").textContent = p1.current_phase;

  const p2 = data.competing_proposer;
  const p2Card = document.getElementById("card-proposer-2");
  if (p2 && p2.active) {
    p2Card.classList.remove("hidden");
    p2Card.className = "node-card " + nodeVisualClass(true, p2.current_phase);
    document.getElementById("p2-prop").textContent = p2.current_proposal ? `#${p2.current_proposal}` : "0";
    document.getElementById("p2-val").textContent = p2.effective_value || p2.proposed_value || "—";
    document.getElementById("p2-phase").textContent = p2.current_phase;
  } else {
    p2Card.classList.add("hidden");
  }

  const l1 = data.learner;
  const l1Card = document.getElementById("card-learner-1");
  l1Card.className = "node-card " + (l1.current_phase === "LEARN" ? "state-green" : "state-green");
  document.getElementById("l1-phase").textContent = l1.current_phase;
  document.getElementById("l1-height").textContent = `#${l1.last_chosen_height}`;
  document.getElementById("l1-val").textContent = l1.last_chosen_value || "—";
}

function renderAcceptors(acceptors) {
  stateEls.acceptorsGrid.innerHTML = "";
  acceptors.forEach((acc) => {
    const card = document.createElement("div");
    const cls = nodeVisualClass(acc.online, acc.current_phase);
    card.className = `node-card ${cls}`;
    card.id = `card-${acc.node_id}`;

    const pillCls = !acc.online
      ? "offline"
      : ["PREPARE", "PROMISE", "ACCEPT"].includes(acc.current_phase)
      ? "processing"
      : "online";

    card.innerHTML = `
      <div class="node-top">
        <span class="node-id">${acc.node_id}</span>
        <span class="status-pill ${pillCls}">${acc.online ? "ONLINE" : "OFFLINE"}</span>
      </div>
      <div class="node-title">${acc.label} <span class="muted">(${acc.role_tag})</span></div>
      <div class="node-org">${acc.org_name}</div>
      <div class="node-meta">
        <div>Promised #: <strong>${acc.promised_proposal || "0"}</strong></div>
        <div>Accepted #: <strong>${acc.accepted_proposal || "0"}</strong></div>
        <div>Phase: <strong>${acc.current_phase}</strong></div>
        <div>Learned H: <strong>#${acc.learned_height}</strong></div>
        <div class="node-meta-full" title="${acc.accepted_value || "None"}">
          Accepted Val: <strong>${acc.accepted_value || "—"}</strong>
        </div>
      </div>
      <button class="btn-node-toggle ${acc.online ? "crash" : "recover"}" data-node="${acc.node_id}" data-online="${!acc.online}">
        ${acc.online ? "Simulate Node Crash" : "Recover Node"}
      </button>
    `;
    stateEls.acceptorsGrid.appendChild(card);
  });

  document.querySelectorAll(".btn-node-toggle").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nodeId = btn.getAttribute("data-node");
      const online = btn.getAttribute("data-online") === "true";
      try {
        const res = await apiRequest("/api/node/toggle", "POST", { node_id: nodeId, online });
        renderState(res.result);
        setFeedback(`${nodeId} is now ${online ? "ONLINE" : "OFFLINE"}.`);
      } catch (err) {
        setFeedback(err.message, true);
      }
    });
  });
}

function renderMetrics(metrics) {
  document.getElementById("m-total").textContent = metrics.total_acceptors;
  document.getElementById("m-active").textContent = `${metrics.active_acceptors} / ${metrics.total_acceptors}`;
  document.getElementById("m-quorum").textContent = metrics.required_quorum;
  document.getElementById("m-promises").textContent = metrics.promises_received;
  document.getElementById("m-accepts").textContent = metrics.acceptances_received;
  document.getElementById("m-latency").textContent = `${metrics.consensus_latency_ms.toFixed(3)} ms`;
  document.getElementById("m-messages").textContent = metrics.messages_exchanged;
  document.getElementById("m-blocks").textContent = metrics.committed_blocks;
  document.getElementById("m-status").textContent = metrics.consensus_status;
}

function renderBlockchain(blocks) {
  stateEls.chainTrack.innerHTML = "";
  blocks.forEach((blk, idx) => {
    if (idx > 0) {
      const arrow = document.createElement("div");
      arrow.className = "block-link-arrow";
      arrow.textContent = "→";
      stateEls.chainTrack.appendChild(arrow);
    }
    const card = document.createElement("div");
    card.className = `block-card ${blk.index === 0 ? "genesis" : ""}`;
    card.innerHTML = `
      <div class="block-head">
        <span>Block #${blk.index}</span>
        <span class="status-pill ${blk.index === 0 ? "warn" : "online"}">${blk.consensus_status}</span>
      </div>
      <div class="block-field"><strong>Tx:</strong> ${escapeHtml(blk.transaction_data)}</div>
      <div class="block-field"><strong>Proposal #:</strong> ${blk.proposal_number}</div>
      <div class="block-field"><strong>Time:</strong> ${blk.timestamp}</div>
      <div class="block-field"><strong>Prev Hash:</strong> <span class="hash-mono">${blk.previous_hash.slice(0, 16)}…</span></div>
      <div class="block-field"><strong>Block Hash:</strong> <span class="hash-mono">${blk.current_hash.slice(0, 16)}…</span></div>
    `;
    stateEls.chainTrack.appendChild(card);
  });
}

function renderLogs(logs) {
  stateEls.logsList.innerHTML = "";
  stateEls.logCount.textContent = `${logs.length} events`;
  logs.forEach((entry) => {
    const div = document.createElement("div");
    div.className = `log-entry tag-${entry.tag}`;
    div.textContent = `[${entry.tag}] ${entry.message}`;
    stateEls.logsList.appendChild(div);
  });
  stateEls.logsList.scrollTop = stateEls.logsList.scrollHeight;
}

function getCenterInStage(el, stageRect) {
  const r = el.getBoundingClientRect();
  return {
    x: r.left - stageRect.left + r.width / 2,
    y: r.top - stageRect.top + r.height / 2,
  };
}

function renderNetworkSvg(animations) {
  const svg = stateEls.svg;
  const stageRect = stateEls.stage.getBoundingClientRect();
  if (stageRect.width === 0 || stageRect.height === 0) return;

  svg.setAttribute("viewBox", `0 0 ${stageRect.width} ${stageRect.height}`);
  svg.innerHTML = "";

  const p1El = document.getElementById("card-proposer-1");
  const p2El = document.getElementById("card-proposer-2");
  const l1El = document.getElementById("card-learner-1");
  const nodeCoords = {
    "proposer-1": getCenterInStage(p1El, stageRect),
    "learner-1": getCenterInStage(l1El, stageRect),
  };
  if (p2El && !p2El.classList.contains("hidden")) {
    nodeCoords["proposer-2"] = getCenterInStage(p2El, stageRect);
  }
  for (let i = 1; i <= 5; i++) {
    const el = document.getElementById(`card-acceptor-${i}`);
    if (el) nodeCoords[`acceptor-${i}`] = getCenterInStage(el, stageRect);
  }

  // Static topology lines
  for (let i = 1; i <= 5; i++) {
    const a = nodeCoords[`acceptor-${i}`];
    if (!a) continue;
    drawLine(svg, nodeCoords["proposer-1"], a, "#cbd5e1", 1.5, "4 4");
    drawLine(svg, a, nodeCoords["learner-1"], "#cbd5e1", 1.5, "4 4");
    if (nodeCoords["proposer-2"]) {
      drawLine(svg, nodeCoords["proposer-2"], a, "#fde68a", 1.5, "4 4");
    }
  }

  // Animated message packets for the current step
  (animations || []).forEach((pkt, idx) => {
    const src = nodeCoords[pkt.from];
    const dst = nodeCoords[pkt.to];
    if (!src || !dst) return;

    const color =
      pkt.status === "err" || pkt.status === "drop"
        ? "#dc2626"
        : pkt.status === "ok"
        ? "#16a34a"
        : "#2563eb";

    drawLine(svg, src, dst, color, 2.2, pkt.status === "drop" ? "3 5" : "");

    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("r", "6");
    circle.setAttribute("fill", color);

    const animX = document.createElementNS("http://www.w3.org/2000/svg", "animate");
    animX.setAttribute("attributeName", "cx");
    animX.setAttribute("from", String(src.x));
    animX.setAttribute("to", String(dst.x));
    animX.setAttribute("dur", "0.9s");
    animX.setAttribute("begin", `${(idx % 5) * 0.06}s`);
    animX.setAttribute("fill", "freeze");

    const animY = document.createElementNS("http://www.w3.org/2000/svg", "animate");
    animY.setAttribute("attributeName", "cy");
    animY.setAttribute("from", String(src.y));
    animY.setAttribute("to", String(dst.y));
    animY.setAttribute("dur", "0.9s");
    animY.setAttribute("begin", `${(idx % 5) * 0.06}s`);
    animY.setAttribute("fill", "freeze");

    circle.appendChild(animX);
    circle.appendChild(animY);
    svg.appendChild(circle);
  });
}

function drawLine(svg, p1, p2, stroke, width, dash) {
  const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
  line.setAttribute("x1", String(p1.x));
  line.setAttribute("y1", String(p1.y));
  line.setAttribute("x2", String(p2.x));
  line.setAttribute("y2", String(p2.y));
  line.setAttribute("stroke", stroke);
  line.setAttribute("stroke-width", String(width));
  if (dash) line.setAttribute("stroke-dasharray", dash);
  svg.appendChild(line);
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function renderState(data) {
  if (!data) return;
  stateEls.headerHeight.textContent = `Next Block Height: #${data.blockchain.length}`;
  stateEls.headerChain.textContent = `Chain Integrity: ${data.chain_valid ? "Valid" : "Invalid"}`;
  stateEls.activeScenario.textContent = data.active_scenario || "Custom Interactive Mode";
  stateEls.proposalNum.textContent = data.current_instance
    ? `#${data.current_instance.proposal_number}`
    : "—";
  stateEls.phasePill.textContent = data.phase;
  stateEls.phaseExp.textContent = data.phase_explanation;

  renderStepper(data.phase);
  renderProposersAndLearner(data);
  renderAcceptors(data.acceptors);
  renderMetrics(data.metrics);
  renderBlockchain(data.blockchain);
  renderLogs(data.event_logs);

  requestAnimationFrame(() => renderNetworkSvg(data.last_animations));
}

// Event Listeners
document.getElementById("btn-start").addEventListener("click", async () => {
  try {
    const res = await apiRequest("/api/propose", "POST", { value: stateEls.txInput.value });
    renderState(res.result);
    setFeedback("Phase 1 (Prepare) sent! Click 'Next Step' to advance to Promise.");
  } catch (err) {
    setFeedback(err.message, true);
  }
});

document.getElementById("btn-step").addEventListener("click", async () => {
  try {
    const res = await apiRequest("/api/step", "POST", {});
    renderState(res.result);
    setFeedback(`Advanced to phase: ${res.result.phase}`);
  } catch (err) {
    if (err.state) renderState(err.state);
    setFeedback(err.message, true);
  }
});

document.getElementById("btn-auto").addEventListener("click", async () => {
  try {
    const res = await apiRequest("/api/auto-run", "POST", { value: stateEls.txInput.value });
    renderState(res.result);
    setFeedback(`Consensus finished: ${res.result.metrics.consensus_status}`);
  } catch (err) {
    if (err.state) renderState(err.state);
    setFeedback(err.message, true);
  }
});

document.getElementById("btn-reset").addEventListener("click", async () => {
  try {
    const res = await apiRequest("/api/reset", "POST", {});
    renderState(res.result);
    setFeedback("Simulation reset to Genesis Block #0.");
  } catch (err) {
    setFeedback(err.message, true);
  }
});

document.querySelectorAll(".btn-scenario").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const id = Number(btn.getAttribute("data-scenario"));
    try {
      const res = await apiRequest("/api/scenario", "POST", { scenario_id: id });
      renderState(res.result);
      setFeedback(`Ran ${res.result.active_scenario}`);
    } catch (err) {
      setFeedback(err.message, true);
    }
  });
});

window.addEventListener("resize", async () => {
  try {
    const res = await apiRequest("/api/state");
    renderNetworkSvg(res.result.last_animations);
  } catch (_) {}
});

// Initial load
apiRequest("/api/state").then((res) => renderState(res.result)).catch((e) => setFeedback(e.message, true));
