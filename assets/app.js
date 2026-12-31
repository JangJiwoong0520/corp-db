"use strict";
(() => {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const has = (v) => v !== undefined && v !== null && v !== "";
  const fmt = (v, d = 0) => (has(v) ? Number(v).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: d }) : "");
  const DASH = '<span class="dash">–</span>';
  const num = (v, d = 0) => (has(v) ? `<span class="${v < 0 ? "neg" : ""}">${fmt(v, d)}</span>` : DASH);
  // 억원 → "1.2조" / "3,450억"
  const won = (v) => (!has(v) ? "" : Math.abs(v) >= 10000 ? `${fmt(v / 10000, 1)}조` : `${fmt(v)}억`);
  const date8 = (s) => (s && s.length === 8 ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}` : s || "");
  const MARKET = { Y: "코스피", K: "코스닥", N: "코넥스" };
  const EVN = { CB: "CB", BW: "BW", EB: "EB", RI: "유상증자", TQ: "자사주 취득" };
  const EVC = { CB: "mz", BW: "mz", EB: "mz", RI: "ri", TQ: "tq" };
  const dartLink = (rc) => `https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${encodeURIComponent(rc)}`;
  const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch {} } };
  const mk = (m) => (MARKET[m] ? `<span class="mk ${m}">${MARKET[m]}</span>` : "");
  const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const YEAR_AGO = (() => { const d = new Date(); d.setFullYear(d.getFullYear() - 1); return ymd(d); })();
  const sub = (r) => [r.ind, has(r.age) ? `대표 ${r.age}세` : "", r.reg, r.ld && r.ld >= YEAR_AGO ? `${r.ld.slice(2).replace(/-/g, ".")} 상장` : ""].filter(Boolean).map(esc).join(" · ") +
    (finOn() && r.fk ? `<span class="fin-tags">${esc(finTags(r))}</span>` : "");

  // ── 즐겨찾기: 이 기기 브라우저에만 저장 (저장소·공개 페이지에는 올리지 않음) ──
  const FAV = new Set((() => { try { const v = JSON.parse(store.get("fav") || "[]"); return Array.isArray(v) ? v.map(String) : []; } catch { return []; } })());
  const saveFav = () => store.set("fav", JSON.stringify([...FAV]));
  const starBtn = (c) => `<button class="star" data-fav="${esc(c)}" aria-pressed="${FAV.has(c)}" aria-label="즐겨찾기" title="즐겨찾기">★</button>`;

  let LISTED = [], IPO = [], LOCK = [], META = {};

  // ── 라이트/다크 모드 (기본 라이트, 선택은 이 기기에 저장) ──
  function applyMode(mode) {
    const dark = mode === "dark";
    if (dark) document.documentElement.dataset.theme = "dark"; else delete document.documentElement.dataset.theme;
    $(".mode-ico").textContent = dark ? "☀️" : "🌙";
    $(".mode-txt").textContent = dark ? "라이트 모드" : "다크 모드";
    const meta = document.querySelector('meta[name="theme-color"]'); if (meta) meta.content = dark ? "#0f2a1c" : "#14532d";
  }
  applyMode(store.get("theme") === "dark" ? "dark" : "light");
  $("#mode").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    store.set("theme", next); applyMode(next);
  });

  // ── 탭 ──
  function showTab(name) {
    $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
    $$("main > .tab").forEach((sec) => (sec.hidden = sec.id !== "tab-" + name));
    store.set("tab", name);
    if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  }
  $$(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

  // ── 상장사: 필터 상태 ──
  const F = { q: "", market: "", flags: new Set(), regs: new Set(), secs: new Set(), fins: new Set(), rev: NaN, cash: NaN, cap: NaN };
  // 업종 묶음: 표준산업분류 기준 — DART 업종코드 앞자리 또는 금융위원회 업종명 낱말 (규칙 기반 · 참고용)
  //  [이름, 업종코드 앞자리, 업종명 낱말] — 앞쪽(자주 찾는 업종)에 하나라도 맞으면 그 묶음, 아니면 코드 앞자리로 넓은 업종
  const SEC_THEMES = [
    ["반도체", ["261", "29271"], /반도체/],
    ["디스플레이", ["2621", "29272"], /디스플레이|표시장치/],
    ["이차전지", ["282"], /전지/],
    ["바이오·제약", ["21", "70113"], /의약|약학/],
    ["의료기기", ["271"], /의료용 기기|의료기기|치과용|정형외과|방사선 장치|진단 및 요법/],
    ["화장품", ["20423"], /화장품|화장용품/],
    ["게임", ["5821"], /게임/],
    ["로봇", ["2928"], /로봇/],
    ["조선", ["311"], /선박|보트/],
    ["항공·방산", ["252", "313"], /항공기|항공우주|우주선|무기 및 총포|총포탄/],
    ["엔터·콘텐츠", ["59", "90"], /영화|비디오물|방송 ?프로그램|오디오물|음반|공연|예술|매니저/],
  ];
  const SEC_BROAD = [
    ["전자부품·전자기기", ["26"]], ["기계·장비", ["29", "27"]], ["자동차·부품", ["30"]], ["전기장비", ["28"]],
    ["화학·플라스틱", ["20", "22"]], ["철강·금속", ["24", "25"]], ["비금속·유리", ["23"]],
    ["소프트웨어·IT서비스", ["582", "62", "63"]], ["통신서비스", ["61"]], ["방송·출판·광고", ["60", "58", "713"]],
    ["음식료", ["10", "11", "12"]], ["섬유·의류", ["13", "14", "15"]], ["종이·목재·인쇄", ["16", "17", "18"]],
    ["건설", ["41", "42"]], ["부동산", ["68"]], ["도소매·유통", ["45", "46", "47"]], ["운송·물류", ["49", "50", "51", "52"]],
    ["지주회사", ["64992"]], ["금융", ["64", "65", "66"]], ["에너지·유틸리티", ["05", "06", "07", "08", "19", "35", "36", "37", "38", "39"]],
    ["교육", ["85"]], ["연구개발·전문서비스", ["70", "71", "72", "73", "74", "75"]], ["숙박·음식·여가", ["55", "56", "91"]],
  ];
  function secOf(r) {
    const code = String(r.ind_code || ""), name = /^업종코드/.test(r.ind || "") ? "" : r.ind || "";
    const hit = (cs) => cs.some((c) => code.startsWith(c));
    const t = SEC_THEMES.filter(([, cs, re]) => hit(cs) || (name && re.test(name))).map((x) => x[0]);
    if (t.length) return t;
    const b = SEC_BROAD.find(([, cs]) => hit(cs));
    return [b ? b[0] : "기타"];
  }
  // 금융상품 (공시 주석에서 찾은 보유 내역): fk = {종류: [억원, 기준일]}
  const FIN_KINDS = ["ELS", "ELB", "DLS", "DLB", "발행어음", "IMA", "RP", "MMF", "MMW", "CMA", "랩", "신탁"];
  const FIN_MAIN = ["ELS", "ELB", "DLS", "DLB", "발행어음", "IMA"];
  const finSel = () => (F.fins.size ? [...F.fins] : FIN_KINDS);
  const finSum = (r) => { if (!r.fk) return null; const v = finSel().reduce((a, k) => a + (r.fk[k] ? r.fk[k][0] : 0), 0); return v > 0 ? Math.round(v * 10) / 10 : null; };
  const eokTxt = (v) => (v >= 1 ? `${fmt(v, v < 100 ? 1 : 0)}억` : `${fmt(v, 2)}억`);
  const finOn = () => F.fins.size > 0 || sortKey === "fin";
  const finTags = (r) => (r.fk ? finSel().filter((k) => r.fk[k]).map((k) => `${k} ${eokTxt(r.fk[k][0])}`).join(" · ") : "");
  const FLAG = {
    mz: (r) => !!r.mz, ri: (r) => !!r.ri, tq: (r) => !!r.tq,
    age: (r) => r.age >= 60, bond: (r) => r.bond > 0, chg: (r) => r.chg > 0,
    fav: (r) => FAV.has(r.c), nofund: (r) => !r.mz && !r.ri, new1y: (r) => !!r.ld && r.ld >= YEAR_AGO,
  };
  const EXCL = { nofund: ["mz", "ri"], mz: ["nofund"], ri: ["nofund"] };  // 함께 켜면 0곳이 되는 조합
  const toggleFlag = (f) => { if (F.flags.has(f)) { F.flags.delete(f); return; } F.flags.add(f); (EXCL[f] || []).forEach((x) => F.flags.delete(x)); };
  const KPIS = [
    { f: null, t: "상장사", s: "코스피·코스닥·코넥스" },
    { f: "mz", t: "메자닌 발행", s: "최근 3년 CB·BW·EB" },
    { f: "ri", t: "유상증자", s: "최근 3년 결정" },
    { f: "tq", t: "자사주 취득", s: "최근 1년 결정" },
    { f: "age", t: "대표 60세 이상", s: "사업보고서 임원 현황" },
  ];
  function renderKpis() {
    $("#kpis").innerHTML = KPIS.map((k) => {
      const n = k.f ? LISTED.filter(FLAG[k.f]).length : LISTED.length;
      const on = k.f ? F.flags.has(k.f) : F.flags.size === 0 && !F.q && !F.market;
      return `<button class="kpi" data-f="${k.f || ""}" aria-pressed="${on}"><span class="t">${k.t}</span><b>${fmt(n)}<small>곳</small></b><span class="s">${k.s}</span></button>`;
    }).join("");
  }
  $("#kpis").addEventListener("click", (e) => {
    const b = e.target.closest(".kpi"); if (!b) return;
    const f = b.dataset.f;
    if (!f) { resetFilters(); return; }
    toggleFlag(f);
    syncChips(); page = 1; renderListed();
  });

  function syncChips() {
    $$("#chips button[data-f]").forEach((b) => b.setAttribute("aria-pressed", String(F.flags.has(b.dataset.f))));
    $$("#f-market button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === F.market)));
    $("#fav-n").textContent = FAV.size ? fmt(FAV.size) : "";
    const regs = [...F.regs];
    $("#f-reg-v").textContent = !regs.length ? "전체" : regs.length <= 3 ? regs.join("·") : `${regs.length}곳`;
    $("#f-reg").classList.toggle("on", regs.length > 0);
    $$("#f-reg-pop button[data-reg]").forEach((b) => b.setAttribute("aria-pressed", String(F.regs.has(b.dataset.reg))));
    const secs = [...F.secs];
    $("#f-sec-v").textContent = !secs.length ? "전체" : secs.length <= 2 ? secs.join("·") : `${secs.length}개`;
    $("#f-sec").classList.toggle("on", secs.length > 0);
    $$("#f-sec-pop button[data-sec]").forEach((b) => b.setAttribute("aria-pressed", String(F.secs.has(b.dataset.sec))));
    const fins = [...F.fins];
    $("#f-fin-v").textContent = !fins.length ? "전체" : fins.length <= 3 ? fins.join("·") : `${fins.length}종`;
    $("#f-fin").classList.toggle("on", fins.length > 0);
    $$("#f-fin-pop button[data-fin]").forEach((b) => b.setAttribute("aria-pressed", String(F.fins.has(b.dataset.fin))));
  }
  // 금융상품: 종류 여러 개 고르기 (고른 종류 중 하나라도 공시에 보유 금액이 있으면)
  function renderFins() {
    const cnt = {}; LISTED.forEach((r) => Object.keys(r.fk || {}).forEach((k) => (cnt[k] = (cnt[k] || 0) + 1)));
    const area = (META.fin_regions || []).join("·");
    $("#f-fin-pop").innerHTML = `<div class="dd-row"><button data-fall="1">전체</button><button data-fmain="1">파생결합·발행어음·IMA <small>ELS·ELB·DLS·DLB</small></button><button class="dd-done" data-close="1">완료</button></div>` +
      FIN_KINDS.map((k) => `<button data-fin="${esc(k)}" aria-pressed="false">${esc(k)}<small>${fmt(cnt[k] || 0)}</small></button>`).join("") +
      `<p class="dd-note">${area ? esc(area) + " 상장사(금융업·스팩 제외)의 " : ""}최근 정기보고서·사업보고서 주석 기준</p>`;
  }
  $("#f-fin-pop").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.close) { $("#f-fin").removeAttribute("open"); return; }
    if (b.dataset.fall) F.fins.clear();
    else if (b.dataset.fmain) { const all = FIN_MAIN.every((k) => F.fins.has(k)) && F.fins.size === FIN_MAIN.length; F.fins = new Set(all ? [] : FIN_MAIN); }
    else F.fins.has(b.dataset.fin) ? F.fins.delete(b.dataset.fin) : F.fins.add(b.dataset.fin);
    syncChips(); page = 1; renderListed();
  });
  // 지역: 여러 곳 함께 고르기 (서울·경기 등)
  const CAPITAL = ["서울", "경기", "인천"];
  function renderRegions() {
    const cnt = {}; LISTED.forEach((r) => { if (r.reg) cnt[r.reg] = (cnt[r.reg] || 0) + 1; });
    const order = [...CAPITAL, ...Object.keys(cnt).filter((k) => !CAPITAL.includes(k) && k !== "해외").sort((a, b) => cnt[b] - cnt[a]), "해외"].filter((k) => cnt[k]);
    $("#f-reg-pop").innerHTML = `<div class="dd-row"><button data-all="1">전체</button><button data-cap="1">수도권 <small>서울·경기·인천</small></button><button class="dd-done" data-close="1">완료</button></div>` +
      order.map((k) => `<button data-reg="${esc(k)}" aria-pressed="false">${esc(k)}<small>${fmt(cnt[k])}</small></button>`).join("");
  }
  $("#f-reg-pop").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.close) { $("#f-reg").removeAttribute("open"); return; }
    if (b.dataset.all) F.regs.clear();
    else if (b.dataset.cap) { const all = CAPITAL.every((k) => F.regs.has(k)) && F.regs.size === CAPITAL.length; F.regs = new Set(all ? [] : CAPITAL); }
    else F.regs.has(b.dataset.reg) ? F.regs.delete(b.dataset.reg) : F.regs.add(b.dataset.reg);
    syncChips(); page = 1; renderListed();
  });
  // 업종: 여러 개 함께 고르기 (고른 묶음 중 하나라도 해당하면)
  function renderSecs() {
    const cnt = {}; LISTED.forEach((r) => r._sec.forEach((k) => (cnt[k] = (cnt[k] || 0) + 1)));
    const btn = (k) => `<button data-sec="${esc(k)}" aria-pressed="false">${esc(k)}<small>${fmt(cnt[k])}</small></button>`;
    const broad = [...SEC_BROAD.map((x) => x[0]), "기타"].filter((k) => cnt[k]).sort((a, b) => cnt[b] - cnt[a]);
    $("#f-sec-pop").innerHTML = `<div class="dd-row"><button data-all="1">전체</button><button class="dd-done" data-close="1">완료</button></div>` +
      `<p class="dd-h">자주 찾는 업종</p>` + SEC_THEMES.map((x) => x[0]).filter((k) => cnt[k]).map(btn).join("") +
      `<p class="dd-h">그 밖의 업종</p>` + broad.map(btn).join("") +
      `<p class="dd-note">표준산업분류(DART 업종코드·금융위원회 업종명) 기준으로 묶은 참고용 분류입니다. 회사가 등록한 업종 기준이라 소재·부품 회사는 화학·금속 등으로 분류돼 빠질 수 있습니다(예: 이차전지 소재).</p>`;
  }
  $("#f-sec-pop").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.close) { $("#f-sec").removeAttribute("open"); return; }
    if (b.dataset.all) F.secs.clear();
    else F.secs.has(b.dataset.sec) ? F.secs.delete(b.dataset.sec) : F.secs.add(b.dataset.sec);
    syncChips(); page = 1; renderListed();
  });
  // 휴대폰: 가로로 넘기는 필터 줄 안에 두면 아이폰 Safari에서 목록이 잘려 안 보임 → 열 때 body로 옮겨 화면 아래 판으로 띄움
  const PHONE = matchMedia("(max-width: 760px)");
  const popOf = (d) => $(`#${d.id}-pop`);
  $$("details.dd").forEach((d) => {
    const pop = popOf(d);
    d.addEventListener("toggle", () => {
      if (d.open && PHONE.matches) { document.body.appendChild(pop); document.body.classList.add("dd-sheet-open"); }
      else if (!d.open && pop.parentNode !== d) d.appendChild(pop);
      if (!$$("details.dd[open]").length) document.body.classList.remove("dd-sheet-open");
    });
  });
  document.addEventListener("click", (e) => { $$("details.dd[open]").forEach((d) => { if (!d.contains(e.target) && !popOf(d).contains(e.target)) d.removeAttribute("open"); }); });
  function resetFilters() {
    F.q = ""; F.market = ""; F.flags.clear(); F.regs.clear(); F.secs.clear(); F.fins.clear(); F.rev = NaN; F.cash = NaN; F.cap = NaN;
    $("#q").value = ""; $("#f-rev").value = ""; $("#f-cash").value = ""; $("#f-cap").value = "";
    syncChips(); page = 1; renderListed();
  }
  $("#chips").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-f]"); if (!b) return;
    toggleFlag(b.dataset.f);
    syncChips(); page = 1; renderListed();
  });
  $("#f-market").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    F.market = b.dataset.v; syncChips(); page = 1; renderListed();
  });
  $("#q").addEventListener("input", (e) => {
    F.q = e.target.value.trim().toLowerCase(); page = 1; renderListed();
    if (F.q && !BIZ_DATA) loadBiz().then(() => { if (F.q) renderListed(); });  // 제품·사업 개요로도 찾기 (처음 입력할 때 받음)
  });
  $("#f-rev").addEventListener("input", (e) => { F.rev = parseFloat(e.target.value); page = 1; renderListed(); });
  $("#f-cash").addEventListener("input", (e) => { F.cash = parseFloat(e.target.value); page = 1; renderListed(); });
  $("#f-cap").addEventListener("input", (e) => { F.cap = parseFloat(e.target.value); page = 1; renderListed(); });
  $("#f-reset").addEventListener("click", resetFilters);

  function filtered() {
    return LISTED.filter((r) => {
      if (F.q && ![r.n, r.s, r.ind, r.ceo, r.mh, r._sec.join(" "), bizText(r.c)].some((x) => String(x || "").toLowerCase().includes(F.q))) return false;
      if (F.market && r.m !== F.market) return false;
      if (F.regs.size && !F.regs.has(r.reg)) return false;
      if (F.secs.size && !r._sec.some((k) => F.secs.has(k))) return false;
      if (F.fins.size && !(r.fk && [...F.fins].some((k) => r.fk[k]))) return false;
      if (!isNaN(F.rev) && !(r.rev >= F.rev)) return false;
      if (!isNaN(F.cash) && !(r.cash >= F.cash)) return false;
      if (!isNaN(F.cap) && !(r.cap >= F.cap)) return false;
      for (const f of F.flags) if (!FLAG[f](r)) return false;
      return true;
    });
  }

  // ── 상장사: 표·카드 ──
  const SORTV = {
    n: (r) => r.n, cap: (r) => r.cap, rev: (r) => r.rev, op: (r) => r.op, cash: (r) => r.cash, dr: (r) => r.dr, mhr: (r) => r.mhr,
    tsr: (r) => r.tsr, age: (r) => r.age, bond: (r) => r.bond, mz: (r) => (r.mz ? r.mz[0] : null), ld: (r) => r.ld, fin: finSum,
  };
  const COLS = [
    { k: "n", t: "회사", cls: "l co" },
    { k: "cap", t: "시총", u: "억원" },
    { k: "rev", t: "매출", u: "억원" },
    { k: "op", t: "영업이익", u: "억원 · 이익률" },
    { k: "cash", t: "현금성자산", u: "억원" },
    { k: "dr", t: "부채비율", u: "%" },
    { k: "mhr", t: "최대주주+특관", u: "%", cls: "l" },
    { k: "tsr", t: "자사주", u: "%" },
    { k: "mz", t: "자금조달·주주환원", cls: "l", u: "건·금액" },
    { k: "bond", t: "회사채 잔액", u: "억원" },
  ];
  let sortKey = store.get("sort3") || "cap", sortAsc = store.get("asc3") === "1", page = 1;
  const PER = 40;
  $("#sort").value = sortKey;

  function pills(r) {
    const p = [];
    if (r.mz) p.push(`<span class="pill mz">메자닌 ${r.mz[0]}건${r.mz[1] ? " · " + won(r.mz[1]) : ""}</span>`);
    if (r.ri) p.push(`<span class="pill ri">유증 ${r.ri[0]}건${r.ri[1] ? " · " + won(r.ri[1]) : ""}</span>`);
    if (r.tq) p.push(`<span class="pill tq">자사주 ${r.tq[0]}건${r.tq[1] ? " · " + won(r.tq[1]) : ""}</span>`);
    return p.length ? `<div class="pills">${p.join("")}</div>` : DASH;
  }
  const barCell = (v) => (has(v) ? `<span class="bar"><i style="--w:${Math.max(0, Math.min(100, v))}%"></i>${fmt(v, 1)}</span>` : DASH);

  function rowHtml(r) {
    return `<tr data-c="${esc(r.c)}">
      <td class="l co">${starBtn(r.c)}<span class="nm">${esc(r.n)} ${mk(r.m)}</span><span class="sub">${sub(r) || "&nbsp;"}</span></td>
      <td class="capc">${num(r.cap)}</td>
      <td>${num(r.rev)}</td>
      <td>${num(r.op)}${has(r.opm) ? `<span class="cell-sub">${fmt(r.opm, 1)}%</span>` : ""}</td>
      <td>${num(r.cash)}</td>
      <td>${num(r.dr)}</td>
      <td class="l">${barCell(r.mhr)}</td>
      <td>${num(r.tsr, 1)}</td>
      <td class="l">${pills(r)}</td>
      <td>${num(r.bond)}</td></tr>`;
  }
  function cardHtml(r) {
    const m = (label, v) => `<div class="metric"><span>${label}</span><b>${v}</b></div>`;
    return `<div class="cw"><button class="card" data-c="${esc(r.c)}">
      <div class="top"><div><div class="nm">${esc(r.n)}</div><div class="sub">${sub(r)}</div></div>${mk(r.m)}</div>
      <div class="metrics">${m("시총", has(r.cap) ? won(r.cap) : "–")}${m("매출", has(r.rev) ? won(r.rev) : "–")}${m("영업이익", has(r.op) ? won(r.op) : "–")}${m("현금성자산", has(r.cash) ? won(r.cash) : "–")}</div>
      ${r.mz || r.ri || r.tq ? pills(r) : ""}</button>${starBtn(r.c)}</div>`;
  }

  function renderListed() {
    const get = SORTV[sortKey] || SORTV.rev;
    const rows = filtered().sort((a, b) => {
      const x = get(a), y = get(b);
      if (!has(x) && !has(y)) return 0; if (!has(x)) return 1; if (!has(y)) return -1;
      const c = typeof x === "string" ? x.localeCompare(y, "ko") : x - y;
      return sortAsc ? c : -c;
    });
    const pages = Math.max(1, Math.ceil(rows.length / PER));
    page = Math.min(page, pages);
    const slice = rows.slice((page - 1) * PER, page * PER);
    $("#count").innerHTML = `${fmt(rows.length)}곳 · 회사를 누르면 상세 정보` +
      (sortKey !== DEFAULT_SORT || sortAsc ? ` · <button class="linkbtn" id="sort-reset">정렬 해제</button>` : "") +
      (F.flags.has("fav") ? ` · ★ 즐겨찾기는 이 기기(브라우저)에만 저장됩니다 · <button class="linkbtn" id="fav-share">다른 기기로 옮기기</button>` : "") +
      (F.flags.has("new1y") ? " · 상장일: 금융위원회 기업기본정보(없으면 공모 공시). 코스닥→코스피 이전상장 회사는 2026-12 이전 이전상장이면 이전상장일로 나옵니다" : "") +
      (finOn() ? ` · 금융상품: ${esc((META.fin_regions || []).join("·"))} 상장사 공시 주석에서 자동으로 찾은 금액(기준일은 회사마다 다름, 근거는 회사 상세)${META.fin_left ? ` · 아직 읽는 중 ${fmt(META.fin_target - META.fin_left)}/${fmt(META.fin_target)}곳` : ""}` : "") +
      ` · <button class="linkbtn" id="csv">CSV 내려받기</button>`;
    $("#t-listed thead").innerHTML = "<tr>" + COLS.map((c) => `<th class="${c.cls || ""} ${c.k === sortKey ? "sorted" + (sortAsc ? " asc" : "") : ""}" data-k="${c.k}">${c.t}${c.u ? `<span class="u">${c.u}</span>` : ""}</th>`).join("") + "</tr>";
    $("#t-listed tbody").innerHTML = slice.map(rowHtml).join("") || `<tr><td class="l" colspan="9">조건에 맞는 회사가 없습니다</td></tr>`;
    $("#c-listed").innerHTML = slice.map(cardHtml).join("") || `<p class="note">조건에 맞는 회사가 없습니다</p>`;
    const btn = (p, label = p) => `<button data-p="${p}" ${p === page ? 'aria-current="true"' : ""}>${label}</button>`;
    let pg = "";
    if (pages > 1) {
      const lo = Math.max(1, page - 2), hi = Math.min(pages, page + 2);
      if (lo > 1) pg += btn(1, "«");
      for (let p = lo; p <= hi; p++) pg += btn(p);
      if (hi < pages) pg += btn(pages, "»");
    }
    $("#pager").innerHTML = pg;
    renderKpis();
  }
  const DEFAULT_SORT = "cap";
  function setSort(k, toggle) {
    const firstAsc = k === "n";
    if (toggle && k === sortKey && k !== DEFAULT_SORT) {
      // 같은 머리글을 다시 누르면: 처음 방향 → 반대 방향 → 기본 정렬(시총 큰 순)
      if (sortAsc === firstAsc) sortAsc = !firstAsc; else { sortKey = DEFAULT_SORT; sortAsc = false; }
    } else if (toggle && k === sortKey) {
      sortAsc = !sortAsc;
    } else { sortKey = k; sortAsc = firstAsc; }
    if ([...$("#sort").options].some((o) => o.value === sortKey)) $("#sort").value = sortKey;
    store.set("sort3", sortKey); store.set("asc3", sortAsc ? "1" : "0");
    page = 1; renderListed();
  }
  $("#t-listed thead").addEventListener("click", (e) => { const k = e.target.closest("th")?.dataset.k; if (k && SORTV[k]) setSort(k, true); });
  $("#sort").addEventListener("change", (e) => setSort(e.target.value, false));
  $("#count").addEventListener("click", (e) => { if (e.target.id === "sort-reset") setSort(DEFAULT_SORT, false); if (e.target.id === "fav-share") shareFav(); if (e.target.id === "csv") downloadCsv(); });
  // 지금 보이는 목록(필터·정렬 그대로)을 CSV로 — 엑셀에서 한글이 깨지지 않게 BOM 포함
  function downloadCsv() {
    const get = SORTV[sortKey] || SORTV.cap;
    const rows = filtered().sort((a, b) => { const x = get(a), y = get(b); if (!has(x) && !has(y)) return 0; if (!has(x)) return 1; if (!has(y)) return -1; const c = typeof x === "string" ? x.localeCompare(y, "ko") : x - y; return sortAsc ? c : -c; });
    const cols = [["회사", (r) => r.n], ["종목코드", (r) => r.s], ["시장", (r) => MARKET[r.m] || r.m], ["지역", (r) => r.reg], ["업종 묶음", (r) => r._sec.join("·")], ["업종(표준산업분류)", (r) => r.ind], ["대표", (r) => r.ceo],
      ["시총(억원)", (r) => r.cap], ["매출(억원)", (r) => r.rev], ["영업이익(억원)", (r) => r.op], ["현금성자산(억원)", (r) => r.cash], ["부채비율(%)", (r) => r.dr],
      ["최대주주+특관(%)", (r) => r.mhr], ["상장일", (r) => r.ld], ["메자닌 3년(건)", (r) => (r.mz ? r.mz[0] : "")], ["유상증자 3년(건)", (r) => (r.ri ? r.ri[0] : "")],
      ["금융상품(공시 주석)", (r) => Object.entries(r.fk || {}).map(([k, [v, d]]) => `${k} ${v}억(${d || ""})`).join("; ")], ["DART 고유번호", (r) => r.c]];
    const cell = (v) => { const t = String(v ?? ""); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
    const csv = "\ufeff" + [cols.map((c) => c[0]).join(","), ...rows.map((r) => cols.map((c) => cell(c[1](r))).join(","))].join("\r\n") +
      `\r\n\r\n"출처: DART 공시, 시총 ${META.cap_date || ""} 종가(금융위원회 주식시세정보) · 공시 정리 · 투자 권유 아님"`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    a.download = `corp-db_listed_${ymd(new Date())}.csv`;  // 한글 파일 이름은 일부 브라우저에서 "download"로 바뀜
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  // 다른 기기로 옮기기: 즐겨찾기 고유번호를 붙인 링크 → 그 기기에서 열면 추가
  async function shareFav() {
    if (!FAV.size) { alert("즐겨찾기한 회사가 없습니다"); return; }
    const url = `${location.origin}${location.pathname}#fav=${[...FAV].join(".")}`;
    try { await navigator.clipboard.writeText(url); alert(`링크를 복사했습니다 (${fmt(FAV.size)}곳).\n다른 기기(아이패드·휴대폰)에서 이 링크를 열면 즐겨찾기가 추가됩니다.`); }
    catch { prompt("아래 링크를 복사해 다른 기기에서 여세요", url); }
  }
  function onStar(btn) {
    const c = btn.dataset.fav; FAV.has(c) ? FAV.delete(c) : FAV.add(c); saveFav();
    $$(`[data-fav="${CSS.escape(c)}"]`).forEach((b) => b.setAttribute("aria-pressed", String(FAV.has(c))));
    if (F.flags.has("fav")) renderListed(); else syncChips();
  }
  $("#pager").addEventListener("click", (e) => { const p = e.target.closest("button")?.dataset.p; if (p) { page = +p; renderListed(); $("#count").scrollIntoView({ block: "start", behavior: "smooth" }); } });
  const openFromEvent = (e) => { const st = e.target.closest(".star"); if (st) { onStar(st); return; } const c = e.target.closest("[data-c]")?.dataset.c; if (c) openCompany(c); };
  $("#t-listed tbody").addEventListener("click", openFromEvent);
  $("#c-listed").addEventListener("click", openFromEvent);

  // ── 상세 창 ──
  const kv = (pairs) => {
    const items = pairs.filter(([, v]) => has(v));
    return items.length ? `<div class="panel"><dl class="kv">${items.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl></div>` : '<p class="note">자료 없음</p>';
  };
  const sec = (no, title, body) => `<h2 class="sec"><span>${no}</span>${title}</h2>${body}`;
  function openSheet(html) { $("#sheet-content").innerHTML = html; $("#sheet").hidden = false; $(".sheet-body").scrollTop = 0; }
  const closeSheet = () => ($("#sheet").hidden = true);
  $("#sheet-content").addEventListener("click", (e) => { const b = e.target.closest(".star-btn"); if (b) onStar(b); });
  $("#sheet-close").addEventListener("click", closeSheet);
  $("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

  function openCompany(c) {
    const r = LISTED.find((x) => x.c === c); if (!r) return;
    const pct = (v, d = 1) => (has(v) ? `${fmt(v, d)}%` : "");
    const tile = (t, v, s) => `<div class="kpi"><span class="t">${t}</span><b>${v || "–"}</b><span class="s">${s || ""}</span></div>`;
    const ev = (r.evl || []).map((e) => `<li class="${EVC[e[1]] || ""}"><span class="when">${date8(e[0])}</span><strong>${EVN[e[1]] || e[1]}</strong>${e[3] ? `<span>${won(e[3])}</span>` : ""}<a href="${dartLink(e[2])}" target="_blank" rel="noopener">원문 ↗</a></li>`).join("");
    openSheet(`
      <div class="sh-head"><p class="eyebrow">${esc(MARKET[r.m] || "")} · ${esc(r.s)}</p><h2>${esc(r.n)}</h2>
        <div class="sub">${sub(r)}</div>
        <div class="sh-links"><button class="star-btn" data-fav="${esc(r.c)}" aria-pressed="${FAV.has(r.c)}">★ 즐겨찾기</button><a href="https://finance.naver.com/item/main.naver?code=${encodeURIComponent(r.s)}" target="_blank" rel="noopener">시세 보기 ↗</a>
        ${r.lr ? `<a href="${dartLink(r.lr[2])}" target="_blank" rel="noopener">최근 정기보고서 ↗</a>` : ""}${contactLinks(r)}</div></div>
      <div class="sh-body">
        ${sec("01", "하는 일 <small>사업보고서 발췌</small>", `<div id="biz-sec" data-c="${esc(r.c)}"><p class="note">불러오는 중…</p></div>`)}
        <div class="sh-kpis">${tile("시가총액", won(r.cap), META.cap_date ? `${date8(META.cap_date)} 종가 기준` : "")}${tile("매출", won(r.rev), esc(r.fyl || (r.fy ? `${r.fy} 사업보고서` : "")))}${tile("영업이익", won(r.op), has(r.opm) ? `이익률 ${fmt(r.opm, 1)}%` : "")}${tile("현금성자산", won(r.cash), "연결 우선")}${tile("최대주주+특관", pct(r.mhr), esc(r.mh || ""))}${tile("부채비율", pct(r.dr, 0), "")}</div>
        ${sec("02", "기본 정보", kv([["대표", esc(r.ceo)], ["대표 나이", has(r.age) ? `${r.age}세` : ""], ["업종", `${esc(r.ind)}${r.ind_code && !/^업종코드/.test(r.ind || "") ? ` <small>(코드 ${esc(r.ind_code)})</small>` : ""}`], ["업종 묶음", `${esc(r._sec.join(" · "))} <small>표준산업분류 기준 · 참고용</small>`], ["지역", esc(r.reg)], ["상장일", r.lds ? `${r.ld} <small>(코스닥 ${r.lds.K} → 코스피 ${r.lds.Y})</small>` : r.ld || ""], ["설립일", date8(r.est)], ["결산월", r.acc ? `${r.acc}월` : ""], ["감사인", esc(r.aud)], ["감사의견", esc(r.audop)], ...contactKv(r)]))}
        ${sec("03", `재무 <small>${esc(r.fyl || (r.fy ? r.fy + " 사업보고서" : "자료 없음"))} · 억원</small>`, kv([["매출", fmt(r.rev)], ["영업이익", fmt(r.op)], ["당기순이익", fmt(r.ni)], ["자산총계", fmt(r.ta)], ["부채총계", fmt(r.tl)], ["자본총계", fmt(r.te)], ["부채비율", pct(r.dr, 0)], ["현금성자산", fmt(r.cash)], ["회사채 미상환", fmt(r.bond)]]))}
        ${sec("04", `주주·자본${r.perl ? ` <small>${esc(r.perl)}</small>` : ""}`, kv([["최대주주", esc(r.mh)], ["최대주주+특관 지분", pct(r.mhr, 2)], ["최대주주 변동", has(r.chg) ? `${r.chg}건 (해당 사업연도)` : ""], ["발행주식수", has(r.sh) ? `${fmt(r.sh)}주` : ""], ["자기주식 비율", pct(r.tsr, 2)], ["현금배당성향", pct(r.pay)]]))}
        ${sec("05", "임직원", kv([["직원 수", has(r.emp) ? `${fmt(r.emp)}명` : ""], ["1인 평균 급여", has(r.sal) ? `${fmt(r.sal)}백만원` : ""], ["평균 근속", has(r.ten) ? `${fmt(r.ten, 1)}년` : ""]]))}
        ${r.lr ? `<p class="note">최근 정기보고서: ${date8(r.lr[0])} · ${esc(r.lr[1])}</p>` : ""}
        ${sec("06", "주요사항보고서 <small>최근 3년</small>", ev ? `<div class="panel"><ul class="timeline">${ev}</ul></div>` : '<p class="note">최근 3년 CB·BW·EB·유상증자·자사주 취득 결정 없음</p>')}
        ${(META.fin_regions || []).includes(r.reg) ? sec("07", "보유 금융상품 <small>공시 주석 · 억원</small>", `<div id="fin-sec" data-c="${esc(r.c)}"><p class="note">불러오는 중…</p></div>`) : ""}
      </div>`);
    if ($("#fin-sec")) loadFin().then((all) => { const box = $("#fin-sec"); if (box && box.dataset.c === r.c) box.innerHTML = finHtml(r, all[r.c]); });
    loadBiz().then((all) => { const box = $("#biz-sec"); if (box && box.dataset.c === r.c) box.innerHTML = bizHtml(all[r.c]); });
  }

  // 하는 일: data/biz.json — 사업보고서 「사업의 개요」 문장 발췌·「주요 제품 및 서비스」 매출 비중 (처음 필요할 때 한 번만 받음)
  let BIZ = null, BIZ_DATA = null;
  const loadBiz = () => (BIZ ||= fetch("data/biz.json", { cache: "no-cache" }).then((x) => (x.ok ? x.json() : {})).catch(() => ({})).then((d) => (BIZ_DATA = d)));
  function bizHtml(b) {
    if (!b) return '<p class="note">아직 읽지 않았습니다. 매일 수집 때 사업보고서를 차례로 읽습니다.</p>';
    const link = b.rc ? ` · <a href="${dartLink(b.rc)}" target="_blank" rel="noopener">원문 ↗</a>` : "";
    if (!b.t && !(b.p && b.p.length)) return `<p class="note">사업보고서에서 「사업의 개요」를 찾지 못했습니다${link}</p>`;
    const prods = (b.p || []).map(([n, v]) => `<span class="biz-p">${esc(n)} <b>${fmt(v, 1)}%</b></span>`).join("");
    return (b.t ? `<blockquote class="biz-t">${esc(b.t)}</blockquote>` : "") +
      (prods ? `<div class="biz-ps"><span class="lbl">주요 제품·서비스 <small>매출 비중</small></span>${prods}</div>` : "") +
      `<p class="note">${esc(b.rp || "사업보고서")}의 「사업의 개요」·「주요 제품 및 서비스」에서 공시 문장을 그대로 옮겼습니다(요약·해석 아님)${link}</p>`;
  }
  const bizText = (c) => { const b = BIZ_DATA && BIZ_DATA[c]; return b ? `${b.t || ""} ${(b.p || []).map((x) => x[0]).join(" ")}` : ""; };

  // 보유 금융상품: data/fin.json (회사별 보고서 목록) — 처음 열 때 한 번만 받음
  let FIN = null;
  const loadFin = () => (FIN ||= fetch("data/fin.json", { cache: "no-cache" }).then((x) => (x.ok ? x.json() : {})).catch(() => ({})));
  const FIN_NOTE = "공시 주석의 표에서 상품 이름이 적힌 행만 자동으로 읽은 값입니다(규칙 기반). 같은 상품이 여러 표(연결·별도·공정가치 서열 등)에 나오면 가장 큰 값을 보여 줍니다. " +
    "증권·보험·캐피탈 등 금융업을 함께 하는 그룹은 자회사 영업 자산이 섞이지 않도록 별도 주석과 미사용자금 운용내역만 읽고, 퇴직연금 사외적립자산·특수관계자 거래는 넣지 않습니다. " +
    "'단기금융상품'처럼 합쳐 적은 회사는 나오지 않고, 이자·수익률은 공시에 거의 없습니다. 보고서 기준일 잔액이므로 지금 보유 여부는 원문·회사에 확인하세요. IMA는 2025년 말 출시 상품이라 2026년 보고서부터 나옵니다.";
  function finHtml(r, reps) {
    if (!reps || !reps.length) {
      return `<p class="note">${r.fs ? "최근 정기보고서·사업보고서 주석에서 ELS·ELB·발행어음·RP·MMF 등 상품 이름이 적힌 보유 내역을 찾지 못했습니다(합쳐 적었을 수 있음)." : "아직 읽지 않았습니다. 매일 수집 때 차례로 읽습니다."}</p>`;
    }
    const v = (x) => (has(x) ? eokTxt(x) : DASH);
    return reps.map((x) => {
      const kinds = FIN_KINDS.filter((k) => x.it && x.it[k]);
      const body = kinds.map((k) => {
        const it = x.it[k];
        const ev = (it.rows || []).map(([lb, c, p]) => `<li>${esc(lb)} <span class="nw">${v(c)} / ${v(p)}</span></li>`).join("");
        return `<tr><td class="l nw"><b>${esc(k)}</b>${it.brokers && it.brokers.length ? `<span class="sub">${esc(it.brokers.join(", "))}</span>` : ""}</td><td class="nw">${v(it.cur)}</td><td class="nw">${v(it.prior)}</td>
          <td class="l"><span class="sub">${it.basis ? `<b>${esc(it.basis)}</b> · ` : ""}${esc(it.title.length > 80 ? "…" + it.title.slice(-80) : it.title)}</span><ul class="fin-ev">${ev}</ul></td></tr>`;
      }).join("");
      const mn = Object.entries(x.mn || {}).map(([k, t]) => `<li><b>${esc(k)}</b> 본문 언급(금액 없음): …${esc(t)}…</li>`).join("");
      return `<div class="panel lk-panel fin-rep"><p class="fin-head"><b>${esc(x.base || "")} 기준</b> · ${esc(x.nm || "")} <a href="${dartLink(x.rc)}" target="_blank" rel="noopener">원문 ↗</a></p>
        ${body ? `<table class="lk"><thead><tr><th class="l">상품</th><th>당기(말)</th><th>전기(말)</th><th class="l">근거 <span class="u">표 제목 · 행 (당기 / 전기)</span></th></tr></thead><tbody>${body}</tbody></table>` : ""}
        ${mn ? `<ul class="fin-mn">${mn}</ul>` : ""}</div>`;
    }).join("") + `<p class="note">${FIN_NOTE}</p>`;
  }

  // ── 공모 ──
  const STAGES = ["증권신고서", "수요예측", "청약예정", "청약중", "납입·상장대기", "상장", "철회"];
  const stageSel = new Set(STAGES.filter((s) => s !== "철회"));
  let calMonth = (() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); })();
  const pad = (n) => String(n).padStart(2, "0");
  const keyOf = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const dayOf = (k) => { const [y, m, d] = k.split("-").map(Number); return new Date(y, m - 1, d); };
  const DOW = ["일", "월", "화", "수", "목", "금", "토"];
  const EVL = { dem: "수요예측", sub: "청약", pay: "납입", lst: "상장", unl: "보호예수 해제" };
  // 주식수 → "88.0만주" / "6,000주"
  const shr = (v) => (!has(v) ? "" : v >= 10000 ? `${fmt(v / 10000, 1)}만주` : `${fmt(v)}주`);
  // 보호예수 해제 예정일별 합계 → [[날짜, 주식수, 구분들]]
  const unlockDays = (r) => {
    const by = {};
    (r.rel || []).forEach(([d, cat, , sh]) => { const x = (by[d] ||= [d, 0, []]); x[1] += sh || 0; if (!x[2].includes(cat)) x[2].push(cat); });
    return Object.values(by).sort((a, b) => a[0].localeCompare(b[0]));
  };
  const nextUnlock = (r) => { const t = keyOf(new Date()); return unlockDays(r).find((x) => x[0] >= t); };
  const md = (k) => (k ? `${k.slice(5, 7)}.${k.slice(8, 10)}` : "");
  // "12.07~08" (같은 달) / "11.30~12.01"
  const rng = (a) => { if (!a || !a.length) return ""; const s = a[0], e = a[a.length - 1]; return s === e ? md(s) : `${md(s)}~${s.slice(0, 7) === e.slice(0, 7) ? e.slice(8, 10) : md(e)}`; };
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");
  const telHref = (t) => `tel:${String(t).replace(/[^0-9+]/g, "")}`;
  // 홈페이지·IR·대표번호 버튼 (DART 기업개황)
  const contactLinks = (r) => [
    safeUrl(r.hm) && `<a href="${esc(safeUrl(r.hm))}" target="_blank" rel="noopener">홈페이지 ↗</a>`,
    safeUrl(r.ir) && `<a href="${esc(safeUrl(r.ir))}" target="_blank" rel="noopener">IR 페이지 ↗</a>`,
    r.tel && `<a href="${esc(telHref(r.tel))}">☎ ${esc(r.tel)}</a>`,
  ].filter(Boolean).join("");
  const contactKv = (r) => [
    ["대표번호", r.tel ? `<a class="lk" href="${esc(telHref(r.tel))}">${esc(r.tel)}</a>` : ""],
    ["홈페이지", safeUrl(r.hm) ? `<a class="lk" href="${esc(safeUrl(r.hm))}" target="_blank" rel="noopener">${esc(r.hm.replace(/^https?:\/\//i, "").replace(/\/$/, ""))}</a>` : ""],
    ["IR 페이지", safeUrl(r.ir) ? `<a class="lk" href="${esc(safeUrl(r.ir))}" target="_blank" rel="noopener">${esc(r.ir.replace(/^https?:\/\//i, "").replace(/\/$/, ""))}</a>` : ""],
  ];

  // ── 회사별 공모 진행 단계 (신고서 → 수요예측 → 청약 → 납입 → 상장) ──
  const STEPS = ["신고서", "수요예측", "청약", "납입", "상장"];
  function stepPos(r) { // [현재 칸, 예정(아직 시작 전)인지]
    const t = keyOf(new Date());
    switch (r.stage) {
      case "증권신고서": return [0, false];
      case "수요예측": return [1, false];
      case "청약예정": return [2, true];
      case "청약중": return [2, false];
      case "납입·상장대기": return r.pymd && r.pymd <= t ? [4, true] : [3, true];
      case "상장": return [4, false];
      default: return [-1, false];
    }
  }
  function stepper(r, big) {
    const [cur, pend] = stepPos(r), off = r.stage === "철회";
    const dates = [md(date8(r.first)), rng(r.dem), rng(r.sbd), md(r.pymd), md(r.lst)];
    const li = STEPS.map((s, i) => {
      const st = off ? "" : i < cur || (i === cur && r.stage === "상장") ? "done" : i === cur ? (pend ? "next" : "cur") : "";
      return `<li class="${st}"><i></i><span>${s}</span>${big ? `<small>${dates[i] || "&nbsp;"}</small>` : ""}</li>`;
    }).join("");
    return `<ol class="steps${big ? " big" : ""}${off ? " off" : ""}" aria-label="공모 진행 단계: ${esc(r.stage)}">${li}</ol>`;
  }

  // ── 공모 탭 거르기: 단계 · 검색 · 스팩 ──
  let ipoQ = "";
  let showSpac = store.get("spac") !== "off";
  const ipoBase = () => {
    const q = ipoQ.trim().toLowerCase();
    return IPO.filter((r) => (showSpac || !r.spac) && (!q || [r.n, r.s, r.ceo, ...(r.lead || [])].some((v) => String(v || "").toLowerCase().includes(q))));
  };

  // 일정 → [시작일, 종료일, 종류, 회사]
  function ipoEvents(rows) {
    const evs = [];
    rows.forEach((r) => {
      const s = r.sbd || [];
      if (r.dem) evs.push([r.dem[0], r.dem[1], "dem", r]);
      if (s.length) evs.push([s[0], s[s.length - 1], "sub", r]);
      if (r.pymd) evs.push([r.pymd, r.pymd, "pay", r]);
      if (r.lst) evs.push([r.lst, r.lst, "lst", r]);
      unlockDays(r).forEach(([d, sh, cats]) => evs.push([d, d, "unl", r, `${shr(sh)} · ${cats.join(", ")}`]));
    });
    return evs;
  }
  function renderIpo() {
    const base = ipoBase();
    const counts = Object.fromEntries(STAGES.map((s) => [s, base.filter((r) => r.stage === s).length]));
    $("#stages").innerHTML = STAGES.map((s, i) => `<li><button data-s="${s}" aria-pressed="${stageSel.has(s)}"><span class="step">STEP ${pad(i + 1)}</span><span class="lab">${s}</span><b>${counts[s]}</b></button></li>`).join("");
    $("#f-spac").setAttribute("aria-pressed", String(showSpac));
    const rows = base.filter((r) => stageSel.has(r.stage));
    const evs = ipoEvents(rows);
    $("#ipo-count").textContent = ipoQ.trim() || !showSpac ? `${fmt(rows.length)}곳 표시 (검색·스팩 조건 적용)` : "";

    const today = keyOf(new Date());
    const until = (() => { const d = new Date(); d.setDate(d.getDate() + 14); return keyOf(d); })();
    const up = evs.filter(([a, b]) => b >= today && a <= until).sort((x, y) => (x[0] < today ? today : x[0]).localeCompare(y[0] < today ? today : y[0]));
    $("#upcoming").innerHTML = up.map(([a, b, t, r, note]) => { const d = dayOf(a);
      const ongoing = a < today ? " ing" : "";
      return `<li data-c="${esc(r.c)}" class="${ongoing}"><span class="d">${a === b ? md(a) : rng([a, b])}<small>${DOW[d.getDay()]}${a === b ? "" : "~" + DOW[dayOf(b).getDay()]}</small></span><span class="tagx ${t}">${EVL[t]}${ongoing ? " 중" : ""}</span><span class="n">${esc(r.n)}${r.spac ? ' <span class="mk">스팩</span>' : ""}</span><span class="x">${t === "unl" ? esc(note) : `${r.price ? fmt(r.price) + "원" : ""}${r.total ? " · " + won(r.total) : ""}`}</span></li>`; }).join("")
      || '<li><span class="empty">앞으로 14일 안에 수요예측·청약·납입·상장·보호예수 해제 일정이 없습니다</span></li>';

    renderCal(evs);
    const tr = (r) => `<tr data-c="${esc(r.c)}"><td class="l co"><span class="nm">${esc(r.n)}${r.spac ? ' <span class="mk">스팩</span>' : ""}</span><span class="sub">${esc((r.lead || []).join(", ")) || "&nbsp;"}</span></td>
      <td class="l stc"><span class="stage s-${esc(r.stage)}">${esc(r.stage)}</span>${stepper(r)}</td><td class="nw">${rng(r.dem) || DASH}</td><td class="nw">${rng(r.sbd) || DASH}</td>
      <td class="lstc">${md(r.lst) || DASH}</td><td class="nw">${(() => { const u = nextUnlock(r); return u ? `${md(u[0])}<span class="sub">${shr(u[1])}</span>` : DASH; })()}</td><td>${num(r.price)}</td><td>${has(r.total) ? won(r.total) : DASH}</td></tr>`;
    $("#t-ipo thead").innerHTML = "<tr><th class='l'>회사 <span class='u'>주관사</span></th><th class='l'>진행 단계</th><th>수요예측</th><th>청약일</th><th>상장일</th><th>다음 보호예수 해제</th><th>공모가<span class='u'>원</span></th><th>공모 규모</th></tr>";
    const none = ipoQ.trim() ? "검색 결과가 없습니다" : "선택한 단계의 회사가 없습니다";
    $("#t-ipo tbody").innerHTML = rows.map(tr).join("") || `<tr><td class="l" colspan="8">${none}</td></tr>`;
    $("#c-ipo").innerHTML = rows.map((r) => `<button class="card" data-c="${esc(r.c)}"><div class="top"><div><div class="nm">${esc(r.n)}${r.spac ? ' <span class="mk">스팩</span>' : ""}</div><div class="sub">${esc((r.lead || []).join(", "))}</div></div><span class="stage s-${esc(r.stage)}">${esc(r.stage)}</span></div>
      ${stepper(r)}
      <div class="metrics ipo-m">${[["수요예측", rng(r.dem) || "–"], ["청약", rng(r.sbd) || "–"], ["상장", md(r.lst) || "–"], ["공모가", r.price ? fmt(r.price) : "–"]].map(([a, b]) => `<div class="metric"><span>${a}</span><b>${b}</b></div>`).join("")}</div>
      ${(() => { const u = nextUnlock(r); return u ? `<div class="unl-line"><span class="tagx unl">보호예수 해제</span>${md(u[0])} · ${shr(u[1])} · ${esc(u[2].join(", "))}</div>` : ""; })()}</button>`).join("")
      || `<p class="note">${none}</p>`;
  }

  // 월간 캘린더: 주(週)마다 한 줄, 이어지는 일정은 한 막대로
  function renderCal(evs) {
    const y = calMonth.getFullYear(), m = calMonth.getMonth();
    $("#cal-title").textContent = `${y}년 ${m + 1}월`;
    const start = new Date(y, m, 1); start.setDate(1 - start.getDay());
    const last = new Date(y, m + 1, 0); const end = new Date(last); end.setDate(last.getDate() + (6 - last.getDay()));
    const todayKey = keyOf(new Date());
    const ORDER = { dem: 0, sub: 1, pay: 2, lst: 3, unl: 4 };
    let h = `<div class="cal-dow">${DOW.map((d) => `<span>${d}</span>`).join("")}</div>`;
    for (const ws = new Date(start); ws <= end; ws.setDate(ws.getDate() + 7)) {
      const days = Array.from({ length: 7 }, (_, i) => { const d = new Date(ws); d.setDate(ws.getDate() + i); return d; });
      const k0 = keyOf(days[0]), k6 = keyOf(days[6]);
      // 이번 주에 걸친 일정 조각
      const segs = evs.filter(([a, b]) => a <= k6 && b >= k0).map(([a, b, t, r, note]) => {
        const s = a < k0 ? 0 : days.findIndex((d) => keyOf(d) === a);
        const e = b > k6 ? 6 : days.findIndex((d) => keyOf(d) === b);
        return { s, e, t, r, note, cl: a < k0, cr: b > k6 };
      }).filter((g) => g.s >= 0 && g.e >= g.s)
        .sort((p, q) => p.s - q.s || (q.e - q.s) - (p.e - p.s) || ORDER[p.t] - ORDER[q.t]);
      const lanes = [];
      segs.forEach((g) => { let i = lanes.findIndex((endCol) => endCol < g.s); if (i < 0) { i = lanes.length; lanes.push(-1); } lanes[i] = g.e; g.lane = i; });
      h += `<div class="wk" style="grid-template-rows:var(--dh)${lanes.length ? ` repeat(${lanes.length}, var(--lh))` : ""} minmax(6px, 1fr)">`;
      days.forEach((d, i) => {
        const k = keyOf(d), out = d.getMonth() !== m;
        h += `<div class="cell${out ? " out" : ""}${k === todayKey ? " today" : ""}${d.getDay() === 0 ? " sun" : ""}" style="grid-column:${i + 1}"><span class="d">${d.getDate()}</span></div>`;
      });
      segs.forEach((g) => {
        const lab = g.t === "sub" ? esc(g.r.n) : `<span class="pre">${g.t === "unl" ? "해제" : EVL[g.t]} · </span>${esc(g.r.n)}`;
        h += `<button class="bar ${g.t}${g.cl ? " cl" : ""}${g.cr ? " cr" : ""}" data-c="${esc(g.r.c)}" style="grid-column:${g.s + 1} / ${g.e + 2};grid-row:${g.lane + 2}" title="${esc(g.r.n)} ${EVL[g.t]}${g.note ? " " + esc(g.note) : ""}">${lab}</button>`;
      });
      h += "</div>";
    }
    $("#cal").innerHTML = h;
  }
  $("#stages").addEventListener("click", (e) => { const s = e.target.closest("button")?.dataset.s; if (!s) return; stageSel.has(s) ? stageSel.delete(s) : stageSel.add(s); renderIpo(); });
  $("#q-ipo").addEventListener("input", (e) => { ipoQ = e.target.value; renderIpo(); });
  $("#f-spac").addEventListener("click", () => { showSpac = !showSpac; store.set("spac", showSpac ? "on" : "off"); renderIpo(); });
  $("#cal-prev").addEventListener("click", () => { calMonth = new Date(calMonth.getFullYear(), calMonth.getMonth() - 1, 1); renderIpo(); });
  $("#cal-next").addEventListener("click", () => { calMonth = new Date(calMonth.getFullYear(), calMonth.getMonth() + 1, 1); renderIpo(); });
  const ipoClick = (e) => { const c = e.target.closest("[data-c]")?.dataset.c; if (c) openIpo(c); };
  ["#t-ipo tbody", "#c-ipo", "#cal", "#upcoming"].forEach((s) => $(s).addEventListener("click", ipoClick));

  const VC_RE = /투자조합|벤처|신기술|펀드|사모투자|창업투자|인베스트|파트너스|캐피탈|PEF|투자신탁|에쿼티|Venture|Partners|Capital/i;
  // 보호예수 표: 상장일을 알면 해제 예정일, 모르면 '상장 후 기간'
  function lockupHtml(r) {
    const t = keyOf(new Date());
    const names = {}; (r.lk || []).forEach(([cat, per, , , , , nm]) => (names[cat + per] = nm || []));
    let rows;
    if (r.rel) {
      rows = r.rel.map(([d, cat, per, sh, pct]) => [d < t ? `<s>${md(d)}</s>` : `<b>${d.slice(2).replace(/-/g, ".")}</b>`, cat, per, sh, pct, names[cat + per], d < t]);
    } else {
      rows = (r.lk || []).map(([cat, per, , , sh, pct, nm]) => [`상장 후`, cat, per, sh, pct, nm, false])
        .concat((r.inst || []).map(([per, , , sh]) => ["상장 후", "기관투자자 확약", per, sh, null, null, false]));
      if (!rows.length) rows = (r.lkt || []).slice(1).map(([per, , , sh, pct]) => ["상장 후", "합계", per, sh, pct, null, false]);
    }
    if (!rows.length) return '<p class="note">투자설명서에서 의무보유 표를 찾지 못했습니다. 원문의 「공모 후 지분율 및 의무보유 기간」을 확인하세요.</p>';
    const day0 = (r.lkt || [])[0];
    // 이름으로 본 투자자 종류 (이름에 투자조합·벤처·펀드 등 → VC·투자조합, 최대주주 = 대표이사 이름 → 대표이사)
    const ceos = String(r.ceo || "").split(/[,·\s]+/).filter((x) => x.length > 1);
    const kind = (cat, nm) => [
      /최대주주/.test(cat) && (nm || []).some((n) => ceos.includes(n)) ? '<span class="pill kind ceo">대표이사</span>' : "",
      (nm || []).some((n) => VC_RE.test(n)) ? '<span class="pill kind vc">VC·투자조합</span>' : "",
    ].join("");
    return `<div class="panel lk-panel"><table class="lk"><thead><tr><th class="l">해제 예정일 <span class="u">기간</span></th><th class="l">구분 <span class="u">주주</span></th><th>주식수 <span class="u">지분율</span></th></tr></thead><tbody>${rows.map(([d, cat, per, sh, pct, nm, past]) =>
      `<tr class="${past ? "past" : ""}"><td class="l nw">${d}<span class="sub">${esc(per)}</span></td><td class="l">${esc(cat)}${kind(cat, nm)}${nm && nm.length ? `<span class="sub">${esc(nm.join(", "))}</span>` : ""}</td><td class="nw">${shr(sh)}<span class="sub">${has(pct) ? fmt(pct, 2) + "%" : ""}</span></td></tr>`).join("")}</tbody></table></div>
      <p class="note">${day0 ? `상장일 유통가능 물량 ${shr(day0[3])}(${fmt(day0[4], 2)}%) · ` : ""}해제 예정일 = 상장일 + 의무보유 기간(투자설명서·증권발행실적보고서 기준 계산). 구분은 투자설명서 표 그대로이며, 'VC·투자조합'·'대표이사' 표시는 주주 이름으로 붙인 것입니다. 지분율은 상장예정주식수 기준. 실제 해제일은 공시로 확인하세요.</p>`;
  }

  function openIpo(c) {
    const r = IPO.find((x) => x.c === c); if (!r) return;
    const reps = (r.reports || []).map((x) => `<li><span class="when">${date8(x[0])}</span><span>${esc(x[1])}</span><a href="${dartLink(x[2])}" target="_blank" rel="noopener">원문 ↗</a></li>`).join("");
    const tile = (t, v, s) => `<div class="kpi"><span class="t">${t}</span><b>${v || "–"}</b><span class="s">${s || ""}</span></div>`;
    const links = (r.rc ? `<a href="${dartLink(r.rc)}" target="_blank" rel="noopener">최근 공시 ↗</a>` : "") + contactLinks(r);
    openSheet(`
      <div class="sh-head"><p class="eyebrow">공모 진행 · ${esc(r.stage)}</p><h2>${esc(r.n)}${r.spac ? ' <span class="mk">스팩</span>' : ""}</h2><div class="sub">${esc((r.lead || []).join(", "))}</div>
        ${links ? `<div class="sh-links">${links}</div>` : ""}</div>
      <div class="sh-body">
        <div class="panel steps-panel">${stepper(r, true)}${r.stage === "철회" ? '<p class="note">이 공모는 철회되었습니다.</p>' : ""}</div>
        <div class="sh-kpis">${tile("공모가", r.price ? `${fmt(r.price)}원` : "", "모집(매출)가액")}${tile("공모 규모", won(r.total), "모집(매출)총액")}</div>
        ${sec("01", "일정", kv([["단계", `<span class="stage s-${esc(r.stage)}">${esc(r.stage)}</span>`], ["신고서 제출", date8(r.first)], ["수요예측", r.dem ? (r.dem[0] === r.dem[1] ? r.dem[0] : r.dem.join(" ~ ")) : "원문 확인"], ["청약일", (r.sbd || []).join(" ~ ")], ["납입일", r.pymd || ""], ["상장일", r.lst || "미정 (증권발행실적보고서 제출 뒤 표시)"]]))}
        <p class="note">수요예측 일시는 증권신고서·투자설명서, 상장일은 증권발행실적보고서 원문에서 읽은 값입니다. 상장일은 보통 납입 무렵 정해집니다.</p>
        ${sec("02", "보호예수(의무보유) 해제 일정", lockupHtml(r))}
        ${sec("03", "회사 정보", kv([["대표", esc(r.ceo)], ["종목코드", esc(r.s)], ...contactKv(r)]))}
        ${sec("04", "관련 공시", reps ? `<div class="panel"><ul class="timeline">${reps}</ul></div>` : '<p class="note">없음</p>')}
      </div>`);
  }

  // ── 보호예수 탭 ──
  const LK = { q: "", days: 31, kinds: new Set(["최대주주", "VC", "주관사", "기관", "기타"]), pct: NaN };
  const kindsOf = (cat, nm) => {
    const k = new Set();
    if (cat === "기관투자자 확약") k.add("기관");
    if (/최대주주|특수관계/.test(cat)) k.add("최대주주");
    if (/상장주선인/.test(cat)) k.add("주관사");
    if (/벤처/.test(cat) || (nm || []).some((n) => VC_RE.test(n))) k.add("VC");
    if (!k.size) k.add("기타");
    return k;
  };
  function lockEvents() {
    const t = keyOf(new Date());
    const end = LK.days ? (() => { const d = new Date(); d.setDate(d.getDate() + LK.days); return keyOf(d); })() : "9999";
    const q = LK.q.trim().toLowerCase();
    const out = [];
    LOCK.forEach((r) => {
      const names = {}; (r.lk || []).forEach(([cat, per, , , , , nm]) => (names[cat + per] = nm || []));
      r.rel.forEach(([d, cat, per, sh, pct]) => {
        if (d < t || d > end) return;
        const nm = names[cat + per] || [];
        if (![...kindsOf(cat, nm)].some((k) => LK.kinds.has(k))) return;
        if (!isNaN(LK.pct) && !(pct >= LK.pct)) return;
        if (q && ![r.n, r.s, cat, ...nm].some((v) => String(v || "").toLowerCase().includes(q))) return;
        out.push({ d, cat, per, sh, pct, nm, r });
      });
    });
    return out.sort((a, b) => a.d.localeCompare(b.d) || a.r.n.localeCompare(b.r.n) || (b.sh || 0) - (a.sh || 0));
  }
  function renderLock() {
    const t = keyOf(new Date());
    const within = (n) => { const d = new Date(); d.setDate(d.getDate() + n); const e = keyOf(d); const cos = new Set(); let sh = 0;
      LOCK.forEach((r) => r.rel.forEach(([dd, , , s]) => { if (dd >= t && dd <= e) { cos.add(r.c); sh += s || 0; } })); return [cos.size, sh]; };
    $("#lock-kpis").innerHTML = [[14, "2주 안"], [31, "1개월 안"], [92, "3개월 안"], [366, "1년 안"]].map(([n, lab]) => { const [c, sh] = within(n);
      return `<button class="kpi" data-days="${n}" aria-pressed="${LK.days === n}"><span class="t">${lab} 해제</span><b>${fmt(c)}<small>곳</small></b><span class="s">${shr(sh) || "–"}</span></button>`; }).join("");
    $$("#lock-range button").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.v === LK.days)));
    $$("#lock-kinds button").forEach((b) => b.setAttribute("aria-pressed", String(LK.kinds.has(b.dataset.k))));
    const evs = lockEvents();
    const byDay = {}; evs.forEach((e) => (byDay[e.d] ||= []).push(e));
    $("#lock-count").textContent = `${fmt(new Set(evs.map((e) => e.r.c)).size)}곳 · ${fmt(evs.length)}건 · ${shr(evs.reduce((a, e) => a + (e.sh || 0), 0)) || "0주"}`;
    const ceosOf = (r) => String(r.ceo || "").split(/[,·\s]+/).filter((x) => x.length > 1);
    $("#lock-list").innerHTML = Object.entries(byDay).map(([d, list]) => { const dd = dayOf(d);
      return `<div class="lk-day"><div class="lk-date"><b>${md(d)}</b><small>${d.slice(0, 4)} · ${DOW[dd.getDay()]}</small><span>${fmt(new Set(list.map((e) => e.r.c)).size)}곳 · ${shr(list.reduce((a, e) => a + (e.sh || 0), 0))}</span></div><ul class="lk-rows">${list.map((e) => {
        const ks = kindsOf(e.cat, e.nm);
        const tags = (/최대주주/.test(e.cat) && e.nm.some((n) => ceosOf(e.r).includes(n)) ? '<span class="pill kind ceo">대표이사</span>' : "") + (ks.has("VC") && !/벤처/.test(e.cat) ? '<span class="pill kind vc">VC·투자조합</span>' : "");
        return `<li data-c="${esc(e.r.c)}"><div class="lc"><span class="nm">${esc(e.r.n)}</span> ${mk(e.r.m)}<span class="sub">${esc(e.r.s || "")}${e.r.cap ? ` · 시총 ${won(e.r.cap)}` : ""}${e.r.lst ? ` · 상장 ${e.r.lst.slice(2).replace(/-/g, ".")}` : ""}</span></div>
          <div class="lcat">${esc(e.cat)}${tags}${e.nm.length ? `<span class="sub">${esc(e.nm.join(", "))}</span>` : ""}</div><div class="lper">${esc(e.per)}</div>
          <div class="lsh"><b>${shr(e.sh)}</b><span class="sub">${has(e.pct) ? fmt(e.pct, 2) + "%" : ""}</span></div></li>`; }).join("")}</ul></div>`; }).join("")
      || '<p class="note">조건에 맞는 해제 예정이 없습니다</p>';
    const left = META.lock_left ? ` 지난 공모 기업을 아직 확인하는 중입니다(남은 후보 ${fmt(META.lock_left)}곳, 매일 이어서 수집).` : "";
    $("#lock-note").textContent = `최근 3년 공모(IPO) 기업의 투자설명서 「의무보유 기간」 표와 증권발행실적보고서 기관 확약 기준입니다. 유상증자·M&A 등으로 생긴 보호예수는 들어 있지 않습니다. 해제 예정일 = 상장일 + 의무보유 기간(계산값)이며 실제 해제는 공시로 확인하세요.${left}`;
    $("#tab-n-lock").textContent = fmt(within(92)[0]);
  }
  $("#lock-kpis").addEventListener("click", (e) => { const b = e.target.closest("[data-days]"); if (b) { LK.days = +b.dataset.days; renderLock(); } });
  $("#lock-range").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { LK.days = +b.dataset.v; renderLock(); } });
  $("#lock-kinds").addEventListener("click", (e) => { const b = e.target.closest("button[data-k]"); if (!b) return; const k = b.dataset.k; LK.kinds.has(k) ? LK.kinds.delete(k) : LK.kinds.add(k); renderLock(); });
  $("#q-lock").addEventListener("input", (e) => { LK.q = e.target.value; renderLock(); });
  $("#lock-pct").addEventListener("input", (e) => { LK.pct = parseFloat(e.target.value); renderLock(); });
  $("#lock-list").addEventListener("click", (e) => { const c = e.target.closest("[data-c]")?.dataset.c; if (c) openLock(c); });
  function openLock(c) {
    const r = LOCK.find((x) => x.c === c); if (!r) return;
    const co = LISTED.find((x) => x.c === c);
    const links = [r.s ? `<a href="https://finance.naver.com/item/main.naver?code=${encodeURIComponent(r.s)}" target="_blank" rel="noopener">시세 보기 ↗</a>` : "",
      r.rc ? `<a href="${dartLink(r.rc)}" target="_blank" rel="noopener">투자설명서 원문 ↗</a>` : ""].join("");
    openSheet(`
      <div class="sh-head"><p class="eyebrow">보호예수 · ${esc(MARKET[r.m] || "")} ${esc(r.s || "")}</p><h2>${esc(r.n)}</h2><div class="sub">상장 ${esc(r.lst || "")}${r.cap ? ` · 시총 ${won(r.cap)}` : ""}</div>
        ${links ? `<div class="sh-links">${links}</div>` : ""}</div>
      <div class="sh-body">
        ${sec("01", "보호예수(의무보유) 해제 일정", lockupHtml(r))}
        ${co ? `<p class="note"><button class="linkbtn" id="to-co" type="button">상장사 정보(재무·주주) 보기 →</button></p>` : ""}
      </div>`);
    if (co) $("#to-co").addEventListener("click", () => openCompany(c));
  }

  // ── 불러오기 ──
  Promise.all(["listed", "ipo", "meta", "lockups"].map((n) => fetch(`data/${n}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : n === "meta" ? {} : [])).catch(() => (n === "meta" ? {} : []))))
    .then(([l, i, m, k]) => {
      const REGS = new Set(["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주", "해외"]);
      l.forEach((r) => { if (r.reg && !REGS.has(r.reg)) r.reg = "해외"; r._sec = secOf(r); });  // 해외 주소 조각이 지역에 들어간 예전 자료
      LISTED = l; IPO = i; META = m;
      LOCK = k.map((r) => ({ ...r, lkt: r.d0 ? [r.d0] : null }));
      $("#tab-n-listed").textContent = fmt(LISTED.length);
      $("#tab-n-ipo").textContent = fmt(IPO.filter((r) => !["상장", "철회"].includes(r.stage)).length);
      const prog = META.listed && META.detail_done < META.listed ? ` · 상세 수집 ${fmt(META.detail_done)}/${fmt(META.listed)}` : "";
      const capTxt = META.cap_date ? ` · 시총 ${date8(META.cap_date)} 종가` : "";
      $("#meta").textContent = META.updated ? `${META.updated} 갱신 · 재무 ${META.fy} 사업보고서 기준${capTxt}${prog}` : "아직 수집 전입니다";
      if (META.cap_date) $("#cap-src").textContent = `· 시총 ${date8(META.cap_date)} 종가 기준`;
      let t = (location.hash || "").slice(1) || store.get("tab") || "listed";
      const fm = (location.hash || "").match(/^#fav=([\d.]+)$/);  // 다른 기기에서 옮겨 온 즐겨찾기
      if (fm) {
        const known = new Set(LISTED.map((r) => r.c));
        const add = fm[1].split(".").filter((c) => known.has(c) && !FAV.has(c));
        if (add.length && confirm(`즐겨찾기 ${add.length}곳을 이 기기에 추가할까요?`)) { add.forEach((c) => FAV.add(c)); saveFav(); F.flags.add("fav"); }
        t = "listed";
      }
      renderRegions(); renderSecs(); renderFins(); syncChips(); renderListed(); renderIpo(); renderLock();
      showTab(["ipo", "lock"].includes(t) ? t : "listed");
    })
    .catch(() => { $("#meta").textContent = "데이터를 불러오지 못했습니다"; });
})();
