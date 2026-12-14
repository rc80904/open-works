(() => {
  const LOCAL_CACHE_KEY = "ielts_vocab_snowball_store_v1";
  const WORD_TOKEN_RE = /[A-Za-z]+(?:['’-][A-Za-z]+)*/g;

  const state = {
    store: {
      version: 2,
      known: {},
      unknown: {},
      proper: {},
      completedDocs: {},
    },
    library: { root: "", exists: false, books: [] },
    openBooks: new Set(["IELTS4"]),
    currentDoc: null,
    // Words already in store.unknown when currentDoc was opened
    initialUnknownSnapshot: new Set(),
    initialUnknownLemmas: new Set(),
    lemmaKnown: new Set(),
    lemmaUnknown: new Set(),
    docUniqueWords: [],
    docWordCountMap: new Map(),
    docSampleSentence: new Map(),
    docProperSet: new Set(),
    docProperMap: new Map(),
    hoveredWord: null,
    lastCtrlToggle: { word: null, time: 0 },
    lastAltToggle: { word: null, time: 0 },
    activeTab: "docUnknown",
    pendingNextRelPath: null,
    undoStack: [],
    saveTimer: null,
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  function normalizeWord(raw) {
    return raw.toLowerCase().replace(/’/g, "'").replace(/^['-]+|['-]+$/g, "");
  }

  function isLemmaLinkEnabled() {
    const el = $("lemmaLinkToggle");
    return el ? el.checked : true;
  }

  function getEffectiveLemma(word) {
    if (!word) return "";
    if (!isLemmaLinkEnabled() || !window.VocabLemmatizer) return word;
    return window.VocabLemmatizer.getLemma(word) || word;
  }

  function rebuildLemmaIndex() {
    const lk = new Set();
    const lu = new Set();
    for (const w of Object.keys(state.store.unknown || {})) {
      lu.add(getEffectiveLemma(w));
    }
    for (const w of Object.keys(state.store.known || {})) {
      const lem = getEffectiveLemma(w);
      if (!lu.has(lem)) lk.add(lem);
    }
    state.lemmaUnknown = lu;
    state.lemmaKnown = lk;
  }

  function findSameLemmaKeys(dict, lemma) {
    const hits = [];
    if (!dict || !lemma) return hits;
    for (const k of Object.keys(dict)) {
      if (getEffectiveLemma(k) === lemma) hits.push(k);
    }
    return hits;
  }

  function findDocSiblings(word, lemma) {
    if (!isLemmaLinkEnabled() || !state.docUniqueWords) return [];
    return state.docUniqueWords.filter((w) => w !== word && getEffectiveLemma(w) === lemma);
  }

  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.add("hidden"), 2000);
  }

  function deepCloneStore(store) {
    return JSON.parse(JSON.stringify(store));
  }

  function pushUndo(label) {
    state.undoStack.push({
      label,
      store: deepCloneStore(state.store),
    });
    if (state.undoStack.length > 25) state.undoStack.shift();
    $("undoBtn").disabled = state.undoStack.length === 0;
  }

  function undoLast() {
    if (!state.undoStack.length) return;
    const prev = state.undoStack.pop();
    state.store = prev.store;
    $("undoBtn").disabled = state.undoStack.length === 0;
    rebuildLemmaIndex();
    persistStore();
    refreshAllViews();
    showToast(`已撤销：${prev.label}`);
  }

  function persistStore() {
    try {
      localStorage.setItem(LOCAL_CACHE_KEY, JSON.stringify(state.store));
    } catch (_) {}

    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(async () => {
      try {
        await fetch("/api/store", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(state.store),
        });
      } catch (err) {
        console.warn("Failed saving store to backend:", err);
      }
    }, 180);
  }

  async function initStore() {
    let serverStore = null;
    try {
      const resp = await fetch("/api/store");
      if (resp.ok) serverStore = await resp.json();
    } catch (_) {}

    let localStore = null;
    try {
      const raw = localStorage.getItem(LOCAL_CACHE_KEY);
      if (raw) localStore = JSON.parse(raw);
    } catch (_) {}

    const sVer = (serverStore && serverStore.version) || 1;
    const lVer = (localStore && localStore.version) || 1;
    const sCount = serverStore
      ? Object.keys(serverStore.known || {}).length +
        Object.keys(serverStore.unknown || {}).length +
        Object.keys(serverStore.proper || {}).length
      : 0;
    const lCount = localStore
      ? Object.keys(localStore.known || {}).length +
        Object.keys(localStore.unknown || {}).length +
        Object.keys(localStore.proper || {}).length
      : 0;

    if (serverStore && (sVer > lVer || (sVer === lVer && sCount >= lCount))) {
      if (!serverStore.proper) serverStore.proper = {};
      state.store = serverStore;
      try {
        localStorage.setItem(LOCAL_CACHE_KEY, JSON.stringify(state.store));
      } catch (_) {}
    } else if (localStore) {
      if (!localStore.proper) localStore.proper = {};
      state.store = localStore;
      persistStore();
    }
    rebuildLemmaIndex();
    updateGlobalStats();
  }

  function getDocKey(doc) {
    return doc.relPath || doc.filename || doc.title || "unknown-doc";
  }

  function getWordState(word) {
    if (state.store.unknown[word]) {
      return state.initialUnknownSnapshot.has(word) ? "review" : "unknown";
    }
    if (state.store.known[word]) {
      return "known";
    }
    if (isLemmaLinkEnabled()) {
      const lem = getEffectiveLemma(word);
      if (state.lemmaUnknown.has(lem)) {
        return state.initialUnknownLemmas.has(lem) ? "review" : "unknown";
      }
      if (state.lemmaKnown.has(lem)) {
        return "known";
      }
    }
    return "unseen";
  }

  function markWordUnknown(word) {
    const now = new Date().toISOString();
    const docName = state.currentDoc ? state.currentDoc.filename : "manual";
    const sample = state.docSampleSentence.get(word) || "";
    const lem = getEffectiveLemma(word);
    const linked = isLemmaLinkEnabled();

    pushUndo(`标为不认识 (${word})`);
    if (linked) {
      for (const k of findSameLemmaKeys(state.store.known, lem)) {
        delete state.store.known[k];
      }
    } else {
      delete state.store.known[word];
    }
    if (state.store.proper) delete state.store.proper[word];

    const existing = state.store.unknown[word];
    state.store.unknown[word] = {
      addedAt: existing ? existing.addedAt : now,
      updatedAt: now,
      count: existing ? (existing.count || 1) + 1 : 1,
      source: existing && existing.source ? existing.source : docName,
      sampleSentence: sample || (existing ? existing.sampleSentence : ""),
    };

    rebuildLemmaIndex();
    persistStore();
    updateTokensForWord(word, lem);
    updateSentenceVisibility();
    updateDocStatsAndTabs();
    updateGlobalStats();

    const siblings = findDocSiblings(word, lem);
    const linkNote = siblings.length ? `（联动：${siblings.slice(0, 3).join(", ")}）` : "";
    showToast(`已标为不认识：${word}${linkNote}`);
  }

  function markWordKnown(word) {
    const now = new Date().toISOString();
    const docName = state.currentDoc ? state.currentDoc.filename : "manual";
    const lem = getEffectiveLemma(word);
    const linked = isLemmaLinkEnabled();

    pushUndo(`标为已认识 (${word})`);
    if (linked) {
      for (const k of findSameLemmaKeys(state.store.unknown, lem)) {
        delete state.store.unknown[k];
        state.initialUnknownSnapshot.delete(k);
      }
      state.initialUnknownLemmas.delete(lem);
    } else {
      delete state.store.unknown[word];
      state.initialUnknownSnapshot.delete(word);
    }
    if (state.store.proper) delete state.store.proper[word];
    state.store.known[word] = {
      addedAt: now,
      source: docName,
    };

    rebuildLemmaIndex();
    persistStore();
    updateTokensForWord(word, lem);
    updateSentenceVisibility();
    updateDocStatsAndTabs();
    updateGlobalStats();

    const siblings = findDocSiblings(word, lem);
    const linkNote = siblings.length ? `（联动：${siblings.slice(0, 3).join(", ")}）` : "";
    showToast(`已标为认识：${word}${linkNote}`);
  }

  function unmarkWord(word) {
    const lem = getEffectiveLemma(word);
    const linked = isLemmaLinkEnabled();

    pushUndo(`取消标记 (${word})`);
    if (linked) {
      for (const k of findSameLemmaKeys(state.store.unknown, lem)) {
        delete state.store.unknown[k];
        state.initialUnknownSnapshot.delete(k);
      }
      for (const k of findSameLemmaKeys(state.store.known, lem)) {
        delete state.store.known[k];
      }
      state.initialUnknownLemmas.delete(lem);
    } else {
      delete state.store.unknown[word];
      delete state.store.known[word];
      state.initialUnknownSnapshot.delete(word);
    }
    if (state.store.proper) delete state.store.proper[word];

    rebuildLemmaIndex();
    persistStore();
    updateTokensForWord(word, lem);
    updateSentenceVisibility();
    updateDocStatsAndTabs();
    updateGlobalStats();
    showToast(`已恢复待审核：${word}`);
  }

  function toggleUnknownForWord(word) {
    if (!word) return;
    const st = getWordState(word);
    if (st === "unknown" || st === "review") {
      unmarkWord(word);
    } else {
      markWordUnknown(word);
    }
  }

  function finishCurrentPassage() {
    if (!state.currentDoc) return;
    const now = new Date().toISOString();
    const docName = state.currentDoc.filename;
    const toMarkKnown = state.docUniqueWords.filter((w) => getWordState(w) === "unseen");

    pushUndo(`读完本篇 (${docName})`);
    for (const w of toMarkKnown) {
      state.store.known[w] = {
        addedAt: now,
        source: docName,
      };
    }

    if (!state.store.proper) state.store.proper = {};
    for (const [norm, meta] of state.docProperMap.entries()) {
      if (state.docWordCountMap.has(norm)) continue;
      if (state.store.known[norm] || state.store.unknown[norm]) continue;
      if (!state.store.proper[norm]) {
        state.store.proper[norm] = {
          display: meta.display,
          category: meta.category,
          source: docName,
          addedAt: now,
        };
      }
    }

    const docKey = getDocKey(state.currentDoc);
    const unknownInDoc = state.docUniqueWords.filter((w) => {
      const st = getWordState(w);
      return st === "unknown" || st === "review";
    }).length;
    state.store.completedDocs[docKey] = {
      completedAt: now,
      totalUnique: state.docUniqueWords.length,
      unknownCount: unknownInDoc,
      newKnownCount: toMarkKnown.length,
    };

    rebuildLemmaIndex();
    persistStore();
    refreshAllViews();
    renderLibraryTree();
    showToast(`完成本篇！新增 ${toMarkKnown.length} 个认识单词，保留 ${unknownInDoc} 个生词`);
    promptNextLibraryPassage(state.currentDoc.relPath, toMarkKnown.length, unknownInDoc);
  }

  function getNextLibraryFile(currentRelPath) {
    if (!currentRelPath || !state.library.books || !state.library.books.length) return null;
    const flat = [];
    for (const book of state.library.books) {
      for (const t of book.tests) {
        for (const f of t.files) {
          flat.push({ book: book.book, test: t.test, ...f });
        }
      }
    }
    const idx = flat.findIndex((item) => item.relPath === currentRelPath);
    if (idx < 0 || idx + 1 >= flat.length) return null;
    const curr = flat[idx];
    const next = flat[idx + 1];
    return { ...next, isNewBook: next.book !== curr.book };
  }

  function closeNextDocModal() {
    $("nextDocModal").classList.add("hidden");
    state.pendingNextRelPath = null;
  }

  function promptNextLibraryPassage(currentRelPath, newKnownCount, unknownInDoc) {
    const nextFile = getNextLibraryFile(currentRelPath);
    if (!nextFile) return;

    state.pendingNextRelPath = nextFile.relPath;
    $("nextDocSummary").textContent = `已把本篇剩余 ${newKnownCount} 个词标为认识，保留 ${unknownInDoc} 个不认识生词。是否继续下一篇？`;
    $("nextDocTag").textContent = nextFile.isNewBook
      ? `即将进入下一本：${nextFile.book} · ${nextFile.test}`
      : `下一篇：${nextFile.book} · ${nextFile.test}`;
    $("nextDocTitle").textContent = nextFile.name;
    $("nextDocPath").textContent = nextFile.relPath;
    $("nextDocModal").classList.remove("hidden");
    $("goNextDocBtn").focus();
  }

  function clearCurrentPassage() {
    if (!state.currentDoc) return;
    const docKey = getDocKey(state.currentDoc);
    const linked = isLemmaLinkEnabled();
    const docLemmas = new Set(state.docUniqueWords.map(getEffectiveLemma));
    let knownCount = 0;
    let unknownCount = 0;
    for (const w of state.docUniqueWords) {
      const st = getWordState(w);
      if (st === "known") knownCount++;
      if (st === "unknown" || st === "review") unknownCount++;
    }
    const markedTotal = knownCount + unknownCount;
    const isCompleted = Boolean(state.store.completedDocs && state.store.completedDocs[docKey]);

    if (markedTotal === 0 && !isCompleted) {
      showToast("本篇目前没有任何已标记单词");
      return;
    }

    const ok = window.confirm(
      `确定要清除「${state.currentDoc.filename}」的整篇标记吗？\n\n` +
        `将移除本篇涉及的 ${markedTotal} 个已标记单词（已认识 ${knownCount} 个、不认识 ${unknownCount} 个）及已刷完成状态，恢复为“待审核”。\n` +
        `（若误操作，仍可通过顶部「↩ 撤销」恢复）`
    );
    if (!ok) return;

    pushUndo(`清除本篇标记 (${state.currentDoc.filename})`);
    for (const w of state.docUniqueWords) {
      delete state.store.known[w];
      delete state.store.unknown[w];
      state.initialUnknownSnapshot.delete(w);
    }
    if (linked) {
      for (const k of Object.keys(state.store.known || {})) {
        if (docLemmas.has(getEffectiveLemma(k))) delete state.store.known[k];
      }
      for (const k of Object.keys(state.store.unknown || {})) {
        if (docLemmas.has(getEffectiveLemma(k))) {
          delete state.store.unknown[k];
          state.initialUnknownSnapshot.delete(k);
        }
      }
      for (const lem of docLemmas) state.initialUnknownLemmas.delete(lem);
    }
    if (state.store.completedDocs) {
      delete state.store.completedDocs[docKey];
    }

    rebuildLemmaIndex();
    persistStore();
    refreshAllViews();
    showToast(`已清除本篇 ${markedTotal} 个单词的标记（可通过顶部撤销恢复）`);
  }

  function updateGlobalStats() {
    $("totalKnownCount").textContent = Object.keys(state.store.known || {}).length;
    $("totalUnknownCount").textContent = Object.keys(state.store.unknown || {}).length;
    $("totalProperCount").textContent = Object.keys(state.store.proper || {}).length;
    $("totalDocsCount").textContent = Object.keys(state.store.completedDocs || {}).length;
    $("modalKnownCount").textContent = Object.keys(state.store.known || {}).length;
    $("modalUnknownCount").textContent = Object.keys(state.store.unknown || {}).length;
    $("modalProperCount").textContent = Object.keys(state.store.proper || {}).length;
  }

  function updateTokensForWord(word, targetLemma) {
    const linked = isLemmaLinkEnabled();
    const lem = targetLemma || getEffectiveLemma(word);
    document.querySelectorAll(".word-token").forEach((el) => {
      const w = el.dataset.word;
      if (!w) return;
      const matches = w === word || (linked && getEffectiveLemma(w) === lem);
      if (!matches) return;
      const cls = getWordState(w);
      el.classList.remove("state-unseen", "state-unknown", "state-review", "state-known");
      el.classList.add(`state-${cls}`);
      el.classList.add("flash-ping");
      setTimeout(() => el.classList.remove("flash-ping"), 320);
    });
  }

  function appendNonWord(frag, chunk) {
    if (!chunk) return;
    const parts = chunk.split(/(\s+)/);
    for (const part of parts) {
      if (!part) continue;
      if (/^\s+$/.test(part)) {
        frag.appendChild(document.createTextNode(part));
      } else {
        const span = document.createElement("span");
        span.className = "non-word-token";
        span.textContent = part;
        frag.appendChild(span);
      }
    }
  }

  const PROPER_CAT_LABELS = {
    PERSON: "人名",
    LOC: "地名",
    ORG: "机构名",
    PROPER: "专有名词",
  };

  function findProperSpan(sentenceObj, start, end) {
    const spans = sentenceObj && sentenceObj.properSpans;
    if (!spans || !spans.length) return null;
    for (const sp of spans) {
      if (start >= sp.start && end <= sp.end) return sp;
    }
    return null;
  }

  function tokenizeSentence(sentenceObj) {
    const frag = document.createDocumentFragment();
    const text = sentenceObj.en || "";
    let lastIndex = 0;
    WORD_TOKEN_RE.lastIndex = 0;
    let match;

    while ((match = WORD_TOKEN_RE.exec(text)) !== null) {
      if (match.index > lastIndex) {
        appendNonWord(frag, text.slice(lastIndex, match.index));
      }
      const raw = match[0];
      const norm = normalizeWord(raw);
      const proper = findProperSpan(sentenceObj, match.index, WORD_TOKEN_RE.lastIndex);
      if (proper) {
        const span = document.createElement("span");
        span.className = "proper-token";
        const catLabel = PROPER_CAT_LABELS[proper.category] || "专有名词";
        span.title = `自动识别${catLabel}（${raw}）· 不计入认识/不认识`;
        span.textContent = raw;
        frag.appendChild(span);
      } else if (norm && /[a-z]/.test(norm)) {
        const span = document.createElement("span");
        span.className = `word-token state-${getWordState(norm)}`;
        span.dataset.word = norm;
        span.textContent = raw;
        frag.appendChild(span);
      } else {
        appendNonWord(frag, raw);
      }
      lastIndex = WORD_TOKEN_RE.lastIndex;
    }

    if (lastIndex < text.length) {
      appendNonWord(frag, text.slice(lastIndex));
    }
    return frag;
  }

  function indexCurrentDocWords() {
    const countMap = new Map();
    const sampleMap = new Map();
    const properSet = new Set();
    const properMap = new Map();

    for (const s of state.currentDoc.sentences) {
      const text = s.en || "";
      WORD_TOKEN_RE.lastIndex = 0;
      let match;
      while ((match = WORD_TOKEN_RE.exec(text)) !== null) {
        const norm = normalizeWord(match[0]);
        if (!norm || !/[a-z]/.test(norm)) continue;
        const proper = findProperSpan(s, match.index, WORD_TOKEN_RE.lastIndex);
        if (proper) {
          properSet.add(match[0]);
          if (!properMap.has(norm)) {
            properMap.set(norm, { display: match[0], category: proper.category || "PROPER" });
          }
          continue;
        }
        countMap.set(norm, (countMap.get(norm) || 0) + 1);
        if (!sampleMap.has(norm)) {
          sampleMap.set(norm, text);
        }
      }
    }

    state.docWordCountMap = countMap;
    state.docSampleSentence = sampleMap;
    state.docProperSet = properSet;
    state.docProperMap = properMap;
    state.docUniqueWords = Array.from(countMap.keys());
  }

  function renderReader() {
    const doc = state.currentDoc;
    if (!doc) return;

    $("emptyReader").classList.add("hidden");
    $("readerContent").classList.remove("hidden");

    $("docTitle").textContent = doc.title || doc.filename;
    const modeLabel = doc.mode === "ielts_study" ? "精讲PDF模式" : "通用英文PDF模式";
    $("docMeta").textContent = `${doc.filename} · ${doc.pageCount} 页 · ${doc.sentences.length} 句 · ${modeLabel}`;

    const listEl = $("sentencesList");
    listEl.innerHTML = "";

    let lastPart = "";
    let lastPara = "";
    const showAllNotes = $("showAllNotesToggle").checked;

    for (const s of doc.sentences) {
      if (s.part && s.part !== lastPart) {
        lastPart = s.part;
        const pEl = document.createElement("div");
        pEl.className = "part-heading";
        pEl.textContent = s.part;
        listEl.appendChild(pEl);
      }

      if (s.paragraph && s.paragraph !== lastPara) {
        lastPara = s.paragraph;
        const paraEl = document.createElement("div");
        paraEl.className = "para-heading";
        paraEl.textContent = s.paragraph;
        listEl.appendChild(paraEl);
      }

      const card = document.createElement("article");
      card.className = "sentence-card";

      const head = document.createElement("div");
      head.className = "sentence-head";

      const labelSpan = document.createElement("span");
      labelSpan.className = "sent-label";
      labelSpan.textContent = s.label || `第${s.id}句`;
      head.appendChild(labelSpan);

      const hasNotes = Boolean(s.zh || s.vocab || s.grammar);
      let notesBox = null;

      if (hasNotes) {
        const noteBtn = document.createElement("button");
        noteBtn.className = "note-toggle-btn";
        noteBtn.textContent = showAllNotes ? "收起译注" : "译 / 解析";
        noteBtn.addEventListener("click", () => {
          if (!notesBox) return;
          const hidden = notesBox.classList.toggle("hidden");
          noteBtn.textContent = hidden ? "译 / 解析" : "收起译注";
        });
        head.appendChild(noteBtn);
      }

      card.appendChild(head);

      const enDiv = document.createElement("div");
      enDiv.className = "sent-en";
      enDiv.appendChild(tokenizeSentence(s));
      card.appendChild(enDiv);

      if (hasNotes) {
        notesBox = document.createElement("div");
        notesBox.className = showAllNotes ? "sent-notes" : "sent-notes hidden";

        const rows = [
          ["中文翻译", s.zh],
          ["重点词汇", s.vocab],
          ["语法与理解", s.grammar],
        ];
        for (const [tag, val] of rows) {
          if (!val) continue;
          const row = document.createElement("div");
          row.className = "sent-note-row";
          const tagEl = document.createElement("span");
          tagEl.className = "note-tag";
          tagEl.textContent = tag;
          row.appendChild(tagEl);
          row.appendChild(document.createTextNode(val));
          notesBox.appendChild(row);
        }
        card.appendChild(notesBox);
      }

      listEl.appendChild(card);
    }

    updateSentenceVisibility();
    updateDocStatsAndTabs();
  }

  function updateSentenceVisibility() {
    const listEl = $("sentencesList");
    if (!listEl) return { hiddenCount: 0, totalCount: 0 };

    const hideEnabled = $("hideKnownSentencesToggle").checked;
    const cards = Array.from(listEl.querySelectorAll(".sentence-card"));
    let hiddenCount = 0;

    for (const card of cards) {
      const tokens = card.querySelectorAll(".word-token");
      const hasNoUnseen =
        tokens.length > 0 && !Array.from(tokens).some((tok) => tok.classList.contains("state-unseen"));
      const shouldHide = hideEnabled && hasNoUnseen;
      card.classList.toggle("all-known-hidden", shouldHide);
      if (shouldHide) hiddenCount++;
    }

    // Hide paragraph/part headings when every sentence under them is hidden
    const children = Array.from(listEl.children);
    let currentPart = null;
    let currentPara = null;
    let partHasVisible = false;
    let paraHasVisible = false;

    const flushPara = () => {
      if (currentPara) currentPara.classList.toggle("heading-hidden", !paraHasVisible);
    };
    const flushPart = () => {
      if (currentPart) currentPart.classList.toggle("heading-hidden", !partHasVisible);
    };

    for (const el of children) {
      if (el.classList.contains("part-heading")) {
        flushPara();
        flushPart();
        currentPart = el;
        currentPara = null;
        partHasVisible = false;
        paraHasVisible = false;
      } else if (el.classList.contains("para-heading")) {
        flushPara();
        currentPara = el;
        paraHasVisible = false;
      } else if (el.classList.contains("sentence-card")) {
        if (!el.classList.contains("all-known-hidden")) {
          partHasVisible = true;
          paraHasVisible = true;
        }
      }
    }
    flushPara();
    flushPart();

    const oldBanner = $("allHiddenBanner");
    if (oldBanner) oldBanner.remove();

    if (cards.length > 0 && hiddenCount === cards.length) {
      const banner = document.createElement("div");
      banner.id = "allHiddenBanner";
      banner.className = "all-hidden-banner";
      banner.innerHTML = `<p>太棒了！本篇全部 ${cards.length} 句均已审核完毕（无待审单词），已自动隐藏。</p>`;
      const showBtn = document.createElement("button");
      showBtn.className = "btn btn-sm";
      showBtn.textContent = "显示全部句子";
      showBtn.addEventListener("click", () => {
        $("hideKnownSentencesToggle").checked = false;
        updateSentenceVisibility();
        updateDocStatsAndTabs();
      });
      banner.appendChild(showBtn);
      listEl.appendChild(banner);
    }

    return { hiddenCount, totalCount: cards.length };
  }

  function updateDocStatsAndTabs() {
    if (!state.currentDoc) {
      renderReviewList();
      return;
    }

    let knownInDoc = 0;
    let newUnknownInDoc = 0;
    let reviewUnknownInDoc = 0;
    let unseenInDoc = 0;

    for (const w of state.docUniqueWords) {
      const st = getWordState(w);
      if (st === "known") knownInDoc++;
      else if (st === "unknown") newUnknownInDoc++;
      else if (st === "review") reviewUnknownInDoc++;
      else unseenInDoc++;
    }

    const totalUnknownInDoc = newUnknownInDoc + reviewUnknownInDoc;
    const total = state.docUniqueWords.length || 1;
    const pctKnown = Math.round((knownInDoc / total) * 100);
    const pctUnknown = Math.round((totalUnknownInDoc / total) * 100);
    const autoAppliedNote = reviewUnknownInDoc > 0 ? `（含自动套用 ${reviewUnknownInDoc}）` : "";

    const listEl = $("sentencesList");
    const totalCards = listEl ? listEl.querySelectorAll(".sentence-card").length : 0;
    const hiddenCards = listEl ? listEl.querySelectorAll(".sentence-card.all-known-hidden").length : 0;
    const hiddenStat =
      hiddenCards > 0
        ? `<span class="mini-stat" style="color:#0369a1;background:#f0f9ff;border-color:#bae6fd;">已隐藏已审句 <strong>${hiddenCards}</strong>/${totalCards}</span>`
        : "";

    const properCount = state.docProperSet ? state.docProperSet.size : 0;
    const properStat =
      properCount > 0
        ? `<span class="mini-stat" style="color:#c2410c;background:#ffedd5;border-color:#fed7aa;">专有名词 <strong>${properCount}</strong></span>`
        : "";

    $("docBadges").innerHTML = `
      <span class="mini-stat">总词数 <strong>${state.docUniqueWords.length}</strong></span>
      <span class="mini-stat" style="color:#15803d;">已认识 <strong>${knownInDoc}</strong> (${pctKnown}%)</span>
      <span class="mini-stat" style="color:#b91c1c;background:#fef2f2;border-color:#fecaca;">不认识 <strong>${totalUnknownInDoc}</strong> (${pctUnknown}%)${autoAppliedNote}</span>
      ${properStat}
      ${hiddenStat}
    `;

    $("remainingUnseenCount").textContent = unseenInDoc;
    $("tabDocUnknownCount").textContent = totalUnknownInDoc;
    $("tabDocReviewCount").textContent = reviewUnknownInDoc;
    $("tabDocUnseenCount").textContent = unseenInDoc;

    renderReviewList();
  }

  function renderReviewList() {
    const listEl = $("reviewList");
    const q = $("reviewSearchInput").value.trim().toLowerCase();
    const tab = state.activeTab;

    $("dictScopeSelect").classList.toggle("hidden", tab !== "allDict");

    let items = [];
    if (tab === "allDict") {
      const scope = $("dictScopeSelect").value;
      const sourceObj =
        scope === "known"
          ? state.store.known || {}
          : scope === "proper"
          ? state.store.proper || {}
          : state.store.unknown || {};
      items = Object.keys(sourceObj)
        .sort()
        .map((w) => ({
          word: w,
          kind: scope,
          meta: sourceObj[w],
        }));
    } else if (!state.currentDoc) {
      listEl.innerHTML = `<div class="empty-hint">打开一篇文章后，这里会显示本篇词表；或切换到「总词库」查看已积累的全部词汇。</div>`;
      return;
    } else {
      const findUnknownMeta = (w) => {
        if (state.store.unknown[w]) return state.store.unknown[w];
        if (!isLemmaLinkEnabled()) return null;
        const lem = getEffectiveLemma(w);
        const sibs = findSameLemmaKeys(state.store.unknown, lem);
        return sibs.length ? state.store.unknown[sibs[0]] : null;
      };
      for (const w of state.docUniqueWords) {
        const st = getWordState(w);
        if (tab === "docUnknown" && (st === "unknown" || st === "review")) {
          items.push({ word: w, kind: st, count: state.docWordCountMap.get(w), meta: findUnknownMeta(w) });
        } else if (tab === "docReview" && st === "review") {
          items.push({ word: w, kind: "review", count: state.docWordCountMap.get(w), meta: findUnknownMeta(w) });
        } else if (tab === "docUnseen" && st === "unseen") {
          items.push({ word: w, kind: "unseen", count: state.docWordCountMap.get(w), meta: null });
        }
      }
      items.sort((a, b) => a.word.localeCompare(b.word));
    }

    if (q) {
      items = items.filter((it) => it.word.includes(q));
    }

    if (!items.length) {
      listEl.innerHTML = `<div class="empty-hint">当前分组下没有符合条件的单词。</div>`;
      return;
    }

    const fragment = document.createDocumentFragment();
    const limit = Math.min(items.length, 300);

    for (let i = 0; i < limit; i++) {
      const it = items[i];
      const card = document.createElement("div");
      card.className = "word-card";

      const top = document.createElement("div");
      top.className = "word-card-top";

      const nameEl = document.createElement("span");
      nameEl.className = "word-name";
      nameEl.textContent = it.kind === "proper" && it.meta && it.meta.display ? it.meta.display : it.word;
      nameEl.title = "点击在正文定位该词";
      nameEl.addEventListener("click", () => scrollToWordInReader(it.word));
      top.appendChild(nameEl);

      const actions = document.createElement("div");
      actions.className = "word-actions";

      if (it.kind !== "known") {
        const kBtn = document.createElement("button");
        kBtn.className = "action-pill to-known";
        kBtn.textContent = "✓ 认识";
        kBtn.addEventListener("click", () => markWordKnown(it.word));
        actions.appendChild(kBtn);
      }

      if (it.kind !== "unknown" && it.kind !== "review") {
        const uBtn = document.createElement("button");
        uBtn.className = "action-pill to-unknown";
        uBtn.textContent = "✗ 不认识";
        uBtn.addEventListener("click", () => markWordUnknown(it.word));
        actions.appendChild(uBtn);
      }

      if (it.kind === "unknown" || it.kind === "review" || it.kind === "known" || it.kind === "proper") {
        const delBtn = document.createElement("button");
        delBtn.className = "action-pill remove";
        delBtn.textContent = "移除";
        delBtn.addEventListener("click", () => unmarkWord(it.word));
        actions.appendChild(delBtn);
      }

      top.appendChild(actions);
      card.appendChild(top);

      const metaDiv = document.createElement("div");
      metaDiv.className = "word-meta";
      const parts = [];
      if (it.kind === "review") parts.push("历史生词（二次审核）");
      if (it.kind === "proper") {
        const cat = (it.meta && PROPER_CAT_LABELS[it.meta.category]) || "专有名词";
        parts.push(cat);
      }
      if (it.count) parts.push(`本篇出现 ${it.count} 次`);
      if (it.meta && it.meta.source) parts.push(`来源: ${it.meta.source}`);
      if (it.meta && it.meta.sampleSentence) {
        parts.push(`例句: ${it.meta.sampleSentence.slice(0, 90)}${it.meta.sampleSentence.length > 90 ? "..." : ""}`);
      }
      metaDiv.textContent = parts.join(" · ");
      if (parts.length) card.appendChild(metaDiv);

      fragment.appendChild(card);
    }

    listEl.innerHTML = "";
    listEl.appendChild(fragment);
    if (items.length > limit) {
      const more = document.createElement("div");
      more.className = "empty-hint";
      more.textContent = `仅显示前 ${limit} 条（共 ${items.length} 条），请使用搜索框精确过滤。`;
      listEl.appendChild(more);
    }
  }

  function scrollToWordInReader(word) {
    const target = document.querySelector(`.word-token[data-word="${CSS.escape(word)}"]`);
    if (!target) {
      showToast(`当前文章正文未出现 "${word}"`);
      return;
    }
    target.scrollIntoView({ behavior: "smooth", block: "center" });
    target.classList.add("flash-ping");
    setTimeout(() => target.classList.remove("flash-ping"), 900);
  }

  function refreshAllViews() {
    updateGlobalStats();
    if (state.currentDoc) {
      document.querySelectorAll(".word-token").forEach((el) => {
        const w = el.dataset.word;
        if (!w) return;
        el.classList.remove("state-unseen", "state-unknown", "state-review", "state-known");
        el.classList.add(`state-${getWordState(w)}`);
      });
      updateSentenceVisibility();
      updateDocStatsAndTabs();
    } else {
      renderReviewList();
    }
    renderLibraryTree();
  }

  // 加载解析后的文档对象
  function loadParsedDocument(doc) {
    state.currentDoc = doc;
    if (doc.relPath && doc.relPath.includes("/")) {
      state.openBooks.add(doc.relPath.split("/")[0]);
    }
    // Snapshot which words/lemmas were ALREADY unknown before reading this PDF
    state.initialUnknownSnapshot = new Set(Object.keys(state.store.unknown || {}));
    state.initialUnknownLemmas = new Set(
      Object.keys(state.store.unknown || {}).map(getEffectiveLemma)
    );
    indexCurrentDocWords();
    renderReader();
    $("sentencesList").scrollTop = 0;
    $("reviewList").scrollTop = 0;
    renderLibraryTree();

    const reviewCount = state.docUniqueWords.filter((w) => getWordState(w) === "review").length;
    showToast(`已加载：${doc.filename}（识别 ${doc.sentences.length} 句，自动标红不认识 ${reviewCount} 词）`);
  }

  async function openLibraryPdf(relPath) {
    try {
      showToast("正在解析 PDF...");
      const resp = await fetch(`/api/parse-library-pdf?path=${encodeURIComponent(relPath)}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "解析失败");
      loadParsedDocument(data);
    } catch (err) {
      showToast(`打开失败：${err.message}`);
    }
  }

  async function uploadAndParsePdf(file) {
    if (!file) return;
    try {
      showToast(`正在解析 ${file.name}...`);
      const buf = await file.arrayBuffer();
      const resp = await fetch("/api/parse-pdf", {
        method: "POST",
        headers: {
          "Content-Type": "application/pdf",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: buf,
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "解析失败");
      loadParsedDocument(data);
    } catch (err) {
      showToast(`导入失败：${err.message}`);
    }
  }

  async function fetchLibrary() {
    try {
      const resp = await fetch("/api/library");
      if (resp.ok) {
        state.library = await resp.json();
      }
    } catch (_) {}
    renderLibraryTree();
  }

  function renderLibraryTree() {
    const container = $("libraryTree");
    const q = $("librarySearchInput").value.trim().toLowerCase();

    if (!state.library.exists || !state.library.books.length) {
      container.innerHTML = `<div class="empty-hint">未检测到 ${state.library.root || "本地书库"}，请直接拖拽 PDF 文件到上方导入。</div>`;
      return;
    }

    const prevScrollTop = container.scrollTop;
    const activeRel = state.currentDoc ? state.currentDoc.relPath : null;
    const frag = document.createDocumentFragment();
    let matchedAny = false;

    for (const book of state.library.books) {
      const bookEl = document.createElement("details");
      bookEl.className = "book-group";
      bookEl.open = Boolean(q) || state.openBooks.has(book.book);
      bookEl.addEventListener("toggle", () => {
        if (q) return;
        if (bookEl.open) state.openBooks.add(book.book);
        else state.openBooks.delete(book.book);
      });

      const summary = document.createElement("summary");
      summary.className = "book-summary";
      summary.textContent = book.book;
      bookEl.appendChild(summary);

      let bookHasFiles = false;
      for (const t of book.tests) {
        const filtered = q
          ? t.files.filter((f) => f.name.toLowerCase().includes(q) || f.relPath.toLowerCase().includes(q))
          : t.files;
        if (!filtered.length) continue;

        bookHasFiles = true;
        matchedAny = true;

        const tLabel = document.createElement("div");
        tLabel.className = "test-label";
        tLabel.textContent = t.test;
        bookEl.appendChild(tLabel);

        for (const f of filtered) {
          const btn = document.createElement("button");
          btn.className = "pdf-item" + (activeRel === f.relPath ? " active" : "");
          btn.title = f.relPath;

          const nameSpan = document.createElement("span");
          nameSpan.className = "pdf-item-name";
          nameSpan.textContent = f.name;
          btn.appendChild(nameSpan);

          if (state.store.completedDocs && state.store.completedDocs[f.relPath]) {
            const done = document.createElement("span");
            done.className = "done-badge";
            done.textContent = "✓";
            btn.appendChild(done);
          }

          btn.addEventListener("click", () => openLibraryPdf(f.relPath));
          bookEl.appendChild(btn);
        }
      }

      if (bookHasFiles) frag.appendChild(bookEl);
    }

    container.innerHTML = "";
    if (matchedAny) {
      container.appendChild(frag);
      container.scrollTop = prevScrollTop;
    } else {
      container.innerHTML = `<div class="empty-hint">没有匹配 "${q}" 的篇目</div>`;
    }
  }

  // 导出与导入
  function downloadBlob(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function csvEscape(val) {
    const s = String(val ?? "");
    return `"${s.replace(/"/g, '""')}"`;
  }

  function handleExport(spec) {
    const [target, fmt] = spec.split(":");
    const dateStr = new Date().toISOString().slice(0, 10);

    if (target === "all") {
      downloadBlob(
        `ielts_vocab_backup_${dateStr}.json`,
        JSON.stringify(state.store, null, 2),
        "application/json;charset=utf-8"
      );
      showToast("已导出完整双词库备份 (.json)");
      return;
    }

    const dict =
      target === "unknown"
        ? state.store.unknown || {}
        : target === "proper"
        ? state.store.proper || {}
        : state.store.known || {};
    const words = Object.keys(dict).sort();
    const label = target === "unknown" ? "unknown_words" : target === "proper" ? "proper_nouns" : "known_words";

    if (fmt === "txt") {
      downloadBlob(`${label}_${dateStr}.txt`, words.join("\n"), "text/plain;charset=utf-8");
    } else if (fmt === "csv") {
      const header =
        target === "unknown"
          ? "word,count,source,addedAt,sampleSentence"
          : "word,source,addedAt";
      const rows = words.map((w) => {
        const m = dict[w] || {};
        if (target === "unknown") {
          return [w, m.count || 1, m.source || "", m.addedAt || "", m.sampleSentence || ""]
            .map(csvEscape)
            .join(",");
        }
        return [w, m.source || "", m.addedAt || ""].map(csvEscape).join(",");
      });
      // Add UTF-8 BOM so Excel opens Chinese cleanly
      downloadBlob(`${label}_${dateStr}.csv`, "\uFEFF" + [header, ...rows].join("\n"), "text/csv;charset=utf-8");
    } else if (fmt === "json") {
      const payload = {
        type: target,
        exportedAt: new Date().toISOString(),
        words: dict,
      };
      downloadBlob(`${label}_${dateStr}.json`, JSON.stringify(payload, null, 2), "application/json;charset=utf-8");
    }

    showToast(
      `已导出 ${words.length} 个${target === "unknown" ? "不认识" : target === "proper" ? "专有名词" : "认识"}单词`
    );
  }

  function parseWordListText(text, filename) {
    const lower = filename.toLowerCase();
    if (lower.endsWith(".json")) {
      const parsed = JSON.parse(text);
      if (parsed.words && typeof parsed.words === "object") {
        return parsed.words;
      }
      if (Array.isArray(parsed)) {
        const obj = {};
        for (const item of parsed) {
          const w = normalizeWord(String(item));
          if (w && /[a-z]/.test(w)) obj[w] = {};
        }
        return obj;
      }
      if (typeof parsed === "object" && parsed !== null) {
        return parsed;
      }
    }

    const out = {};
    const lines = text.replace(/^\uFEFF/, "").splitlines ? text.split(/\r?\n/) : text.split(/\r?\n/);
    for (let idx = 0; idx < lines.length; idx++) {
      let line = lines[idx].trim();
      if (!line) continue;
      if (lower.endsWith(".csv")) {
        const firstCol = line.split(",")[0].replace(/^"|"$/g, "").trim();
        if (idx === 0 && firstCol.toLowerCase() === "word") continue;
        line = firstCol;
      }
      const w = normalizeWord(line);
      if (w && /[a-z]/.test(w)) {
        out[w] = {};
      }
    }
    return out;
  }

  async function handleImportList(file, targetType) {
    if (!file) return;
    try {
      const text = await file.text();
      if (targetType === "backup") {
        const data = JSON.parse(text);
        if (!data || (!data.known && !data.unknown)) {
          throw new Error("JSON 结构不是有效的词库备份");
        }
        pushUndo("导入完整词库备份");
        for (const [k, v] of Object.entries(data.known || {})) {
          const w = normalizeWord(k);
          if (!w) continue;
          delete state.store.unknown[w];
          state.store.known[w] = v || { addedAt: new Date().toISOString(), source: file.name };
        }
        for (const [k, v] of Object.entries(data.unknown || {})) {
          const w = normalizeWord(k);
          if (!w) continue;
          delete state.store.known[w];
          state.store.unknown[w] = v || { addedAt: new Date().toISOString(), source: file.name, count: 1 };
        }
        Object.assign(state.store.completedDocs, data.completedDocs || {});
        if (!state.store.proper) state.store.proper = {};
        Object.assign(state.store.proper, data.proper || {});
        if (state.currentDoc) {
          state.initialUnknownSnapshot = new Set(Object.keys(state.store.unknown));
          state.initialUnknownLemmas = new Set(Object.keys(state.store.unknown || {}).map(getEffectiveLemma));
        }
        rebuildLemmaIndex();
        persistStore();
        refreshAllViews();
        showToast("已成功合并完整词库备份！");
        return;
      }

      const entries = parseWordListText(text, file.name);
      const keys = Object.keys(entries);
      if (!keys.length) {
        throw new Error("未识别到有效英文单词");
      }

      pushUndo(`导入${targetType === "unknown" ? "不认识" : "认识"}词表`);
      const now = new Date().toISOString();
      let imported = 0;

      for (const rawKey of keys) {
        const w = normalizeWord(rawKey);
        if (!w || !/[a-z]/.test(w)) continue;
        const meta = entries[rawKey] || {};
        if (targetType === "unknown") {
          delete state.store.known[w];
          state.store.unknown[w] = {
            addedAt: meta.addedAt || now,
            updatedAt: now,
            count: meta.count || 1,
            source: meta.source || file.name,
            sampleSentence: meta.sampleSentence || "",
          };
        } else {
          delete state.store.unknown[w];
          state.initialUnknownSnapshot.delete(w);
          state.store.known[w] = {
            addedAt: meta.addedAt || now,
            source: meta.source || file.name,
          };
        }
        imported++;
      }

      if (targetType === "unknown" && state.currentDoc) {
        state.initialUnknownSnapshot = new Set(Object.keys(state.store.unknown));
        state.initialUnknownLemmas = new Set(Object.keys(state.store.unknown || {}).map(getEffectiveLemma));
      }

      rebuildLemmaIndex();
      persistStore();
      refreshAllViews();
      showToast(`已导入 ${imported} 个${targetType === "unknown" ? "不认识" : "认识"}单词`);
    } catch (err) {
      showToast(`导入失败：${err.message}`);
    }
  }

  // 事件绑定
  function bindEvents() {
    // 悬浮跟踪
    const sentencesEl = $("sentencesList");
    sentencesEl.addEventListener("mouseover", (e) => {
      const token = e.target.closest(".word-token");
      if (token && token.dataset.word) {
        state.hoveredWord = token.dataset.word;
      }
    });
    sentencesEl.addEventListener("mouseout", (e) => {
      const token = e.target.closest(".word-token");
      if (token && (!e.relatedTarget || !token.contains(e.relatedTarget))) {
        const nextToken = e.relatedTarget ? e.relatedTarget.closest(".word-token") : null;
        state.hoveredWord = nextToken ? nextToken.dataset.word : null;
      }
    });

    // 按住 Ctrl（悬浮按下 Ctrl 即标记为不认识） / Alt（悬浮按下 Alt 标为认识）
    window.addEventListener("keydown", (e) => {
      if (e.key === "Control") {
        document.body.classList.add("ctrl-held");
        if (!e.repeat && state.hoveredWord) {
          state.lastCtrlToggle = { word: state.hoveredWord, time: Date.now() };
          toggleUnknownForWord(state.hoveredWord);
        }
      } else if (e.key === "Alt") {
        document.body.classList.add("alt-held");
        if (!e.repeat && state.hoveredWord) {
          e.preventDefault();
          state.lastAltToggle = { word: state.hoveredWord, time: Date.now() };
          markWordKnown(state.hoveredWord);
        }
      }
    });

    window.addEventListener("keyup", (e) => {
      if (e.key === "Control") document.body.classList.remove("ctrl-held");
      if (e.key === "Alt") document.body.classList.remove("alt-held");
    });

    window.addEventListener("blur", () => {
      document.body.classList.remove("ctrl-held", "alt-held");
    });

    // 支持 Ctrl + 左键点击（避免与刚按下的 Ctrl 重复触发）、Alt + 左键点击、及“单击标生词”开关
    sentencesEl.addEventListener("click", (e) => {
      const token = e.target.closest(".word-token");
      if (!token || !token.dataset.word) return;
      const word = token.dataset.word;

      if (e.ctrlKey) {
        if (state.lastCtrlToggle.word === word && Date.now() - state.lastCtrlToggle.time < 450) {
          return;
        }
        toggleUnknownForWord(word);
        return;
      }

      if (e.altKey) {
        e.preventDefault();
        if (state.lastAltToggle.word === word && Date.now() - state.lastAltToggle.time < 450) {
          return;
        }
        markWordKnown(word);
        return;
      }

      if ($("clickMarkToggle").checked) {
        toggleUnknownForWord(word);
      }
    });

    // 顶部按钮
    $("toggleSidebarBtn").addEventListener("click", () => {
      document.querySelector(".workspace").classList.toggle("sidebar-collapsed");
    });

    $("lemmaLinkToggle").addEventListener("change", () => {
      rebuildLemmaIndex();
      if (state.currentDoc) {
        state.initialUnknownLemmas = new Set(Object.keys(state.store.unknown || {}).map(getEffectiveLemma));
      }
      refreshAllViews();
    });

    $("hideKnownSentencesToggle").addEventListener("change", () => {
      updateSentenceVisibility();
      updateDocStatsAndTabs();
    });

    $("focusModeToggle").addEventListener("change", (e) => {
      document.body.classList.toggle("focus-mode", e.target.checked);
    });

    $("clickMarkToggle").addEventListener("change", (e) => {
      document.body.classList.toggle("click-mark-mode", e.target.checked);
    });

    $("showAllNotesToggle").addEventListener("change", () => {
      if (state.currentDoc) renderReader();
    });

    $("undoBtn").addEventListener("click", undoLast);
    $("clearPassageBtn").addEventListener("click", clearCurrentPassage);
    $("finishPassageBtn").addEventListener("click", finishCurrentPassage);
    $("stayCurrentDocBtn").addEventListener("click", closeNextDocModal);
    $("closeNextDocModalBtn").addEventListener("click", closeNextDocModal);
    $("nextDocModal").addEventListener("click", (e) => {
      if (e.target === $("nextDocModal")) closeNextDocModal();
    });
    $("goNextDocBtn").addEventListener("click", () => {
      const targetRel = state.pendingNextRelPath;
      closeNextDocModal();
      if (targetRel) openLibraryPdf(targetRel);
    });
    window.addEventListener("keydown", (e) => {
      if ($("nextDocModal").classList.contains("hidden")) return;
      if (e.key === "Escape") closeNextDocModal();
    });
    $("refreshLibraryBtn").addEventListener("click", fetchLibrary);
    $("librarySearchInput").addEventListener("input", renderLibraryTree);

    // 拖拽 & 文件选择上传 PDF
    const dropZone = $("dropZone");
    const fileInput = $("pdfFileInput");
    dropZone.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", (e) => {
      if (e.target.files[0]) uploadAndParsePdf(e.target.files[0]);
      fileInput.value = "";
    });
    dropZone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropZone.classList.add("drag-over");
    });
    dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
    dropZone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropZone.classList.remove("drag-over");
      const file = e.dataTransfer.files[0];
      if (file) uploadAndParsePdf(file);
    });

    // 右侧 Tab 切换与搜索
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.activeTab = btn.dataset.tab;
        renderReviewList();
      });
    });

    $("reviewSearchInput").addEventListener("input", renderReviewList);
    $("dictScopeSelect").addEventListener("change", renderReviewList);

    // 弹窗开关与导出/导入
    $("openDataModalBtn").addEventListener("click", () => $("dataModal").classList.remove("hidden"));
    $("closeDataModalBtn").addEventListener("click", () => $("dataModal").classList.add("hidden"));
    $("dataModal").addEventListener("click", (e) => {
      if (e.target === $("dataModal")) $("dataModal").classList.add("hidden");
    });

    document.querySelectorAll("[data-export]").forEach((btn) => {
      btn.addEventListener("click", () => handleExport(btn.dataset.export));
    });

    $("importUnknownInput").addEventListener("change", (e) => {
      handleImportList(e.target.files[0], "unknown");
      e.target.value = "";
    });
    $("importKnownInput").addEventListener("change", (e) => {
      handleImportList(e.target.files[0], "known");
      e.target.value = "";
    });
    $("importBackupInput").addEventListener("change", (e) => {
      handleImportList(e.target.files[0], "backup");
      e.target.value = "";
    });

    $("properStatPill").addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      const allBtn = document.querySelector('.tab-btn[data-tab="allDict"]');
      if (allBtn) allBtn.classList.add("active");
      state.activeTab = "allDict";
      $("dictScopeSelect").value = "proper";
      renderReviewList();
    });

    $("migrateProperBtn").addEventListener("click", async () => {
      const btn = $("migrateProperBtn");
      btn.disabled = true;
      btn.textContent = "正在扫描已刷篇目...";
      try {
        const resp = await fetch("/api/migrate-proper", { method: "POST" });
        const data = await resp.json();
        if (!resp.ok || !data.ok) throw new Error(data.error || "剥离失败");
        pushUndo("剥离已有词库中的专有名词");
        state.store = data.store;
        try {
          localStorage.setItem(LOCAL_CACHE_KEY, JSON.stringify(state.store));
        } catch (_) {}
        if (state.currentDoc) {
          state.initialUnknownSnapshot = new Set(Object.keys(state.store.unknown || {}));
          state.initialUnknownLemmas = new Set(Object.keys(state.store.unknown || {}).map(getEffectiveLemma));
        }
        rebuildLemmaIndex();
        refreshAllViews();
        const st = data.stats;
        showToast(
          `扫描 ${st.scannedDocs} 篇：从已认识移除 ${st.movedFromKnown} 词、不认识移除 ${st.movedFromUnknown} 词，专有名词共 ${st.totalProper} 个`
        );
      } catch (err) {
        showToast(`剥离失败：${err.message}`);
      } finally {
        btn.disabled = false;
        btn.textContent = "🔍 扫描已刷篇目，剥离已有词库中的专有名词";
      }
    });

    $("resetStoreBtn").addEventListener("click", () => {
      if (!confirm("确定要清空所有「已认识」「不认识」「专有名词」和「已刷篇目」记录吗？建议先导出备份！")) return;
      pushUndo("清空全部词库");
      state.store = { version: 2, known: {}, unknown: {}, proper: {}, completedDocs: {} };
      state.initialUnknownSnapshot.clear();
      state.initialUnknownLemmas.clear();
      rebuildLemmaIndex();
      persistStore();
      refreshAllViews();
      showToast("词库已清空（可用顶部撤销恢复）");
    });
  }

  async function boot() {
    bindEvents();
    await initStore();
    await fetchLibrary();
  }

  boot();
})();
