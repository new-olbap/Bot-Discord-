"""Lit les emails d'alerte Leboncoin, repère les bonnes affaires de PC gamer et les poste sur Discord.

Usage :
    python pc_deals.py              # lit Gmail et poste sur Discord
    python pc_deals.py --essai      # lit Gmail, affiche chaque décision sans rien poster
    python pc_deals.py --eml x.eml  # teste sur un email téléchargé (affiche seulement)
"""
import csv
import email
import imaplib
import json
import re
import sys
import time
import traceback
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from email.policy import default as email_policy
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ICI = Path(__file__).parent

# Annonce non postée si l'un de ces mots apparaît (texte sans accents, en minuscules).
EXCLUS = [
    "hs", "en panne", "pour pieces", "piece detachee", "ne demarre", "ne s allume", "ecran noir",
    "a reparer", "portable", "laptop", "location",
    "sans carte graphique", "sans gpu", "boite vide", "carton vide", "echange uniquement",
]
# Annonce postée mais signalée (-10 points chacun).
ALERTES = {
    "minage": "carte graphique peut-être usée par le minage",
    "mining": "carte graphique peut-être usée par le minage",
    "hp": "PC de marque (HP) : pièces propriétaires, améliorations limitées",
    "dell": "PC de marque (Dell) : pièces propriétaires, améliorations limitées",
    "lenovo": "PC de marque (Lenovo) : pièces propriétaires, améliorations limitées",
    "acer": "PC de marque (Acer) : pièces propriétaires, améliorations limitées",
    "envoi uniquement": "envoi uniquement : risque d'arnaque, préfère la remise en main propre",
    "livraison uniquement": "livraison uniquement : risque d'arnaque, préfère la remise en main propre",
}
# En plus, pour les pièces seules : mémoire de portable ou de serveur, accessoires de carte graphique.
EXCLUS_PIECES = ["sodimm", "so dimm", "ecc", "serveur", "waterblock", "backplate"]
PRIX_SUSPECT = 150  # en dessous, souvent une arnaque ou un PC incomplet


def normaliser(texte):
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9€]+", " ", t)).strip()


def contient(texte_norm, mot):
    return re.search(rf"\b{re.escape(mot)}\b", texte_norm) is not None


def motif(nom):
    """Transforme un nom du tableau ("rtx 3060", "i5 12400f", "ryzen 5 5600") en regex tolérante."""
    t = nom.split()
    if t[0] == "ryzen":  # "ryzen 5 5600", "r5 5600", "ryzen 5600x"
        debut, reste = rf"(?:ryzen\s*{t[1]}|r{t[1]}|ryzen)\s*", t[2:]
    else:  # marque facultative ("3060" seul), sauf "580" seul (un prix) et les RX ("i5 6600" n'est pas une RX 6600)
        debut, reste = rf"(?:{t[0]}\s*){'' if len(t[1]) < 4 or t[0] == 'rx' else '?'}", t[1:]
    corps = r"\s*".join(reste)
    if re.fullmatch(r"\d+f", reste[-1]):  # "12400f" accepte aussi "12400"
        corps = corps[:-1] + "f?"
    if t[0] == "ryzen":
        corps += "x?"  # 5600x ≈ 5600
    garde = "" if reste[-1] in ("ti", "xt", "super") else r"(?!\s*(?:ti|xt|super)\b)"
    return re.compile(rf"\b{debut}{corps}\b{garde}")


def charger_prix(chemin=ICI / "prix.csv"):
    prix = {"gpu": {}, "cpu": {}, "veille": {}, "piece": {}, "compatible": {}}
    with open(chemin, encoding="utf-8") as f:
        for ligne in csv.reader((l for l in f if not l.startswith("#")), delimiter=";"):
            if len(ligne) < 3 or ligne[0] == "type":
                continue
            type_, nom, valeur, *compatible = ligne
            if compatible:
                prix["compatible"][nom] = compatible[0]
            if type_ == "base":
                prix["base"] = int(valeur)
            else:
                prix[type_][nom] = int(valeur)
    return prix


def detecter(texte, prix):
    """Renvoie {'gpu': nom|None, 'cpu': nom|None} : la pièce la plus chère trouvée de chaque type."""
    norm = normaliser(texte)
    trouve = {}
    for type_ in ("gpu", "cpu"):
        noms = [n for n in prix[type_] if n != "inconnu" and motif(n).search(norm)]
        trouve[type_] = max(noms, key=lambda n: prix[type_][n], default=None)
    return trouve


def evaluer(annonce, prix, seuil=0.70, cout_upgrade=50):
    """Ajoute pièces, revente, marge, score, alertes à l'annonce. Renvoie None si elle est à ignorer."""
    texte = f"{annonce['titre']} {annonce.get('description', '')}"
    norm = normaliser(texte)
    if annonce.get("prix") is None or any(contient(norm, m) for m in EXCLUS):
        return None
    pieces = detecter(texte, prix)
    if not pieces["gpu"]:
        return None
    revente = prix["base"] + prix["gpu"][pieces["gpu"]] + prix["cpu"][pieces["cpu"] or "inconnu"]
    ratio = annonce["prix"] / revente
    if ratio > seuil:
        return None
    alertes = sorted({msg for mot, msg in ALERTES.items() if contient(norm, mot)})
    if annonce["prix"] < PRIX_SUSPECT:
        alertes.append(f"prix sous {PRIX_SUSPECT} € : vérifie que ce n'est pas une arnaque")
    if not pieces["cpu"]:
        alertes.append("processeur non trouvé dans l'annonce : demande-le au vendeur")
    score = round(100 * (1 - ratio)) - 10 * len(alertes)
    return {**annonce, **pieces, "revente": revente, "marge": revente - annonce["prix"] - cout_upgrade,
            "score": max(0, min(100, score)), "alertes": alertes}


def est_piece(annonce, prix):
    """Vrai si l'annonce vend une pièce seule, et pas un PC complet."""
    if annonce.get("categorie") != "accessoires_informatique" and all(detecter(annonce["titre"], prix).values()):
        return False  # carte graphique + processeur ensemble : c'est un PC
    titre = re.sub(r"\bpour (?:pc|ordinateur|tour)\b", "", normaliser(annonce["titre"])).strip()
    piece = re.search(r"\b(?:carte graphique|processeur|carte mere|alimentation|alim|barrettes?|memoire vive)\b"
                      r"|^(?:ram|ddr\d|gpu|cpu|ssd|nvme|kit ram|kit ddr\d)\b", titre)
    pc = re.search(r"\b(?:pc|tour|ordinateur|ordi|gamer|setup|config|configuration|unite centrale)\b", titre)
    if piece or pc:  # le premier mot cité est ce qui est vendu : "PC avec carte graphique" / "alimentation PC"
        return bool(piece) and (not pc or piece.start() < pc.start())
    return True  # rien ne dit que c'est un PC : mieux vaut rater une affaire qu'en inventer une


def limite_piece(annonce, prix, seuil=0.70):
    """(prix d'achat maximum, nom) de la pièce reconnue, ou None."""
    texte = f"{annonce['titre']} {annonce.get('description', '')}"
    colle = normaliser(texte).replace(" ", "")
    # shortcut: un lot de plusieurs pièces est jugé sur la plus chère seulement, à additionner si on en rate trop
    limites = [(round(seuil * prix[t][nom]), nom) for t, nom in detecter(texte, prix).items() if nom]
    limites += [(maxi, nom) for nom, maxi in prix["piece"].items() if all(mot in colle for mot in nom.split())]
    return max(limites, default=None)


def evaluer_piece(annonce, prix, seuil=0.70):
    norm = normaliser(f"{annonce['titre']} {annonce.get('description', '')}")
    limite = limite_piece(annonce, prix, seuil)
    if annonce.get("prix") is None or not limite or any(contient(norm, m) for m in EXCLUS + EXCLUS_PIECES):
        return None
    maxi, nom = limite
    if annonce["prix"] > maxi:
        return None
    alertes = sorted({ALERTES[m] for m in ("minage", "mining") if contient(norm, m)})
    if annonce["prix"] < maxi / 2:
        alertes.append("prix très bas : vérifie que ce n'est pas une arnaque")
    return {**annonce, "piece": nom, "prix_max": maxi, "compatible": prix["compatible"].get(nom, "à vérifier"),
            "alertes": alertes, "score": round(100 * (1 - annonce["prix"] / maxi))}


def veiller(annonce, prix):
    """Mode simple pour écrans, périphériques, etc. : un mot-clé de la veille + un prix maximum, sans calcul de marge."""
    norm = normaliser(f"{annonce['titre']} {annonce.get('description', '')}")
    if annonce.get("prix") is None or any(contient(norm, m) for m in EXCLUS):
        return None
    colle = norm.replace(" ", "")  # "144 Hz" et "144hz" comptent pareil
    trouves = [(maxi, nom) for nom, maxi in prix["veille"].items()
               if annonce["prix"] <= maxi and all(mot in colle for mot in normaliser(nom).split())]
    if not trouves:
        return None
    maxi, nom = max(trouves)
    return {**annonce, "veille": nom, "prix_max": maxi, "score": round(100 * (1 - annonce["prix"] / maxi))}


def analyser(annonce, prix, seuil=0.70, cout_upgrade=50):
    if est_piece(annonce, prix):
        return evaluer_piece(annonce, prix, seuil) or veiller(annonce, prix)
    return evaluer(annonce, prix, seuil, cout_upgrade) or veiller(annonce, prix)


def est_top(a):
    """Vraiment bonne affaire : PC ou pièce à environ la moitié de sa valeur. Pas la veille, qui ne calcule aucune marge."""
    if "piece" in a:  # score calculé sur le prix maximum (déjà 70 % de la valeur) ; un prix trop bas a une alerte
        return a["score"] >= 25 and not a["alertes"]
    return "veille" not in a and a["score"] >= 45


def raison(annonce, prix, seuil=0.70):
    """Pourquoi analyser() a écarté cette annonce, en quelques mots."""
    texte = f"{annonce['titre']} {annonce.get('description', '')}"
    if annonce.get("prix") is None:
        return "prix non trouvé"
    piece = est_piece(annonce, prix)
    if mot := next((m for m in EXCLUS + EXCLUS_PIECES * piece if contient(normaliser(texte), m)), None):
        return f"mot exclu : {mot}"
    if piece and (limite := limite_piece(annonce, prix, seuil)):
        return f"trop cher : max {limite[0]} € pour {limite[1].upper()} seul(e)"
    pieces = detecter(texte, prix)
    if not pieces["gpu"]:
        return "aucune pièce reconnue ou prix trop haut, à regarder toi-même"
    revente = prix["base"] + prix["gpu"][pieces["gpu"]] + prix["cpu"][pieces["cpu"] or "inconnu"]
    return f"trop cher : max {round(revente * seuil)} € pour une {pieces['gpu'].upper()}"


# ---------- Lecture des emails ----------

class _Flux(HTMLParser):
    """Découpe le HTML en une suite de ('texte', ...) et ('lien', href)."""
    def __init__(self):
        super().__init__()
        self.flux = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.flux.append(("lien", dict(attrs).get("href") or ""))

    def handle_data(self, data):
        if data.strip():
            self.flux.append(("texte", data.strip()))


# /ad/ordinateurs/2891234567 (nouveau format) ou /ordinateurs/2891234567.htm (ancien)
RE_ANNONCE = re.compile(r"leboncoin\.fr/(?:ad/)?([a-z_]+)/(\d{6,})")
RE_PRIX = re.compile(r"(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d{2})?\s*€")


def lire_prix(texte):
    m = RE_PRIX.search(texte)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def extraire_annonces(html):
    """Extrait les annonces d'un email d'alerte : id, lien, titre, prix, description (texte du bloc).

    shortcut: suppose que chaque annonce est un lien vers leboncoin.fr suivi de son texte ; à ajuster
    sur un vrai email d'alerte si les annonces sortent mal (tester avec --eml).
    """
    p = _Flux()
    p.feed(html)
    annonces, courante = {}, None
    for genre, valeur in p.flux:
        if genre == "lien":
            m = RE_ANNONCE.search(unquote(unquote(valeur)))
            if m:
                categorie, id_ = m.groups()
                courante = annonces.setdefault(id_, {
                    "id": id_, "categorie": categorie, "morceaux": [],
                    "lien": f"https://www.leboncoin.fr/ad/{'ordinateurs' if categorie == 'vi' else categorie}/{id_}"})
            else:
                courante = None  # autre lien (pied de page, désinscription…) : fin du bloc
            continue
        if courante is not None and valeur not in courante["morceaux"]:
            courante["morceaux"].append(valeur)
    resultat = []
    for a in annonces.values():
        morceaux = a.pop("morceaux")
        texte = " · ".join(morceaux)
        # Le titre = le premier texte qui n'est pas qu'un prix.
        a["titre"] = next((m for m in morceaux if not RE_PRIX.fullmatch(m)), "(sans titre)")
        a["prix"] = lire_prix(texte)
        a["description"] = texte[:500]
        resultat.append(a)
    return resultat


def html_du_message(msg):
    partie = msg.get_body(preferencelist=("html", "plain"))
    if partie is None:
        return ""
    contenu = partie.get_content()
    if partie.get_content_type() == "text/plain":  # transforme les URLs en liens pour le même parseur
        contenu = re.sub(r"(https?://\S+)", r'<a href="\1"></a>', contenu)
    return contenu


def lire_gmail(env, marquer_lu):
    """Renvoie (annonces, fonction_pour_marquer_lus)."""
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(env["GMAIL_USER"], env["GMAIL_APP_PASSWORD"])
    imap.select(f'"{env.get("GMAIL_LABEL", "lbc-alertes")}"')
    # Les 2 derniers jours, lus ou non : un email que tu ouvres toi-même compte aussi. vus.txt évite les doublons.
    _, data = imap.search(None, "SINCE", f"{date.today() - timedelta(days=2):%d-%b-%Y}")
    ids = data[0].split()
    annonces = []
    for num in ids:
        _, contenu = imap.fetch(num, "(BODY.PEEK[])")  # PEEK : ne marque pas lu tout de suite
        msg = email.message_from_bytes(contenu[0][1], policy=email_policy)
        annonces += extraire_annonces(html_du_message(msg))

    def fini():
        if marquer_lu:
            for num in ids:
                imap.store(num, "+FLAGS", "\\Seen")
        imap.logout()
    return annonces, fini


# ---------- Discord ----------

def message_discord(a):
    if "piece" in a:
        champs = [{"name": "Prix", "value": f"{a['prix']} €", "inline": True},
                  {"name": "Pièce seule", "value": f"{a['piece'].upper()} (max {a['prix_max']} €)", "inline": True},
                  {"name": "Compatible avec", "value": a["compatible"]}]
        if a["alertes"]:
            champs.append({"name": "⚠️ À vérifier", "value": "\n".join(f"• {x}" for x in a["alertes"])})
        return {"embeds": [{"title": a["titre"][:250], "url": a["lien"], "description": a["description"][:1000],
                            "color": 0x9B59B6, "fields": champs}]}
    if "veille" in a:
        return {"embeds": [{
            "title": a["titre"][:250], "url": a["lien"], "description": a["description"][:1000], "color": 0x3498DB,
            "fields": [{"name": "Prix", "value": f"{a['prix']} €", "inline": True},
                       {"name": "Veille", "value": f"{a['veille']} (max {a['prix_max']} €)", "inline": True}],
        }]}
    couleur = 0x2ECC71 if est_top(a) else 0xF1C40F
    champs = [
        {"name": "Prix", "value": f"{a['prix']} €", "inline": True},
        {"name": "Revente estimée", "value": f"{a['revente']} €", "inline": True},
        {"name": "Marge estimée", "value": f"{a['marge']} €", "inline": True},
        {"name": "Carte graphique", "value": a["gpu"].upper(), "inline": True},
        {"name": "Processeur", "value": (a["cpu"] or "non trouvé").upper(), "inline": True},
        {"name": "Score", "value": f"{a['score']}/100", "inline": True},
    ]
    if a["alertes"]:
        champs.append({"name": "⚠️ À vérifier", "value": "\n".join(f"• {x}" for x in a["alertes"])})
    return {"embeds": [{
        "title": a["titre"][:250], "url": a["lien"], "description": a["description"][:1000],
        "color": couleur, "fields": champs,
    }]}


def messages_recap(ecartees, prix, seuil=0.70):
    """Annonces écartées, en messages Discord de 2000 caractères maximum."""
    messages, texte = [], f"**{len(ecartees)} annonce(s) lue(s) mais écartée(s)**"
    for a in ecartees:
        ligne = f"\n• [{a['titre'][:80]}](<{a['lien']}>) · {a['prix']} € · {raison(a, prix, seuil)}"
        if len(texte) + len(ligne) > 2000:
            messages.append(texte)
            texte = ""
        texte += ligne
    # 4096 = message silencieux : seules les bonnes affaires font sonner le téléphone
    return [{"content": t, "flags": 4096, "allowed_mentions": {"parse": []}} for t in [*messages, texte]]


def poster_discord(url, contenu):
    req = urllib.request.Request(url, data=json.dumps(contenu).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "pc-deals"})
    for _ in range(3):
        try:
            urllib.request.urlopen(req, timeout=15)
            return
        except urllib.error.HTTPError as e:
            if e.code != 429:  # 429 = trop de messages d'un coup, Discord dit combien attendre
                raise
            time.sleep(float(json.loads(e.read()).get("retry_after", 2)))
    raise RuntimeError("Discord refuse les messages (trop de requêtes)")


# ---------- Programme principal ----------

def lire_env(chemin=ICI / ".env"):
    env = {}
    if chemin.exists():
        for ligne in chemin.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                cle, valeur = ligne.split("=", 1)
                env[cle.strip()] = valeur.strip().strip('"')
    return env


def main(args):
    env = lire_env()
    prix = charger_prix()
    seuil = float(env.get("SEUIL", 0.70))
    cout = int(env.get("COUT_UPGRADE", 50))
    essai = "--essai" in args or "--eml" in args
    vus_fichier = ICI / "vus.txt"
    vus = set(vus_fichier.read_text().split()) if vus_fichier.exists() else set()

    if "--eml" in args:
        msg = email.message_from_bytes(Path(args[args.index("--eml") + 1]).read_bytes(), policy=email_policy)
        annonces, fini = extraire_annonces(html_du_message(msg)), lambda: None
    else:
        annonces, fini = lire_gmail(env, marquer_lu=not essai)

    annonces = list({a["id"]: a for a in annonces}.values())  # la même annonce arrive par plusieurs alertes
    print(f"{len(annonces)} annonce(s) trouvée(s) dans les emails")
    bonnes, ecartees = [], []
    for a in annonces:
        if a["id"] in vus:
            continue
        if r := analyser(a, prix, seuil, cout):
            bonnes.append(r)
        elif f"{a['id']}:{a['prix']}" not in vus:  # le prix compte : une baisse remet l'annonce en jeu
            ecartees.append(a)
    bonnes.sort(key=lambda a: a["score"], reverse=True)
    for a in annonces:
        if essai:
            r = analyser(a, prix, seuil, cout)
            print(f"- {a['titre']} | {a['prix']} € | {'RETENUE score ' + str(r['score']) if r else raison(a, prix, seuil)}")
    for a in bonnes:
        if essai:
            continue
        salon_top = env.get("DISCORD_WEBHOOK_TOP") if est_top(a) else None
        poster_discord(salon_top or env["DISCORD_WEBHOOK_URL"], message_discord(a))
        with open(vus_fichier, "a") as f:  # noté tout de suite : pas de doublon si ça plante après
            f.write(a["id"] + "\n")
        time.sleep(1)
    if ecartees and not essai:
        for m in messages_recap(ecartees, prix, seuil):
            poster_discord(env["DISCORD_WEBHOOK_URL"], m)
            time.sleep(1)
        with open(vus_fichier, "a") as f:
            f.writelines(f"{a['id']}:{a['prix']}\n" for a in ecartees)
    fini()  # emails marqués lus seulement si tout s'est bien passé
    bilan = f"{len(bonnes)} bonne(s) affaire(s) {'retenue(s)' if essai else 'postée(s) sur Discord'}"
    print(bilan)
    return f"{len(annonces)} annonce(s) lue(s), {bilan}, {len(ecartees)} écartée(s)"


if __name__ == "__main__":
    # La tâche planifiée tourne sans fenêtre : journal.txt garde le résultat (ou l'erreur) du dernier passage.
    try:
        bilan = main(sys.argv[1:])
    except BaseException:
        bilan = traceback.format_exc()
        raise
    finally:
        (ICI / "journal.txt").write_text(f"{datetime.now():%d/%m/%Y %H:%M}\n{bilan}\n", encoding="utf-8-sig")
