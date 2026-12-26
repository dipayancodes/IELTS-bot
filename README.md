# IELTS Bot (Python)

discord.py 2.x · slash commands · cogs · SQLite (`data/bot.db`, created automatically).

## Run
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env     # put your token in .env
python bot.py
```
Invite with scopes `bot` + `applications.commands` and the **Administrator** permission. Put the bot's role **at the top** of the role list.
In the Developer Portal → Bot → turn on **Server Members Intent** (welcome messages, member logs).
Keep the bot running 24/7 (a small VPS or similar) for the automation to work.

## One-time setup (admins)
1. `/rolesetup` then `/channelsetup`: build roles and channels (safe to re-run).
2. `/verifypanel`, `/rolespanel`, `/rulespanel`, `/serverguidepanel`, `/membersguidepanel`, `/faqpanel`: post the information panels.
3. **`/automate`**: switches on daily practice, live leaderboard, live timetable, ticket panel, application panels and score-claim info in one go.

## What runs by itself after that
| Feature | How |
|---|---|
| Welcome message | on every new member |
| XP + rank roles | 15-25 XP per message (1/min), 5 XP/min studying with others in voice; Newcomer → Distinguished Scholar; level-up posts |
| Live leaderboard | refreshes every 10 min |
| Daily practice | at `DAILY_HOUR` (default 08:00 in `TZ_NAME`): writing prompt, cue card, word of the day, listening and reading tip, hub post pinging *Daily Practice*, answer threads |
| Streaks | 🔥 button on the daily hub post, +25 XP |
| Class reminders | 30 min before and at start, pings *Class Alerts / Mock Tests / Events* |
| Live timetable | next 14 days, refreshes after every change |
| Server logs | joins, leaves, bans, roles, nicknames, channels, deletes, edits, voice, invites, boosts, commands, verification |
| Anti-spam | flooding, mass mentions (and invite links if `MESSAGE_CONTENT=1`) → delete + 10 min timeout + case |
| Weekly challenge | every Monday: a new challenge with a ✅ button (+100 XP), pings *Events* |
| Student of the Week | every Monday: top XP earner of last week (students only) gets the role, a post and 200 XP |
| Band calculator | button panel in band-score-calculator |
| Raid protection | 8 joins in 20 s turns on protection mode for 15 min: young accounts are turned away, invites paused, staff alerted |
| Scam filter | removes look-alike Discord/Steam links, scam bait and @everyone+link; 1 h timeout (needs `MESSAGE_CONTENT=1`) |
| Study rooms | join the ➕ Create channel, get a private voice room that deletes itself when empty |
| Backups | database copied daily to `data/backups/` (last 14 kept) |
| Error alerts | unexpected errors are posted to mod-chat (max one per 30 s) |
| Onboarding | 🎯 button: pick test, target band, weakest skill and test date, get the matching roles, a starter plan and +50 XP |
| Test-date reminders | DMs at 30, 14, 7, 3, 1 days and on test day; timing roles update by themselves |
| Invite tracking | records who invited whom; an invite counts after the person verifies and stays 3 days (+100 XP, milestone bonuses) |
| Tickets | private threads in help-desk, claim/close buttons, transcript saved |

## Commands
| Command | Who |
|---|---|
| `/ping` `/rank` `/leaderboard` `/streak` `/streaks` | everyone |
| `/feedback` `/ask` | everyone: AI writing feedback (3/day) and AI tutor (10/day), only when `GROQ_API_KEY` is set |
| `/aistatus` `/aitoggle` | administrators: usage today, pause or resume AI |
| `/profile` `/progress add` `show` `undo` `/testdate set` `show` `clear` | everyone: profile, score tracker with trend bars, test-date countdown |
| `/invites` `/invitetop` | everyone: your invites and the leaderboard |
| `/whoinvited` `/onboardingpanel` | staff / administrators |
| `/room lock` `unlock` `limit` `rename` `invite` `kick` `transfer` | owner of a temporary study room |
| `/lockdown` `/unlock` `/status` | moderators: emergency lockdown, end it, bot health |
| `/security status` `accountage` `raidtrigger` `/roomsetup` `/backupnow` | administrators |
| `/band` `/rawscore` `/bandneeded` | everyone: overall band, raw score to band, what you need in your last skill |
| `/suggest` | everyone: idea goes to suggestions with 👍/👎 voting |
| `/buddy post` `/buddy match` `/buddy remove` | everyone: study buddy or speaking partner cards |
| `/weekxp` | everyone: this week's top XP |
| `/giveaway start` `end` `reroll` `list` | Events staff & moderators |
| `/poll` `/suggestion` `/sotw` | staff: native poll, set suggestion status, crown a Student of the Week |
| `/weeklysetup` `/weeklyoff` | administrators |
| `/homework` | everyone: opens a form; teachers press **Mark**, the student gets band + feedback |
| `/scoreclaim` | everyone: share a result with proof; staff approve → Achiever role + announcement |
| `/class schedule` `/class list` `/class cancel` | teachers & event staff (list: everyone) |
| `/warn` `/timeout` `/untimeout` `/kick` `/ban` `/unban` `/warnings` `/purge` `/slowmode` | moderators |
| `/clearwarnings` `/givexp` | administrators |
| `/automate` `/dailysetup` `/dailyoff` `/dailynow` `/timetablesetup` `/ticketpanel` `/applypanel` `/welcometest` | administrators |
| `/rolesetup` `/channelsetup` `/fetch` `/verifypanel` `/*panel` | administrators |

Staff applications (teacher, helper, moderator, content creator, designer) → form → review in **staff-hiring** → Accept gives the role.

## `.env`
`DISCORD_TOKEN` (required) · `GUILD_ID` (instant command updates) · `TZ_NAME` (default `Asia/Kolkata`) · `DAILY_HOUR` (default `8`) · `MESSAGE_CONTENT=1` (optional, also switch on **Message Content Intent**).

## AI (optional)
Put `GROQ_API_KEY=...` in `.env` (never in code, never in chat) and restart. Model: `openai/gpt-oss-120b` (change with `AI_MODEL`).
Fair use is built in: per-member daily limits, a server-wide daily cap, a 20 s cooldown, input size limits, and failed requests are not counted. Without a key, AI commands simply say they aren't switched on.

## Customising
- `core/bank.py`: add prompts, cue cards, words and tips; they rotate automatically.
- `core/content.py`: panel texts. `core/access.py`: who sees/writes where. `core/roles.py`: roles. `data/channels.txt`: layout.
- `core/perms.py`: which roles count as teachers / moderators / hiring staff.

## Teaching tools (batch 3)

| Command | Who | What it does |
|---|---|---|
| `/class schedule ... capacity:N` | Teachers | Announcement gets a **Sign up** button. When full, extra people join a waitlist and are promoted (with a DM) when a seat opens |
| `/myclasses` | Everyone | Sessions you're signed up for |
| `/attendance <id>` | Teachers | Who came (time in the voice channel), walk-ins and no-shows |
| `/queue` | Teachers | Homework and score claims waiting; the bot pings Teaching Staff daily if homework waits over 48 h |
| `/speakingmatch join/leave/queue` | Everyone | Pairs two members, opens a private voice room and posts a cue card |
| `/studyplan [hours_per_week]` | Everyone | AI weekly plan from your profile and test date (`AI_PLAN_PER_DAY`, default 2) |

Sign-ups get a DM 15 minutes before the start. Members who stay about 40% of a session (max 20 min) get 50 XP.

## Learning and community tools (batch 4)

| Command | Who | What it does |
|---|---|---|
| `/vocab add/list/quiz/remove` | Everyone | Personal word notebook with spaced repetition. The daily word has a **Save word** button |
| Daily quiz | Everyone | One question a day in vocabulary-quizzes with A-D buttons, +10 XP. `/quizpost` (staff) posts one now, `/quizstreak` shows your count |
| `/resource add/search/list/remove` | Teachers add, all search | Searchable library; new items are announced in new-resources |
| `/thanks`, `/helpers` | Everyone | Thank a helper (+15 XP, 3 a day). Helper of the Month is posted automatically |
| `/remind`, `/reminders` | Everyone | Personal reminders by DM |
| `/swap join/leave` | Everyone | Pairs two members to swap essays, with a feedback checklist |
| `/mydata show/delete` | Everyone | See and delete your personal records |
| `/userinfo`, `/note add/list/delete`, `/modstats`, `/announce`, `/schedulepost`, `/schedulecancel` | Staff | Member overview, private notes, 30-day moderation stats, announcements and timed posts |

## Speaking AI, stats and ticket extras (batch 5)

| Feature | What it does |
|---|---|
| `/speaking audio part [question]` | Upload a recording (max 3 min). Whisper transcribes it, then the AI gives Fluency, Vocabulary and Grammar feedback with an estimated band range. 2 a day (`AI_SPEAKING_PER_DAY`). It **cannot judge pronunciation**, and fillers are usually hidden. Audio is held in memory only and never saved |
| Booster perks | Server Boosters and Premium Members get double AI limits (feedback, ask, study plan, speaking) |
| `/serverstats report [days]` | Joins, leaves, active members, sessions, homework and tickets (staff). A weekly report is posted in mod-chat on Mondays |
| `/serverstats counter on/off` | Live member counter as a locked voice channel name (admin) |
| Ticket ratings | When a ticket closes, the owner gets a DM with 1-5 star buttons; ratings go to ticket-log |
| Ticket auto-close | A ticket with no messages for 2 days gets a warning and closes after 3 days, with the normal transcript |

New settings in `.env`: `AI_SPEAKING_PER_DAY`, `AI_STT_MODEL`, `SPEAKING_MAX_SECS`, `AI_PLAN_PER_DAY`.

## Daily posts: pings, audio and threads

- **Pings:** every daily post pings its own role (Writing → `Focus: Writing`, Speaking → `Focus: Speaking`, Listening → `Focus: Listening`, Reading → `Focus: Reading`; vocabulary, quiz and the hub → `Daily Practice`). Classes ping `Class Alerts`, giveaways `Giveaways`, the weekly challenge `Events`, partner posts `Study Buddy Requests`. If a skill role doesn't exist, `Daily Practice` is used. `/automate` makes these roles mentionable; `/announce` has a `ping_role` option.
- **Every post is an embed.** The only plain text is the role mention above it.
- **Threads:** every daily post gets a thread (Writing answers, Speaking answers, Your sentences, Listening answers, Reading answers, Quiz discussion). Members can reply in those threads even though the channels are read-only.
- **Listening audio:** the audio file is attached to the embed. Teachers add their own recordings with `/listening add` (mp3, m4a, wav, ogg; you type the questions and answers), one is used per day, oldest first. When the library is empty the bot has the AI write an IELTS-style script and the voice model reads it (`/listening generate` makes one to preview). If both fail, a text task is posted. Answers and a spoiler-hidden transcript appear the next day in daily-answers.
- Needs in `.env` (optional): `AI_TTS_ON=1`, `AI_TTS_MODEL`, `TTS_VOICES`. The voice model's terms must be accepted once in the Groq console.

## Who can use which command (`core/gate.py`)

All access rules live in one table, `RULES` in `core/gate.py`. **A command that isn't in the table is administrators only.**

| Level | Who | Commands |
|---|---|---|
| Admin | Administrators | Setup and panel commands, `/automate`, `/fetch`, `/givexp`, `/clearwarnings`, `/backupnow`, `/security`, `/aitoggle`, `/aistatus`, `/serverstats counter` |
| Mod | Administrator, Community Manager, Head / Senior Moderator, Moderator (not Trial Moderator) | `/listening generate` and `remove`, moderation, `/userinfo`, `/note`, `/modstats`, `/status`, `/announce`, `/schedulepost`, `/giveaway start/end/reroll`, `/poll`, `/sotw`, `/suggestion`, `/quizpost`, `/resource remove` |
| Teacher | Teachers and Mod level | `/class schedule/cancel`, `/attendance`, `/queue`, `/resource add`, `/listening add/list` |
| Everyone | All members | Everything else |

Everyday commands run in any channel, but the result is always posted in **bot-commands** with a ping to the member. Where the command was typed, only that member sees a "click here" link. Run directly in bot-commands, personal results stay private. Only administrators can ping @everyone with `/announce`.

## Image cards

`/rank`, `/profile`, `/userinfo`, `/leaderboard`, `/weekxp`, `/streak`, `/streaks`, `/helpers`, `/invites`, `/invitetop`, `/progress show`, `/band` and the live leaderboard channel answer with image cards in the server's colours. Drawing is in `core/cards.py` (colours at the top), sending in `core/cardkit.py`, and the logo, icons and fonts in `assets/`. The `assets` folder and the `Pillow` package must be on the host. If either is missing, the commands send their normal embeds instead.
