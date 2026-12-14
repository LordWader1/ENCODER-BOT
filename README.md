# 🎬 Advanced Telegram Video Encoder, Compressor & Media Processing Bot

A production-ready, asynchronous Telegram Video Encoder, Compressor, and Media Processing Bot built with **Python 3.11+**, **Pyrofork**, **FFmpeg / FFprobe**, and **MongoDB (Motor)**.

---

## ✨ Features

- **Video Encoding Engine**: H.264 (`libx264`), H.265 (`libx265`), and AV1 (`libsvtav1` with automatic `libaom-av1` / `librav1e` fallback), MP4 / MKV / AVI output, CRF (presets + custom), CBR/VBR bitrates, UltraFast–VerySlow presets, 8-bit & true 10-bit encoding, resolution scaling without upscaling, FastStart MP4, HW acceleration detection (`nvenc`, `qsv`, `vaapi`, including AV1) with automatic software fallback, and estimated output size.
- **Audio Encoding & `/af` Track Rearrangement**: AAC, AC3, OPUS, MP3, FLAC, stream copy, audio removal, custom bitrate/sample rate/channels (Mono, Stereo, 5.1), volume & positive/negative sync adjustments, and interactive stream reordering + default track selection.
- **Subtitles & Force Subtitle**: SRT, ASS, SSA, VTT support; soft-copy (auto-skipping incompatible bitmap streams in MP4), burn-in hardcoding, stream extraction, external subtitle uploads, and persistent per-user/global Force Subtitle preferences.
- **Watermarks & Metadata**: Static or moving text and image watermarks with opacity, font size, position, margins, and display time windows; full metadata editing and metadata stripping.
- **Direct Downloads (`/ddl`), Batch (`/batch`) & Video Merge (`/merge`)**: SSRF-protected HTTP/HTTPS downloading with redirect validation, progress bars, quota-enforced batch queues, and interactive video concatenation (`Fast Stream Copy` with automatic normalized `Re-Encode` fallback).
- **High-Scale Architecture**: Motor MongoDB connection pooling (`pool=5..100`), short-TTL settings/admin/group caching, throttled `last_active` writes, streaming cursor broadcasts (`batch_size=500`), bounded sliding-window rate limiting, max queue depth protection, and periodic eviction of expired sessions/temp files.
- **Free, Premium & Admin Membership**: Atomic daily quota tracking across private chats, groups, `/ddl`, and `/batch`; dynamic runtime limit & per-function access control for normal users via `/admin` / `/limits` without redeploying.
- **Access & Role Controls**: Live admin toggles to close/open **Bot PM Tasks** (restricting normal users to authorized groups only), **Inline Mode**, and **Group Mode**, plus owner-editable per-admin permissions.
- **Group Authorization & Administration**: Owner/admin-controlled `/authorize` and `/unauthorize`, per-group `/groupsettings`, delivery modes (group, private, ask), and callback owner protection.
- **Force Subscription**: Mandatory multi-channel subscription checks via `getChatMember` (global and per-group).
- **Telegram Inline Mode**: `@YourBotUsername` quick reference cards and workflow prompts.
- **Heroku & Docker Ready**: Includes `Procfile`, `app.json`, `Dockerfile`, `runtime.txt`, and `requirements.txt`.

---

## 🖼️ Feature Screenshots (Placeholders)

- `[Screenshot: Interactive Encoding Menu & FFprobe Media Summary]`
- `[Screenshot: Audio Track Rearrangement (/af) Inline Keyboard]`
- `[Screenshot: Admin Dashboard (/admin) & Live System Metrics]`
- `[Screenshot: Authorized Group Encoding & Delivery Modes]`

---

## 🛠️ Technology Stack

- **Python 3.11** (`asyncio` non-blocking architecture)
- **Pyrofork** + **TgCrypto-Pyrofork** (MTProto Telegram API)
- **FFmpeg** & **FFprobe** (non-blocking subprocesses with `-progress pipe:1`)
- **MongoDB** & **Motor** (persistent async storage & atomic quota updates)
- **aiohttp**, **psutil**, **Pillow**, **python-dotenv**, **speedtest-cli**

---

## 📋 Complete Command List

### User Commands
| Command | Description |
|---|---|
| `/start` | Welcome message and interactive home menu |
| `/help` | Full command list and feature guide |
| `/encode` | Encode replied video or document |
| `/dl` | Download and encode replied Telegram media |
| `/ddl <url>` | Download and encode from a direct HTTP/HTTPS URL |
| `/batch` | Interactive batch queue for multiple files and URLs |
| `/merge` | Merge multiple videos/URLs into one output video |
| `/af` | Rearrange, set default, or remove audio tracks |
| `/settings` | Configure persistent personal encoding defaults |
| `/mystats` | View daily usage, remaining quota, and membership tier |
| `/status` | Display CPU, RAM, Disk, uptime, workers, and queue |
| `/queue` | Display active and pending encoding jobs |
| `/cancel [job_id]` | Cancel an active or queued job |
| `/speedtest` | Measure server download, upload, and latency |
| `/id` | Display your User ID, Chat ID, and Group ID |
| `/groupinfo` | Display group authorization and bot permissions |

### Group Commands
| Command | Description |
|---|---|
| `/authorize` | Authorize the current group (Bot Admins only) |
| `/unauthorize` | Revoke group authorization with confirmation (Bot Admins only) |
| `/groupsettings` | Configure group delivery mode, codecs, formats, and limits |
| `/groups` | List all authorized groups (Bot Admins only) |

### Admin Commands
| Command | Description |
|---|---|
| `/admin` | Open the interactive Admin Dashboard |
| `/users` | Search, ban/unban, inspect, or reset user quotas |
| `/limits` | Dynamically edit Free & Premium limits |
| `/forcesub` | Manage mandatory subscription channels and message |
| `/broadcast` | Broadcast text or media to users or groups |
| `/stats` | Daily, weekly, and monthly reports & compression savings |
| `/maintenance` | Toggle maintenance mode, access controls, stop/cancel jobs |
| `/access` | Open Bot PM, Inline Mode & Group access controls |
| `/pmmode [on\|off]` | Open or close Bot PM task execution for regular users |
| `/inlinemode [on\|off]` | Open or close Telegram inline mode access |
| `/restart` | Gracefully stop workers and exit for supervisor restart |

---

## 🚀 Installation & Setup

### 1. Prerequisites
- **Python 3.11+**
- **FFmpeg & FFprobe**
  - **Ubuntu/Debian:** `sudo apt update && sudo apt install -y ffmpeg`
  - **macOS:** `brew install ffmpeg`
  - **Windows:** Download from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) and add `bin/` to your system `PATH`.
- **MongoDB Database**: Create a free cluster on [MongoDB Atlas](https://www.mongodb.com/atlas) and copy your connection string (`MONGO_URI`).
- **Telegram Credentials**:
  - Get `API_ID` and `API_HASH` from [my.telegram.org](https://my.telegram.org).
  - Create a bot and get `BOT_TOKEN` from [@BotFather](https://t.me/BotFather).

### 2. Local Installation
```bash
git clone https://github.com/your-username/video-encoder-bot.git
cd video-encoder-bot
python -m venv venv
# Windows: venv\Scripts\activate
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API_ID, API_HASH, BOT_TOKEN, MONGO_URI, OWNER_ID
python bot.py
```

---

## ☁️ Heroku Deployment Guide (Beginner-Friendly)

### Important Notes on Heroku & File Sizes
- **MTProto Limit**: Pyrofork uses Telegram's MTProto API, which supports bot file transfers up to ~2,000 MiB (~2 GB). The default `1800` MB Free/Premium limit stays safely under this ceiling.
- **Heroku Dyno Storage & Memory**: Heroku Eco/Basic dynos have **512 MB RAM** and limited ephemeral `/tmp` disk space that resets on dyno restarts. All persistent state (users, groups, limits, jobs) is stored in **MongoDB**, and temporary files are cleaned up automatically after each job. For large >1 GB files, use a VPS or Docker host with sufficient disk and RAM, or Heroku Performance dynos.

### Option A: Deploy via Heroku CLI + Buildpacks
1. Install the [Heroku CLI](https://devcenter.heroku.com/articles/heroku-cli) and log in:
   ```bash
   heroku login
   ```
2. Create your app:
   ```bash
   heroku create my-video-encoder-bot
   ```
3. Add the **FFmpeg buildpack** BEFORE the **Python buildpack**:
   ```bash
   heroku buildpacks:add https://github.com/jonathanong/heroku-buildpack-ffmpeg-latest.git
   heroku buildpacks:add heroku/python
   ```
4. Set required Config Vars:
   ```bash
   heroku config:set API_ID=12345678 API_HASH=your_hash BOT_TOKEN=your_token MONGO_URI="your_mongo_uri" OWNER_ID=123456789 BOT_USERNAME=YourBotUsername
   ```
5. Push and start the worker dyno (note: `Procfile` uses `worker`, not `web`!):
   ```bash
   git push heroku main
   heroku ps:scale worker=1
   heroku logs --tail
   ```

### Option B: Docker Deployment (Heroku Container Registry or VPS)
```bash
docker build -t video-encoder-bot .
docker run -d --env-file .env --name encoder-bot video-encoder-bot
```

---

## 🤖 BotFather Configuration

1. Open `@BotFather` -> `/mybots` -> select your bot.
2. **Inline Mode**: Go to **Bot Settings → Inline Mode → Turn on** (required for `@YourBotUsername` inline queries).
3. **Group Privacy**: Go to **Bot Settings → Group Privacy → Turn off** if you want the bot to observe replies/media seamlessly in groups, or keep it enabled since all commands start with `/`.
4. **Allow Groups**: Ensure **Bot Settings → Allow Groups** is turned on.

---

## 🔐 Usage Guides

### Group Authorization
1. Add the bot to your Telegram group or supergroup (grant admin rights if you want it to manage messages cleanly).
2. A bot owner or authorized bot administrator runs `/authorize` inside the group.
3. Group admins can run `/groupsettings` to configure delivery mode (`Group`, `Private`, or `Ask`), allowed codecs/formats, and per-group limits.
4. To revoke access, a bot admin runs `/unauthorize` and confirms.

### Force Subscription Setup
1. Add your bot as an **Administrator** in your required public or private Telegram channel(s).
2. Run `/forcesub` (or `/admin` → **Force Sub**).
3. Tap **Add Channel** and send: `channel_id | invite_url | button_label`.
4. Tap **Force Sub: Disabled** to toggle it **Enabled**.
5. To enable group-specific force subscription, use `/groupsettings`.

### Admin Panel, Premium & Free Limits
- Run `/admin` to access the full dashboard.
- **Free/Premium Limits**: Tap **Free/Prem Limits** (or run `/limits`) to edit file size, daily job count, concurrency, batch size, maximum video duration (`free_max_duration_sec`), and allowed codecs (`H.264`, `H.265`, `AV1`) / formats / resolutions live in MongoDB without redeploying.
- **Normal User Function Limits**: Inside `/limits` → **🎛️ Free Functions**, admins can toggle individual features for normal (free) users: Direct URL (`/ddl`), Batch (`/batch`), Merge Files (`/merge`), Audio Rearrangement (`/af`), Subtitles, Watermark, Metadata, Advanced Settings, 10-bit Encoding, and Custom Resolution, as well as **Free Conc** (strict 1-task-at-a-time default, editable live) and **Free Merge** clip limits.
- **Bot PM & Inline Access Controls**: Inside `/admin` → **Access & Maint** (or `/access`, `/pmmode [on|off]`, `/inlinemode [on|off]`), admins with `manage_access` permission can close Bot PM task execution (allowing regular users to run tasks only in authorized groups) or close Inline Mode live.
- **Admin Roles & Permissions**: In `/admin` → **Admin Roles**, the Owner can add/remove `super_admin` or `moderator` accounts and tap any non-owner admin to toggle granular permissions (including `manage_access`).
- **Premium Management**: Use **Users** or **Premium** in `/admin` to grant timed (e.g., 30 days), extended, or permanent premium access, or remove premium status.

---

## ⚙️ Environment Variables Reference

See [.env.example](.env.example) for the full template. Key variables include:

| Variable | Description | Default |
|---|---|---|
| `API_ID`, `API_HASH`, `BOT_TOKEN` | Telegram MTProto & BotFather credentials | Required |
| `MONGO_URI`, `DATABASE_NAME` | MongoDB connection string & DB name | `video_encoder` |
| `OWNER_ID`, `ADMIN_IDS` | Owner ID and comma-separated initial admin IDs | Required |
| `BOT_USERNAME`, `LOG_CHANNEL` | Bot username (without `@`) and optional log channel ID | Optional |
| `TEMP_DIR`, `TIMEZONE` | Temp processing folder and daily quota reset timezone | `/tmp/video_encoder`, `UTC` |
| `FREE_MAX_FILE_SIZE_MB`, `FREE_DAILY_FILE_LIMIT`, `FREE_MAX_CONCURRENT_JOBS`, `FREE_MAX_BATCH_SIZE` | Initial Free tier defaults (editable live in `/limits`) | `1800`, `5`, `1`, `5` |
| `PREMIUM_MAX_FILE_SIZE_MB`, `PREMIUM_DAILY_FILE_LIMIT`, `PREMIUM_MAX_CONCURRENT_JOBS`, `PREMIUM_MAX_BATCH_SIZE` | Initial Premium tier defaults (`0` = unlimited daily) | `1800`, `0`, `2`, `10` |
| `GROUP_MODE_ENABLED`, `GROUP_AUTH_REQUIRED`, `GROUP_DELIVERY_MODE`, `GROUP_MAX_CONCURRENT_JOBS` | Group mode & delivery defaults | `True`, `True`, `ask`, `2` |
| `PM_MODE_ENABLED`, `INLINE_MODE_ENABLED` | Initial Bot PM task & Inline mode availability | `True`, `True` |
| `MAX_CONCURRENT_JOBS`, `MAX_FFMPEG_PROCESSES`, `MAX_ENCODING_DURATION` | Global worker & FFmpeg concurrency limits | `2`, `2`, `7200` |
| `MAINTENANCE_MODE` | Start bot in maintenance mode | `False` |

---

## 🧪 Running Tests

Install dependencies and run the unit & acceptance test suite:
```bash
pip install -r requirements.txt
pytest -v
```

---

## 🩺 Troubleshooting

- **FFmpeg not found**: Verify the FFmpeg buildpack is listed **before** `heroku/python` (`heroku buildpacks`), or use the provided `Dockerfile`.
- **Bot not responding in group**: Confirm the group is authorized with `/authorize` and check `/groupinfo`.
- **Private delivery fails in groups**: Telegram prevents bots from messaging users who have never started the bot privately. Users should tap the provided **Start Bot Privately** link first.
- **MongoDB connection timeout**: Whitelist `0.0.0.0/0` in MongoDB Atlas Network Access for Heroku dynamic IPs.

---

## 🔒 Security Notes

- Never commit `.env` or `*.session` files.
- `/ddl` and `/batch` validate URLs against SSRF (blocking `localhost`, loopback, private RFC1918 ranges, link-local metadata `169.254.169.254`, and unsafe redirects).
- FFmpeg always executes via `asyncio.create_subprocess_exec` without `shell=True`, and custom FFmpeg parameters are strictly whitelisted.
- Inline callbacks verify job ownership / admin authorization to prevent unauthorized tampering in groups.
