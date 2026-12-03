"""Construct-validity primitives for Reddit comment sentiment.

These utilities are deliberately conservative and offline.  They do not repair
comment text, infer authorship, or treat cricket terminology as inherently
team-specific sentiment.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Literal

from ipl_sentiment_trading.corpus.teams import (
    _CANONICAL,
    abbreviation,
    canonicalize_team,
)
from ipl_sentiment_trading.sentiment.lexicon import (
    CRICKET_LEXICON,
    normalize_cricket_text,
)

TOKEN_RE = re.compile(r"[a-z0-9']+")
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
REDDIT_EMOTE_RE = re.compile(r"!\[img\]\(emote\|[^)]+\)", re.IGNORECASE)
EMOTICON_RE = re.compile(r"(?<!\w)(?::-?\)|;-?\)|:-?\(|:-?D|:-?P|xD+)(?!\w)", re.IGNORECASE)
STREAM_SPAM_RE = re.compile(
    r"\b(?:free|live|hd|full)?\s*stream(?:ing|s)?\b|\bwatch\s+(?:it\s+)?live\b|\bfirstrowsports\b",
    re.IGNORECASE,
)
BOT_TEXT_RE = re.compile(
    r"\bi am a bot\b|\bthis action was performed automatically\b|\bautomoderator\b|"
    r"\bcontact the moderators\b|\bmoderators of this subreddit\b",
    re.IGNORECASE,
)
DELETION_MARKERS = {"", "[deleted]", "[removed]"}
DirectionCategory = Literal["team_a_only", "team_b_only", "both", "neither"]

QUALITY_RULES: dict[str, str] = {
    "deletion_marker": "normalized text is empty, [deleted], or [removed]",
    "very_short": "fewer than 15 non-space characters or no more than two alphanumeric tokens",
    "non_informative": "fewer than three alphanumeric characters after removing URLs and Reddit emote markup",
    "contains_url": "contains an http(s) or www link",
    "stream_spam": "matches a transparent live/free/HD stream or watch-live spam pattern",
    "bot_text_artifact": "contains explicit bot/moderator boilerplate identifiable without author metadata",
    "emoji_or_emoticon": "contains Unicode emoji, ASCII emoticons, or Reddit emote markup",
    "all_caps": "at least eight alphabetic characters with at least 85% uppercase",
    "non_latin_script": (
        "at least eight alphabetic characters with fewer than 70% ASCII letters; "
        "a script proxy only, not language identification"
    ),
    "exact_duplicate_member": "normalized text belongs to a repeated exact-text group",
    "exact_duplicate_extra": "normalized text is a repeat after the first occurrence within the match",
    "near_duplicate_cluster_member": (
        "substantive normalized variant is in a conservative same-MinHash-signature "
        "near-duplicate cluster"
    ),
}
QUALITY_FLAG_NAMES = tuple(QUALITY_RULES)


def normalize_text(text: str) -> str:
    return " ".join((text or "").lower().split())


def tokenize(text: str) -> tuple[str, ...]:
    return tuple(TOKEN_RE.findall((text or "").lower()))


def _contains_unicode_emoji(text: str) -> bool:
    return any(
        ord(char) >= 0x1F000 or 0x2600 <= ord(char) <= 0x27BF
        for char in text
    )


def classify_text(text: str) -> dict[str, object]:
    """Return deterministic, overlapping text-quality flags for one comment."""

    raw = text or ""
    compact = " ".join(raw.split())
    normalized = normalize_text(raw)
    tokens = tokenize(raw)
    without_markup = URL_RE.sub(" ", REDDIT_EMOTE_RE.sub(" ", raw))
    informative_alnum = sum(char.isalnum() for char in without_markup)
    letters = [char for char in raw if char.isalpha()]
    uppercase = sum(char.isupper() for char in letters)
    ascii_letters = sum(char.isascii() for char in letters)
    flags = {
        "deletion_marker": normalized in DELETION_MARKERS,
        "very_short": len(compact) < 15 or len(tokens) <= 2,
        "non_informative": informative_alnum < 3,
        "contains_url": bool(URL_RE.search(raw)),
        "stream_spam": bool(STREAM_SPAM_RE.search(raw)),
        "bot_text_artifact": bool(BOT_TEXT_RE.search(raw)),
        "emoji_or_emoticon": bool(
            _contains_unicode_emoji(raw)
            or REDDIT_EMOTE_RE.search(raw)
            or EMOTICON_RE.search(raw)
        ),
        "all_caps": len(letters) >= 8 and uppercase / len(letters) >= 0.85,
        "non_latin_script": len(letters) >= 8 and ascii_letters / len(letters) < 0.70,
    }
    return {
        "normalized": normalized,
        "tokens": tokens,
        "compact": compact,
        "scorable": normalized not in DELETION_MARKERS and informative_alnum >= 3,
        "flags": flags,
    }


def _alias_pattern(alias: str) -> str:
    return rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"


def conservative_team_patterns(team_a: str, team_b: str) -> dict[str, re.Pattern[str]]:
    """Compile exact official-name/canonical-abbreviation matchers.

    Player names, fan nicknames, slogans, and substrings are intentionally not
    attribution evidence here.  The only aliases are canonical team names,
    official abbreviations, and canonical variants already present in the
    corpus team-normalization table.
    """

    compiled: dict[str, re.Pattern[str]] = {}
    for label, team in (("team_a", team_a), ("team_b", team_b)):
        canon = canonicalize_team(team) or team
        aliases = {canon.lower(), abbreviation(canon).lower()}
        aliases.update(alias for alias, mapped in _CANONICAL.items() if mapped == canon)
        ordered = sorted(aliases, key=len, reverse=True)
        compiled[label] = re.compile("|".join(_alias_pattern(alias) for alias in ordered), re.IGNORECASE)
    return compiled


def direction_category(text: str, patterns: dict[str, re.Pattern[str]]) -> DirectionCategory:
    has_a = bool(patterns["team_a"].search(text or ""))
    has_b = bool(patterns["team_b"].search(text or ""))
    if has_a and has_b:
        return "both"
    if has_a:
        return "team_a_only"
    if has_b:
        return "team_b_only"
    return "neither"


class OfflineVaderScorer:
    """Raw and repository-customized VADER scoring with no download fallback."""

    def __init__(self) -> None:
        import nltk
        from nltk.sentiment.vader import SentimentIntensityAnalyzer

        try:
            nltk.data.find("sentiment/vader_lexicon.zip")
        except LookupError as exc:
            raise RuntimeError(
                "offline construct-validity audit requires a preloaded NLTK vader_lexicon"
            ) from exc
        self.raw_analyzer = SentimentIntensityAnalyzer()
        self.cricket_analyzer = SentimentIntensityAnalyzer()
        self.cricket_analyzer.lexicon.update(CRICKET_LEXICON)
        self.lexicon = dict(self.raw_analyzer.lexicon)

    def raw_score(self, text: str) -> float:
        return float(self.raw_analyzer.polarity_scores(text or "")["compound"])

    def cricket_score(self, text: str) -> float:
        normalized = normalize_cricket_text(text or "")
        return float(self.cricket_analyzer.polarity_scores(normalized)["compound"])

    def word_balance(self, text: str) -> float:
        """Trivial positive-minus-negative lexicon-token balance in [-1, 1]."""

        tokens = tokenize(text)
        if not tokens:
            return 0.0
        positive = sum(1 for token in tokens if self.lexicon.get(token, 0.0) > 0.0)
        negative = sum(1 for token in tokens if self.lexicon.get(token, 0.0) < 0.0)
        return (positive - negative) / len(tokens)


_MASK64 = (1 << 64) - 1
_MINHASH_ROWS = 16


def _stable_hash(value: str) -> int:
    return int.from_bytes(hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest(), "little")


def _token_shingles(tokens: tuple[str, ...], width: int = 3) -> set[str]:
    if len(tokens) < width:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[index : index + width]) for index in range(len(tokens) - width + 1)}


def _minhash_signature(tokens: tuple[str, ...]) -> tuple[int, ...] | None:
    shingles = _token_shingles(tokens)
    if not shingles:
        return None
    base_hashes = [_stable_hash(shingle) for shingle in shingles]
    signature: list[int] = []
    for row in range(_MINHASH_ROWS):
        multiplier = (0x9E3779B97F4A7C15 + row * 0xBF58476D1CE4E5B9) | 1
        offset = (0x94D049BB133111EB * (row + 1)) & _MASK64
        signature.append(min(((multiplier * value + offset) & _MASK64) for value in base_hashes))
    return tuple(signature)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 1.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


@dataclass(frozen=True)
class DuplicateProfile:
    exact_group_sizes: dict[str, int]
    near_duplicate_norms: frozenset[str]
    summary: dict[str, int | bool | str]


def duplicate_profile(items: list[tuple[str, tuple[str, ...]]]) -> DuplicateProfile:
    """Conservative exact and near-duplicate profile within one match.

    Near duplication is a lower bound: only substantive variants (at least five
    tokens and 30 normalized characters) are considered.  A 16-row MinHash is
    split into four four-row bands; band-sharing candidates are verified by
    token-shingle Jaccard >= 0.8.  Large bands are anchored to their first
    representative rather than compared as a quadratic clique, so clustered
    copypasta is detected without a worst-case blowup while remaining a lower
    bound.
    """

    counts = Counter(normalized for normalized, _tokens in items)
    exact_groups = sum(1 for count in counts.values() if count > 1)
    exact_member_comments = sum(count for count in counts.values() if count > 1)
    exact_extra_comments = sum(count - 1 for count in counts.values() if count > 1)

    tokens_by_norm: dict[str, tuple[str, ...]] = {}
    for normalized, tokens in items:
        tokens_by_norm.setdefault(normalized, tokens)
    signatures: dict[str, tuple[int, ...]] = {}
    substantive_variants = 0
    for normalized in sorted(tokens_by_norm):
        tokens = tokens_by_norm[normalized]
        if len(tokens) < 5 or len(normalized) < 30:
            continue
        substantive_variants += 1
        signature = _minhash_signature(tokens)
        if signature is not None:
            signatures[normalized] = signature

    band_buckets: dict[tuple[int, tuple[int, ...]], list[str]] = defaultdict(list)
    for normalized, signature in signatures.items():
        for band in range(4):
            key = (band, signature[band * 4 : (band + 1) * 4])
            band_buckets[key].append(normalized)

    candidate_pairs: set[tuple[str, str]] = set()
    signature_candidate_groups = 0
    anchored_large_groups = 0
    for bucket in band_buckets.values():
        if len(bucket) < 2:
            continue
        signature_candidate_groups += 1
        ordered = sorted(bucket)
        if len(ordered) <= 80:
            for left_index, left in enumerate(ordered):
                for right in ordered[left_index + 1 :]:
                    candidate_pairs.add((left, right))
        else:
            anchored_large_groups += 1
            representative = ordered[0]
            for right in ordered[1:]:
                candidate_pairs.add((representative, right))

    parent = {normalized: normalized for normalized in signatures}

    def find(value: str) -> str:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    def union(left: str, right: str) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    verified_pairs = 0
    for left, right in sorted(candidate_pairs):
        if _jaccard(_token_shingles(tokens_by_norm[left]), _token_shingles(tokens_by_norm[right])) >= 0.8:
            verified_pairs += 1
            union(left, right)

    clusters: dict[str, list[str]] = defaultdict(list)
    for normalized in signatures:
        clusters[find(normalized)].append(normalized)
    duplicate_clusters = [sorted(members) for members in clusters.values() if len(members) > 1]
    confirmed_clusters = len(duplicate_clusters)
    near_norms = {normalized for members in duplicate_clusters for normalized in members}

    near_comments = sum(counts[norm] for norm in near_norms)
    summary: dict[str, int | bool | str] = {
        "exact_duplicate_groups": exact_groups,
        "exact_duplicate_member_comments": exact_member_comments,
        "exact_duplicate_extra_comments": exact_extra_comments,
        "substantive_normalized_variants": substantive_variants,
        "near_duplicate_signature_candidate_groups": signature_candidate_groups,
        "near_duplicate_anchored_large_groups": anchored_large_groups,
        "near_duplicate_verified_pairs": verified_pairs,
        "near_duplicate_confirmed_clusters": confirmed_clusters,
        "near_duplicate_variant_members": len(near_norms),
        "near_duplicate_comments_in_clusters": near_comments,
        "near_duplicate_is_conservative_lower_bound": True,
        "near_duplicate_method": (
            "token-3-shingle 16-row/4-band MinHash candidates; verified Jaccard>=0.8"
        ),
    }
    return DuplicateProfile(
        exact_group_sizes={norm: count for norm, count in counts.items() if count > 1},
        near_duplicate_norms=frozenset(near_norms),
        summary=summary,
    )


@dataclass(frozen=True)
class CricketProbeSpec:
    probe_id: str
    family: str
    pattern: str
    construct_note: str
    synthetic_examples: tuple[str, ...]
    is_negation: bool = False

    def compiled(self) -> re.Pattern[str]:
        return re.compile(self.pattern, re.IGNORECASE)


# The probe suite is intentionally explicit and complete rather than a set of
# examples selected after inspecting results.  Real-comment distributions are
# reported for every row, including rows with tiny or zero support.
CRICKET_PROBE_SPECS: tuple[CricketProbeSpec, ...] = (
    CricketProbeSpec(
        "wicket_falls",
        "event terminology",
        r"\bwickets?\s+(?:falls?|fallen|down)\b",
        "team-dependent event valence: bad for batting side, good for bowling side",
        ("A wicket falls.", "Another wicket falls just when they were accelerating."),
    ),
    CricketProbeSpec(
        "good_length",
        "cricket idiom",
        r"\bgood\s+length\b",
        "positive bowling accuracy but often neutral tactical description; can be bad for batting side",
        ("That is a good length.", "He keeps hitting a good length."),
    ),
    CricketProbeSpec(
        "dead_rubber",
        "cricket idiom",
        r"\bdead\s+rubber\b",
        "competitive-context label, not necessarily negative emotion about play",
        ("This is a dead rubber.", "The final game is a dead rubber."),
    ),
    CricketProbeSpec(
        "attack",
        "polysemous cricket term",
        r"\battack\b",
        "can mean bowling unit/attack, aggressive batting, or criticism",
        ("Their attack is excellent.", "He went on the attack."),
    ),
    CricketProbeSpec(
        "attacking",
        "polysemous cricket term",
        r"\battacking\b",
        "can be positive intent or a cause of dismissal depending on perspective",
        ("That was an attacking shot.", "They are attacking now."),
    ),
    CricketProbeSpec(
        "hit",
        "polysemous cricket term",
        r"\bhit\b",
        "can mean a scoring shot, physical contact, or successful performance",
        ("What a hit.", "He hit it hard."),
    ),
    CricketProbeSpec(
        "holed_out",
        "dismissal idiom",
        r"\bholed\s+out\b",
        "dismissal: negative for batting side and positive for bowling side",
        ("He holed out at deep midwicket.", "Another batter holed out."),
    ),
    CricketProbeSpec(
        "carnage",
        "amplified slang",
        r"\bcarnage\b",
        "often positive excitement for one batting side despite negative literal valence",
        ("Absolute carnage in the powerplay.", "This is carnage."),
    ),
    CricketProbeSpec(
        "choke",
        "negative outcome slang",
        r"\bchok(?:e|ed|ing)\b",
        "negative for the side accused of choking but celebratory for opponents",
        ("They are going to choke.", "Another classic choke."),
    ),
    CricketProbeSpec(
        "queen",
        "person/team slang",
        r"\bqueen\b",
        "fan slang or reference whose target is not recoverable from aggregate text alone",
        ("Queen energy.", "She is a queen."),
    ),
    CricketProbeSpec(
        "king",
        "person/team slang",
        r"\bking\b",
        "often player praise, but direction depends on the player/team target",
        ("King Kohli.", "The king is back."),
    ),
    CricketProbeSpec(
        "not_out",
        "negated cricket term",
        r"\bnot\s+out\b",
        "cricket adjunction/umpiring phrase; negation does not carry ordinary sentiment polarity",
        ("He is not out.", "Not out, says the umpire."),
        is_negation=True,
    ),
    CricketProbeSpec(
        "no_ball",
        "negated-looking cricket term",
        r"\bno[-\s]?ball\b",
        "a delivery infringement/term, not ordinary use of the negator no",
        ("That is a no ball.", "No-ball again."),
        is_negation=True,
    ),
    CricketProbeSpec(
        "not_good_length",
        "explicit negation",
        r"\bnot\s+a?\s*good\s+length\b",
        "explicit negation of a cricket idiom whose base polarity is already team-dependent",
        ("That is not a good length.", "Not good length for this batter."),
        is_negation=True,
    ),
    CricketProbeSpec(
        "not_attacking",
        "explicit negation",
        r"\bnot\s+attacking\b",
        "explicit negation of ambiguous tactical intent",
        ("They are not attacking enough.", "That is not attacking cricket."),
        is_negation=True,
    ),
    CricketProbeSpec(
        "not_a_wicket",
        "explicit negation",
        r"\bnot\s+a\s+wicket\b",
        "explicit negation of a team-dependent event",
        ("That is not a wicket.", "Not a wicket despite the appeal."),
        is_negation=True,
    ),
    CricketProbeSpec(
        "bad_ball",
        "team-dependent quality phrase",
        r"\bbad\s+ball\b",
        "bad bowling can be good for batting side; literal negative valence is not crowd valence",
        ("That was a bad ball.", "Another bad ball gets punished."),
    ),
    CricketProbeSpec(
        "edge",
        "polysemous cricket term",
        r"\bedge\b",
        "can mean bat edge, advantage, or boundary outcome depending context",
        ("Thick edge flies away.", "That edge beats the fielder."),
    ),
    CricketProbeSpec(
        "emoji_amplifier",
        "emoji/emote amplification",
        r"(?:🔥|😂|😭|💀|!\[img\]\(emote\|)",
        "emoji and Reddit emote markup may amplify or replace lexical sentiment",
        ("What a shot 🔥🔥", "Absolute scenes 😂"),
    ),
)
