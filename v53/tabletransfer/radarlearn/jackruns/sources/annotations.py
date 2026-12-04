"""일본어가 실제로 명시한 재입력 길이·축을 기록한다. 판정값이나 자동 레이더 축은 만들지 않는다."""
import re
import unicodedata

# 구간·다른 객체를 앞뒤 문구와 바꿔 읽지 않도록 이웃 절을 합치지 않는다.
SPLIT=re.compile(r"[、。;；/／\n]|,(?!\s*[\d\s]+\))")
WITHHOLD=re.compile(r"無し|なし|なく|無い|ない|ではな|ほぼ無|[?？]|修正|誤植|抜け|ズレ検出|というほど")
SHORT=re.compile(r"微縦(?:連(?:打)?)?|短(?:い|めの)?縦連(?:打)?|ショート(?:ジャック|縦連)")
LONG=re.compile(r"長(?:い|めの|めな|時間の|時間続く|大な)縦連(?:打)?|ロング(?:ジャック|縦連)|縦連(?:打)?(?:が|の)?(?:長い|長め|長時間続|延々と?続)")
GENERIC=re.compile(r"(?<!微)(?:縦連(?:打)?|ジャック)")
COUNT=re.compile(r"(?<![\d.十二三四五六七八九百])([1-9]\d{0,2})連打")
WRONG_OBJECT=re.compile(r"皿(?:を|の)?$|スクラッチ(?:を|の)?$|LN(?:を|の)?$|BSS(?:を|の)?$|ペダル(?:を|の)?$")
ANCHOR_REHIT=re.compile(r"軸(?:レーン|鍵|押し)?(?:での|の|に|で)?(?:縦連(?:打)?|連打)|(?:縦連(?:打)?|連打)(?:の|が)?軸")
ANCHOR_ACTION=re.compile(r"(?:\d+分(?:の)?)?軸押し|\d+分軸|(?:同一|同じ)(?:レーン|鍵盤|鍵)に?軸")
MULTILANE_SHORT=re.compile(r"(?:異なる|別の|複数の|左右の)(?:レーン|鍵盤|鍵)[^、,。]{0,12}[23]連打[^、,。]{0,7}交互|"
                           r"[23]連打[^、,。]{0,8}(?:レーン|鍵盤|鍵)を(?:移動|替え|変え)[^、,。]{0,8}(?:交互|繰り返)")
OTHER=re.compile(r"皿(?:の|を)?連打|連打皿|(?i:LN)(?:の|を)?連打|スクラッチ(?:の|を)?連打")
CHORD=re.compile(r"同時押|和音|ガチ押")
SCOPED=re.compile(r"序盤|前半|中盤|後半|終盤|ラスト|部分|局所|途中|時々|一部|所々")
KANJI=str.maketrans({"二":"2","三":"3","四":"4","五":"5","六":"6","七":"7","八":"8","九":"9"})


def classify(raw):
    """근거 구분, 명시한 타수(없으면 빈 값), 인용한 절, 적용 범위."""
    text=unicodedata.normalize("NFKC",str(raw or ""))
    for chunk in SPLIT.split(text):
        phrase=chunk.strip()
        if not phrase or WITHHOLD.search(phrase):continue
        text_count=re.sub(r"[二三四五六七八九](?=連打)",lambda m:m.group().translate(KANJI),phrase)
        found=set()
        if SHORT.search(phrase):found.add(("short_explicit",""))
        if LONG.search(phrase):found.add(("long_explicit",""))
        if ANCHOR_REHIT.search(phrase):found.add(("anchor_rehit_explicit",""))
        if MULTILANE_SHORT.search(phrase):found.add(("alternating_short_explicit",""))
        if ANCHOR_ACTION.search(phrase):found.add(("anchor_action_unsized",""))
        elif "軸" in phrase and not ANCHOR_REHIT.search(phrase):found.add(("anchor_unspecified",""))
        for match in COUNT.finditer(text_count):
            prefix=text_count[:match.start()]
            suffix=text_count[match.end():]
            if re.search(r"(?:sl|st|★|≡)\s*$",prefix,re.I):continue
            if re.search(r"BPM\s*$",prefix,re.I) and not re.search(r"\d\s*BPM\s*$",prefix,re.I):continue
            if re.search(r"[~～〜–－-]\s*$",prefix) or re.match(r"\s*[~～〜–－-]",suffix):
                found.add(("count_range_unspecified",""))
                continue
            if WRONG_OBJECT.search(prefix.rstrip(" (")):continue
            if re.match(r"(?:の|する)?(?:皿|スクラッチ|LN|ペダル)",text_count[match.end():]):continue
            number=int(match[1])
            if number<2:continue
            # '2連'은 키 재입력이 아닐 수 있다. '4鍵'은 횟수가 아니다.
            kind="short_explicit" if number<=3 else "counted_four_plus"
            found.add((kind,str(number)))
        if SHORT.search(phrase) and any(k=="short_explicit" and n for k,n in found):
            found.discard(("short_explicit",""))
        if GENERIC.search(phrase) and not any(k in ("short_explicit","long_explicit","counted_four_plus","anchor_rehit_explicit") for k,n in found):
            found.add(("vertical_unsized",""))
        if CHORD.search(phrase):found.add(("simultaneous_unsized",""))
        if OTHER.search(phrase):found.add(("nonkey_rehit_context",""))
        scope="section" if SCOPED.search(phrase) else "unspecified"
        for kind,count in sorted(found):
            yield kind,count,phrase,scope
