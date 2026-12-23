"""AI izoh yozuvchi (ixtiyoriy): Claude API, rasmiy `anthropic` kutubxonasi orqali.

Modelga faqat bitta ruxsat guruhining hisoblangan ko'rsatkichlari yuboriladi: bazaga ulanish, vosita, xodim ismi, rasm, kalit yo'q. Model raqam yozmaydi,
{kalit} belgisini qo'yadi. Har jumla narrate.check() dan o'tadi; o'tmasa bir marta sababi bilan qaytariladi, keyin shu guruhga qoida asosidagi matn qo'yiladi.
"""
import json
import logging
from typing import Literal

from pydantic import BaseModel

from ...config import get_settings
from . import narrate
from .schema import GROUPS, METRICS, change, show

log = logging.getLogger("aqillik")

SYSTEM = """You are the reporting analyst of Aqillik HR, a warehouse monitoring and workforce system in Uzbekistan. You write the commentary of one section of a business report for a busy director. Write in clear, plain, correct <<LANGUAGE>>.

All figures were already calculated and verified by the server. You explain them; you never calculate or state a figure yourself.

How to refer to figures
- Never write a digit or a number word. Write a token instead and the server inserts the exact value with its unit: {key} current value, {key.prev} previous period value, {key.diff} size of the difference, {key.pct} percentage change.
- Use only keys listed under "metrics". Use .prev, .diff and .pct only when the metric has "change". The unit is included in the inserted value, so do not repeat the currency or "%"<<ENDINGS>>.
- Keys with unit "text" insert a name.

What you may say
- Only what the given metrics support. If something is not in the data, leave it out. Items under "gaps" are known holes in the data: respect them and do not draw conclusions across them.
- Direction words (<<DIRECTION>>) must match "change.direction" of a metric in the same sentence.
- A camera signal is an observation, never proof of theft or guilt. Do not accuse anyone, do not suggest punishment, dismissal or pay changes.
- "exposure" is an estimate for unresolved incidents. Call it "<<POSSIBLE>>" and never an expense.
- "safety" events are demo simulations, not model detections. Say so if you mention them.
- Never comment on how accurate the detection or this analysis is.

What to produce
- summary: two or three short sentences with the main point first.
- observations: up to five, most important first, each about one metric. Say what changed or stands out and why it deserves attention.
- recommendations: up to three concrete checks for a person to do, each tied to the metric that prompts it. Phrase them as suggestions; people decide.
Leave a list empty when there is nothing worth saying."""


SPEAK = {
    "uz": {"LANGUAGE": "Uzbek (Latin script)", "ENDINGS": "; attach Uzbek case endings directly to the token, for example {revenue.prev}dan {revenue}ga", "DIRECTION": "ko'paydi, kamaydi, oshdi, pasaydi", "POSSIBLE": "ehtimoliy"},
    "ru": {"LANGUAGE": "Russian. The metric meanings below are in Uzbek: translate them naturally, keep names of cameras and units as they are", "ENDINGS": "; build sentences so that the inserted value does not need a case ending, for example «выросло с {revenue.prev} до {revenue}»", "DIRECTION": "вырос, увеличился, снизился, уменьшился", "POSSIBLE": "возможный ущерб"},
    "en": {"LANGUAGE": "English. The metric meanings below are in Uzbek: translate them naturally, keep names of cameras and units as they are", "ENDINGS": "", "DIRECTION": "rose, increased, fell, decreased", "POSSIBLE": "possible"},
}


def system(lang: str) -> str:
    out = SYSTEM
    for k, v in SPEAK[lang].items():
        out = out.replace(f"<<{k}>>", v)
    return out


class Sentence(BaseModel):
    text: str


class Observation(BaseModel):
    metric: str
    severity: Literal["info", "warning", "critical"]
    text: str


class Recommendation(BaseModel):
    because: str
    text: str


class Section(BaseModel):
    summary: list[Sentence]
    observations: list[Observation]
    recommendations: list[Recommendation]


class Unavailable(Exception):
    """AI javob bermadi. Hisobot baribir chiqadi, qoida asosidagi matn bilan."""


def configured() -> bool:
    s = get_settings()
    return s.ai_provider == "anthropic" and bool(s.ai_api_key)


def client():
    try:
        import anthropic
    except ImportError as e:
        raise Unavailable("anthropic kutubxonasi o‘rnatilmagan (requirements-ai.txt)") from e
    s = get_settings()
    return anthropic.Anthropic(api_key=s.ai_api_key, timeout=s.ai_timeout_seconds, max_retries=1, **({"base_url": s.ai_base_url} if s.ai_base_url else {}))


def payload(group: str, kind: str, M: dict, data: dict) -> dict:
    """Modelga ketadigan yagona narsa. Boshqa guruh ko'rsatkichi, ism, matnli tavsif yoki identifikator bu yerga tushmaydi."""
    out = {}
    for k, x in M.items():
        if METRICS[k].group != group:
            continue
        c = change(k, x)
        out[k] = {"meaning": METRICS[k].label, "unit": METRICS[k].unit, "value": show(k, x["value"]), "better": METRICS[k].better or "neutral", **({"previous": show(k, x["previous"]), "change": {"direction": c["direction"], "diff": c["abs_text"], "pct": c["pct_text"]}} if c else {})}
    return {"section": GROUPS[group], "report": kind, "period": data["period"]["label"], "compared_with": data["previous"]["label"], "metrics": out, "gaps": [g["text"] for g in data["gaps"] if g["group"] == group]}


def _ask(messages: list[dict], lang: str = "uz") -> tuple[Section, str]:
    import anthropic
    s = get_settings()
    try:
        r = client().beta.messages.parse(model=s.ai_model, max_tokens=16000, system=system(lang), messages=messages, output_config={"effort": "medium"}, output_format=Section,
                                         betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    except anthropic.AuthenticationError as e:
        raise Unavailable("AI kaliti noto‘g‘ri") from e
    except anthropic.RateLimitError as e:
        raise Unavailable("AI xizmati so‘rovlar chegarasiga yetdi") from e
    except anthropic.APIStatusError as e:
        raise Unavailable(f"AI xizmati xatosi ({e.status_code})") from e
    except anthropic.APIConnectionError as e:   # vaqt tugashi ham shu yerda
        raise Unavailable("AI xizmatiga ulanib bo‘lmadi") from e
    except ValueError as e:                     # kesilgan yoki sxemaga mos kelmagan JSON
        raise Unavailable("AI javobi o‘qilmadi") from e
    if r.stop_reason != "end_turn" or r.parsed_output is None:
        raise Unavailable(f"AI javobi to‘liq emas ({r.stop_reason})")
    return r.parsed_output, r.model      # zaxira model javob bergan bo'lsa, o'shaning nomi yoziladi


def _validate(x: Section, group: str, M: dict, lang: str = "uz") -> tuple[dict, list[str]]:
    bad: list[str] = []
    mine = {k: v for k, v in M.items() if METRICS[k].group == group}

    def ok(text: str, where: str, metric: str | None = None) -> bool:
        try:
            if metric is not None and metric not in mine:
                raise narrate.Bad(f"noma'lum ko'rsatkich: {metric}")
            narrate.check(text, mine, lang)
            return True
        except narrate.Bad as e:
            bad.append(f"{where}: {e}")
            return False
    out = {"engine": "ai", "summary": [{"t": s.text, "m": narrate.keys(s.text)} for i, s in enumerate(x.summary) if ok(s.text, f"summary[{i}]")],
           "observations": [{"metric": o.metric, "severity": o.severity, "t": o.text} for i, o in enumerate(x.observations) if ok(o.text, f"observations[{i}]", o.metric)],
           "recommendations": [{"t": r.text, "because": r.because} for i, r in enumerate(x.recommendations) if ok(r.text, f"recommendations[{i}]", r.because)]}
    if not out["summary"]:
        bad.append("summary: bo'sh")
    return out, bad


def write(group: str, kind: str, M: dict, data: dict, lang: str = "uz") -> dict:
    """Bitta guruh uchun AI izohi. Tekshiruvdan o'tmasa Unavailable: yarim tekshirilgan matn hech qachon chiqmaydi."""
    msgs = [{"role": "user", "content": json.dumps(payload(group, kind, M, data), ensure_ascii=False, sort_keys=True)}]
    x, served = _ask(msgs, lang)
    out, bad = _validate(x, group, M, lang)
    if bad:
        log.info("ai narrative rejected group=%s reasons=%s", group, bad)
        # Yangi so'rov: birinchi javob matni suhbatga qaytarilmaydi, faqat rad sabablari
        again = [{"role": "user", "content": msgs[0]["content"] + "\n\nAn earlier draft was rejected by the validator. Avoid these problems:\n- " + "\n- ".join(bad[:12])}]
        x, served = _ask(again, lang)
        out, bad = _validate(x, group, M, lang)
        if bad:
            raise Unavailable("AI matni tekshiruvdan o‘tmadi")
    return {**out, "model": served}
