import pino from "pino";

const runId = process.env.AOI_RUN_ID ?? "local";

export const logger = pino({
  base: { run_id: runId },
  level: process.env.LOG_LEVEL ?? "info",
  timestamp: pino.stdTimeFunctions.isoTime,
  formatters: {
    level(label) {
      return { level: label };
    },
  },
});
