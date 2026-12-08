# Projet 2027 - Relances automatiques des factures impayees (La Rocade).
# 1. Liste les factures 2026 pas payees dans VosFactures (sans les clients du comptoir, payes sur place).
# 2. Verifie les paiements sur Qonto (si la cle Qonto est dans les Reglages) : facture payee -> marquee payee.
# 3. Pour les factures qu'Ivo a marquees « Relancer » : renvoie la facture (PDF) par e-mail au client,
#    puis relance tous les 14 jours (3 fois maximum), ensuite previent Ivo qu'il faut appeler.
# Mode essai : rien n'est envoye aux clients, Ivo recoit seulement ce qui serait envoye.
# Aucune donnee client dans GitHub : tout est dans /data/relances.json sur le serveur.
import json, os, re, smtplib, ssl, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

DATA = "/data"
FICH = os.path.join(DATA, "relances.json")
DEPARTEMENT_ROCADE = "1130838"
DEBUT = "2026-01-01"
ECART = 14          # jours entre deux relances
MAXI = 3            # relances maximum avant d'appeler
POUR_IVO = "pic09100@gmail.com"
# Payes sur place (comptoir) : pas de relance
SUR_PLACE = re.compile(r"^(card|off|cash)$|r[eé]gler [aà] l.h[oô]tel|chambre pay[eé]e", re.I)

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.chmod(t, 0o600); os.replace(t, f)

def simple(t): return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")

def vf(r, chemin, params=None, methode="GET", corps=None, brut=False):
    p = dict(params or {}); p["api_token"] = r["vf_cle"]
    url = f"https://{r['vf_domaine']}/{chemin}?{urllib.parse.urlencode(p)}"
    req = urllib.request.Request(url, method=methode, data=json.dumps(corps).encode() if corps is not None else None,
                                 headers={"Accept": "application/json", **({"Content-Type": "application/json"} if corps is not None else {})})
    for essai in range(3):  # VosFactures renvoie parfois 401/429 quand on enchaine les pages : petite pause et nouvel essai
        try:
            with urllib.request.urlopen(req, timeout=60) as h: return h.read() if brut else json.load(h)
        except urllib.error.HTTPError as x:
            if essai == 2 or x.code not in (401, 429, 502, 503): raise RuntimeError(f"VosFactures {chemin} {p.get('date_from', '')} page {p.get('page', '-')} : HTTP {x.code}")
            time.sleep(5 * (essai + 1))

def reste(f): return round(float(f.get("price_gross") or 0) - float(f.get("paid") or 0), 2)

def categorie(f, r):
    cid = str(f.get("client_id") or "")
    if cid in [x.strip() for x in r.get("client_115", "").split(",")]: return "115"
    if cid in [x.strip() for x in r.get("client_cd", "").split(",")]: return "CD"
    return "societe"

BLOQUEES = []  # tranches de dates que VosFactures a refusees (401) au dernier passage

def impayees(r):
    """Factures 2026 de La Rocade pas payees, hors clients du comptoir.
    Lecture par tranches de 60 jours (comme factures_recentes) : une seule grande periode renvoyait 401 le 08/12."""
    tout, vus = [], set(); BLOQUEES.clear()
    d1 = date.fromisoformat(DEBUT); fin = date.today()
    while d1 <= fin:
        d2 = min(d1 + timedelta(days=59), fin); n = 1
        while n <= 20:
            try: lot = vf(r, "invoices.json", {"period": "more", "date_from": d1.isoformat(), "date_to": d2.isoformat(), "page": n, "per_page": 100})
            except RuntimeError as x:
                if "HTTP 401" not in str(x): raise
                BLOQUEES.append(f"{d1:%d/%m}-{d2:%d/%m}"); break  # tranche refusee par VosFactures : on continue avec les autres
            if not isinstance(lot, list): raise RuntimeError(f"VosFactures : réponse inattendue ({d1:%d/%m})")
            for f in lot:
                if f.get("id") not in vus: vus.add(f.get("id")); tout.append(f)
            if len(lot) < 100: break
            n += 1; time.sleep(1)
        d1 = d2 + timedelta(days=1); time.sleep(1)
    if BLOQUEES and not tout: raise RuntimeError(f"VosFactures refuse toutes les lectures (401) : {', '.join(BLOQUEES)}")
    out = []
    for f in tout:
        if f.get("kind") != "vat": continue
        if str(f.get("department_id")) != DEPARTEMENT_ROCADE or f.get("status") == "paid" or reste(f) <= 0: continue
        if SUR_PLACE.search(str(f.get("payment_type") or "")): continue
        out.append(f)
    return out

# ---------- Qonto (lecture seule) ----------
def qonto_credits(r, depuis):
    if not (r.get("qonto_login") and r.get("qonto_cle")): return None
    ent = {"Authorization": f"{r['qonto_login']}:{r['qonto_cle']}", "Accept": "application/json"}
    def get(chemin, p):
        with urllib.request.urlopen(urllib.request.Request("https://thirdparty.qonto.com/v2/" + chemin + "?" + urllib.parse.urlencode(p), headers=ent), timeout=60) as h:
            return json.load(h)
    comptes = get("organization", {}).get("organization", {}).get("bank_accounts", [])
    res = []
    for c in comptes:
        page = 1
        while page <= 50:
            j = get("transactions", {"bank_account_id": c["id"], "side": "credit", "settled_at_from": depuis + "T00:00:00Z", "per_page": 100, "current_page": page})
            for t in j.get("transactions", []):
                res.append({"montant": float(t.get("amount") or 0), "date": (t.get("settled_at") or "")[:10], "texte": simple((t.get("label") or "") + " " + (t.get("reference") or ""))})
            if not j.get("meta", {}).get("next_page"): break
            page += 1
    return res

def paiement_trouve(f, credits):
    mots = [m for m in re.findall(r"[a-z]{4,}", simple(f.get("buyer_name"))) if m not in ("societe", "association", "chambre", "monsieur", "madame", "hotel")]
    num = simple(f.get("number")).replace("f/", "")
    for c in credits:
        if c["date"] < (f.get("issue_date") or DEBUT): continue
        bon_montant = abs(c["montant"] - reste(f)) < 0.05 or abs(c["montant"] - float(f.get("price_gross") or 0)) < 0.05
        bon_nom = any(m in c["texte"] for m in mots) or (num and num in c["texte"])
        if bon_montant and bon_nom: return c
    return None

# ---------- E-mails ----------
def envoyer(r, a, objet, texte, pdf=None, nom_pdf=None, copie=True):
    m = MIMEMultipart(); m["Subject"] = objet; m["From"] = f"Hôtel La Rocade <{r['gmail_adresse']}>"; m["To"] = a
    if copie: m["Bcc"] = POUR_IVO
    m.attach(MIMEText(texte, "plain", "utf-8"))
    if pdf:
        p = MIMEApplication(pdf, Name=nom_pdf); p["Content-Disposition"] = f'attachment; filename="{nom_pdf}"'; m.attach(p)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
        s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)

def texte_relance(f, niveau):
    d = datetime.strptime(f["issue_date"], "%Y-%m-%d").strftime("%d/%m/%Y")
    montant = f"{reste(f):,.2f}".replace(",", " ").replace(".", ",")
    debut = {1: "Sauf erreur de notre part, nous n'avons pas encore reçu le règlement de la facture ci-jointe.",
             2: "Nous nous permettons de vous relancer : la facture ci-jointe reste à ce jour impayée.",
             3: "Malgré nos précédents messages, la facture ci-jointe n'est toujours pas réglée. Merci de procéder au règlement dès réception."}[niveau]
    return (f"Bonjour,\n\n{debut}\n\nFacture n° {f['number']} du {d}\nMontant restant dû : {montant} €\n\n"
            "Vous pouvez régler par virement sur le compte indiqué sur la facture, en précisant le numéro de facture.\n"
            "Si le règlement a déjà été effectué, merci de ne pas tenir compte de ce message et de nous envoyer le justificatif.\n\n"
            "Cordialement,\n\nService comptabilité\nHôtel-Restaurant La Rocade\n18 impasse Lavoisier, 09100 Pamiers")

# ---------- La tache ----------
def tache(r, mode):
    st = lire(FICH, {"factures": {}})
    fac = st.setdefault("factures", {})
    liste = impayees(r)
    ids = {str(f["id"]) for f in liste}
    try: credits = qonto_credits(r, DEBUT); err_qonto = ""
    except Exception as x: credits = None; err_qonto = f" ; Qonto en erreur ({str(x)[:60]})"
    payees, envoyes, a_appeler, sans_mail, nouvelles = [], [], [], [], []
    for f in liste:
        k = str(f["id"]); e = fac.setdefault(k, {})
        if not e:
            e["vu_le"] = date.today().isoformat(); nouvelles.append(f)
            e["decision"] = "non" if categorie(f, r) != "societe" else ""
        e.update(numero=f["number"], client=(f.get("buyer_name") or "").strip()[:80], date=f["issue_date"], montant=reste(f),
                 categorie=categorie(f, r), echeance=f.get("payment_to") or f["issue_date"], email_vf=(f.get("buyer_email") or "").strip())
        if credits is not None and not e.get("payee"):
            c = paiement_trouve(f, credits)
            if c:
                e["payee"] = f"Qonto {c['date']} ({c['montant']:.2f} €)"; payees.append(f)
                if mode == "reel":
                    try: vf(r, f"invoices/{f['id']}.json", methode="PUT", corps={"invoice": {"status": "paid", "paid": f.get("price_gross")}})
                    except Exception as x: e["erreur"] = f"VosFactures : {str(x)[:80]}"
                continue
        if e.get("decision") != "relancer" or e.get("payee"): continue
        a = e.get("email") or e.get("email_vf")
        if not a: sans_mail.append(f); continue
        faits = e.setdefault("envois", [])
        if len(faits) >= MAXI:
            if not e.get("ivo_prevenu"): a_appeler.append(f); e["ivo_prevenu"] = date.today().isoformat()
            continue
        if e["echeance"] > date.today().isoformat(): continue
        if faits and (date.today() - date.fromisoformat(faits[-1][:10])).days < ECART: continue
        niveau = len(faits) + 1
        objet = f"{'Rappel' if niveau == 1 else 'Relance'} - Facture {f['number']} - Hôtel La Rocade"
        if mode == "reel":
            pdf = vf(r, f"invoices/{f['id']}.pdf", brut=True)
            envoyer(r, a, objet, texte_relance(f, niveau), pdf, f"Facture-{f['number'].replace('/', '-')}.pdf")
            faits.append(datetime.now().strftime("%Y-%m-%d %H:%M"))
        envoyes.append((f, a, niveau))
    for k in list(fac):
        if k not in ids and not fac[k].get("payee"): fac[k]["payee"] = f"marquée payée dans VosFactures ({date.today():%d/%m})"
    st["controle"] = datetime.now().strftime("%d/%m/%Y %H:%M"); st["qonto"] = credits is not None
    ecrire(FICH, st)
    # Message a Ivo seulement s'il y a du nouveau
    lignes = []
    if payees: lignes += ["💶 Payées (vues sur Qonto) :"] + [f"- {f['number']} {(f.get('buyer_name') or '')[:40]} : {reste(f):.2f} €" for f in payees]
    if envoyes: lignes += [("📨 Relances ENVOYÉES :" if mode == "reel" else "📨 Relances qui SERAIENT envoyées (mode essai, rien envoyé) :")] + [f"- {f['number']} {(f.get('buyer_name') or '')[:40]} → {a} (relance {n})" for f, a, n in envoyes]
    if a_appeler: lignes += ["📞 Déjà 3 relances sans paiement, il faut appeler :"] + [f"- {f['number']} {(f.get('buyer_name') or '')[:40]} : {reste(f):.2f} €" for f in a_appeler]
    if nouvelles and st.get("deja_lance"): lignes += ["🆕 Nouvelles factures pas payées (à choisir : relancer ou non) :"] + [f"- {f['number']} {(f.get('buyer_name') or '')[:40]} : {reste(f):.2f} €" for f in nouvelles if categorie(f, r) == "societe"]
    if lignes:
        envoyer(r, POUR_IVO, "💶 Relances factures La Rocade", "Bonjour Ivo,\n\n" + "\n".join(lignes) + "\n\nTout voir et choisir : page « Relances » du Projet 2027.\n\nLe serveur Projet 2027", copie=False)
    if not st.get("deja_lance"): st["deja_lance"] = True; ecrire(FICH, st)
    total = sum(e["montant"] for e in fac.values() if not e.get("payee"))
    return f"{len([e for e in fac.values() if not e.get('payee')])} impayées ({total:.0f} €) ; {len(payees)} payée(s) vue(s) ; {len(envoyes)} relance(s){' (essai)' if mode != 'reel' else ''}" + ("" if credits is not None else (err_qonto or " ; Qonto pas branché")) + (f" ; périodes refusées par VosFactures : {', '.join(BLOQUEES)}" if BLOQUEES else "")
