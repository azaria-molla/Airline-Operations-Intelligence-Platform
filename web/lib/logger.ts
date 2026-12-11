import pino from "pino";

const deployment = process.env.AOI_DEPLOYMENT ?? "local";

export const logger = pino({
  base: { deployment },
  level: process.env.LOG_LEVEL ?? "info",
  timestamp: pino.stdTimeFunctions.isoTime,
  formatters: {
    level(label) {
      return { level: label };
    },
  },
});
