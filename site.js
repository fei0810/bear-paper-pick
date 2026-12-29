/* Bear Paper Pick v1.10.0 — Zero-dependency vanilla JS
 * Strict DOM construction via createElement + textContent (no innerHTML injection).
 * Demo records are explicitly fictional specimens showing real artifact schema.
 */
(function () {
  "use strict";

  var LAYER_META = {
    core: { label: "01 ● 核心近邻", cls: "layer-core" },
    adjacent: { label: "02 ◐ 相邻启发", cls: "layer-adjacent" },
    cross_domain: { label: "03 ◇ 跨域同构", cls: "layer-cross" },
    canonical: { label: "04 ▣ 经典回溯", cls: "layer-canonical" }
  };

  /* All entries below are clearly labeled fictional specimens (non-real DOIs under 10.0000/example.*). */
  var SAMPLES = [
    {
      id: "spec-adj-audit",
      layer: "adjacent",
      workType: "proceedings-article",
      bibKind: "@inproceedings",
      title: "Auditing Data Contamination in Synthetic Crystal Generation Benchmarks",
      venue: "Proceedings of the Example Conference on Scientific ML",
      doi: "10.0000/example.2026.02",
      date: "2026-08-18",
      score: "0.86",
      quote: "“We evaluate three widely used stability benchmarks and identify substantial overlap between test compositions and public pretraining splits.”",
      agentOverride: {
        jevLayer: "核心近邻",
        finalLayer: "相邻启发",
        note: "该工作审计既有基准的数据泄漏，未提出新的晶体生成方法；按画像准则调至相邻启发，避免挤占核心方法名额。"
      },
      badges: [
        { cls: "status-ok", text: "✓ Crossref 完整日期 (2026-08-18)" },
        { cls: "status-ok", text: "✓ claim-audit: ok（摘要范围未发现夸大）" },
        { cls: "status-neutral", text: "会议论文与期刊同列正式发表" }
      ],
      bibtex: "@inproceedings{ExampleAuthor2026Audit,\n  title     = {Auditing Data Contamination in Synthetic Crystal Generation Benchmarks},\n  author    = {Example, A. and Researcher, B.},\n  booktitle = {Proceedings of the Example Conference on Scientific ML},\n  year      = {2026},\n  doi       = {10.0000/example.2026.02}\n}"
    },
    {
      id: "spec-core-flow",
      layer: "core",
      workType: "journal-article",
      bibKind: "@article",
      title: "Constrained Flow Matching for Thermodynamically Stable Inorganic Frameworks",
      venue: "Journal of Example Materials Computing",
      doi: "10.0000/example.2026.01",
      date: "2026-10-09",
      score: "0.93",
      quote: "“Enforcing space-group symmetry during generation improves hull-stability screening efficiency across candidate ternary oxides.”",
      badges: [
        { cls: "status-ok", text: "✓ Crossref 完整日期 (2026-10-09)" },
        { cls: "status-ok", text: "✓ claim-audit: ok（摘要范围未发现夸大）" },
        { cls: "status-neutral", text: "摘要未披露实验合成成功率，待查正文" }
      ],
      bibtex: "@article{Sample2026ConstrainedFlow,\n  title   = {Constrained Flow Matching for Thermodynamically Stable Inorganic Frameworks},\n  author  = {Sample, C. and Demo, D.},\n  journal = {Journal of Example Materials Computing},\n  year    = {2026},\n  doi     = {10.0000/example.2026.01}\n}"
    },
    {
      id: "spec-cross-iso",
      layer: "cross_domain",
      workType: "journal-article",
      bibKind: "@article",
      title: "Active Feasibility Pruning in Automated Combinatorial Synthesis Loops",
      venue: "Example Journal of Process Automation",
      doi: "10.0000/example.2026.03",
      date: "2026-07-24",
      score: "0.81",
      quote: "“Separating cheap constraint checks from expensive verification batches halves wasted experimental slots under fixed budgets.”",
      boundary: {
        transfer: "“低成本可行性剪枝 + 预算受控批次核验”的双阶段闭环调度结构可直接迁移到候选晶体筛选。",
        limit: "原领域反应条件维度较低，固相合成温度与前驱体动力学约束不能直接照搬。"
      },
      badges: [
        { cls: "status-ok", text: "✓ Crossref 完整日期 (2026-07-24)" },
        { cls: "status-warn", text: "! has-preprint：往期已读预印本已转正刊" },
        { cls: "status-ok", text: "✓ claim-audit: ok（摘要范围未发现夸大）" }
      ],
      bibtex: "@article{Demo2026ActivePruning,\n  title   = {Active Feasibility Pruning in Automated Combinatorial Synthesis Loops},\n  author  = {Demo, E. and Scholar, F.},\n  journal = {Example Journal of Process Automation},\n  year    = {2026},\n  doi     = {10.0000/example.2026.03}\n}"
    },
    {
      id: "spec-adj-flag",
      layer: "adjacent",
      workType: "preprint",
      bibKind: "@misc",
      title: "Fast Surrogate Screening for Multicomponent Solid-State Electrolytes",
      venue: "Example Archive Preprint (DataCite)",
      doi: "10.0000/example.2026.04",
      date: "2026-11-12",
      score: "0.79",
      quote: "“Our surrogate ranks candidate structures prior to DFT validation; wet-lab synthesis was not performed in this preprint.”",
      claimFlag: {
        text: "探针提示（p_unsupported 偏高，示意）：拟写推荐理由若宣称“已验证可显著提升湿实验成功率”，将超出摘要字面范围，需在交付前修正并复跑。"
      },
      badges: [
        { cls: "status-ok", text: "✓ DataCite Submitted 完整日期 (2026-11-12)" },
        { cls: "status-err", text: "✕ claim-audit: flagged（建议复核）" },
        { cls: "status-neutral", text: "可选探针，非科学真实性保证" }
      ],
      bibtex: "@misc{Placeholder2026Surrogate,\n  title        = {Fast Surrogate Screening for Multicomponent Solid-State Electrolytes},\n  author       = {Placeholder, G.},\n  howpublished = {Example Archive Preprint},\n  year         = {2026},\n  doi          = {10.0000/example.2026.04}\n}"
    },
    {
      id: "spec-canon-base",
      layer: "canonical",
      workType: "journal-article",
      bibKind: "@article",
      title: "Equivariant Message Passing Foundations for Periodic Atomic Systems",
      venue: "Example Foundations of Computational Physics",
      doi: "10.0000/example.2021.05",
      date: "2021-04-15",
      score: "0.88",
      quote: "“Periodic boundary representations invariant to lattice translation establish the baseline used across subsequent generative studies.”",
      boundary: {
        transfer: "引用依据（示意）：被当前研究线两篇核心种子共同引用，作为前置表征基础补齐阅读顺序。",
        limit: "经典回溯须基于可核查引用关系或历史依据，不单凭发表年份或模型标签判定。"
      },
      badges: [
        { cls: "status-ok", text: "✓ Crossref 完整日期 (2021-04-15)" },
        { cls: "status-ok", text: "✓ claim-audit: ok（摘要范围未发现夸大）" },
        { cls: "status-neutral", text: "共引依据：命中两篇种子 refs" }
      ],
      bibtex: "@article{Foundations2021Equivariant,\n  title   = {Equivariant Message Passing Foundations for Periodic Atomic Systems},\n  author  = {Author, H. and Coauthor, I.},\n  journal = {Example Foundations of Computational Physics},\n  year    = {2021},\n  doi     = {10.0000/example.2021.05}\n}"
    }
  ];

  var PROVIDERS = {
    openrouter: {
      caption: "当前预览：OpenRouter（推荐单密钥）",
      env: "JEV_PROVIDER=openrouter\nOPENROUTER_API_KEY=your_openrouter_key_here"
    },
    gemini: {
      caption: "当前预览：Google Gemini（高精度备选）",
      env: "JEV_PROVIDER=gemini\nGEMINI_API_KEY=your_gemini_key_here"
    },
    liquid: {
      caption: "当前预览：Liquid（直连）",
      env: "JEV_PROVIDER=liquid\nLIQUID_API_KEY=your_liquid_key_here"
    },
    typesafe: {
      caption: "当前预览：TypeSafe（历史兼容）",
      env: "JEV_PROVIDER=typesafe\nTYPESAFE_API_KEY=your_typesafe_key_here"
    }
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function copyText(text, btn, defaultLabel) {
    function done() {
      clearTimeout(btn.kbTimer);
      btn.textContent = "已复制 ✓";
      btn.classList.add("is-copied");
      btn.kbTimer=window.setTimeout(function () {
        btn.textContent = defaultLabel;
        btn.classList.remove("is-copied");
      }, 1700);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
    function fallback() {
      const node=document.getElementById(btn.dataset.copyTarget)||btn.closest('.insp-block')?.querySelector('pre')||document.querySelector('.insp-bib pre');
      if(node){let range=document.createRange();range.selectNodeContents(node);getSelection().removeAllRanges();getSelection().addRange(range)}
      clearTimeout(btn.kbTimer);btn.textContent='请手动复制';btn.kbTimer=setTimeout(()=>btn.textContent=defaultLabel,2200)
    }
  }
    const reading = document.querySelector('.read-switch');
  function compare(key){
    for(const [id,pair] of [['forest','plot'],['hospital','wards']]){
      document.getElementById(id).hidden=key!==id;
      document.getElementById(pair).hidden=key!==id;
      reading.querySelector('[aria-controls="'+id+'"]').setAttribute('aria-pressed',String(key===id));
    }
  }
  reading.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>compare(b.getAttribute('aria-controls'))));
  compare('forest'); reading.hidden=false;
  /* Theme toggle */
  var themeBtn = document.getElementById("theme-toggle");
  function syncThemeLabel() {
    if (!themeBtn) return;
    var isDark = document.documentElement.dataset.theme === "dark";
    themeBtn.textContent = isDark ? "浅色" : "深色";
    themeBtn.setAttribute("aria-label", isDark ? "切换为浅色主题" : "切换为深色主题");
  }
  syncThemeLabel();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("bpp-theme", next); } catch (e) {}
      syncThemeLabel();
    });
  }

  /* Workbench state */
  var listEl = document.getElementById("wb-list");
  var slotEl = document.getElementById("wb-inspector-slot");
  var inspectorEl = document.getElementById("wb-inspector");
  var statusEl = document.getElementById("wb-status");
  var bannerEl = document.getElementById("wb-mode-banner");
  var tabs = Array.prototype.slice.call(document.querySelectorAll(".wb-tab"));
  var modeBtns = Array.prototype.slice.call(document.querySelectorAll(".mode-btn"));

  var activeFilter = "all";
  var selectedId = SAMPLES[0].id;
  var mqMobile = window.matchMedia("(max-width: 860px)");

  function filteredSamples() {
    if (activeFilter === "all") return SAMPLES;
    return SAMPLES.filter(function (item) { return item.layer === activeFilter; });
  }

  function renderInspector(item) {
    inspectorEl.innerHTML = "";
    var meta = LAYER_META[item.layer];

    var top = el("div", "insp-top");
    top.appendChild(el("span", "layer-chip " + meta.cls, meta.label));
    top.appendChild(el("span", "insp-type mono", item.workType + " · " + item.date));
    inspectorEl.appendChild(top);

    inspectorEl.appendChild(el("h3", "insp-title", item.title));
    var venue = el("p", "insp-venue", item.venue + " · ");
    venue.appendChild(el("code", "", "DOI: " + item.doi));
    inspectorEl.appendChild(venue);

    var scoreRow = el("div", "insp-score-row");
    scoreRow.appendChild(el("span", "mono", "研究匹配分：" + item.score));
    scoreRow.appendChild(el("span", "insp-disclaimer", "匹配分不代表科学质量"));
    inspectorEl.appendChild(scoreRow);

    var qBlock = el("div", "insp-block");
    qBlock.appendChild(el("h4", "", "摘要依据（虚构示意）"));
    qBlock.appendChild(el("blockquote", "insp-quote", item.quote));
    inspectorEl.appendChild(qBlock);

    if (item.agentOverride) {
      var noteBox = el("div", "insp-block insp-note-box");
      var noteHead = el("div", "insp-note-head");
      noteHead.appendChild(el("span", "status-badge status-warn", "! Agent 调整分层"));
      noteHead.appendChild(el("span", "mono note-field", "screening_note"));
      noteBox.appendChild(noteHead);
      var np = el("p", "");
      np.appendChild(el("strong", "", "Jev 建议："));
      np.appendChild(document.createTextNode(item.agentOverride.jevLayer + " → "));
      np.appendChild(el("strong", "", "最终采用："));
      np.appendChild(document.createTextNode(item.agentOverride.finalLayer + "。" + item.agentOverride.note));
      noteBox.appendChild(np);
      inspectorEl.appendChild(noteBox);
    }

    if (item.claimFlag) {
      var flagBox = el("div", "insp-block insp-note-box");
      var flagHead = el("div", "insp-note-head");
      flagHead.appendChild(el("span", "status-badge status-err", "✕ claim-audit 存疑拦截示意"));
      flagHead.appendChild(el("span", "mono note-field", "--audit-claims"));
      flagBox.appendChild(flagHead);
      flagBox.appendChild(el("p", "", item.claimFlag.text));
      inspectorEl.appendChild(flagBox);
    }

    if (item.boundary) {
      var bBlock = el("div", "insp-block");
      bBlock.appendChild(el("h4", "", item.layer === "canonical" ? "引用依据与判据边界" : "可迁移结构与不适用条件"));
      var bGrid = el("div", "insp-boundary-grid");
      var c1 = el("div", "boundary-cell");
      c1.appendChild(el("strong", "", item.layer === "canonical" ? "纳入依据" : "可迁移部分"));
      c1.appendChild(document.createTextNode(item.boundary.transfer));
      var c2 = el("div", "boundary-cell");
      c2.appendChild(el("strong", "", "适用边界"));
      c2.appendChild(document.createTextNode(item.boundary.limit));
      bGrid.appendChild(c1);
      bGrid.appendChild(c2);
      bBlock.appendChild(bGrid);
      inspectorEl.appendChild(bBlock);
    }

    var badgeBlock = el("div", "insp-block");
    badgeBlock.appendChild(el("h4", "", "核验与状态（相互独立）"));
    var badges = el("div", "insp-badges");
    item.badges.forEach(function (b) {
      badges.appendChild(el("span", "status-badge " + b.cls, b.text));
    });
    badgeBlock.appendChild(badges);
    inspectorEl.appendChild(badgeBlock);

    var bibBlock = el("div", "insp-block");
    var bibHead = el("div", "bib-head");
    bibHead.appendChild(el("h4", "", "references.bib（示意）"));
    var bibActions = el("div", "bib-actions");
    bibActions.appendChild(el("span", "mono bib-kind", item.bibKind));
    var copyBib = el("button", "copy-btn", "复制 BibTeX");
    copyBib.type = "button";
    copyBib.addEventListener("click", function () {
      copyText(item.bibtex, copyBib, "复制 BibTeX");
    });
    bibActions.appendChild(copyBib);
    bibHead.appendChild(bibActions);
    bibBlock.appendChild(bibHead);

    var pre = el("pre", "code-box");
    pre.appendChild(el("code", "", item.bibtex));
    bibBlock.appendChild(pre);
    inspectorEl.appendChild(bibBlock);
  }

  function placeInspector(selectedBtn) {
    if (mqMobile.matches && selectedBtn) {
      selectedBtn.insertAdjacentElement("afterend", inspectorEl);
    } else if (slotEl && inspectorEl.parentElement !== slotEl) {
      slotEl.appendChild(inspectorEl);
    }
  }

  function renderWorkbench() {
    if (!listEl || !inspectorEl) return;
    var items = filteredSamples();
    if (!items.some(function (x) { return x.id === selectedId; })) {
      selectedId = items[0].id;
    }

    listEl.innerHTML = "";
    var activeBtn = null;

    items.forEach(function (item) {
      var meta = LAYER_META[item.layer];
      var isSel = item.id === selectedId;
      var btn = el("button", "wb-item " + meta.cls + (isSel ? " is-selected" : ""));
      btn.type = "button";
      btn.setAttribute("aria-pressed", isSel ? "true" : "false");

      var top = el("div", "wb-item-top");
      top.appendChild(el("span", "layer-chip " + meta.cls, meta.label));
      top.appendChild(el("span", "wb-item-score mono", "匹配 " + item.score));
      btn.appendChild(top);

      btn.appendChild(el("div", "wb-item-title", item.title));

      var m = el("div", "wb-item-meta mono");
      m.appendChild(el("span", "", item.bibKind));
      m.appendChild(el("span", "", item.date));
      if (item.agentOverride) m.appendChild(el("span", "", "Agent 改判"));
      if (item.claimFlag) m.appendChild(el("span", "", "audit 存疑"));
      btn.appendChild(m);

      btn.addEventListener("click", function () {
        selectedId = item.id;
        renderWorkbench();
        listEl.querySelector(".is-selected")?.focus({preventScroll:true});
      });

      listEl.appendChild(btn);
      if (isSel) activeBtn = btn;
    });

    var current = items.filter(function (x) { return x.id === selectedId; })[0];
    renderInspector(current);
    placeInspector(activeBtn);

    if (statusEl) {
      var prefix = activeFilter === "all" ? "全部" : LAYER_META[activeFilter].label;
      statusEl.textContent = "当前筛选：" + prefix + "（" + items.length + " 条虚构交互示意）。证据不足时允许缺额，不凑无关论文。";
    }
  }

  function setFilter(layer) {
    activeFilter = layer;
    tabs.forEach(function (t) {
      var active = t.getAttribute("data-filter") === layer;
      t.classList.toggle("is-active", active);
      t.setAttribute("aria-selected", active ? "true" : "false");
    });
    renderWorkbench();
  }

  tabs.forEach(function (tab, idx) {
    tab.addEventListener("click", function () {
      setFilter(tab.getAttribute("data-filter"));
    });
    tab.addEventListener("keydown", function (e) {
      var next = null;
      if (e.key === "ArrowRight") next = tabs[(idx + 1) % tabs.length];
      if (e.key === "ArrowLeft") next = tabs[(idx - 1 + tabs.length) % tabs.length];
      if (next) {
        e.preventDefault();
        next.focus();
        setFilter(next.getAttribute("data-filter"));
      }
    });
  });

  modeBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var mode = btn.getAttribute("data-mode");
      modeBtns.forEach(function (b) {
        var on = b === btn;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      if (bannerEl) bannerEl.hidden = mode !== "basic";
    });
  });

  /* Hero specimen quick jump */
  Array.prototype.slice.call(document.querySelectorAll("[data-jump-layer]")).forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = btn.getAttribute("data-jump-layer");
      setFilter(target);
      var wb = document.getElementById("workbench");
      if (wb) wb.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    });
  });

  /* Provider .env switcher */
  var providerRows = Array.prototype.slice.call(document.querySelectorAll(".provider-row"));
  var envCaption = document.getElementById("env-caption");
  var envSnippet = document.getElementById("env-snippet");
  function selectProvider(key) {
    var info = PROVIDERS[key];
    if (!info) return;
    providerRows.forEach(function (r) {
      r.classList.toggle("is-selected", r.getAttribute("data-provider") === key); r.setAttribute("aria-current",String(r.dataset.provider===key));
    });
    if (envCaption) envCaption.textContent = info.caption;
    if (envSnippet) envSnippet.textContent = info.env;
  }
  selectProvider("openrouter");
  providerRows.forEach(function (row) {
    row.addEventListener("click", function () {
      selectProvider(row.getAttribute("data-provider"));
    });
    row.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectProvider(row.getAttribute("data-provider"));
      }
    });
  });

  /* Static copy buttons */
  Array.prototype.slice.call(document.querySelectorAll("[data-copy-target]")).forEach(function (btn) {
    var label = btn.textContent;
    btn.addEventListener("click", function () {
      var target = document.getElementById(btn.getAttribute("data-copy-target"));
      if (target) copyText(target.textContent.trim(), btn, label);
    });
  });

  if (mqMobile.addEventListener) {
    mqMobile.addEventListener("change", renderWorkbench);
  }
  renderWorkbench();
})();
