# Auto-Start Setup: Telegram Message → Kaggle GPU → Video Back in Telegram (₹0)

Once you finish this **one-time 5-minute setup**, you never need to open Kaggle or Chrome again to generate a video:

```
You message your Telegram bot (prompt)
   → Cloudflare Worker (free, always awake, no card)
   → GitHub Actions (free, holds secrets safely)
   → Kaggle GPU T4 x2 (private run, renders video, AUTO-STOPS immediately when done!)
   → Finished 1080×1920 .mp4 sent straight back to your Telegram bot
```

---

## Step 1 — Get your Kaggle API key (1 min)
1. Open **kaggle.com/settings** → scroll to **API** → tap **Create New Token** (downloads `kaggle.json`).
2. Inside `kaggle.json`, you'll see two values: `username` and `key`. *(Keep `key` secret — never paste it into chat or public code.)*

---

## Step 2 — Add 4 Secrets in GitHub (1 min)
Open: **https://github.com/imursatyam/wangp-kaggle-telegram/settings/secrets/actions**

Add these **4 Repository secrets**:
- `KAGGLE_USERNAME` → `username` from `kaggle.json`
- `KAGGLE_KEY` → `key` from `kaggle.json`
- `TELEGRAM_BOT_TOKEN` → token from `@BotFather`
- `TELEGRAM_CHAT_ID` → your numeric ID from `@userinfobot`

*(Note: Test it first right from GitHub! Open the **Actions** tab → **Run Kaggle Video Job** → **Run workflow** → enter a test prompt!)*

---

## Step 3 — Create a fine-grained GitHub Token for the Worker (1 min)
1. Open **github.com/settings/tokens?type=beta** → **Generate new token**.
2. **Repository access:** *Only select repositories* → `imursatyam/wangp-kaggle-telegram`.
3. **Repository permissions:** **Actions → Read and write** (leave everything else off).
4. Copy the generated `github_pat_...` token.

---

## Step 4 — Deploy the Free Cloudflare Worker (2 min, no card)
1. Sign up free at **dash.cloudflare.com** (no credit card required).
2. Go to **Workers & Pages → Create → Worker** → paste the code from `cloudflare-worker/worker.js` → tap **Deploy**.
3. Copy your Worker URL (looks like `https://your-worker.your-name.workers.dev`).
4. Open **Settings → Variables and Secrets** on that Worker and add:
   - `TELEGRAM_BOT_TOKEN` (Secret)
   - `TELEGRAM_CHAT_ID` (Secret)
   - `GH_TOKEN` (Secret) → your `github_pat_...` token from Step 3
   - `GH_REPO` (Text) → `imursatyam/wangp-kaggle-telegram`
   - `GH_WORKFLOW` (Text) → `run_video.yml`
   - `TG_WEBHOOK_SECRET` (Secret) → any random password-like letters/numbers (e.g. `my_secret_9x2k7p`)

---

## Step 5 — Connect Telegram to your Worker (10 sec)
Open this single URL in your phone browser (replacing the 3 capitalized placeholders):

```
https://api.telegram.org/botYOUR_BOT_TOKEN/setWebhook?url=YOUR_WORKER_URL&secret_token=YOUR_TG_WEBHOOK_SECRET
```

You should see: `{"ok":true,"result":true,"description":"Webhook was set"}`

---

## Done! How to Use From Telegram
- **Simple:** Just type or voice-type any prompt → starts Kaggle automatically → video arrives back → **GPU stops automatically when done!**
- **With flags:**
  - `/fast /sec 8 Girl walking on misty moonlit sea` *(default: Wan 2.2 FastWan 5B, 3 steps, 704×1280 → upscaled to 1080×1920)*
  - `/ltx /sec 4 Rainy neon street with ambient rain sound` *(LTX-2.0 Distilled GGUF Q4, with audio)*
  - `/ltx23 /sec 4 ...` *(LTX-2.3 Distilled GGUF Q4, with audio)*
  - `/hy /sec 4 ...` *(HunyuanVideo 1.5 LightX2V)*
  - `/res 480x832` *(faster base res)* · `/raw` *(skip 1080p FFmpeg upscale)*
- **Status / Stop:**
  - `/status` → shows the latest job status + link
  - `/stop` → cancels the GitHub Actions watcher immediately

### Honest note on `/stop`
Every Kaggle job **auto-exits immediately** once your video finishes (and has a **90-minute hard cap** `-t 5400`), so idle quota is never wasted. Because Kaggle's public CLI has no `cancel` command for a mid-run batch kernel by slug, `/stop` cancels the GitHub watcher right away; if you ever need to kill a run *mid-frame*, open Kaggle → **Active Events → Stop**.
