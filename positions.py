"""Met à jour index.html : poids, total, projection et dividendes.

Les quantités viennent du secret GitHub POSITIONS et ne sont jamais écrites
dans le dépôt. Sans ce secret, le programme vérifie seulement les cours.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

# code boursier : (ligne du camembert, cours en euros relevé fin 2026, pour contrôle)
TITRES = {
    "AI.PA": ("Air Liquide", 185.84), "TTE.PA": ("TotalEnergies", 80.45),
    "HO.PA": ("Thales", 288.70), "NXI.PA": ("Nexity", 5.09),
    "ALKAL.PA": ("Kalray", 3.77), "ALKLH.PA": ("Klea Holding", 0.14),
    "PSP5.PA": ("ETF S&P 500", 60.70), "PUST.PA": ("ETF Nasdaq-100", 103.70),
    "GOOGL": ("Alphabet", 271.75), "GOOG": ("Alphabet", 264.70),
    "AAPL": ("Apple", 320.25), "AVGO": ("Broadcom", 371.60),
    "SPCX": ("SpaceX", 147.80), "TSLA": ("Tesla", 362.30),
    "NVDA": ("NVIDIA", 152.20),
}
REFERENCE = dt.date(2026, 12, 31)
JOURS_DCA = (2, 9, 16, 23)
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
COURTS = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()


def serie(code):
    """Cours de clôture quotidiens {date: cours} et devise, via Yahoo Finance."""
    debut = int(dt.datetime(2026, 11, 1, tzinfo=dt.timezone.utc).timestamp())
    fin = int(dt.datetime.now(dt.timezone.utc).timestamp())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{code}"
           f"?period1={debut}&period2={fin}&interval=1d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    decalage = res["meta"].get("gmtoffset", 0)
    cours = {dt.datetime.fromtimestamp(t + decalage, dt.timezone.utc).date(): c
             for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c}
    return cours, res["meta"]["currency"]


def au(cours, jour):
    """Dernier cours connu à cette date."""
    return cours[max(d for d in cours if d <= jour)]


def cours_en_euros():
    change, _ = serie("EURUSD=X")
    euros, erreurs = {}, []
    for code, (_, repere) in TITRES.items():
        try:
            cours, devise = serie(code)
            if devise == "USD":
                cours = {d: c / au(change, d) for d, c in cours.items()}
            elif devise != "EUR":
                raise ValueError(f"devise inattendue {devise}")
            ecart = au(cours, REFERENCE) / repere
            if not 0.7 < ecart < 1.4:
                raise ValueError(f"cours incohérent avec le relevé (x{ecart:.2f})")
            if (dt.date.today() - max(cours)).days > 10:
                raise ValueError("cours trop ancien")
            euros[code] = cours
            print("ok", code)
        except Exception as e:
            erreurs.append(f"{code} : {e}")
    if erreurs:
        sys.exit("Page inchangée.\n" + "\n".join(erreurs))
    return euros


def achats_dca(pos, cours, aujourdhui):
    """Ajoute aux quantités les achats programmés depuis la date du relevé."""
    q, revient = dict(pos["quantites"]), dict(pos["revient"])
    depense = 0
    depart = dt.date.fromisoformat(pos["date"])
    an, mois = depart.year, depart.month
    while (an, mois) <= (aujourdhui.year, aujourdhui.month):
        for jour in JOURS_DCA:
            prevu = dt.date(an, mois, jour)
            if prevu <= depart:
                continue
            for code, montant in pos["dca"].items():
                seances = [d for d in cours[code] if prevu <= d <= aujourdhui]
                if seances:
                    q[code] = q.get(code, 0) + montant / cours[code][min(seances)]
                    revient[code] = revient.get(code, 0) + montant
                    depense += montant
        an, mois = (an + 1, 1) if mois == 12 else (an, mois + 1)
    # les virements à venir sont inconnus : les espèces ne descendent pas sous zéro
    liquidites = pos["liquidites_pea"] + max(pos["especes_tr"] - depense, 0)
    return q, revient, liquidites



def nombre(x, dec=0):
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def remplace(page, motif, texte):
    page, n = re.subn(motif, lambda m: m[1] + texte + m[2], page, count=1, flags=re.S)
    if n != 1:
        sys.exit(f"Page inchangée : zone introuvable ({motif})")
    return page


def maj(page, valeurs, revient, liquidites, jour):
    titres = sum(valeurs.values())
    total = titres + liquidites
    valeurs = {**valeurs, "Liquidités": liquidites}
    # camembert et légende, de la plus grosse ligne à la plus petite
    m = re.search(r"const D=(\[.*?\]);", page, re.S)
    parts = json.loads(m[1])
    for p in parts:
        p["p"] = round(100 * valeurs[p["n"]] / total, 1)
    parts.sort(key=lambda p: (p["n"] == "Liquidités", -p["p"]))
    page = page[:m.start(1)] + json.dumps(parts, ensure_ascii=False) + page[m.end(1):]
    liste = re.search(r'(<ul class="leg">)(.*?)(</ul>)', page, re.S)
    lignes = re.findall(r"<li>.*?</li>", liste[2], re.S)
    nouvelles = []
    for i, p in enumerate(parts):
        nom = p["n"]
        li = next(x for x in lignes if f"</span>{nom}<b>" in x)
        li = re.sub(r'data-i="\d+"', f'data-i="{i}"', li)
        nouvelles.append(re.sub(r"<b>.*?</b>", f"<b>{nombre(p['p'], 1)} %</b>", li))
    page = page[:liste.start(2)] + "".join(nouvelles) + page[liste.end(2):]
    # liste des positions : poids et plus ou moins-value latente
    bloc = re.search(r'(<ul class="pos">)(.*?)(</ul>)', page, re.S)
    lignes = re.findall(r"<li>.*?</li>", bloc[2], re.S)
    plus_grosse = max(p["p"] for p in parts if p["n"] != "Liquidités")
    rendu = []
    for p in parts:
        if p["n"] == "Liquidités":
            continue
        nom = p["n"]
        li = next(x for x in lignes if re.search(f"<b>{re.escape(nom)}(?: \\(Amundi\\))?</b>", x))
        li = re.sub(r'(<span class="w">)[^<]*', lambda m: m[1] + nombre(p["p"], 1) + " %", li)
        li = re.sub(r"(width:)[\d.]+%", lambda m: f"{m[1]}{100 * p['p'] / plus_grosse:.1f}%", li)
        if ">n.c.<" not in li:
            perf = 100 * (valeurs[p["n"]] / revient[p["n"]] - 1)
            li = re.sub(r'<span class="perf[^"]*">[^<]*</span>',
                        f'<span class="perf {"up" if perf >= 0 else "down"}">'
                        f'{"+" if perf >= 0 else "−"}{nombre(abs(perf), 1)} %</span>', li)
        rendu.append(li)
    page = page[:bloc.start(2)] + "".join(rendu) + page[bloc.end(2):]
    # objectif de 100 000 €
    pct = total / 1000
    page = remplace(page, r'(<div class="big">)\d+ %(</div>)', f"{int(pct)} %")
    page = remplace(page, r'(aria-valuenow=")\d+(")', str(round(total)))
    page = remplace(page, r'(<i style="width:)[\d.]+%(")', f"{min(pct, 100):.2f}%")
    date_courte = f"{jour.day} {COURTS[jour.month - 1]}"
    page = remplace(page, r'(<div class="amounts">).*?(</div>)',
                    f"<span><b>{nombre(total)} €</b>investis au {date_courte}</span>"
                    f"<span><b>{nombre(max(100000 - total, 0))} €</b>restant à parcourir</span>")
    page = remplace(page, r"(<div><b>)\d+ k€(</b><small>en bourse)", f"{round(total / 1000)} k€")
    # dividendes : valeur de chaque ligne x rendement indiqué sur la page
    rang = r'<div class="row"><span>([^<]+)<small>(\w+) · rendement ([\d,]+) %</small></span><b>[^<]*</b></div>'
    divs = sorted(((valeurs[n] * float(r.replace(",", ".")) / 100, n, c, r)
                   for n, c, r in re.findall(rang, page)), reverse=True)
    annuel = sum(d[0] for d in divs)
    bloc = "".join(f'<div class="row"><span>{n}<small>{c} · rendement {r} %</small></span>'
                   f"<b>≈ {nombre(v, 0 if v >= 10 else 1)} €</b></div>" for v, n, c, r in divs)
    page = remplace(page, r'(Par ligne, sur un an</h2>)(?:<div class="row">.*?</div>)+()', bloc)
    page = remplace(page, r"(const B=)[\d.]+(;)", f"{annuel:.2f}")
    page = remplace(page, r'(<div class="big">≈ )[\d ]+( €</div>)', nombre(annuel))
    page = remplace(page, r"(soit environ )\d+( € par mois)", str(round(annuel / 12)))
    page = remplace(page, r"(<footer>Relevé du )[^.]+(\.)", f"{jour.day} {MOIS[jour.month - 1]} {jour.year}")
    return page


if __name__ == "__main__":
    cours = cours_en_euros()
    if not os.environ.get("POSITIONS"):
        print("Cours vérifiés. Secret POSITIONS absent : page inchangée.")
        sys.exit()
    pos = json.loads(os.environ["POSITIONS"])
    aujourdhui = dt.date.today()
    quantites, couts, liquidites = achats_dca(pos, cours, aujourdhui)
    valeurs, revient = {}, {}
    for code, quantite in quantites.items():
        nom = TITRES[code][0]
        valeurs[nom] = valeurs.get(nom, 0) + quantite * au(cours[code], aujourdhui)
        revient[nom] = revient.get(nom, 0) + couts[code]
    with open("index.html", encoding="utf-8") as f:
        page = f.read()
    page = maj(page, valeurs, revient, liquidites, aujourdhui)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page)
    print("Page mise à jour.")
