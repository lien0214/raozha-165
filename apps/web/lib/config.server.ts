/* 伺服器端：啟動後第一次用到時讀 config.yaml（RAOZHA_CONFIG 或往上層找），告訴瀏覽器 api 在哪裡。 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";

export type WebConfig = { apiPort: number; apiUrl: string };

export function parseConfig(text: string): WebConfig {
  const c: Record<string, Record<string, string>> = {};
  let sec = "";
  for (const line of text.split(/\r?\n/)) {
    const s = /^(\w+):\s*(#.*)?$/.exec(line);
    const kv = /^\s+(\w+):\s*(.*?)(\s+#.*)?$/.exec(line);
    if (s) c[(sec = s[1])] = {};
    else if (kv && sec) c[sec][kv[1]] = kv[2].trim().replace(/^["']|["']$/g, "");
  }
  const apiPort = Number(c.ports?.api ?? 8000);
  if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535) throw new Error("config ports.api 不是有效的 port");
  const apiUrl = (c.web?.api_url ?? "").replace(/\/$/, "");
  if (apiUrl && !/^https?:\/\//.test(apiUrl)) throw new Error("config web.api_url 要以 http:// 或 https:// 開頭");
  return { apiPort, apiUrl };
}

function find(): string | null {
  if (process.env.RAOZHA_CONFIG) return process.env.RAOZHA_CONFIG;
  for (let d = process.cwd(); ; d = dirname(d)) {
    if (existsSync(join(d, "config-example.yaml"))) {
      const own = join(d, "config.yaml");
      return existsSync(own) ? own : join(d, "config-example.yaml");
    }
    if (dirname(d) === d) return null;
  }
}

let cached: WebConfig | null = null;
export function webConfig(): WebConfig {
  if (!cached) {
    const p = find();
    cached = p ? parseConfig(readFileSync(p, "utf8")) : { apiPort: 8000, apiUrl: "" };
  }
  return cached;
}
