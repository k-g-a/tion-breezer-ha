const activeHeatingStates = new Set([
  "frost_protection_likely",
  "setpoint_heating",
  "heating_reason_unknown",
]);

class TionBreezerHeatingStatus extends HTMLElement {
  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = `
      :host { display: block; }
      :host([hidden]) { display: none; }
      span {
        display: block;
        text-align: center;
        color: var(--primary-text-color);
        font-size: var(--ha-font-size-s, 0.875rem);
      }
    `;
    this.label = document.createElement("span");
    this.label.setAttribute("role", "status");
    shadow.append(style, this.label);
  }

  setConfig(config) {
    if (typeof config?.entity !== "string" || !config.entity.startsWith("sensor.")) {
      throw new Error("Set entity to the Tion 4S Heating status sensor ID.");
    }
    this.entityId = config.entity;
    this.renderStatus();
  }

  set hass(hass) {
    this.homeAssistant = hass;
    this.renderStatus();
  }

  renderStatus() {
    const sensor = this.homeAssistant?.states[this.entityId];
    const active = sensor && activeHeatingStates.has(sensor.state);
    const text = active ? this.homeAssistant.formatEntityState(sensor) : "";
    if (this.label.textContent !== text) {
      this.label.textContent = text;
    }
    this.hidden = !active;
  }
}

customElements.define("tion-breezer-heating-status", TionBreezerHeatingStatus);
