# IELTS Bot (Python)

discord.py 2.x · slash commands · cogs.

## Commands
| Command | What it does | Who |
|---|---|---|
| `/ping` | Latency check | everyone |
| `/rolesetup` | Creates/updates all roles (data in `core/roles.py`) with strict permissions | administrators |
| `/channelsetup` | Builds all categories, text/voice/stage/forum channels (from `data/channels.txt`) with strict permissions, posts the verification button | administrators |

Run **/rolesetup first**, then **/channelsetup**. Both are safe to re-run: existing items are kept and their permissions refreshed; nothing is deleted.

## Run
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env     # put your token in .env
python bot.py
```
Invite with scopes `bot` + `applications.commands` and the **Administrator** permission (needed so I can grant permissions in channel overwrites). Put my role at the top of the role list.

## Customising
- `data/channels.txt` – edit the layout (same format as before).
- `core/access.py` – who sees / writes where (`POLICIES`).
- `core/roles.py` – role names, colours, permissions. `DIVIDERS = False` removes the `━━ STAFF ━━` separator roles.
- `core/layout.py` – `KEEP_UPPER = {"IELTS"}` keeps the acronym capitalised in category names; `STAGE` lists the live Stage channels.
