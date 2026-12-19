"""Ground task labels in a project's own description, tags and documented purpose."""
import re

# Use specific phrases before broader topic matches. No inferred capabilities
# from the programming language, owner, or popularity of a project.
TASKS = {
    "comment to dm": "Send a DM when someone comments on a post",
    "photo backup|back up and manage your photos": "Back up and organize photos",
    "photo management|photo library": "Organize a photo library",
    "screen recording|screen recorder": "Record my screen",
    "speech recognition|speech to text|transcribe speech|audio transcription": "Turn speech into text",
    "text to speech|speech synthesis": "Read text aloud",
    "offline maps|offline navigation": "Navigate offline without an internet connection",
    "personal finance|budgeting|expense tracker": "Track spending and manage a budget",
    "invoice parser|invoice extraction": "Extract data from invoices",
    "ocr|optical character recognition": "Get text from scanned documents",
    "password manager": "Store and manage passwords",
    "duplicate files|duplicate file finder": "Find duplicate files",
    "pdf editor|pdf manipulation": "Edit PDF files",
    "file sharing|file transfer|alternative to airdrop": "Send files between devices",
    "game engine": "Build a game",
    "local ai|run large language models locally|local llm": "Run AI models locally on my computer",
    "note taking|personal knowledge management": "Keep notes and organize ideas",
    "music production|digital audio workstation": "Produce music",
    "language learning": "Learn a language",
    "time tracking|time tracker": "Track time spent on work",
    "home automation|smart home": "Automate devices at home",
    "task management|task manager|todo list": "Organize tasks and to-do lists",
    "meal planning|recipe manager": "Plan meals and organize recipes",
    "email marketing|newsletter": "Manage an email newsletter",
    "video editing|video editor": "Edit videos",
    "image compression|image optimization": "Reduce image file sizes",
    "video conferencing": "Host video calls",
    "uptime monitoring|uptime monitor": "Check whether a website is down",
    "screen reader": "Access on-screen content with a screen reader",
    "web analytics": "Measure website traffic",
    "invoice generator|invoicing": "Create and manage invoices",
    "helpdesk|help desk|customer support": "Manage customer support requests",
    "inventory management": "Track stock and inventory",
    "appointment scheduling": "Let people book appointments",
    "workflow automation": "Automate repetitive workflows",
    "data visualization": "Turn data into charts",
    "whiteboard|diagramming": "Sketch ideas and diagrams",
    "video streaming|media server": "Stream media",
    "link in bio": "Share multiple links from one profile",
    "web scraping|web scraper": "Extract data from websites",
    "translation|localization": "Translate content into other languages",
    "spaced repetition": "Remember what I study",
    "realtime collaboration|real time collaboration": "Work together in real time",
    "project management": "Plan and track projects",
    "static site generator": "Publish a static website",
    "code editor": "Write and edit code",
    "database migration": "Manage database schema changes",
    "calendar app|calendar client": "Organize events on a calendar",
    "fitness tracker|workout tracker|workout log": "Track workouts and fitness goals",
    "public transit|public transport": "Plan a trip on public transportation",
    "habit tracker|habit tracking": "Build and track daily habits",
    "recipe management": "Organize cooking recipes",
    "grocery list|shopping list": "Keep a shopping list",
    "weather forecast|weather app": "Check the weather forecast",
    "ebook reader|epub reader": "Read digital books",
    "citation manager|reference manager": "Organize research papers and citations",
    "music player": "Listen to a music library",
    "music notation": "Write sheet music",
    "video player": "Play video files",
    "subtitle editor": "Edit subtitles for a video",
    "screenshot tool|screen capture": "Capture screenshots",
    "image editor|photo editor": "Edit photos and images",
    "image upscaling|image super resolution": "Increase image resolution",
    "background removal": "Remove the background from a picture",
    "face detection": "Locate faces in images",
    "object detection": "Detect objects in images",
    "machine translation": "Translate text between languages",
    "document management": "Organize and search documents",
    "file synchronization|file sync": "Keep files in sync across devices",
    "data recovery": "Recover lost files",
    "url shortener|link shortener": "Shorten long links",
    "bookmark manager": "Save and organize links",
    "rss reader|feed reader": "Follow updates from websites",
    "job board": "Find job openings",
    "resume builder": "Create a resume",
    "online store|shopping cart": "Sell products online",
    "customer relationship management": "Manage customer relationships",
    "form builder": "Create online forms",
    "survey tool|survey platform": "Collect feedback through surveys",
    "email client": "Read and manage email",
    "chat application|chat app": "Exchange messages in a chat",
    "web crawler": "Collect information from web pages",
    "test automation|automated testing": "Run software tests automatically",
    "load testing": "Test performance under load",
    "log analysis|log viewer": "Inspect application logs",
    "error tracking": "Track application errors",
    "database client|database gui": "Browse and query a database",
    "text editor": "Edit plain text",
    "api documentation": "Document an API",
    "markdown editor": "Write and edit Markdown",
    "terminal emulator": "Run commands in a terminal",
    "window manager": "Arrange desktop windows",
    "package manager": "Install and manage software packages",
    "3d modeling|3d modelling": "Create 3D models",
    "data cleaning": "Clean messy datasets",
    "time series forecasting": "Forecast trends in time series data",
    "sentiment analysis": "Analyze sentiment in text",
    "text summarization": "Summarize long documents",
    "code generation": "Generate code",
    "continuous integration": "Build and test changes automatically",
}
LABELS = {phrase: task for phrases, task in TASKS.items() for phrase in phrases.split("|")}
MATCH = re.compile(r"\b(?:" + "|".join(map(re.escape, LABELS)) + r")\b")
ACTION = re.compile(r"\b(?:to|for) ((?:build|create|manage|track|monitor|convert|analyze|visualize|"
                    r"organize|generate|edit|automate|test|share|sync|search|extract|translate|"
                    r"detect|deploy|explore|learn|run|control|collect|host|store|view|download|"
                    r"process|train|design|parse|render|play|browse|record|schedule|send|read|"
                    r"write|discover|compare|access|make|integrate|save|stream|find|plan|measure)"
                    r"\b[^.!?;\n]{5,95})(?=[.!?;\n]|$)", re.I)
PURPOSE = re.compile(r"\b(?:for|helps? (?:you|users|teams|developers)|lets? you|allows? you to) "
                     r"([\w][^.!?;\n|]{8,88})(?:[.!?;\n|]|$)", re.I)
PROBLEM_SECTION = re.compile(
    r"^#{1,4} +(?:the problem|problem statement|problem|what problem does .{1,50} solve\??) *\r?\n"
    r"\s*([A-Z][^\n<>`\[\]{}|*#]{30,175}?[.!?])(?:\s|$)", re.M | re.I
)


def task_for(repo):
    description = repo.get("description") or ""
    topics = repo.get("topics") or []
    text = " ".join([description, *topics]).casefold().replace("-", " ")
    if "instagram" in text and "comment" in text and re.search(r"\bdms?\b", text) and "automat" in text:
        return "Automatically send Instagram DMs when someone comments"
    found = MATCH.search(text)
    if found:
        return LABELS[found[0]]
    documented = PROBLEM_SECTION.search(repo.get("readme") or "")
    if documented and "://" not in documented[1] and "@" not in documented[1]:
        return documented[1]
    action = ACTION.search(description) or PURPOSE.search(description)
    if action and not re.search(r'https?://|[<>{}#@\[\]"]|\b(?:more|details|free|example|use)\b', action[1], re.I):
        phrase = action[1].strip()
        if re.search(r"\b(?:a|an|your|the|for|and|in|from|to|with|on|by|node|etc)$", phrase, re.I):
            return ""
        if len(phrase.split()) >= 3 and phrase[-1].isalnum() and (
            action.re == ACTION or re.match(r"[A-Za-z]{3,}ing\b", phrase)
        ):
            return phrase[0].upper() + phrase[1:]
    return ""


# Normalize both sides of a search. Keep technical terms and exact names intact.
SYNONYMS = (
    "photo pictures picture photos photographs pics", "image images",
    "backup backups", "organize organise organizing organising",
    "instagram insta", "dm dms", "comment comments commenting",
    "draw drawing sketch sketching", "diagram diagrams diagramming", "team teams collaboration collaborating collaborate",
    "navigate navigation", "workout workouts exercise exercises", "meeting meetings",
    "automatic automatically automation automate automated automating",
    "reply replies replying respond responding", "message messages messaging",
    "maps map", "expenses expense spending", "budget budgets budgeting",
    "receipt receipts", "appointment appointments", "reminder reminders",
    "notification notifications alerts", "sales selling sell", "shop ecommerce",
    "reading read reader", "email emails mail", "listen listening", "cook cooking",
    "presentation presentations slides slideshow", "background backgrounds",
    "travel travelling traveling trips trip", "book books ebooks ebook",
    "monitor monitoring", "traffic visits visitors", "website websites site sites",
    "chat chats chatting", "payments payment", "jobs job", "bookshelf bookcase",
    "track tracking tracker", "convert converts converting conversion converter",
    "pdf pdfs", "invoice invoices", "file files", "video videos",
    "transcribe transcription transcribing", "speech voice spoken",
    "record recording recorder", "edit editor editing", "songs song music",
    "notes note", "game games gaming", "manage manages manager management managing",
    "graph graphs chart charts", "password passwords", "scan scanned scans scanner",
    "local locally", "design designing", "build building create creating make",
    "schedule scheduling scheduler", "translate translation translator",
    "search searching searchable", "document documents docs", "recipe recipes",
    "task tasks", "subtitle subtitles captions", "share sharing transfer send",
    "compress compression compressing shrink", "learn learning study studying",
)
CANONICAL = {word: group.split()[0] for group in SYNONYMS for word in group.split()}
PHRASES = {
    "zorcha.com": "instagram comment dm automation", "zorcha": "instagram comment dm automation",
    "manychat": "instagram comment dm automation manychat",
    "direct messages": "dm", "direct message": "dm", "private message": "dm",
    "back up": "backup", "without internet": "offline", "without an internet connection": "offline",
    "without wifi": "offline", "without wi-fi": "offline", "no internet": "offline", "go offline": "offline",
    "navigate without internet": "offline maps", "scanned documents": "ocr documents",
    "save my photos": "photo backup",
    "remove the background": "background removal", "record my screen": "screen recording",
    "remind me": "reminders", "follow up": "followup",
    "when my site goes down": "uptime monitoring", "site is down": "uptime monitoring",
    "without coding": "no code", "no programming": "no code",
    "turn audio into text": "transcribe audio", "add subtitles": "video subtitles",
    "without the cloud": "local", "on my own computer": "local", "on my laptop": "local",
    "on my computer": "local", "speech to text": "transcribe speech",
    "audio to text": "transcribe audio", "spoken words into text": "transcribe speech",
    "text from images": "ocr", "text from pictures": "ocr", "text from scans": "ocr",
    "remove background": "background removal", "keep track of": "track",
}
PHRASE = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(PHRASES, key=len, reverse=True))) + r")\b")
FILLER = set("looking something tool tools app apps software project help lets let easily like people someone anyone own use using would could way solution solve problem good get allows able".split())

# Each group must match before the query is expanded. These cues are kept out
# of the document index so casual phrasing in READMEs doesn't create false tags.
INTENTS = (
    (("skydive", "openai|chatgpt|alternative|clone|copy|open source|open-source"), "skydive voice desktop"),
    (("control|operate|click|automate", "computer|desktop|mac|windows|screen", "voice|spoken|talk"), "voice desktop control"),
    (("money|spending|expenses", "where|goes|budget|track|monthly|month"), "budget expense tracker"),
    (("website|site|server", "down|offline|stops responding|outage|unreachable", "alert|notify|check|monitor"), "uptime monitor"),
    (("choose|pick|book|schedule|reserve", "time|slot|appointment", "meet|meeting|appointment|call"), "appointment scheduling"),
    (("send|share|transfer|move", "files?|photos?", "devices|phone|laptop|computer", "without uploading|without the cloud|directly|nearby"), "local file sharing"),
    (("recorded|recording|audio|speech|voice", "written|text|notes|transcrib\\w*", "meeting|interview|recorded|recording"), "meeting notes transcription"),
    (("watch|stream|play", "movies|shows|videos", "tv|television|library|home"), "media server"),
    (("remove|erase|cut out", "background|stuff behind|everything behind", "photo|picture|image|person"), "image background removal"),
    (("maps?|navigate|directions|get around", "offline|no signal|without internet|without wifi"), "offline maps"),
    (("search|find", "duplicate|duplicates|copies", "files?|photos?|pictures?"), "duplicate file finder"),
    (("turn|export|convert|publish|build", "static", "website|site|page|pages"), "static site generator"),
    (("remember|save|store|keep|organize", "passwords|logins|credentials"), "password manager"),
    (("follow|read|keep up", "blogs|news|websites", "feeds?|one place|updates"), "rss reader"),
    (("measure|see|count|track", "visitors|traffic|page views", "website|site|pages"), "web analytics"),
    (("how long|hours|time spent", "work|projects|tasks|clients", "track|measure|log|record"), "time tracker"),
    (("read|speak|say", "aloud|out loud", "text|documents|articles|pdf"), "text to speech"),
)
INTENT_PATTERNS = tuple(
    (tuple(re.compile(r"\b(?:" + cue + r")\b") for cue in cues), intent)
    for cues, intent in INTENTS
)


def task_queries(query):
    """Yield canonical task phrases while retaining the original query as evidence."""
    normalized = query.casefold() + "\n" + normalize(query)
    for cues, intent in INTENT_PATTERNS:
        if all(pattern.search(normalized) for pattern in cues):
            yield intent


def normalize(text):
    return PHRASE.sub(lambda m: PHRASES[m[0]], text.casefold())
