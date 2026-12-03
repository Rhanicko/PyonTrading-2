import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/monitor",
  fullyParallel: false,
  use: { baseURL: "http://127.0.0.1:8877", browserName: "chromium" },
  webServer: {
    command: "..\\.venv\\Scripts\\python.exe ..\\scripts\\monitor.py --port 8877 --target http://127.0.0.1:8878 --no-collect",
    url: "http://127.0.0.1:8877/health", reuseExistingServer: false,
  },
});
