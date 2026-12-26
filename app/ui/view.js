import { bindInputs } from "./input.js";
import { distancePresentation } from "./distance.js";
const $ = (id) => document.getElementById(id);
const logEl = $("log");
const statusPill = $("statusPill");
const deviceNameEl = $("deviceName");
const batteryPill = $("battery");
const batteryTextEl = $("batteryText");
const rateTextEl = $("rateText");

export function log(msg, cls) {
  const now = new Date();
  const ts =
    now.toTimeString().slice(0, 8) +
    "." +
    String(now.getMilliseconds()).padStart(3, "0");
  const line = document.createElement("div");
  if (cls) line.className = cls;
  line.textContent = `[${ts}] ${msg}`;
  logEl.appendChild(line);
  logEl.scrollTop = logEl.scrollHeight;
  (cls === "log-err" ? console.error : console.log)(`[${ts}] ${msg}`);
}

export function bind(controller) {
  const {
    connect,
    disconnect,
    ledOff,
    sendLed,
    sendText,
    beep,
    ping,
    selfTest,
    readBattery,
  } = controller;
  let connected = false,
    distanceHasReading = false;
  function setStatus(state, text) {
    statusPill.textContent = text;
    statusPill.className = "pill" + (state ? " " + state : "");
  }

  function setConnectedUi(connected) {
    $("connectBtn").disabled = connected;
    $("disconnectBtn").disabled = !connected;
    $("connectBtn").hidden = connected;
    $("disconnectBtn").hidden = !connected;
    $("stopTopBtn").disabled = !connected;
    $("batteryBtn").disabled = !connected;
    $("pingBtn").disabled = !connected;
    $("selftestBtn").disabled = !connected;
    $("beepBtn").disabled = !connected;
    $("ledOffBtn").disabled = !connected;
    $("textBtn").disabled = !connected;
    $("tiltBtn").disabled = !connected || !tiltAvailable;
    document.querySelectorAll(".swatch").forEach((b) => {
      b.disabled = !connected;
    });
    syncTiltIdleUi();
  }

  function setBattery(value) {
    if (value === null || value === undefined) {
      batteryPill.textContent = "🔋 –";
      batteryTextEl.textContent = "Battery: –";
      return;
    }
    batteryPill.textContent = `🔋 ${value}%`;
    batteryTextEl.textContent = `Battery: ${value}%`;
  }
  const distanceCardEl = $("distanceCard");
  const distanceValueEl = $("distanceValue");
  const distanceStateEl = $("distanceState");
  const distanceFillEl = $("distanceFill");
  const distanceTrackEl = $("distanceTrack");
  const distanceAlarmBtn = $("distanceAlarmBtn");
  const distanceScreenBtn = $("distanceScreenBtn");
  function setDistanceUi(
    valueText,
    stateText,
    stateClass,
    color,
    fillPct,
    ariaNow,
  ) {
    distanceValueEl.textContent = valueText;
    distanceStateEl.textContent = stateText;
    distanceStateEl.className =
      "pill distance-state" + (stateClass ? " " + stateClass : "");
    distanceFillEl.style.width = Math.max(0, Math.min(100, fillPct)) + "%";
    distanceFillEl.style.background = color || "var(--muted)";
    if (
      ariaNow === null ||
      ariaNow === undefined ||
      !Number.isFinite(ariaNow)
    ) {
      distanceTrackEl.removeAttribute("aria-valuenow");
      distanceTrackEl.removeAttribute("aria-valuetext");
    } else {
      distanceTrackEl.setAttribute(
        "aria-valuenow",
        String(Math.round(ariaNow)),
      );
      distanceTrackEl.setAttribute(
        "aria-valuetext",
        `${valueText} centimeters, ${stateText}`,
      );
    }
  }

  function syncDistanceToggles(state) {
    distanceAlarmBtn.disabled = state.status !== "ready" || state.alarmPending;
    distanceAlarmBtn.textContent = state.alarmPending
      ? "Alarm…"
      : state.alarm
        ? "🔊 Alarm on"
        : "🔇 Alarm off";
    distanceAlarmBtn.setAttribute(
      "aria-pressed",
      state.alarm ? "true" : "false",
    );
    distanceScreenBtn.textContent = state.screen
      ? "📺 Screen on"
      : "📺 Screen off";
    distanceScreenBtn.setAttribute(
      "aria-pressed",
      state.screen ? "true" : "false",
    );
  }
  let wakeLock = null;
  async function requestWakeLock() {
    try {
      if ("wakeLock" in navigator) {
        wakeLock = await navigator.wakeLock.request("screen");
        wakeLock.addEventListener("release", () => {
          wakeLock = null;
        });
      }
    } catch {}
  }
  function releaseWakeLock() {
    try {
      if (wakeLock) wakeLock.release();
    } catch {}
    wakeLock = null;
  }
  const {
    setTiltUi,
    tiltAvailable,
    syncTiltIdleUi,
    resetStick,
    resetTilt,
    stopDriving,
    emergencyStop,
  } = bindInputs({ $, controller, log, isReady: () => connected });
  $("connectBtn").addEventListener("click", connect);
  $("disconnectBtn").addEventListener("click", disconnect);
  $("stopTopBtn").addEventListener("click", () => {
    emergencyStop();
    log("EMERGENCY STOP pressed");
  });
  $("batteryBtn").addEventListener("click", readBattery);
  $("pingBtn").addEventListener("click", ping);
  $("selftestBtn").addEventListener("click", selfTest);
  $("ledOffBtn").addEventListener("click", ledOff);
  $("beepBtn").addEventListener("click", beep);
  $("distanceAlarmBtn").addEventListener("click", () => {
    controller.toggleAlarm();
  });
  $("distanceScreenBtn").addEventListener("click", () => {
    controller.toggleScreen();
  });
  $("textBtn").addEventListener("click", () => {
    const t = $("textInput").value;
    if (t) sendText(t);
  });
  document.querySelectorAll(".swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [r, g, b] = btn.dataset.led.split(",").map(Number);
      sendLed(r, g, b);
    });
  });
  $("speedSlider").addEventListener("input", () => {
    controller.setMaxRpm(Number($("speedSlider").value));
    $("speedVal").textContent = $("speedSlider").value + " RPM";
  });
  $("clearLogBtn").addEventListener("click", () => {
    logEl.textContent = "";
  });
  $("downloadLogBtn").addEventListener("click", () => {
    const blob = new Blob([logEl.innerText], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "mbot2-spike-log.txt";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  // ---------------------------------------------------------------------------
  // Tabs: Control / System. Leaving Control always stops the robot.
  // ---------------------------------------------------------------------------
  let activeTab = "control";
  function selectTab(name) {
    const prev = activeTab;
    if (name !== "control" && prev === "control") stopDriving(false);
    activeTab = name;
    document.querySelectorAll(".tab").forEach((btn) => {
      const selected = btn.dataset.tab === name;
      btn.classList.toggle("active", selected);
      btn.setAttribute("aria-selected", selected ? "true" : "false");
    });
    $("panelControl").hidden = name !== "control";
    $("panelSystem").hidden = name !== "system";

    controller.activity(!document.hidden, name === "control");
  }
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => selectTab(btn.dataset.tab));
    btn.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const next = btn.dataset.tab === "control" ? "system" : "control";
      selectTab(next);
      $(next === "control" ? "tabControl" : "tabSystem").focus();
    });
  });

  // Keep the sticky log panel offset in sync with the top bar height.
  const topbarEl = document.querySelector(".topbar");
  function syncTopbarHeight() {
    document.documentElement.style.setProperty(
      "--topbar-h",
      topbarEl.offsetHeight + "px",
    );
  }
  syncTopbarHeight();
  window.addEventListener("resize", syncTopbarHeight);
  if ("ResizeObserver" in window)
    new ResizeObserver(syncTopbarHeight).observe(topbarEl);

  // Best-effort stop when the page is hidden/closed or BT goes away.

  function visibility() {
    if (document.hidden) {
      resetStick();
      resetTilt();
    } else if (connected) requestWakeLock();
    controller.activity(!document.hidden, activeTab === "control");
  }
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pageshow", visibility);
  function handlePageExit() {
    resetStick();
    resetTilt();
    controller.activity(false, false);
  }
  window.addEventListener("pagehide", handlePageExit);
  window.addEventListener("beforeunload", handlePageExit);
  if (navigator.bluetooth && navigator.bluetooth.addEventListener) {
    navigator.bluetooth.addEventListener("availabilitychanged", (e) => {
      log(
        "Bluetooth adapter availability: " + e.value,
        e.value ? "log-ok" : "log-err",
      );
      if (!e.value && connected) controller.linkLost();
    });
  }

  log("mBot2 BLE spike ready. Use Chrome on Android (HTTPS or localhost).");
  log("Connect first, verify battery, then test with wheels lifted.");

  controller.setMaxRpm(Number($("speedSlider").value));
  controller.setModule($("moduleSel").value);
  $("moduleSel").onchange = (e) => controller.setModule(e.target.value);
  controller.activity(!document.hidden, true);
  let prev = {};
  controller.subscribe((state) => {
    if (state.status !== prev.status) {
      connected = state.status === "ready";
      setConnectedUi(connected);
      $("connectBtn").disabled = state.status !== "disconnected";
      setStatus(
        connected
          ? "connected"
          : state.status === "disconnected"
            ? ""
            : "scanning",
        connected ? "connected" : state.status,
      );
      deviceNameEl.textContent = state.name;
      if (connected) requestWakeLock();
      else {
        resetStick();
        resetTilt();
        releaseWakeLock();
      }
    }
    if (prev.source && !state.source) {
      resetStick();
      resetTilt();
    }
    if (state.tiltError) setTiltUi("error", state.tiltError);
    setBattery(state.battery);
    syncDistanceToggles(state);
    rateTextEl.textContent = state.rate
      ? "TX ≈ " +
        state.rate.hz.toFixed(1) +
        " Hz, max gap " +
        state.rate.gap.toFixed(0) +
        " ms"
      : "";
    if (state.distance !== prev.distance) {
      distanceCardEl.classList.remove("stale");
      if (!state.distance) {
        distanceHasReading = false;
        setDistanceUi("—", "Connect to read", "", "", 0, null);
      } else if (state.distance.status === "reading") {
        setDistanceUi("…", "Reading distance", "", "var(--muted)", 0, null);
      } else if (state.distance.status === "fresh") {
        distanceHasReading = true;
        const info = distancePresentation(state.distance.info);
        setDistanceUi(
          info.valueText,
          info.stateText,
          info.stateClass,
          info.color,
          info.fillPct,
          info.ariaNow,
        );
      } else {
        distanceCardEl.classList.add("stale");
        if (distanceHasReading) {
          distanceStateEl.textContent = "Stale";
          distanceStateEl.className = "pill distance-state error";
        } else {
          setDistanceUi("—", "No sensor reading", "error", "#dc2626", 0, null);
        }
      }
    }
    prev = state;
  });
}
