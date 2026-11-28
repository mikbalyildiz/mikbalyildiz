"""Profil README kartlarını (istatistik, dil, seri ve katkı grafiği) GitHub API'den üretir.

Paylaşımlı github-readme-stats sunucusunun önbellek/istek sınırı sorunlarını
ortadan kaldırmak için kartlar her gün bu repoda yeniden oluşturulur.
"""
import datetime
import json
import re
import os
import urllib.request
from html import escape

KULLANICI = os.environ.get("KULLANICI", "mikbalyildiz")
TOKEN = os.environ["GITHUB_TOKEN"]
CIKTI = "profile"

GENISLIK = 860  # README sütununu tam dolduracak genişlik (img width="100%")
BG, BASLIK, METIN, VURGU, KUTU = "#0f2027", "#2C9AB7", "#ffffff", "#2C9AB7", "#16313b"

SORGU = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def graphql(degiskenler):
    istek = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": SORGU, "variables": degiskenler}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(istek) as yanit:
        veri = json.load(yanit)
    if "errors" in veri:
        raise SystemExit(f"GraphQL hatası: {veri['errors']}")
    return veri["data"]["user"]


def verileri_topla():
    yildiz, diller, cursor, ilk = 0, {}, None, None
    while True:
        kullanici = graphql({"login": KULLANICI, "cursor": cursor})
        ilk = ilk or kullanici
        repolar = kullanici["repositories"]
        for repo in repolar["nodes"]:
            yildiz += repo["stargazerCount"]
            for kenar in repo["languages"]["edges"]:
                ad = kenar["node"]["name"]
                renk = kenar["node"]["color"] or "#888888"
                onceki = diller.get(ad, (0, renk))[0]
                diller[ad] = (onceki + kenar["size"], renk)
        if not repolar["pageInfo"]["hasNextPage"]:
            break
        cursor = repolar["pageInfo"]["endCursor"]
    katki = ilk["contributionsCollection"]
    takvim = katki["contributionCalendar"]
    gunler = [g for h in takvim["weeks"] for g in h["contributionDays"]]
    return {
        "gunler": gunler,
        "yillik": takvim["totalContributions"],
        "ad": ilk["name"] or KULLANICI,
        "yildiz": yildiz,
        "commit": katki["totalCommitContributions"] + katki["restrictedContributionsCount"],
        "issue": ilk["issues"]["totalCount"],
        "diller": diller,
    }


def istatistik_karti(v):
    return kutulu_kart("GitHub İstatistikleri · Stats", [
        ("⭐", v["yildiz"], "Stars", "(Toplam Yıldız)"),
        ("📝", v["commit"], "Commits", "(Kod Kaydı · son 1 yıl)"),
        ("🐞", v["issue"], "Issues", "(Sorun Bildirimi)"),
    ])


def dil_karti(v):
    W = GENISLIK
    toplam = sum(b for b, _ in v["diller"].values()) or 1
    diller = sorted(v["diller"].items(), key=lambda x: -x[1][0])[:8]
    cubuk, x, bar = "", 24.0, W - 48
    for _, (boyut, renk) in diller:
        w = bar * boyut / toplam
        cubuk += f'<rect x="{x:.1f}" y="48" width="{w:.1f}" height="10" fill="{renk}"/>'
        x += w
    etiket, sutun = "", 4
    for i, (ad, (boyut, renk)) in enumerate(diller):
        ex, ey = 24 + (i % sutun) * (bar / sutun), 86 + (i // sutun) * 26
        etiket += (f'<circle cx="{ex + 6:.1f}" cy="{ey - 5}" r="6" fill="{renk}"/>'
                   f'<text x="{ex + 18:.1f}" y="{ey}" class="m">{escape(ad)} <tspan class="y">{100 * boyut / toplam:.1f}%</tspan></text>')
    h = 76 + ((len(diller) + sutun - 1) // sutun) * 26
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}">
<style>.t{{font:600 18px 'Segoe UI',Ubuntu,sans-serif;fill:{BASLIK}}}.m{{font:600 15px 'Segoe UI',Ubuntu,sans-serif;fill:{METIN}}}.y{{font-weight:400;fill:#9fb3bd}}</style>
<rect width="{W}" height="{h}" rx="8" fill="{BG}"/>
<text x="24" y="34" class="t">En Çok Kullanılan Diller · Languages</text>
<clipPath id="c"><rect x="24" y="48" width="{bar}" height="10" rx="5"/></clipPath>
<g clip-path="url(#c)">{cubuk}</g>
{etiket}
</svg>"""


def seriler(gunler):
    """Güncel ve en uzun katkı serisini (gün) hesaplar."""
    en_uzun = sayac = 0
    for g in gunler:
        sayac = sayac + 1 if g["contributionCount"] > 0 else 0
        en_uzun = max(en_uzun, sayac)
    guncel = 0
    sirali = list(gunler)
    # Bugün henüz katkı yoksa seri bozulmuş sayılmaz, dünden geriye sayılır.
    if sirali and sirali[-1]["contributionCount"] == 0:
        sirali = sirali[:-1]
    for g in reversed(sirali):
        if g["contributionCount"] == 0:
            break
        guncel += 1
    return guncel, en_uzun


def kutulu_kart(baslik, kutular):
    """Başlık + yan yana kompakt kutucuklar (ikon, büyük sayı, İngilizce/Türkçe etiket)."""
    W, bosluk = GENISLIK, 14
    kw = (W - 48 - bosluk * (len(kutular) - 1)) / len(kutular)
    govde = ""
    for i, (ikon, deger, en, tr) in enumerate(kutular):
        x = 24 + i * (kw + bosluk)
        govde += f"""<g class="k" style="animation-delay:{i * 150}ms">
<rect x="{x:.1f}" y="50" width="{kw:.1f}" height="64" rx="10" fill="{KUTU}" stroke="{VURGU}" stroke-opacity="0.35"/>
<text x="{x + 18:.1f}" y="91" font-size="20">{ikon}</text>
<text x="{x + 52:.1f}" y="96" class="d">{deger}</text>
<text x="{x + kw - 16:.1f}" y="78" text-anchor="end" class="m">{escape(en)}</text>
<text x="{x + kw - 16:.1f}" y="97" text-anchor="end" class="s">{escape(tr)}</text>
</g>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="130" viewBox="0 0 {W} 130">
<style>.t{{font:600 18px 'Segoe UI',Ubuntu,sans-serif;fill:{BASLIK}}}.d{{font:800 30px 'Segoe UI',Ubuntu,sans-serif;fill:{VURGU}}}.m{{font:600 14px 'Segoe UI',Ubuntu,sans-serif;fill:{METIN}}}.s{{font:400 11.5px 'Segoe UI',Ubuntu,sans-serif;fill:#9fb3bd}}.k{{opacity:0;animation:g .6s ease-out forwards}}@keyframes g{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:translateY(0)}}}}</style>
<rect width="{W}" height="130" rx="8" fill="{BG}"/>
<text x="24" y="34" class="t">{escape(baslik)}</text>
{govde}
</svg>"""


def seri_karti(v):
    guncel, en_uzun = seriler(v["gunler"])
    return kutulu_kart("Katkı Serisi · Streak", [
        ("🔥", guncel, "Current", "(Güncel Seri · gün)"),
        ("🏆", en_uzun, "Longest", "(En Uzun Seri · gün)"),
        ("📅", v["yillik"], "Contributions", "(Son 1 Yıl Katkı)"),
    ])


AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def nokta_etiketleri(nokta, degerler):
    """Her noktaya küçük bir daire ve değerini yazar.

    GitHub README'de SVG'ler <img> olarak gösterildiği için üstüne gelince açılan
    baloncuklar çalışmaz; sayılar bu yüzden doğrudan grafiğin üstüne yazılır.
    Nokta çoksa yalnızca tepe noktaları ve son nokta etiketlenir.
    """
    cok = len(nokta) > 45
    cikti = ""
    for i, ((x, y), d) in enumerate(zip(nokta, degerler)):
        onceki = degerler[i - 1] if i > 0 else -1
        sonraki = degerler[i + 1] if i + 1 < len(degerler) else -1
        tepe = d >= onceki and d >= sonraki
        son = i == len(nokta) - 1
        if d == 0 and not son:
            continue
        if cok and not (tepe or son):
            continue
        gecikme = 0.4 + 1.8 * i / max(len(nokta) - 1, 1)
        cikti += (f'<g class="n" style="animation-delay:{gecikme:.2f}s">'
                  f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{BG}" stroke="{VURGU}" stroke-width="2"/>'
                  f'<text x="{x:.1f}" y="{y - 9:.1f}" class="nd" text-anchor="middle">{d}</text></g>')
    return cikti


def ozet_metni(parcalar, G):
    icerik = " · ".join(f'{ad} <tspan class="v">{deger}</tspan>' for ad, deger in parcalar)
    return f'<text x="{G - 24}" y="34" text-anchor="end" class="o">{icerik}</text>'


NOKTA_STIL = (".nd{{font:700 11px 'Segoe UI',Ubuntu,sans-serif;fill:{m}}}"
              ".o{{font:400 13px 'Segoe UI',Ubuntu,sans-serif;fill:#9fb3bd}}.v{{font-weight:700;fill:{m}}}"
              ".n{{opacity:0;animation:belir .4s ease-out forwards}}")


def katki_grafigi(v):
    """Katkıları kendini çizen bir alan grafiğiyle gösterir (kısa dönemde günlük, uzunda haftalık)."""
    gunler = v["gunler"]
    # İlk katkıdan önceki boş dönemi kırp ki grafik çerçeveyi doldursun (en az 14 gün).
    ilk = next((i for i, g in enumerate(gunler) if g["contributionCount"] > 0), len(gunler))
    gunler = gunler[max(0, min(ilk, len(gunler) - 14) - 1):]
    if len(gunler) <= 120:  # kısa dönem: gün gün
        haftalar = [(g["date"], g["contributionCount"]) for g in gunler]
        gunluk = True
    else:  # uzun dönem: haftalık toplam
        haftalar = [(gunler[i]["date"], sum(g["contributionCount"] for g in gunler[i:i + 7]))
                    for i in range(0, len(gunler), 7)]
        gunluk = False
    G, Y, sol, sag, ust, alt = GENISLIK, 190, 44, 24, 66, 32
    en_cok = max((t for _, t in haftalar), default=0) or 1
    adim = (G - sol - sag) / max(len(haftalar) - 1, 1)
    nokta = [(sol + i * adim, Y - alt - (Y - ust - alt) * t / en_cok) for i, (_, t) in enumerate(haftalar)]
    cizgi = " ".join(f"{x:.1f},{y:.1f}" for x, y in nokta)
    alan = f"{sol},{Y - alt} {cizgi} {nokta[-1][0]:.1f},{Y - alt}" if nokta else ""
    etiket = ""
    if gunluk:
        aralik = max(1, len(haftalar) // 7)
        for i, (tarih, _) in enumerate(haftalar):
            if i % aralik == 0 and sol + i * adim < G - sag - 30:
                etiket += f'<text x="{sol + i * adim:.1f}" y="{Y - 14}" class="e" text-anchor="middle">{int(tarih[8:10])} {AYLAR[int(tarih[5:7]) - 1]}</text>'
    else:
        onceki_ay = None
        for i, (tarih, _) in enumerate(haftalar):
            ay = int(tarih[5:7])
            if ay != onceki_ay:
                if onceki_ay is not None:
                    etiket += f'<text x="{sol + i * adim:.1f}" y="{Y - 14}" class="e" text-anchor="middle">{AYLAR[ay - 1]}</text>'
                onceki_ay = ay
    son_gun = v["gunler"][-1] if v["gunler"] else {"date": "2000-01-01", "contributionCount": 0}
    ozet = ozet_metni([
        (f'{int(son_gun["date"][8:10])} {AYLAR[int(son_gun["date"][5:7]) - 1]}', f'+{son_gun["contributionCount"]}'),
        ("Son 7 gün", f'+{sum(g["contributionCount"] for g in v["gunler"][-7:])}'),
        ("Son 1 yıl", v["yillik"]),
    ], G)
    noktalar = nokta_etiketleri(nokta, [t for _, t in haftalar])
    stil = NOKTA_STIL.format(m=METIN)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{G}" height="{Y}" viewBox="0 0 {G} {Y}">
<style>.t{{font:600 18px 'Segoe UI',Ubuntu,sans-serif;fill:{BASLIK}}}.e{{font:400 12px 'Segoe UI',Ubuntu,sans-serif;fill:#9fb3bd}}
.c{{stroke-dasharray:1;stroke-dashoffset:1;animation:ciz 2.2s ease-out forwards}}
.a{{opacity:0;animation:belir 1s ease-out 1.4s forwards}}
@keyframes ciz{{to{{stroke-dashoffset:0}}}}@keyframes belir{{to{{opacity:1}}}}{stil}</style>
<defs><linearGradient id="dg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{VURGU}" stop-opacity="0.45"/><stop offset="1" stop-color="{VURGU}" stop-opacity="0"/></linearGradient></defs>
<rect width="{G}" height="{Y}" rx="8" fill="{BG}"/>
<text x="24" y="34" class="t">Katkı Grafiği · Contributions</text>
{ozet}
<line x1="{sol}" y1="{Y - alt}" x2="{G - sag}" y2="{Y - alt}" stroke="#2a4652"/>
<polygon class="a" points="{alan}" fill="url(#dg)"/>
<polyline class="c" pathLength="1" points="{cizgi}" fill="none" stroke="{VURGU}" stroke-width="2.2" stroke-linejoin="round"/>
{noktalar}
{etiket}
</svg>"""


def goruntulenme_kaydet():
    """Profil sayacının (komarev) toplamını okur, günlük geçmişe yazar.

    Sayaç yalnızca toplam verdiği için günlük ziyaret, ardışık günlerin farkından çıkar.
    Not: bu okuma da sayacı 1 artırır.
    """
    yol = os.path.join(CIKTI, "views.json")
    try:
        with open(yol, encoding="utf-8") as f:
            gecmis = json.load(f)
    except FileNotFoundError:
        gecmis = {}
    istek = urllib.request.Request(
        f"https://komarev.com/ghpvc/?username={KULLANICI}&style=flat",
        headers={"User-Agent": "profil-kartlari"},
    )
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        svg = yanit.read().decode("utf-8", "replace")
    sayilar = re.findall(r">\s*([\d.,]+)\s*<", svg)
    if not sayilar:
        raise ValueError("Sayaçta sayı bulunamadı")
    toplam = int(re.sub(r"[.,]", "", sayilar[-1]))
    gecmis[datetime.date.today().isoformat()] = toplam
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(gecmis.items())), f, indent=1)
    return gecmis


def goruntulenme_grafigi(gecmis):
    """Son 30 günün günlük profil görüntülenmesini ince bir grafikle gösterir."""
    tarihler = sorted(gecmis)
    gunluk = [(t, max(0, gecmis[t] - gecmis[o])) for o, t in zip(tarihler, tarihler[1:])][-30:]
    toplam = gecmis[tarihler[-1]] if tarihler else 0
    bugun = gunluk[-1][1] if gunluk else 0
    hafta = sum(d for _, d in gunluk[-7:])
    G, Y, sol, sag, ust, alt = GENISLIK, 160, 44, 24, 64, 30
    ozet = ozet_metni([("Son 24 saat", f"+{bugun}"), ("Son 7 gün", f"+{hafta}"), ("Toplam", toplam)], G)
    if not gunluk:
        icerik = (f'<text x="{G / 2}" y="{(ust + Y - alt) / 2 + 6}" text-anchor="middle" class="o">'
                  f'Günlük veri toplanıyor · grafik birkaç gün içinde dolacak</text>')
    else:
        en_cok = max(d for _, d in gunluk) or 1
        adim = (G - sol - sag) / max(len(gunluk) - 1, 1)
        nokta = [(sol + i * adim, Y - alt - (Y - ust - alt) * d / en_cok) for i, (_, d) in enumerate(gunluk)]
        if len(nokta) == 1:  # tek gün: noktayı sağ uca koy
            nokta = [(G - sag, nokta[0][1])]
        cizgi = " ".join(f"{x:.1f},{y:.1f}" for x, y in nokta)
        alan = f"{sol},{Y - alt} {cizgi} {nokta[-1][0]:.1f},{Y - alt}" if len(nokta) > 1 else ""
        aralik = max(1, len(gunluk) // 7)
        etiket = "".join(
            f'<text x="{sol + i * adim:.1f}" y="{Y - 10}" class="e" text-anchor="middle">{int(t[8:10])} {AYLAR[int(t[5:7]) - 1]}</text>'
            for i, (t, _) in enumerate(gunluk) if i % aralik == 0 and sol + i * adim < G - sag - 30)
        if len(gunluk) == 1:
            t = gunluk[0][0]
            etiket = (f'<text x="{G - sag}" y="{Y - 10}" class="e" text-anchor="end">{int(t[8:10])} {AYLAR[int(t[5:7]) - 1]}</text>'
                      f'<text x="{(sol + G - sag) / 2}" y="{(ust + Y - alt) / 2 + 6}" text-anchor="middle" class="o">'
                      f'Günlük veri toplanıyor · grafik birkaç gün içinde dolacak</text>')
        icerik = f"""<line x1="{sol}" y1="{Y - alt}" x2="{G - sag}" y2="{Y - alt}" stroke="#2a4652"/>
<polygon class="a" points="{alan}" fill="url(#vg)"/>
<polyline class="c" pathLength="1" points="{cizgi}" fill="none" stroke="{VURGU}" stroke-width="2.2" stroke-linejoin="round"/>
{nokta_etiketleri(nokta, [d for _, d in gunluk])}
{etiket}"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{G}" height="{Y}" viewBox="0 0 {G} {Y}">
<style>.t{{font:600 18px 'Segoe UI',Ubuntu,sans-serif;fill:{BASLIK}}}.e{{font:400 12px 'Segoe UI',Ubuntu,sans-serif;fill:#9fb3bd}}
.c{{stroke-dasharray:1;stroke-dashoffset:1;animation:ciz 2.2s ease-out forwards}}
.a{{opacity:0;animation:belir 1s ease-out 1.4s forwards}}
@keyframes ciz{{to{{stroke-dashoffset:0}}}}@keyframes belir{{to{{opacity:1}}}}{NOKTA_STIL.format(m=METIN)}</style>
<defs><linearGradient id="vg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{VURGU}" stop-opacity="0.45"/><stop offset="1" stop-color="{VURGU}" stop-opacity="0"/></linearGradient></defs>
<rect width="{G}" height="{Y}" rx="8" fill="{BG}"/>
<text x="24" y="34" class="t">Profil Görüntülenme · Views</text>
{ozet}
{icerik}
</svg>"""


def main():
    v = verileri_topla()
    os.makedirs(CIKTI, exist_ok=True)
    for ad, svg in [("stats.svg", istatistik_karti(v)), ("top-langs.svg", dil_karti(v)),
                    ("streak.svg", seri_karti(v)), ("activity.svg", katki_grafigi(v))]:
        with open(os.path.join(CIKTI, ad), "w", encoding="utf-8") as f:
            f.write(svg)
    try:
        gecmis = goruntulenme_kaydet()
        with open(os.path.join(CIKTI, "views.svg"), "w", encoding="utf-8") as f:
            f.write(goruntulenme_grafigi(gecmis))
    except Exception as hata:  # sayaç erişilemezse diğer kartlar yine güncellensin
        print(f"Görüntülenme okunamadı: {hata}")
    print(f"Toplam yıldız: {v['yildiz']} · commit: {v['commit']}")


if __name__ == "__main__":
    main()
