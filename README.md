# Newsroom alerts on Telegram

This checks a list of news feeds every 15 minutes and sends each new headline to your Telegram, tagged by category (#International, #National, #Business, #Sports, #Entertainment, #Official). It runs on GitHub's free automation, so your computer and phone can be off.

It reads public feeds only. It does not include Reuters, AP, AFP, PTI, ANI or IANS, because those are licensed and have no public feed.

## Setup (about 15 minutes, one time)

### 1. Make your Telegram bot
1. In Telegram, open a chat with **@BotFather** and send `/newbot`.
2. Pick a name and a username. BotFather replies with a **token** (a long string with a colon in it). Keep it private.
3. Decide where alerts should go.
   - **To you directly:** open your new bot and press Start, then send it any message.
   - **To a channel or group:** create it, add the bot as an admin (channel) or member (group), then post one message in it.
4. Find the **chat id**. Open this address in a browser, with your token in place of `YOUR_TOKEN`:
   `https://api.telegram.org/botYOUR_TOKEN/getUpdates`
   Look for `"chat":{"id":` followed by a number. That number is your chat id. Channel and group ids usually start with `-100` or `-`.

### 2. Put the files on GitHub
1. Sign up at github.com (free) and create a new repository. Name it anything.
   - Choose **Public**. The free allowance for private repositories may not cover a check every 15 minutes. Your token is not stored in the files, so a public repository does not expose it.
2. Upload `notify.py`, `feeds.json` and `state.json` with **Add file > Upload files**.
3. Add the automation file. Choose **Add file > Create new file**, type the name `.github/workflows/news.yml` (typing the slashes creates the folders), and paste in the contents of `news.yml` from this folder. Commit it.

### 3. Give GitHub your bot details
1. In the repository, go to **Settings > Secrets and variables > Actions > New repository secret**.
2. Add `TELEGRAM_BOT_TOKEN` with your token.
3. Add `TELEGRAM_CHAT_ID` with your chat id.

### 4. Start it
1. Open the **Actions** tab. If GitHub asks, enable workflows.
2. Choose **News alerts**, then **Run workflow**.
3. Within a minute you should get a "Setup check" message in Telegram listing how many feeds were readable and which were not. The first run sends no headlines, it only records what already exists. New stories come through from then on.

## Changing the feed list
Edit `feeds.json` on GitHub (pencil icon). Each entry has a category, a name and a url. Add `"enabled": false` to switch one off. The `checked` field is a note: `true` means I loaded that feed myself, `false` means the address is from memory and not yet confirmed. The Setup check message tells you which ones fail. Remove or replace those.

## Good to know
- GitHub can delay scheduled runs by several minutes at busy times, so alerts are not instant.
- GitHub may pause scheduled runs on a repository with no activity for a while. If alerts stop, open the Actions tab and re-enable the workflow.
- A few sites block requests from GitHub's servers. Those show up as not readable in the Setup check.
- If too much arrives, lower `MAX_PER_FEED` or `MAX_PER_RUN` in `notify.py`, or switch off the busiest feeds.
- To test on your own computer without Telegram: `python notify.py --print-only`.
- Check each publisher's terms before reposting their headlines or text on Outlook's accounts. Alerts tell you what to look at. They are not permission to republish.

## Topic tags and the cricket filter
Alerts carry the category tag plus topic tags, for example `#National #Delhi` or `#International #China #War`. The rules are in `topics.json`. Each rule has a tag, the categories it applies to, and keywords. A keyword matches whole words in the headline only. Short capitalised words such as US and ICC match only in capitals. Matching is rough, so expect an occasional miss or wrong tag.

- To change what a tag looks for, edit its `keywords` list. The `BigStars` and `Tollywood` lists are starting points and need names added or removed over time.
- A feed can have `"only": ["cricket", "IPL", ...]` in `feeds.json`. The bot then sends only stories whose headline or summary contains one of those words. Sportstar uses this to keep cricket only.
- Switched off in this setup: Moneycontrol, BBC Sport and The Guardian Football.
