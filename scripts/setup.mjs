import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import readline from "node:readline/promises";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const isWindows = process.platform === "win32";
const venvPython = isWindows
  ? path.join(root, ".venv", "Scripts", "python.exe")
  : path.join(root, ".venv", "bin", "python");
const npxBin = isWindows ? "npx.cmd" : "npx";

const defaults = {
  serverAddr: "2.26.25.115:25565",
  pollSeconds: "60",
  timezone: "Europe/Moscow",
  connectUrl: "https://snk.wtf/redirect?ip={addr}",
  dataDir: ".",
};

function run(command, args, options = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: root,
      stdio: "inherit",
      shell: false,
      ...options,
    });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`${command} ${args.join(" ")} failed with code ${code}`));
      }
    });
  });
}

async function commandWorks(command, args) {
  try {
    await run(command, args, { stdio: "ignore" });
    return true;
  } catch {
    return false;
  }
}

async function findPython() {
  const candidates = isWindows ? ["python", "py"] : ["python3", "python"];
  for (const candidate of candidates) {
    if (candidate === "py") {
      if (await commandWorks(candidate, ["-3", "--version"])) {
        return { command: candidate, argsPrefix: ["-3"] };
      }
      continue;
    }

    if (await commandWorks(candidate, ["--version"])) {
      return { command: candidate, argsPrefix: [] };
    }
  }
  throw new Error("Python 3 не найден. Поставь Python 3.10+ и запусти setup еще раз.");
}

function cleanEnvValue(value) {
  return String(value ?? "").replace(/\r?\n/g, "").trim();
}

function envLine(key, value) {
  return `${key}=${cleanEnvValue(value)}`;
}

async function askRequired(rl, label) {
  while (true) {
    const answer = cleanEnvValue(await rl.question(`${label}: `));
    if (answer) {
      return answer;
    }
    console.log("Нужно заполнить.");
  }
}

async function askDefault(rl, label, fallback) {
  const answer = cleanEnvValue(await rl.question(`${label} [${fallback}]: `));
  return answer || fallback;
}

async function askYesNo(rl, label, fallback = false) {
  const suffix = fallback ? "Y/n" : "y/N";
  const answer = cleanEnvValue(await rl.question(`${label} [${suffix}]: `)).toLowerCase();
  if (!answer) {
    return fallback;
  }
  return ["y", "yes", "д", "да"].includes(answer);
}

async function createPrompter() {
  if (process.argv.includes("--help") || process.argv.includes("-h")) {
    console.log("Usage: npm run setup");
    console.log("Creates .env, installs Python dependencies, and can start PM2.");
    process.exit(0);
  }

  if (process.stdin.isTTY) {
    return readline.createInterface({
      input: process.stdin,
      output: process.stdout,
    });
  }

  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(Buffer.from(chunk));
  }
  const lines = Buffer.concat(chunks).toString("utf8").split(/\r?\n/);
  let index = 0;

  return {
    async question(label) {
      process.stdout.write(label);
      const answer = lines[index] ?? "";
      index += 1;
      process.stdout.write(`${answer}\n`);
      return answer;
    },
    close() {},
  };
}

async function writeEnv(answers) {
  const lines = [
    "# Discord",
    envLine("DISCORD_TOKEN", answers.discordToken),
    envLine("DISCORD_CHANNEL_ID", answers.channelId),
    "",
    "# Server",
    envLine("SERVER_ADDR", answers.serverAddr),
    envLine("POLL_SECONDS", answers.pollSeconds),
    envLine("TZ", answers.timezone),
    "",
    "# Optional",
    envLine("DATA_DIR", answers.dataDir),
    envLine("PROXY_URL", answers.proxyUrl),
    envLine("CONNECT_URL_TEMPLATE", answers.connectUrl),
    envLine("GMOD_ICON_URL", answers.iconUrl),
    envLine("SECRET_PASSPHRASE", answers.adminKey),
    "",
  ];
  await writeFile(path.join(root, ".env"), `${lines.join(os.EOL)}`, "utf8");
}

async function main() {
  const rl = await createPrompter();

  try {
    console.log("Server Status Bot setup");
    console.log("");

    const envPath = path.join(root, ".env");
    if (existsSync(envPath)) {
      const overwrite = await askYesNo(rl, ".env уже есть, перезаписать?", false);
      if (!overwrite) {
        console.log("Ок, .env оставлен как есть.");
      } else {
        await collectAndWriteEnv(rl);
      }
    } else {
      await collectAndWriteEnv(rl);
    }

    const python = await findPython();
    if (!existsSync(venvPython)) {
      console.log("");
      console.log("Создаю .venv...");
      await run(python.command, [...python.argsPrefix, "-m", "venv", ".venv"]);
    }

    console.log("");
    console.log("Ставлю Python-зависимости...");
    await run(venvPython, ["-m", "pip", "install", "-r", "requirements.txt"]);

    console.log("");
    console.log("Проверяю сервер...");
    await run(venvPython, [
      "-c",
      "from server_status_bot.server_query import query_server; print(query_server(__import__('os').environ.get('SERVER_ADDR', '2.26.25.115:25565')))",
    ], {
      env: { ...process.env, SERVER_ADDR: readServerAddrFallback() },
    });

    console.log("");
    const startNow = await askYesNo(rl, "Запустить через PM2 сейчас?", true);
    if (startNow) {
      await run(npxBin, ["--yes", "pm2@7.0.1", "start", "ecosystem.config.cjs"]);
      const save = await askYesNo(rl, "Сохранить PM2 process list?", true);
      if (save) {
        await run(npxBin, ["--yes", "pm2@7.0.1", "save"]);
      }
    }

    console.log("");
    console.log("Готово.");
    console.log("Логи: npm run pm2:logs");
    console.log("Рестарт: npm run pm2:restart");
  } finally {
    rl.close();
  }
}

async function collectAndWriteEnv(rl) {
  const generatedKey = randomBytes(18).toString("base64url");
  const discordToken = await askRequired(rl, "Discord bot token");
  const channelId = await askRequired(rl, "Discord channel ID");
  const serverAddr = await askDefault(rl, "Server address", defaults.serverAddr);
  const pollSeconds = await askDefault(rl, "Poll seconds", defaults.pollSeconds);
  const timezone = await askDefault(rl, "Timezone", defaults.timezone);
  const dataDir = await askDefault(rl, "Data dir", defaults.dataDir);
  const connectUrl = await askDefault(rl, "Connect URL template", defaults.connectUrl);
  const iconUrl = cleanEnvValue(await rl.question("Icon URL (optional): "));
  const proxyUrl = cleanEnvValue(await rl.question("Discord proxy URL (optional): "));
  const adminKey = await askDefault(rl, "Admin command key", generatedKey);

  await writeEnv({
    discordToken,
    channelId,
    serverAddr,
    pollSeconds,
    timezone,
    dataDir,
    connectUrl,
    iconUrl,
    proxyUrl,
    adminKey,
  });
}

function readServerAddrFallback() {
  try {
    const envPath = path.join(root, ".env");
    const text = existsSync(envPath) ? readFileSync(envPath, "utf8") : "";
    const line = text.split(/\r?\n/).find((item) => item.startsWith("SERVER_ADDR="));
    return line ? line.slice("SERVER_ADDR=".length).trim() : defaults.serverAddr;
  } catch {
    return defaults.serverAddr;
  }
}

main().catch((error) => {
  console.error("");
  console.error(error.message);
  process.exit(1);
});
