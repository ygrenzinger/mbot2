import { bind, log } from "./ui/view.js";
import { webBluetooth } from "./robot/web-bluetooth.js";
import { createSession } from "./robot/session.js";
import { createRobot } from "./robot/cyberpi-robot.js";
import { createController } from "./application/controller.js";
import { scriptFrame, F3Parser } from "./robot/protocol.js";
bind(
  createController(() => {
    const session = createSession(
      webBluetooth(log),
      log,
      () => document.getElementById("verboseChk").checked,
    );
    window.mbotSpike = {
      scriptFrame,
      F3Parser,
      query: session.query,
      queryValue: session.queryValue,
      sendScript: session.send,
      raw: session.raw,
    };
    return createRobot(session, log);
  }, log),
);
