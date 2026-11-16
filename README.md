# AI Full-Stack Tracker

A Python full-stack app for your 39-week AI Full-Stack / Agentic AI roadmap (starts **21 Nov 2026**).
Flask + SQLite backend, plain JavaScript frontend, student and admin logins, lessons, your own saved videos,
practice problems, tests, interview questions, an AI tutor and phone reminders.

## Run it
```
pip install -r requirements.txt     # only Flask is needed to run
python app.py                       # open http://127.0.0.1:5000
```
(or `./run.sh` on macOS/Linux, `run.bat` on Windows). The database is created on first start in `instance/tracker.db`.

| Login | Username | Password |
|---|---|---|
| Student | `student` | `student123` |
| Admin | `admin` | `admin123` |

Change both passwords on first use (Account page / Admin → Students). Set `ADMIN_PASSWORD` before the first start to choose the admin password.
Students can also create their own account on the login screen (admin can switch that off in Settings).

## What each role can do
**Student:** Today page (concept + its sub-concepts, hours for the day, time slots, tick blocks, adjust start time and minutes for any day), Sunday = no schedule, Roadmap/flow, Skills tree, Topic page (lesson, *your* saved video, overall flow of the topic, notes, practice problems, AI help), Practice (write Python, run against tests), Tests, Interview questions, AI tutor, Account (reminders, default day, calendar export).

**Admin:** Overview of all students, create/reset/delete accounts, edit all content (phases, skills, concepts, sub-concepts, lessons), recommended videos, test questions, interview questions, practice problems, announcements, plan start date, AI key, reminder settings. Anything an admin changes shows up for students immediately.

## Videos
Open a concept → paste the link of the video you are watching → **Save video**. It is stored in the database and plays on that page every time you come back. Use **Change link** to replace it. YouTube links (also playlists and `&t=` start times) play inside the page; `.mp4/.webm` links play in a player; other sites open in a new tab. Admin-recommended videos are listed under yours.

## Daily reminders on your phone
1. Install the free **ntfy** app (Android / iPhone) and subscribe to a topic with a long, unguessable name, e.g. `jaswanth-study-8431`.
2. Account → Phone reminders → type the same topic → turn on → **Save** → **Send a test now**.
3. Every Monday to Saturday you get a message at your morning time with the concept, its sub-concepts, today's hours and time slots; an evening nudge is sent if the day is not done. **Nothing is sent on Sunday.**

The server sends these, so **the app must be running** (a laptop that is switched off sends nothing). Keep it on an always-on machine/VPS, or use the **calendar alarms** option: Account → *Download study-plan.ics* and import it into Google/Apple/Outlook calendar. It uses your adjusted times and skips Sundays, and works without the server (re-download after changing times).
Telegram (bot token in Admin → Settings, your chat id in Account) and email (SMTP in Admin → Settings) are also supported.
Times use the server's clock/time zone.

## AI tutor (OpenRouter, Anthropic, OpenAI or a local model)
The file `.env` next to `app.py` is read at start-up. It already contains your **OpenRouter** key (`OPENROUTER_API_KEY`) and the model `openai/gpt-4o-mini`, so the tutor uses the AI as soon as you start the app. Change `LLM_MODEL` to any OpenRouter model, e.g. `anthropic/claude-sonnet-4.5`.
If a model is unavailable the app automatically tries a fallback model, and if the AI cannot be reached the tutor still answers from your course content and shows the reason (for example "401 invalid key") under the answer.
Admin → Settings → *Test the AI* shows whether it is connected. You can also paste a key there instead of using `.env`; keys entered there are never shown again.
Other providers: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, or `OPENAI_BASE_URL` for any OpenAI-compatible server. The agent can search your lessons, read a concept, check your progress and plan, and fetch practice questions.
**Keep `.env` private** (do not upload it to GitHub). Because the key was shared in a chat, revoke it on openrouter.ai once you are done testing and create a new one.

## Practice problems and the code runner
41 Python/DSA problems with test cases (add your own in Admin → Problems). The runner executes student code in a separate process with time and memory limits. **It is not a hardened sandbox**: it is on by default only when the server listens on 127.0.0.1. To share the app with other people, run it in Docker (`docker build -t tracker . && docker run -p 5000:5000 -v tracker-data:/data tracker`) or set `ENABLE_CODE_RUNNER=0`.

## Other settings
`HOST`, `PORT`, `SECRET_KEY`, `TRACKER_DB`, `DISABLE_REMINDERS=1`, `SEED_DEMO=0` (no demo student). Run the tests with `python -m pytest tests`.

## Good to know
- Lessons are structured outlines built from each concept's sub-concepts (what to learn, how to practise, interview focus), not long hand-written chapters. Edit any lesson in Admin → Content, and ask the AI tutor to go deeper.
- No videos are pre-filled on purpose: you choose the lecturer and paste the link.
- Block lengths default to 90 + 90 + 60 + 30 minutes (4h 30m); change them per day or as your default.
