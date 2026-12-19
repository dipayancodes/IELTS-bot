"""All panel text. `m(key)` turns a channel key (e.g. "rules") into a clickable #mention."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

M = Callable[[str], str]

RED, BLURPLE, TEAL, AMBER, GREEN, PURPLE = 0xED4245, 0x5865F2, 0x14B8A6, 0xF59E0B, 0x57F287, 0xA855F7
FAQ_VERIFIED = "December 2026"


@dataclass
class Page:
    title: str
    text: str
    color: int = BLURPLE
    footer: str | None = None


def lines(m: M, items: list[tuple[str, str]]) -> str:
    return "\n".join(f"{m(k)} · {d}" for k, d in items)


# ════════════════════════════════ WELCOME ════════════════════════════════
def welcome_page(m: M, member_mention: str, count: int | None) -> Page:
    n = f"You are member **#{count:,}**.\n\n" if count else ""
    return Page(
        "👋  Welcome to the International English Language Testing Server",
        f"Hello {member_mention}, and welcome! {n}"
        "This is a friendly, structured community for **IELTS candidates and English learners**: "
        "live classes, mock tests, daily practice, study groups and a supportive crowd of people "
        "working towards the same goal as you.\n\n"
        "**Get started in four steps**\n"
        f"**1 · Verify** in {m('verification')} to unlock the server\n"
        f"**2 · Read** the {m('rules')} and the {m('server-guide')}\n"
        f"**3 · Pick your roles** (target band, test type, region…) in {m('get-roles')}\n"
        f"**4 · Say hello** in {m('introductions')} and set a goal in {m('daily-goals')}\n\n"
        "**What you'll find inside**\n"
        "📚 Lessons for Listening, Reading, Writing and Speaking\n"
        "🎙️ Live classrooms, masterclasses and guest lectures\n"
        "📝 Regular mock tests with examiner feedback\n"
        "☀️ Daily practice tasks and streaks\n"
        "🤝 Study groups and speaking partners for every band level\n\n"
        f"Questions? Open a ticket in {m('help-desk')} or read the {m('faq')}.\n"
        "We're glad you're here. Let's get that band score! 🚀",
        GREEN,
        "Mistakes are welcome here. That's how we learn.",
    )


# ════════════════════════════════ RULES ════════════════════════════════
def rules_pages(m: M) -> list[Page]:
    return [
        Page("📜  Server Rules",
             "Welcome to the **International English Language Testing Server**, a community where IELTS "
             "candidates and English learners study, practise and grow together.\n\n"
             "These rules keep this space **safe, respectful and useful for learning**. By verifying and "
             "staying in the server you agree to follow them, together with Discord's "
             "[Terms of Service](https://discord.com/terms) and "
             "[Community Guidelines](https://discord.com/guidelines).\n\n"
             "**How to read these rules**\n"
             "• Staff act on the *spirit* of a rule, not only its exact wording.\n"
             "• Not having read the rules is never an excuse.\n"
             f"• Rules can change. Updates are posted in {m('server-updates')} and {m('announcements')}.\n"
             "• You must meet Discord's minimum age requirement for your country.\n\n"
             "**The short version**\n"
             "🤝 Be kind and respectful\n🛡️ Keep yourself and others safe\n"
             "📚 Learn honestly: no cheating, no piracy\n🧹 Keep channels tidy and on-topic\n"
             "🧑‍⚖️ Listen to staff and use tickets for problems", RED),

        Page("🤝  1 · Respect and behaviour",
             "**1.1 Treat everyone with respect.** Disagree politely, criticise ideas and never people.\n\n"
             "**1.2 Zero tolerance for hate and discrimination.** No slurs, stereotypes or attacks based on race, "
             "ethnicity, nationality, religion, caste, gender, sexuality, disability, age, accent or English level.\n\n"
             "**1.3 No harassment or bullying.** This covers insults, threats, intimidation, stalking, targeted "
             "teasing, pile-ons, unwanted DMs and repeated contact after someone asks you to stop.\n\n"
             "**1.4 Mistakes are welcome.** Never mock anyone's grammar, spelling or pronunciation. Correct others "
             "only when they ask for feedback, and do it kindly.\n\n"
             "**1.5 Keep heated topics civil.** Politics, religion, wars and other divisive subjects are not "
             f"allowed in learning channels. If they are discussed at all, keep it respectful and in {m('off-topic')}. "
             "Staff may close any discussion at any time.\n\n"
             "**1.6 No drama.** Settle conflicts privately or open a ticket. Do not argue publicly, call people out "
             "or act as a moderator yourself. Report instead.\n\n"
             "**1.7 Keep everything age-appropriate.** No NSFW, sexual, graphic, gory or shock content anywhere, "
             "including usernames, nicknames, avatars, banners, bios and custom statuses.", RED),

        Page("🛡️  2 · Safety and privacy",
             "**2.1 Protect personal information.** Do not share your own or anyone else's address, phone number, "
             "government ID, passport, payment details or passwords. If you post a Test Report Form or certificate, "
             "hide ID numbers, candidate numbers and personal details first.\n\n"
             "**2.2 No doxxing or leaks.** Never post private information about someone, or share private "
             "messages or screenshots of private chats without the other person's permission.\n\n"
             "**2.3 Minors.** Many members are young. Adults must never ask minors for private or personal contact, "
             "photos or off-platform chats. Staff will never ask you to move to a private chat for non-learning "
             "reasons. Report anything that feels wrong immediately.\n\n"
             "**2.4 Beware of scams.** Be careful with \"guaranteed band scores\", leaked papers, agents who offer "
             "to sit the test for you, fake or edited Test Report Forms, paid \"visa\" or \"job\" offers, crypto, "
             "giveaways and suspicious links. **Staff will never ask for your password, verification code or "
             "payment details.** Report scam attempts at once.\n\n"
             "**2.5 Mental health.** If someone is struggling, be kind and encourage them to talk to someone they "
             "trust or a local helpline. Do not give medical advice. Content that promotes or encourages "
             "self-harm is not allowed. If someone is in immediate danger, contact your local emergency services "
             f"and report it to staff through {m('report-issue')}.\n\n"
             "**2.6 Nothing illegal.** No piracy, hacking, malware, illegal goods or anything that breaks "
             "Discord's rules or the law.", RED),

        Page("💬  3 · Chat conduct",
             "**3.1 Use the right channel.** Read the channel name and topic. Learning questions go in the matching "
             f"skill channel or help forum, general talk in {m('general')}.\n\n"
             "**3.2 English first.** This is an English-practice community, so use English in learning channels. "
             f"Other languages are fine in {m('culture-exchange')}, {m('language-exchange')} and "
             f"{m('translation-help')}, or for a short clarification. Beginners: do your best, we are here to help.\n\n"
             "**3.3 No spam.** No repeated messages, flooding, copy-paste dumps, excessive caps, emoji or sticker "
             "spam, zalgo text, bot-command spam or mass mentions.\n\n"
             "**3.4 Ping responsibly.** Never use @everyone or @here. Do not ping staff or role holders unless "
             "it is genuinely needed. Turn off the reply-ping if you reply to someone repeatedly.\n\n"
             "**3.5 No advertising or self-promotion.** This includes server invites, social media, channels, "
             "paid services, tutoring offers and referral links, in channels **and** in DMs. Partnership requests "
             f"go through {m('partnerships')}.\n\n"
             "**3.6 Keep help public.** Ask for help in the channels and forums so everyone can learn from the "
             "answer. Do not DM members or staff for help or for homework without their permission.\n\n"
             f"**3.7 Bots.** Use bot commands only in {m('bot-commands')} and the channels meant for them. "
             "Abusing or trying to break bots is not allowed.\n\n"
             "**3.8 Forums and threads.** One topic per post, a clear title, search before you post, mark your "
             "post as solved, and do not bump old posts for no reason.", RED),

        Page("🔊  4 · Voice and stage channels",
             "**4.1 Be considerate.** No screaming, ear-rape, loud music, or voice changers used to annoy others. "
             "Mute your mic when you are not speaking and use push-to-talk if your room is noisy.\n\n"
             f"**4.2 Soundboards and music.** Only in {m('music-lounge')}-style rooms and when everyone there agrees.\n\n"
             "**4.3 Practice rooms.** In speaking rooms take turns, be patient, give everyone time to talk and "
             "stay on topic. Do not interrupt or take over a conversation.\n\n"
             f"**4.4 Quiet rooms.** In {m('quiet-study-1')} and other Quiet Study rooms keep your mic off. "
             "Focus rooms are for studying, not chatting.\n\n"
             "**4.5 Classes and events.** In Stage channels stay muted unless you are invited to speak, use "
             "the hand-raise feature, and follow the host's instructions.\n\n"
             f"**4.6 Mock interviews and speaking tests.** Follow the examiner's instructions, do not leave "
             f"mid-test, and do not coach or interrupt a candidate. Details are in {m('mock-test-instructions')}.\n\n"
             "**4.7 No recording.** Do not record, stream or screenshot voice channels without **everyone's** "
             "consent. Official class recordings are posted by staff.\n\n"
             "**4.8 Private rooms.** They are for small groups, are still covered by every rule, and staff may "
             "join to check on safety.\n\n"
             "**4.9 Do not channel-hop** repeatedly or sit in voice channels as a way to avoid the rules.", RED),

        Page("📚  5 · Academic integrity and resources",
             "**5.1 No exam malpractice.** Do not share, request, buy or sell leaked IELTS papers, answer keys for "
             "a live exam, or help with cheating. Do not post questions copied from a test you just sat. Share "
             "preparation tips and your experience instead.\n\n"
             "**5.2 No fake documents or impersonation.** Forged Test Report Forms, certificates, tickets or "
             "results, and \"proxy\" test-taking offers, lead to an immediate permanent ban.\n\n"
             "**5.3 Submit your own work.** Homework, mock tests and feedback requests must be your own writing "
             "and speaking. You may use AI tools or dictionaries to **learn**, but do not submit AI-written or "
             "ghost-written work as your own. If you used help, say so, otherwise feedback is useless to you.\n\n"
             f"**5.4 Honest results.** Never fake band scores or mock results in {m('score-announcements')} "
             f"or {m('wins-and-results')}.\n\n"
             "**5.5 Respect copyright.** No pirated books or PDFs (for example Cambridge IELTS books or paid "
             "courses), cracked software or stolen materials. Share legal resources: official free materials, "
             "links, and your own notes. Credit your sources.\n\n"
             "**5.6 Teachers' materials stay here.** Do not repost class notes, recordings or premium material "
             "outside the server without permission.\n\n"
             "**5.7 Good feedback.** Give feedback that is kind, specific and constructive. Do not rewrite "
             "someone's whole essay unless they ask, because that does not help them improve.\n\n"
             "**5.8 Do not overload helpers.** Do not mass-ping helpers or teachers or ask them to do your homework.", RED),

        Page("🧑‍⚖️  6 · Staff, moderation and enforcement",
             "**6.1 Respect staff decisions.** Follow staff instructions. If you disagree, discuss it politely "
             "in a ticket, never in public.\n\n"
             "**6.2 No impersonation** of staff, bots or other members.\n\n"
             "**6.3 Do not mini-mod.** Report problems instead of confronting people.\n\n"
             "**6.4 No evasion.** Using alternate accounts to avoid a mute, kick or ban results in a "
             "permanent ban of every account.\n\n"
             "**6.5 Spirit over loopholes.** If something is clearly harmful or disruptive, staff can act on "
             "it even if it is not listed here.\n\n"
             "**How we enforce the rules**\n"
             "```\n"
             "Warning → Timeout / Mute → Kick → Temporary ban → Permanent ban\n"
             "```\n"
             "Staff consider the severity, intent and your history. **Serious violations lead to an immediate "
             "permanent ban with no warning:** hate or threats, doxxing, sexual content, scams, forged "
             "documents, malicious links, raids, anything that endangers minors.\n\n"
             f"**Appeals.** If you think a punishment was unfair, use {m('ban-appeals')} or open a ticket in "
             f"{m('help-desk')}. Be honest and respectful. One appeal per punishment, and the final decision "
             "rests with the senior team.\n\n"
             f"**Changes.** Rules may change. Updates are announced in {m('server-updates')}. By staying in "
             "the server you accept the current rules.", RED),

        Page("🚩  7 · How to report a problem",
             "Spotted something that breaks the rules, or feel unsafe? **Do not confront anyone.** Tell us.\n\n"
             f"**1.** Open a ticket in {m('help-desk')} or post in {m('report-issue')}\n"
             "**2.** Include **message links**, **screenshots**, usernames or IDs and a short description\n"
             "**3.** Wait for the team to respond. Reports are handled privately and taken seriously\n\n"
             "**Urgent or dangerous?** If someone is in immediate danger or threatens serious harm, "
             "contact your local emergency services first, then tell staff.\n\n"
             "**Please note:** false or abusive reports, or using reports to harass someone, are rule breaks "
             "too.\n\n"
             "Thank you for keeping this a welcoming place to learn. 💙", RED,
             "Last updated: December 2026"),
    ]


# ════════════════════════════════ SERVER GUIDE ════════════════════════════════
def server_guide_pages(m: M) -> list[Page]:
    return [
        Page("🧭  Server guide: welcome aboard",
             "This guide is a **map of the whole server**. Use it to find where to study, chat, get help and "
             "join events. Everything is organised into categories, and what you see depends on your roles.\n\n"
             "**Channel icons**\n"
             "💬 text channel · 🔊 voice channel · 🎙️ stage (live classes and events)\n"
             "🗂️ forum (one post per question or topic) · 📢 announcements\n\n"
             "**The server in three zones**\n"
             "🌍 **Community**: chat, meet people, celebrate wins\n"
             "🎓 **Learning**: IELTS lessons, classes, mock tests, practice and study groups\n"
             "🎉 **Engagement**: events, levels, rewards, support and ways to join the team\n\n"
             f"**New here?** Verify in {m('verification')}, read the {m('rules')}, pick roles in {m('get-roles')}, "
             f"then read the {m('member-guide')} for a full how-to.", BLURPLE),

        Page("👋  Start here",
             "**WELCOME**\n" + lines(m, [
                 ("welcome", "greetings for new members"), ("verification", "unlock the server"),
                 ("rules", "what we expect from everyone"), ("server-guide", "this map"),
                 ("get-roles", "pick your target band, test type and notifications"),
                 ("faq", "answers about IELTS and the server"), ("member-guide", "how to get the most out of it")]) +
             "\n\n**ANNOUNCEMENTS**\n" + lines(m, [
                 ("announcements", "important server news"), ("class-schedule", "upcoming classes"),
                 ("ielts-news", "news about the test"), ("new-resources", "fresh study materials"),
                 ("events-and-contests", "what's coming up"), ("server-updates", "changes to the server"),
                 ("polls", "have your say")]) +
             "\n\n**SERVER INFO**\n" + lines(m, [
                 ("staff-list", "who runs the server"), ("teacher-profiles", "meet our teachers"),
                 ("server-roadmap", "what we're building next"), ("changelog", "what changed"),
                 ("bots-guide", "our bots and what they do"), ("leveling-guide", "how ranks and XP work"),
                 ("boosters", "thanks to our boosters"), ("invite-friends", "bring study buddies"),
                 ("partners", "our partners")]), BLURPLE),

        Page("💬  Community",
             "**COMMUNITY**\n" + lines(m, [
                 ("general", "main chat"), ("introductions", "tell us about you and your goal"),
                 ("wins-and-results", "celebrate progress"), ("daily-goals", "set today's target"),
                 ("motivation", "encouragement on hard days"), ("good-vibes", "positivity only"),
                 ("culture-exchange", "share your country and traditions"), ("photos", "pictures"),
                 ("memes", "keep it friendly"), ("music-and-lofi", "music to study to"),
                 ("off-topic", "everything else (rules still apply)"), ("bot-commands", "use bots here"),
                 ("community-questions", "forum for community questions")]) +
             "\n\n**LOUNGES (voice)**\n"
             f"{m('main-lounge')}, {m('chill-lounge')}, {m('music-lounge')}, {m('night-owls')}, "
             f"{m('early-birds')}, {m('meet-new-people')}, **Private Rooms 1-10** for small groups, and "
             f"{m('afk')} for when you step away.\n\n"
             "**STUDENT SHOWCASE**\n" + lines(m, [
                 ("success-stories", "how members reached their goal"), ("testimonials", "your experience"),
                 ("score-announcements", "share your real result"), ("student-of-the-week", "our weekly star"),
                 ("graduates", "those who made it"), ("share-your-journey", "forum for your story")]), BLURPLE),

        Page("📘  IELTS knowledge, part 1",
             "**IELTS HUB**\n" + lines(m, [
                 ("ielts-basics", "start here if IELTS is new to you"), ("band-descriptors", "what each band means"),
                 ("band-score-calculator", "work out your overall band"), ("official-resources", "trusted official links"),
                 ("recommended-books", "what to read"), ("free-materials", "free practice"),
                 ("study-plans", "ready-made schedules"), ("test-day-guide", "what to expect on the day"),
                 ("common-mistakes", "avoid these"), ("strategy-and-tips", "forum of tips")]) +
             "\n\n**TEST TYPES AND REGISTRATION**\n" + lines(m, [
                 ("academic-module", "for study"), ("general-training-module", "for work and migration"),
                 ("computer-delivered-ielts", "IELTS on computer"), ("ielts-online", "taking it at home"),
                 ("ielts-ukvi", "UK visa tests"), ("life-skills", "Life Skills A1-B1"),
                 ("test-centres", "finding a centre"), ("exam-dates", "dates and booking"),
                 ("results-and-trf", "results and your Test Report Form"),
                 ("remarking-and-retakes", "remarks and retakes"), ("registration-help", "forum for booking help")]), BLURPLE),

        Page("🎧  IELTS knowledge, part 2: the four skills",
             "Each skill has its own category with **lessons**, **practice**, **tips**, a **help forum** and "
             "**voice rooms**.\n\n"
             f"🎧 **Listening**: {m('listening-lessons')}, {m('section-1-forms')}, {m('section-2-maps')}, "
             f"{m('section-3-discussions')}, {m('section-4-lectures')}, {m('listening-tips')}, "
             f"{m('daily-listening')}, {m('accents-practice')}, {m('listening-help')}\n\n"
             f"📖 **Reading**: {m('reading-lessons')}, {m('question-types')}, {m('true-false-not-given')}, "
             f"{m('matching-headings')}, {m('summary-completion')}, {m('speed-reading')}, {m('daily-passage')}, "
             f"{m('reading-tips')}, {m('reading-help')}\n\n"
             f"✍️ **Writing**: {m('writing-lessons')}, {m('task-1-academic')}, {m('charts-and-graphs')}, "
             f"{m('maps-and-processes')}, {m('task-1-general')}, {m('task-2-essays')}, {m('essay-ideas')}, "
             f"{m('essay-structure')}, {m('model-answers')}, {m('daily-writing-prompt')}, {m('linking-words')}, "
             f"{m('writing-feedback')}, {m('peer-review')}\n\n"
             f"🎤 **Speaking**: {m('speaking-lessons')}, {m('part-1-questions')}, {m('part-2-cue-cards')}, "
             f"{m('part-3-discussion')}, {m('cue-card-of-the-day')}, {m('fluency-and-coherence')}, "
             f"{m('lexical-resource')}, {m('pronunciation-practice')}, {m('speaking-partner-finder')}, "
             f"{m('speaking-feedback')}\n\n"
             "**Voice practice rooms:** Listening Practice Room and Groups, Reading Practice Room, "
             "Writing Sprint and Writing Rooms, **Speaking Rooms 1-15** and **Mock Interview Rooms**.", BLURPLE),

        Page("☀️  Practice, Cambridge and English skills",
             "**CAMBRIDGE PRACTICE**\n" + lines(m, [
                 ("cambridge-guide", "how to use Cambridge tests well"), ("cambridge-tests", "forum: one post per test"),
                 ("answer-keys", "check your answers"), ("test-discussion", "talk through tricky questions"),
                 ("cambridge-help", "forum for help"), ("test-scores", "log your scores")]) +
             "\n\n**DAILY PRACTICE**\n" + lines(m, [
                 ("daily-practice-hub", "today's tasks in one place"), ("daily-listening-task", "listening task"),
                 ("daily-reading-task", "reading task"), ("daily-writing-task", "writing task"),
                 ("daily-speaking-task", "speaking task"), ("daily-vocabulary", "new words"),
                 ("streaks", "keep your streak alive"), ("daily-answers", "forum for your answers")]) +
             "\n\n**VOCABULARY**\n" + lines(m, [
                 ("word-of-the-day", "one new word daily"), ("academic-vocabulary", "academic word lists"),
                 ("collocations", "words that go together"), ("idioms", "natural expressions"),
                 ("paraphrasing-practice", "say it differently"), ("word-families", "build word forms"),
                 ("topic-vocabulary", "forum by topic"), ("flashcards", "review"), ("vocabulary-quizzes", "test yourself")]) +
             "\n\n**GRAMMAR**\n" + lines(m, [
                 ("grammar-lessons", "core lessons"), ("tenses", "all the tenses"),
                 ("complex-sentences", "for higher bands"), ("spelling-and-punctuation", "get it right"),
                 ("sentence-structure", "build better sentences"), ("grammar-quizzes", "practice"),
                 ("grammar-help", "forum for questions")]), BLURPLE),

        Page("🎓  Learning",
             "**ENGLISH LEARNING**\n"
             f"{m('english-daily')}, {m('beginner-corner')}, {m('intermediate-corner')}, {m('advanced-corner')}, "
             f"{m('pronunciation')}, {m('phrasal-verbs')}, {m('podcasts-and-shows')}, {m('reading-club')}, "
             f"{m('writing-corner')}, {m('translation-help')}, {m('language-exchange')} and conversation voice "
             "rooms for every level.\n\n"
             "**CLASSROOMS**\n" + lines(m, [
                 ("class-timetable", "when classes run"), ("main-classroom", "live main class (stage)"),
                 ("weekly-masterclass", "weekly deep dive (stage)"), ("guest-lecture", "guest speakers (stage)"),
                 ("class-notes", "notes after class"), ("recordings", "watch what you missed"),
                 ("homework-submissions", "hand in homework"), ("homework-results", "your results"),
                 ("doubt-clearing", "forum for questions")]) +
             "\nPlus voice classrooms by band and by skill, and **Office Hours**.\n\n"
             "**MOCK TESTS**\n" + lines(m, [
                 ("mock-test-schedule", "dates"), ("mock-test-instructions", "how it works"),
                 ("mock-test-resources", "materials"), ("mock-test-registration", "sign up"),
                 ("band-score-tracker", "track your bands"), ("mock-test-results", "forum for results"),
                 ("mock-test-feedback", "forum for feedback")]) +
             "\nSpeaking Test rooms have a waiting room and test rooms run by examiners.", BLURPLE),

        Page("📈  Progress, resources and study spaces",
             "**PROGRESS AND TRACKING**\n" + lines(m, [
                 ("study-log", "log what you studied"), ("band-goals", "state your target"),
                 ("progress-reports", "share progress"), ("study-streaks", "streak boards"),
                 ("weekly-review", "reflect every week"), ("my-study-journey", "your personal forum")]) +
             "\n\n**RESOURCE LIBRARY**\n" + lines(m, [
                 ("pdf-library", "documents"), ("audio-library", "listening audio"),
                 ("video-library", "video lessons"), ("infographics", "visual summaries"),
                 ("templates", "essay and answer templates"), ("useful-links", "handy links"),
                 ("tools-and-websites", "tools"), ("recommended-apps", "apps")]) +
             "\n\n**STUDY ROOMS**\n"
             f"{m('study-chat')} and {m('pomodoro-timer')} in text. Voice: **Quiet Study 1-10**, "
             f"{m('pomodoro-focus')}, {m('study-with-me')}, **Group Study 1-3** and {m('exam-season-room')}.\n\n"
             "**STUDY GROUPS**\n"
             f"Band groups open to members with the matching **Target Band** role: {m('band-5-group')}, "
             f"{m('band-6-group')}, {m('band-7-group')}, {m('band-8-group')} (each with a voice room). "
             f"Also {m('test-date-groups')}, {m('regional-groups')} and {m('study-buddy-finder')}.\n\n"
             "**AFTER IELTS**\n" + lines(m, [
                 ("study-abroad", "studying overseas"), ("universities-and-requirements", "entry requirements"),
                 ("scholarships", "funding"), ("visa-and-immigration", "visa questions"),
                 ("career-english", "English for work"), ("sop-and-resume-help", "statements and CVs"),
                 ("interview-preparation", "interviews"), ("other-tests", "other exams"),
                 ("ask-the-experts", "forum")]), BLURPLE),

        Page("🎉  Events, rewards, support and more",
             "**EVENTS AND CHALLENGES**\n" + lines(m, [
                 ("events-stage", "live events (stage)"), ("weekly-speaking-club", "speaking club (stage)"),
                 ("ama-sessions", "ask-me-anything (stage)"), ("weekly-challenge", "this week's challenge"),
                 ("leaderboard", "who's on top"), ("english-games", "play and learn"),
                 ("giveaways", "prizes"), ("event-calendar", "what's on"), ("event-suggestions", "forum for ideas")]) +
             "\nVoice: **Debate Night** and **Game Night**.\n\n"
             "**LEVELS AND REWARDS**\n" + lines(m, [
                 ("rank-guide", "all ranks"), ("level-ups", "celebrate level-ups"),
                 ("badges-and-achievements", "badges"), ("rewards-shop", "spend your rewards"),
                 ("top-contributors", "most helpful members")]) +
             "\n\n**SUPPORT**\n" + lines(m, [
                 ("help-desk", "open a ticket"), ("technical-support", "problems with Discord or the server"),
                 ("suggestions", "ideas to improve"), ("report-issue", "report a rule break"),
                 ("ban-appeals", "appeal a punishment"), ("partnerships", "partner with us"),
                 ("feedback", "forum for feedback")]) +
             "\n\n**JOIN THE TEAM**\n" + lines(m, [
                 ("open-positions", "current openings"), ("teacher-applications", "apply to teach"),
                 ("helper-applications", "apply to help"), ("moderator-applications", "apply to moderate"),
                 ("content-creator-applications", "create content"), ("designer-applications", "design"),
                 ("volunteer-programme", "volunteer"), ("application-faq", "questions about applying")]) +
             f"\n\n**PREMIUM**\n{m('premium-lounge')} and related channels for Premium Members: extra "
             "writing and speaking reviews, a premium classroom and speaking sessions.", BLURPLE),

        Page("👥  The team and private areas",
             "Our staff are organised into teams. You will see them in the member list with coloured roles.\n\n"
             "**Leadership:** Administrator, Community Manager, Academic Director\n"
             "**Moderation:** Head, Senior, Moderator, Trial Moderator\n"
             "**Teaching:** Head Teacher, Senior Instructor, Instructor, Trainee Instructor, Writing and "
             "Speaking Examiners, Listening and Reading Specialists\n"
             "**Support:** Mentors (Band 8+ learners guiding others), Helpers, Trial Helpers, Support Team\n"
             "**Content and creative:** Content Lead, Content Creators, Graphic Designers, Video Editors\n"
             "**Events and growth:** Events Manager and Hosts, Marketing, Social Media and Partnership Managers\n"
             "**Technical:** Developers and Bot Managers\n\n"
             "**Private areas** exist for the teams above (teachers, helpers, content, events, marketing, "
             "moderation, administration, development, tickets and logs). You cannot see them unless you are "
             "on a team, and that is by design: it keeps moderation, ticket and staff discussions private.\n\n"
             f"Want to help? See **Join the team** and start with {m('open-positions')}.\n\n"
             f"Still lost? Ask in {m('help-desk')} or read the {m('member-guide')}.", BLURPLE,
             "Tip: use Discord's channel search or Ctrl+K to jump to any channel."),
    ]


# ════════════════════════════════ MEMBER GUIDE ════════════════════════════════
def member_guide_pages(m: M) -> list[Page]:
    return [
        Page("🪪  Member guide",
             "Everything you need to **get real results** from this server. Read it once, then use it as a "
             f"reference. For a map of every channel see the {m('server-guide')}, and for the rules see {m('rules')}.\n\n"
             "**Your first 24 hours**\n"
             f"☐ Verify in {m('verification')}\n"
             f"☐ Pick your roles in {m('get-roles')}: target band, test type, exam timing, skill focus, level, region\n"
             f"☐ Introduce yourself in {m('introductions')} (target band, test date, what you find hardest)\n"
             f"☐ Write your goal in {m('band-goals')} and today's target in {m('daily-goals')}\n"
             f"☐ Check {m('class-timetable')} and join your first class or practice room\n"
             f"☐ Try today's tasks in {m('daily-practice-hub')}\n"
             f"☐ Bookmark {m('faq')} and {m('help-desk')}", TEAL),

        Page("🗺️  Find your study path",
             "Choose what fits your current level. Your **Target Band** role also unlocks your band group.\n\n"
             "**🌱 Aiming for 5 - 6**\n"
             f"Start with {m('ielts-basics')} and {m('band-descriptors')}, build the basics in {m('grammar-lessons')} and "
             f"{m('word-of-the-day')}, practise in {m('beginner-corner')}, and join {m('band-5-group')}.\n\n"
             "**🌿 Aiming for 6 - 7**\n"
             f"Learn the question types in {m('question-types')}, master structures in {m('essay-structure')}, practise "
             f"speaking in the Speaking Rooms, and use {m('writing-feedback')} regularly. Join {m('band-6-group')}.\n\n"
             "**🌳 Aiming for 7+**\n"
             f"Focus on precision: {m('lexical-resource')}, {m('complex-sentences')}, {m('model-answers')} and "
             f"{m('part-3-discussion')}. Attend masterclasses and mock tests. Join {m('band-7-group')} or {m('band-8-group')}.\n\n"
             "**A balanced week**\n"
             "• **Daily (20-30 min):** one daily task + a few new words\n"
             "• **2-3× a week:** a timed section of Listening or Reading\n"
             "• **Weekly:** one Writing Task 2 and one Task 1, with feedback\n"
             "• **Weekly:** at least two speaking sessions with a partner\n"
             f"• **Every week:** short reflection in {m('weekly-review')}\n"
             "• **Every 2-4 weeks:** a full mock test", TEAL),

        Page("📈  Ranks, levels and recognition",
             f"Chatting, helping and joining sessions earns XP from our levelling bot. Exact rules are in {m('leveling-guide')}. "
             f"Ranks update automatically. Check {m('rank-guide')}, {m('level-ups')} and the {m('leaderboard')}.\n\n"
             "**Member ranks**\n"
             "```\n"
             "Newcomer             Level 0\n"
             "Learner              Level 5\n"
             "Active Learner       Level 10\n"
             "Dedicated Learner    Level 20\n"
             "Scholar              Level 30\n"
             "Advanced Scholar     Level 40\n"
             "Distinguished Scholar Level 50+\n"
             "```\n"
             "Quality matters more than quantity: spamming for XP is against the rules and can lead to a reset or a mute.\n\n"
             "**Recognition roles**\n"
             "🥇 **Band 6+ / 7+ / 8+ / 9 Achiever**: share your real result in "
             f"{m('score-announcements')} and a staff member will verify it\n"
             f"🌟 **Student of the Week**: chosen by staff for effort and helpfulness ({m('student-of-the-week')})\n"
             f"🤝 **Top Contributor**: consistently helpful members ({m('top-contributors')})\n"
             f"🏆 **Event Winner**: win a challenge or contest ({m('events-and-contests')})\n"
             "💎 **Premium Member** and 🚀 **Server Booster**: supporters of the server\n"
             f"🔗 **Partner Representative**: official partners ({m('partners')})\n\n"
             f"Spend your rewards in the {m('rewards-shop')}.", TEAL),

        Page("🎙️  Classes, homework and mock tests",
             "**Live classes**\n"
             f"• Check {m('class-timetable')} and {m('class-schedule')}; subscribe to **Class Alerts** in {m('get-roles')}\n"
             "• Join the right voice classroom by band or skill; in Stage classes stay muted and raise your hand\n"
             f"• Missed it? Watch {m('recordings')} and read {m('class-notes')}\n"
             f"• Stuck? Post in {m('doubt-clearing')} or visit **Office Hours**\n\n"
             "**Homework**\n"
             f"1. Do the task honestly and on your own\n2. Submit it in {m('homework-submissions')} before the deadline\n"
             f"3. Collect your result and feedback in {m('homework-results')}\n"
             "4. Fix your mistakes and try again. This is where the real learning happens\n\n"
             "**Mock tests**\n"
             f"1. Read {m('mock-test-instructions')} and check {m('mock-test-schedule')}\n"
             f"2. Register in {m('mock-test-registration')}\n"
             "3. Take the Listening, Reading and Writing sections under real conditions (timed, no help)\n"
             "4. For Speaking, wait in the **Speaking Test Waiting Room**. An examiner will move you to a test room\n"
             f"5. Results arrive in {m('mock-test-results')} and feedback in {m('mock-test-feedback')}\n"
             f"6. Log your band in {m('band-score-tracker')} and plan your next steps", TEAL),

        Page("📝  Get great feedback",
             "Feedback is the fastest way to improve, and a good request gets a better answer.\n\n"
             f"**Writing feedback** ({m('writing-feedback')} / {m('peer-review')})\n"
             "```\n"
             "Task: Task 2 essay  |  Target band: 7\n"
             "Question: (paste the full question)\n"
             "Time taken: 40 min  |  Words: 268\n"
             "What I want checked: coherence, vocabulary\n"
             "My essay: (paste your text)\n"
             "```\n"
             f"**Speaking feedback** ({m('speaking-feedback')})\n"
             "Say which Part, record or describe your answer, and name one thing you want help with "
             "(fluency, pronunciation, ideas).\n\n"
             "**Asking a good question**\n"
             "• Search first, then pick the right channel or forum\n"
             "• Use a clear title and show what you already tried\n"
             "• Include the question, your answer and your confusion\n"
             "• Say thanks and mark your post as solved\n\n"
             "**Giving feedback**\n"
             "Be kind, specific and honest. Point out one strength, one thing to fix and one next step. "
             "Do not rewrite their whole essay.\n\n"
             "**Please remember:** helpers and teachers volunteer their time. Be patient, do not DM them for "
             "help, and do not post work you did not write.", TEAL),

        Page("🤝  Study partners, groups and voice rooms",
             f"**Find a partner:** post in {m('speaking-partner-finder')} or {m('study-buddy-finder')} with your band "
             "target, time zone and test date. Subscribe to **Study Buddy Requests** in "
             f"{m('get-roles')} to be notified.\n\n"
             f"**Groups:** your band group, {m('test-date-groups')} (people with the same exam date) and "
             f"{m('regional-groups')} (your region).\n\n"
             "**Which voice room?**\n"
             "🔇 **Quiet Study 1-10**: silent focus, mic off\n"
             f"🍅 **Pomodoro Focus** and {m('pomodoro-timer')}: timed study sprints\n"
             "💬 **Speaking Rooms 1-15**: practise speaking with others\n"
             "🎯 **Mock Interview Rooms**: test-style speaking practice\n"
             "👥 **Group Study 1-3**: collaborative study\n"
             "🗣️ **Conversation rooms**: casual practice by level\n"
             "🔒 **Private Rooms**: small groups (staff may check in)\n\n"
             "**Speaking-room etiquette**\n"
             "• Greet, take turns, and ask follow-up questions\n"
             "• Correct only when asked; praise good attempts\n"
             "• Never record or screenshot without everyone's permission", TEAL),

        Page("🆘  Getting help, support and ways to grow",
             "**Need help?**\n"
             f"• IELTS questions → the skill's help forum or {m('community-questions')}\n"
             f"• Server or account problems → {m('technical-support')}\n"
             f"• Anything private or urgent → open a ticket in {m('help-desk')}\n"
             f"• Report a rule break → {m('report-issue')} (never confront the person)\n"
             f"• Think a punishment was unfair → {m('ban-appeals')}\n\n"
             "**Ideas and feedback**\n"
             f"Share ideas in {m('suggestions')} and {m('event-suggestions')}, and vote in {m('polls')}.\n\n"
             "**Grow with us**\n"
             f"• Become a **Mentor** or **Helper** once you have experience, or apply to teach, moderate, create content or design: {m('open-positions')}\n"
             f"• Join the **volunteer programme**: {m('volunteer-programme')}\n"
             f"• Support the server with **Premium** ({m('premium-lounge')}) or by boosting ({m('boosters')})\n"
             f"• Bring friends: {m('invite-friends')}\n\n"
             "**Staying safe**\n"
             "Staff will never ask for your password or payment details. Ignore anyone offering \"guaranteed "
             "bands\", leaked papers or paid test-taking, and report them.", TEAL),

        Page("✅  Do's and don'ts",
             "**Do**\n"
             "✅ Study a little every day. Consistency beats cramming\n"
             "✅ Ask questions and share what you learn\n"
             "✅ Celebrate other people's progress\n"
             "✅ Use English as much as you can, mistakes included\n"
             "✅ Track your scores and review your errors\n"
             "✅ Take breaks and look after yourself\n\n"
             "**Don't**\n"
             "❌ Share leaked exam content or pirated books\n"
             "❌ Post personal information or unedited ID documents\n"
             "❌ Spam, advertise or DM people for help\n"
             "❌ Compare yourself to others. Your journey is your own\n"
             "❌ Submit work that isn't yours\n\n"
             "**Remember:** every Band 8 once struggled with the basics. Keep going, we're cheering for you! 🎉", TEAL,
             f"Questions about this guide? Ask in the help desk."),
    ]


# ════════════════════════════════ FAQ ════════════════════════════════
def faq_pages(m: M) -> list[Page]:
    foot = f"Facts last checked {FAQ_VERIFIED} against official IELTS sources. Always confirm with your test centre."
    return [
        Page("❓  Frequently asked questions",
             "Quick answers about **IELTS** and about **this server**. IELTS information below was checked against "
             f"official sources in **{FAQ_VERIFIED}**. Rules, fees and availability change and differ by country, so "
             "**always confirm with your test centre or the organisation you're applying to**.\n\n"
             "**Jump to**\n"
             "• About IELTS · • Test format · • How you can take it in 2026\n"
             "• Scoring · • Results · • Retakes, remarks and One Skill Retake\n"
             "• Test day · • Using this server", AMBER, foot),

        Page("📘  About IELTS",
             "**What is IELTS?**\n"
             "The International English Language Testing System tests your English across **Listening, Reading, "
             "Writing and Speaking**. It is jointly owned by the British Council, IDP IELTS and Cambridge "
             "University Press & Assessment and is accepted by universities, employers and governments worldwide.\n\n"
             "**Academic or General Training?**\n"
             "Listening and Speaking are the **same** in both. Reading and Writing differ.\n"
             "• **Academic:** for university study and professional registration\n"
             "• **General Training:** for work experience, training and migration to some countries\n"
             "Always check which version your university, employer or immigration authority requires.\n\n"
             "**IELTS for UKVI and Life Skills**\n"
             "UK visa applications need approved **IELTS for UKVI** tests at UKVI-approved centres. "
             "**IELTS Life Skills (A1, A2, B1)** tests Speaking and Listening only and gives a **Pass or Fail**. "
             "Requirements change, so check GOV.UK. See "
             f"{m('ielts-ukvi')} and {m('life-skills')}.", AMBER, foot),

        Page("⏱️  Test format",
             "Total time is about **2 hours 45 minutes**.\n\n"
             "```\n"
             "Listening   30 min      40 questions, 4 parts\n"
             "Reading     60 min      40 questions, 3 sections\n"
             "Writing     60 min      2 tasks\n"
             "Speaking    11-14 min   face-to-face with an examiner\n"
             "```\n"
             "• Listening, Reading and Writing are taken **on the same day, in that order, with no breaks**.\n"
             "• Speaking is on the same day or up to **7 days before or after**, depending on your centre.\n"
             "• **Writing:** spend about 20 minutes on Task 1 and 40 on Task 2. Task 2 counts **twice** as much as Task 1.\n"
             "• **Speaking** has 3 parts: introduction and interview, a long turn on a cue card, and a discussion.\n"
             "• Academic Task 1 describes a graph, table, chart or diagram. General Training Task 1 is a letter.\n\n"
             f"See {m('academic-module')}, {m('general-training-module')} and {m('test-day-guide')}.", AMBER, foot),

        Page("💻  How you can take IELTS in 2026",
             "**Paper-based IELTS has ended.** IELTS announced that **from mid-2026 all tests are delivered on "
             "computer**, with exact dates varying by country. Existing paper results stay valid for two years.\n\n"
             "**Your options now**\n"
             "• **IELTS on computer** at a test centre. Same test, format and scoring as before\n"
             "• **Computer with Writing on Paper:** in some locations you can handwrite the Writing section. "
             "Availability varies (for example, not available in the USA)\n"
             "• **IELTS Online:** Academic only, taken at home with a stable internet connection and a private space. "
             "Speaking is a live video call with an examiner\n"
             "• **IELTS for UKVI** and **Life Skills:** for UK visas, at approved centres\n\n"
             "**Access arrangements.** Tell your centre about any special requirements **at least six weeks** "
             "before your test.\n\n"
             f"Not sure what to choose? Ask in {m('registration-help')} or read {m('computer-delivered-ielts')} and {m('ielts-online')}.",
             AMBER, foot),

        Page("🎯  Scoring",
             "**Bands:** each skill is scored on a **0-9 scale in whole and half bands** (6.0, 6.5, 7.0…). "
             "Your **overall band** is the **average of the four skills**, rounded to the nearest half band.\n\n"
             "**Examples**\n"
             "```\n"
             "L 6.5  R 6.5  W 5.0  S 7.0  → avg 6.25 → overall 6.5\n"
             "L 6.5  R 6.0  W 6.0  S 6.0  → avg 6.125 → overall 6.0\n"
             "L 4.0  R 3.5  W 4.0  S 4.0  → avg 3.875 → overall 4.0\n"
             "```\n"
             "A .25 rounds up to the next half band and a .75 rounds up to the next whole band. "
             f"Try our {m('band-score-calculator')}.\n\n"
             "**How skills are marked**\n"
             "• **Listening and Reading:** 1 mark per correct answer out of 40, converted to a band\n"
             "• **Writing:** four equally weighted criteria: Task Achievement (Task 1) / Task Response (Task 2), "
             "Coherence and Cohesion, Lexical Resource, Grammatical Range and Accuracy\n"
             "• **Speaking:** four equally weighted criteria: Fluency and Coherence, Lexical Resource, "
             "Grammatical Range and Accuracy, Pronunciation\n\n"
             f"Details: {m('band-descriptors')}.", AMBER, foot),

        Page("📨  Results and validity",
             "**How long do results take?**\n"
             "```\n"
             "IELTS on computer            1-5 days (often 1-2)\n"
             "IELTS for UKVI              1-5 days\n"
             "IELTS Online                6-8 days\n"
             "IELTS for UKVI Life Skills  up to 7 days\n"
             "```\n"
             "Some tests take longer if they need extra checks. Results are shown in your online account and "
             "centres **cannot give results by phone or email**.\n\n"
             "**Test Report Form (TRF).** Computer-delivered and Online results are issued as an **electronic TRF** "
             "(eTRF) you download from your account. Some centres can send a paper TRF. Ask your centre. "
             "You can send results to organisations directly through your centre or account.\n\n"
             "**How long are results valid?** Officially **2 years** from your test date. Some organisations "
             "set their own rules, so check with the one you apply to. Some centres can no longer print a TRF "
             "for results older than two years.\n\n"
             f"See {m('results-and-trf')}.", AMBER, foot),

        Page("🔁  Retakes, remarks and One Skill Retake",
             "**How many times can I take IELTS?** There is no official limit on attempts. Check your "
             "centre for booking rules and available dates.\n\n"
             "**Enquiry on Results (remark).** If you think your score is wrong, request a remark **within 6 weeks** "
             "of your test date. You can have one or more sections re-marked. The fee is usually the same "
             "whatever you choose and is **refunded if your score improves** (some centres refund if the band "
             "changes). A remark can confirm or change your score.\n\n"
             "**One Skill Retake (OSR).** Retake just **one** of the four skills instead of the whole test.\n"
             "• Only after a full **IELTS on computer** test at a centre that offers it\n"
             "• Usually within **60 days** of the original test\n"
             "• Once per full test\n"
             "• Not available everywhere (it is not offered in the USA at the time of writing) and prices vary\n"
             "• Check that your university or organisation accepts it before booking\n"
             "• If you chose Writing on Paper, your retake must also be Writing on Paper\n\n"
             f"More: {m('remarking-and-retakes')}.", AMBER, foot),

        Page("🪪  Test day",
             "**Bring**\n"
             "• The **same ID you registered with** (passport or national ID). You need it again for Speaking\n"
             "• Clear water in a bottle with the **label removed**, if your centre allows\n\n"
             "**Leave behind**\n"
             "• Phones and **all electronic items** (if you bring a phone it must be switched off and stored away)\n"
             "• Valuables. Family and friends cannot enter the venue\n\n"
             "**Good to know**\n"
             "• On computer tests, paper and pencils are provided. Do not bring your own\n"
             "• You can change answers in Reading and Writing during those sections\n"
             "• Some centres run Speaking by **video call** at the centre, with the same identity checks\n"
             "• Arrive early and double-check your time, venue and ID the day before\n"
             "• If you cannot take the test, contact your centre as soon as possible about rescheduling or refunds\n\n"
             f"Full checklist: {m('test-day-guide')}.", AMBER, foot),

        Page("💬  Using this server",
             f"**How do I verify?** Press the button in {m('verification')}.\n\n"
             f"**How do I get roles?** Pick them from the menus in {m('get-roles')}. You can change them anytime.\n\n"
             f"**Where do I ask an IELTS question?** In the skill's help forum, {m('community-questions')} or "
             f"{m('doubt-clearing')} for class questions.\n\n"
             f"**How do ranks and levels work?** See {m('leveling-guide')} and {m('rank-guide')}.\n\n"
             f"**Where can I find classes and mock tests?** {m('class-timetable')} and {m('mock-test-schedule')}.\n\n"
             f"**How do I get my writing or speaking checked?** Post in {m('writing-feedback')} or "
             f"{m('speaking-feedback')}, following the template in the {m('member-guide')}.\n\n"
             f"**I need a private conversation with staff.** Open a ticket in {m('help-desk')}.\n\n"
             f"**Someone broke the rules.** Report it in {m('report-issue')}. Do not confront them.\n\n"
             f"**Can I join the team?** Yes. See {m('open-positions')}.\n\n"
             f"**Can I share exam papers or pirated books?** No. See rule 5 in {m('rules')}.", AMBER, foot),

        Page("🔗  Official sources",
             "Always verify important details (fees, dates, requirements) with official sources:\n\n"
             "• [ielts.org](https://ielts.org) · the IELTS partners' official site\n"
             "• [British Council IELTS](https://takeielts.britishcouncil.org)\n"
             "• [IDP IELTS](https://ielts.idp.com)\n"
             "• [Cambridge English: IELTS](https://www.cambridgeenglish.org/exams-and-tests/ielts/)\n"
             "• [GOV.UK](https://www.gov.uk) · UK visa and English language requirements\n\n"
             "**Fees** vary by country and test type, so check with your local test centre.\n\n"
             f"Spotted something outdated? Tell us in {m('suggestions')} so we can fix it.", AMBER,
             f"Last verified: {FAQ_VERIFIED}"),
    ]
