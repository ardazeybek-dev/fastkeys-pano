"use strict";

// Beklenmedik arayüz hataları kullanıcıya değil günlük dosyasına gider
window.addEventListener("error", (e) => window.pywebview?.api?.gunluge_yaz(`${e.message} @${e.lineno}:${e.colno}`));
window.addEventListener("unhandledrejection", (e) => window.pywebview?.api?.gunluge_yaz(String(e.reason && e.reason.stack || e.reason)));

// Sekme renkleri: sırayla dağıtılır, yan yana gelenler birbirinden belirgin ayrılır.
const RENKLER = [
  "#39ff88", "#ff3df0", "#22d3ff", "#ffb21f", "#a78bff", "#ff5a5a",
  "#c6ff3d", "#4d94ff", "#ff7ad1", "#2bffd5", "#ffe14d", "#ff8a3d",
  "#d68bff", "#7dffb0", "#ff4d8d", "#9ee7ff",
];

const $ = (s) => document.querySelector(s);
const arama = $("#arama");
const pano = $("#pano");      // kaydırılan alan
const izgara = $("#izgara");  // sütunlara dağılan içerik
const onizleme = $("#onizleme");
const acilir = $("#acilir");  // başlığın üzerine gelince açılan menü kutusu

const durum = {
  satirlar: [],      // ekrandaki tıklanabilir satırlar: aramada seçenekler, arama boşken başlıklar
  secili: -1,
  menu: null,        // açık menü: { satir, sabit, secenekler: [], secili }
  fareOynadi: false, // fare gerçekten hareket etti mi (yerleşim değişince gelen sahte üzerine-gelme olayları sayılmaz)
  menuZamanlayici: 0,
  ayarlar: {},
  durumZamanlayici: 0,
  onizlemeZamanlayici: 0,
};

// ------------------------------------------------------------ Türkçe duyarsız arama
const KATLA = { "İ": "i", "I": "i", "ı": "i", "Ç": "c", "ç": "c", "Ğ": "g", "ğ": "g",
                "Ö": "o", "ö": "o", "Ş": "s", "ş": "s", "Ü": "u", "ü": "u" };
function katla(s) {
  let out = "";
  for (const ch of s) {
    const k = KATLA[ch] ?? ch.toLowerCase();
    out += k.length === ch.length ? k : ch; // uzunluk değişmesin: vurgulama konumları tutsun
  }
  return out;
}

// ------------------------------------------------------------ çizim
function el(etiket, sinif, metin) {
  const e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined) e.textContent = metin;
  return e;
}

function sorguKelimeleri() {
  return katla(arama.value.trim()).split(/\s+/).filter(Boolean);
}

// Geniş aramada (ör. tek harf) yüzlerce satır çizmek panoyu saniyelerce dondurur: ilk SONUC_SINIRI çizilir,
// kalanı "…ve N sonuç daha" olarak sayılır; bir harf daha yazınca sonuçlar daralır.
const SONUC_SINIRI = 200;
const sayi = (n) => n.toLocaleString("tr-TR");

// Arama boşken her giriş tek satırlık bir başlıktır (tüm pano tek ekrana sığsın);
// menülü başlığın seçenekleri üzerine gelince yanda açılır. Arama yazılınca uyan seçenekler açık listelenir.
function ciz() {
  const veri = durum.veri;
  if (!veri) return;
  menuyuKapat();
  const kelimeler = sorguKelimeleri();
  const ara = kelimeler.length > 0;
  const uyar = (anahtar) => kelimeler.every((k) => anahtar.includes(k));
  const kaydirma = pano.scrollTop;
  durum.sekmeler = [];
  durum.satirlar = [];
  let toplamDize = 0;
  let toplamSekme = 0;
  let toplamSonuc = 0;
  const yerVar = () => durum.satirlar.length < SONUC_SINIRI;
  izgara.classList.toggle("basliklar", !ara);

  veri.sekmeler.forEach((sekme, si) => {
    if (!sekme.dizeler.length) return;
    toplamSekme++;
    toplamDize += sekme.dizeler.length;
    const renk = sekme.renk || RENKLER[si % RENKLER.length];
    const kap = el("section", "sekme");
    kap.style.setProperty("--renk", renk);
    const kutular = [];

    if (!ara) {
      const kutu = el("div", "kutu liste");
      for (const d of sekme.dizeler) kutu.append(baslikSatiri(d, renk));
      kutular.push(kutu);
    }

    // Tek seçenekli girişler FastKeys'te menü açmaz: sekmenin başında tek kutuda, numarasız
    const tekler = !ara ? [] : sekme.dizeler.filter((d) => d.secenekler.length <= 1)
      .filter((d) => uyar(katla(`${sekme.ad} ${d.dize} ${d.aciklama} ${d.secenekler[0]?.metin ?? ""}`)));
    toplamSonuc += tekler.length;
    if (tekler.length && yerVar()) {
      const kutu = el("div", "kutu tekli");
      for (const d of tekler) {
        if (!yerVar()) break;
        const o = d.secenekler[0] || { komut: "", aciklama: "", metin: "" };
        kutu.append(satirYap({ komut: d.dize, aciklama: d.aciklama || o.aciklama, metin: o.metin },
                             { dize: d.dize, mod: d.mod, renk, tek: true }, kelimeler));
      }
      kutular.push(kutu);
    }

    for (const d of ara ? sekme.dizeler : []) {
      if (d.secenekler.length <= 1) continue;
      const kutuAnahtar = katla(`${sekme.ad} ${d.dize} ${d.aciklama}`);
      const secenekler = d.secenekler
        .map((o, i) => ({ o, i, anahtar: kutuAnahtar + " " + katla(`${o.komut} ${o.aciklama} ${o.metin}`) }))
        .filter((s) => uyar(s.anahtar));
      toplamSonuc += secenekler.length;
      if (!secenekler.length || !yerVar()) continue;

      const kutu = el("div", "kutu menu");
      const serit = el("div", "serit");
      serit.append(el("span", "dize", d.dize));
      if (d.aciklama) serit.append(el("span", "serit-aciklama", d.aciklama));
      serit.querySelectorAll("span").forEach((s) => vurgula(s, kelimeler));
      kutu.append(serit);
      for (const { o, i } of secenekler) {
        if (!yerVar()) break;
        kutu.append(satirYap(o, { dize: d.dize, mod: d.mod, renk, no: i + 1 }, kelimeler));
      }
      kutular.push(kutu);
    }
    if (!kutular.length) return;

    // Sekme başlığı ilk kutuyla aynı sütunda kalsın diye ikisi tek blokta
    const h = el("h2", "sekme-baslik");
    h.append(el("span", "sekme-ad", sekme.ad), el("span", "sekme-sayi", String(sekme.dizeler.length)));
    vurgula(h.firstChild, kelimeler);
    kap.append(h, ...kutular);
    durum.sekmeler.push(kap);
  });

  durum.secili = -1;
  if (ara && durum.satirlar.length) secimiYap(0, false);
  const fazlasi = toplamSonuc - durum.satirlar.length;
  $("#sayac").textContent = !ara ? `${toplamSekme} sekme, ${toplamDize} dize`
    : fazlasi > 0 ? `${sayi(durum.satirlar.length)} / ${sayi(toplamSonuc)} sonuç` : `${sayi(toplamSonuc)} sonuç`;
  const not = $("#fazlasi");
  not.hidden = !(ara && fazlasi > 0);
  if (!not.hidden) not.textContent = `…ve ${sayi(fazlasi)} sonuç daha. Daraltmak için yazmaya devam edin.`;

  const bos = $("#bos");
  if (!toplamDize) {
    bos.replaceChildren(el("strong", "", "Gösterilecek prompt yok."),
      el("span", "", "“Prompt dosyasını aç” düğmesiyle dosyayı açın, @sekme ve @dize satırlarını ekleyip kaydedin."));
  } else if (ara && !durum.satirlar.length) {
    bos.replaceChildren(el("strong", "", `“${arama.value.trim()}” için sonuç yok.`),
      el("span", "", "Esc ile aramayı silin."));
  }
  bos.hidden = !(!toplamDize || (ara && !durum.satirlar.length));
  pano.hidden = !bos.hidden;
  dagit();
  pano.scrollTop = kaydirma;
}

// Arama boşken bir giriş: tetikleyici + açıklama + seçenek sayısı. Tek seçenekli giriş tıklanınca kopyalar.
function baslikSatiri(d, renk) {
  const tek = d.secenekler.length <= 1;
  const o = d.secenekler[0] || { komut: "", aciklama: "", metin: "" };
  const satir = el("div", "secenek baslik" + (tek ? " tek" : ""));
  satir.append(el("span", "komut", d.dize), el("span", "aciklama", d.aciklama || o.aciklama));
  if (!tek) {
    satir.append(el("span", "adet", String(d.secenekler.length)));
  } else if (d.mod && d.mod !== "Send") {
    const isaret = el("span", "isaret", d.mod === "Run" ? "↗" : "⚙");
    isaret.title = d.mod === "Run" ? "FastKeys'te bu giriş bir site ya da program açar" : "FastKeys'te bu giriş bir komut çalıştırır";
    satir.append(isaret);
  }
  satir._veri = tek ? { komut: d.dize, aciklama: d.aciklama || o.aciklama, metin: o.metin, dize: d.dize, mod: d.mod, renk, tek: true }
                    : { dize: d.dize, aciklama: d.aciklama, mod: d.mod, renk, menu: d };
  durum.satirlar.push(satir);
  return satir;
}

// Tek bir tıklanabilir satır: [no] komut açıklama [↗]
function satirYap(o, bilgi, kelimeler, liste = durum.satirlar) {
  const satir = el("div", "secenek" + (o.komut ? "" : " etiketli"));
  satir.append(el("span", "no", bilgi.no ? String(bilgi.no) : ""));
  if (o.komut) satir.append(el("span", "komut", o.komut));
  satir.append(el("span", "aciklama", o.aciklama));
  if (bilgi.mod && bilgi.mod !== "Send") {
    const isaret = el("span", "isaret", bilgi.mod === "Run" ? "↗" : "⚙");
    isaret.title = bilgi.mod === "Run" ? "FastKeys'te bu giriş bir site ya da program açar" : "FastKeys'te bu giriş bir komut çalıştırır";
    satir.append(isaret);
  }
  satir.querySelectorAll(".komut, .aciklama").forEach((s) => vurgula(s, kelimeler));
  satir._veri = { ...o, ...bilgi };
  liste.push(satir);
  return satir;
}

// ------------------------------------------------------------ açılır menü (arama boşken)
function menuyuAc(satir, sabit) {
  clearTimeout(durum.menuZamanlayici);
  if (durum.menu && durum.menu.satir === satir) {
    if (sabit) durum.menu.sabit = true;
    return;
  }
  menuyuKapat();
  const v = satir._veri;
  const d = v.menu;
  acilir.style.setProperty("--renk", v.renk);
  const serit = el("div", "acilir-serit");
  serit.append(el("span", "dize", d.dize));
  if (d.aciklama) serit.append(el("span", "serit-aciklama", d.aciklama));
  const secenekler = [];
  const govde = el("div", "acilir-govde");
  d.secenekler.forEach((o, i) => govde.append(satirYap(o, { dize: d.dize, mod: d.mod, renk: v.renk, no: i + 1 }, [], secenekler)));
  acilir.replaceChildren(serit, govde);
  acilir.hidden = false;
  durum.fareOynadi = false;
  satir.classList.add("acik");
  durum.menu = { satir, sabit, secenekler, secili: -1 };

  // Başlığın boş tarafına açılır, başlığı örtmez; uzun menü ekrana sığmazsa sütunlara bölünür
  const r = satir.getBoundingClientRect();
  const bosluk = 8;
  const sag = innerWidth - r.right - 6 - bosluk;
  const sol = r.left - 6 - bosluk;
  const yer = Math.max(sag, sol);
  acilir.style.left = acilir.style.top = "0px";   // genişlik eski konumdan etkilenmeden ölçülsün
  acilir.style.maxWidth = Math.min(720 * (durum.sigdir || 1), yer) + "px";
  acilir.style.width = acilir.style.fontSize = acilir.style.maxHeight = govde.style.columnCount = "";
  const yukseklik = innerHeight - 2 * bosluk;
  if (acilir.scrollHeight > yukseklik) {
    const sutun = Math.min(3, Math.ceil(acilir.scrollHeight / (yukseklik - 40)));
    acilir.style.maxWidth = yer + "px";
    acilir.style.width = Math.min(yer, sutun * 440 * (durum.sigdir || 1)) + "px";
    govde.style.columnCount = sutun;
    // Hâlâ sığmıyorsa yazı biraz küçülür (en fazla %35); yine sığmazsa kutu içinde kaydırılır
    const yazi = parseFloat(getComputedStyle(acilir).fontSize);
    for (let k = 1; k <= 4 && acilir.scrollHeight > yukseklik; k++) acilir.style.fontSize = yazi * (1 - k * 0.0875) + "px";
  }
  let a = acilir.getBoundingClientRect();
  if (yer < 300) {
    // Yanlarda yer yok (ör. tek sekme ekranı kaplıyor): başlığın altına, sığmazsa üstüne açılır
    acilir.style.maxWidth = innerWidth - 2 * bosluk + "px";
    acilir.style.width = Math.min(innerWidth - 2 * bosluk, Math.max(r.width, 600 * (durum.sigdir || 1))) + "px";
    a = acilir.getBoundingClientRect();
    const x = Math.max(bosluk, Math.min(r.left, innerWidth - a.width - bosluk));
    const asagi = innerHeight - r.bottom - 4 - bosluk;
    const y = a.height <= asagi || asagi >= r.top - 4 - bosluk ? r.bottom + 4 : Math.max(bosluk, r.top - 4 - a.height);
    acilir.style.left = x + "px";
    acilir.style.top = y + "px";
    acilir.style.maxHeight = (y > r.top ? innerHeight - y - bosluk : r.top - 4 - y) + "px";
    return;
  }
  const x = sag >= a.width || sag >= sol ? r.right + 6 : r.left - 6 - a.width;
  const y = Math.max(bosluk, Math.min(r.top - 4, innerHeight - a.height - bosluk));
  acilir.style.left = x + "px";
  acilir.style.top = y + "px";
}
function menuyuKapat() {
  clearTimeout(durum.menuZamanlayici);
  if (!durum.menu) return;
  durum.menu.satir.classList.remove("acik");
  durum.menu = null;
  acilir.hidden = true;
  onizlemeyiGizle();
}
function menuyuSonraKapat() {
  clearTimeout(durum.menuZamanlayici);
  if (durum.menu && !durum.menu.sabit) durum.menuZamanlayici = setTimeout(menuyuKapat, 260);
}
function menuSecimi(i) {
  const m = durum.menu;
  m.secenekler[m.secili]?.classList.remove("secili");
  m.secili = i;
  const s = m.secenekler[i];
  if (!s) { onizlemeyiGizle(); return; }
  s.classList.add("secili");
  s.scrollIntoView({ block: "nearest" });
  onizlemeyiGoster(s, 0);
}

// Fare hareketsizken menü açılıp kapanınca tarayıcı imlecin altındaki öğeye "üzerine gelindi" der;
// klavyeyle gezinirken menülerin kendiliğinden değişmemesi için yalnız gerçek fare hareketinden sonra tepki verilir.
let sonFare = [-1, -1];
document.addEventListener("mousemove", (e) => {
  if (e.screenX !== sonFare[0] || e.screenY !== sonFare[1]) durum.fareOynadi = true;
  sonFare = [e.screenX, e.screenY];
}, true);

acilir.addEventListener("mouseenter", () => clearTimeout(durum.menuZamanlayici));
acilir.addEventListener("mouseleave", () => { if (!durum.fareOynadi) return; onizlemeyiGizle(); menuyuSonraKapat(); });
acilir.addEventListener("click", (e) => {
  const s = e.target.closest(".secenek");
  if (!s || !durum.menu) return;
  const i = durum.menu.secenekler.indexOf(s);
  if (i !== -1) menuSecimi(i);
  kopyala(s);
});
acilir.addEventListener("mouseover", (e) => {
  const s = e.target.closest(".secenek");
  if (s && !s.contains(e.relatedTarget) && durum.fareOynadi) onizlemeyiGoster(s);
});
acilir.addEventListener("mouseout", (e) => {
  const s = e.target.closest(".secenek");
  if (s && !s.contains(e.relatedTarget)) onizlemeyiGizle();
});
document.addEventListener("mousedown", (e) => {
  if (durum.menu && !acilir.contains(e.target) && !durum.menu.satir.contains(e.target)) menuyuKapat();
});

// Arama boşken yazı, başlıkların tamamı ekrana sığacak en büyük boyuta ayarlanır (Ctrl+tekerlek bunun üstüne çarpar)
const SIGDIR_ARALIK = [0.8, 1.6];
function dagit() {
  if (!izgara.classList.contains("basliklar")) { yerlestir(); return; }
  const kok = document.documentElement.style;
  const olcek = durum.ayarlar.olcek || 1;
  kok.setProperty("--olcek", 1);
  const sigar = (s) => {
    kok.setProperty("--sigdir", s);
    yerlestir(s);
    return pano.scrollHeight <= pano.clientHeight;
  };
  let [alt, ust] = SIGDIR_ARALIK;
  if (sigar(ust)) {
    alt = ust;
  } else {
    for (let i = 0; i < 7; i++) {
      const orta = (alt + ust) / 2;
      if (sigar(orta)) alt = orta; else ust = orta;
    }
  }
  durum.sigdir = Math.round(alt * 100) / 100;
  kok.setProperty("--sigdir", durum.sigdir);
  kok.setProperty("--olcek", olcek);
  yerlestir();
}

// Sekmeler bölünmeden, sırayla en kısa sütuna yerleşir: her sekme başlığıyla tek blok kalır
function yerlestir(carpan) {
  const sekmeler = durum.sekmeler || [];
  const bosluk = 18;
  const buyukluk = carpan ?? (durum.ayarlar.olcek || 1) * (durum.sigdir || 1);
  const genislik = (izgara.classList.contains("basliklar") ? 380 : 340) * buyukluk;
  const n = Math.max(1, Math.min(sekmeler.length, Math.floor((izgara.clientWidth + bosluk) / (genislik + bosluk))));
  const sutunlar = Array.from({ length: n }, () => el("div", "sutun"));
  izgara.replaceChildren(...sutunlar);
  for (const kap of sekmeler) {
    const hedef = sutunlar.reduce((a, b) => (b.offsetHeight < a.offsetHeight ? b : a));
    hedef.append(kap);
  }
}
let dagitZamanlayici = 0;
window.addEventListener("resize", () => {
  menuyuKapat();
  clearTimeout(dagitZamanlayici);
  dagitZamanlayici = setTimeout(dagit, 120);
});

function vurgula(span, kelimeler) {
  const metin = span.textContent;
  const katli = katla(metin);
  const araliklar = [];
  for (const k of kelimeler) {
    let i = katli.indexOf(k);
    while (i !== -1) { araliklar.push([i, i + k.length]); i = katli.indexOf(k, i + k.length); }
  }
  if (!araliklar.length) return;
  araliklar.sort((a, b) => a[0] - b[0]);
  const parcalar = [];
  let son = 0;
  for (const [b, s] of araliklar) {
    if (s <= son) continue;
    const bas = Math.max(b, son);
    parcalar.push(document.createTextNode(metin.slice(son, bas)));
    parcalar.push(el("mark", "", metin.slice(bas, s)));
    son = s;
  }
  parcalar.push(document.createTextNode(metin.slice(son)));
  span.replaceChildren(...parcalar);
}

arama.addEventListener("input", () => {
  ciz();
  pano.scrollTop = 0;
  onizlemeyiGizle();
});

// ------------------------------------------------------------ seçim ve kopyalama
function secimiYap(i, kaydir = true) {
  durum.satirlar[durum.secili]?.classList.remove("secili");
  durum.secili = i;
  const satir = durum.satirlar[i];
  if (!satir) { onizlemeyiGizle(); menuyuKapat(); return; }
  satir.classList.add("secili");
  if (kaydir) {
    satir.scrollIntoView({ block: "nearest" });
    if (satir._veri.menu) {
      onizlemeyiGizle();
      menuyuAc(satir, false);
    } else {
      menuyuKapat();
      onizlemeyiGoster(satir, 0);
    }
  }
}

async function kopyala(satir) {
  const v = satir._veri;
  let tamam = false;
  try { tamam = await window.pywebview.api.kopyala(v.metin); } catch (_) { tamam = false; }
  if (!tamam) {
    durumYaz("Kopyalanamadı: pano şu an başka bir program tarafından kullanılıyor. Bir kez daha deneyin.", "hata");
    return;
  }
  satir.classList.remove("kopyalandi");
  void satir.offsetWidth; // animasyonu yeniden başlat
  satir.classList.add("kopyalandi");
  const tekSatir = v.metin.replace(/\s+/g, " ");
  durumYaz(`Kopyalandı: ${tekSatir.length > 90 ? tekSatir.slice(0, 90) + "…" : tekSatir}`, "basarili");
  if (durum.ayarlar.kopyalayinca_gizle) setTimeout(() => window.pywebview.api.gizle(), 350);
}

function durumYaz(metin, tur = "") {
  const d = $("#durum");
  d.textContent = metin;
  d.className = "durum " + tur;
  clearTimeout(durum.durumZamanlayici);
  durum.durumZamanlayici = setTimeout(() => { d.textContent = ""; d.className = "durum"; }, 4000);
}

pano.addEventListener("click", (e) => {
  const satir = e.target.closest(".secenek");
  if (!satir) return;
  const i = durum.satirlar.indexOf(satir);
  if (i !== -1) secimiYap(i, false);
  if (satir._veri.menu) {
    if (durum.menu && durum.menu.satir === satir && durum.menu.sabit) menuyuKapat();
    else menuyuAc(satir, true);
    return;
  }
  kopyala(satir);
});

// ------------------------------------------------------------ önizleme (tam metin)
function onizlemeyiGoster(satir, gecikme = 380) {
  clearTimeout(durum.onizlemeZamanlayici);
  durum.onizlemeZamanlayici = setTimeout(() => {
    const v = satir._veri;
    onizleme.style.setProperty("--renk", v.renk);
    onizleme.querySelector(".onizleme-baslik").textContent = v.tek ? v.dize : `${v.dize}  ›  ${v.no}. ${v.komut || v.aciklama}`;
    onizleme.querySelector(".onizleme-metin").textContent = v.metin;
    onizleme.hidden = false;
    const r = satir.getBoundingClientRect();
    const o = onizleme.getBoundingClientRect();
    const bosluk = 8;
    // Açılır menüdeki seçenek: önizleme menünün yanına, seçenekleri örtmesin
    if (acilir.contains(satir)) {
      const a = acilir.getBoundingClientRect();
      let x = a.right + 8;
      if (x + o.width > innerWidth - bosluk) x = a.left - o.width - 8;
      if (x >= bosluk) {
        onizleme.style.left = x + "px";
        onizleme.style.top = Math.max(bosluk, Math.min(r.top, innerHeight - o.height - bosluk)) + "px";
        return;
      }
    }
    let x = Math.min(r.left + 30, innerWidth - o.width - bosluk);
    let y = r.bottom + 6;
    if (y + o.height > innerHeight - bosluk) y = Math.max(bosluk, r.top - o.height - 6);
    onizleme.style.left = Math.max(bosluk, x) + "px";
    onizleme.style.top = y + "px";
  }, gecikme);
}
function onizlemeyiGizle() {
  clearTimeout(durum.onizlemeZamanlayici);
  onizleme.hidden = true;
}
pano.addEventListener("mouseover", (e) => {
  const satir = e.target.closest(".secenek");
  if (!satir || satir.contains(e.relatedTarget) || !durum.fareOynadi) return;
  if (satir._veri.menu) {
    onizlemeyiGizle();
    clearTimeout(durum.menuZamanlayici);
    if (!durum.menu || !durum.menu.sabit) durum.menuZamanlayici = setTimeout(() => menuyuAc(satir, false), 140);
  } else {
    menuyuSonraKapat();
    onizlemeyiGoster(satir);
  }
});
pano.addEventListener("mouseout", (e) => {
  const satir = e.target.closest(".secenek");
  if (!satir || satir.contains(e.relatedTarget) || !durum.fareOynadi) return;
  if (satir._veri.menu) {
    if (acilir.contains(e.relatedTarget)) return;
    clearTimeout(durum.menuZamanlayici);
    if (durum.menu && durum.menu.satir === satir) menuyuSonraKapat();
  } else {
    onizlemeyiGizle();
  }
});
pano.addEventListener("scroll", () => { onizlemeyiGizle(); menuyuKapat(); }, { passive: true });

// ------------------------------------------------------------ klavye
document.addEventListener("keydown", (e) => {
  const k = e.key;
  durum.fareOynadi = false;
  const m = durum.menu;
  const menude = m && m.secili !== -1;   // klavye açılır menünün içinde
  if (k === "ArrowDown" || k === "ArrowUp") {
    e.preventDefault();
    const yon = k === "ArrowDown" ? 1 : -1;
    if (menude) {
      const n = m.secenekler.length;
      menuSecimi((m.secili + yon + n) % n);
      return;
    }
    if (!durum.satirlar.length) return;
    const n = durum.satirlar.length;
    secimiYap(durum.secili === -1 ? (yon > 0 ? 0 : n - 1) : (durum.secili + yon + n) % n);
  } else if (k === "ArrowRight" && !arama.value && durum.menu) {
    e.preventDefault();
    if (!menude) menuSecimi(0);
  } else if (k === "ArrowLeft" && menude) {
    e.preventDefault();
    menuSecimi(-1);
    onizlemeyiGizle();
  } else if (k === "Enter") {
    e.preventDefault();
    if (menude) { kopyala(m.secenekler[m.secili]); return; }
    const satir = durum.satirlar[durum.secili === -1 ? 0 : durum.secili];
    if (!satir || (durum.secili === -1 && !arama.value.trim())) return;
    if (satir._veri.menu) { menuyuAc(satir, false); menuSecimi(0); return; }
    kopyala(satir);
  } else if (k === "Escape") {
    e.preventDefault();
    onizlemeyiGizle();
    if (arama.value) { arama.value = ""; arama.dispatchEvent(new Event("input")); }
    else if (durum.menu) menuyuKapat();
    else if (durum.secili !== -1) secimiYap(-1);
    else window.pywebview.api.gizle();
  } else if (k === "F11") {
    e.preventDefault();
    window.pywebview.api.tam_ekran();
  } else if (e.ctrlKey && (k === "+" || k === "=" || k === "-" || k === "0")) {
    e.preventDefault();
    olcekle(k === "0" ? 0 : (k === "-" ? -1 : 1));
  } else if (k === "F5" || k === "F3" || k === "F7" || (e.ctrlKey && "rpfgjuso".includes(k.toLowerCase()))) {
    e.preventDefault(); // tarayıcı kısayolları (yenile, yazdır, bul...) bu pencerede işe yaramaz
  } else if (document.activeElement !== arama && k.length === 1 && !e.ctrlKey && !e.altKey) {
    arama.focus();
  }
});
document.addEventListener("contextmenu", (e) => e.preventDefault());

// Yazmaya başlamak için hiçbir yere tıklamak gerekmesin: arama kutusu hep odakta
arama.addEventListener("blur", () => setTimeout(() => {
  if (!document.activeElement || document.activeElement === document.body) arama.focus();
}, 0));
window.addEventListener("focus", () => arama.focus());
document.addEventListener("mouseup", () => {
  if (!getSelection().toString()) arama.focus({ preventScroll: true });
});

// ------------------------------------------------------------ yazı boyutu
function olcekle(adim) {
  let o = durum.ayarlar.olcek || 1;
  o = adim === 0 ? 1 : Math.round(Math.min(2, Math.max(0.7, o + adim * 0.1)) * 10) / 10;
  durum.ayarlar.olcek = o;
  document.documentElement.style.setProperty("--olcek", o);
  menuyuKapat();
  dagit();
  durumYaz(`Yazı boyutu: %${Math.round(o * 100)}`);
  window.pywebview.api.ayar_degistir("olcek", o);
}
document.addEventListener("wheel", (e) => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  olcekle(e.deltaY < 0 ? 1 : -1);
}, { passive: false });

// ------------------------------------------------------------ ayar düğmeleri
function anahtarlariGuncelle() {
  document.querySelectorAll(".anahtar").forEach((b) => {
    b.setAttribute("aria-pressed", durum.ayarlar[b.dataset.ayar] ? "true" : "false");
  });
}
document.querySelectorAll(".anahtar").forEach((b) => {
  b.addEventListener("click", async () => {
    const ad = b.dataset.ayar;
    const yeni = !durum.ayarlar[ad];
    const sonuc = await window.pywebview.api.ayar_degistir(ad, yeni);
    if (sonuc && sonuc.tamam) {
      durum.ayarlar[ad] = "deger" in sonuc ? sonuc.deger : yeni;
      anahtarlariGuncelle();
      if (sonuc.mesaj) durumYaz(sonuc.mesaj, "basarili");
    } else if (sonuc && sonuc.mesaj) {
      durumYaz(sonuc.mesaj, "hata");
    }
    arama.focus();
  });
});
// Başlangıç kısayolunu kullanıcı Explorer'da koyar/siler: pano öne geldikçe düğmeyi gerçeğe eşitle
window.addEventListener("focus", async () => {
  if (!window.pywebview || !window.pywebview.api) return;
  const acik = await window.pywebview.api.acilis_durumu();
  if (acik !== durum.ayarlar.acilista) { durum.ayarlar.acilista = acik; anahtarlariGuncelle(); }
});
$("#dosyayi-ac").addEventListener("click", async () => {
  const sonuc = await window.pywebview.api.dosyayi_ac();
  if (sonuc && sonuc.mesaj) durumYaz(sonuc.mesaj, sonuc.tamam ? "" : "hata");
  arama.focus();
});

// ------------------------------------------------------------ Python tarafından çağrılır
window.Pano = {
  yukle(veri) {
    durum.veri = veri;
    const u = $("#uyari");
    if (veri.uyarilar && veri.uyarilar.length) {
      u.textContent = veri.uyarilar.join("\n");
      u.hidden = false;
    } else {
      u.hidden = true;
    }
    ciz();
  },
  ayarlar(a) {
    durum.ayarlar = a;
    document.documentElement.style.setProperty("--olcek", a.olcek || 1);
    anahtarlariGuncelle();
  },
  bildir(metin, tur) { durumYaz(metin, tur); },
  odakla() { arama.focus(); },
};

async function basla() {
  if (basla.oldu) return;
  basla.oldu = true;
  try {
    const ilk = await window.pywebview.api.baslangic();
    window.Pano.ayarlar(ilk.ayarlar);
    window.Pano.yukle(ilk.veri);
  } catch (e) {
    window.pywebview.api.gunluge_yaz(String(e && e.stack || e));
  }
  arama.focus();
  window.pywebview.api.hazir(); // her durumda pencere görünsün
}
// Köprü bu betikten önce hazır olabilir; olayı kaçırmamak için ikisine de bak
if (window.pywebview && window.pywebview.api && window.pywebview.api.baslangic) basla();
else window.addEventListener("pywebviewready", basla);
