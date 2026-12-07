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
      :host([dial-line]) span {
        color: var(--secondary-text-color);
        white-space: normal;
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

if (!customElements.get("tion-breezer-heating-status")) {
  customElements.define("tion-breezer-heating-status", TionBreezerHeatingStatus);
}

class TionBreezerMoreInfoClimate extends HTMLElement {
  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    this.controls = document.createElement("more-info-content");
    this.reason = document.createElement("tion-breezer-heating-status");
    shadow.append(this.controls, this.reason);
  }

  connectedCallback() {
    void this.placeHeatingReason();
  }

  set hass(hass) {
    this.controls.hass = hass;
    this.reason.hass = this.sensorId ? hass : undefined;
  }

  set stateObj(state) {
    if (this.climateState === state) {
      return;
    }
    this.climateState = state;

    // Let Home Assistant select and lazy-load its native climate controller.
    // The nested renderer must get a state without the override to avoid recursion.
    const attributes = { ...state?.attributes };
    const sensorId = attributes.tion_heating_status_entity;
    delete attributes.custom_ui_more_info;
    delete attributes.tion_heating_status_entity;
    this.controls.stateObj = state ? { ...state, attributes } : undefined;

    this.sensorId = typeof sensorId === "string" && sensorId.startsWith("sensor.") ? sensorId : undefined;
    if (this.sensorId) {
      this.reason.setConfig({ entity: this.sensorId });
    }
    this.reason.hass = this.sensorId ? this.controls.hass : undefined;
    if (this.isConnected) {
      void this.placeHeatingReason();
    }
  }

  set entry(entry) {
    this.controls.entry = entry;
  }

  set editMode(editMode) {
    this.controls.editMode = editMode;
  }

  set data(data) {
    this.controls.data = data;
  }

  async placeHeatingReason() {
    await this.controls.updateComplete;
    const climate = this.controls.shadowRoot?.querySelector("more-info-climate");
    if (!this.isConnected || !climate) {
      return;
    }
    await customElements.whenDefined("more-info-climate");
    await climate.updateComplete;

    const dial = climate.shadowRoot?.querySelector("ha-state-control-climate-temperature");
    if (!this.isConnected || !dial?.isConnected) {
      return;
    }
    await customElements.whenDefined("ha-state-control-climate-temperature");
    await dial.updateComplete;
    if (!this.isConnected || !dial.isConnected) {
      return;
    }

    // Keep Home Assistant's secondary temperature whenever it is enabled.
    const secondary = dial.showSecondary === false
      ? dial.shadowRoot?.querySelector(".info > .label.secondary")
      : null;
    if (secondary && (secondary === this.reason.parentElement || !secondary.hasChildNodes())) {
      this.reason.setAttribute("dial-line", "");
      if (secondary !== this.reason.parentElement) {
        secondary.append(this.reason);
      }
    } else {
      this.reason.removeAttribute("dial-line");
      const controls = dial.closest(".controls") ?? dial;
      if (controls.nextElementSibling !== this.reason) {
        controls.after(this.reason);
      }
    }
  }
}

if (!customElements.get("tion-breezer-more-info-climate")) {
  customElements.define("tion-breezer-more-info-climate", TionBreezerMoreInfoClimate);
}
