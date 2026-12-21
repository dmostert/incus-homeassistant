/** Generated Incus dashboard strategy. All selections/identity come from Python. */

const TYPE = "incus-dashboard";
const TITLE = "Incus";

function safePath(value) {
  return String(value || "incus").replace(/[^a-zA-Z0-9_-]/g, "-").slice(0, 48);
}

function enabledEntities(resource, options) {
  return (resource.entities || []).filter(entity => {
    if (!options.show_controls && ["button", "switch"].includes(entity.domain)) {
      return false;
    }
    return true;
  });
}

function entityRows(resource, options) {
  return enabledEntities(resource, options).map(entity => ({
    entity: entity.entity_id,
    name: entity.name || undefined,
  }));
}

function resourceCard(resource, options) {
  const rows = entityRows(resource, options);
  if (!rows.length) return null;
  return {
    type: "entities",
    title: resource.title || resource.resource_id,
    show_header_toggle: false,
    entities: rows,
  };
}

function gridSection(title, icon, cards) {
  const list = cards.filter(Boolean);
  if (!list.length) return null;
  return {
    type: "grid",
    cards: [
      {
        type: "heading",
        heading: title,
        icon,
        heading_style: "title",
      },
      ...list,
    ],
  };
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

  for (const group of groups) {
    const sections = [];
    sections.push({
      type: "grid",
      cards: [
        {
          type: "heading",
          heading: group.title || TITLE,
          icon: "mdi:server",
          heading_style: "title",
        },
      ],
    });

    const resources = group.resources || [];
    const server = resources.filter(resource => resource.kind === "server");
    const instances = resources.filter(resource => resource.kind === "instance");
    const storage = resources.filter(
      resource => resource.kind === "pool" || resource.kind === "volume",
    );

    sections.push(
      gridSection(
        "Server",
        "mdi:server",
        server.map(resource => resourceCard(resource, options)),
      ),
    );
    sections.push(
      gridSection(
        "Instances",
        "mdi:server-network",
        instances.map(resource => resourceCard(resource, options)),
      ),
    );
    if (options.show_storage) {
      sections.push(
        gridSection(
          "Storage",
          "mdi:database",
          storage.map(resource => resourceCard(resource, options)),
        ),
      );
    }

    views.push({
      title: group.title || TITLE,
      path: `incus-${safePath(group.entry_id)}`,
      icon: "mdi:server",
      type: "sections",
      max_columns: 3,
      sections: sections.filter(Boolean),
    });
  }

  if (!views.length) {
    views.push({
      title: TITLE,
      path: "incus",
      icon: "mdi:server",
      type: "sections",
      max_columns: 3,
      sections: [
        {
          type: "grid",
          cards: [
            {
              type: "markdown",
              content:
                "No Incus resources found. Configure an Incus integration entry and load the dashboard again.",
            },
          ],
        },
      ],
    });
  }

  return { title: TITLE, views };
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
      "Generated Incus dashboard from configured servers, instances and storage.",
    documentationURL: "https://github.com/dmostert/incus-homeassistant",
  });
}
