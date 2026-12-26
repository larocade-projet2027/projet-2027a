# Projet 2027 - Factures 115 faites ET envoyees par le Coeur (decision d'Ivo du 15/12/2026).
#
# Le 15 (sejour du 01 au 16) et le dernier jour du mois (sejour du 16 au 01), a 08 h 20 :
#   1. la prevision du Coeur (app.prevision : prises en charge du 115, regles speciales, page Accueil) ;
#   2. les documents deja dans VosFactures pour la periode (client ASSOCIATION HERRISON BELLOR) :
#        - de vraies factures existent deja  -> rien a faire (Claude ou Ivo s'en est occupe) ;
#        - des proformas existent (preparation de Claude) -> elles ne sont transformees QUE si elles
#          correspondent a 100 % a la prevision du Coeur (memes chambres, memes totaux) ;
#        - rien -> les factures sont creees d'apres la prevision ;
#   3. un seul PDF avec toutes les factures (verifie : chaque numero present) ;
#   4. l'envoi part de la boite GMX de l'hotel par le pont de Pamiers (data\envois\*.envoi), jamais deux fois.
# Au moindre doute : RIEN n'est cree ni envoye, Ivo recoit un e-mail, et l'ancienne tache de Claude (08 h 41) reste le secours.
import io, json, os, re, sys, threading, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
DOSSIER = "/data/envois-pont"
CLIENT_115 = 224377004
DEPARTEMENT = 1130838
# Destinataires : jamais dans ce depot public. Le pont de Pamiers les recopie du dernier envoi 115 parti
# (data\envois\envoyes\*_factures-115-*.envoi), comme d'habitude a Sabine avec Elodie en copie.
A, CC = [], []
TITRE = re.compile(r"S[ée]jour du (\d\d/\d\d/\d{4}) au (\d\d/\d\d/\d{4})", re.I)


def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d


def ecrire(f, v):
    os.makedirs(os.path.dirname(f), exist_ok=True); t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)


def periode(auj):
    """(premiere nuit, derniere nuit) facturees aujourd'hui, ou None si ce n'est pas un jour d'envoi."""
    fin_mois = (auj.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    if auj.day == 15: return auj.replace(day=1), auj.replace(day=15)
    if auj == fin_mois: return auj.replace(day=16), fin_mois
    return None


def nom_envoi(auj): return f"factures-115-{auj:%Y-%m-%d}"


# ---------- VosFactures ----------
def _vf_url(r, chemin, params=None):
    p = dict(params or {}); p["api_token"] = r["vf_cle"]
    return f"https://{r['vf_domaine']}/{chemin}?{urllib.parse.urlencode(p)}"


def vf_get(r, chemin, params=None):
    with urllib.request.urlopen(urllib.request.Request(_vf_url(r, chemin, params), headers={"Accept": "application/json"}), timeout=60) as h:
        return json.load(h)


def vf_octets(r, chemin):
    with urllib.request.urlopen(_vf_url(r, chemin), timeout=90) as h: return h.read()


def vf_creer(r, facture):
    corps = json.dumps({"api_token": r["vf_cle"], "invoice": facture}).encode()
    req = urllib.request.Request(f"https://{r['vf_domaine']}/invoices.json", data=corps, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as h: return json.load(h)


def documents_periode(r, debut, fin):
    """Proformas et factures du 115 dont le titre tombe dans la periode (ignore les TEST)."""
    tout, page = [], 1
    while page <= 10:
        lot = vf_get(r, "invoices.json", {"client_id": CLIENT_115, "period": "all", "per_page": 100, "page": page})
        tout += lot
        if len(lot) < 100: break
        page += 1
    fin_titre = (fin + timedelta(days=1)).strftime("%d/%m/%Y")
    out = []
    for f in tout:
        t = f.get("title") or ""
        if "test" in t.lower(): continue
        m = TITRE.search(t)
        if not m or m.group(2) != fin_titre: continue
        d1 = datetime.strptime(m.group(1), "%d/%m/%Y").date()
        if debut <= d1 <= fin: out.append(f)
    return out


def num_chambre(txt):
    m = re.search(r"(\d{3})", txt or ""); return m.group(1) if m else None


def chambre_doc(d):
    for p in d.get("positions") or []:
        if (p.get("name") or "").lower().startswith("chambre"):
            return num_chambre((p.get("name") or "") + " " + (p.get("description") or ""))
    return None


# ---------- Le plan : ce qui sera envoye ----------
def plan(r, auj):
    """Renvoie (action, factures, remarques). action : 'rien' | 'deja' | 'convertir' | 'creer' | 'stop'."""
    import app as APP
    per = periode(auj)
    if not per: return "rien", [], ["ce n'est pas un jour d'envoi"]
    debut, fin = per
    d0, f0, prev = APP.prevision("115")
    if (d0, f0) != (debut, fin):
        return "stop", [], [f"la prévision du Cœur porte sur une autre période ({d0:%d/%m} au {f0:%d/%m})"]
    pb = [f"{x.get('modele')} : {x['erreur']}" for x in prev if x.get("erreur")]
    prev = [x for x in prev if x.get("total")]
    for x in prev:
        if not num_chambre(x.get("chambre")) or "vérifier" in (x.get("chambre") or ""): pb.append(f"{x.get('personne')} : chambre inconnue")
        if not x.get("jours"): pb.append(f"{x.get('chambre')} : nuits inconnues")
    if pb: return "stop", [], pb
    if not prev: return "stop", [], ["la prévision du Cœur ne trouve aucune facture à faire"]
    docs = documents_periode(r, debut, fin)
    vraies = [d for d in docs if d.get("kind") == "vat"]
    if vraies: return "deja", vraies, [f"{len(vraies)} vraie(s) facture(s) existent déjà pour la période"]
    attendu = {}
    for x in prev: attendu[num_chambre(x["chambre"])] = attendu.get(num_chambre(x["chambre"]), 0) + round(x["total"], 2)
    profs = [d for d in docs if d.get("kind") == "proforma"]
    if profs:
        trouve = {}
        for d in profs:
            dd = vf_get(r, f"invoices/{d['id']}.json"); d["_detail"] = dd
            k = chambre_doc(dd); trouve[k] = round(trouve.get(k, 0) + float(dd.get("price_gross") or 0), 2)
        ecarts = [f"chambre {k} : Cœur {attendu.get(k, 0):.2f} € / proforma {trouve.get(k, 0):.2f} €"
                  for k in sorted(set(attendu) | set(trouve), key=str) if abs(attendu.get(k, 0) - trouve.get(k, 0)) > 0.01]
        if ecarts: return "stop", [], ["les proformas préparées ne correspondent pas à la prévision du Cœur"] + ecarts
        return "convertir", profs, []
    return "creer", prev, []


def titre_pour(x):
    jours = sorted(x["jours"]); d1 = date.fromisoformat(jours[0]); d2 = date.fromisoformat(jours[-1]) + timedelta(days=1)
    nom = x.get("personne") or ""
    m = re.search(r"\bde (.+)$", x.get("titre_modele") or "")
    if m: nom = m.group(1).strip()
    if not nom: raise RuntimeError(f"nom du client introuvable ({x.get('chambre')})")
    return f"Séjour du {d1:%d/%m/%Y} au {d2:%d/%m/%Y} de {nom}", d2


def creer_factures(r, action, liste, auj):
    """Cree les vraies factures. Renvoie la liste des factures creees (json VosFactures)."""
    commun = {"kind": "vat", "client_id": CLIENT_115, "department_id": DEPARTEMENT, "issue_date": auj.isoformat(),
              "payment_to": (auj + timedelta(days=15)).isoformat(), "payment_type": "transfer", "place": "Pamiers"}
    # coordonnees de l'association recopiees d'une vraie facture precedente (memes en-tetes que d'habitude)
    lot = [f for f in vf_get(r, "invoices.json", {"client_id": CLIENT_115, "period": "all", "per_page": 50}) if f.get("kind") == "vat"]
    if not lot: raise RuntimeError("aucune facture 115 précédente pour recopier l'en-tête")
    mod = vf_get(r, f"invoices/{max(lot, key=lambda f: f['id'])['id']}.json")
    for k, v in mod.items():
        if (k.startswith("buyer_") or k in ("invoice_template_id", "lang", "currency", "seller_name", "seller_tax_no")) and v not in (None, ""):
            commun.setdefault(k, v)
    faites = []
    if action == "convertir":
        for d in sorted(liste, key=lambda x: x["id"]):
            dd = d["_detail"]
            pos = [{"name": p.get("name"), "description": p.get("description") or "", "quantity": p.get("quantity"),
                    "total_price_gross": p.get("total_price_gross"), "tax": p.get("tax")} for p in dd.get("positions") or []]
            f = dict(commun, title=dd.get("title"), sell_date=dd.get("sell_date") or auj.isoformat(), description=dd.get("description") or "", positions=pos)
            faites.append(vf_creer(r, f))
    else:
        for x in liste:
            titre, d2 = titre_pour(x)
            pos = [{"name": l["nom"], "description": l.get("detail") or "", "quantity": l["quantite"],
                    "total_price_gross": round(l["total"], 2), "tax": l.get("tva") if l.get("tva") not in (None, "") else "disabled"}
                   for l in x["lignes"] if l.get("quantite")]
            faites.append(vf_creer(r, dict(commun, title=titre, sell_date=d2.isoformat(), positions=pos)))
    return faites


def pdf_unique(r, factures):
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(); manque = []
    for f in sorted(factures, key=lambda x: x.get("number") or ""):
        b = vf_octets(r, f"invoices/{f['id']}.pdf")
        rd = PdfReader(io.BytesIO(b)); texte = " ".join((p.extract_text() or "") for p in rd.pages)
        if (f.get("number") or "?") not in texte: manque.append(f.get("number"))
        for p in rd.pages: w.add_page(p)
    if manque: raise RuntimeError("numéro absent du PDF : " + ", ".join(manque))
    out = io.BytesIO(); w.write(out); return out.getvalue()


def texte_mail(n, debut, fin):
    return ("Bonjour,\r\n\r\nJ'espère que vous allez bien.\r\n\r\n"
            f"Vous trouverez en pièce jointe dans un même fichier {n} factures correspondant à la facturation du {debut:%d/%m/%Y} au {fin + timedelta(days=1):%d/%m/%Y}.\r\n\r\n"
            "Je vous souhaite une bonne réception.\r\n\r\nRestant à votre disposition.\r\n\r\nBien à vous.\r\n\r\n"
            "Hôtel Rocade, 18 Impasse Lavoisier 09100 Pamiers – 06 60 89 84 17")


def tache(r, mode, envoyer_mail, pour_ivo):
    auj = date.today(); per = periode(auj)
    if not per: return "Pas un jour d'envoi des factures 115."
    nom = nom_envoi(auj); fj = os.path.join(DOSSIER, nom + ".json")
    job = lire(fj, None)
    if job: return f"Envoi {nom} déjà préparé ({job.get('etat')})."
    debut, fin = per
    action, liste, rem = plan(r, auj)
    if action == "deja":
        return "Factures 115 déjà faites pour la période (" + "; ".join(rem) + ") : rien envoyé par le Cœur, l'ancienne tâche s'en occupe."
    if action in ("stop", "rien"):
        if action == "stop":
            envoyer_mail(r, pour_ivo, "⚠️ Factures 115 : le Cœur n'a rien envoyé",
                         "Bonjour Ivo,\n\nLe Cœur n'a pas envoyé les factures 115 ce matin, par prudence :\n\n" + "\n".join("- " + x for x in rem) +
                         "\n\nL'ancienne tâche de Claude (8 h 41) va les faire et les envoyer comme d'habitude.\n\nLe serveur Projet 2027")
        return "⚠️ Rien envoyé : " + " ; ".join(rem)[:300]
    if mode != "reel":
        return f"Essai : {len(liste)} factures seraient {'transformées' if action == 'convertir' else 'créées'} et envoyées."
    faites = creer_factures(r, action, liste, auj)
    pdf = pdf_unique(r, faites)
    total = round(sum(float(f.get("price_gross") or 0) for f in faites), 2)
    pdf_nom = f"Factures 115 {debut:%d-%m} au {(fin + timedelta(days=1)):%d-%m}.pdf"
    envoi = {"a": A, "cc": CC, "objet": f"Factures 115 Séjour {debut:%d/%m/%Y} au {fin + timedelta(days=1):%d/%m/%Y}_ Hôtel Rocade Pamiers",
             "texte": texte_mail(len(faites), debut, fin), "pieces": ["C:\\CommandeQR\\data\\factures-115\\" + pdf_nom]}
    os.makedirs(DOSSIER, exist_ok=True)
    with open(os.path.join(DOSSIER, nom + ".pdf"), "wb") as h: h.write(pdf)
    import hashlib
    ecrire(fj, {"nom": nom, "etat": "a_deposer", "cree": datetime.now().strftime("%d/%m/%Y %H:%M"), "pdf_nom": pdf_nom,
                "sha": hashlib.sha256(pdf).hexdigest(), "envoi": envoi, "total": total,
                "factures": [{"numero": f.get("number"), "titre": f.get("title"), "total": float(f.get("price_gross") or 0)} for f in faites]})
    return f"{len(faites)} factures 115 ({'transformées' if action == 'convertir' else 'créées'}), {total:.2f} € : PDF prêt, envoi confié au pont de Pamiers."


# ---------- Pont (ordinateur de Pamiers) ----------
VERROU = threading.Lock()
CONTACT = [time.time()]  # dernier passage du pont (au demarrage du serveur : on lui laisse 10 minutes)


def secours(r, envoyer_mail, pour_ivo):
    """26/12/2026 : Pamiers eteint (pont absent depuis plus de 10 min) -> le Coeur envoie lui-meme les factures 115 du jour par GMX.
    Jamais deux fois : l'etat change AVANT l'envoi, et le pont range ensuite la preuve dans envois\\envoyes (lue par l'ancienne tache)."""
    import gmx
    nom = nom_envoi(date.today()); fj = os.path.join(DOSSIER, nom + ".json")
    with VERROU:
        j = lire(fj, None)
        if not j or j.get("etat") != "a_deposer" or time.time() - CONTACT[0] < 600 or not gmx.pret(r): return ""
        dest = [x.strip() for x in (r.get("dest_115") or "").split(",") if "@" in x]
        pdf = pdf_pour_pont(nom)
        import hashlib
        if not dest or not pdf or hashlib.sha256(pdf).hexdigest() != j.get("sha"): return "factures 115 : destinataire ou PDF manquant, rien envoyé"
        j["envoi"]["a"], j["envoi"]["cc"] = dest[:1], dest[1:]
        j["etat"] = "envoi_coeur"; ecrire(fj, j)
    try: gmx.envoyer(r, dest[:1], dest[1:], j["envoi"]["objet"], j["envoi"]["texte"], pdf, j["pdf_nom"], r["gmail_adresse"])
    except gmx.PasConnecte as x:
        j["etat"] = "a_deposer"; ecrire(fj, j); return f"factures 115 : GMX pas joignable, rien envoyé, nouvel essai dans 5 min ({x})"
    except Exception as x:
        etat_du_pont(nom, f"ERREUR envoi par le Cœur ({type(x).__name__}) : vérifiez dans comptabilite.larocade si la copie est arrivée avant de renvoyer", r, envoyer_mail, pour_ivo)
        return "⚠️ factures 115 : envoi par le Cœur pas confirmé"
    j["marquer_pamiers"] = True; ecrire(fj, j)
    etat_du_pont(nom, f"ENVOYE {datetime.now():%d/%m/%Y %H:%M:%S} par le Cœur, sans l'ordinateur de Pamiers", r, envoyer_mail, pour_ivo)
    return "✅ factures 115 envoyées par le Cœur (Pamiers éteint)"


def envois_pour_pont():
    with VERROU:
        CONTACT[0] = time.time(); return _envois_pour_pont()


def _envois_pour_pont():
    out = []
    if not os.path.isdir(DOSSIER): return out
    for f in sorted(os.listdir(DOSSIER)):
        if not f.endswith(".json"): continue
        j = lire(os.path.join(DOSSIER, f), {})
        if j.get("marquer_pamiers"):
            out.append({"nom": j["nom"], "etat": "envoye_coeur", "resultat": j.get("resultat", "ENVOYE par le Coeur"), "envoi_texte": json.dumps(j["envoi"], ensure_ascii=False)})
        elif j.get("etat") in ("a_deposer", "depose"):
            out.append({"nom": j["nom"], "etat": j["etat"], "pdf_nom": j["pdf_nom"], "sha": j["sha"],
                        "envoi_texte": json.dumps(j["envoi"], ensure_ascii=False)})
    return out


def pdf_pour_pont(nom):
    if not re.fullmatch(r"[\w\-]+", nom or ""): return None
    try:
        with open(os.path.join(DOSSIER, nom + ".pdf"), "rb") as h: return h.read()
    except Exception: return None


def etat_du_pont(nom, etat, r, envoyer_mail, pour_ivo):
    fj = os.path.join(DOSSIER, (nom or "x") + ".json")
    if not re.fullmatch(r"[\w\-]+", nom or "") or not os.path.exists(fj): return False
    j = lire(fj, {}); etat = str(etat or "")[:300]
    if etat == "marque": j.pop("marquer_pamiers", None)
    elif etat == "depose": j["etat"] = "depose"
    elif etat.startswith("ENVOYE"):
        j["etat"] = "envoye"; j["resultat"] = etat
        lig = "\n".join(f"- {f['numero']} : {f['titre']} — {f['total']:.2f} €" for f in j.get("factures", []))
        try: envoyer_mail(r, pour_ivo, f"✅ Factures 115 envoyées ({j.get('total', 0):.2f} €)",
                          f"Bonjour Ivo,\n\nLes factures 115 sont parties ({etat}), en un seul PDF, aux destinataires habituels du 115 :\n\n{lig}\n\nTotal : {j.get('total', 0):.2f} €\n\nLe serveur Projet 2027")
        except Exception: pass
    elif etat.startswith("DEJA"):
        j["etat"] = "deja"; j["resultat"] = etat
    else:
        j["etat"] = "erreur"; j["resultat"] = etat
        try: envoyer_mail(r, pour_ivo, "⚠️ Factures 115 : l'envoi n'est pas parti",
                          f"Bonjour Ivo,\n\nLes factures sont faites, mais l'e-mail n'est pas parti de l'ordinateur de Pamiers :\n{etat}\n\nLe serveur Projet 2027")
        except Exception: pass
    j["maj"] = datetime.now().strftime("%d/%m/%Y %H:%M"); ecrire(fj, j); return True
