# Setup guide

This guide takes you from nothing to asking Claude things like *"pull this advertiser's 20
longest-running ads and download the videos"*. It takes about 15 minutes. You don't need a
Facebook account, an API key or any paid service.

You run the server on your own computer. Claude starts it when it needs it, so you only set it
up once.

---

## 1. Install what it needs

You need three things: **Python 3.10 or newer**, **Git**, and an MCP client (**Claude Desktop**
or **Claude Code**). Then, optionally, **ffmpeg**.

### macOS

1. Open **Terminal** (press Cmd+Space and type "Terminal").
2. Install Homebrew if you don't have it. Paste this command, press Enter and follow what it
   prints:
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
3. Install Python and Git:
   ```bash
   brew install python git
   ```
4. Check them. You should see `Python 3.10` or higher:
   ```bash
   python3 --version
   git --version
   ```

### Windows

1. Install Python from <https://www.python.org/downloads/>. On the first screen of the
   installer, **tick "Add python.exe to PATH"** before you click Install.
2. Install Git from <https://git-scm.com/download/win>. The default options are fine.
3. Open **PowerShell** (Start menu, then type "PowerShell") and check both:
   ```powershell
   python --version
   git --version
   ```
   If `python` opens the Microsoft Store instead, Python wasn't added to PATH. Run the
   installer again, choose **Modify**, and tick "Add Python to environment variables".

### Linux

Use your package manager, for example `sudo apt install python3 python3-venv git`.

### Optional: ffmpeg

With ffmpeg installed, `download_ad_media` also reports each video's width, height and
duration. Everything else works without it.

- macOS: `brew install ffmpeg`
- Windows: `winget install ffmpeg`
- Linux: `sudo apt install ffmpeg`

---

## 2. Download and install the server

Pick a folder to keep it in. These commands use your home folder.

### macOS / Linux

```bash
cd ~
git clone https://github.com/sahilcodeslife/meta-ads-library-mcp.git
cd meta-ads-library-mcp
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
```

### Windows (PowerShell)

```powershell
cd ~
git clone https://github.com/sahilcodeslife/meta-ads-library-mcp.git
cd meta-ads-library-mcp
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

If PowerShell says running scripts is disabled when you run `venv\Scripts\activate`, run this
once and try again:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The last command downloads a headless copy of Chromium (about 400 MB). The server uses it to
open the Ad Library the way a normal browser would.

### Check that it starts

```bash
python facebook_ads_mcp_complete.py
```

It should print a line listing four tools (and possibly a FastMCP banner), then wait. That
means it works. Press **Ctrl+C** to stop it. Claude will start it on its own from now on.

### Find the two paths you'll need

Claude needs the full path to the Python inside `venv` and the full path to the server file.
Run this from inside the `meta-ads-library-mcp` folder.

macOS / Linux:
```bash
echo "$(pwd)/venv/bin/python"
echo "$(pwd)/facebook_ads_mcp_complete.py"
```

Windows:
```powershell
"$((Get-Location).Path)\venv\Scripts\python.exe"
"$((Get-Location).Path)\facebook_ads_mcp_complete.py"
```

Copy both lines somewhere. The steps below call them **PYTHON_PATH** and **SERVER_PATH**.

---

## 3. Connect it to Claude

Do **one** of these, depending on which app you use.

### Option A: Claude Desktop

1. Open Claude Desktop, then go to **Settings → Developer → Edit Config**. This opens
   `claude_desktop_config.json` (or the folder it's in).
2. Paste the following, putting your two paths in place of the placeholders. If the file
   already has an `"mcpServers"` section, add only the `"facebook-ads"` entry inside it.

   macOS / Linux example:
   ```json
   {
     "mcpServers": {
       "facebook-ads": {
         "command": "/Users/yourname/meta-ads-library-mcp/venv/bin/python",
         "args": ["/Users/yourname/meta-ads-library-mcp/facebook_ads_mcp_complete.py"]
       }
     }
   }
   ```

   Windows example. In JSON every backslash must be doubled (`\\`):
   ```json
   {
     "mcpServers": {
       "facebook-ads": {
         "command": "C:\\Users\\yourname\\meta-ads-library-mcp\\venv\\Scripts\\python.exe",
         "args": ["C:\\Users\\yourname\\meta-ads-library-mcp\\facebook_ads_mcp_complete.py"]
       }
     }
   }
   ```
3. Save the file, then **quit Claude Desktop completely and reopen it**. On macOS use
   Cmd+Q. On Windows, right-click the icon in the system tray and choose Quit, because
   closing the window leaves it running.
4. In a new chat, open the tools menu (the slider icon in the message box). You should see
   **facebook-ads** with four tools.

### Option B: Claude Code

Run this once in a terminal, with your two paths:

```bash
claude mcp add --scope user facebook-ads -- PYTHON_PATH SERVER_PATH
```

`--scope user` makes it available in every project. Start a new `claude` session and type
`/mcp`. You should see `facebook-ads` listed as connected.

---

## 4. Try it

Paste any of these into a chat:

> Search the US Ad Library for "magnesium sleep" and list the advertisers and their landing
> domains.

> Get the ad records for https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=US&view_all_page_id=PAGE_ID
> and show me the 10 that have run longest.

> Download the videos of those 10 ads into a folder called `ads` on my Desktop.

The four tools:

| tool | what it does |
|---|---|
| `search_ad_library` | keyword search in one country |
| `scrape_ad_library_url` | read any Ad Library link you paste |
| `ad_library_records` | every ad on a page with run dates, days running, format, copy, and video and image links |
| `download_ad_media` | save ads' videos (`.mp4`) and images (`.jpg`) to a folder |

**Getting an advertiser's link:** open <https://www.facebook.com/ads/library/>, search the
brand, click it, and copy the URL from your browser. That "view all ads" link works as pasted.

**Tip for downloads:** video links from Facebook expire after a few hours. The quickest path is
to ask Claude to run `ad_library_records` with `save_to` a file, then `download_ad_media` with
that file. If the links have expired, it fetches fresh ones on its own.

---

## Troubleshooting

**The tools don't show up in Claude.**
- Check the config file is valid JSON: no missing commas or quotes, and on Windows every `\` is
  doubled. Pasting it into <https://jsonlint.com> will show the mistake.
- Make sure you fully quit and reopened Claude Desktop.
- Check both paths. The `command` must be the Python **inside `venv`**, not plain `python`.
- Claude Desktop's logs are under Settings → Developer, or in
  `~/Library/Logs/Claude/` (macOS) and `%APPDATA%\Claude\logs\` (Windows). Open
  `mcp-server-facebook-ads.log`.

**`ModuleNotFoundError: No module named 'fastmcp'` (or `crawl4ai`).**
The config points at the wrong Python. Use the venv path from step 2.

**Browser or Playwright errors.**
Activate the venv again and run `python -m playwright install chromium`.

**A search comes back empty.**
Facebook sometimes slows down automated browsers. Wait a few minutes, or ask Claude to raise
`wait_seconds`. Open the `url` in the reply in a normal browser to check there really are ads.

**Too few results.**
The Ad Library loads more ads as you scroll. Ask Claude to raise `scroll_rounds` to 15 or more.

**Downloads fail with 403 or "expired".**
The signed video links ran out. Ask Claude to download again with the Ad Library link as
`source_url` so it fetches fresh ones.

---

## Updating

```bash
cd ~/meta-ads-library-mcp
git pull
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Then restart Claude.

---

## About the `skills/ad-teardown` folder

That's a Claude Code skill for a full competitor teardown: download, transcribe, break down
and build a research website. It was written for one Linux machine, but the scripts also handle macOS.
The MCP server above doesn't need it.

On a Mac, from the repo folder:

```bash
brew install ffmpeg tmux whisper-cpp
mkdir -p ~/.claude/skills && ln -s "$PWD/skills/ad-teardown" ~/.claude/skills/ad-teardown
```

Download a whisper model (`ggml-large-v3-turbo-q5_0.bin`) and set `WHISPER_MODEL` to its path.
The skill also needs the private `ecom-sauce` connector for the RMBC breakdown, and its docs
mention `/ssd/...` paths: read those as wherever you cloned this repo.
