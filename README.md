# Morning Launch Guide — ₹0 Phone-Only AI Video Setup

Everything here is copy-paste friendly and built for minimal tapping (use voice typing whenever you want).

---

## 1. Two-Minute Telegram Bot Setup (optional, recommended)
Saves every finished video straight to your Telegram in original quality so your phone storage stays empty.

1. Open Telegram → search **`@BotFather`** → tap **Start**.
2. Send: `/newbot`
3. Give it any display name (e.g., `My Video Bot`) and a username ending in `bot` (e.g., `my_video_01_bot`).
4. Copy the **HTTP API Token** it gives you. *(Keep it private — never share it.)*
5. Search for your **new bot**, open it, and tap **Start** (required so the bot is allowed to message you).
6. To get your numeric **Chat ID**: search **`@userinfobot`** in Telegram → tap **Start** → copy the `Id:` number (looks like `123456789`).

*(If you want videos sent to a **private channel** instead: add your bot as Admin of that channel, forward any message from that channel to `@userinfobot`, and use that `-100...` ID.)*

---

## 2. Kaggle Launch Steps (tomorrow morning)
1. Sign in to **kaggle.com** (free phone verification, no credit card).
2. Create a **New Notebook** → **File → Import Notebook** → upload `WanGP_Kaggle_Telegram.ipynb`.
3. Open **Settings** (right sidebar):
   - **Accelerator:** `GPU T4 x2`
   - **Internet:** `On`
4. *(If using Telegram)* Open **Add-ons → Secrets**, add two secrets, and **toggle both ON**:
   - Name: `TELEGRAM_BOT_TOKEN` → paste token
   - Name: `TELEGRAM_CHAT_ID` → paste numeric ID
5. Run **Cell 1** → wait for `"Step 1 done"`.
6. Run **Cell 2** → wait for `"Step 2 done"` (~3–5 min).
7. Run **Cell 3**:
   - Within ~5 sec, Telegram gets `"WanGP Kaggle connected!"` (confirms your bot works **before** you wait for a render).
   - Wait for the line `Running on public URL: https://....gradio.live` and open it on your phone browser.
   - *(Tip: If Cell 3 shows an import error right after Cell 2, click **Run → Restart & Clear Cell Outputs**, then run **Cell 3** again.)*

---

## 3. Best First Settings Inside WanGP (T4-Friendly)
Don't start with 1080p or huge settings on your first test — prove it works fast first:
- **Start model:** Pick a **distilled / fast** video model first (e.g., **LTX-2.3 / LTX-2.5 Distilled** or **Wan 2.2** with 4-step Lightning/distill LoRA if listed).
- **Orientation for Reels/Shorts:** Vertical `480×832` (fast test) → `720×1280` (final quality once your first test succeeds).
- **Clip length:** Start with **3–5 seconds** (~9–15 min on T4; first run is slower while downloading weights).
- **Save phone space:** Once the video arrives in Telegram, you don't need to download it from Gradio. If a single file exceeds 49 MB, the bot will send you a message so you can grab it from Kaggle's **Output** tab.

---

## 4. Copy-Paste Starter Prompts (9:16 Vertical)

**Cinematic product shot (great sample for local businesses / cafes):**
> Slow cinematic close-up of a steaming hot cup of masala chai poured into a glass on a warm wooden table, soft morning golden sunlight drifting through dust particles, shallow depth of field, smooth slow push-in camera motion, photorealistic, 4k look, no text, no watermark.

**Atmospheric hook for Hindi/Hinglish storytelling Shorts:**
> Wide night shot of an empty misty Indian railway station platform under warm glowing streetlamps, light rain falling slowly, subtle fog drifting across the tracks, cinematic moody lighting, slow forward dolly camera, realistic film grain, no text.

**Clean fashion / jewelry showcase (for Instagram seller samples):**
> Soft luxury studio shot of a traditional gold necklace rotating gently on dark matte velvet, delicate sparkles catching warm spotlight reflections, ultra-sharp macro detail, slow smooth camera movement, no text, no logo.

**Calm nature / motivational B-roll:**
> Aerial drone shot gliding slowly over calm green mountain hills at sunrise, golden mist lifting from the valley, crisp peaceful morning atmosphere, smooth cinema camera, photorealistic, no text.

---

## 5. Fast ₹ Outreach Message (Track A — copy-paste after Video #1)
Make **1 free 15–30 sec sample Reel** for a local shop/salon/cafe/online seller using **YouTube Create** (your voiceover + captions + 1 AI hook clip + their real photos), then send:

> Hi [Name], I made a quick sample Reel for [Shop Name] so you can see how your page can look with cinematic visuals + clean captions. Feel free to post it — no charge! If you'd like regular Reels for your Instagram/WhatsApp status, I do single Reels for ₹400 or a 10-Reel monthly pack for ₹3,000. Let me know if you want the HD file!

---

## 6. Two-Minute Reminder on Editing
- Use **YouTube Create** (free, no watermark, works in India, one-tap auto-captions) or **VN Video Editor**.
- Always send final videos to **Telegram Saved Messages → Attach → File** to keep full original quality and free up phone storage.
