const $ = (id) => document.getElementById(id);
const titles = [
  "Przegląd sprawy",
  "Dokument",
  "Powiązania",
  "Budżet",
  "Procedury",
  "Agenci i decyzja",
  "Historia",
];
const icons = [
  "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  "M5 2h10l4 4v16H5z M14 2v5h5 M8 12h8 M8 16h6",
  "M5 7a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M19 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M5 23a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M8 5l8 6 M8 19l8-6 M5 7v10",
  "M3 3v18h18 M7 16v-5 M12 16V6 M17 16V9",
  "M12 6Q8 2 2 4v15q6-2 10 2 4-4 10-2V4q-6-2-10 2v15",
  "M6 6h12v12H6z M9 10v1 M15 10v1 M10 15h4 M12 2v4 M2 12h4 M18 12h4",
  "M3 12a9 9 0 1 0 3-7L3 8 M3 3v5h5 M12 7v5l4 2",
];
const phases = {
  preview: "Podgląd",
  analysis: "Gotowe do analizy",
  retry: "Awaria rejestru",
  draft: "Autor",
  critique: "Recenzent",
  review: "Twoja decyzja",
  approved: "Zatwierdzono",
  rejected: "Odrzucono",
};
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const icon = (i) =>
  '<svg viewBox="0 0 24 24"><path d="' + icons[i] + '"/></svg>';
const cash = (n) =>
  (n / 100).toLocaleString("pl-PL", { maximumFractionDigits: 2 }) + " zł";
const tag = (s, w = false) =>
  '<span class="tag ' + (w ? "warn" : "") + '">' + esc(s) + "</span>";
const button = (id, label, p = false) =>
  '<button id="' +
  id +
  '" class="' +
  (p ? "primary" : "") +
  '">' +
  label +
  "</button>";
const box = (title, body) =>
  "<section><h2>" + esc(title) + "</h2>" + body + "</section>";
const grid = (a, b) =>
  '<div class="grid"><div>' + a + "</div><div>" + b + "</div></div>";
const fact = (k, v, sub = "") =>
  '<div class="fact"><b>' +
  esc(k) +
  "</b><div>" +
  esc(v) +
  "<small>" +
  esc(sub) +
  "</small></div></div>";
const line = (n, t, v) =>
  '<div class="step"><span>' +
  n +
  "</span><div><b>" +
  esc(t) +
  "</b><small>" +
  esc(v) +
  "</small></div></div>";
let current,
  ev,
  rows = [],
  payload = {},
  tab = 0,
  busy = false;
function msg(t, err = false) {
  $("status").textContent = t;
  $("status").className = err ? "err" : "";
}
async function api(url, body) {
  const r = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "X-Meridian": "1", "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string" ? data.detail : "Sprawdź format danych.",
    );
  return data;
}
async function task(fn) {
  if (busy) return;
  busy = true;
  msg("Trwa przetwarzanie…");
  $("error").textContent = "";
  document.body.inert = true;
  $("modal").inert = true;
  try {
    await fn();
  } catch (err) {
    if ($("modal").open) $("error").textContent = err.message;
    msg(
      err.message +
        (current ? " Widoczna jest ostatnia poprawnie wczytana sprawa." : ""),
      true,
    );
  } finally {
    busy = false;
    document.body.inert = false;
    $("modal").inert = false;
  }
}
function select(runs, id) {
  $("runs").replaceChildren(
    new Option("Nowy podgląd · demo", ""),
    ...runs.map(
      (r) =>
        new Option(
          r.invoice + " · " + phases[r.phase] + " · " + r.id.slice(0, 6),
          r.id,
        ),
    ),
  );
  $("runs").value = id;
}
async function load(id, page = 0) {
  const runs = await api("/runs");
  if (id === undefined) id = runs[0]?.id || "";
  if (!id) return preview({}, runs);
  const history = await api("/runs/" + id);
  rows = history;
  current = rows.at(-1).state;
  ev = rows[0].state.evidence;
  select(runs, id);
  show(page);
}
async function preview(p, runs) {
  const result = await api("/preview", p);
  const list = runs || (await api("/runs"));
  payload = p;
  rows = [];
  current = result;
  ev = result.evidence;
  select(list, "");
  $("modal").close();
  show(0);
}
async function advance(action, comment = "") {
  let last = rows.at(-1);
  if (!last) {
    const r = await api("/runs", payload);
    last = { run: r.run, version: 1 };
    await load(r.run, 5);
    msg("Trwa analiza…");
  }
  await api("/runs/" + last.run, { version: last.version, action, comment });
  await load(last.run, 5);
}
function download(data) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "Meridian-" + ev.fields.number.replaceAll("/", "-") + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
function chart() {
  return '<p>Plan kosztów (szary) i wykonanie (zielony) · tys. zł</p><div class="chart" id="bars"></div>';
}
function draw() {
  if (!$("bars")) return;
  const max = Math.max(1, ...ev.report.by_month.flatMap((r) => [r.ac, r.pc]));
  for (const r of ev.report.by_month) {
    const b = document.createElement("div");
    b.className = "bar";
    b.innerHTML =
      "<b>" +
      (r.ac / 100000).toLocaleString("pl-PL") +
      "</b><div></div><small>" +
      esc(r.name) +
      "</small>";
    for (const v of [r.pc, r.ac]) {
      const i = document.createElement("i");
      i.style.height = (100 * v) / max + "%";
      i.title = cash(v);
      b.querySelector("div").append(i);
    }
    $("bars").append(b);
  }
}
function show(index) {
  if (!current) return;
  tab = index;
  const s = current,
    c = s.case,
    p = s.phase,
    f = ev.fields,
    d = c.expected - c.received,
    r = ev.summary;
  const id = rows.at(-1)?.run;
  const ready = ["preview", "analysis", "retry", "draft", "critique"].includes(
    p,
  );
  $("nav")
    .querySelectorAll("button")
    .forEach((b, i) => b.classList.toggle("on", i === index));
  $("title").textContent = titles[index];
  $("over").textContent = f.seller + "  /  " + f.number;
  msg(
    (ev.custom.length
      ? "Własne źródła: " + ev.custom.join(", ")
      : "Dane fikcyjne") +
      " · " +
      ev.department +
      " · " +
      ev.month +
      " · " +
      (c.ai ? "Qwen" : "Reguły") +
      (id ? " · v" + rows.length : ""),
  );
  $("actions").innerHTML =
    tag(phases[p], ["review", "retry"].includes(p)) +
    (ready
      ? button(
          "go",
          s.error || p === "retry" ? "Ponów i kontynuuj" : "Uruchom analizę →",
          true,
        )
      : p === "review" && index !== 5
        ? button("decide", "Sprawdź notatkę →", true)
        : "") +
    (id ? button("json", "Raport ↓") : "") +
    (p === "approved"
      ? '<a class="download" href="/runs/' +
        id +
        '/xlsx" download="Meridian-faktura.xlsx">Excel ↓</a>'
      : "");
  const metrics = [
    ["Faktura", cash(c.expected), f.number, 1],
    ["Płatności", cash(c.received), ev.accounts.join(", ") || "Brak wpłat", 2],
    [
      d < 0 ? "Nadpłata" : d ? "Niedopłata" : "Saldo",
      cash(Math.abs(d)),
      d ? "Do wyjaśnienia" : "Kwoty zgodne",
      5,
    ],
    ["Koszty vs plan", cash(r.cost_gap), ev.department + " · " + ev.month, 3],
  ];
  $("metrics").innerHTML = metrics
    .map(
      ([k, v, sub, i]) =>
        '<div class="metric"><div class="top">' +
        k +
        icon(i) +
        "</div><b>" +
        esc(v) +
        "</b><small>" +
        esc(sub) +
        "</small></div>",
    )
    .join("");
  const policy = ev.procedures.map((a) => fact(a.ref, a.body, a.name)).join("");
  const risk = c.shared
    ? "Rachunek wspólny dla kilku dostawców"
    : ev.accounts.length
      ? "Brak wspólnego rachunku"
      : "Brak rachunku w grafie";
  const source = ev.links.map((l) => fact(l.ref, l.fact, l.source)).join("");
  const flow =
    line(1, "Prism · odczyt dokumentu", ev.method + " · netto + VAT = brutto") +
    line(2, "Nexus · kontrola powiązań", risk) +
    line(3, "Margin · budżet działu", c.budget) +
    line(4, "Folio · procedura", ev.procedures.map((x) => x.name).join(" / ")) +
    line(
      5,
      "Conductor · decyzja",
      s.routing
        ? s.routing.priority + " · " + s.routing.team
        : "Oczekuje na uruchomienie",
    );
  const timeline =
    rows
      .slice()
      .reverse()
      .map((a) =>
        line(a.version, a.event, new Date(a.created).toLocaleString("pl-PL")),
      )
      .join("") ||
    "<p>Podgląd nie jest zapisywany. Uruchom analizę, aby rozpocząć historię.</p>";
  let html = "";
  if (index === 0)
    html = grid(
      box(
        "Od faktury do decyzji",
        flow + button("inspect", "Zobacz dokument →"),
      ),
      box("Koszty działu · " + ev.department, chart()) +
        box("Zalecane postępowanie", policy),
    );
  if (index === 1)
    html = grid(
      box(
        "Prism · dokument źródłowy",
        '<img alt="Podgląd faktury" src="data:image/jpeg;base64,' +
          ev.preview +
          '">',
      ),
      box(
        "Weryfikacja dokumentu",
        tag(ev.method) +
          Object.entries({
            number: "Numer",
            seller: "Sprzedawca",
            issued: "Data",
            due: "Termin",
            net: "Netto",
            vat: "VAT",
            gross: "Brutto",
            currency: "Waluta",
          })
            .map(([k, t]) => fact(t, f[k], "Wiersz " + ev.refs[k][0]))
            .join("") +
          "<details><summary>Tekst źródłowy</summary><ol>" +
          ev.lines.map((l) => "<li>" + esc(l) + "</li>").join("") +
          "</ol></details>",
      ),
    );
  if (index === 2)
    html = grid(
      box(
        "Nexus · ścieżka rozliczenia",
        (ev.paths.length
          ? ev.paths
              .map(
                (item) =>
                  '<div class="path">' +
                  [
                    f.seller,
                    f.number,
                    item.payment + " · " + cash(item.amount),
                    item.account,
                  ]
                    .map((n) => "<b>" + esc(n) + "</b>")
                    .join(" → ") +
                  "</div>",
              )
              .join("")
          : "<p>Brak przypisanych transakcji.</p>") +
          '<div class="callout">' +
          risk +
          "</div>" +
          ev.shared
            .map((h) =>
              fact(
                h.id,
                h.companies.join(" · "),
                "Dostawcy powiązani z rachunkiem",
              ),
            )
            .join("") +
          "<p>Wspólny rachunek wymaga weryfikacji. Nie przesądza o nadużyciu.</p>",
      ),
      box("Dowody z grafu", source),
    );
  if (index === 3)
    html = grid(
      box(
        "Margin · " + ev.department,
        chart() +
          '<div class="scroll"><table><tr><th>Miesiąc</th><th>Plan</th><th>Koszty</th><th>Wiersze</th></tr>' +
          ev.report.rows
            .map(
              (a) =>
                "<tr><td>" +
                esc(a.month) +
                "</td><td>" +
                cash(a.pc) +
                "</td><td>" +
                cash(a.ac) +
                "</td><td>" +
                a.rows.join(", ") +
                "</td></tr>",
            )
            .join("") +
          "</table></div>",
      ),
      box(
        "Miesiąc faktury",
        fact("Plan", cash(r.pc)) +
          fact("Wykonanie", cash(r.ac)) +
          fact("Różnica", cash(r.cost_gap)) +
          "<p>Budżet stanowi kontekst działu. Kwota faktury nie jest dodawana do kosztów z arkusza.</p>",
      ) + box("Cały okres", esc(ev.report.note)),
    );
  if (index === 4)
    html = grid(
      box("Folio · procedury dla sprawy", policy),
      box(
        "Zapytaj bibliotekę",
        '<form class="row" id="search"><input id="ask" aria-label="Pytanie" maxlength="350" minlength="2" required value="' +
          (c.shared
            ? "Wspólny rachunek"
            : d < 0
              ? "Nadpłata"
              : d
                ? "Niedopłata"
                : "Zgodne kwoty") +
          '"><button class="primary">Szukaj</button></form><label><input id="rag" type="checkbox"> Lokalny RAG · Qwen i EmbeddingGemma</label><div id="reply"></div>',
      ),
    );
  if (index === 5) {
    const note = s.draft
      ? '<div class="callout">' +
        esc(s.draft.text) +
        "</div>" +
        tag(s.draft.refs.join(" + "))
      : "<p>Uruchom analizę lub przejdź jeden etap.</p>";
    const decision =
      p === "review"
        ? '<label>Uzasadnienie<textarea id="comment" rows="3" maxlength="350" placeholder="Co sprawdziłeś przed decyzją?"></textarea></label><div class="row">' +
          (s.critique.verdict === "OK"
            ? button("approved", "Zatwierdź notatkę", true)
            : "") +
          button("rejected", "Odrzuć") +
          "</div>"
        : s.decision
          ? fact(phases[p], s.decision.comment)
          : "";
    html = grid(
      box(
        "Conductor · notatka operacyjna",
        (s.routing ? tag(s.routing.priority + " · " + s.routing.team) : "") +
          (s.reconciliation ? fact("R1", s.reconciliation.text) : "") +
          (s.risk ? fact("R2", s.risk.text || s.risk.error) : "") +
          note +
          (s.critique ? fact(s.critique.verdict, s.critique.comment) : "") +
          (s.error ? '<p class="red">' + esc(s.error) + "</p>" : "") +
          decision +
          '<div class="row">' +
          (ready ? button("step", "Jeden etap") : "") +
          (id && c.ai && !s.decision ? button("rules", "Ponów bez AI") : "") +
          "</div>",
      ),
      box("Historia wykonania", timeline),
    );
  }
  if (index === 6)
    html = grid(
      box("Etapy sprawy", timeline),
      box(
        "Źródła · SHA-256",
        Object.entries(ev.digests)
          .map(([k, v]) => fact(k, v))
          .join("") +
          "<p>Raport JSON zawiera zapis każdej wersji i dane źródłowe sprawy. Po zatwierdzeniu dostępny jest również wiersz faktury w Excelu.</p>",
      ),
    );
  $("content").innerHTML = html;
  draw();
  for (const a of ["approved", "rejected", "step", "rules"])
    if ($(a))
      $(a).onclick = () => task(() => advance(a, $("comment")?.value || ""));
  if ($("go")) $("go").onclick = () => task(() => advance("run"));
  if ($("json")) $("json").onclick = () => download(rows);
  if ($("inspect")) $("inspect").onclick = () => show(1);
  if ($("decide")) $("decide").onclick = () => show(5);
  if ($("search"))
    $("search").onsubmit = (e) => {
      e.preventDefault();
      task(async () => {
        $("reply").textContent = "";
        const a = await api("/ask", {
          question: $("ask").value,
          ai: $("rag").checked,
        });
        $("reply").innerHTML =
          esc(a.answer || a.note) +
          a.sources
            .map((v, i) =>
              fact("[" + (i + 1) + "]", v.body, v.name + " · " + v.ref),
            )
            .join("");
        msg("Wyszukiwanie w bieżącej bibliotece procedur.");
      });
    };
}
$("nav").innerHTML = titles
  .map((t, i) => "<button>" + icon(i) + t + "</button>")
  .join("");
$("nav")
  .querySelectorAll("button")
  .forEach((b, i) => (b.onclick = () => show(i)));
$("runs").onchange = () => task(() => load($("runs").value));
$("refresh").onclick = () =>
  task(() => (rows.length ? load(rows.at(-1).run, tab) : preview(payload)));
$("new").onclick = () => {
  $("error").textContent = "";
  $("modal").showModal();
};
$("close").onclick = () => $("modal").close();
function encode(f) {
  return new Promise((ok, fail) => {
    const reader = new FileReader();
    reader.onload = () => ok(reader.result.split(",")[1]);
    reader.onerror = fail;
    reader.readAsDataURL(f);
  });
}
$("inputs").onsubmit = (e) => {
  e.preventDefault();
  task(async () => {
    const p = {
      demo: $("demo").value,
      department: $("dept").value,
      ai: $("ai").checked,
      failure: $("failure").checked,
    };
    for (const [k, max] of Object.entries({
      document: 5000000,
      network: 150000,
      workbook: 2000000,
    })) {
      const f = $(k).files[0];
      if (!f) continue;
      if (f.size > max) throw Error("Przekroczony limit pliku: " + k);
      p[k] = await encode(f);
    }
    await preview(p);
    $("inputs").reset();
  });
};
task(() => load());
