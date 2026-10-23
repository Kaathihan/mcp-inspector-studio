(() => {
  const state = {
    sessions: [],
    activeSessionId: null,
    activeSession: null,
    events: [],
    graph: { nodes: [], edges: [] },
    selectedEventId: null,
    selectedEvent: null,
  };

  const els = {
    dbBadge: document.getElementById("db-badge"),
    kpiEvents: document.getElementById("kpi-events"),
    kpiTools: document.getElementById("kpi-tools"),
    kpiTokens: document.getElementById("kpi-tokens"),
    kpiDuration: document.getElementById("kpi-duration"),
    kpiErrors: document.getElementById("kpi-errors"),
    sessionCount: document.getElementById("session-count"),
    sessionList: document.getElementById("session-list"),
    filterMethod: document.getElementById("filter-method"),
    filterErrors: document.getElementById("filter-errors"),
    activeSessionCmd: document.getElementById("active-session-cmd"),
    waterfallBody: document.getElementById("waterfall-body"),
    emptyEvents: document.getElementById("empty-events"),
    graphSvg: document.getElementById("execution-graph"),
    inspectorTitle: document.getElementById("inspector-title"),
    inspectorStatus: document.getElementById("inspector-status"),
    inspectorEmpty: document.getElementById("inspector-empty"),
    inspectorBody: document.getElementById("inspector-body"),
    inspectorMeta: document.getElementById("inspector-meta"),
    paramsEditor: document.getElementById("params-editor"),
    paramsError: document.getElementById("params-error"),
    customCmdInput: document.getElementById("custom-cmd-input"),
    btnReplay: document.getElementById("btn-replay"),
    replayResult: document.getElementById("replay-result"),
    replayBadge: document.getElementById("replay-badge"),
    replayLatency: document.getElementById("replay-latency"),
    replayErrorBox: document.getElementById("replay-error-box"),
    diffViewer: document.getElementById("diff-viewer"),
    rawRequest: document.getElementById("raw-request"),
    rawResponse: document.getElementById("raw-response"),
    historyList: document.getElementById("history-list"),
  };

  async function api(path, options = {}) {
    const resp = await fetch(path, options);
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || `HTTP ${resp.status}`);
    }
    return data;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  async function loadHealth() {
    const data = await api("/api/health");
    els.dbBadge.textContent = `db: ${data.db_path}`;
  }

  async function loadSessions(keepSelection = true) {
    const data = await api("/api/sessions");
    state.sessions = data.sessions || [];
    els.sessionCount.textContent = String(state.sessions.length);
    renderSessionList();

    if (state.sessions.length === 0) {
      state.activeSessionId = null;
      state.activeSession = null;
      state.events = [];
      state.graph = { nodes: [], edges: [] };
      renderKpis(null);
      renderWaterfall();
      renderGraph();
      return;
    }

    const exists = state.sessions.some((s) => s.id === state.activeSessionId);
    if (!keepSelection || !exists) {
      state.activeSessionId = state.sessions[0].id;
    }
    await loadSessionDetail(state.activeSessionId);
  }

  async function loadSessionDetail(sessionId) {
    if (!sessionId) return;
    state.activeSessionId = sessionId;
    renderSessionList();

    const params = new URLSearchParams();
    if (els.filterMethod.value) params.set("method", els.filterMethod.value);
    if (els.filterErrors.checked) params.set("errors_only", "1");
    const qs = params.toString() ? `?${params.toString()}` : "";

    const data = await api(`/api/sessions/${encodeURIComponent(sessionId)}${qs}`);
    state.activeSession = data.session;
    state.events = data.events || [];
    state.graph = data.graph || { nodes: [], edges: [] };

    els.activeSessionCmd.textContent = (data.session.command || []).join(" ");
    renderKpis(data.session);
    renderWaterfall();
    renderGraph();

    if (state.events.length > 0) {
      const stillPresent = state.events.some((e) => e.id === state.selectedEventId);
      if (!stillPresent) {
        const firstTool = state.events.find((e) => e.method === "tools/call") || state.events[0];
        await selectEvent(firstTool.id);
      }
    } else {
      clearInspector();
    }
  }

  function renderKpis(session) {
    if (!session) {
      els.kpiEvents.textContent = "0";
      els.kpiTools.textContent = "0";
      els.kpiTokens.textContent = "0";
      els.kpiDuration.textContent = "0 ms";
      els.kpiErrors.textContent = "0";
      return;
    }
    els.kpiEvents.textContent = String(session.event_count);
    els.kpiTools.textContent = String(session.tool_call_count);
    els.kpiTokens.textContent = String(session.total_tokens);
    els.kpiDuration.textContent = `${session.duration_ms.toFixed(1)} ms`;
    els.kpiErrors.textContent = String(session.error_count);
    els.kpiErrors.style.color = session.error_count > 0 ? "var(--red)" : "var(--green)";
  }

  function renderSessionList() {
    if (state.sessions.length === 0) {
      els.sessionList.innerHTML =
        '<div class="empty-state">No trace sessions in DB.<br/>Click <b>Seed Demo</b> above.</div>';
      return;
    }
    els.sessionList.innerHTML = state.sessions
      .map((s) => {
        const activeCls = s.id === state.activeSessionId ? "active" : "";
        const errBadge =
          s.error_count > 0
            ? `<span class="badge badge-err">${s.error_count} err</span>`
            : `<span class="badge badge-ok">ok</span>`;
        return `
          <div class="session-card ${activeCls}" data-session-id="${escapeHtml(s.id)}">
            <div class="session-card-top">
              <span class="session-id">${escapeHtml(s.id)}</span>
              ${errBadge}
            </div>
            <div class="session-meta">
              <span>${s.event_count} events · ${s.total_tokens} tok</span>
              <span>${s.duration_ms.toFixed(0)} ms</span>
            </div>
          </div>
        `;
      })
      .join("");

    els.sessionList.querySelectorAll(".session-card").forEach((card) => {
      card.addEventListener("click", () => {
        const sid = card.getAttribute("data-session-id");
        loadSessionDetail(sid);
      });
    });
  }

  function methodBarClass(ev) {
    if (ev.is_error) return "bar-error";
    if (ev.method === "tools/call") return "bar-tool";
    if (ev.method === "resources/read") return "bar-resource";
    return "bar-init";
  }

  function renderWaterfall() {
    if (state.events.length === 0) {
      els.waterfallBody.innerHTML = "";
      els.emptyEvents.classList.remove("hidden");
      return;
    }
    els.emptyEvents.classList.add("hidden");

    const maxEnd = Math.max(
      1,
      ...state.events.map((e) => Number(e.offset_ms || 0) + Number(e.latency_ms || 0))
    );

    els.waterfallBody.innerHTML = state.events
      .map((ev) => {
        const leftPct = Math.min(96, (Number(ev.offset_ms || 0) / maxEnd) * 100);
        const widthPct = Math.max(2, (Number(ev.latency_ms || 0) / maxEnd) * 100);
        const selectedCls = ev.id === state.selectedEventId ? "selected" : "";
        const statusBadge = ev.is_error
          ? '<span class="badge badge-err">ERR</span>'
          : '<span class="badge badge-ok">OK</span>';
        const target = ev.target ? escapeHtml(ev.target) : '<span style="color:var(--text-muted)">—</span>';

        return `
          <tr class="${selectedCls}" data-event-id="${ev.id}">
            <td class="num">${ev.seq}</td>
            <td><code>${escapeHtml(ev.method)}</code></td>
            <td>${target}</td>
            <td>
              <div class="waterfall-track" title="offset ${ev.offset_ms}ms, latency ${ev.latency_ms}ms">
                <div class="waterfall-bar ${methodBarClass(ev)}" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%"></div>
              </div>
            </td>
            <td class="num">${ev.latency_ms.toFixed(1)} ms</td>
            <td class="num">${ev.estimated_tokens}</td>
            <td>${statusBadge}</td>
          </tr>
        `;
      })
      .join("");

    els.waterfallBody.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        const eid = Number(tr.getAttribute("data-event-id"));
        selectEvent(eid);
      });
    });
  }

  function renderGraph() {
    const svg = els.graphSvg;
    const nodes = state.graph.nodes || [];
    const edges = state.graph.edges || [];

    if (nodes.length === 0) {
      svg.setAttribute("width", "400");
      svg.setAttribute("height", "160");
      svg.innerHTML =
        '<text x="20" y="40" fill="#8ea0b8" font-size="13">No execution graph nodes.</text>';
      return;
    }

    const colW = 190;
    const rowH = 110;
    const nodeW = 152;
    const nodeH = 62;
    const padX = 28;
    const padY = 34;

    const maxDepth = Math.max(...nodes.map((n) => n.depth));
    const maxLane = Math.max(...nodes.map((n) => n.lane));
    const width = Math.max(600, padX * 2 + (maxDepth + 1) * colW);
    const height = Math.max(240, padY * 2 + (maxLane + 1) * rowH);

    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(height));

    const pos = new Map();
    nodes.forEach((n) => {
      pos.set(n.id, {
        x: padX + n.depth * colW,
        y: padY + n.lane * rowH,
      });
    });

    const strokeByKind = {
      init: "#64748b",
      tool: "#38bdf8",
      resource: "#a78bfa",
      meta: "#64748b",
    };

    const edgeMarkup = edges
      .map((e) => {
        const a = pos.get(e.source);
        const b = pos.get(e.target);
        if (!a || !b) return "";
        const x1 = a.x + nodeW;
        const y1 = a.y + nodeH / 2;
        const x2 = b.x;
        const y2 = b.y + nodeH / 2;
        const cx = (x1 + x2) / 2;
        const color = e.kind === "retry" || e.kind === "recover" ? "#fbbf24" : "#334155";
        const dash = e.kind === "retry" || e.kind === "recover" ? 'stroke-dasharray="5,4"' : "";
        return `<path d="M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}" fill="none" stroke="${color}" stroke-width="2" ${dash} />`;
      })
      .join("");

    const nodeMarkup = nodes
      .map((n) => {
        const p = pos.get(n.id);
        const isErr = n.status === "error";
        const isSel = n.event_id === state.selectedEventId;
        const border = isErr ? "#f87171" : strokeByKind[n.kind] || "#38bdf8";
        const sw = isSel ? 3 : 1.5;
        const fill = isSel ? "#172c47" : "#151e2e";
        const title = escapeHtml(n.label.length > 18 ? n.label.slice(0, 17) + "…" : n.label);

        return `
          <g class="graph-node" data-event-id="${n.event_id}" transform="translate(${p.x}, ${p.y})">
            <rect width="${nodeW}" height="${nodeH}" rx="8" fill="${fill}" stroke="${border}" stroke-width="${sw}" />
            <text x="10" y="20" fill="#e5edf7" font-size="12" font-weight="600" font-family="ui-monospace, monospace">#${n.seq} ${title}</text>
            <text x="10" y="37" fill="#8ea0b8" font-size="10.5">${escapeHtml(n.method)}</text>
            <text x="10" y="52" fill="${isErr ? "#f87171" : "#34d399"}" font-size="10.5" font-family="ui-monospace, monospace">${n.latency_ms.toFixed(1)}ms · ${n.estimated_tokens} tok</text>
          </g>
        `;
      })
      .join("");

    svg.innerHTML = edgeMarkup + nodeMarkup;
    svg.querySelectorAll(".graph-node").forEach((g) => {
      g.addEventListener("click", () => {
        const eid = Number(g.getAttribute("data-event-id"));
        selectEvent(eid);
      });
    });
  }

  function clearInspector() {
    state.selectedEventId = null;
    state.selectedEvent = null;
    els.inspectorTitle.textContent = "Select an event";
    els.inspectorStatus.textContent = "-";
    els.inspectorStatus.className = "badge badge-muted";
    els.inspectorEmpty.classList.remove("hidden");
    els.inspectorBody.classList.add("hidden");
  }

  async function selectEvent(eventId) {
    state.selectedEventId = eventId;
    renderWaterfall();
    renderGraph();

    const data = await api(`/api/events/${eventId}`);
    const ev = data.event;
    state.selectedEvent = ev;

    els.inspectorEmpty.classList.add("hidden");
    els.inspectorBody.classList.remove("hidden");

    const titleTarget = ev.target ? ` · ${ev.target}` : "";
    els.inspectorTitle.textContent = `#${ev.seq} ${ev.method}${titleTarget}`;
    els.inspectorStatus.textContent = ev.is_error ? "ERROR" : "OK";
    els.inspectorStatus.className = ev.is_error ? "badge badge-err" : "badge badge-ok";

    els.inspectorMeta.innerHTML = `
      <span>latency: ${ev.latency_ms}ms</span>
      <span>tokens: ${ev.estimated_tokens}</span>
      <span>req: ${ev.request_bytes}B</span>
      <span>resp: ${ev.response_bytes}B</span>
    `;

    const params = ev.request && ev.request.params ? ev.request.params : {};
    els.paramsEditor.value = JSON.stringify(params, null, 2);
    els.paramsError.classList.add("hidden");

    const replayable = ["tools/call", "resources/read", "tools/list", "resources/list"].includes(ev.method);
    els.btnReplay.disabled = !replayable;
    els.replayResult.classList.add("hidden");

    els.rawRequest.textContent = JSON.stringify(ev.request, null, 2);
    els.rawResponse.textContent = JSON.stringify(ev.response, null, 2);
    renderHistory(data.replays || []);
  }

  function renderHistory(replays) {
    if (replays.length === 0) {
      els.historyList.innerHTML = '<div class="empty-state">No replays recorded for this event yet.</div>';
      return;
    }
    els.historyList.innerHTML = replays
      .map((r) => {
        const badge = r.error
          ? '<span class="badge badge-err">ERROR</span>'
          : r.matched
          ? '<span class="badge badge-ok">MATCHED</span>'
          : '<span class="badge badge-warn">DIFF</span>';
        return `
          <div class="history-item">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
              ${badge}
              <span style="font-family:var(--mono);color:var(--text-muted)">${r.latency_ms.toFixed(1)} ms</span>
            </div>
            <div style="color:var(--text-muted);font-family:var(--mono);font-size:11px;">
              cmd: ${escapeHtml((r.server_command || []).join(" "))}
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderDiff(diff) {
    const rows = diff.side_by_side || [];
    if (rows.length === 0) {
      els.diffViewer.innerHTML = '<div class="empty-state">Empty response</div>';
      return;
    }
    els.diffViewer.innerHTML = rows
      .map((row) => {
        const cls = `diff-${row.type}`;
        return `
          <div class="diff-row ${cls}">
            <span class="diff-ln">${row.left_num ?? ""}</span>
            <span class="diff-cell diff-left">${escapeHtml(row.left_text)}</span>
            <span class="diff-ln">${row.right_num ?? ""}</span>
            <span class="diff-cell diff-right">${escapeHtml(row.right_text)}</span>
          </div>
        `;
      })
      .join("");
  }

  async function handleReplay() {
    if (!state.selectedEvent) return;
    els.paramsError.classList.add("hidden");

    let parsedParams;
    try {
      parsedParams = JSON.parse(els.paramsEditor.value || "{}");
    } catch (err) {
      els.paramsError.textContent = `Invalid JSON: ${err.message}`;
      els.paramsError.classList.remove("hidden");
      return;
    }

    const mode = document.querySelector('input[name="server-mode"]:checked').value;
    let serverCommand = null;
    if (mode === "custom") {
      const rawCmd = els.customCmdInput.value.trim();
      if (!rawCmd) {
        els.paramsError.textContent = "Enter a custom stdio command or switch to Built-in Mock.";
        els.paramsError.classList.remove("hidden");
        return;
      }
      serverCommand = rawCmd.split(/\s+/);
    }

    els.btnReplay.disabled = true;
    els.btnReplay.textContent = "Replaying...";
    try {
      const res = await api(`/api/events/${state.selectedEvent.id}/replay`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          params: parsedParams,
          use_mock: mode === "mock",
          server_command: serverCommand,
        }),
      });

      els.replayResult.classList.remove("hidden");
      els.replayLatency.textContent = `${res.latency_ms.toFixed(1)} ms`;
      if (res.error) {
        els.replayBadge.textContent = "ERROR";
        els.replayBadge.className = "badge badge-err";
        els.replayErrorBox.textContent = res.error;
        els.replayErrorBox.classList.remove("hidden");
      } else {
        els.replayErrorBox.classList.add("hidden");
        if (res.matched) {
          els.replayBadge.textContent = "MATCHED";
          els.replayBadge.className = "badge badge-ok";
        } else {
          els.replayBadge.textContent = "DIFF DETECTED";
          els.replayBadge.className = "badge badge-warn";
        }
      }
      renderDiff(res.diff);

      const refreshed = await api(`/api/events/${state.selectedEvent.id}`);
      renderHistory(refreshed.replays || []);
    } catch (err) {
      els.paramsError.textContent = err.message;
      els.paramsError.classList.remove("hidden");
    } finally {
      els.btnReplay.disabled = false;
      els.btnReplay.textContent = "Replay Step";
    }
  }

  // Event bindings
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`view-${btn.dataset.view}`).classList.add("active");
    });
  });

  document.querySelectorAll(".subtab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".subtab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`subtab-${btn.dataset.subtab}`).classList.add("active");
    });
  });

  document.querySelectorAll('input[name="server-mode"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      if (radio.value === "custom" && radio.checked) {
        els.customCmdInput.classList.remove("hidden");
      } else if (radio.value === "mock" && radio.checked) {
        els.customCmdInput.classList.add("hidden");
      }
    });
  });

  document.getElementById("btn-format-params").addEventListener("click", () => {
    try {
      const obj = JSON.parse(els.paramsEditor.value || "{}");
      els.paramsEditor.value = JSON.stringify(obj, null, 2);
      els.paramsError.classList.add("hidden");
    } catch (err) {
      els.paramsError.textContent = `Invalid JSON: ${err.message}`;
      els.paramsError.classList.remove("hidden");
    }
  });

  document.getElementById("btn-reset-params").addEventListener("click", () => {
    if (!state.selectedEvent) return;
    const params =
      state.selectedEvent.request && state.selectedEvent.request.params
        ? state.selectedEvent.request.params
        : {};
    els.paramsEditor.value = JSON.stringify(params, null, 2);
    els.paramsError.classList.add("hidden");
  });

  els.btnReplay.addEventListener("click", handleReplay);
  els.filterMethod.addEventListener("change", () => loadSessionDetail(state.activeSessionId));
  els.filterErrors.addEventListener("change", () => loadSessionDetail(state.activeSessionId));

  document.getElementById("btn-refresh").addEventListener("click", () => loadSessions(true));
  document.getElementById("btn-seed-demo").addEventListener("click", async () => {
    await api("/api/demo/seed", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reset: false }),
    });
    await loadSessions(false);
  });

  // Initial load
  loadHealth()
    .then(() => loadSessions(false))
    .catch((err) => {
      console.error("Failed to initialize MCP Inspector Studio:", err);
    });
})();
