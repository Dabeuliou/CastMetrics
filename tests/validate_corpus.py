#!/usr/bin/env python3
"""
Validate CastMetrics Locale parsing rules against tests/corpus.json and regression cases.
Dynamically reads `local parser = { ... }` from Locales/{enUS,frFR,deDE,esES}.lua
and mirrors TooltipParser.lua behavior.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent.parent
LOCALES_DIR = ROOT_DIR / "Locales"
CORPUS_PATH = Path(__file__).resolve().parent / "corpus.json"
LOCALE_CODES = ("enUS", "frFR", "deDE", "esES")

# Stub player stats matching tests/run_tests.lua
UNIT_HEALTH_MAX = 100000.0
UNIT_DAMAGE_MIN = 1000.0
UNIT_DAMAGE_MAX = 1200.0

LUA_PUNC = r"""!"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~"""


# ---------------------------------------------------------------------------
# Lua `local parser = { ... }` reader
# ---------------------------------------------------------------------------

class LuaSyntaxError(RuntimeError):
    pass


class LuaLexer:
    def __init__(self, src: str) -> None:
        self.src = src
        self.pos = 0
        self.n = len(src)

    def skip_ws_and_comments(self) -> None:
        while self.pos < self.n:
            ch = self.src[self.pos]
            if ch in " \t\r\n":
                self.pos += 1
            elif self.src.startswith("--[[", self.pos):
                end = self.src.find("]]", self.pos + 4)
                self.pos = self.n if end == -1 else end + 2
            elif self.src.startswith("--", self.pos):
                nl = self.src.find("\n", self.pos)
                self.pos = self.n if nl == -1 else nl + 1
            else:
                break

    def peek_char(self) -> str:
        self.skip_ws_and_comments()
        return self.src[self.pos] if self.pos < self.n else ""

    def read_string(self) -> str:
        quote = self.src[self.pos]
        self.pos += 1
        raw_bytes = bytearray()
        while self.pos < self.n:
            ch = self.src[self.pos]
            self.pos += 1
            if ch == quote:
                return raw_bytes.decode("utf-8", errors="replace")
            if ch == "\\":
                if self.pos >= self.n:
                    raise LuaSyntaxError("Unterminated escape")
                esc = self.src[self.pos]
                self.pos += 1
                if esc == "n":
                    raw_bytes.extend(b"\n")
                elif esc == "r":
                    raw_bytes.extend(b"\r")
                elif esc == "t":
                    raw_bytes.extend(b"\t")
                elif esc in ("\\", '"', "'"):
                    raw_bytes.extend(esc.encode("utf-8"))
                elif esc == "x" and self.pos + 2 <= self.n:
                    raw_bytes.append(int(self.src[self.pos : self.pos + 2], 16))
                    self.pos += 2
                elif esc.isdigit():
                    digits = esc
                    for _ in range(2):
                        if self.pos < self.n and self.src[self.pos].isdigit():
                            digits += self.src[self.pos]
                            self.pos += 1
                        else:
                            break
                    raw_bytes.append(int(digits) & 0xFF)
                else:
                    raw_bytes.extend(esc.encode("utf-8"))
            else:
                raw_bytes.extend(ch.encode("utf-8"))
        raise LuaSyntaxError("Unterminated string")

    def read_ident(self) -> str:
        start = self.pos
        while self.pos < self.n and (self.src[self.pos].isalnum() or self.src[self.pos] == "_"):
            self.pos += 1
        return self.src[start : self.pos]

    def read_number(self) -> int | float:
        start = self.pos
        if self.src[self.pos] == "-":
            self.pos += 1
        has_dot = False
        while self.pos < self.n:
            c = self.src[self.pos]
            if c.isdigit():
                self.pos += 1
            elif c == "." and not has_dot and self.pos + 1 < self.n and self.src[self.pos + 1].isdigit():
                has_dot = True
                self.pos += 1
            else:
                break
        txt = self.src[start : self.pos]
        return float(txt) if has_dot else int(txt)

    def expect(self, token: str) -> None:
        self.skip_ws_and_comments()
        if not self.src.startswith(token, self.pos):
            snippet = self.src[self.pos : self.pos + 40].replace("\n", "\\n")
            raise LuaSyntaxError(f"Expected {token!r} at pos {self.pos}, got {snippet!r}")
        self.pos += len(token)


class LuaTable(dict):
    def __init__(self) -> None:
        super().__init__()
        self.array: list[Any] = []


def parse_lua_value(lex: LuaLexer) -> Any:
    val = parse_lua_atom(lex)
    while True:
        lex.skip_ws_and_comments()
        if lex.src.startswith("..", lex.pos):
            lex.pos += 2
            rhs = parse_lua_atom(lex)
            val = f"{val}{rhs}"
        else:
            break
    return val


def parse_lua_atom(lex: LuaLexer) -> Any:
    ch = lex.peek_char()
    if ch in ('"', "'"):
        return lex.read_string()
    if ch == "{":
        return parse_lua_table(lex)
    if ch.isdigit() or (ch == "-" and lex.pos + 1 < lex.n and lex.src[lex.pos + 1].isdigit()):
        return lex.read_number()
    if ch.isalpha() or ch == "_":
        ident = lex.read_ident()
        if ident == "true":
            return True
        if ident == "false":
            return False
        if ident == "nil":
            return None
        return ident
    snippet = lex.src[lex.pos : lex.pos + 40].replace("\n", "\\n")
    raise LuaSyntaxError(f"Unexpected token at pos {lex.pos}: {snippet!r}")


def parse_lua_table(lex: LuaLexer) -> LuaTable | list[Any] | dict[str, Any]:
    lex.expect("{")
    tbl = LuaTable()
    while True:
        ch = lex.peek_char()
        if ch == "}":
            lex.pos += 1
            break
        if ch == "[":
            lex.pos += 1
            key = parse_lua_value(lex)
            lex.expect("]")
            lex.expect("=")
            tbl[key] = parse_lua_value(lex)
        elif ch.isalpha() or ch == "_":
            saved = lex.pos
            ident = lex.read_ident()
            if lex.peek_char() == "=" and not lex.src.startswith("==", lex.pos):
                lex.pos += 1
                tbl[ident] = parse_lua_value(lex)
            else:
                lex.pos = saved
                tbl.array.append(parse_lua_value(lex))
        else:
            tbl.array.append(parse_lua_value(lex))

        sep = lex.peek_char()
        if sep in (",", ";"):
            lex.pos += 1
        elif sep == "}":
            continue
        else:
            snippet = lex.src[lex.pos : lex.pos + 40].replace("\n", "\\n")
            raise LuaSyntaxError(f"Expected ',' or '}}' in table at pos {lex.pos}, got {snippet!r}")

    if tbl.array and not tbl:
        return tbl.array
    if tbl and not tbl.array:
        return dict(tbl)
    return tbl


def load_locale_parser(loc_code: str) -> dict[str, Any]:
    path = LOCALES_DIR / f"{loc_code}.lua"
    src = path.read_text(encoding="utf-8")
    m = re.search(r"\blocal\s+parser\s*=\s*\{", src)
    if not m:
        raise RuntimeError(f"Could not find `local parser = {{` in {path}")
    lex = LuaLexer(src)
    lex.pos = m.end() - 1
    tbl = parse_lua_table(lex)
    if not isinstance(tbl, dict):
        raise RuntimeError(f"Parsed `parser` in {path} is not a dict")
    return tbl


# ---------------------------------------------------------------------------
# Lua pattern -> Python regex translator
# ---------------------------------------------------------------------------

LUA_CLASS_MAP = {
    "d": "0-9",
    "D": "^0-9",
    "s": r" \t\n\r\f\v",
    "S": r"^ \t\n\r\f\v",
    "a": "A-Za-z",
    "A": "^A-Za-z",
    "l": "a-z",
    "L": "^a-z",
    "u": "A-Z",
    "U": "^A-Z",
    "w": "A-Za-z0-9",
    "W": "^A-Za-z0-9",
    "p": LUA_PUNC,
}


def lua_escape_char(c: str) -> str:
    if c == "d":
        return "[0-9]"
    if c == "D":
        return "[^0-9]"
    if c == "s":
        return r"[ \t\n\r\f\v]"
    if c == "S":
        return r"[^ \t\n\r\f\v]"
    if c == "a":
        return "[A-Za-z]"
    if c == "A":
        return "[^A-Za-z]"
    if c == "l":
        return "[a-z]"
    if c == "L":
        return "[^a-z]"
    if c == "u":
        return "[A-Z]"
    if c == "U":
        return "[^A-Z]"
    if c == "w":
        return "[A-Za-z0-9]"
    if c == "W":
        return "[^A-Za-z0-9]"
    if c == "p":
        return f"[{LUA_PUNC}]"
    if c == "P":
        return f"[^{LUA_PUNC}]"
    return re.escape(c)


def convert_lua_char_class(pat: str, idx: int) -> tuple[str, int]:
    out = ["["]
    n = len(pat)
    if idx < n and pat[idx] == "^":
        out.append("^")
        idx += 1
    first = True
    while idx < n:
        ch = pat[idx]
        if ch == "]" and not first:
            out.append("]")
            return "".join(out), idx + 1
        first = False
        if ch == "%" and idx + 1 < n:
            nxt = pat[idx + 1]
            idx += 2
            if nxt in ("d", "s", "a", "l", "u", "w", "p"):
                out.append(LUA_CLASS_MAP[nxt])
            elif nxt == "n":
                out.append("\n")
            else:
                out.append(re.escape(nxt))
        elif ch in ("\\", "[", "]"):
            out.append("\\" + ch)
            idx += 1
        else:
            out.append(ch)
            idx += 1
    out.append("]")
    return "".join(out), idx


def lua_pattern_to_regex(pat: str) -> re.Pattern[str]:
    out: list[str] = []
    i = 0
    n = len(pat)
    can_quantify = False

    while i < n:
        ch = pat[i]
        if ch == "^" and i == 0:
            out.append("^")
            i += 1
            can_quantify = False
        elif ch == "$" and i == n - 1:
            out.append("$")
            i += 1
            can_quantify = False
        elif ch == "%":
            if i + 1 < n:
                out.append(lua_escape_char(pat[i + 1]))
                i += 2
                can_quantify = True
            else:
                out.append("%")
                i += 1
                can_quantify = True
        elif ch == "[":
            cls, i = convert_lua_char_class(pat, i + 1)
            out.append(cls)
            can_quantify = True
        elif ch == "(":
            if i + 1 < n and pat[i + 1] == ")":
                out.append("()")
                i += 2
                can_quantify = False
            else:
                out.append("(")
                i += 1
                can_quantify = False
        elif ch == ")":
            out.append(")")
            i += 1
            can_quantify = False
        elif ch in ("*", "+", "?") and can_quantify:
            out.append(ch)
            i += 1
            can_quantify = False
        elif ch == "-" and can_quantify:
            out.append("*?")
            i += 1
            can_quantify = False
        elif ch == ".":
            out.append(".")
            i += 1
            can_quantify = True
        else:
            out.append(re.escape(ch))
            i += 1
            can_quantify = True

    return re.compile("".join(out), re.ASCII | re.DOTALL)


def lua_lower(s: str) -> str:
    """Lua string.lower only lowercases ASCII A-Z."""
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def lua_gsub_repl(repl: str) -> str:
    return re.sub(r"%(\d)", r"\\\1", repl)


# ---------------------------------------------------------------------------
# Exact simulation of TooltipParser.lua
# ---------------------------------------------------------------------------

class LocaleParser:
    def __init__(self, loc_code: str, rules: dict[str, Any]) -> None:
        self.loc = loc_code
        self.rules = rules
        self.thousand_re = lua_pattern_to_regex(rules["thousandPattern"]) if rules.get("thousandPattern") else None
        self.ignore_words = rules.get("ignoreLineWords") or []
        self.heal_detect = [lua_pattern_to_regex(p) for p in (rules.get("healDetectPatterns") or [])]
        self.dmg_detect = [lua_pattern_to_regex(p) for p in (rules.get("damageDetectPatterns") or [])]
        self.heal_ctx = [lua_pattern_to_regex(p) for p in (rules.get("healContextWords") or [])]
        self.dmg_ctx = [lua_pattern_to_regex(p) for p in (rules.get("damageContextWords") or [])]
        self.school_patterns = rules.get("schoolPatterns") or []

        self.duration_unit_pats = [
            (lua_pattern_to_regex(e["pattern"]), lua_gsub_repl(e["replacement"]))
            for e in (rules.get("durationUnitPatterns") or [])
        ]
        self.interval_pats = [lua_pattern_to_regex(p) for p in (rules.get("intervalDurationPatterns") or [])]
        self.before_interval_pats = [lua_pattern_to_regex(p) for p in (rules.get("beforeIntervalDurationPatterns") or [])]
        self.per_sec_pats = [lua_pattern_to_regex(p) for p in (rules.get("perSecDurationPatterns") or [])]
        self.over_dur_pats = [lua_pattern_to_regex(p) for p in (rules.get("overDurationPatterns") or [])]
        self.for_dur_pats = [lua_pattern_to_regex(p) for p in (rules.get("forDurationPatterns") or [])]
        self.before_dur_pats = [lua_pattern_to_regex(p) for p in (rules.get("beforeDurationPatterns") or [])]
        self.conjunction_pats = [
            lua_pattern_to_regex(r"%s" + w + r"%s+") for w in (rules.get("conjunctionWords") or [])
        ]

        self.combo_hint_word = rules.get("comboHintWord")
        self.combo_line_pats = [lua_pattern_to_regex(p) for p in (rules.get("comboLinePatterns") or [])]
        self.combo_range_pats = [lua_pattern_to_regex(p) for p in (rules.get("comboRangePatterns") or [])]

        self.chunk_patterns: list[dict[str, Any]] = []
        for spec in rules.get("chunkPatterns") or []:
            compiled = dict(spec)
            compiled["_re"] = lua_pattern_to_regex(spec["pattern"])
            compiled["_avoid_re"] = [lua_pattern_to_regex(w) for w in (spec.get("avoidNextWords") or [])]
            self.chunk_patterns.append(compiled)

    def normalize_text(self, text: str) -> str:
        if not text:
            return ""
        s = re.sub(r"\|c[0-9a-fA-F]{8}", "", text)
        s = re.sub(r"\|cn[^:]+:", "", s)
        s = s.replace("|r", "")
        s = re.sub(r"\|T[^|]*\|t", "", s)
        s = re.sub(r"\|A[^|]*\|a", "", s)
        s = re.sub(r"\|4[^:;]+:([^;]+);", r"\1", s)
        s = s.replace("|n", "\n")
        s = s.replace("\u00a0", " ").replace("\u202f", " ")
        if self.thousand_re and any(c.isdigit() for c in s):
            while True:
                new_s, n_sub = self.thousand_re.subn(r"\1\2", s)
                s = new_s
                if n_sub == 0:
                    break
        return s

    def parse_decimal(self, s: str | None) -> float | None:
        if s is None:
            return None
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None

    def detect_line_kind(self, lower_text: str) -> str | None:
        for w in self.ignore_words:
            if w in lower_text:
                return None
        padded = lower_text + " "
        for rx in self.heal_detect:
            if rx.search(padded):
                return "heal"
        for rx in self.dmg_detect:
            if rx.search(padded):
                return "damage"
        return None

    def detect_context_kind(self, lower_text: str) -> str | None:
        for w in self.ignore_words:
            if w in lower_text:
                return None
        padded = lower_text + " "
        for rx in self.heal_ctx:
            if rx.search(padded):
                return "heal"
        for rx in self.dmg_ctx:
            if rx.search(padded):
                return "damage"
        return None

    def detect_school(self, lower_text: str) -> str | None:
        for entry in self.school_patterns:
            for w in entry.get("words") or []:
                if w in lower_text:
                    return entry.get("school")
        return None

    def normalize_duration_units(self, text: str) -> str:
        out = text + " "
        for rx, repl in self.duration_unit_pats:
            out = rx.sub(repl, out)
        return out

    def extract_sentence_after(self, lower: str, end_idx: int) -> str:
        raw = lower[end_idx : end_idx + 140]
        protected = re.sub(r"(\d),(\d)", r"\1.\2", raw)
        m = re.match(r"^(.*?)\.\s", protected, re.DOTALL)
        if m:
            return m.group(1)
        m = re.match(r"^(.*?)\.$", protected, re.DOTALL)
        if m:
            return m.group(1)
        return protected

    def get_tick_multiplier(self, lower: str, start_idx: int, end_idx: int) -> float:
        clause = self.normalize_duration_units(self.extract_sentence_after(lower, end_idx))

        for rx in self.interval_pats:
            m = rx.search(clause)
            if m and m.lastindex and m.lastindex >= 2:
                iv = self.parse_decimal(m.group(1))
                dur = self.parse_decimal(m.group(2))
                if iv and dur and iv > 0:
                    ticks = int((dur / iv) + 0.5)
                    if 1 <= ticks <= 60:
                        return float(ticks)

        if start_idx > 0:
            before_raw = re.sub(r"(\d),(\d)", r"\1.\2", lower[max(0, start_idx - 72) : start_idx])
            before = self.normalize_duration_units(before_raw)
            for rx in self.before_interval_pats:
                m = rx.search(before)
                if m and m.lastindex and m.lastindex >= 2:
                    dur = self.parse_decimal(m.group(1))
                    iv = self.parse_decimal(m.group(2))
                    if iv and dur and iv > 0:
                        ticks = int((dur / iv) + 0.5)
                        if 1 <= ticks <= 60:
                            return float(ticks)

        for rx in self.per_sec_pats:
            m = rx.search(clause)
            if m:
                dur = self.parse_decimal(m.group(1))
                if dur and 1 <= dur <= 60:
                    return dur

        return 1.0

    def get_segment_duration(self, lower: str, start_idx: int, end_idx: int) -> float | None:
        after = self.normalize_duration_units(self.extract_sentence_after(lower, end_idx))
        dur_str: str | None = None

        for rx in self.over_dur_pats:
            m = rx.search(after)
            if m:
                dur_str = m.group(1)
                break

        if not dur_str:
            for rx in self.for_dur_pats:
                m = rx.search(after)
                if m and m.lastindex and m.lastindex >= 2:
                    before_prefix, for_dur = m.group(1), m.group(2)
                    padded_prefix = f" {before_prefix} "
                    has_conj = any(crx.search(padded_prefix) for crx in self.conjunction_pats)
                    if not has_conj:
                        dur_str = for_dur
                        break

        if not dur_str and start_idx > 0:
            before_raw = re.sub(r"(\d),(\d)", r"\1.\2", lower[max(0, start_idx - 72) : start_idx])
            before = self.normalize_duration_units(before_raw)
            for rx in self.before_dur_pats:
                m = rx.search(before)
                if m:
                    dur_str = m.group(1)
                    break

        if not dur_str and start_idx > 0:
            before_raw = re.sub(r"(\d),(\d)", r"\1.\2", lower[max(0, start_idx - 72) : start_idx])
            before = self.normalize_duration_units(before_raw)
            for rx in self.before_interval_pats:
                m = rx.search(before)
                if m:
                    dur_str = m.group(1)
                    break

        if dur_str:
            num = self.parse_decimal(dur_str)
            if num and 0 < num <= 120:
                return num

        for rx in self.interval_pats:
            m = rx.search(after)
            if m and m.lastindex and m.lastindex >= 2:
                num = self.parse_decimal(m.group(2))
                if num and 0 < num <= 120:
                    return num

        return None

    def make_result(self, min_v: float, max_v: float, kind: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        if max_v < min_v:
            min_v, max_v = max_v, min_v
        if max_v <= 0:
            return None
        d = details or {}
        return {
            "min": min_v,
            "max": max_v,
            "avg": (min_v + max_v) / 2.0,
            "kind": kind,
            "school": d.get("school"),
            "directMin": d.get("directMin", min_v),
            "directMax": d.get("directMax", max_v),
            "dotMin": d.get("dotMin", 0.0),
            "dotMax": d.get("dotMax", 0.0),
            "duration": d.get("duration"),
            "ticks": d.get("ticks"),
        }

    def parse_line(self, raw_text: str, fallback_kind: str | None = None) -> dict[str, Any] | None:
        if not raw_text:
            return None
        text = self.normalize_text(raw_text)
        lower = lua_lower(text)
        line_kind = self.detect_line_kind(lower) or fallback_kind
        if not line_kind:
            return None
        line_school = self.detect_school(lower)

        totals: dict[str, dict[str, Any]] = {}
        primary_kind: str | None = None
        pos = 0
        n = len(lower)

        while pos < n:
            best_start: int | None = None
            best_end = 0
            best_min: float | None = None
            best_max: float | None = None
            best_kind: str | None = None
            best_is_health_pct = False

            for spec in self.chunk_patterns:
                req = spec.get("requiresLineKind")
                if not req or req == line_kind:
                    m = spec["_re"].search(lower, pos)
                    c1 = m.group(1) if (m and m.lastindex and m.lastindex >= 1) else None
                    c2 = m.group(2) if (m and m.lastindex and m.lastindex >= 2) else None
                    match_end = m.end() if m else 0
                    if m:
                        if spec.get("range"):
                            if c1 and c1[-1] in ".,":
                                m = None
                            elif c2 and c2[-1] in ".,":
                                if lower[match_end - len(c2) : match_end] == c2:
                                    c2 = c2[:-1]
                                    match_end -= 1
                                else:
                                    m = None
                        elif c1 and c1[-1] in ".,":
                            if lower[match_end - len(c1) : match_end] == c1:
                                c1 = c1[:-1]
                                match_end -= 1
                            else:
                                m = None
                    if m and spec["_avoid_re"]:
                        tail = lower[match_end : match_end + 16]
                        if any(arx.search(tail) for arx in spec["_avoid_re"]):
                            m = None
                    if m and (best_start is None or m.start() < best_start):
                        best_start = m.start()
                        best_end = match_end
                        best_kind = line_kind if spec.get("useLineKind") else spec.get("kind")
                        best_is_health_pct = bool(spec.get("isHealthPct"))
                        best_min = self.parse_decimal(c1)
                        best_max = self.parse_decimal(c2 if spec.get("range") else c1)

                        if spec.get("isWeaponPct"):
                            pct = self.parse_decimal(c1)
                            bonus = self.parse_decimal(c2) or 0.0
                            if pct is not None:
                                best_min = UNIT_DAMAGE_MIN * (pct / 100.0) + bonus
                                best_max = UNIT_DAMAGE_MAX * (pct / 100.0) + bonus
                            else:
                                best_min = best_max = None
                        elif spec.get("isWeaponBonus"):
                            bonus = self.parse_decimal(c1) or 0.0
                            best_min = UNIT_DAMAGE_MIN + bonus
                            best_max = UNIT_DAMAGE_MAX + bonus
                        elif spec.get("isHealthPct") and best_min is not None and best_max is not None:
                            best_min = best_min * (UNIT_HEALTH_MAX / 100.0)
                            best_max = best_max * (UNIT_HEALTH_MAX / 100.0)

            if best_start is None:
                break

            if best_min is not None and best_max is not None and best_kind:
                if best_max < best_min:
                    best_min, best_max = best_max, best_min
            if best_min is not None and best_max is not None and best_kind and best_max > 0:
                mult = self.get_tick_multiplier(lower, best_start, best_end)
                seg_min = best_min * mult
                seg_max = best_max * mult
                seg_dur = self.get_segment_duration(lower, best_start, best_end)

                bucket = totals.get(best_kind)
                if not bucket:
                    bucket = {
                        "min": 0.0,
                        "max": 0.0,
                        "directMin": 0.0,
                        "directMax": 0.0,
                        "dotMin": 0.0,
                        "dotMax": 0.0,
                        "duration": None,
                    }
                    totals[best_kind] = bucket

                bucket["min"] += seg_min
                bucket["max"] += seg_max
                if seg_dur or mult > 1:
                    bucket["dotMin"] += seg_min
                    bucket["dotMax"] += seg_max
                    if bucket["duration"] is None:
                        bucket["duration"] = seg_dur
                    if mult > 1:
                        bucket["ticks"] = mult
                else:
                    bucket["directMin"] += seg_min
                    bucket["directMax"] += seg_max

                if not primary_kind:
                    primary_kind = best_kind

            pos = best_end

        if primary_kind and primary_kind in totals:
            t = totals[primary_kind]
            t["school"] = line_school
            return self.make_result(t["min"], t["max"], primary_kind, t)

        return None

    def parse_combo_tier_line(self, raw_sub_line: str, context_kind: str | None, context_school: str | None) -> tuple[int, dict[str, Any]] | None:
        text = self.normalize_text(raw_sub_line)
        lower = lua_lower(text)
        cp_str: str | None = None
        rest: str | None = None
        for rx in self.combo_line_pats:
            m = rx.search(lower)
            if m and m.lastindex and m.lastindex >= 2:
                cp_str, rest = m.group(1), m.group(2)
                break
        if not cp_str or not rest:
            return None
        cp = int(cp_str)
        if cp < 1 or cp > 10:
            return None

        parsed = self.parse_line(rest, context_kind)
        if parsed:
            if not parsed.get("school") and context_school:
                parsed["school"] = context_school
            return cp, parsed

        if not context_kind:
            return None

        min_val = max_val = None
        end_idx = 0
        for rx in self.combo_range_pats:
            m = rx.search(rest)
            if m and m.lastindex and m.lastindex >= 2:
                min_val = self.parse_decimal(m.group(1))
                max_val = self.parse_decimal(m.group(2))
                end_idx = m.end()
                break

        if min_val is None:
            m = re.match(r"^(\d+[.,]?\d*)", rest)
            if m:
                min_val = max_val = self.parse_decimal(m.group(1))
                end_idx = m.end()

        if min_val is None or max_val is None:
            return None

        mult = self.get_tick_multiplier(rest, 0, end_idx)
        seg_dur = self.get_segment_duration(rest, 0, end_idx)
        tot_min = min_val * mult
        tot_max = max_val * mult
        is_dot = bool(seg_dur or mult > 1)
        res = self.make_result(
            tot_min,
            tot_max,
            context_kind,
            {
                "school": context_school,
                "directMin": 0.0 if is_dot else tot_min,
                "directMax": 0.0 if is_dot else tot_max,
                "dotMin": tot_min if is_dot else 0.0,
                "dotMax": tot_max if is_dot else 0.0,
                "duration": seg_dur,
                "ticks": mult if mult > 1 else None,
            },
        )
        return cp, res

    def merge_results(self, base: dict[str, Any] | None, extra: dict[str, Any] | None) -> dict[str, Any] | None:
        if not base:
            return extra
        if not extra or extra["kind"] != base["kind"]:
            return base
        return self.make_result(
            base["min"] + extra["min"],
            base["max"] + extra["max"],
            base["kind"],
            {
                "school": base.get("school") or extra.get("school"),
                "directMin": base["directMin"] + extra["directMin"],
                "directMax": base["directMax"] + extra["directMax"],
                "dotMin": base["dotMin"] + extra["dotMin"],
                "dotMax": base["dotMax"] + extra["dotMax"],
                "duration": base.get("duration") or extra.get("duration"),
                "ticks": base.get("ticks") or extra.get("ticks"),
            },
        )

    def parse_lines(self, lines: list[str]) -> dict[str, Any] | None:
        if len(lines) < 2:
            return None

        best_result = None
        combo_tiers: dict[int, dict[str, Any]] = {}
        combo_kind = None
        combo_school = None

        for idx in range(1, len(lines)):
            raw_text = lines[idx]
            norm_line = self.normalize_text(raw_text)
            if not norm_line:
                continue

            norm_clean = norm_line.replace("\r\n", "\n").replace("\r", "\n")
            paragraphs = [p for p in re.split(r"\n[ \t]*\n+", norm_clean) if p]
            for paragraph in paragraphs:
                sub_lines = [s for s in paragraph.split("\n") if s]
                para_had_combo = False
                para_result = None
                for sub in sub_lines:
                    lower = lua_lower(sub)
                    if (self.combo_hint_word and self.combo_hint_word in lower) or self.detect_context_kind(lower):
                        ctx_kind = self.detect_context_kind(lower) or self.detect_line_kind(lower)
                        if ctx_kind:
                            combo_kind = ctx_kind
                        ctx_school = self.detect_school(lower)
                        if ctx_school:
                            combo_school = ctx_school

                    cp_res = self.parse_combo_tier_line(sub, combo_kind, combo_school)
                    if cp_res:
                        para_had_combo = True
                        cp, tier_res = cp_res
                        combo_tiers[cp] = tier_res
                    elif best_result is None:
                        parsed = self.parse_line(sub)
                        if parsed:
                            para_result = self.merge_results(para_result, parsed)

                if best_result is None:
                    if not para_result and not para_had_combo and "\n" in paragraph:
                        joined = re.sub(r"\n+", " ", paragraph)
                        para_result = self.parse_line(joined)
                    if para_result:
                        best_result = para_result

        if combo_tiers:
            max_cp = max(combo_tiers.keys())
            best_result = combo_tiers[max_cp]

        return best_result


# ---------------------------------------------------------------------------
# Regression & corpus runner
# ---------------------------------------------------------------------------

REGRESSION_CASES = [
    {
        "name": "Attaque sournoise (weapon % + flat bonus, frFR)",
        "locale": "frFR",
        "expectNone": False,
        "lines": [
            "Attaque sournoise",
            "Corps à corps",
            "Instantané",
            "Vous poignardez sournoisement l'ennemi, ce qui lui inflige 150% des dégâts de l'arme plus 420 points de dégâts physiques.",
        ],
    },
    {
        "name": "Plaie-du-Fléau (weapon % + flat bonus variant, frFR)",
        "locale": "frFR",
        "expectNone": False,
        "lines": [
            "Plaie-du-Fléau",
            "Corps à corps",
            "Instantané",
            "Inflige 220 % des dégâts de l'arme plus 1500 points de dégâts d'Ombre.",
        ],
    },
    {
        "name": "Masse d'infusion cosmique (channel ticks, frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 65850.0,
        "lines": [
            "Masse d'infusion cosmique",
            "20 m de portée",
            "Canalisé",
            "Étourdit un ennemi. Il est incapable de se déplacer et d'attaquer pendant 5 s.\nInflige 6585 points de dégâts physiques à un ennemi toutes les 0,5 s pendant 5 s.",
        ],
    },
    {
        "name": "Efflorescence (periodic heal, frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 67500.0,
        "lines": [
            "Efflorescence",
            "40 m de portée",
            "Instantané",
            "Fait pousser une fleur de soins à l'endroit ciblé, rendant 4500 points de vie à un maximum de 3 alliés blessés à moins de 10 mètres toutes les 2 s pendant 30 s.",
        ],
    },
    {
        "name": "Innervation (mana restore must NOT parse as heal, frFR)",
        "locale": "frFR",
        "expectNone": True,
        "lines": [
            "Innervation",
            "40 m de portée",
            "Instantané",
            "Imprègne d'énergie une soigneuse ou un soigneur allié, ce qui lui permet de régénérer 25 % de son maximum de mana en 8 s.",
        ],
    },
    {
        "name": "Estimular (mana restore must NOT parse as heal, esES)",
        "locale": "esES",
        "expectNone": True,
        "lines": [
            "Estimular",
            "40 m de alcance",
            "Instantanéo",
            "Infunde energía a un sanador aliado, lo que le permite regenerar un 25% de su maná máximo durante 8 s.",
        ],
    },
    {
        "name": "Cobra Shot decimal (enUS)",
        "locale": "enUS",
        "expectNone": False,
        "expectedAvg": 2020.9,
        "lines": [
            "Cobra Shot",
            "35 Focus 40 yd range",
            "Instant",
            "A quick shot causing 2020.9 Physical damage.",
        ],
    },
    {
        "name": "Tir du cobra decimal with comma (frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 2020.9,
        "lines": [
            "Tir du cobra",
            "Focalisation : 35 40 m de portée",
            "Instantanée",
            "Un tir réflexe qui inflige 2020,9 points de dégâts physiques.",
        ],
    },
    {
        "name": "Sentence boundary guard (enUS)",
        "locale": "enUS",
        "expectNone": True,
        "lines": [
            "Boundary Test",
            "Instant",
            "Maximum of 5. Damage is reduced beyond 5 targets.",
        ],
    },
    {
        "name": "AoE target cap guard (deDE)",
        "locale": "deDE",
        "expectNone": False,
        "expectedAvg": 550.0,
        "lines": [
            "Prankenhieb",
            "Nahkampfreichweite",
            "Sofort",
            "Fügt allen Gegnern 550 körperlichen Schaden zu. Fügt Zielen über 5 Ziele hinaus verringerten Schaden zu.",
        ],
    },
    {
        "name": "Flor esmeralda (esES)",
        "locale": "esES",
        "expectNone": False,
        "expectedAvg": 1615.0,
        "lines": [
            "Flor esmeralda",
            "Alcance de 25 m",
            "Instante",
            "Haces brotar un bulbo del Sueño Esmeralda en la ubicación de un aliado. Tras 1.5 s, sana a un máximo de 3 aliados heridos en un radio de 10 m durante 1615.",
        ],
    },
    {
        "name": "Eye Beam additional % Haste guard (enUS)",
        "locale": "enUS",
        "expectNone": False,
        "expectedAvg": 4020.0,
        "lines": [
            "Eye Beam",
            "30 Fury 20 yd range",
            "Channeled (2 sec cast)",
            "Blasts all enemies in front of you for up to 4020 Chaos damage over 2 sec. When Eye Beam finishes fully channeling, your Haste is increased by an additional 8% for 8 sec.",
        ],
    },
    {
        "name": "Horion de flamme dispel backlash ignored (frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 45.0,
        "lines": [
            "Horion de flamme",
            "40 m de portée",
            "Instantané",
            "Enflamme la cible et lui inflige 7 points de dégâts volcaniques, puis 38 supplémentaires en 18 s.\n\nHorion de flamme peut être appliqué à un maximum de 6 cibles.\n\nLa dissipation de Horion de flamme provoque une éruption volcanique explosive sous le personnage adverse qui le dissipe, ce qui lui inflige 1016 points de dégâts volcaniques et le projette dans les airs.",
        ],
    },
    {
        "name": "Flame Shock dispel backlash ignored (enUS)",
        "locale": "enUS",
        "expectNone": False,
        "expectedAvg": 712.0,
        "lines": [
            "Flame Shock",
            "40 yd range",
            "Instant",
            "Sears the target with fire, causing 112 Volcanic damage and then an additional 600 Volcanic damage over 18 sec.\n\nFlame Shock can be applied to a maximum of 6 targets.\n\nIf Flame Shock is dispelled, a volcanic eruption wells up beneath the dispeller, exploding for 15876 Volcanic damage and knocking them into the air",
        ],
    },
    {
        "name": "Flammenschock dispel backlash ignored (deDE)",
        "locale": "deDE",
        "expectNone": False,
        "expectedAvg": 712.0,
        "lines": [
            "Flammenschock",
            "40 Meter Reichweite",
            "Sofort",
            "Versengt das Ziel mit Feuer und verursacht 112 Vulkanschaden sowie anschließend im Verlauf von 18 Sek. 600 zusätzlichen Vulkanschaden.\n\nEs können maximal 6 Ziele mit 'Flammenschock' belegt werden.\n\nWenn 'Flammenschock' gebannt wird, bricht unter dem Bannenden ein Vulkan aus, der 15876 Vulkanschaden verursacht und ihn in die Luft schleudert",
        ],
    },
    {
        "name": "Choque de llamas dispel backlash ignored (esES)",
        "locale": "esES",
        "expectNone": False,
        "expectedAvg": 712.0,
        "lines": [
            "Choque de llamas",
            "Alcance de 40 m",
            "Instante",
            "Abrasa al objetivo y le inflige 112 p. de daño Volcánico y 600 p. de daño Volcánico más a lo largo de 18 s.\n\nChoque de llamas se puede aplicar a un máximo de 6 objetivos.\n\nSi Choque de llamas se disipa, surge bajo quien lo haya disipado una erupción volcánica que explota y le inflige 15876 p. de daño Volcánico, además de lanzarlo por los aires",
        ],
    },
    {
        "name": "Regain active heal + dispel kept (frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 4500.0,
        "lines": [
            "Regain",
            "40 m de portée",
            "Instantané",
            "Rend 4500 points de vie à tous les membres du groupe ou du raid à moins de 40 m et dissipe tous les effets néfastes de magie, de poison et de maladie.",
        ],
    },
    {
        "name": "Zero damage guard (frFR)",
        "locale": "frFR",
        "expectNone": True,
        "lines": [
            "Frappe transitoire",
            "Instantané",
            "Inflige 0 points de dégâts physiques.",
        ],
    },
    {
        "name": "Impact foudroyant paragraph boundary (frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 397.0,
        "lines": [
            "Impact foudroyant",
            "Mana : 4 | Allonge",
            "Instantané | 14 s de recharge",
            "Vous électrocutez les adversaires devant vous et leur infligez 397 points de dégâts de nature.\n\nVos armes sont améliorées pendant 12 s, ce qui permet à vos techniques Frappe-tempête et Fouet de lave de décharger 211 points de dégâts de nature répartis entre un maximum de 5 cibles devant vous.",
        ],
    },
    {
        "name": "Crash Lightning paragraph boundary (enUS)",
        "locale": "enUS",
        "expectNone": False,
        "expectedAvg": 397.0,
        "lines": [
            "Crash Lightning",
            "4 Mana | Melee Range",
            "Instant | 14 sec cooldown",
            "Electrocutes all enemies in front of you, dealing 397 Nature damage.\n\nHitting 2 or more targets enhances your weapons for 12 sec, causing Stormstrike and Lava Lash to also deal 211 Nature damage to up to 5 targets in front of you.",
        ],
    },
    {
        "name": "Single-newline direct + DoT merge preserved (frFR)",
        "locale": "frFR",
        "expectNone": False,
        "expectedAvg": 800.0,
        "lines": [
            "Plaie test",
            "Allonge",
            "Instantané",
            "Inflige 500 points de dégâts physiques.\nInflige 300 points de dégâts physiques en 6 s.",
        ],
    },
]


def has_wowhead_formula(lines: list[str]) -> bool:
    joined = "\n".join(lines)
    return bool(re.search(r"[\[{][^\]\}]*(?:Power|AP|SP|Weapon|Health|Attack|Spell|min|max|\*|\$|/|@|\?a)", joined))


def main() -> int:
    parsers = {loc: LocaleParser(loc, load_locale_parser(loc)) for loc in LOCALE_CODES}

    if not CORPUS_PATH.exists():
        print(f"ERROR: {CORPUS_PATH} not found.", file=sys.stderr)
        return 1

    corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    by_locale: dict[str, list[dict[str, Any]]] = {loc: [] for loc in LOCALE_CODES}
    for entry in corpus:
        if entry.get("ok") and entry.get("locale") in by_locale:
            by_locale[entry["locale"]].append(entry)

    total_pos_pass = 0
    total_pos_fail = 0
    total_neg_pass = 0
    total_neg_fail = 0
    unexpected_low: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    for loc in LOCALE_CODES:
        parser = parsers[loc]
        pos_pass = pos_fail = neg_pass = neg_fail = 0
        misses: list[dict[str, Any]] = []
        false_pos: list[tuple[dict[str, Any], dict[str, Any]]] = []

        for entry in by_locale[loc]:
            parsed = parser.parse_lines(entry["lines"])
            if entry.get("expectNone"):
                if parsed is None:
                    neg_pass += 1
                else:
                    neg_fail += 1
                    false_pos.append((entry, parsed))
            else:
                if parsed and parsed["avg"] > 0:
                    pos_pass += 1
                    if parsed["avg"] < 50 and entry["spellID"] != 234153:
                        unexpected_low.append((loc, entry, parsed))
                else:
                    pos_fail += 1
                    misses.append(entry)

        total_pos_pass += pos_pass
        total_pos_fail += pos_fail
        total_neg_pass += neg_pass
        total_neg_fail += neg_fail

        pos_total = pos_pass + pos_fail
        neg_total = neg_pass + neg_fail
        print(f"[{loc}] Positive: {pos_pass}/{pos_total} ({pos_fail} missed) | Negative: {neg_pass}/{neg_total} ({neg_fail} false positives)")

        for entry in misses:
            wh_tag = " [WOWHEAD_FORMULA]" if has_wowhead_formula(entry["lines"]) else " [REAL_GAP]"
            print(f"  MISS{wh_tag} {entry['spellID']} ({entry['class']} / {entry['name']}):")
            for idx, txt in enumerate(entry["lines"], 1):
                print(f"    [{idx}] {txt}")

        for entry, parsed in false_pos:
            print(f"  FALSE_POSITIVE {entry['spellID']} ({entry['class']} / {entry['name']}) -> kind={parsed['kind']}, avg={parsed['avg']:.1f}:")
            for idx, txt in enumerate(entry["lines"], 1):
                print(f"    [{idx}] {txt}")

    print("-" * 72)
    print(
        f"CORPUS TOTAL: Positive {total_pos_pass}/{total_pos_pass + total_pos_fail} "
        f"| Negative {total_neg_pass}/{total_neg_pass + total_neg_fail}"
    )

    print("\n--- Synthetic In-Game Regression Cases ---")
    reg_pass = 0
    reg_fail = 0
    for case in REGRESSION_CASES:
        parser = parsers[case["locale"]]
        parsed = parser.parse_lines(case["lines"])
        if case["expectNone"]:
            ok = parsed is None
            detail = "None" if parsed is None else f"kind={parsed['kind']}, avg={parsed['avg']:.1f}"
        else:
            ok = parsed is not None and parsed["avg"] > 0
            if ok and "expectedAvg" in case:
                ok = abs(parsed["avg"] - case["expectedAvg"]) < 1e-3
            detail = "None" if parsed is None else f"kind={parsed['kind']}, avg={parsed['avg']:.1f}"
        status = "PASS" if ok else "FAIL"
        if ok:
            reg_pass += 1
        else:
            reg_fail += 1
        print(f"  [{status}] {case['name']} -> {detail}")

    print(f"REGRESSION TOTAL: {reg_pass}/{reg_pass + reg_fail} passed")
    if unexpected_low:
        print("\n--- Unexpected Low-Value (< 50) Positive Parses ---")
        for loc, entry, parsed in unexpected_low:
            print(f"  [{loc}] {entry['spellID']} ({entry['name']}) -> avg={parsed['avg']:.1f}, kind={parsed['kind']}")
    else:
        print("LOW-VALUE CHECK: 0 unexpected < 50 parses")
    return 0 if (total_pos_fail == 0 and total_neg_fail == 0 and reg_fail == 0 and not unexpected_low) else 2


if __name__ == "__main__":
    raise SystemExit(main())
