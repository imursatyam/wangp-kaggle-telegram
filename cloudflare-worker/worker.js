/**
 * Cloudflare Worker: Telegram Bot Webhook -> GitHub Actions -> Kaggle T4 x2
 *
 * Free tier: 100,000 requests/day, no credit card, never sleeps.
 *
 * Required Cloudflare Worker Secrets / Variables:
 *   TELEGRAM_BOT_TOKEN  - Bot token from @BotFather
 *   TELEGRAM_CHAT_ID    - Your numeric Telegram chat ID (only this ID is accepted)
 *   GH_TOKEN            - Fine-grained GitHub PAT with Actions: Read & Write on this repo
 *   GH_REPO             - e.g. "imursatyam/wangp-kaggle-telegram"
 *   GH_WORKFLOW         - "run_video.yml"
 *   TG_WEBHOOK_SECRET   - (optional) random string passed to Telegram setWebhook secret_token
 */

const VALID_PRESETS = new Set(["fast", "hy", "ltx", "ltx23"]);

async function tgSend(token, chatId, text) {
  await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text: text.slice(0, 3900) }),
  });
}

function parsePromptAndFlags(raw) {
  let text = raw.trim();
  let preset = "fast";
  let resolution = "704x1280";
  let seconds = "6";
  let upscale_1080 = true;

  // Support optional prefix flags like: /ltx /sec 8 /res 480x832 /raw your prompt...
  while (text.startsWith("/")) {
    const mPreset = text.match(/^\/(fast|hy|ltx23|ltx)\b\s*/i);
    if (mPreset) {
      const p = mPreset[1].toLowerCase();
      if (VALID_PRESETS.has(p)) preset = p;
      text = text.slice(mPreset[0].length);
      continue;
    }
    const mSec = text.match(/^\/sec\s+(\d{1,2})\b\s*/i);
    if (mSec) {
      const n = Math.max(2, Math.min(12, parseInt(mSec[1], 10)));
      seconds = String(n);
      text = text.slice(mSec[0].length);
      continue;
    }
    const mRes = text.match(/^\/res\s+(\d{3,4}x\d{3,4})\b\s*/i);
    if (mRes) {
      resolution = mRes[1].toLowerCase();
      text = text.slice(mRes[0].length);
      continue;
    }
    if (/^\/raw\b\s*/i.test(text)) {
      upscale_1080 = false;
      text = text.replace(/^\/raw\b\s*/i, "");
      continue;
    }
    break;
  }

  // If user chose ltx/hy and didn't override resolution, keep a safer T4 default
  if ((preset === "hy" || preset === "ltx" || preset === "ltx23") && !/\/res\s/i.test(raw)) {
    resolution = "480x832";
  }

  return { prompt: text.trim(), preset, resolution, seconds, upscale_1080 };
}

async function ghFetch(env, path, opts = {}) {
  const url = `https://api.github.com/repos/${env.GH_REPO}${path}`;
  return fetch(url, {
    ...opts,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "wangp-telegram-relay",
      "X-GitHub-Api-Version": "2022-11-28",
      ...(opts.headers || {}),
    },
  });
}

export default {
  async fetch(request, env) {
    if (request.method === "GET") {
      return new Response("WanGP Telegram Relay is alive.", { status: 200 });
    }
    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405 });
    }

    // Optional webhook authenticity check
    if (env.TG_WEBHOOK_SECRET) {
      const hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
      if (hdr !== env.TG_WEBHOOK_SECRET) {
        return new Response("Forbidden", { status: 403 });
      }
    }

    let update;
    try {
      update = await request.json();
    } catch {
      return new Response("Bad JSON", { status: 400 });
    }

    const msg = update.message;
    if (!msg || !msg.text) {
      return new Response("OK", { status: 200 });
    }

    const chatId = String(msg.chat?.id ?? "");
    if (chatId !== String(env.TELEGRAM_CHAT_ID)) {
      return new Response("OK", { status: 200 });
    }

    const text = msg.text.trim();
    const low = text.toLowerCase();
    const workflow = env.GH_WORKFLOW || "run_video.yml";

    if (low === "/start" || low === "/help") {
      await tgSend(
        env.TELEGRAM_BOT_TOKEN,
        chatId,
        "Auto-Kaggle Video Bot READY!\n\n" +
          "Just send any prompt text (or voice-type) and I will:\n" +
          "1. Start a private Kaggle GPU T4 x2 run\n" +
          "2. Render the clip + upscale to 1080x1920\n" +
          "3. Send the .mp4 straight back here\n" +
          "4. Auto-stop the GPU when done\n\n" +
          "Optional prefixes:\n" +
          "/fast (default, Wan 2.2 5B 3-step)\n" +
          "/hy (Hunyuan 1.5 LightX2V)\n" +
          "/ltx (LTX-2.0 Q4 w/ audio)\n" +
          "/ltx23 (LTX-2.3 Q4 w/ audio)\n" +
          "/sec 8  (2-12s)\n" +
          "/res 480x832  (or 704x1280)\n" +
          "/raw  (skip 1080p upscale)\n\n" +
          "Example:\n/fast /sec 8 Girl walking on misty moonlit sea\n\n" +
          "Commands: /status | /stop"
      );
      return new Response("OK", { status: 200 });
    }

    if (low === "/status") {
      const r = await ghFetch(env, `/actions/workflows/${workflow}/runs?per_page=1`);
      if (!r.ok) {
        await tgSend(env.TELEGRAM_BOT_TOKEN, chatId, `GitHub status check failed (HTTP ${r.status}).`);
        return new Response("OK", { status: 200 });
      }
      const data = await r.json();
      const run = data.workflow_runs?.[0];
      if (!run) {
        await tgSend(env.TELEGRAM_BOT_TOKEN, chatId, "No video jobs triggered yet.");
      } else {
        await tgSend(
          env.TELEGRAM_BOT_TOKEN,
          chatId,
          `Latest job:\nStatus: ${run.status} (${run.conclusion || "running"})\nLink: ${run.html_url}`
        );
      }
      return new Response("OK", { status: 200 });
    }

    if (low === "/stop") {
      const r = await ghFetch(env, `/actions/workflows/${workflow}/runs?per_page=5`);
      if (!r.ok) {
        await tgSend(env.TELEGRAM_BOT_TOKEN, chatId, `Could not query runs (HTTP ${r.status}).`);
        return new Response("OK", { status: 200 });
      }
      const data = await r.json();
      const active = (data.workflow_runs || []).filter(
        (x) => x.status === "queued" || x.status === "in_progress"
      );
      if (!active.length) {
        await tgSend(env.TELEGRAM_BOT_TOKEN, chatId, "No active GitHub watcher running right now.");
        return new Response("OK", { status: 200 });
      }
      for (const run of active) {
        await ghFetch(env, `/actions/runs/${run.id}/cancel`, { method: "POST" });
      }
      await tgSend(
        env.TELEGRAM_BOT_TOKEN,
        chatId,
        `Cancelled ${active.length} watcher run(s).\nNote: Kaggle's public CLI cannot kill an already-running GPU kernel mid-frame — it auto-stops right after the current clip finishes (or at 90m max). To kill it instantly, tap Active Events -> Stop on Kaggle.`
      );
      return new Response("OK", { status: 200 });
    }

    // Parse prompt and optional flags, then trigger GitHub Actions
    const parsed = parsePromptAndFlags(text);
    if (!parsed.prompt) {
      await tgSend(env.TELEGRAM_BOT_TOKEN, chatId, "Add a prompt after your flags, e.g.:\n/fast /sec 8 Girl walking on misty moonlit sea");
      return new Response("OK", { status: 200 });
    }

    const dispatch = await ghFetch(env, `/actions/workflows/${workflow}/dispatches`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ref: "main",
        inputs: {
          prompt: parsed.prompt,
          preset: parsed.preset,
          resolution: parsed.resolution,
          seconds: parsed.seconds,
          upscale_1080: parsed.upscale_1080,
        },
      }),
    });

    if (dispatch.status === 204 || dispatch.ok) {
      await tgSend(
        env.TELEGRAM_BOT_TOKEN,
        chatId,
        `Trigger sent! Starting Kaggle GPU...\nPreset: /${parsed.preset} | ${parsed.resolution} | ${parsed.seconds}s | 1080p: ${parsed.upscale_1080}\nPrompt: ${parsed.prompt.slice(0, 180)}`
      );
    } else {
      const err = await dispatch.text();
      await tgSend(
        env.TELEGRAM_BOT_TOKEN,
        chatId,
        `Failed to trigger GitHub Actions (HTTP ${dispatch.status}): ${err.slice(0, 250)}`
      );
    }

    return new Response("OK", { status: 200 });
  },
};
