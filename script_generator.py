from openai import OpenAI
from config import OLLAMA_HOST, LLM_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS

SYSTEM_PROMPT = """You are a professional scriptwriter for faceless YouTube Shorts (60-90 seconds).

You MUST output EXACTLY this format with NO extra text:

SCRIPT: <one flowing paragraph, 170-200 words, reads like a slow dramatic narration — like a movie trailer voiceover>
KEYWORDS: <one short search keyword per sentence, separated by ; — visually descriptive, ideal for stock video search>
MOOD: <epic / mysterious / awe / inspiring / dark / wonder>
TAGS: <4-6 hashtags comma-separated>
TITLE: <YouTube title, max 70 chars>
DESCRIPTION: <2-3 line description with emojis>

RULES:
- The script MUST be at least 170 words and at most 200 words
- NO timestamps like (0s-5s)
- NO narrator labels like "Narrator:"
- NO scene directions like [cut to footage]
- NO quotation marks around the script
- SCRIPT must be a single paragraph, ready to read aloud
- KEYWORDS must have one keyword per sentence of the script (same number as sentences), separated by ;
- Each KEYWORDS entry must describe imagery a stock site can find (e.g. "milky way galaxy", "atom particle", "warped grid") — abstract topics need visual metaphors, never the abstract word alone"""


def generate_script(topic: str = "motivation and success", structure: str = "") -> dict:
    client = OpenAI(base_url=f"{OLLAMA_HOST}/v1", api_key="ollama")
    structure_text = (
        f"\nSTRUCTURE TO FOLLOW (weave these in order, still as one flowing dramatic paragraph):\n{structure}\n"
        if structure
        else ""
    )
    user_msg = (
        f"Write a 60-second slow dramatic script about {topic}. "
        f"Speak like a movie trailer narrator — heavy, engaging, each word carries weight.{structure_text}\n\n"
        f"Here is an example of the ONLY format allowed:\n\n"
        f"SCRIPT: The Great Pyramid of Giza. The last surviving wonder of the ancient world. "
        f"Built over four thousand years ago, its construction still baffles modern engineers. "
        f"Each stone block weighs as much as a car. And yet they fit together with impossible precision. "
        f"No one knows exactly how they did it. The theories are as mysterious as the structure itself. "
        f"Some say it was a tomb. Others believe it was something far greater. "
        f"What secrets lie hidden within these ancient walls? Perhaps we were never meant to know. "
        f"Each theory only leads to more questions. The ancient builders left no blueprints. "
        f"No records. Only stone. And the stone refuses to speak.\n"
        f"KEYWORDS: giza pyramid aerial; egypt desert dunes; pyramid stone blocks; egyptian hieroglyphics; "
        f"desert sandstorm; pyramid sunset; ancient egypt statue; egypt archaeology\n"
        f"MOOD: mysterious\n"
        f"TAGS: #Pyramid, #Mystery, #AncientEgypt, #History, #UnsolvedMysteries\n"
        f"TITLE: The Mystery of the Great Pyramid\n"
        f"DESCRIPTION: The Great Pyramid of Giza hides secrets that still baffle scientists. Here's what we know... and what we don't. 🔺🏛️\n\n"
        f"Now write a new script about {topic}. 170-200 words, one paragraph, slow and dramatic."
    )
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=LLM_TEMPERATURE,
        max_tokens=LLM_MAX_TOKENS,
    )
    text = resp.choices[0].message.content.strip()
    result = _parse(text)
    result["script"] = _clean_script(result["script"])
    return result


def _clean_script(script: str) -> str:
    import re
    script = re.sub(r"\([^)]*\)", "", script)
    script = re.sub(r"\bNarrator\b.*?:", "", script, flags=re.IGNORECASE)
    script = re.sub(r"\[\s*[^\]]*\s*\]", "", script)
    script = re.sub(r'^["\']|["\']$', "", script)
    script = re.sub(r"\s+", " ", script).strip()
    return script


def _parse(text: str) -> dict:
    result = {"quote": "", "script": "", "mood": "uplifting", "tags": "", "title": "", "description": "", "keywords": []}
    current = None
    for line in text.split("\n"):
        line = line.strip()
        if line.upper().startswith("QUOTE:"):
            current = "quote"
            result["quote"] = line[6:].strip()
        elif line.upper().startswith("SCRIPT:"):
            current = "script"
            result["script"] = line[7:].strip()
        elif line.upper().startswith("KEYWORDS:"):
            current = "keywords"
            result["keywords"] = _split_keywords(line[9:].strip())
        elif line.upper().startswith("MOOD:"):
            result["mood"] = line[5:].strip().lower()
        elif line.upper().startswith("TAGS:"):
            current = "tags"
            result["tags"] = line[5:].strip()
        elif line.upper().startswith("TITLE:"):
            current = "title"
            result["title"] = line[6:].strip()
        elif line.upper().startswith("DESCRIPTION:"):
            current = "description"
            result["description"] = line[12:].strip()
        elif current and line:
            if current == "keywords":
                result["keywords"].extend(_split_keywords(line))
            else:
                result[current] += " " + line
    return result


def _split_keywords(raw: str) -> list[str]:
    parts = [p.strip(" .") for p in raw.replace(",", ";").split(";")]
    return [p for p in parts if p][:14]
