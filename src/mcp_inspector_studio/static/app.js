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

  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "className") {
        node.className = v;
      } else if (k === "textContent") {
        node.textContent = v;
      } else if (k === "style" && typeof v === "string") {
        node.setAttribute("style", v);
      } else if (k === "dataset" && typeof v === "object") {
        for (const [dk, dv] of Object.entries(v)) {
          node.dataset[dk] = dv;
        }
      } else if (k.startsWith("on") && typeof v === "function") {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else {
        node.setAttribute(k, String(v));
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      if (typeof child === "string" || typeof child === "number") {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    }
    return node;
  }

  function svgEl(tag, attrs = {}, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on") && typeof v === "function") {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else {
        node.setAttribute(k, String(v));
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      if (typeof child === "string" || typeof child === "number") {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    }
    return node;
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
      els.sessionList.replaceChildren(
        el(
          "div",
          { className: "empty-state" },
          "No trace sessions in DB.",
          el("br"),
          "Click ",
          el("b", {}, "Seed Demo"),
          " above."
        )
      );
      return;
    }
    els.sessionList.replaceChildren(
      ...state.sessions.map((s) => {
        const activeCls = s.id === state.activeSessionId ? "active" : "";
        const errBadge =
          s.error_count > 0
            ? el("span", { className: "badge badge-err" }, `${s.error_count} err`)
            : el("span", { className: "badge badge-ok" }, "ok");
        return el(
          "div",
          {
            className: `session-card ${activeCls}`.trim(),
            dataset: { sessionId: s.id },
            onClick: () => loadSessionDetail(s.id),
          },
          el(
            "div",
            { className: "session-card-top" },
            el("span", { className: "session-id" }, s.id),
            errBadge
          ),
          el(
            "div",
            { className: "session-meta" },
            el("span", {}, `${s.event_count} events \u00b7 ${s.total_tokens} tok`),
            el("span", {}, `${s.duration_ms.toFixed(0)} ms`)
          )
        );
      })
    );
  }

  function methodBarClass(ev) {
    if (ev.is_error) return "bar-error";
    if (ev.method === "tools/call") return "bar-tool";
    if (ev.method === "resources/read") return "bar-resource";
    return "bar-init";
  }

  function renderWaterfall() {
    if (state.events.length === 0) {
      els.waterfallBody.replaceChildren();
      els.emptyEvents.classList.remove("hidden");
      return;
    }
    els.emptyEvents.classList.add("hidden");

    const maxEnd = Math.max(
      1,
      ...state.events.map((e) => Number(e.offset_ms || 0) + Number(e.latency_ms || 0))
    );

    els.waterfallBody.replaceChildren(
      ...state.events.map((ev) => {
        const leftPct = Math.min(96, (Number(ev.offset_ms || 0) / maxEnd) * 100);
        const widthPct = Math.max(2, (Number(ev.latency_ms || 0) / maxEnd) * 100);
        const selectedCls = ev.id === state.selectedEventId ? "selected" : "";
        const statusBadge = ev.is_error
          ? el("span", { className: "badge badge-err" }, "ERR")
          : el("span", { className: "badge badge-ok" }, "OK");
        const targetNode = ev.target
          ? ev.target
          : el("span", { style: "color:var(--text-muted)" }, "\u2014");

        return el(
          "tr",
          {
            className: selectedCls,
            dataset: { eventId: String(ev.id) },
            onClick: () => selectEvent(Number(ev.id)),
          },
          el("td", { className: "num" }, String(ev.seq)),
          el("td", {}, el("code", {}, ev.method)),
          el("td", {}, targetNode),
          el(
            "td",
            {},
            el(
              "div",
              {
                className: "waterfall-track",
                title: `offset ${ev.offset_ms}ms, latency ${ev.latency_ms}ms`,
              },
              el("div", {
                className: `waterfall-bar ${methodBarClass(ev)}`,
                style: `left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%`,
              })
            )
          ),
          el("td", { className: "num" }, `${ev.latency_ms.toFixed(1)} ms`),
          el("td", { className: "num" }, String(ev.estimated_tokens)),
          el("td", {}, statusBadge)
        );
      })
    );
  }

  function renderGraph() {
    const svg = els.graphSvg;
    const nodes = state.graph.nodes || [];
    const edges = state.graph.edges || [];

    if (nodes.length === 0) {
      svg.setAttribute("width", "400");
      svg.setAttribute("height", "160");
      svg.replaceChildren(
        svgEl(
          "text",
          { x: "20", y: "40", fill: "#8ea0b8", "font-size": "13" },
          "No execution graph nodes."
        )
      );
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

    const edgeEls = edges
      .map((e) => {
        const a = pos.get(e.source);
        const b = pos.get(e.target);
        if (!a || !b) return null;
        const x1 = a.x + nodeW;
        const y1 = a.y + nodeH / 2;
        const x2 = b.x;
        const y2 = b.y + nodeH / 2;
        const cx = (x1 + x2) / 2;
        const color = e.kind === "retry" || e.kind === "recover" ? "#fbbf24" : "#334155";
        const attrs = {
          d: `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`,
          fill: "none",
          stroke: color,
          "stroke-width": "2",
        };
        if (e.kind === "retry" || e.kind === "recover") {
          attrs["stroke-dasharray"] = "5,4";
        }
        return svgEl("path", attrs);
      })
      .filter(Boolean);

    const nodeEls = nodes.map((n) => {
      const p = pos.get(n.id);
      const isErr = n.status === "error";
      const isSel = n.event_id === state.selectedEventId;
      const border = isErr ? "#f87171" : strokeByKind[n.kind] || "#38bdf8";
      const sw = isSel ? 3 : 1.5;
      const fill = isSel ? "#172c47" : "#151e2e";
      const title = n.label.length > 18 ? n.label.slice(0, 17) + "\u2026" : n.label;

      return svgEl(
        "g",
        {
          class: "graph-node",
          "data-event-id": String(n.event_id),
          transform: `translate(${p.x}, ${p.y})`,
          onClick: () => selectEvent(Number(n.event_id)),
        },
        svgEl("rect", {
          width: String(nodeW),
          height: String(nodeH),
          rx: "8",
          fill,
          stroke: border,
          "stroke-width": String(sw),
        }),
        svgEl(
          "text",
          {
            x: "10",
            y: "20",
            fill: "#e5edf7",
            "font-size": "12",
            "font-weight": "600",
            "font-family": "ui-monospace, monospace",
          },
          `#${n.seq} ${title}`
        ),
        svgEl(
          "text",
          {
            x: "10",
            y: "37",
            fill: "#8ea0b8",
            "font-size": "10.5",
          },
          n.method
        ),
        svgEl(
          "text",
          {
            x: "10",
            y: "52",
            fill: isErr ? "#f87171" : "#34d399",
            "font-size": "10.5",
            "font-family": "ui-monospace, monospace",
          },
          `${n.latency_ms.toFixed(1)}ms \u00b7 ${n.estimated_tokens} tok`
        )
      );
    });

    svg.replaceChildren(...edgeEls, ...nodeEls);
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

    els.inspectorMeta.replaceChildren(
      el("span", {}, `latency: ${ev.latency_ms}ms`),
      el("span", {}, `tokens: ${ev.estimated_tokens}`),
      el("span", {}, `req: ${ev.request_bytes}B`),
      el("span", {}, `resp: ${ev.response_bytes}B`)
    );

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
      els.historyList.replaceChildren(
        el("div", { className: "empty-state" }, "No replays recorded for this event yet.")
      );
      return;
    }
    els.historyList.replaceChildren(
      ...replays.map((r) => {
        const badge = r.error
          ? el("span", { className: "badge badge-err" }, "ERROR")
          : r.matched
          ? el("span", { className: "badge badge-ok" }, "MATCHED")
          : el("span", { className: "badge badge-warn" }, "DIFF");
        return el(
          "div",
          { className: "history-item" },
          el(
            "div",
            { style: "display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;" },
            badge,
            el(
              "span",
              { style: "font-family:var(--mono);color:var(--text-muted)" },
              `${r.latency_ms.toFixed(1)} ms`
            )
          ),
          el(
            "div",
            { style: "color:var(--text-muted);font-family:var(--mono);font-size:11px;" },
            `cmd: ${(r.server_command || []).join(" ")}`
          )
        );
      })
    );
  }

  function renderDiff(diff) {
    const rows = diff.side_by_side || [];
    if (rows.length === 0) {
      els.diffViewer.replaceChildren(el("div", { className: "empty-state" }, "Empty response"));
      return;
    }
    els.diffViewer.replaceChildren(
      ...rows.map((row) =>
        el(
          "div",
          { className: `diff-row diff-${row.type}` },
          el("span", { className: "diff-ln" }, row.left_num ?? ""),
          el("span", { className: "diff-cell diff-left" }, row.left_text ?? ""),
          el("span", { className: "diff-ln" }, row.right_num ?? ""),
          el("span", { className: "diff-cell diff-right" }, row.right_text ?? "")
        )
      )
    );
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
