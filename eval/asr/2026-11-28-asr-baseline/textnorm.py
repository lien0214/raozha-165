"""Shared text normalization for CER/WER.

Chinese-like (zh / hokkien / hakka):
  1. NFKC (full-width -> half-width)
  2. Hokkien refs: drop parenthesised romanization "（...）" / "(...)"; if a ref has
     "A | B" alternatives inside the Han part, keep the first.
  3. OpenCC s2twp is NOT used (would rewrite vocabulary); we use 's2t' on BOTH ref and hyp
     so simplified-vs-traditional output never counts as an error.
  4. 臺 -> 台 (both sides)
  5. lowercase, remove everything that is not a CJK ideograph / latin letter / digit
     (punctuation & whitespace stripped)
  CER = jiwer.cer over characters.

English: NFKC, lowercase, drop punctuation except apostrophes, collapse whitespace;
  WER = jiwer.wer; CER = jiwer.cer on the same string with spaces removed.
"""
import re
import unicodedata

import opencc

_s2t = opencc.OpenCC("s2t")
_PAREN = re.compile(r"[（(][^）)]*[）)]")
_KEEP = re.compile(r"[^0-9a-z㐀-䶿一-鿿\U00020000-\U0002ffff]")


def strip_hokkien_romanization(ref: str) -> str:
    ref = unicodedata.normalize("NFKC", ref)
    ref = _PAREN.sub("", ref)
    if "|" in ref:
        ref = ref.split("|")[0]
    return ref


def norm_zh(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = _s2t.convert(t)
    t = t.replace("臺", "台").lower()
    return _KEEP.sub("", t)


def norm_en(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = t.replace("’", "'")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def script_profile(text: str) -> dict:
    t = unicodedata.normalize("NFKC", text or "")
    han = len(re.findall(r"[㐀-䶿一-鿿\U00020000-\U0002ffff]", t))
    latin = len(re.findall(r"[A-Za-zÀ-ɏḀ-ỿ]", t))
    tone_marks = len(re.findall(r"[̀-ͯÀ-ɏḀ-ỿ]", unicodedata.normalize("NFD", t)))
    if han == 0 and latin == 0:
        kind = "empty"
    elif latin == 0:
        kind = "han"
    elif han == 0:
        kind = "latin"
    else:
        kind = "mixed"
    return {"han": han, "latin": latin, "diacritics": tone_marks, "kind": kind}
