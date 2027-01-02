# Projet 2027 - VRAIE vente sur notre site (Ivo, 01/01/2027) : reservation payee -> Amenitiz -> facture MASEHO -> e-mail -> SMS du code.
# Trois facons de voir /reserver :
#   essai  : tout le monde, tant qu'Ivo n'a pas ouvert la vente (direct.py : rien n'est garde, rien n'est paye) ;
#   prive  : seulement le navigateur qui a ouvert le lien secret de /gerer : tout est vrai, mais le client paie 1 EUR et VosFactures recoit une proforma ;
#   ouvert : bouton d'Ivo sur /gerer : vrais prix, vraies factures.
# Regles d'Ivo : argent a MASEHO, jamais rembourse (ecrit avant de payer), conditions de vente cachees derriere un clic.
# « Paye » seulement si Qonto montre un paiement « paid » du montant EXACT (jamais le statut du lien, voir paiement_qonto.py).
# Noms, telephones, e-mails : /data/vente/commandes.json (lisible par le serveur seul), jamais dans ce depot, ni dans /sante, ni dans un journal.
import json, os, re, secrets, smtplib, ssl, time, urllib.error, urllib.parse
from datetime import date, datetime, timedelta
from email.message import EmailMessage
import options as O, vente, paiement_qonto as Q
V = vente.V; ETAT = {}
DELAI = 30 * 60            # la chambre est gardee 30 min pendant le paiement
OUVERTES_MAX, PAR_CLIENT, PAR_HEURE = 10, 2, 30
DERNIERE = (23, 30)        # apres 23 h 30, plus de vente pour la nuit de ce soir : le code n'arriverait pas a temps
DEPT, VENDEUR = 1187292, "SASU MASEHO / Hôtel La Rocade"   # departement MASEHO de VosFactures SANS logo ni tampon (1130845 met ceux de La Metairie ; abonnement limite a 5 departements)
TVA_VENDEUR = "FR47941974222"   # verifie sur le site officiel de la Commission europeenne (VIES) le 01/01/2027 : valide, SAS MASEHO
SITE = "https://rocade.200-234-73-222.sslip.io"
PRIX_PRIVE = 1.00
BLOQUE = ("prepare", "attente")
VERSION_CGV = "2027-01-02a"

# ---------- Fichiers ----------
def _lire(n, d):
    try:
        with open(vente.f(n)) as h: return json.load(h)
    except FileNotFoundError: return d
def _poser(n, v):
    os.makedirs(vente.DOSSIER, exist_ok=True); t = vente.f(n) + ".tmp"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h: json.dump(v, h, ensure_ascii=False); h.flush(); os.fsync(h.fileno())
    os.replace(t, vente.f(n))
def reglage():
    with V:
        g = _lire("directe.json", {})
        if not g.get("cle"): g["cle"] = secrets.token_urlsafe(24); _poser("directe.json", g)
        return g
def commandes(): return _lire("commandes.json", [])
def changer(i, **k):
    with V:
        l = commandes(); o = next((x for x in l if x["id"] == i), None)
        if o: o.update(k); _poser("commandes.json", l)
        return o
def ouvert():
    try: return bool(reglage().get("ouvert"))
    except Exception: return False
def mode(cookies):
    """« prive » pour le navigateur d'Ivo (lien secret), sinon « ouvert » ou « essai »."""
    m = re.search(r"(?:^|;\s*)essai_prive=([\w-]{20,60})", cookies or "")
    if m and secrets.compare_digest(m[1], reglage()["cle"]): return "prive"
    return "ouvert" if ouvert() else "essai"

# ---------- Chambres tenues par une commande ----------
def _robot():
    import pec as P
    return P.lire(P.chemin("robot.json"), {})
def blocages(pour_site=True):
    """[{n, du, au}] : commandes en cours de paiement, et payees tant que la liste de Pamiers ne les montre pas surement."""
    t = time.time(); out = []
    for o in commandes():
        if o["etat"] in BLOQUE or (o["etat"] == "payee" and not o.get("cree_le")) or (pour_site and o["etat"] == "payee" and t - o["cree_le"] < 7200): out.append({"n": o["n"], "du": o["du"], "au": o["au"]})
    return out
def occupation_en_plus():
    """Pour pec.py et chambres.py : le 115 ne recoit jamais une chambre en train d'etre payee sur le site."""
    try: return [(b["n"], date.fromisoformat(b["du"]), date.fromisoformat(b["au"])) for b in blocages(False)]
    except Exception: return []
def famille(t):
    t = (t or "").lower()
    return None if "low co" in t else "premium" if "premium" in t else "pmr" if "pmr" in t else "sup" if "sup" in t else "triple" if "tripl" in t else "fam5" if "famil" in t and "5" in re.sub(r"^\s*\d+\.", "", t) else "fam4" if "famil" in t else "?"
def sans_numero(js):
    """{type: nombre} : reservations Amenitiz SANS numero de chambre (absentes de occupation.json), nuit la plus chargee. « ? » = type inconnu."""
    try:
        with open("/data/chambres/sans-numero.json") as h: l = json.load(h)
    except FileNotFoundError: return {}
    out = {}
    for j in js:
        n = {}
        for t, a, b in l:
            k = famille(t)
            if k and a <= j.isoformat() < b: n[k] = n.get(k, 0) + 1
        for k, x in n.items(): out[k] = max(out.get(k, 0), x)
    return out

# ---------- Qonto : lien de paiement du montant exact ----------
def _lien(r, titre, montant, tva, prix_u):
    moyens = [m for m in ("credit_card", "apple_pay") if m in (Q.ETAT.get("moyens") or [])] or ["credit_card"]
    d = Q.api(r, "POST", "payment_links", {"payment_link": {"potential_payment_methods": moyens, "reusable": False, "items": [
        {"title": titre[:120], "type": "service", "description": "Hôtel La Rocade, Pamiers - taxe de séjour et TVA comprises", "quantity": 1, "measure_unit": "unit", "unit_price": {"value": f"{prix_u:.2f}", "currency": "EUR"}, "vat_rate": tva}]}})
    p = d.get("payment_link") or d; u = urllib.parse.urlparse(p.get("url") or "")
    if not p.get("id") or u.scheme != "https" or u.hostname != "pay.qonto.com": raise Q.Refus("réponse de Qonto inattendue")
    m = p.get("amount") or {}
    if m.get("currency") != "EUR" or abs(float(m.get("value") or 0) - montant) > 0.001:
        ETAT["montant_lien"] = {"demande": montant, "recu": m.get("value")}
        try: Q.api(r, "PATCH", f"payment_links/{urllib.parse.quote(p['id'], safe='')}/deactivate")
        except Exception: pass
        raise Q.Refus("le montant du lien Qonto n'est pas le bon")   # jamais montre au client
    return {"lien": p["id"], "url": p["url"]}
def statut(r, o):
    """« paye », « faux » (autre montant), « cours », « ouvert » ou « ferme », d'apres les PAIEMENTS du lien."""
    q = urllib.parse.quote(o["lien"], safe=""); d = Q.api(r, "GET", "payment_links/" + q); s = (d.get("payment_link") or d).get("status")
    ps = Q.api(r, "GET", f"payment_links/{q}/payments").get("payments") or []
    faits = [p for p in ps if p.get("status") == "paid"]
    if any((p.get("amount") or {}).get("currency") == "EUR" and abs(float(p["amount"].get("value") or 0) - o["a_payer"]) < 0.001 for p in faits): return "paye"
    if faits: return "faux"   # un paiement existe mais pas du bon montant
    return "cours" if s in ("processing", "paid") else "ferme" if s in ("expired", "canceled") else "ouvert"

# ---------- Le client appuie sur « Reserver et payer » ----------
def commander(q, l, m, offre, d, pers, r):
    """Tout a deja ete recalcule par direct.valider. Renvoie (jeton, erreur)."""
    tel = __import__("direct").portable((q.get("tel") or "")[:30]); mail = q["mail"].strip(); t = time.time()
    maint = datetime.now()
    if d[0] == maint.date() and (maint.hour, maint.minute) >= DERNIERE: return None, "e_tard"
    with V:
        import direct
        o = next((x for x in direct.offres(*d, *pers, None, bool(offre.get("etape")), offre["id"]) or [] if x["id"] == offre["id"]), None)   # relu sous verrou : jamais deux fois la meme chambre
        if not o: return None, "e_pris"
        o = O.completer(o, q, sum(pers), (d[1] - d[0]).days)
        if abs(o["total"] - offre["total"]) > 0.001: return None, "e_prix"
        l_ = commandes(); en_cours = [x for x in l_ if x["etat"] in BLOQUE]
        if len(en_cours) >= OUVERTES_MAX or sum(x.get("tel") == tel or x.get("mail") == mail for x in en_cours) >= PAR_CLIENT or sum(t - x["t"] < 3600 for x in l_) >= PAR_HEURE: return None, "e_trop"
        propre = lambda k: re.sub(r"[^\w\s'’.-]", "", " ".join(q[k].split()))[:40].strip()
        x = {"id": secrets.token_hex(5), "jeton": secrets.token_urlsafe(24), "t": t, "etat": "prepare", "mode": m, "l": l, "ch": o["id"], "n": o["n"], "du": d[0].isoformat(), "au": d[1].isoformat(),
             "adultes": pers[0], "enfants": pers[1], "chambre": round(o["chambre"], 2), "etape": bool(o.get("etape")), **{k: o[k] for k in ("pdj", "animaux", "p_pdj", "p_animaux")}, **O.societe(q)[0], "taxe": o["taxe"], "total": o["total"], "a_payer": PRIX_PRIVE if m == "prive" else o["total"],
             "prenom": propre("prenom"), "nom": propre("nom"), "tel": tel, "mail": mail, "cgv": VERSION_CGV, "cgv_le": maint.strftime("%d/%m/%Y %H:%M:%S")}
        _poser("commandes.json", l_ + [x])
    titre = f"{O.nom(l, o['id'], o.get('etape'))} {d[0]:%d/%m/%Y} - {d[1]:%d/%m/%Y}"; g = reglage(); a = x["a_payer"]
    try:
        essais = [("10", a), ("0", a)] if g.get("tva_lien") != "0" else [("0", a)]   # prix TTC : si Qonto ajoute la TVA, le montant ne tombe pas juste et on garde la 2e facon
        for i, (tva, pu) in enumerate(essais):
            try: lien = _lien(r, titre, a, tva, pu)
            except Q.Refus as e:
                if "montant" in str(e) and i + 1 < len(essais): continue
                raise
            if g.get("tva_lien") != tva:
                with V: g = reglage(); g["tva_lien"] = tva; _poser("directe.json", g)
            break
    except Exception as e:
        changer(x["id"], etat="ratee"); ETAT["lien"] = f"{time.strftime('%d/%m %H:%M')} {e if isinstance(e, Q.Refus) else type(e).__name__}"[:150]; return None, "e_pay"
    changer(x["id"], etat="attente", **lien); ETAT.pop("lien", None); return x["jeton"], ""

# ---------- Suivi : toutes les 20 secondes, et quand le client regarde sa page ----------
_VU = {}
def verifier(r, o, force=False):
    if not force and time.time() - _VU.get(o["id"], 0) < 8: return
    _VU[o["id"]] = time.time(); s = statut(r, o); i = o["id"]; vieux = time.time() - o["t"] > DELAI
    if o["etat"] == "attente" and s == "ouvert" and vieux:   # delai passe : le lien est ferme AVANT de rendre la chambre
        Q.api(r, "PATCH", f"payment_links/{urllib.parse.quote(o['lien'], safe='')}/deactivate"); s = statut(r, o)
        if s == "ouvert": return   # pas encore ferme : la chambre reste tenue
    with V:
        o = next((x for x in commandes() if x["id"] == i), None)
        if not o or o["etat"] not in ("attente", "expiree"): return
        if s == "faux": changer(i, etat="a_voir", pourquoi="Qonto montre un paiement d'un autre montant", paye_t=time.time())
        elif s == "paye":
            if o["etat"] == "expiree":   # paiement arrive apres le delai : meme chambre si elle est libre, sinon une autre du meme type
                import direct
                js = direct.nuits(date.fromisoformat(o["du"]), date.fromisoformat(o["au"])); occ = [vente.occupees(j) for j in js]
                n = direct.numeros_libres(vente.lire(), o["ch"], js, occ, direct.tenues()) if None not in occ else []
                if not n: changer(i, etat="a_voir", pourquoi="payé après les 30 minutes et plus de chambre de ce type", paye_t=time.time()); return
                changer(i, n=o["n"] if o["n"] in n else n[0])
            changer(i, etat="payee", paye_t=time.time(), cours=False)
        elif s == "cours": changer(i, cours=True)
        elif s == "ferme" and o["etat"] == "attente": changer(i, etat="expiree", fin_t=time.time())

def jobs():
    """Pour /api/amz/jobs2 (extension 3.19 ou plus) : creer la reservation payee dans Amenitiz."""
    auj = date.today().isoformat()
    return [{"type": "creer", "organisme": "IVO", "site": True, "cle": "site-" + o["id"], "nom": o["nom"], "prenom": o["prenom"], "tel": o["tel"], "mail": o["mail"], "arrivee": o["du"], "depart": o["au"],
             "nuits": (date.fromisoformat(o["au"]) - date.fromisoformat(o["du"])).days, "adultes": o["adultes"], "enfants": o["enfants"], "personnes": o["adultes"] + o["enfants"], "chambre": o["n"], "chambre_fixe": False,
             "numeros": vente.NUMEROS[o["ch"]], "prix": o["chambre"], "commentaire": commentaire(o)} for o in commandes() if o["etat"] == "payee" and not o.get("cree_le") and o["au"] > auj]
def commentaire(o):
    p = o["adultes"] + o["enfants"]
    return f"{o['n']} OK // {o['prenom']} {o['nom']} // {p} pers.{O.pour_personnel(o)} // payé site " + f"{o['total']:.2f} €".replace(".", ",") + " (facture MASEHO)" + (" // ESSAI" if o["mode"] == "prive" else "") + (" // espagnol" if o["l"] == "es" else "")
def tel_de(ref):
    """Numero du client d'une reservation du site, si Amenitiz ne l'a pas garde (sms_auto.py)."""
    try: return next((o.get("tel", "") for o in commandes() if ref and str(o.get("ref") or "") == str(ref)), "")
    except Exception: return ""

def facturer(r, o):
    """Facture MASEHO, une seule fois (numero unique « oid » refuse en double par VosFactures)."""
    import facturation115 as F
    oid = "SITE-" + o["id"] + ("-B" if o.get("refaite") else ""); f = None; prive = o["mode"] == "prive"
    if o.get("fact_essais"): f = next((x for x in F.vf_get(r, "invoices.json", {"period": "last_30_days", "per_page": 100}) if x.get("oid") == oid), None)
    if not f:
        du, au = date.fromisoformat(o["du"]), date.fromisoformat(o["au"]); nuits = (au - du).days; L = o["l"]; jour = date.fromtimestamp(o["paye_t"]).isoformat()
        pos = [{"name": O.nom(L, o["ch"], o.get("etape")), "description": f"{du:%d/%m/%Y} - {au:%d/%m/%Y}" + (f", {o['prenom']} {o['nom']}" if o.get("societe") else ""), "quantity": 1 if prive else nuits, "total_price_gross": o["a_payer"] if prive else o["chambre"], "tax": 10}]
        if not prive: pos += O.positions(o, L, nuits)
        if not prive: pos.append({"name": {"fr": "Taxe de séjour", "es": "Tasa turística", "en": "Tourist tax"}[L], "quantity": o["adultes"] * nuits, "total_price_gross": o["taxe"], "tax": "disabled"})
        f = F.vf_creer(r, {"kind": "proforma" if prive else "vat", "department_id": DEPT, "seller_name": VENDEUR, "seller_tax_no": TVA_VENDEUR, "seller_street": "444 route de Laborde\nSIRET 941 974 222 00015", "seller_post_code": "81170", "seller_city": "Cordes-sur-Ciel", "seller_country": "FR", "oid": oid, "oid_unique": "yes", **({"buyer_name": o["societe"], "buyer_company": True, "buyer_street": o["adresse"], "buyer_tax_no": o.get("siret") or ""} if o.get("societe") else {"buyer_name": f"{o['prenom']} {o['nom']}", "buyer_first_name": o["prenom"], "buyer_last_name": o["nom"], "buyer_company": False}),
                           "buyer_email": o["mail"], "issue_date": jour, "sell_date": jour, "payment_to": jour, "payment_type": "card", "status": "paid", "paid_date": jour, "currency": "EUR", "lang": L, "place": "Pamiers",
                           "description": {"fr": "Hôtel La Rocade, Pamiers. Réservation payée en ligne par carte, non remboursable.", "es": "Hôtel La Rocade, Pamiers. Reserva pagada en línea con tarjeta, no reembolsable.", "en": "Hôtel La Rocade, Pamiers. Booking paid online by card, non-refundable."}[L], "positions": pos})
    if not f.get("id"): raise RuntimeError("VosFactures n'a pas créé la facture")
    faux = [] if abs(float(f.get("price_gross") or 0) - o["a_payer"]) < 0.011 else [f"total {f.get('price_gross')} au lieu de {o['a_payer']:.2f}"]
    if "MASEHO" not in str(f.get("seller_name")): faux.append("pas au nom de MASEHO")
    changer(o["id"], facture=f["id"], facture_no=f.get("number"), facture_faux=" ; ".join(faux))
    return faux

def _mail(r, a, objet, texte, pdf=None, nom_pdf="facture.pdf"):
    m = EmailMessage(); m["Subject"] = objet; m["From"] = f"Hôtel La Rocade <{r['gmail_adresse']}>"; m["To"] = a; m.set_content(texte)
    if pdf: m.add_attachment(pdf, maintype="application", subtype="pdf", filename=nom_pdf)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s: s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)

def confirmation(o):
    import direct as D
    t, l = M[o["l"]], o["l"]; fj = lambda j: D.jour_txt(date.fromisoformat(j), l) + " " + j[:4]
    return t["m_objet"], t["m_texte"].format(prenom=o["prenom"], ch=O.nom(l, o["ch"], o.get("etape")), du=fj(o["du"]), au=fj(o["au"]), pers=str(o["adultes"] + o["enfants"]) + "".join(f"\n{a} : {b}" for a, b in O.resume(o, l, D.euros)) + ("\n\n" + O.T[l]["et_mail"] + "\n" if o.get("etape") else "") + ("\n" + O.T[l]["ani_mail"] + "\n" if o.get("animaux") else ""), total=D.euros(o["a_payer"], l), ref=o["id"].upper()) + "\n\n" + t["cgv"].upper() + "\n\n" + "\n\n".join(f"{a}\n{b}" for a, b in cgv(l))

def etapes(r, o):
    """Apres le paiement : facture, e-mail au client, Ivo prevenu, Amenitiz. Chaque etape est notee ; un arret du serveur ne fait rien perdre."""
    import taches as T, facturation115 as F
    i, t = o["id"], time.time(); dire = lambda ob, tx: T.envoyer_mail(r, T.POUR_IVO, ob, "Bonjour Ivo,\n\n" + tx + "\n\nLe Cœur")
    fr = lambda j: f"{j[8:]}/{j[5:7]}/{j[:4]}"; E = "[ESSAI] " if o["mode"] == "prive" else ""
    qui = f"{o['prenom']} {o['nom']}, {o['tel']}, {o['mail']}\n{vente.NOMS[o['ch']]}, chambre {o['n']}{O.pour_personnel(o)}, du {fr(o['du'])} au {fr(o['au'])}, {o['adultes'] + o['enfants']} personne(s)\nPayé : {o['a_payer']:.2f} € par carte (Qonto MASEHO)"
    if o["etat"] == "a_voir":
        if not o.get("dit_voir"): dire("⚠️ Paiement reçu sur le site : À VOIR TOUT DE SUITE", f"Un client a payé mais sa réservation n'est pas sûre : {o.get('pourquoi')}.\n\n{qui}\n\nAppelez-le. Rien n'a été créé dans Amenitiz."); changer(i, dit_voir=True)
        return
    if not o.get("dit_ivo"): dire(E + "💶 Réservation payée sur le site", qui + "\n\nLe Cœur la met dans Amenitiz, fait la facture MASEHO et enverra le SMS du code."); changer(i, dit_ivo=True)
    if not o.get("facture") and t >= o.get("fact_apres", 0):
        n = o.get("fact_essais", 0) + 1; changer(i, fact_essais=n, fact_apres=t + (120 if n < 6 else 3600)); o["fact_essais"] = n - 1
        try:
            faux = facturer(r, o)
            if faux: dire("⚠️ Facture du site à vérifier", f"{' ; '.join(faux)}\n\n{qui}")
        except Exception as x:
            ETAT["facture"] = f"{time.strftime('%d/%m %H:%M')} {type(x).__name__} {getattr(x, 'code', '')}".strip()
            if n == 6: dire("⚠️ Facture du site PAS faite", f"VosFactures n'a pas accepté après 6 essais. Le Cœur essaie encore toutes les heures.\n\n{qui}")
        o = next(x for x in commandes() if x["id"] == i)
    if not o.get("confirme") and (o.get("facture") or t - o["paye_t"] > 180):
        ob, tx = confirmation(o); pdf = None
        if o.get("facture") and not o.get("facture_faux"):
            try: pdf = F.vf_octets(r, f"invoices/{o['facture']}.pdf")
            except Exception: pdf = None
        _mail(r, o["mail"], E + ob, tx, pdf); changer(i, confirme=True, facture_envoyee=bool(pdf))
    elif o.get("confirme") and o.get("facture") and not o.get("facture_envoyee") and not o.get("facture_faux"):
        _mail(r, o["mail"], E + M[o["l"]]["f_objet"], M[o["l"]]["f_texte"], F.vf_octets(r, f"invoices/{o['facture']}.pdf")); changer(i, facture_envoyee=True)
    if not o.get("cree_le"):
        z = _robot().get("site-" + i) or {}; info = str(z.get("info", ""))[:150]
        if z.get("ok"):
            m = re.search(r"réf\. ([\w-]+)", info); n = re.search(r"ligne (\d{3})", info)
            changer(i, cree_le=t, ref=m[1] if m else "", n=int(n[1]) if n else o["n"])
            dire(E + "✅ Réservation du site faite dans Amenitiz", f"{qui}\n\n{info}" + (f"\n\nAttention : chambre {n[1]} au lieu de {o['n']} (même type)." if n and int(n[1]) != o["n"] else ""))
        elif z.get("essais", 0) >= 3 and not o.get("dit_echec"): dire("⚠️ Réservation PAYÉE mais PAS dans Amenitiz", f"{info}\n\n{qui}\n\nÀ mettre dans Amenitiz à la main, avec ce commentaire :\n{commentaire(o)}"); changer(i, dit_echec=True)
        elif not o.get("dit_attente") and t - o["paye_t"] > 1200: dire("⏳ Réservation payée, pas encore dans Amenitiz", f"{qui}\n\nVérifiez que Chrome est ouvert et connecté à Amenitiz sur un ordinateur. Le Cœur continue d'essayer et garde la chambre."); changer(i, dit_attente=True)

def nettoyer():
    """Donnees du client effacees : 2 jours apres un abandon, 60 jours apres le depart."""
    with V:
        l = commandes(); t = time.time(); lim = (date.today() - timedelta(days=60)).isoformat(); ch = False
        for o in l:
            if o["etat"] == "prepare" and t - o["t"] > 300: o["etat"] = "ratee"; ch = True
            if o.get("tel") and ((o["etat"] in ("expiree", "ratee") and t - o["t"] > 2 * 86400) or o["au"] < lim): o.update(prenom="", nom="", tel="", mail="", url="", societe="", adresse="", siret=""); ch = True
        if ch: _poser("commandes.json", l)
def tour(r):
    err = ""
    for o in commandes():
        try:
            if o["etat"] == "attente": verifier(r, o, True)
            elif o["etat"] == "expiree" and time.time() - o["t"] < 2 * 86400 and time.time() - _VU.get(o["id"], 0) > 900: verifier(r, o, True)
        except Exception as x: err = f"paiement : {x if isinstance(x, Q.Refus) else type(x).__name__}"[:120]
    for o in commandes():
        if o["etat"] in ("payee", "a_voir") and o.get("tel"):
            try: etapes(r, o)
            except Exception as x: err = f"etapes : {type(x).__name__}"
    nettoyer(); ETAT.update(tour=time.strftime("%d/%m %H:%M:%S"), erreur=err)
def boucle(reglages):
    while True:
        try: tour(reglages())
        except Exception as x: ETAT["erreur"] = type(x).__name__
        time.sleep(20)

def manques():
    """Ce qui empeche de vendre maintenant (affiche sur /gerer)."""
    m = []
    if Q.ETAT.get("branchement") != "enabled": m.append("le paiement Qonto ne répond pas")
    if vente.occupees(date.today()) is None: m.append("la liste des chambres occupées n'arrive plus de Pamiers")
    return m
def vue():
    g = reglage(); mots = {"prepare": "en préparation", "attente": "attend le paiement", "payee": "PAYÉE", "expiree": "pas payée, chambre rendue", "ratee": "pas de lien de paiement", "a_voir": "PAYÉE, à voir tout de suite"}
    return {"ouvert": bool(g.get("ouvert")), "lien": f"{SITE}/essai-prive/{g['cle']}", "manques": manques(), "mediateur": g.get("mediateur", ""), "resto_ferme": sorted(x for x in g.get("resto_ferme") or [] if x >= date.today().isoformat()),
            "liste": [{"n": o["n"], "nom": f"{o.get('prenom', '')} {o.get('nom', '')}".strip(), "du": o["du"], "au": o["au"], "total": o["a_payer"], "prive": o["mode"] == "prive",
                       "etat": mots[o["etat"]] + ("" if o["etat"] != "payee" else (", dans Amenitiz" if o.get("cree_le") else ", pas encore dans Amenitiz") + (f", facture {o.get('facture_no')}" if o.get("facture") else ", facture pas encore faite"))} for o in reversed(commandes()[-15:])]}
def action(d):
    with V:
        g = reglage()
        if d["quoi"] == "mediateur": g["mediateur"] = " ".join(str(d.get("texte") or "").split())[:200]; _poser("directe.json", g); return "Médiateur enregistré dans les conditions de vente"
        if d["quoi"] == "resto":   # soir ou le restaurant est ferme : pas de soiree etape vendue
            try: j = date.fromisoformat(str(d.get("jour"))).isoformat()
            except ValueError: raise vente.Refus("Choisissez une date")
            s = {x for x in g.get("resto_ferme") or [] if x >= date.today().isoformat()}; s ^= {j}; g["resto_ferme"] = sorted(s); _poser("directe.json", g)
            deja = sum(bool(o.get("etape")) and o["etat"] in ("payee", "attente", "prepare") and o["du"] <= j < o["au"] for o in commandes())
            return ("Restaurant fermé ce soir-là : plus de soirée étape en ligne" + (f". ATTENTION : {deja} soirée étape déjà réservée, appelez le client" if deja else "")) if j in s else "Restaurant de nouveau ouvert ce soir-là"
        if d.get("ouvert") and manques(): raise vente.Refus("Pas possible maintenant : " + " et ".join(manques()))
        g["ouvert"] = bool(d.get("ouvert")); g["ouvert_le"] = time.strftime("%d/%m/%Y %H:%M"); _poser("directe.json", g)
        return "La vente est OUVERTE : les clients paient pour de vrai" if g["ouvert"] else "La vente est fermée"
def etat():
    """Pour /sante : aucune donnee client."""
    try:
        l = commandes(); n = {}
        for o in l: n[o["etat"]] = n.get(o["etat"], 0) + 1
        return {**ETAT, "ouvert": ouvert(), "commandes": n, "mediateur": bool(reglage().get("mediateur")), "tva_lien": reglage().get("tva_lien"), "manques": manques(),
                "dernieres": [{**{k: o.get(k) for k in ("mode", "etat", "ch", "n", "du", "au", "a_payer", "facture_faux", "fact_essais", "confirme", "facture_envoyee")}, "facture": bool(o.get("facture")), "amenitiz": bool(o.get("cree_le")), "robot": (_robot().get("site-" + o["id"]) or {}).get("info")} for o in l[-4:]]}
    except Exception as x: return {"erreur": type(x).__name__}

# ---------- Page « votre paiement » (/commande/<jeton>), sans JavaScript ----------
def page(jeton, r):
    """(html, a_recharger) ou None."""
    import direct as D, site_rocade as S
    o = next((x for x in commandes() if secrets.compare_digest(x["jeton"], jeton)), None)
    if not o or not o.get("tel"): return None
    if o["etat"] in ("attente", "expiree"):
        try: verifier(r, o)
        except Exception: pass
        o = next(x for x in commandes() if x["id"] == o["id"])
    l, e = o["l"], S.e; t = M[l]; s = o["etat"]; a = D.euros(o["a_payer"], l); nb = (date.fromisoformat(o["au"]) - date.fromisoformat(o["du"])).days
    quand = D.T[l]["a"].format(a=D.jour_txt(date.fromisoformat(o["du"]), l), b=D.jour_txt(date.fromisoformat(o["au"]), l)); quand = quand[0].upper() + quand[1:] + f", {nb} {D.T[l]['nuits' if nb > 1 else 'nuit']}"
    recap = f'<div class="recap"><h2>{e(O.nom(l, o["ch"], o.get("etape")))}</h2><p>{e(quand)}</p>{"".join(f"<p>{e(a)} : {e(b)}</p>" for a, b in O.resume(o, l, D.euros))}<p class="gros">{e(D.T[l]["tot"])} : {a}</p></div>'; tel = f'<a class="bt" href="tel:{S.TEL_LIEN}">{e(t["appel"])}</a>'; suite = False
    if s == "attente" and o.get("cours"): suite = True; corps = f'<h1>{e(t["cours"])}</h1><p class="alerte ok" role="status">{e(t["cours2"])}</p>{recap}'
    elif s in BLOQUE:
        suite = True; fin = time.strftime("%H:%M", time.localtime(o["t"] + DELAI))
        corps = O.fil(l, 3) + f'<h1>{e(t["payer1"])}</h1><p class="quand">{e(t["garde"].format(h=fin))}</p>{recap}<p class="nonremb">{e(t["nonremb"])}</p><p><a class="bt payer" href="{e(o.get("url", ""))}" target="_blank" rel="noopener noreferrer">{e(t["payer"].format(p=a))}</a></p><p class="petit">{e(t["revenir"])}</p>'
    elif s == "payee": corps = f'<h1>{e(t["ok"])}</h1><p class="alerte ok" role="status">{e(t["ok2"])}</p>{recap}<p class="quand">{e(t["sms"])}</p><p>{e(t["ref"])} {o["id"].upper()}</p><div class="suite">{tel}</div>'
    elif s == "a_voir": corps = f'<h1>{e(t["voir"])}</h1><p class="alerte ok" role="status">{e(t["voir2"])}</p>{recap}<div class="suite">{tel}</div>'
    else: corps = f'<h1>{e(t["fini"])}</h1><p class="quand">{e(t["fini2"])}</p><div class="suite"><a class="bt" href="{"" if l == "fr" else "/" + l}/reserver">{e(t["refaire"])}</a></div>'
    h = S.tete(l, {**S.T[l], "essai": t["prive"] if o["mode"] == "prive" else ""}, t["titre"] + " - Hôtel La Rocade")
    if suite: h = h.replace("<head>", '<head><meta http-equiv="refresh" content="10">', 1)
    return h + f'<header class="haut plein"><b><a href="{"/" if l == "fr" else "/" + l}">Hôtel La Rocade</a></b></header><main class="direct">{corps}</main></body></html>'

# ---------- Textes ----------
M = {
"fr": dict(titre="Votre réservation", appel="Appeler l'hôtel", payer1="Dernière étape : le paiement", garde="La chambre vous est gardée jusqu'à {h}.", payer="Payer {p} par carte", revenir="La page de paiement s'ouvre à côté. Ensuite, revenez ici : la confirmation s'affiche toute seule.",
  nonremb="Réservation non remboursable et non modifiable", cours="Paiement en cours", cours2="Votre banque confirme le paiement. Ne payez pas une deuxième fois, cette page se met à jour toute seule.", ok="C'est réservé et payé", ok2="Merci ! Votre confirmation et votre facture arrivent par e-mail.",
  sms="Le jour de votre arrivée, à partir de 14 h, vous recevez par SMS votre numéro de chambre et votre code d'entrée.", ref="Référence", voir="Paiement bien reçu", voir2="Nous vérifions votre chambre et nous vous appelons très vite.", fini="Le délai est passé", fini2="Le paiement n'a pas été fait à temps. Rien n'est réservé et rien n'a été débité.", refaire="Recommencer",
  prive="Essai privé d'Ivo : tout est vrai, mais vous payez seulement 1 €.", cgv="Conditions de vente", cgv_clic="Lire les conditions de vente", accepte="J'accepte les conditions de vente et je sais que cette réservation n'est pas remboursable.", bouton="Réserver et payer {p}", donnees="Vos coordonnées servent seulement à votre réservation, à votre facture et à l'envoi du code.",
  e_cgv="Cochez la case pour accepter les conditions de vente.", e_pay="Le paiement ne marche pas en ce moment. Appelez-nous au 06 60 89 84 17, nous réservons avec vous.", e_tard="Pour arriver cette nuit, appelez-nous au 06 60 89 84 17.", f_objet="Votre facture - Hôtel La Rocade", f_texte="Bonjour,\n\nVoici la facture de votre réservation.\n\nL'équipe de l'Hôtel La Rocade",
  m_objet="Votre réservation est confirmée - Hôtel La Rocade, Pamiers", m_texte="Bonjour {prenom},\n\nVotre réservation est confirmée et payée.\n\n{ch}\nArrivée : {du}, à partir de 14 h\nDépart : {au}, avant 12 h\nPersonnes : {pers}\nPayé par carte : {total}\nRéférence : {ref}\n\nLe jour de votre arrivée, à partir de 14 h, vous recevez par SMS votre numéro de chambre et votre code d'entrée.\n\nRéservation non remboursable et non modifiable.\n\nHôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers\n06 60 89 84 17\n\nÀ bientôt,\nL'équipe de l'Hôtel La Rocade"),
"es": dict(titre="Su reserva", appel="Llamar al hotel", payer1="Último paso: el pago", garde="Le guardamos la habitación hasta las {h}.", payer="Pagar {p} con tarjeta", revenir="La página de pago se abre aparte. Después vuelva aquí: la confirmación aparece sola.",
  nonremb="Reserva no reembolsable y no modificable", cours="Pago en curso", cours2="Su banco está confirmando el pago. No pague otra vez, esta página se actualiza sola.", ok="Reservado y pagado", ok2="¡Gracias! Recibirá la confirmación y la factura por correo electrónico.",
  sms="El día de su llegada, a partir de las 14:00, recibirá por SMS su número de habitación y su código de entrada.", ref="Referencia", voir="Pago recibido", voir2="Estamos comprobando su habitación y le llamaremos enseguida.", fini="El plazo ha terminado", fini2="El pago no se hizo a tiempo. No hay nada reservado ni cobrado.", refaire="Empezar de nuevo",
  prive="Prueba privada: todo es real, pero solo se paga 1 €.", cgv="Condiciones de venta", cgv_clic="Leer las condiciones de venta", accepte="Acepto las condiciones de venta y sé que esta reserva no es reembolsable.", bouton="Reservar y pagar {p}", donnees="Sus datos solo se usan para su reserva, su factura y el envío del código.",
  e_cgv="Marque la casilla para aceptar las condiciones de venta.", e_pay="El pago no funciona en este momento. Llámenos al +33 6 60 89 84 17 y reservamos con usted.", e_tard="Para llegar esta noche, llámenos al +33 6 60 89 84 17.", f_objet="Su factura - Hôtel La Rocade", f_texte="Buenos días:\n\nAquí tiene la factura de su reserva.\n\nEl equipo del Hôtel La Rocade",
  m_objet="Su reserva está confirmada - Hôtel La Rocade, Pamiers", m_texte="Buenos días, {prenom}:\n\nSu reserva está confirmada y pagada.\n\n{ch}\nLlegada: {du}, a partir de las 14:00\nSalida: {au}, antes de las 12:00\nPersonas: {pers}\nPagado con tarjeta: {total}\nReferencia: {ref}\n\nEl día de su llegada, a partir de las 14:00, recibirá por SMS su número de habitación y su código de entrada.\n\nReserva no reembolsable y no modificable.\n\nHôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers, Francia\n+33 6 60 89 84 17\n\nHasta pronto,\nEl equipo del Hôtel La Rocade"),
"en": dict(titre="Your booking", appel="Call the hotel", payer1="Last step: payment", garde="We are holding the room for you until {h}.", payer="Pay {p} by card", revenir="The payment page opens separately. Then come back here: your confirmation appears by itself.",
  nonremb="Non-refundable booking, no changes", cours="Payment in progress", cours2="Your bank is confirming the payment. Please don't pay again, this page updates by itself.", ok="Booked and paid", ok2="Thank you! Your confirmation and invoice are on their way by email.",
  sms="On your arrival day, from 2 pm, we text you your room number and entry code.", ref="Reference", voir="Payment received", voir2="We are checking your room and will call you very soon.", fini="Time is up", fini2="The payment wasn't made in time. Nothing is booked and you haven't been charged.", refaire="Start again",
  prive="Private test: everything is real, but you only pay €1.", cgv="Terms of sale", cgv_clic="Read the terms of sale", accepte="I accept the terms of sale and understand that this booking is non-refundable.", bouton="Book and pay {p}", donnees="Your details are only used for your booking, your invoice and to send your code.",
  e_cgv="Tick the box to accept the terms of sale.", e_pay="Payment isn't working right now. Call us on +33 6 60 89 84 17 and we'll book with you.", e_tard="To arrive tonight, call us on +33 6 60 89 84 17.", f_objet="Your invoice - Hôtel La Rocade", f_texte="Hello,\n\nHere is the invoice for your booking.\n\nThe Hôtel La Rocade team",
  m_objet="Your booking is confirmed - Hôtel La Rocade, Pamiers", m_texte="Hello {prenom},\n\nYour booking is confirmed and paid.\n\n{ch}\nArrival: {du}, from 2 pm\nDeparture: {au}, before 12 noon\nGuests: {pers}\nPaid by card: {total}\nReference: {ref}\n\nOn your arrival day, from 2 pm, we text you your room number and entry code.\n\nNon-refundable booking, no changes.\n\nHôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers, France\n+33 6 60 89 84 17\n\nSee you soon,\nThe Hôtel La Rocade team"),
}
def cgv(l):
    """[(titre, texte)]. Changer VERSION_CGV a chaque modification : la version acceptee est gardee avec la commande."""
    med = reglage().get("mediateur") or ""
    if l == "es": return [
        ("Vendedor", "SASU MASEHO, SIRET 941 974 222 00015, TVA FR47941974222, 444 route de Laborde, 81170 Cordes-sur-Ciel, Francia, para el Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers. Teléfono: +33 6 60 89 84 17."),
        ("Precio", "El precio se muestra en euros, con IVA y tasa turística incluidos. El desayuno y las comidas no están incluidos, salvo que se indique."), ("Desayunos, mascotas y media pensión", "Los desayunos, el suplemento por mascota y la media pensión elegidos al reservar se pagan con la habitación y no se reembolsan si no se consumen. Las mascotas se admiten en la habitación, no en el restaurante ni en el desayuno; los perros guía y de asistencia se admiten gratis en todas partes. La media pensión incluye la cena (tres platos sin bebida, o dos platos y una bebida), la noche y el desayuno. La cena se sirve desde las 19:00, último pedido a las 21:00. El Chateaubriand de 360 g tiene un suplemento de 7 €."), ("Pago", "El total se paga con tarjeta al reservar, en la página segura de Qonto. El hotel no ve ni guarda los datos de la tarjeta. La reserva queda confirmada cuando se recibe el pago."),
        ("Sin cancelación ni reembolso", "La reserva no se puede cancelar, modificar ni reembolsar, tampoco si no se presenta, llega tarde o se marcha antes. Según el artículo L221-28 12° del Código de Consumo francés, no existe derecho de desistimiento para un alojamiento en fechas determinadas."),
        ("Si el hotel no puede alojarle", "Si la habitación no está disponible por causa del hotel, le proponemos una solución equivalente o le devolvemos todo lo pagado. Se mantienen sus derechos legales, también en caso de fuerza mayor."),
        ("Llegada y salida", "Habitación disponible a partir de las 14:00, salida antes de las 12:00. El código de entrada se envía por SMS al número indicado."), ("Datos personales", "Se usan para la reserva, la factura y el código. Puede pedir verlos, corregirlos o borrarlos llamando al hotel."),
        ("Reclamaciones", "Llame primero al hotel. Se aplica la ley francesa." + (f" Si no hay acuerdo, puede acudir gratis al mediador de consumo: {med}." if med else ""))]
    if l == "en": return [
        ("Seller", "SASU MASEHO, SIRET 941 974 222 00015, TVA FR47941974222, 444 route de Laborde, 81170 Cordes-sur-Ciel, France, for Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers. Phone: +33 6 60 89 84 17."),
        ("Price", "Prices are in euros and include VAT and tourist tax. Breakfast and meals are not included unless stated."), ("Breakfasts, pets and half board", "Breakfasts, the pet supplement and half board chosen when booking are paid with the room and are not refunded if not used. Pets are welcome in the room, not in the restaurant or at breakfast; guide and assistance dogs are welcome everywhere free of charge. Half board includes dinner (three courses without drink, or two courses and a drink), the night and breakfast. Dinner is served from 7 pm, last orders 9 pm. The 360 g Chateaubriand costs €7 extra."), ("Payment", "The full amount is paid by card when booking, on Qonto's secure page. The hotel never sees or keeps your card details. The booking is confirmed once payment is received."),
        ("No cancellation, no refund", "The booking cannot be cancelled, changed or refunded, including if you don't show up, arrive late or leave early. Under article L221-28 12° of the French Consumer Code, there is no right of withdrawal for accommodation on set dates."),
        ("If the hotel cannot host you", "If the room is unavailable because of the hotel, we offer an equivalent solution or refund everything you paid. Your legal rights still apply, including in cases of force majeure."),
        ("Arrival and departure", "Room available from 2 pm, departure before 12 noon. The entry code is texted to the number you give."), ("Personal data", "Used for the booking, the invoice and the code. You can ask to see, correct or delete it by calling the hotel."),
        ("Complaints", "Please call the hotel first. French law applies." + (f" If we cannot agree, you can use the consumer mediator free of charge: {med}." if med else ""))]
    return [
        ("Vendeur", "SASU MASEHO, SIRET 941 974 222 00015, TVA FR47941974222, 444 route de Laborde, 81170 Cordes-sur-Ciel, pour l'Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers. Téléphone : 06 60 89 84 17."),
        ("Prix", "Le prix est en euros, TVA et taxe de séjour comprises. Le petit-déjeuner et les repas ne sont pas compris, sauf si c'est écrit."), ("Petits-déjeuners, animaux et soirée étape", "Les petits-déjeuners, le supplément animal et la soirée étape choisis à la réservation sont payés avec la chambre et ne sont pas remboursés s'ils ne sont pas consommés. Les animaux sont acceptés dans la chambre, pas au restaurant ni au petit-déjeuner ; les chiens guides et d'assistance sont acceptés partout gratuitement. La soirée étape comprend le dîner (trois plats sans boisson, ou deux plats et une boisson), la nuit et le petit-déjeuner. Le dîner est servi à partir de 19 h, dernière commande à 21 h. Le Chateaubriand de 360 g est à 7 € de plus."), ("Paiement", "Le total est payé par carte au moment de la réservation, sur la page sécurisée de Qonto. L'hôtel ne voit pas et ne garde pas votre carte. La réservation est confirmée quand le paiement est reçu."),
        ("Ni annulation, ni remboursement", "La réservation ne peut pas être annulée, modifiée ni remboursée, même si vous ne venez pas, arrivez en retard ou partez plus tôt. Selon l'article L221-28 12° du Code de la consommation, il n'y a pas de droit de rétractation pour un hébergement à des dates fixées."),
        ("Si l'hôtel ne peut pas vous recevoir", "Si la chambre n'est pas disponible à cause de l'hôtel, nous vous proposons une solution équivalente ou nous vous remboursons tout ce que vous avez payé. Vos droits prévus par la loi restent valables, aussi en cas de force majeure."),
        ("Arrivée et départ", "Chambre disponible à partir de 14 h, départ avant 12 h. Le code d'entrée est envoyé par SMS au numéro donné."), ("Vos données", "Elles servent à la réservation, à la facture et au code. Vous pouvez demander à les voir, les corriger ou les effacer en appelant l'hôtel."),
        ("Réclamation", "Appelez d'abord l'hôtel. La loi française s'applique." + (f" Sans accord, vous pouvez saisir gratuitement le médiateur de la consommation : {med}." if med else ""))]
