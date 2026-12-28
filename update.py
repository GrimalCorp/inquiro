"""Remplace l'onglet Actus de index.html par les derniers titres (flux Google Actualités)."""
import re, html, datetime as dt, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

SUJETS = [("Marchés", "CAC 40 bourse"), ("Air Liquide", '"Air Liquide" action'),
          ("TotalEnergies", "TotalEnergies action"), ("Alphabet", "Alphabet Google action bourse"),
          ("Apple", "Apple action bourse"), ("NVIDIA", "Nvidia action bourse"),
          ("Broadcom", "Broadcom action"), ("Thales", "Thales action bourse")]
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
date_fr = lambda d: f"{d.day} {MOIS[d.month-1]} {d.year}"

def lire(requete):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": requete + " when:3d", "hl": "fr", "gl": "FR", "ceid": "FR:fr"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read()

# Un titre n'est gardé que s'il nomme vraiment son sujet.
MOTS = {"Marchés": r"CAC ?40|Bourse|Wall Street", "Air Liquide": r"Air Liquide", "TotalEnergies": r"TotalEnergies",
        "Alphabet": r"Alphabet|Google", "Apple": r"Apple", "NVIDIA": r"Nvidia", "Broadcom": r"Broadcom", "Thales": r"Thal[eè]s"}

def dernier(xml, mots):
    items = []
    for i in ET.fromstring(xml).iter("item"):
        titre, lien = i.findtext("title", ""), i.findtext("link", "")
        source, quand = i.findtext("source", ""), i.findtext("pubDate")
        titre = titre.removesuffix(" - " + source)
        if quand and lien.startswith("https://") and re.search(rf"\b(?:{mots})\b", titre, re.I):
            items.append((parsedate_to_datetime(quand), titre, source, lien))
    return max(items, default=None)

def maj(page, lire=lire, jour=None):
    jour = jour or dt.date.today()
    cartes, vus = [], set()
    for sujet, requete in SUJETS:
        try:
            n = dernier(lire(requete), MOTS[sujet])
        except Exception as e:
            print(f"{sujet} : ignoré ({e})"); continue
        if not n or n[1] in vus:
            continue
        vus.add(n[1]); quand, titre, source, lien = n; e = html.escape
        cartes.append(f'<article class="news"><small>{e(sujet)} · {date_fr(quand)}</small><h3>{e(titre)}</h3>'
                      f'<a href="{e(lien)}" target="_blank" rel="noopener">Lire sur {e(source)}</a></article>')
    if len(cartes) < 3:
        raise SystemExit("Trop peu d'actus récupérées : page laissée telle quelle.")
    bloc = f"<h2>Dernières actualités</h2><p>Titres relevés automatiquement le {date_fr(jour)}.</p>" + "".join(cartes)
    page, n = re.subn(r'(id="v-actus" hidden>).*?(</div>\s*<footer>)',
                      lambda m: m[1] + bloc + m[2], page, flags=re.S)
    if n != 1:
        raise SystemExit("Onglet Actus introuvable.")
    return page

if __name__ == "__main__":
    p = open("index.html", encoding="utf-8").read()
    open("index.html", "w", encoding="utf-8").write(maj(p))
