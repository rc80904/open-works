import re
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
COMMON_WORDS_PATH = Path(__file__).resolve().parent / "data" / "common_words.txt"

HONORIFICS = {
    "mr", "mrs", "ms", "miss", "dr", "prof", "professor", "sir", "lord", "lady",
    "king", "queen", "prince", "princess", "president", "captain", "capt", "col",
    "colonel", "gen", "general", "rev", "reverend", "st", "saint",
}

COMMON_FIRST_NAMES = {
    "aaron", "abraham", "adam", "adrian", "alan", "albert", "alexander", "alfred",
    "alice", "alison", "allen", "amanda", "amy", "andrea", "andrew", "angela",
    "ann", "anna", "anne", "anthony", "antonio", "arthur", "ashley", "austin",
    "barbara", "barry", "benjamin", "bernard", "betty", "beverly", "billy", "bobby",
    "brad", "bradley", "brandon", "brenda", "brian", "bruce", "bryan", "carl",
    "carol", "carole", "caroline", "carolyn", "catherine", "charles", "charlotte",
    "cheryl", "chris", "christina", "christine", "christopher", "claire", "clara",
    "clarence", "claude", "claudia", "clayton", "clifford", "clinton", "clyde",
    "colin", "connie", "craig", "curtis", "cynthia", "dale", "dan", "daniel",
    "danny", "darrell", "darren", "dave", "david", "deborah", "debra", "denise",
    "dennis", "derek", "diana", "diane", "donald", "donna", "doris", "dorothy",
    "douglas", "duncan", "dustin", "dwayne", "dwight", "earl", "eddie", "edgar",
    "edith", "edmund", "edward", "edwin", "eileen", "elaine", "eleanor", "elena",
    "elizabeth", "ellen", "elliot", "elliott", "elmer", "emily", "emma", "eric",
    "erica", "erik", "ernest", "esther", "ethan", "ethel", "eugene", "evelyn",
    "florence", "floyd", "frances", "francis", "fred", "frederick", "gabriel",
    "gail", "garry", "gary", "geoffrey", "george", "gerald", "gertrude", "gilbert",
    "gina", "glenn", "gloria", "gordon", "graham", "greg", "gregory", "harold",
    "harriet", "harry", "harvey", "helen", "henri", "henry", "herbert", "herman",
    "howard", "hugh", "hugo", "ian", "irene", "isaac", "isabel", "ivan", "jacob",
    "jacqueline", "james", "jamie", "jane", "janet", "janice", "jared", "jason",
    "jean", "jeff", "jeffrey", "jennifer", "jenny", "jeremy", "jerome", "jerry",
    "jesse", "jessica", "jill", "jim", "jimmy", "joan", "joanne", "joe", "joel",
    "john", "johnny", "jon", "jonathan", "jose", "joseph", "joshua", "joyce",
    "juan", "judith", "judy", "julia", "julian", "julie", "justin", "karen",
    "karl", "kate", "katherine", "kathleen", "kathryn", "kathy", "katie", "keith",
    "kelly", "ken", "kenneth", "kevin", "kimberly", "kirk", "kristen", "kristin",
    "kurt", "kyle", "larry", "laura", "lauren", "laurence", "lawrence", "leah",
    "lee", "leon", "leonard", "leslie", "lester", "lewis", "lillian", "linda",
    "lindsay", "lisa", "lloyd", "lockwood", "lois", "lorenzo", "lori", "louis",
    "louise", "lucas", "lucy", "luke", "lydia", "lynn", "mabel", "madeleine",
    "madeline", "malcolm", "manuel", "marc", "marcus", "margaret", "maria",
    "marian", "marie", "marilyn", "mario", "marion", "marjorie", "marlene",
    "marsha", "martha", "martin", "marvin", "mary", "matthew", "maureen",
    "maurice", "max", "megan", "melanie", "melinda", "melissa", "michael",
    "michele", "michelle", "mildred", "milton", "miriam", "mitchell", "molly",
    "monica", "morgan", "morris", "moses", "murray", "nancy", "naomi", "natalie",
    "nathan", "nathaniel", "neil", "nelson", "nicholas", "nicole", "nigel",
    "noah", "noel", "nora", "norma", "norman", "oliver", "olivia", "oscar",
    "owen", "pamela", "patricia", "patrick", "paul", "paula", "pauline", "pedro",
    "peggy", "peter", "philip", "phillip", "phyllis", "pierre", "rachel", "ralph",
    "randall", "randy", "raymond", "rebecca", "reginald", "rene", "rhonda",
    "richard", "rick", "ricky", "rita", "robert", "roberta", "roberto", "rodney",
    "roger", "roland", "ronald", "rosa", "rosalie", "rosemary", "ross", "roy",
    "russell", "ruth", "ryan", "sabrina", "sally", "sam", "samantha", "samuel",
    "sandra", "sara", "sarah", "scott", "sean", "sebastian", "sharon", "shaun",
    "shawn", "sheila", "sherry", "shirley", "sidney", "simon", "sophia",
    "stacey", "stacy", "stanley", "stephan", "stephanie", "stephen", "steve",
    "steven", "stewart", "stuart", "susan", "suzanne", "sylvia", "tamara",
    "tammy", "tanya", "teresa", "terrence", "terry", "theodore", "theresa",
    "thomas", "tim", "timothy", "tina", "todd", "tom", "tommy", "tony",
    "tracy", "travis", "trevor", "troy", "tyler", "valerie", "vanessa",
    "vernon", "veronica", "vicki", "vickie", "victoria", "vincent", "virginia",
    "vivian", "wade", "wallace", "walter", "wanda", "warren", "wayne", "wendy",
    "wesley", "wilbur", "wilfred", "william", "willie", "wilson", "winston",
    "yvonne", "zachary", "hans", "franz", "otto", "heinrich", "johann",
    "ludwig", "wolfgang", "giuseppe", "giovanni", "leonardo", "galileo",
    "charles", "darwin", "newton", "pasteur", "einstein", "aristotle", "plato",
    "socrates", "shakespeare", "johnson", "perkin", "dodsley", "galton",
}

COUNTRIES_AND_REGIONS = {
    "afghanistan", "africa", "alabama", "alaska", "albania", "algeria", "amazon",
    "america", "americas", "andes", "antarctic", "antarctica", "arctic", "argentina",
    "arizona", "arkansas", "asia", "atlantic", "australia", "austria", "bahamas",
    "baltic", "bangladesh", "barbados", "belarus", "belgium", "belize", "bengal",
    "bhutan", "bolivia", "borneo", "botswana", "brazil", "britain", "bulgaria",
    "burma", "california", "cambodia", "cameroon", "canada", "caribbean", "chile",
    "china", "colombia", "colorado", "congo", "connecticut", "cornwall", "corsica",
    "croatia", "cuba", "cyprus", "czech", "dakota", "delaware", "denmark",
    "devon", "ecuador", "egypt", "england", "estonia", "ethiopia", "eurasia",
    "europe", "fiji", "finland", "florida", "france", "galapagos", "georgia",
    "germany", "ghana", "gibraltar", "greece", "greenland", "guatemala", "guinea",
    "haiti", "hawaii", "holland", "honduras", "hungary", "iceland", "idaho",
    "illinois", "india", "indiana", "indonesia", "iowa", "iran", "iraq",
    "ireland", "israel", "italy", "jamaica", "japan", "java", "jordan", "kansas",
    "kazakhstan", "kent", "kentucky", "kenya", "korea", "kuwait", "laos",
    "latvia", "lebanon", "liberia", "libya", "lithuania", "louisiana", "luxembourg",
    "madagascar", "maine", "malaysia", "mali", "malta", "manitoba", "maryland",
    "massachusetts", "mediterranean", "mesopotamia", "mexico", "michigan",
    "minnesota", "mississippi", "missouri", "mongolia", "montana", "morocco",
    "mozambique", "myanmar", "namibia", "nebraska", "nepal", "netherlands",
    "nevada", "newfoundland", "nicaragua", "niger", "nigeria", "norfolk",
    "normandy", "norway", "ohio", "oklahoma", "oman", "ontario", "oregon",
    "pacific", "pakistan", "palestine", "panama", "paraguay", "pennsylvania",
    "persia", "peru", "philippines", "poland", "polynesia", "portugal", "prussia",
    "quebec", "queensland", "romania", "russia", "rwanda", "sahara", "samoa",
    "scandinavia", "scotland", "senegal", "serbia", "siberia", "sicily",
    "singapore", "slovakia", "slovenia", "somalia", "spain", "sudan", "sumatra",
    "sussex", "sweden", "switzerland", "syria", "taiwan", "tanzania", "tasmania",
    "tennessee", "texas", "thailand", "tibet", "tunisia", "turkey", "uganda",
    "ukraine", "uruguay", "utah", "venezuela", "vermont", "victoria", "vietnam",
    "virginia", "wales", "washington", "wisconsin", "wyoming", "yemen",
    "yorkshire", "yugoslavia", "zambia", "zimbabwe",
}

MULTI_LOC_PHRASES = {
    ("new", "zealand"), ("new", "york"), ("new", "south", "wales"), ("new", "england"),
    ("new", "delhi"), ("new", "orleans"), ("new", "jersey"), ("new", "mexico"),
    ("united", "states"), ("united", "kingdom"), ("great", "britain"),
    ("south", "africa"), ("south", "america"), ("north", "america"),
    ("central", "america"), ("latin", "america"), ("middle", "east"),
    ("far", "east"), ("south", "pacific"), ("north", "atlantic"),
    ("south", "atlantic"), ("indian", "ocean"), ("pacific", "ocean"),
    ("atlantic", "ocean"), ("arctic", "ocean"), ("hong", "kong"),
    ("san", "francisco"), ("los", "angeles"), ("las", "vegas"),
    ("sri", "lanka"), ("costa", "rica"), ("puerto", "rico"),
    ("cape", "town"), ("buenos", "aires"), ("rio", "de", "janeiro"),
    ("st", "helena"), ("saint", "helena"), ("sierra", "leone"),
    ("papua", "new", "guinea"), ("ivory", "coast"), ("saudi", "arabia"),
    ("czech", "republic"), ("soviet", "union"),
}

MAJOR_CITIES = {
    "amsterdam", "athens", "atlanta", "auckland", "austin", "baghdad", "bangkok",
    "barcelona", "beijing", "beirut", "belfast", "belgrade", "berlin", "bern",
    "birmingham", "bogota", "bombay", "bonn", "bordeaux", "boston", "bristol",
    "brussels", "bucharest", "budapest", "cairo", "calcutta", "calgary",
    "cambridge", "canberra", "caracas", "cardiff", "chicago", "cincinnati",
    "cleveland", "cologne", "colombo", "copenhagen", "dallas", "damascus",
    "delhi", "denver", "detroit", "dubai", "dublin", "dunedin", "edinburgh",
    "florence", "frankfurt", "geneva", "glasgow", "gothenburg", "greenwich",
    "hamburg", "hanoi", "havana", "helsinki", "hiroshima", "houston", "istanbul",
    "jakarta", "jerusalem", "johannesburg", "kabul", "karachi", "kathmandu",
    "kiev", "kyiv", "kyoto", "lagos", "lahore", "leeds", "leipzig", "lima",
    "lisbon", "liverpool", "london", "lyon", "madrid", "manchester", "manila",
    "marseille", "melbourne", "memphis", "miami", "milan", "milwaukee",
    "minneapolis", "montreal", "moscow", "mumbai", "munich", "nairobi",
    "naples", "nashville", "newcastle", "nottingham", "osaka", "oslo", "ottawa",
    "oxford", "paris", "perth", "philadelphia", "phoenix", "pittsburgh",
    "portland", "prague", "pretoria", "quito", "reykjavik", "richmond", "rome",
    "rotterdam", "sacramento", "salzburg", "santiago", "seattle", "seoul",
    "seville", "shanghai", "sheffield", "sofia", "stockholm", "strasbourg",
    "stuttgart", "sydney", "taipei", "tehran", "tokyo", "toronto", "toulouse",
    "tripoli", "tunis", "turin", "vancouver", "venice", "vienna", "warsaw",
    "wellington", "winnipeg", "york", "zurich",
}

ORG_ACRONYMS = {
    "OECD", "UNESCO", "UNICEF", "NASA", "WHO", "WTO", "IMF", "NATO", "OPEC",
    "BBC", "CNN", "MIT", "FBI", "CIA", "UN", "EU", "USA", "UK", "US", "USSR",
    "MSC", "ATC", "IBM", "WWF", "NGO", "NHS", "NOAA", "FAO", "ILO", "UNHCR",
    "UNEP", "AIDS", "HIV", "GDP",  # wait: exclude GDP/AIDS/HIV? Keep acronyms only for orgs/places!
}
ORG_ACRONYMS -= {"AIDS", "HIV", "GDP"}

ORG_KEYWORDS = {
    "university", "institute", "college", "association", "organization",
    "organisation", "corporation", "company", "agency", "department",
    "ministry", "commission", "council", "committee", "foundation", "museum",
    "hospital", "bank", "society", "centre", "center", "laboratory", "academy",
    "authority", "board", "union", "league", "parliament", "congress", "senate",
    "crusade", "campaign", "stewardship", "press", "times", "journal",
    "observer", "guardian", "trust", "guild", "royal", "national", "federal",
    "bureau", "service", "school", "schools",
}

ORG_HEAD_KEYWORDS = {
    "university", "institute", "college", "association", "organization",
    "organisation", "corporation", "company", "agency", "department",
    "ministry", "commission", "council", "committee", "foundation", "museum",
    "hospital", "bank", "society", "centre", "center", "laboratory", "academy",
    "authority", "board", "union", "league", "parliament", "congress", "senate",
    "crusade", "campaign", "bureau", "trust",
}

GEO_KEYWORDS = {
    "mount", "mt", "lake", "river", "sea", "ocean", "bay", "gulf", "island",
    "islands", "peninsula", "desert", "valley", "canyon", "strait", "channel",
    "street", "road", "avenue", "square", "bridge", "harbour", "harbor", "port",
    "inn", "bar", "palace", "castle", "cathedral", "tower", "theatre", "theater",
    "forest", "park", "hills", "mountain", "mountains", "basin", "plateau",
}

CONNECTORS = {"of", "the", "and", "for", "in", "on", "at", "de", "du", "la", "le", "van", "von", "del"}

NOT_PROPER_WORDS = {
    "i", "i'm", "i've", "i'd", "i'll",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
    "spring", "summer", "autumn", "fall", "winter",
    "today", "yesterday", "tomorrow", "now", "then", "here", "there",
    "however", "moreover", "furthermore", "therefore", "nevertheless",
    "nonetheless", "meanwhile", "consequently", "additionally", "alternatively",
    "although", "though", "because", "since", "while", "whereas", "unless",
    "until", "when", "whenever", "where", "wherever", "whether", "if",
    "first", "second", "third", "fourth", "finally", "lastly", "next",
    "initially", "eventually", "recently", "currently", "traditionally",
    "historically", "originally", "apparently", "unfortunately", "fortunately",
    "indeed", "perhaps", "maybe", "probably", "possibly", "certainly",
    "clearly", "obviously", "especially", "particularly", "specifically",
    "generally", "usually", "normally", "typically", "often", "sometimes",
    "always", "never", "still", "yet", "already", "also", "even", "only",
    "just", "almost", "nearly", "about", "around", "many", "most", "some",
    "several", "few", "all", "both", "each", "every", "either", "neither",
    "no", "none", "not", "nothing", "nobody", "another", "other", "others",
    "such", "this", "that", "these", "those", "there", "here", "what", "which",
    "who", "whom", "whose", "why", "how", "as", "at", "by", "for", "from",
    "in", "into", "like", "near", "of", "on", "onto", "over", "per", "through",
    "to", "under", "until", "up", "upon", "with", "within", "without", "after",
    "before", "during", "between", "among", "against", "across", "behind",
    "beyond", "despite", "except", "since", "throughout", "toward", "towards",
    "a", "an", "the", "and", "but", "or", "nor", "so", "for", "yet",
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "he", "she", "it", "they", "we", "you", "his", "her", "its", "their", "our", "your",
    "adults", "children", "people", "researchers", "scientists", "studies", "research",
    "figure", "table", "section", "paragraph", "chapter", "part", "page",
    "yes", "true", "false",
}

NAME_PREFIX_PARTICLES = {"de", "van", "von", "del", "la", "le", "da", "di", "mac", "mc", "o"}

NATIONALITIES = {
    "scottish", "english", "welsh", "irish", "british", "american", "australian",
    "canadian", "chinese", "japanese", "german", "french", "italian", "spanish",
    "russian", "indian", "african", "european", "asian", "greek", "roman",
    "latin", "egyptian", "persian", "dutch", "swedish", "norwegian", "danish",
    "finnish", "polish", "austrian", "swiss", "portuguese", "brazilian",
    "mexican", "korean", "vietnamese", "thai", "turkish", "arab", "arabic",
    "israeli", "nigerian", "kenyan", "zealander", "inuit", "anglo",
}


def _load_common_words() -> set[str]:
    if not COMMON_WORDS_PATH.exists():
        return set()
    try:
        return {
            line.strip().lower()
            for line in COMMON_WORDS_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    except Exception:
        return set()


COMMON_LOWERCASE_WORDS: set[str] = _load_common_words()
PROPER_GAZETTEER = COUNTRIES_AND_REGIONS | MAJOR_CITIES | NATIONALITIES


def _is_common_word(base: str) -> bool:
    if not base or base in PROPER_GAZETTEER:
        return False
    if base in NOT_PROPER_WORDS or base in COMMON_LOWERCASE_WORDS:
        return True
    if len(base) > 3 and base.endswith("s") and base[:-1] in COMMON_LOWERCASE_WORDS:
        return True
    if len(base) > 4 and base.endswith("es") and base[:-2] in COMMON_LOWERCASE_WORDS:
        return True
    if len(base) > 4 and base.endswith("ies") and (base[:-3] + "y") in COMMON_LOWERCASE_WORDS:
        return True
    if len(base) > 4 and base.endswith("ed") and (base[:-2] in COMMON_LOWERCASE_WORDS or (base[:-1]) in COMMON_LOWERCASE_WORDS):
        return True
    if len(base) > 5 and base.endswith("ing") and (base[:-3] in COMMON_LOWERCASE_WORDS or (base[:-3] + "e") in COMMON_LOWERCASE_WORDS):
        return True
    return False


def _base_lower(raw: str) -> str:
    w = raw.lower().replace("’", "'")
    if w.endswith("'s"):
        w = w[:-2]
    elif w.endswith("s'"):
        w = w[:-1]
    return w


def _is_title_cap(raw: str) -> bool:
    return bool(raw) and raw[0].isupper() and any(c.islower() for c in raw[1:])


def _is_all_caps(raw: str) -> bool:
    letters = [c for c in raw if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def _is_sentence_start(text: str, start: int) -> bool:
    j = start - 1
    while j >= 0 and text[j].isspace():
        j -= 1
    if j < 0:
        return True
    # Walk back past opening quotes/brackets
    while j >= 0 and text[j] in "\"'“‘([【":
        j -= 1
        while j >= 0 and text[j].isspace():
            j -= 1
    if j < 0:
        return True
    if text[j] in ".!?:;—–":
        # Check if '.' is part of an honorific like "Mr." or "Dr."
        if text[j] == ".":
            k = j - 1
            while k >= 0 and text[k].isalpha():
                k -= 1
            prev_word = text[k + 1 : j].lower()
            if prev_word in HONORIFICS or len(prev_word) == 1:
                return False
        return True
    return False


def _tokenize(text: str) -> list[dict[str, Any]]:
    tokens = []
    for m in TOKEN_RE.finditer(text):
        raw = m.group(0)
        tokens.append(
            {
                "start": m.start(),
                "end": m.end(),
                "raw": raw,
                "lower": raw.lower().replace("’", "'"),
                "base": _base_lower(raw),
                "is_cap": _is_title_cap(raw),
                "is_all_caps": _is_all_caps(raw),
                "sent_start": _is_sentence_start(text, m.start()),
            }
        )
    return tokens


def _contiguous(text: str, tok_a: dict[str, Any], tok_b: dict[str, Any]) -> bool:
    between = text[tok_a["end"] : tok_b["start"]]
    return bool(re.fullmatch(r"[\s.]+", between)) and "\n" not in between


def _detect_sentence_proper_tokens(text: str) -> tuple[list[dict[str, Any]], dict[int, str]]:
    tokens = _tokenize(text)
    n = len(tokens)
    marks: dict[int, str] = {}

    # 1. Honorific + capitalized name(s) (e.g. Mr. White, Dr Lockwood Smith, Sir Isaac Newton)
    for i in range(n):
        t = tokens[i]
        if (t["is_cap"] or t["is_all_caps"]) and t["base"] in HONORIFICS:
            j = i + 1
            if j < n and _contiguous(text, tokens[i], tokens[j]) and (tokens[j]["is_cap"] or tokens[j]["is_all_caps"]):
                marks[i] = "PERSON"
                while j < n and j <= i + 3 and _contiguous(text, tokens[j - 1], tokens[j]):
                    nxt = tokens[j]
                    if nxt["is_cap"] or (nxt["base"] in NAME_PREFIX_PARTICLES and j + 1 < n and tokens[j + 1]["is_cap"]):
                        marks[j] = "PERSON"
                        j += 1
                    else:
                        break

    # 2. First name + capitalized surname(s) (e.g. William Henry Perkin, Robert Dodsley)
    for i in range(n):
        t = tokens[i]
        if t["is_cap"] and t["base"] in COMMON_FIRST_NAMES:
            j = i + 1
            if j < n and _contiguous(text, tokens[i], tokens[j]) and tokens[j]["is_cap"] and tokens[j]["base"] not in NOT_PROPER_WORDS:
                marks[i] = "PERSON"
                while j < n and j <= i + 3 and _contiguous(text, tokens[j - 1], tokens[j]):
                    nxt = tokens[j]
                    if (nxt["is_cap"] and nxt["base"] not in NOT_PROPER_WORDS) or (
                        nxt["base"] in NAME_PREFIX_PARTICLES and j + 1 < n and tokens[j + 1]["is_cap"]
                    ):
                        marks[j] = "PERSON"
                        j += 1
                    else:
                        break

    # 3. Multi-word place phrases (e.g. New Zealand, United States, South Pacific)
    for i in range(n):
        for length in (3, 2):
            if i + length > n:
                continue
            ok = True
            for k in range(length):
                tk = tokens[i + k]
                if not (tk["is_cap"] or tk["is_all_caps"]):
                    ok = False
                    break
                if k > 0 and not _contiguous(text, tokens[i + k - 1], tk):
                    ok = False
                    break
            if ok:
                seq = tuple(tokens[i + k]["base"] for k in range(length))
                if seq in MULTI_LOC_PHRASES:
                    for k in range(length):
                        marks.setdefault(i + k, "LOC")

    # 4. Capitalized multi-word phrases containing ORG_HEAD_KEYWORDS or GEO_KEYWORDS
    # e.g. University of Cambridge, National Literacy Crusade, Holborn Bar, Golden Anchor Inn
    i = 0
    while i < n:
        if tokens[i]["is_cap"] or tokens[i]["is_all_caps"]:
            end_j = i
            j = i + 1
            while j < n and _contiguous(text, tokens[j - 1], tokens[j]):
                tk = tokens[j]
                if tk["is_cap"] or tk["is_all_caps"]:
                    end_j = j
                    j += 1
                elif tk["lower"] in CONNECTORS and j + 1 < n and _contiguous(text, tk, tokens[j + 1]) and (
                    tokens[j + 1]["is_cap"] or tokens[j + 1]["is_all_caps"]
                ):
                    j += 1
                else:
                    break
            if end_j > i:
                span_bases = {tokens[k]["base"] for k in range(i, end_j + 1)}
                if span_bases & ORG_HEAD_KEYWORDS:
                    for k in range(i, end_j + 1):
                        tk = tokens[k]
                        if (tk["is_cap"] and not _is_common_word(tk["base"])) or (
                            tk["is_all_caps"] and tk["raw"] in ORG_ACRONYMS
                        ):
                            marks.setdefault(k, "ORG")
                elif span_bases & GEO_KEYWORDS:
                    for k in range(i, end_j + 1):
                        tk = tokens[k]
                        if (tk["is_cap"] and not _is_common_word(tk["base"])) or (
                            tk["is_all_caps"] and tk["raw"] in ORG_ACRONYMS
                        ):
                            marks.setdefault(k, "LOC")
            i = end_j + 1
        else:
            i += 1

    # 5. Gazetteer single tokens & ORG acronyms
    for i, t in enumerate(tokens):
        if i in marks:
            continue
        if t["is_all_caps"] and t["raw"] in ORG_ACRONYMS:
            marks[i] = "ORG"
            continue
        if t["is_cap"]:
            if t["base"] in COUNTRIES_AND_REGIONS or t["base"] in MAJOR_CITIES or t["base"] in NATIONALITIES:
                marks[i] = "LOC"
                continue
            if t["base"] in COMMON_FIRST_NAMES and not t["sent_start"]:
                marks[i] = "PERSON"
                continue

    # 6. Mid-sentence capitalized words (only if NOT a known common English word)
    for i, t in enumerate(tokens):
        if i in marks:
            continue
        if not t["sent_start"] and t["is_cap"] and not _is_common_word(t["base"]):
            marks[i] = "PROPER"

    return tokens, marks


def annotate_sentences_proper_nouns(sentences: list[dict[str, Any]]) -> None:
    """Annotate each sentence dict with context-sensitive `properSpans`."""
    per_sentence: list[tuple[list[dict[str, Any]], dict[int, str]]] = []
    lowercase_bases: set[str] = set()
    mid_sentence_proper_bases: dict[str, str] = {}

    for s in sentences:
        text = s.get("en") or ""
        tokens, marks = _detect_sentence_proper_tokens(text)
        per_sentence.append((tokens, marks))

        for i, t in enumerate(tokens):
            if not t["is_cap"] and not t["is_all_caps"]:
                lowercase_bases.add(t["base"])
            if i in marks and not t["sent_start"] and not _is_common_word(t["base"]):
                mid_sentence_proper_bases.setdefault(t["base"], marks[i])

    # Safe same-passage propagation: ONLY to sentence-initial capitalized tokens whose
    # base form NEVER appears lowercase anywhere in the passage (so `Mr. White` never affects `white` or `White snow`).
    propagatable = {
        b: cat for b, cat in mid_sentence_proper_bases.items() if b not in lowercase_bases and len(b) >= 2
    }

    for s, (tokens, marks) in zip(sentences, per_sentence):
        for i, t in enumerate(tokens):
            if i not in marks and t["sent_start"] and t["is_cap"] and t["base"] in propagatable:
                marks[i] = propagatable[t["base"]]

        spans = []
        for i in sorted(marks.keys()):
            t = tokens[i]
            spans.append(
                {
                    "start": t["start"],
                    "end": t["end"],
                    "text": t["raw"],
                    "category": marks[i],
                }
            )
        s["properSpans"] = spans
