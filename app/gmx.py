# Projet 2027 - Boites GMX de l'hotel lues DIRECTEMENT par le Coeur, sans ordinateur (accord d'Ivo du 26/12/2026).
#
# Le mot de passe GMX, deja enregistre (chiffre) sur l'ordinateur de Pamiers, est transmis UNE fois au Coeur par le pont
# (/api/pont/gmx-compte, HTTPS + cle du pont). Il est essaye, puis garde dans les reglages du serveur (comme les autres codes),
# jamais affiche, jamais dans un journal, jamais dans ce depot.
#   - releve   : titres des e-mails des 2 derniers jours, tous dossiers (boites ramassees comprises), toutes les 15 min ;
#   - chercher : recherche demandee par Claude (app/recherches/gmx.json) ;
#   - envoyer  : secours pour les factures 115 quand Pamiers est eteint (facturation115.secours).
# Lecture seule : rien n'est jamais modifie dans les boites. Si le Coeur n'arrive plus a lire, le pont de Pamiers reste le secours.
import email, email.policy, imaplib, json, os, re, smtplib, ssl, time
from datetime import date, datetime, timedelta

DATA = "/data"
ETAT = os.path.join(DATA, "gmx-direct.json")
IMAP, SMTP = "imap.gmx.net", "mail.gmx.net"
SAUF_NOM = r"(?i)gesendet|envoy|papierkorb|corbeille|spam|entw|brouillon|outbox|sortie|unbekannt"


def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d


def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.chmod(t, 0o600); os.replace(t, f)


def noter(**v):
    e = lire(ETAT, {}); e.update(v); ecrire(ETAT, e)


def propre(x):
    """Message d'erreur sans adresse e-mail (visible sur /sante)."""
    return re.sub(r"[\w.+\-]+@[\w.\-]+", "(adresse)", f"{type(x).__name__}: {x}")[:120]


def comptes(r): return [c for c in (r.get("gmx_comptes") or []) if c.get("adresse") and c.get("mdp")]


def pret(r):
    """Le Coeur lit-il vraiment GMX lui-meme ? (derniere lecture reussie il y a moins d'une heure)"""
    return bool(comptes(r)) and time.time() - lire(ETAT, {}).get("lu_ts", 0) < 3600


# ---------- Connexion ----------
def ouvrir(adresse, mdp):
    M = imaplib.IMAP4_SSL(IMAP, 993, ssl_context=ssl.create_default_context(), timeout=60)
    try:
        if (adresse + mdp).isascii(): M.login(adresse, mdp)
        else: M.authenticate("PLAIN", lambda _: f"\0{adresse}\0{mdp}".encode())
    except Exception:
        try: M.shutdown()
        except Exception: pass
        raise
    return M


def fermer(M):
    try: M.logout()
    except Exception: pass


def dossiers(M, avec_envoyes=False):
    out = []
    for l in M.list()[1] or []:
        if not isinstance(l, bytes): continue
        m = re.match(r'\(([^)]*)\) (?:"[^"]*"|NIL) (.+)$', l.decode("ascii", "replace").strip())
        if not m: continue
        att, nom = m.group(1), m.group(2).strip()
        if re.search(r"\\(Trash|Junk|Noselect)", att, re.I): continue
        if avec_envoyes:
            if re.search(r"(?i)papierkorb|corbeille|spam", nom): continue
        elif re.search(r"\\(Sent|Drafts)", att, re.I) or re.search(SAUF_NOM, nom): continue
        out.append(nom)
    return out or ["INBOX"]


# ---------- Transmission unique du mot de passe par le pont ----------
def voulu(r):
    """Le pont doit-il transmettre le compte ? Seulement tant que le Coeur ne l'a pas (3 essais au plus, espaces de 6 h)."""
    if comptes(r): return False
    e = lire(ETAT, {})
    return e.get("essais", 0) < 3 and time.time() - e.get("essai_ts", 0) > 6 * 3600


def recevoir(recus, garder):
    """Essaie chaque compte recu et ne garde que ceux que GMX accepte. garder(liste) les range dans les reglages."""
    bons, err = [], []
    e = lire(ETAT, {}); noter(essais=e.get("essais", 0) + 1, essai_ts=time.time())
    for c in (recus or [])[:5]:
        a, p = str(c.get("adresse") or "").strip().lower()[:120], str(c.get("motdepasse") or "")
        if not re.fullmatch(r"[\w.+\-]+@gmx\.[a-z.]+", a) or not p: continue
        try: fermer(ouvrir(a, p))
        except Exception as x: err.append(propre(x)); continue
        try:
            with smtplib.SMTP(SMTP, 587, timeout=30) as s: s.starttls(context=ssl.create_default_context()); s.login(a, p)
            envoi = True
        except Exception as x: envoi = False; err.append("envoi : " + propre(x))
        bons.append({"adresse": a, "mdp": p, "envoi": envoi})
    if bons: garder(bons)
    noter(comptes=len(bons), envoi=any(b["envoi"] for b in bons), erreur=" ; ".join(err)[:250] or None)
    return {"ok": bool(bons), "gardes": len(bons)}


# ---------- Lecture ----------
def releve(r):
    """Titres des 2 derniers jours -> meme liste que celle du pont (gmx-attente.json). Renvoie un texte court."""
    import taches as T
    depuis = (date.today() - timedelta(days=2)).strftime("%d-%b-%Y")
    items, nd = [], 0
    for c in comptes(r):
        M = ouvrir(c["adresse"], c["mdp"])
        try:
            for d in dossiers(M):
                if M.select(d, readonly=True)[0] != "OK": continue
                nd += 1
                ids = (M.search(None, "SINCE", depuis)[1] or [b""])[0]
                ids = ids.split()[-150:] if ids else []
                if not ids: continue
                for x in M.fetch(b",".join(ids).decode(), "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE MESSAGE-ID TO)])")[1] or []:
                    if not isinstance(x, tuple): continue
                    h = email.message_from_bytes(x[1])
                    items.append({"id": str(h.get("Message-ID") or "").strip() or (T.dec(h.get("Subject")) + str(h.get("Date") or "")),
                                  "boite": (c["adresse"] + " / " + d.strip('"'))[:80], "de": T.dec(h.get("From"))[:120],
                                  "objet": T.dec(h.get("Subject"))[:200], "date": str(h.get("Date") or "")[:31]})
        finally: fermer(M)
    n = T.garder_gmx(items)
    noter(lu_ts=time.time(), quand=datetime.now().strftime("%d/%m %H:%M"), dossiers=nd, lus=len(items), erreur=None)
    return f"{nd} dossier(s), {len(items)} e-mail(s) des 2 derniers jours, {n} nouveau(x)"


def chercher(r, mots, duree=240):
    """Recherche dans tous les dossiers (recus et envoyes) : 25 e-mails au plus par dossier, 30 Mo au plus en tout.
    28/12/2026 : d'abord expediteur, destinataire et titre (rapide) ; le texte entier seulement si rien n'est trouve.
    Un dossier qui cale est saute (connexion refaite) et compte dans l'etat ; jamais plus de `duree` secondes."""
    import recherche_gmx as G
    mots = [m for m in mots if re.fullmatch(r"[\w@.\-]{3,60}", m, re.A)]
    out, taille, fin, rates, vus = [], 0, time.time() + duree, 0, 0
    for profond in (False, True):
        if out or not mots: break
        for c in comptes(r):
            M = ouvrir(c["adresse"], c["mdp"])
            try:
                for d in dossiers(M, True):
                    if taille > 30_000_000: break
                    if time.time() > fin: rates += 1; continue
                    try:
                        if M.select(d, readonly=True)[0] != "OK": rates += 1; continue
                        ids = set()
                        for m in mots:
                            q = ("TEXT", f'"{m}"') if profond else ("OR", "FROM", f'"{m}"', "OR", "TO", f'"{m}"', "SUBJECT", f'"{m}"')
                            x = (M.search(None, *q)[1] or [b""])[0]
                            ids |= {int(i) for i in (x.split() if x else [])}
                        for i in sorted(ids)[-25:]:
                            if taille > 30_000_000: break
                            for x in M.fetch(str(i), "(BODY.PEEK[]<0.8000000>)")[1] or []:
                                if not isinstance(x, tuple): continue
                                taille += len(x[1])
                                try: out.append(G.analyser(email.message_from_bytes(x[1], policy=email.policy.default), c["adresse"], d.strip('"')))
                                except Exception: rates += 1
                        vus += 1
                    except (OSError, imaplib.IMAP4.error):
                        rates += 1
                        try: M.shutdown()
                        except Exception: pass
                        M = ouvrir(c["adresse"], c["mdp"])
            finally: fermer(M)
    noter(recherche={"dossiers": vus, "rates": rates, "trouves": len(out), "quand": datetime.now().strftime("%d/%m %H:%M")})
    return out


# ---------- Envoi (secours des factures 115) ----------
class PasConnecte(Exception): """Rien n'a ete envoye : on peut reessayer sans risque de doublon."""


def envoyer(r, a, cc, objet, texte, pdf, pdf_nom, copie):
    from email.message import EmailMessage
    c = next((x for x in comptes(r) if x.get("envoi")), None)
    if not c: raise PasConnecte("envoi GMX pas disponible")
    m = EmailMessage(); m["Subject"] = objet; m["From"] = f"Hôtel Rocade <{c['adresse']}>"; m["To"] = ", ".join(a)
    if cc: m["Cc"] = ", ".join(cc)
    m["Reply-To"] = copie; m["Bcc"] = copie
    m.set_content(texte.replace("\r\n", "\n")); m.add_attachment(pdf, maintype="application", subtype="pdf", filename=pdf_nom)
    try:
        s = smtplib.SMTP(SMTP, 587, timeout=90); s.starttls(context=ssl.create_default_context()); s.login(c["adresse"], c["mdp"])
    except Exception as x: raise PasConnecte(propre(x))
    refuses = s.send_message(m)
    try: s.quit()
    except Exception: pass
    if refuses: raise RuntimeError(f"{len(refuses)} destinataire(s) refusé(s) par GMX")


# ---------- Tache du Coeur (toutes les 5 minutes) ----------
def tache(r, mode, envoyer_mail, pour, signaler):
    import facturation115 as F, recherche_gmx as G
    out, pb = [], []
    if not comptes(r): return "Mot de passe GMX pas encore transmis : l'ordinateur de Pamiers lit encore GMX."
    e = lire(ETAT, {})
    if time.time() - e.get("lu_ts", 0) > 14 * 60:
        try: out.append(releve(r))
        except Exception as x:
            noter(erreur=propre(x))
            if time.time() - e.get("lu_ts", 0) > 3600: pb.append("Le Cœur n'arrive plus à lire GMX depuis plus d'une heure : " + re.sub(r"\d", "", propre(x)))
    try:
        t = G.faire_direct(r) if pret(r) else ""
        if t: out.append(t)
    except Exception as x: out.append("recherche : " + propre(x)); noter(recherche={"erreur": propre(x), "quand": datetime.now().strftime("%d/%m %H:%M")})
    t = F.secours(r, envoyer_mail, pour)
    if t: out.append(t)
    signaler("gmx", pb, r, "les boîtes GMX", "Le mot de passe GMX a peut-être changé. L'ordinateur de Pamiers, s'il est allumé, continue de les lire.")
    return " ; ".join(out + pb) or "✅ GMX lu directement par le Cœur"


def etat(r):
    e = lire(ETAT, {})
    return {"direct": pret(r), "comptes": len(comptes(r)), **{k: e.get(k) for k in ("quand", "dossiers", "lus", "envoi", "essais", "erreur", "recherche")}}
