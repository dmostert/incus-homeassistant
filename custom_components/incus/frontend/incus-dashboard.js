/** Incus dashboard strategy + compact list card. */

const TYPE = "incus-dashboard";
const CARD_TYPE = "incus-dashboard-card";
const TITLE = "Incus";

const DETAIL_ORDER = [
  "status",
  "instance_type",
  "cpu_usage",
  "cpu_cores",
  "memory_usage",
  "memory_usage_percent",
  "memory_total",
  "memory_peak",
  "swap_usage",
  "processes",
  "disk_usage",
  "disk_usage_percent",
  "disk_total",
  "disk_read",
  "disk_written",
  "network_received",
  "network_sent",
  "ip_address",
  "uptime",
  "percent",
  "used",
  "total",
  "free",
  "used_by",
  "volume_type",
  "content_type",
  "project",
  "driver",
  "source",
  "description",
  "volumes",
  "inodes_used",
  "inodes_total",
];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

function safePath(value) {
  return String(value || "incus").replace(/[^a-zA-Z0-9_-]/g, "-").slice(0, 48);
}

function stateOf(hass, entity) {
  if (!entity || !hass || !hass.states) return null;
  return hass.states[entity.entity_id] || null;
}

function usableState(state) {
  return (
    state &&
    state.state !== undefined &&
    state.state !== null &&
    state.state !== "" &&
    state.state !== "unknown" &&
    state.state !== "unavailable"
  );
}

function fmtNumber(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  if (Number.isInteger(number)) return String(number);
  return String(Math.round(number * 100) / 100);
}

function formatBytes(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let size = number;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  const precision = index === 0 ? 0 : size >= 100 ? 0 : size >= 10 ? 1 : 2;
  return `${size.toFixed(precision).replace(/\.0+$|(\.\d*?)0+$/, "$1")} ${units[index]}`;
}

function entityByMetric(resource, metrics) {
  const wanted = Array.isArray(metrics) ? metrics : [metrics];
  for (const metric of wanted) {
    const found = (resource.entities || []).find(entity => entity.metric === metric);
    if (found) return found;
  }
  return null;
}

function metricState(hass, resource, metrics) {
  const entity = entityByMetric(resource, metrics);
  const state = stateOf(hass, entity);
  return { entity, state };
}

function stateText(state, { percent = false } = {}) {
  if (!usableState(state)) return "—";
  const raw = state.state;
  const attrs = state.attributes || {};
  const unit = attrs.unit_of_measurement;
  const number = Number(raw);
  if (percent) {
    if (Number.isFinite(number)) return `${fmtNumber(number)}%`;
    return unit ? `${raw} ${unit}` : String(raw);
  }
  if (attrs.device_class === "data_size" || unit === "B") {
    if (Number.isFinite(number)) return formatBytes(number);
  }
  if (unit === "%") {
    return Number.isFinite(number) ? `${fmtNumber(number)}%` : `${raw}%`;
  }
  if (state.entity_id.startsWith("binary_sensor.")) {
    if (raw === "on") return "On";
    if (raw === "off") return "Off";
  }
  if (unit) {
    return Number.isFinite(number) ? `${fmtNumber(number)} ${unit}` : `${raw} ${unit}`;
  }
  if (Number.isFinite(number) && String(number) === String(raw)) {
    return fmtNumber(number);
  }
  return String(raw);
}

function metricText(hass, resource, metrics, options = {}) {
  const { state } = metricState(hass, resource, metrics);
  return stateText(state, options);
}

function statusInfo(hass, resource) {
  const { state } = metricState(hass, resource, ["status"]);
  let status = usableState(state) ? String(state.state) : "";
  if (!status) {
    const running = metricState(hass, resource, ["running"]);
    if (usableState(running.state)) {
      status = running.state.state === "on" ? "Running" : "Stopped";
    }
  }
  const display = status || "Unknown";
  const normalized = display.toLowerCase();
  let cls = "other";
  if (normalized === "running" || normalized === "started") cls = "running";
  else if (normalized === "stopped" || normalized === "error") cls = "stopped";
  else if (normalized === "frozen" || normalized === "freezing") cls = "frozen";
  else if (normalized.startsWith("start") || normalized === "creating") cls = "starting";
  else if (normalized.startsWith("stop") || normalized === "migrating") cls = "stopping";
  return { display, cls };
}

function instanceSubtitle(hass, resource) {
  const parts = [];
  if (resource.project) parts.push(resource.project);
  const type = metricText(hass, resource, ["instance_type"]);
  if (type && type !== "—") {
    const normalized = type.toLowerCase();
    if (normalized.includes("virtual")) parts.push("VM");
    else if (normalized.includes("container")) parts.push("CT");
    else parts.push(type);
  }
  return parts.join(" · ");
}

function renderInstanceRow(resource, hass) {
  const status = statusInfo(hass, resource);
  const cpu = metricText(hass, resource, ["cpu_usage"], { percent: true });
  let ram = metricText(hass, resource, ["memory_usage_percent"], { percent: true });
  if (ram === "—") ram = metricText(hass, resource, ["memory_usage"]);
  const subtitle = instanceSubtitle(hass, resource);
  return `
    <div class="row" role="button" tabindex="0" data-resource-id="${esc(resource.resource_id)}">
      <div class="name-cell">
        <div class="name">${esc(resource.title)}</div>
        ${subtitle ? `<div class="sub">${esc(subtitle)}</div>` : ""}
      </div>
      <div class="cell status-cell"><span class="badge ${status.cls}">${esc(status.display)}</span></div>
      <div class="cell num">${esc(cpu)}</div>
      <div class="cell num">${esc(ram)}</div>
    </div>`;
}

function renderStorageRow(resource, hass) {
  const usage = metricText(hass, resource, ["percent"], { percent: true });
  const used = metricState(hass, resource, ["used"]).state;
  const total = metricState(hass, resource, ["total"]).state;
  let usedTotal = "—";
  if (usableState(used) && usableState(total)) {
    usedTotal = `${formatBytes(Number(used.state))} / ${formatBytes(Number(total.state))}`;
  } else if (usableState(used)) {
    usedTotal = formatBytes(Number(used.state));
  }
  const kind = resource.kind === "volume" ? "Volume" : "Pool";
  return `
    <div class="row storage-row" role="button" tabindex="0" data-resource-id="${esc(resource.resource_id)}">
      <div class="name-cell">
        <div class="name">${esc(resource.title)}</div>
        <div class="sub">${esc(kind)}</div>
      </div>
      <div class="cell status-cell num">${esc(usage)}</div>
      <div class="cell num">${esc(usedTotal)}</div>
    </div>`;
}

function detailSort(a, b) {
  const ai = DETAIL_ORDER.indexOf(a.metric);
  const bi = DETAIL_ORDER.indexOf(b.metric);
  if (ai !== bi) return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi);
  return String(a.name || "").localeCompare(String(b.name || ""));
}

function renderDetailRow(entity, hass) {
  const state = stateOf(hass, entity);
  const value = stateText(state);
  return `
    <div class="detail-row" role="button" tabindex="0" data-info-entity="${esc(entity.entity_id)}">
      <span class="detail-label">${esc(entity.name || entity.entity_id)}</span>
      <span class="detail-value">${esc(value)}</span>
    </div>`;
}

function renderControl(entity, hass) {
  const state = stateOf(hass, entity);
  const unavailable = !state || state.state === "unavailable";
  if (entity.domain === "switch") {
    const on = state?.state === "on";
    return `<button class="control switch ${on ? "on" : "off"}" data-control-entity="${esc(entity.entity_id)}" ${unavailable ? "disabled" : ""}>${esc(entity.name || "Power")}: ${on ? "On" : "Off"}</button>`;
  }
  return `<button class="control" data-control-entity="${esc(entity.entity_id)}" ${unavailable ? "disabled" : ""}>${esc(entity.name || "Action")}</button>`;
}

function renderModal(resource, hass, options) {
  if (!resource) return "";
  const controls = options.show_controls
    ? (resource.entities || []).filter(entity => ["switch", "button"].includes(entity.domain))
    : [];
  const details = (resource.entities || [])
    .filter(entity => !["switch", "button"].includes(entity.domain))
    .sort(detailSort);
  const status = statusInfo(hass, resource);
  const cpu = metricText(hass, resource, ["cpu_usage"], { percent: true });
  const ram = metricText(hass, resource, ["memory_usage_percent"], { percent: true });
  const subtitle = resource.kind === "instance" ? instanceSubtitle(hass, resource) : resource.kind;

  return `
    <div class="modal-overlay" data-action="modal-backdrop">
      <div class="modal" role="dialog" aria-modal="true" aria-label="${esc(resource.title)} details">
        <div class="modal-header">
          <div>
            <div class="modal-title">${esc(resource.title)}</div>
            ${subtitle ? `<div class="sub">${esc(subtitle)}</div>` : ""}
          </div>
          <button class="close-button" data-action="close-modal" aria-label="Close">×</button>
        </div>
        <div class="modal-body">
          <div class="modal-summary">
            <span class="badge ${status.cls}">${esc(status.display)}</span>
            <span>CPU: <strong>${esc(cpu)}</strong></span>
            <span>RAM: <strong>${esc(ram)}</strong></span>
          </div>
          ${
            controls.length
              ? `<div class="modal-section">
                   <div class="section-title">Controls</div>
                   <div class="controls">${controls.map(entity => renderControl(entity, hass)).join("")}</div>
                 </div>`
              : ""
          }
          <div class="modal-section">
            <div class="section-title">Details</div>
            <div class="details">
              ${details.length ? details.map(entity => renderDetailRow(entity, hass)).join("") : '<div class="empty">No details</div>'}
            </div>
            <div class="hint">Select a detail to open Home Assistant more info.</div>
          </div>
        </div>
      </div>
    </div>`;
}

function renderGroup(group, hass, options) {
  const resources = group.resources || [];
  const instances = resources.filter(resource => resource.kind === "instance");
  const storage = resources.filter(resource => ["pool", "volume"].includes(resource.kind));
  const running = instances.filter(resource => statusInfo(hass, resource).display.toLowerCase() === "running").length;
  const summary = instances.length
    ? `${running} running · ${instances.length} total`
    : "No instances";

  const instanceSection = instances.length
    ? `
      <div class="table-head instance-grid">
        <div>Name</div><div>Status</div><div class="num">CPU</div><div class="num">RAM</div>
      </div>
      <div class="rows">
        ${instances.map(resource => renderInstanceRow(resource, hass)).join("")}
      </div>`
    : `<div class="empty">No instances found.</div>`;

  const storageSection =
    options.show_storage && storage.length
      ? `
        <div class="section-heading">Storage</div>
        <div class="table-head storage-grid">
          <div>Name</div><div class="num">Usage</div><div class="num">Used / Total</div>
        </div>
        <div class="rows">
          ${storage.map(resource => renderStorageRow(resource, hass)).join("")}
        </div>`
      : "";

  return `
    <div class="group">
      <div class="group-header">
        <div class="group-title">${esc(group.title || TITLE)}</div>
        <div class="group-summary">${esc(summary)}</div>
      </div>
      ${instanceSection}
      ${storageSection}
    </div>`;
}

export function generateDashboard(payload, config = {}) {
  if (!payload || payload.schema_version !== 1) {
    throw new Error("Unsupported Incus dashboard schema");
  }
  const options = {
    show_controls: config.show_controls !== false,
    show_storage: config.show_storage !== false,
  };
  const groups = payload.models?.incus?.groups || [];
  const views = [];

  if (!groups.length) {
    views.push({
      title: TITLE,
      path: "incus",
      icon: "mdi:server",
      type: "sections",
      max_columns: 1,
      sections: [
        {
          type: "grid",
          cards: [
            {
              type: "custom:incus-dashboard-card",
              groups: [],
              show_controls: options.show_controls,
              show_storage: options.show_storage,
            },
          ],
        },
      ],
    });
  }

  for (const group of groups) {
    views.push({
      title: group.title || TITLE,
      path: `incus-${safePath(group.entry_id)}`,
      icon: "mdi:server",
      type: "sections",
      max_columns: 1,
      sections: [
        {
          type: "grid",
          cards: [
            {
              type: "custom:incus-dashboard-card",
              groups: [group],
              show_controls: options.show_controls,
              show_storage: options.show_storage,
            },
          ],
        },
      ],
    });
  }
  return { title: TITLE, views };
}

export class IncusDashboardCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._groups = [];
    this._options = { show_controls: true, show_storage: true };
    this._selectedId = null;
    this._raf = null;
    this._onWindowKeydown = event => {
      if (event.key === "Escape" && this._selectedId) {
        this._selectedId = null;
        this._render();
      }
    };
    this.shadowRoot.addEventListener("click", event => this._handleClick(event));
    this.shadowRoot.addEventListener("keydown", event => this._handleKeydown(event));
    this.shadowRoot.addEventListener(
      "wheel",
      event => this._handleOutsideScroll(event),
      { passive: false },
    );
    this.shadowRoot.addEventListener(
      "touchmove",
      event => this._handleOutsideScroll(event),
      { passive: false },
    );
  }

  _handleOutsideScroll(event) {
    if (
      this._selectedId &&
      event.target instanceof Element &&
      !event.target.closest(".modal-body")
    ) {
      event.preventDefault();
    }
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onWindowKeydown);
    if (this._hass) this._render();
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onWindowKeydown);
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
  }

  setConfig(config) {
    if (!config || !Array.isArray(config.groups)) {
      throw new Error("incus-dashboard-card requires a groups list");
    }
    this._groups = config.groups;
    this._options = {
      show_controls: config.show_controls !== false,
      show_storage: config.show_storage !== false,
    };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._scheduleRender();
  }

  getCardSize() {
    let rows = 2;
    for (const group of this._groups) {
      rows += (group.resources || []).length;
    }
    return Math.max(1, Math.min(rows, 20));
  }

  _scheduleRender() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = null;
      this._render();
    });
  }

  _selectedResource() {
    if (!this._selectedId) return null;
    for (const group of this._groups) {
      for (const resource of group.resources || []) {
        if (resource.resource_id === this._selectedId) return resource;
      }
    }
    return null;
  }

  _handleClick(event) {
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (
      target.matches("[data-action='close-modal']") ||
      target.matches("[data-action='modal-backdrop']")
    ) {
      this._selectedId = null;
      this._render();
      return;
    }
    const control = target.closest("[data-control-entity]");
    if (control) {
      this._runControl(control.dataset.controlEntity);
      return;
    }
    const info = target.closest("[data-info-entity]");
    if (info) {
      this._fireMoreInfo(info.dataset.infoEntity);
      this._selectedId = null;
      this._render();
      return;
    }
    const row = target.closest("[data-resource-id]");
    if (row) {
      this._selectedId = row.dataset.resourceId;
      this._render();
    }
  }

  _handleKeydown(event) {
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (event.key !== "Enter" && event.key !== " ") return;
    const row = target.closest("[data-resource-id]");
    if (row) {
      event.preventDefault();
      this._selectedId = row.dataset.resourceId;
      this._render();
      return;
    }
    const info = target.closest("[data-info-entity]");
    if (info) {
      event.preventDefault();
      this._fireMoreInfo(info.dataset.infoEntity);
      this._selectedId = null;
      this._render();
    }
  }

  _fireMoreInfo(entityId) {
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      }),
    );
  }

  async _runControl(entityId) {
    const hass = this._hass;
    if (!hass) return;
    const domain = entityId.split(".", 1)[0];
    const state = hass.states?.[entityId];
    try {
      if (domain === "button") {
        await hass.callService("button", "press", { entity_id: entityId });
      } else if (domain === "switch") {
        const service = state?.state === "on" ? "turn_off" : "turn_on";
        await hass.callService("switch", service, { entity_id: entityId });
      }
    } catch (err) {
      console.error("Incus dashboard action failed", err);
    }
  }

  _render() {
    if (!this.shadowRoot) return;
    const hass = this._hass;
    const selected = this._selectedResource();
    const groups = this._groups;
    const groupsHtml = groups.length
      ? groups.map(group => renderGroup(group, hass, this._options)).join("")
      : '<div class="empty">No Incus resources found. Configure an Incus entry and reload this dashboard.</div>';
    const modalHtml = selected ? renderModal(selected, hass, this._options) : "";

    this.shadowRoot.innerHTML = `
      <style>${CARD_CSS}</style>
      <div class="card">
        ${groupsHtml}
      </div>
      ${modalHtml}`;
  }
}

const CARD_CSS = `
  :host { display: block; }
  .card {
    background: var(--ha-card-background, var(--card-background-color, #fff));
    color: var(--primary-text-color, #212121);
    border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, 0 2px 4px rgba(0,0,0,0.12));
    overflow: hidden;
  }
  .group + .group { border-top: 1px solid var(--divider-color, rgba(127,127,127,0.25)); }
  .group-header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    padding: 14px 16px 10px;
  }
  .group-title { font-size: 1.1rem; font-weight: 500; }
  .group-summary { color: var(--secondary-text-color, #727272); font-size: 0.85rem; }
  .table-head, .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 110px 74px 74px;
    gap: 10px;
    align-items: center;
    padding: 9px 16px;
  }
  .table-head {
    color: var(--secondary-text-color, #727272);
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.25));
  }
  .row {
    cursor: pointer;
    border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.18));
    transition: background 120ms ease;
  }
  .row:last-child { border-bottom: none; }
  .row:hover, .row:focus-visible {
    background: var(--secondary-background-color, rgba(127,127,127,0.12));
    outline: none;
  }
  .name-cell { min-width: 0; }
  .name { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .sub { color: var(--secondary-text-color, #727272); font-size: 0.78rem; margin-top: 2px; }
  .cell { min-width: 0; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .status-cell { text-align: left; }
  .badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.73rem;
    font-weight: 600;
    line-height: 1.5;
    background: rgba(127,127,127,0.2);
    color: var(--primary-text-color, #212121);
  }
  .badge.running { background: rgba(56, 142, 60, 0.2); color: var(--success-color, #2e7d32); }
  .badge.stopped { background: rgba(211, 47, 47, 0.18); color: var(--error-color, #c62828); }
  .badge.frozen { background: rgba(25, 118, 210, 0.18); color: var(--info-color, #1565c0); }
  .badge.starting, .badge.stopping { background: rgba(237, 108, 2, 0.18); color: var(--warning-color, #ef6c00); }
  .section-heading {
    padding: 12px 16px 6px;
    font-weight: 500;
    border-top: 1px solid var(--divider-color, rgba(127,127,127,0.25));
  }
  .storage-grid { grid-template-columns: minmax(0, 1fr) 90px minmax(130px, auto); }
  .storage-row { grid-template-columns: minmax(0, 1fr) 90px minmax(130px, auto); }
  .empty { padding: 18px 16px; color: var(--secondary-text-color, #727272); }
  .modal-overlay {
    position: fixed;
    inset: 0;
    z-index: 9999;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
    background: rgba(0, 0, 0, 0.5);
    overscroll-behavior: contain;
  }
  .modal {
    width: min(620px, 100%);
    max-height: min(85vh, 760px);
    max-height: min(85dvh, 760px);
    display: flex;
    flex-direction: column;
    overflow: hidden;
    background: var(--card-background-color, var(--primary-background-color, #fff));
    color: var(--primary-text-color, #212121);
    border-radius: 14px;
    box-shadow: 0 12px 40px rgba(0,0,0,0.35);
    box-sizing: border-box;
  }
  .modal-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex: 0 0 auto;
    padding: 14px 16px 12px;
    border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.25));
  }
  .modal-body {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    overflow-x: hidden;
    padding: 12px 16px 16px;
    overscroll-behavior: contain;
    -webkit-overflow-scrolling: touch;
    scrollbar-gutter: stable;
    scrollbar-width: thin;
    scrollbar-color: var(--secondary-text-color, rgba(127,127,127,0.45)) transparent;
  }
  .modal-body::-webkit-scrollbar { width: 8px; }
  .modal-body::-webkit-scrollbar-track { background: transparent; }
  .modal-body::-webkit-scrollbar-thumb {
    background-color: var(--secondary-text-color, rgba(127,127,127,0.45));
    border-radius: 999px;
    border: 2px solid transparent;
    background-clip: padding-box;
  }
  .modal-body::-webkit-scrollbar-thumb:hover {
    background-color: var(--primary-text-color, rgba(127,127,127,0.65));
  }
  .modal-title { font-size: 1.15rem; font-weight: 600; }
  .close-button {
    border: none;
    background: transparent;
    color: var(--primary-text-color, #212121);
    font-size: 1.8rem;
    line-height: 1;
    cursor: pointer;
    padding: 0 4px;
    flex: 0 0 auto;
  }
  .modal-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 16px;
    padding: 10px 0 14px;
    border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.25));
    font-size: 0.9rem;
  }
  .modal-section { margin-top: 14px; }
  .section-title {
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--secondary-text-color, #727272);
    margin-bottom: 8px;
  }
  .details {
    border: 1px solid var(--divider-color, rgba(127,127,127,0.25));
    border-radius: 8px;
    overflow: hidden;
  }
  .detail-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
    padding: 8px 10px;
    border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.18));
    cursor: pointer;
    font-size: 0.9rem;
  }
  .detail-row:last-child { border-bottom: none; }
  .detail-row:hover, .detail-row:focus-visible {
    background: var(--secondary-background-color, rgba(127,127,127,0.12));
    outline: none;
  }
  .detail-label { color: var(--secondary-text-color, #727272); }
  .detail-value { font-weight: 500; text-align: right; font-variant-numeric: tabular-nums; }
  .hint { margin-top: 8px; font-size: 0.78rem; color: var(--secondary-text-color, #727272); }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; }
  .control {
    border: 1px solid var(--divider-color, rgba(127,127,127,0.35));
    background: var(--secondary-background-color, rgba(127,127,127,0.12));
    color: var(--primary-text-color, #212121);
    border-radius: 8px;
    padding: 7px 12px;
    font: inherit;
    font-size: 0.88rem;
    cursor: pointer;
  }
  .control:hover { border-color: var(--primary-color, #03a9f4); }
  .control:disabled { opacity: 0.45; cursor: not-allowed; }
  .control.switch.on { border-color: var(--success-color, #2e7d32); }
  @media (max-width: 560px) {
    .table-head, .row { grid-template-columns: minmax(0, 1fr) 84px 54px 54px; gap: 6px; padding-left: 12px; padding-right: 12px; }
    .storage-grid, .storage-row { grid-template-columns: minmax(0, 1fr) 64px auto; }
    .group-header { padding-left: 12px; padding-right: 12px; }
  }
`;

if (!customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, IncusDashboardCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === CARD_TYPE)) {
  window.customCards.push({
    type: CARD_TYPE,
    name: "Incus Dashboard",
    description: "Compact Incus instance list with details dialog.",
  });
}

export class IncusDashboardStrategy extends HTMLElement {
  static noEditor = true;

  static getCreateSuggestions(_hass) {
    return { title: TITLE, icon: "mdi:server" };
  }

  static async generate(config, hass) {
    const payload = await hass.callWS({ type: "incus/dashboard_models" });
    return generateDashboard(payload, config);
  }
}

const elementName = `ll-strategy-dashboard-${TYPE}`;
if (!customElements.get(elementName)) {
  customElements.define(elementName, IncusDashboardStrategy);
}
window.customStrategies = window.customStrategies || [];
if (
  !window.customStrategies.some(
    item => item.type === TYPE && item.strategyType === "dashboard",
  )
) {
  window.customStrategies.push({
    type: TYPE,
    strategyType: "dashboard",
    name: TITLE,
    description:
      "Compact Incus dashboard list with details dialog.",
    documentationURL: "https://github.com/dmostert/incus-homeassistant",
  });
}
