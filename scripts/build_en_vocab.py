#!/usr/bin/env python3
"""Build the standalone English vocabulary app from the JP feature baseline."""

from __future__ import annotations

import html
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "standalone_jp_vocab.html"
TARGET = ROOT / "standalone_en_vocab.html"


RETIRED_STARTER_WORDS = [
    ("actually", "[ˈæktʃuəli]", "adv. 实际上；其实", "실제로 / 사실은", "副词", [
        ("I actually enjoyed the meeting more than I expected.", "其实我比预想中更喜欢这次会议。"),
        ("She looks serious, but she is actually very friendly.", "她看起来很严肃，其实非常友善。"),
        ("Did you actually finish the report in one day?", "你真的在一天内完成那份报告了吗？"),
    ]),
    ("figure out", "[ˈfɪɡjər aʊt]", "phr.v. 弄清楚；想出；解决", "알아내다 / 해결하다", "短语动词", [
        ("We need to figure out why the app keeps crashing.", "我们得弄清楚这个应用为什么总是崩溃。"),
        ("I finally figured out how to use the new feature.", "我终于弄明白了这个新功能怎么用。"),
        ("Give me a minute to figure out the best route.", "给我一点时间想出最合适的路线。"),
    ]),
    ("reliable", "[rɪˈlaɪəbəl]", "adj. 可靠的；可信赖的", "믿을 만한 / 신뢰할 수 있는", "形容词", [
        ("We need a reliable source of information.", "我们需要一个可靠的信息来源。"),
        ("This old laptop is slow but surprisingly reliable.", "这台旧笔记本电脑虽然慢，却出奇地可靠。"),
        ("Mina is reliable, so you can trust her with the task.", "敏娜很可靠，这项任务可以放心交给她。"),
    ]),
    ("overwhelmed", "[ˌoʊvərˈwelmd]", "adj. 不知所措的；压力过大的", "벅찬 / 압도된", "形容词", [
        ("I felt overwhelmed by the amount of work.", "工作量太大，让我感到不知所措。"),
        ("She was overwhelmed with gratitude.", "她心中充满感激。"),
        ("If you feel overwhelmed, take one small step at a time.", "如果你觉得压力太大，就一次只做一小步。"),
    ]),
    ("make sense", "[meɪk sens]", "phr. 讲得通；有意义；容易理解", "말이 되다 / 이해가 되다", "短语", [
        ("Your explanation makes sense to me now.", "现在你的解释我听懂了。"),
        ("It does not make sense to buy something we never use.", "买一件我们从来不用的东西没有道理。"),
        ("Read the whole paragraph if the sentence does not make sense.", "如果这句话读不通，就把整段都读一遍。"),
    ]),
    ("eventually", "[ɪˈventʃuəli]", "adv. 最终；终于", "결국 / 마침내", "副词", [
        ("After several attempts, the connection eventually worked.", "尝试了几次之后，连接终于成功了。"),
        ("He eventually decided to study abroad.", "他最终决定去国外留学。"),
        ("The pain will eventually go away.", "疼痛最终会消失的。"),
    ]),
    ("hesitate", "[ˈhezɪteɪt]", "v. 犹豫；踌躇", "망설이다 / 주저하다", "动词", [
        ("Do not hesitate to ask if you need help.", "如果需要帮助，尽管开口。"),
        ("She hesitated before answering the question.", "她犹豫了一下才回答问题。"),
        ("I would not hesitate to recommend this book.", "我会毫不犹豫地推荐这本书。"),
    ]),
    ("afford", "[əˈfɔːrd]", "v. 买得起；承担得起；抽得出", "여유가 되다 / 감당하다", "动词", [
        ("I cannot afford a new phone right now.", "我现在买不起新手机。"),
        ("We cannot afford to ignore this problem.", "我们承担不起忽视这个问题的后果。"),
        ("Can you afford to take a week off?", "你能抽出一周时间休假吗？"),
    ]),
    ("turn out", "[tɜːrn aʊt]", "phr.v. 结果是；证明是；到场", "결국 ~로 드러나다 / 참석하다", "短语动词", [
        ("The job turned out to be more interesting than I expected.", "这份工作结果比我预想的更有意思。"),
        ("It turned out that we had met before.", "结果发现我们以前见过。"),
        ("A large crowd turned out for the event.", "许多人到场参加了这次活动。"),
    ]),
    ("worthwhile", "[ˌwɜːrθˈwaɪl]", "adj. 值得花时间或精力的", "할 만한 가치가 있는", "形容词", [
        ("Learning to cook is a worthwhile skill.", "学习做饭是一项值得掌握的技能。"),
        ("The trip was tiring but worthwhile.", "这趟旅行虽然累，却很值得。"),
        ("It is worthwhile to review your notes regularly.", "定期复习笔记很有价值。"),
    ]),
    ("run into", "[rʌn ˈɪntuː]", "phr.v. 偶遇；遇到困难；撞上", "우연히 만나다 / 문제에 부딪히다", "短语动词", [
        ("I ran into an old friend at the station.", "我在车站偶遇了一位老朋友。"),
        ("We ran into a technical problem during the test.", "测试期间我们遇到了一个技术问题。"),
        ("The car nearly ran into a tree.", "那辆车差点撞到树上。"),
    ]),
    ("reasonable", "[ˈriːzənəbəl]", "adj. 合理的；公道的；适度的", "합리적인 / 적당한", "形容词", [
        ("That sounds like a reasonable plan.", "那个计划听起来很合理。"),
        ("The hotel offers clean rooms at a reasonable price.", "这家酒店以合理的价格提供整洁的房间。"),
        ("Please give me a reasonable amount of time to decide.", "请给我适当的时间作决定。"),
    ]),
    ("keep up with", "[kiːp ʌp wɪð]", "phr.v. 跟上；及时了解", "따라가다 / 뒤처지지 않다", "短语动词", [
        ("It is hard to keep up with all the new technology.", "要跟上所有新技术很难。"),
        ("Walk more slowly so I can keep up with you.", "走慢一点，好让我能跟上你。"),
        ("I read the news to keep up with current events.", "我通过看新闻了解时事。"),
    ]),
    ("supposed to", "[səˈpoʊzd tuː]", "phr. 应该；按规定应当；本应", "~하기로 되어 있다 / ~해야 한다", "短语", [
        ("The train is supposed to arrive at nine.", "火车按计划应该九点到。"),
        ("You are supposed to wear a badge in this building.", "在这栋楼里按规定要佩戴徽章。"),
        ("I was supposed to call her yesterday.", "我昨天本来应该给她打电话。"),
    ]),
    ("appreciate", "[əˈpriːʃieɪt]", "v. 感激；欣赏；理解", "감사하다 / 진가를 알아보다", "动词", [
        ("I really appreciate your help.", "我非常感谢你的帮助。"),
        ("You need time to appreciate the details of this painting.", "你需要花些时间才能欣赏这幅画的细节。"),
        ("I appreciate how difficult this decision is for you.", "我理解这个决定对你来说有多难。"),
    ]),
    ("available", "[əˈveɪləbəl]", "adj. 可获得的；有空的", "이용 가능한 / 시간이 되는", "形容词", [
        ("The document is available online.", "这份文件可以在网上获取。"),
        ("Are you available for a call this afternoon?", "你今天下午有空接电话吗？"),
        ("There are no seats available on the morning flight.", "早班航班已经没有空位了。"),
    ]),
    ("in advance", "[ɪn ədˈvæns]", "phr. 提前；预先", "미리 / 사전에", "短语", [
        ("Please book your ticket in advance.", "请提前预订车票。"),
        ("Let me know in advance if you cannot come.", "如果你不能来，请提前告诉我。"),
        ("We prepared all the materials in advance.", "我们预先准备好了所有材料。"),
    ]),
    ("deal with", "[diːl wɪð]", "phr.v. 处理；应对；涉及", "처리하다 / 대처하다", "短语动词", [
        ("We need to deal with the most urgent issue first.", "我们需要先处理最紧急的问题。"),
        ("She knows how to deal with difficult customers.", "她知道如何应对难缠的顾客。"),
        ("This chapter deals with workplace communication.", "这一章讨论职场沟通。"),
    ]),
    ("rather than", "[ˈræðər ðæn]", "conj./prep. 而不是；与其", "~라기보다 / ~대신에", "连词、介词", [
        ("I would walk rather than wait for another bus.", "我宁愿走路，也不想再等一辆公交车。"),
        ("Focus on what you can change rather than what you cannot.", "把注意力放在你能改变的事情上，而不是不能改变的事情上。"),
        ("She chose tea rather than coffee.", "她选了茶，而不是咖啡。"),
    ]),
    ("get used to", "[ɡet juːst tuː]", "phr.v. 逐渐习惯", "익숙해지다", "短语动词", [
        ("It took me a while to get used to the new schedule.", "我花了一段时间才习惯新的日程。"),
        ("You will soon get used to speaking in public.", "你很快就会习惯公开发言。"),
        ("I cannot get used to the noise outside.", "我一直无法习惯外面的噪声。"),
    ]),
]

# EN now starts empty. Keep the retired records only to generate the targeted
# local/cloud tombstone migration for installations that already cached them.
STARTER_WORDS: list[tuple[object, ...]] = []


def build_words() -> list[dict[str, object]]:
    words: list[dict[str, object]] = []
    for index, (word, reading, meaning, kr_meaning, part_of_speech, pairs) in enumerate(STARTER_WORDS, 1):
        examples = [{"jp": source, "cn": translation} for source, translation in pairs]
        words.append({
            "id": f"en_user_{index}",
            "word": word,
            "reading": reading,
            "meaning": meaning,
            "krMeaning": kr_meaning,
            "partOfSpeech": part_of_speech,
            "tags": [],
            "example": "\n".join(source for source, _ in pairs),
            "exampleTrans": "\n".join(translation for _, translation in pairs),
            "mastered": False,
            "reviewCount": 0,
            "rating": 0,
            "createdAt": 1796179200000 + (index - 1) * 1000,
            "contentRevision": 1,
            "manualSimilarWordIds": [],
            "autoSimilarWordIds": [],
            "examples": examples,
        })
    return words


def find_array_end(source: str, marker: str) -> tuple[int, int]:
    marker_index = source.index(marker)
    start = source.index("[", marker_index)
    depth = 0
    quote = ""
    escaped = False
    for index in range(start, len(source)):
        character = source[index]
        if quote:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = ""
            continue
        if character in "'\"`":
            quote = character
        elif character == "[":
            depth += 1
        elif character == "]":
            depth -= 1
            if depth == 0:
                return start, index + 1
    raise ValueError(f"Unclosed array after {marker!r}")


def replace_array(source: str, marker: str, replacement: str) -> str:
    start, end = find_array_end(source, marker)
    return source[:start] + replacement + source[end:]


def starter_json(words: list[dict[str, object]], indent: int = 4) -> str:
    return json.dumps(words, ensure_ascii=False, indent=indent)


def static_cards(words: list[dict[str, object]]) -> str:
    cards = []
    for item in words:
        word_id = html.escape(str(item["id"]), quote=True)
        word = html.escape(str(item["word"]))
        reading = html.escape(str(item["reading"]))
        kr_meaning = html.escape(str(item["krMeaning"]))
        meaning = html.escape(str(item["meaning"]))
        part = html.escape(str(item["partOfSpeech"]))
        first = item["examples"][0]
        example = html.escape(str(first["jp"]))
        translation = html.escape(str(first["cn"]))
        cards.append(f'''<div class="word-card" data-id="{word_id}" onclick="(window.app||window.vocabApp).showDetailModal('{word_id}')" style="cursor:pointer;">
          <div class="word-header">
            <div class="word-title-group">
              <span class="word-text">{word}</span>
              <span class="word-reading">{reading}</span>
              <span class="kr-meaning-badge">{kr_meaning}</span>
            </div>
          </div>
          <div class="word-meaning"><span class="part-of-speech-label">{part}</span>{meaning}</div>
          <div class="word-example-preview" onclick="event.stopPropagation()">
            <div class="word-example">{example}</div>
            <div class="word-example-trans">{translation}</div>
          </div>
          <div class="word-footer" onclick="event.stopPropagation()">
            <div class="word-tags" onclick="event.stopPropagation()"><button class="add-tag-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).showInlineTagInput(event, '{word_id}')">+</button></div>
            <div class="card-actions" onclick="event.stopPropagation()">
              <button class="action-btn speak-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).speakWord('{word}')" title="英语发音">🔊</button>
              <button class="action-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).editWord('{word_id}')" title="编辑">✏️</button>
              <button class="action-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).deleteWord('{word_id}')" title="删除">🗑️</button>
            </div>
          </div>
        </div>''')
    return "\n".join(cards)


def main() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    words = build_words()
    retired_words = {
        f"en_user_{index}": word
        for index, (word, *_rest) in enumerate(RETIRED_STARTER_WORDS, 1)
    }

    replacements = (
        ("standalone_jp_vocab.html", "standalone_en_vocab.html"),
        ("JpVocabApp", "EnVocabApp"),
        ("JP_CONTENT_REPAIRS", "EN_CONTENT_REPAIRS"),
        ("JP_NOTE_ADDITIONS", "EN_NOTE_ADDITIONS"),
        ("applyJpContentRepairs", "applyEnContentRepairs"),
        ("jp_user_", "en_user_"),
        ("evie_jp_", "evie_en_"),
        ("createSupabaseSyncMethods('jp')", "createSupabaseSyncMethods('en')"),
        ("this.RESOURCE_LANGUAGE = 'jp';", "this.RESOURCE_LANGUAGE = 'en';"),
        ("this.RESOURCE_LANGUAGE === 'jp'", "this.RESOURCE_LANGUAGE === 'en'"),
        ("this.RESOURCE_LANGUAGE !== 'jp'", "this.RESOURCE_LANGUAGE !== 'en'"),
        ("this.EXAMPLE_OCR_LANGUAGES = ['jpn', 'chi_sim'];", "this.EXAMPLE_OCR_LANGUAGES = ['eng', 'chi_sim'];"),
        ("['kr', 'jp']", "['kr', 'jp', 'en']"),
        ("utterance.lang = 'ja-JP';", "utterance.lang = 'en-US';"),
        ("Japanese_Vocab", "English_Vocab"),
        ("Japanese", "English"),
        ("日中", "英中"),
        ("日语", "英语"),
        ("日文", "英文"),
        ("日本語", "英语"),
        ("假名", "音标"),
        ("罗马音", "音标"),
        ("JP", "EN"),
    )
    for old, new in replacements:
        source = source.replace(old, new)

    source = source.replace("如：행복하다 / 설레다 / 응원하다", "如：reliable / figure out / make sense")
    source = source.replace("如：haeng-bok-ha-da（系统自动添加 [ ]）", "如：rɪˈlaɪəbəl（系统自动添加 [ ]）")
    source = source.replace("如：幸福的，快乐的", "如：可靠的，可信赖的")
    source = source.replace("如：행복하다，기쁘다", "如：믿을 만하다，신뢰할 수 있다")
    source = source.replace("一体 바쁜데 일이 더 생겼다.", "")
    source = source.replace("你到底打算去哪里？", "")
    source = source.replace("<div class=\"card-meaning-text\" id=\"cardBackMeaning\">到底；究竟</div>", "<div class=\"card-meaning-text\" id=\"cardBackMeaning\"></div>")

    repair_start = source.index("window.EN_CONTENT_REPAIRS = Object.freeze({")
    repair_end = source.index("function applyEnContentRepairs", repair_start)
    source = source[:repair_start] + "window.EN_CONTENT_REPAIRS = Object.freeze({});\n\n" + source[repair_end:]

    source = replace_array(source, "window.EN_NOTE_ADDITIONS = [", "[]")

    source = replace_array(source, "    const samples = [", starter_json(words, 2))
    source = replace_array(source, "        var fallbackWords = [", starter_json(words, 2))
    fallback_marker = "        var fallbackWords = "
    fallback_array_start, fallback_array_end = find_array_end(source, fallback_marker)
    normalize_start = source.index("        function normalizeFallbackReadings", fallback_array_end)
    source = source[:fallback_array_end] + ";\n\n" + source[normalize_start:]

    retired_words_json = json.dumps(retired_words, ensure_ascii=False, separators=(",", ":"))
    retirement_property_marker = "    this.SIMILAR_RELATION_MIGRATION_KEY = `${this.STORAGE_KEY}_similar_bidirectional_v1`;\n"
    source = source.replace(
        retirement_property_marker,
        retirement_property_marker
        + f"    this.RETIRED_BUILT_IN_WORDS = Object.freeze({retired_words_json});\n",
        1,
    )
    retirement_method = '''  retireBuiltInWords() {
    const retiredWords = this.RETIRED_BUILT_IN_WORDS || {};
    const retiredIds = Object.keys(retiredWords);
    if (!retiredIds.length) return 0;
    const retiredIdSet = new Set(retiredIds);
    const beforeCount = Array.isArray(this.words) ? this.words.length : 0;
    this.words = Array.isArray(this.words)
      ? this.words.filter(word => !retiredIdSet.has(String(word && word.id || '')))
      : [];

    const deletedRecords = this.getDeletedRecords ? this.getDeletedRecords() : {};
    const retiredAt = Date.now();
    const newTombstoneIds = [];
    retiredIds.forEach(id => {
      if (deletedRecords[id]) return;
      deletedRecords[id] = { id, word: String(retiredWords[id] || ''), deletedAt: retiredAt };
      newTombstoneIds.push(id);
    });
    if (newTombstoneIds.length > 0) {
      if (this.saveDeletedRecords) this.saveDeletedRecords(deletedRecords);
      if (this.markPendingCloudChanges) this.markPendingCloudChanges(newTombstoneIds, retiredAt, 'user');
    }
    return beforeCount - this.words.length;
  }

'''
    source = source.replace("  loadSampleData(showNotification = true) {\n", retirement_method + "  loadSampleData(showNotification = true) {\n", 1)
    source = source.replace(
        "  loadSampleData(showNotification = true) {\n    if (!Array.isArray(this.words)) {\n      this.words = [];\n    }\n    const samples = [];\n",
        "  loadSampleData(showNotification = true) {\n    if (!Array.isArray(this.words)) {\n      this.words = [];\n    }\n    this.retireBuiltInWords();\n    const samples = [];\n",
        1,
    )
    load_sample_start = source.index("  loadSampleData(showNotification = true) {")
    load_sample_end = source.index("\n  clearAllData()", load_sample_start)
    load_sample_source = source[load_sample_start:load_sample_end]
    load_sample_source = load_sample_source.replace(
        "    this.renderWordList();\n    this.updateStats();\n    if (showNotification) {\n      this.showToast(`🎉 成功载入 ${count} 个英语精选单词！`);\n    }",
        "    if (samples.length > 0) this.renderWordList();\n    this.updateStats();\n    if (showNotification) {\n      this.showToast(samples.length > 0 ? `🎉 成功载入 ${count} 个英语精选单词！` : '当前英语词库为空，可新增词条');\n    }",
        1,
    )
    source = source[:load_sample_start] + load_sample_source + source[load_sample_end:]

    list_start_marker = '        <div id="wordList" class="word-list">'
    list_start = source.index(list_start_marker) + len(list_start_marker)
    pagination_start = source.index('      <div id="paginationBar"', list_start)
    source = source[:list_start] + "\n" + static_cards(words) + "\n      </div>\n" + source[pagination_start:]

    count = len(words)
    source = source.replace('<span id="count-learning">494</span>', f'<span id="count-learning">{count}</span>')
    source = source.replace('<span id="count-all">494</span>', f'<span id="count-all">{count}</span>')

    ocr_start = source.index("  splitExampleOcrMergedLine(value) {")
    ocr_end = source.index("  isExampleOcrTranslationLine(value) {", ocr_start)
    english_ocr = '''  splitExampleOcrMergedLine(value) {
    const line = this.normalizeExampleOcrLine(value);
    if (!line || !/[A-Za-z]/.test(line)) return null;
    const hanPattern = /[\\u3400-\\u4dbf\\u4e00-\\u9fff]/g;
    let match = null;
    while ((match = hanPattern.exec(line)) !== null) {
      const example = this.normalizeExampleOcrLine(line.slice(0, match.index));
      const trans = this.normalizeExampleOcrLine(line.slice(match.index));
      const hanCount = (trans.match(/[\\u3400-\\u4dbf\\u4e00-\\u9fff]/g) || []).length;
      if (hanCount >= 3 && this.isExampleOcrSourceLine(example, true) && this.isExampleOcrTranslationLine(trans)) {
        return [example, trans];
      }
    }
    return null;
  }

  isExampleOcrSourceLine(value, strict = false) {
    const line = String(value || '');
    const hasLatin = /[A-Za-z]/.test(line);
    const hasHan = /[\\u3400-\\u4dbf\\u4e00-\\u9fff]/.test(line);
    return hasLatin && (!strict || !hasHan);
  }

'''
    source = source[:ocr_start] + english_ocr + source[ocr_end:]

    source = source.replace("title>卡欧随身英语单词本 EN v5.0", "title>卡欧随身英语单词本 EN v5.0")
    source = "\n".join(line.rstrip() for line in source.splitlines()) + "\n"
    TARGET.write_text(source, encoding="utf-8", newline="\n")
    print(f"Built {TARGET.name} with {count} English starter words")


if __name__ == "__main__":
    main()
