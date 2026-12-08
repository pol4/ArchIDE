// R12: a dependency-free C4 renderer on <canvas> (Canvas 2D). It draws the same
// model the SVG view draws, but with richer "object cards" (kind icon, name,
// "technology · type", display line, status badge) and its own camera
// (pan/zoom) + hit-testing. It also exports a hidden, accessible DOM mirror so
// the graph stays testable and screen-reader friendly.
(function () {
  "use strict";

  const KIND_STYLE = {
    system:      { w: 190, h: 66, color: "#8b5cf6", icon: "\u25A3" },
    external:    { w: 190, h: 66, color: "#f59e0b", icon: "\u29C9", dashed: true },
    container:   { w: 176, h: 62, color: "#3b82f6", icon: "\u25A4" },
    component:   { w: 160, h: 58, color: "#10b981", icon: "\u25C8" },
    database:    { w: 108, h: 66, color: "#06b6d4", icon: "\u26C1" },
    person:      { w: 84,  h: 76, color: "#ec4899", icon: "\u2687" },
    interface:   { w: 150, h: 54, color: "#a855f7", icon: "\u2999" },
    deployment:  { w: 168, h: 58, color: "#0ea5e9", icon: "\u25A5" },
    process:     { w: 150, h: 54, color: "#22c55e", icon: "\u2699" },
    behavior:    { w: 150, h: 54, color: "#eab308", icon: "\u25C9" },
    quality:     { w: 150, h: 54, color: "#a3a3a3", icon: "\u25C6" },
    access:      { w: 150, h: 54, color: "#ef4444", icon: "\u26BF" },
  };
  const STATUS = { live: "#22c55e", future: "#eab308", deprecated: "#f97316", removed: "#9ca3af" };

  function kindOf(type) {
    return (window.C4_KIND && window.C4_KIND[type]) || "component";
  }

  const C4 = {
    canvas: null, ctx: null, mirror: null,
    nodes: [], edges: [], byId: new Map(),
    zoom: 1, panX: 0, panY: 0, selected: null, onSelect: null, onMove: null,
    onConnect: null, onConnectNew: null,
    _drag: null, _move: null, _connect: null, _built: false,

    init(canvas, mirror) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.mirror = mirror || null;
      if (!this._built) { this._bind(); this._built = true; }
      this._resize();
    },

    _bind() {
      const cv = this.canvas;
      cv.addEventListener("wheel", (e) => {
        e.preventDefault();
        const rect = cv.getBoundingClientRect();
        const mx = e.clientX - rect.left, my = e.clientY - rect.top;
        const before = this.toWorld(mx, my);
        this.zoom = Math.max(0.15, Math.min(4, this.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
        const after = this.toWorld(mx, my);
        this.panX += (after.x - before.x) * this.zoom;
        this.panY += (after.y - before.y) * this.zoom;
        this.draw();
      }, { passive: false });
      cv.addEventListener("mousedown", (e) => {
        const rect = cv.getBoundingClientRect();
        const node = this.nodeAt(e.clientX - rect.left, e.clientY - rect.top);
        if (node && e.altKey) {
          this._connect = { source: node, x: e.clientX - rect.left, y: e.clientY - rect.top };
        } else if (node) {
          const p = this.toWorld(e.clientX - rect.left, e.clientY - rect.top);
          this._move = { node, dx: p.x - node._x, dy: p.y - node._y, moved: false };
        } else {
          this._drag = { x: e.clientX, y: e.clientY, px: this.panX, py: this.panY, moved: false };
        }
      });
      window.addEventListener("mousemove", (e) => {
        if (this._connect) {
          const r = cv.getBoundingClientRect();
          this._connect.x = e.clientX - r.left; this._connect.y = e.clientY - r.top;
          this.draw();
          return;
        }
        if (this._move) {
          const rect = cv.getBoundingClientRect();
          const p = this.toWorld(e.clientX - rect.left, e.clientY - rect.top);
          this._move.node._x = p.x - this._move.dx;
          this._move.node._y = p.y - this._move.dy;
          this._move.moved = true;
          this.draw();
          return;
        }
        if (!this._drag) return;
        const dx = e.clientX - this._drag.x, dy = e.clientY - this._drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 3) this._drag.moved = true;
        this.panX = this._drag.px + dx;
        this.panY = this._drag.py + dy;
        this.draw();
      });
      window.addEventListener("mouseup", (e) => {
        if (this._connect) {
          const c = this._connect; this._connect = null;
          const r = cv.getBoundingClientRect();
          const world = this.toWorld(c.x, c.y);
          const target = this.nodeAt(c.x, c.y);
          if (target && target.id !== c.source.id) { if (this.onConnect) this.onConnect(c.source.id, target.id); }
          else if (this.onConnectNew) this.onConnectNew(c.source.id, world);
          this.draw();
          return;
        }
        if (this._move) {
          const mv = this._move; this._move = null;
          if (mv.moved) {
            if (this.onMove) this.onMove(mv.node.id, Math.round(mv.node._x), Math.round(mv.node._y));
          } else {
            this.selected = mv.node.id; this.draw();
            if (this.onSelect) this.onSelect(mv.node.id);
          }
          return;
        }
        if (!this._drag) return;
        const moved = this._drag.moved; this._drag = null;
        if (moved) return;
        const rect = cv.getBoundingClientRect();
        const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
        const node = this.nodeAt(sx, sy);
        if (!node && this.onEmptyClick) { this.onEmptyClick(this.toWorld(sx, sy)); return; }
        this.selected = node ? node.id : null;
        this.draw();
        if (this.onSelect) this.onSelect(this.selected);
      });
      cv.addEventListener("dblclick", (e) => {
        const rect = cv.getBoundingClientRect();
        const node = this.nodeAt(e.clientX - rect.left, e.clientY - rect.top);
        if (node && this.onOpen) this.onOpen(node.id);
      });
    },

    _resize() {
      const cv = this.canvas;
      const rect = cv.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const w = Math.max(1, Math.round(rect.width)), h = Math.max(1, Math.round(rect.height));
      if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this._w = w; this._h = h;
    },

    render(data) {
      this.onSelect = data.onSelect || this.onSelect;
      this.onMove = data.onMove || this.onMove;
      this.onOpen = data.onOpen || this.onOpen;
      this.onEmptyClick = data.onEmptyClick || this.onEmptyClick;
      this.onConnect = data.onConnect || this.onConnect;
      this.onConnectNew = data.onConnectNew || this.onConnectNew;
      this.mode = data.mode || this.mode || "view";
      this.tag = data.tag || "";
      this.focus = data.focus || null;
      const hidden = new Set(data.hidden || []);
      const positions = data.positions || {};
      this.nodes = (data.nodes || []).filter((n) => !hidden.has(n.id)).map((n) => ({ ...n }));
      const keep = new Set(this.nodes.map((n) => n.id));
      this.edges = (data.edges || []).filter((e) => keep.has(e.source) && keep.has(e.target))
        .map((e) => ({ ...e }));
      this.selected = data.selected || null;
      this.byId = new Map(this.nodes.map((n) => [n.id, n]));
      this._emphasis = this._computeEmphasis();
      this._layout();
      this.nodes.forEach((n) => { const p = positions[n.id]; if (p) { n._x = p.x; n._y = p.y; } });
      this._resize();
      this.fit();
      this.draw();
      this._mirror();
    },

    // R12 V3: the set of elements emphasised by the active view mode (others dim)
    _computeEmphasis() {
      if (this.mode === "dependencies") {
        if (!this.focus || !this.byId.has(this.focus)) return null;
        const set = new Set([this.focus]);
        this.edges.forEach((e) => {
          if (e.source === this.focus) set.add(e.target);
          if (e.target === this.focus) set.add(e.source);
        });
        return set;
      }
      if (this.mode === "tags") {
        if (!this.tag) return null;
        return new Set(this.nodes.filter((n) => (n.tags || []).includes(this.tag)).map((n) => n.id));
      }
      if (this.mode === "future") {
        return new Set(this.nodes.filter((n) => n.status === "future" || n.status === "deprecated")
          .map((n) => n.id));
      }
      return null;
    },

    emphasisCount() { return this._emphasis ? this._emphasis.size : this.nodes.length; },

    layout() {
      const out = {};
      this.nodes.forEach((n) => { out[n.id] = { x: Math.round(n._x), y: Math.round(n._y) }; });
      return out;
    },

    _layout() {
      const nodes = this.nodes;
      const cols = Math.max(1, Math.ceil(Math.sqrt(nodes.length)));
      const gapX = 230, gapY = 150, pad = 60;
      nodes.forEach((n, i) => {
        const style = KIND_STYLE[kindOf(n.type)];
        n._w = style.w; n._h = style.h;
        n._x = pad + (i % cols) * gapX;
        n._y = pad + Math.floor(i / cols) * gapY;
      });
    },

    _bounds() {
      let minX = 0, minY = 0, maxX = 1, maxY = 1;
      this.nodes.forEach((n) => {
        minX = Math.min(minX, n._x); minY = Math.min(minY, n._y);
        maxX = Math.max(maxX, n._x + n._w); maxY = Math.max(maxY, n._y + n._h);
      });
      return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY };
    },

    fit() {
      if (!this.nodes.length) { this.zoom = 1; this.panX = 0; this.panY = 0; this._origin = { x: 0, y: 0 }; return; }
      const b = this._bounds();
      const pad = 40;
      this.zoom = Math.min((this._w - pad) / b.w, (this._h - pad) / b.h, 1.5);
      this._origin = { x: b.minX, y: b.minY };
      this.panX = (pad / 2) - b.minX * this.zoom;
      this.panY = (pad / 2) - b.minY * this.zoom;
    },

    setZoom(z) { this.zoom = Math.max(0.05, Math.min(6, z)); this.draw(); },
    zoomBy(f) { this.setZoom(this.zoom * f); },

    toScreen(x, y) { return { x: x * this.zoom + this.panX, y: y * this.zoom + this.panY }; },
    toWorld(sx, sy) { return { x: (sx - this.panX) / this.zoom, y: (sy - this.panY) / this.zoom }; },

    nodeAt(sx, sy) {
      const p = this.toWorld(sx, sy);
      for (let i = this.nodes.length - 1; i >= 0; i--) {
        const n = this.nodes[i];
        if (p.x >= n._x && p.x <= n._x + n._w && p.y >= n._y && p.y <= n._y + n._h) return n;
      }
      return null;
    },

    // screen-space centre of a node (used by tests to click precisely)
    hitTest(nodeId) {
      const n = this.byId.get(nodeId);
      if (!n) return null;
      return this.toScreen(n._x + n._w / 2, n._y + n._h / 2);
    },

    _lod() {
      if (this.zoom < 0.18) return "dot";
      if (this.zoom < 0.4) return "compact";
      return "full";
    },

    draw() {
      const ctx = this.ctx;
      ctx.save();
      ctx.clearRect(0, 0, this._w, this._h);
      ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--bg") || "#0f1115";
      ctx.fillRect(0, 0, this._w, this._h);
      const lod = this._lod();
      const tl = this.toWorld(0, 0), br = this.toWorld(this._w, this._h);
      const m = 60;
      const vis = (n) => !(n._x + n._w < tl.x - m || n._x > br.x + m
        || n._y + n._h < tl.y - m || n._y > br.y + m);
      ctx.translate(this.panX, this.panY);
      ctx.scale(this.zoom, this.zoom);
      this._drawEdges(lod, vis);
      let drawn = 0;
      this.nodes.forEach((n) => {
        if (!vis(n)) return;
        drawn += 1;
        ctx.globalAlpha = this._emphasis && !this._emphasis.has(n.id) ? 0.22 : 1;
        this._drawNode(n, lod);
      });
      ctx.globalAlpha = 1;
      ctx.restore();
      this._drawn = drawn;
      if (this._connect) {
        const s = this._connect.source;
        const from = this.toScreen(s._x + s._w / 2, s._y + s._h / 2);
        ctx.strokeStyle = "#7dd3fc"; ctx.lineWidth = 1.6; ctx.setLineDash([5, 4]);
        ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.lineTo(this._connect.x, this._connect.y); ctx.stroke();
        ctx.setLineDash([]);
      }
    },

    _drawEdges(lod, vis) {
      const ctx = this.ctx;
      ctx.lineWidth = 1.4;
      this.edges.forEach((e, i) => {
        if (this.mode === "flows") e._flow = i + 1;
        const a = this.byId.get(e.source), b = this.byId.get(e.target);
        if (!a || !b) return;
        if (vis && !vis(a) && !vis(b)) return;
        const x1 = a._x + a._w / 2, y1 = a._y + a._h / 2;
        const x2 = b._x + b._w / 2, y2 = b._y + b._h / 2;
        ctx.strokeStyle = "rgba(150,160,180,0.7)";
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
        const ang = Math.atan2(y2 - y1, x2 - x1);
        const ah = 8;
        ctx.beginPath();
        ctx.moveTo(x2, y2);
        ctx.lineTo(x2 - ah * Math.cos(ang - 0.4), y2 - ah * Math.sin(ang - 0.4));
        ctx.lineTo(x2 - ah * Math.cos(ang + 0.4), y2 - ah * Math.sin(ang + 0.4));
        ctx.closePath(); ctx.fillStyle = "rgba(150,160,180,0.7)"; ctx.fill();
        if (lod === "full" && (e.type || this.mode === "flows")) {
          ctx.fillStyle = "rgba(170,180,200,0.9)";
          ctx.font = "10px ui-monospace, monospace";
          const label = this.mode === "flows" ? `${e._flow}. ${e.type || ""}`.trim() : e.type;
          ctx.fillText(String(label), (x1 + x2) / 2 + 4, (y1 + y2) / 2 - 3);
        }
      });
    },

    _drawNode(n, lod) {
      const ctx = this.ctx;
      const style = KIND_STYLE[kindOf(n.type)];
      const x = n._x, y = n._y, w = n._w, h = n._h;
      if (lod === "dot") {
        ctx.fillStyle = style.color;
        ctx.fillRect(x + w / 2 - 6, y + h / 2 - 6, 12, 12);
        return;
      }
      ctx.beginPath();
      const r = style.icon === KIND_STYLE.person.icon ? Math.min(w, h) / 2 : 8;
      this._roundRect(ctx, x, y, w, h, r);
      ctx.fillStyle = style.color + "22";
      ctx.fill();
      ctx.lineWidth = this.selected === n.id ? 2.5 : 1.4;
      ctx.strokeStyle = this.selected === n.id ? "#ffffff" : style.color;
      if (style.dashed) ctx.setLineDash([6, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = style.color;
      ctx.fillRect(x, y, 5, h);
      ctx.fillStyle = "rgba(255,255,255,0.92)";
      ctx.font = "13px system-ui, sans-serif";
      ctx.fillText(style.icon + "  " + String(n.name || n.id).slice(0, 22), x + 12, y + 22);
      if (lod === "full") {
        const sub = [n.technology, n.type].filter(Boolean).join(" · ");
        ctx.fillStyle = "rgba(190,198,214,0.85)";
        ctx.font = "10px ui-monospace, monospace";
        ctx.fillText(String(sub).slice(0, 28), x + 12, y + 40);
        if (n.display) { ctx.fillStyle = "rgba(160,168,184,0.8)"; ctx.fillText(String(n.display).slice(0, 30), x + 12, y + 54); }
      }
      if (n.status && STATUS[n.status]) {
        ctx.beginPath();
        ctx.arc(x + w - 12, y + 12, 5, 0, Math.PI * 2);
        ctx.fillStyle = STATUS[n.status];
        ctx.fill();
      }
    },

    _roundRect(ctx, x, y, w, h, r) {
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    },

    _mirror() {
      if (!this.mirror) return;
      this.mirror.textContent = "";
      const ul = document.createElement("ul");
      this.nodes.forEach((n) => {
        const li = document.createElement("li");
        li.className = "mirror-node";
        li.dataset.id = n.id;
        li.textContent = `${n.type}: ${n.name || n.id}${n.status ? " [" + n.status + "]" : ""}`;
        ul.appendChild(li);
      });
      this.edges.forEach((e) => {
        const li = document.createElement("li");
        li.className = "mirror-edge";
        li.textContent = `${e.source} -> ${e.target}${e.type ? " (" + e.type + ")" : ""}`;
        ul.appendChild(li);
      });
      this.mirror.appendChild(ul);
      if (this.mode === "dependencies" && this.focus) {
        const inc = this.edges.filter((e) => e.target === this.focus).map((e) => e.source);
        const out = this.edges.filter((e) => e.source === this.focus).map((e) => e.target);
        const d = document.createElement("ul");
        d.className = "mirror-deps";
        d.innerHTML = `<li>in: ${inc.length}</li><li>out: ${out.length}</li>`;
        this.mirror.appendChild(d);
      } else if (this.mode === "flows") {
        const f = document.createElement("ul");
        f.className = "mirror-flow";
        this.edges.forEach((e, i) => {
          const li = document.createElement("li");
          li.textContent = `${i + 1}. ${e.source} -> ${e.target}`;
          f.appendChild(li);
        });
        this.mirror.appendChild(f);
      } else if (this.mode === "tags" || this.mode === "future") {
        const h = document.createElement("ul");
        h.className = "mirror-emphasis";
        const li = document.createElement("li");
        li.textContent = `highlighted: ${this.emphasisCount()}`;
        h.appendChild(li);
        this.mirror.appendChild(h);
      }
    },

    state() {
      return { zoom: this.zoom, nodes: this.nodes.length, edges: this.edges.length,
               selected: this.selected, mode: this.mode, emphasis: this.emphasisCount(),
               drawn: this._drawn || 0, lod: this._lod() };
    },
  };

  window.C4Canvas = C4;
})();
