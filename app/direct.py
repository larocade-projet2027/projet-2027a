# Projet 2027 - reservation directe sur NOTRE site (accord d'Ivo du 29/12/2026 : essais sur le site d'essai seulement).
# Le client choisit ses dates -> chambres libres et prix total -> nom et telephone -> numero de chambre donne par le Coeur.
# ESSAI : rien n'est envoye a Amenitiz ni aux plateformes, aucun paiement, et le nom / telephone / e-mail tapes ne sont NI gardes NI ecrits.
# Une reservation d'essai bloque la chambre 24 h sur le site d'essai seulement (pour verifier qu'on ne vend pas deux fois la meme).
# Avant la vraie vente : paiement, creation dans Amenitiz, et reservations futures SANS numero de chambre (absentes de occupation.json) a compter aussi.
import json, re, time, urllib.parse
from datetime import date, datetime, timedelta
import options as O, vente
TAXE, NUITS_MAX, GARDE, ESSAIS_MAX = 0.78, 30, 24 * 3600, 30
PLACES = {"sup": 2, "premium": 2, "pmr": 2, "triple": 3, "fam4": 4, "fam5": 5}
PHOTO = {"sup": "chambre-sup", "premium": "chambre-premium", "triple": "chambre-triple", "fam4": "chambre-familiale"}  # pas de photo de la PMR ni de la 151 : on n'en montre pas une autre

T = {
"fr": dict(titre="Réserver une chambre", du="Arrivée", au="Départ", ad="Adultes", en="Enfants", voir="Voir les prix", h1="Choisissez votre chambre", libre="{n} libre", libres="{n} libres", dern="Dernière chambre", nuit="nuit", nuits="nuits", par="{p} par nuit", moy="{p} par nuit en moyenne",
  total="Total {p}, taxe de séjour comprise", choisir="Choisir", rien="Plus aucune chambre à ces dates pour {n} personnes sur ce site.", appel="Appelez-nous, nous cherchons avec vous", inconnu="Nous ne pouvons pas vérifier les chambres libres en ce moment.", places="{n} personnes au maximum",
  pmr="Au rez-de-chaussée, accessible aux personnes à mobilité réduite.", fam5="60 m², pour 5 personnes.", promo="Prix spécial de ce soir compris", vous="Vos coordonnées", recap="Votre séjour", prenom="Prénom", nom="Nom", tel="Téléphone portable", aide="Pour recevoir votre code d'entrée par SMS. Hors de France, commencez par + et l'indicatif du pays.", mail="E-mail",
  finir="Terminer l'essai", changer="Changer de chambre ou de dates", chambre="Chambre", taxe="Taxe de séjour", tot="Total", e_nom="Écrivez votre prénom et votre nom.", e_tel="Ce numéro n'est pas complet ou n'est pas un portable. Exemple : 06 12 34 56 78.", e_mail="Cet e-mail n'est pas correct. Exemple : nom@exemple.fr.",
  e_dates="Ces dates ne sont pas possibles. Choisissez une arrivée à partir d'aujourd'hui et 30 nuits au maximum.", e_prix="Le prix vient de changer. Vérifiez le nouveau total avant de continuer.", e_pris="Cette chambre vient d'être prise. Voici celles qui restent.", e_trop="Trop d'essais en même temps. Réessayez plus tard.",
  ok="L'essai a marché", ok2="Ceci est un essai : aucune chambre n'est réservée et rien n'est à payer.", num="Le Cœur aurait donné la chambre {n}.", bandeau="Site d'essai : rien n'est vraiment réservé ici. Pour une vraie réservation : 06 60 89 84 17.", prive="Essai : votre nom, votre téléphone et votre e-mail ne sont pas gardés.", retour="Retour à l'accueil", vrai="Réserver pour de vrai", a="du {a} au {b}"),
"es": dict(titre="Reservar una habitación", du="Llegada", au="Salida", ad="Adultos", en="Niños", voir="Ver precios", h1="Elija su habitación", libre="{n} libre", libres="{n} libres", dern="Última habitación", nuit="noche", nuits="noches", par="{p} por noche", moy="{p} por noche de media",
  total="Total {p}, tasa turística incluida", choisir="Elegir", rien="No quedan habitaciones en estas fechas para {n} personas en este sitio.", appel="Llámenos y buscamos con usted", inconnu="Ahora no podemos comprobar las habitaciones libres.", places="{n} personas como máximo",
  pmr="En la planta baja, adaptada para personas con movilidad reducida.", fam5="60 m², para 5 personas.", promo="Precio especial de esta noche incluido", vous="Sus datos", recap="Su estancia", prenom="Nombre", nom="Apellidos", tel="Teléfono móvil", aide="Para recibir su código de entrada por SMS. Fuera de Francia, empiece por + y el prefijo del país.", mail="Correo electrónico",
  finir="Terminar la prueba", changer="Cambiar de habitación o de fechas", chambre="Habitación", taxe="Tasa turística", tot="Total", e_nom="Escriba su nombre y apellidos.", e_tel="Este número no está completo o no es un móvil. Ejemplo: +34 612 345 678.", e_mail="Este correo no es correcto. Ejemplo: nombre@ejemplo.es.",
  e_dates="Estas fechas no son posibles. Elija una llegada desde hoy y 30 noches como máximo.", e_prix="El precio acaba de cambiar. Compruebe el nuevo total antes de continuar.", e_pris="Esta habitación acaba de ocuparse. Estas son las que quedan.", e_trop="Demasiadas pruebas a la vez. Inténtelo más tarde.",
  ok="La prueba ha funcionado", ok2="Esto es una prueba: no hay ninguna habitación reservada ni nada que pagar.", num="Se habría asignado la habitación {n}.", bandeau="Sitio de prueba: aquí no se reserva nada de verdad. Para reservar: +33 6 60 89 84 17.", prive="Prueba: su nombre, su teléfono y su correo no se guardan.", retour="Volver al inicio", vrai="Reservar de verdad", a="del {a} al {b}"),
"en": dict(titre="Book a room", du="Arrival", au="Departure", ad="Adults", en="Children", voir="See prices", h1="Choose your room", libre="{n} left", libres="{n} left", dern="Last room", nuit="night", nuits="nights", par="{p} per night", moy="{p} per night on average",
  total="Total {p}, tourist tax included", choisir="Choose", rien="No rooms left on these dates for {n} people on this site.", appel="Call us and we'll look with you", inconnu="We can't check available rooms right now.", places="Up to {n} people",
  pmr="On the ground floor, accessible for guests with reduced mobility.", fam5="60 m², sleeps 5.", promo="Tonight's special price included", vous="Your details", recap="Your stay", prenom="First name", nom="Last name", tel="Mobile phone", aide="We text your entry code to this number. Outside France, start with + and the country code.", mail="Email",
  finir="Finish the test", changer="Change room or dates", chambre="Room", taxe="Tourist tax", tot="Total", e_nom="Enter your first and last name.", e_tel="This number is incomplete or not a mobile. Example: +44 7700 900123.", e_mail="This email isn't valid. Example: name@example.com.",
  e_dates="These dates aren't possible. Choose an arrival from today and 30 nights at most.", e_prix="The price has just changed. Check the new total before you continue.", e_pris="That room has just been taken. Here is what's left.", e_trop="Too many tests at once. Please try again later.",
  ok="The test worked", ok2="This is a test: no room is booked and there is nothing to pay.", num="You would have been given room {n}.", bandeau="Trial site: nothing is really booked here. To book: +33 6 60 89 84 17.", prive="Test: your name, phone and email are not kept.", retour="Back to home", vrai="Make a real booking", a="{a} to {b}"),
}
MOIS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), "en": "January February March April May June July August September October November December".split()}
def jour_txt(j, l): return f"{j.day} de {MOIS[l][j.month - 1]}" if l == "es" else f"{j.day} {MOIS[l][j.month - 1]}"
def euros(x, l): return f"€{x:.2f}" if l == "en" else f"{x:.2f}".replace(".", ",") + " €"

# ---------- Reservations d'essai (sans aucune donnee du client) ----------
def essais():
    with vente.V:
        try:
            with open(vente.f("essais.json")) as h: l = json.load(h)
            return [x for x in l if time.time() - x["t"] < GARDE and x["n"] and x["du"] < x["au"]]
        except Exception: return []   # fichier absent ou abime : on repart d'une liste vide
def supprimer(i):
    with vente.V:
        l = essais(); r = [x for x in l if x["id"] != i]
        if len(r) == len(l): raise vente.Refus("Cet essai n'existe plus")
        vente._poser("essais.json", r)

def VD():
    import vente_directe; return vente_directe
def tenues(): return essais() + VD().blocages()   # essais du site + chambres en cours de paiement ou payees

# ---------- Chambres libres et prix ----------
def nuits(du, au): return [du + timedelta(i) for i in range((au - du).days)]
def lire_dates(q, maint=None):
    """(du, au) ou None si impossible."""
    auj = (maint or datetime.now()).date()
    try: a, b = date.fromisoformat(q.get("start_date", "")), date.fromisoformat(q.get("end_date", ""))
    except ValueError: return None
    return (a, b) if auj <= a < b and (b - a).days <= NUITS_MAX and (b - auj).days <= vente.LOIN else None
def numeros_libres(v, t, js, occs, es):
    """Numeros libres TOUTES les nuits (le client ne change jamais de chambre)."""
    a, b = js[0].isoformat(), (js[-1] + timedelta(1)).isoformat()
    if any(v["ferme"].get(t, {}).get(j.isoformat()) for j in js): return []
    return [n for n in vente.NUMEROS[t] if not any(n in o for o in occs) and not any(v["hs"].get(str(n), {}).get(j.isoformat()) for j in js) and not any(x["n"] == n and x["du"] < b and a < x["au"] for x in es)]
def offres(du, au, adultes, enfants=0, maint=None, etape=False, voulu=None):
    """None si l'occupation n'est pas connue : on ne vend jamais a l'aveugle. Sinon la liste, du moins cher au plus cher."""
    q = maint or datetime.now(); v = vente.lire(); js = nuits(du, au); occs = [vente.occupees(j) for j in js]; pers = adultes + enfants
    if any(o is None for o in occs): return None
    if etape and O.refus_etape(js, adultes, enfants, q): return []
    speciaux = {p["chambre"]: p["prix"] for p in vente.pour_site("fr", q)["promos"] if "prix" in p}; es = tenues(); out = []
    sans = VD().sans_numero(js); inconnu = sans.get("?", 0)   # reservations deja prises mais sans numero : autant de chambres en moins
    for t in vente.NOMS:
        if PLACES[t] < pers or (etape and not O.prix_etape(t, adultes)): continue
        l = numeros_libres(v, t, js, occs, es)
        k = sans.get(t, 0) + inconnu
        if len(l) <= k: continue
        px = [O.prix_etape(t, adultes) if etape else vente.prix(v, t, j) for j in js]; promo = not etape and js[0] == q.date() and speciaux.get(t, 999) < px[0]
        if promo: px[0] = speciaux[t]   # le prix special ne vaut que pour la nuit de ce soir
        taxe = round(TAXE * adultes * len(js), 2)
        out.append({"id": t, "libres": len(l) - k, "n": l[0], "etape": etape, "chambre": round(sum(px), 2), "moyenne": sum(px) / len(js), "egal": len(set(px)) == 1, "taxe": taxe, "total": round(sum(px) + taxe, 2), "promo": promo})
    if etape: return sorted(out, key=lambda x: x["total"])
    serre = [x for x in out if PLACES[x["id"]] <= pers + 1 or x["id"] == voulu]   # les grandes chambres restent pour les familles tant qu'il y a mieux
    return sorted(serre or out, key=lambda x: (x["total"], x["id"] == "pmr"))

def portable(t):
    import sms_auto
    return sms_auto.telephone(t)
def valider(q, maint=None):
    """Renvoie (offre, dates, erreur) ; tout est recalcule ici, rien n'est cru sur parole."""
    d = lire_dates(q, maint)
    if not all(re.search(r"[^\W\d_]", (q.get(k) or "")[:60]) for k in ("prenom", "nom")): return None, d, "e_nom"
    if not portable((q.get("tel") or "")[:30]): return None, d, "e_tel"
    if not re.fullmatch(r"[^\s@]{1,64}@[^\s@]+\.[^\s@.]{2,}", (q.get("mail") or "").strip()[:200]): return None, d, "e_mail"
    if not d: return None, d, "e_dates"
    et = O.est_etape(q); ps = personnes(q); js = nuits(*d)
    if et and O.refus_etape(js, *ps, maint): return None, d, O.refus_etape(js, *ps, maint)
    o = next((x for x in offres(*d, *ps, maint, et, q.get("ch")) or [] if x["id"] == q.get("ch")), None)
    if not o: return None, d, "e_pris"
    o = O.completer(o, q, sum(ps), len(js))
    if O.societe(q)[1]: return None, d, "e_soc"
    if q.get("total") != f"{o['total']:.2f}": return None, d, "e_prix"
    if q.get("cgv") != "oui": return None, d, "e_cgv"
    return o, d, ""
def essayer(q, maint=None):
    """Essai : la chambre est bloquee 24 h sur le site d'essai, rien d'autre."""
    with vente.V:   # une seule reservation a la fois : jamais deux fois la meme chambre
        o, d, err = valider(q, maint)
        if err: return None, err
        l = essais()
        if len(l) >= ESSAIS_MAX: return None, "e_trop"
        x = {"id": f"{time.time_ns():x}", "t": time.time(), "ch": o["id"], "n": o["n"], "du": d[0].isoformat(), "au": d[1].isoformat(), "pers": sum(personnes(q)), "total": o["total"]}
        vente._poser("essais.json", l + [x]); return x, ""
def personnes(q):
    n = lambda k, bas, d: min(5, max(bas, int(q[k]))) if re.fullmatch(r"\d", q.get(k, "")) else d
    return n("adults", 1, 2), n("children", 0, 0)

# ---------- Page du client : marche sans JavaScript ----------
class Aller(Exception):
    """Commande prete : le navigateur va sur la page de paiement."""
def page(l, q, poste=False, maint=None, mode="essai", r=None):
    """mode : essai (rien de vrai), prive (Ivo, tout est vrai pour 1 euro) ou ouvert (vraie vente) : voir vente_directe.py."""
    import site_rocade as S
    vrai = mode != "essai"; M = VD().M[l]; X = O.T[l]; t, e = {**X, **M, **T[l]}, S.e; et = O.est_etape(q); t["bandeau"] = {"essai": t["bandeau"], "prive": M["prive"], "ouvert": ""}[mode]
    if vrai: t["e_trop"] = t["e_pay"]
    maint = maint or datetime.now(); auj = maint.date(); ad, en = personnes(q); err = ""; res = None
    d = lire_dates(q, maint)
    if not d:
        if q.get("start_date"): err = "e_dates"
        d = (auj, auj + timedelta(1))
    if poste and vrai:
        o, dd, err = valider(q, maint)
        if not err:
            jeton, err = VD().commander(q, l, mode, o, dd, personnes(q), r)
            if jeton: raise Aller("/commande/" + jeton)
    elif poste: res, err = essayer(q, maint)
    chemin = "/reserver" if l == "fr" else f"/{l}/reserver"; ici = {"start_date": d[0].isoformat(), "end_date": d[1].isoformat(), "adults": ad, "children": en, **({"formule": "etape"} if et else {})}
    nb = (d[1] - d[0]).days; quand = (lambda x: x[0].upper() + x[1:])(t["a"].format(a=jour_txt(d[0], l), b=jour_txt(d[1], l))) + f", {nb} {t['nuits' if nb > 1 else 'nuit']}"
    tel = f'<a class="bt" href="tel:{S.TEL_LIEN}">{e(t["appel"])}</a>'; nom = lambda c: O.titre(l, c, et); acc = "/" if l == "fr" else "/" + l
    fil = lambda n: O.fil(l, n)
    alerte = f'<p class="alerte" role="alert">{e(t[err])}</p>' if err else ""
    refus = O.refus_etape(nuits(*d), ad, en, maint) if et else ""
    tout = offres(*d, ad, en, maint, et, q.get("ch")) or [] if not res else []; o = next((x for x in tout if x["id"] == q.get("ch")), None)
    if o: base = o["total"]; o = O.completer(o, q, ad + en, nb)
    if res:
        corps = (f'<h1>{e(t["ok"])}</h1><p class="alerte ok" role="status">{e(t["ok2"])}</p><div class="recap"><h2>{e(nom(res["ch"]))}</h2><p>{e(quand)}</p><p>{e(t["num"].format(n=res["n"]))}</p><p class="gros">{e(t["tot"])} : {euros(res["total"], l)}</p></div>'
                 f'<div class="suite"><a class="bt" href="{"/" if l == "fr" else "/" + l}">{e(t["retour"])}</a><a class="lien" href="{S.RESERVER.format(l=l)}">{e(t["vrai"])}</a></div>')
    elif o and err != "e_dates":
        ch = lambda k, typ, auto, plus="": f'<label for="{k}">{e(t[k])}<input id="{k}" name="{k}" type="{typ}" autocomplete="{auto}" maxlength="80" required value="{e(q.get(k, ""))}"{plus}></label>'
        sel = lambda k, maxi: f'<select id="{k}" name="{k}" aria-describedby="d-{k}">' + "".join(f'<option value="{i}"{" selected" if i == o[k] else ""}>{i or e(X["aucun"])}</option>' for i in range(maxi + 1)) + "</select>"
        opt1 = lambda k, lab, txt, maxi: f'<div class="option"><div><label for="{k}">{e(lab)}</label><p id="d-{k}">{txt}</p></div>{sel(k, maxi)}</div>'
        mx = O.pdj_max(o, ad + en, nb)
        options = (f'<fieldset class="options"><legend>{e(X["ajoutez"])}</legend>' + (f'<p class="inclus">{e(X["et1"])}</p>' if et else opt1("pdj", X["pdj"], e(X["pdj2"].format(p=euros(O.PDJ, l))), mx))
                   + opt1("animaux", X["ani"], e(X["ani2"].format(p=euros(O.ANIMAL, l))) + f'<br>{e(X["guide"])}', O.ANIMAUX_MAX) + "</fieldset>")
        libre = lambda k, lab, auto: f'<label for="{k}">{e(lab)}<input id="{k}" name="{k}" type="text" autocomplete="{auto}" maxlength="150" value="{e(q.get(k, ""))}"></label>'
        soc = (f'<details class="soc"{" open" if et or err == "e_soc" or q.get("societe") else ""}><summary>{e(X["soc1"])}</summary><p class="petit">{e(X["soc2"])}</p>' + libre("societe", X["soc"], "organization") + libre("adresse", X["adr"], "street-address") + libre("siret", X["siret"], "off") + "</details>")
        ligne = lambda k, lab, p: f'<dt id="l-{k}" data-t="{e(lab)}"{"" if o[k] else " hidden"}>{e(lab)} x {o[k]}</dt><dd id="m-{k}"{"" if o[k] else " hidden"}>{euros(p, l)}</dd>'
        caches = "".join(f'<input type="hidden" name="{k}" value="{e(x)}">' for k, x in {**ici, "ch": o["id"], "total": f"{o['total']:.2f}"}.items())
        corps = (f'{fil(2)}<h1>{e(X["complet"])}</h1>{alerte}<div class="deuxc"><form class="infos" method="post" action="{chemin}" data-base="{round(base * 100)}" data-pdj="{round(O.PDJ * 100)}" data-animal="{round(O.ANIMAL * 100) * nb}">{caches}{options}<h2>{e(t["vous"])}</h2>{ch("prenom", "text", "given-name")}{ch("nom", "text", "family-name")}{ch("tel", "tel", "tel", " aria-describedby=at")}<p id="at" class="petit">{e(t["aide"])}</p>{ch("mail", "email", "email")}{soc}'
                 f'<p class="nonremb">{e(t["nonremb"])}</p><details class="cgv"><summary>{e(t["cgv_clic"])}</summary>{"".join(f"<h3>{e(a)}</h3><p>{e(b)}</p>" for a, b in VD().cgv(l))}</details><label class="ok"><input type="checkbox" name="cgv" value="oui" required>{e(t["accepte"])}</label>'
                 f'<button class="bt" id="payer"{f""" data-t="{e(t["bouton"])}" """ if mode == "ouvert" else ""}>{e(t["bouton"].format(p=euros(VD().PRIX_PRIVE if mode == "prive" else o["total"], l)) if vrai else t["finir"])}</button><p class="petit">{e(t["donnees"] if vrai else T[l]["prive"])}</p></form><div class="recap"><h2>{e(t["recap"])}</h2><p><b>{e(O.nom(l, o["id"], et))}</b><br>{e(quand)}</p><dl><dt>{e(X["etape"] if et else t["chambre"])}</dt><dd>{euros(o["chambre"], l)}</dd>{"" if et else ligne("pdj", X["pdj"], o["p_pdj"])}{ligne("animaux", X["ani"], o["p_animaux"])}<dt>{e(t["taxe"])}</dt><dd>{euros(o["taxe"], l)}</dd><dt class="gros">{e(t["tot"])}</dt><dd class="gros" id="tot">{euros(o["total"], l)}</dd></dl>'
                 + (f'<p>{e(t["promo"])}</p>' if o["promo"] else "") + f'<a class="lien" href="{chemin}?{e(urllib.parse.urlencode(ici))}">{e(t["changer"])}</a></div></div>')
    else:
        opt = lambda a, b, s: "".join(f'<option{" selected" if i == s else ""}>{i}</option>' for i in range(a, b))
        cartes = ""
        for x in tout:
            c = x["id"]; desc = X["lits2"] if et and c == "triple" else {"pmr": t["pmr"], "fam5": t["fam5"]}.get(c) or next(y[3] for y in S.T[l]["ch"] if y[1] == PHOTO[c])
            reste = t["dern"] if x["libres"] == 1 else t["libres"].format(n=x["libres"]) if x["libres"] <= 3 else ""
            cartes += (f'<li class="carte{"" if c in PHOTO else " sans"}">' + (f'<div class="im">{S.img(PHOTO[c], nom(c), tailles="(max-width:760px) 100vw, 320px")}</div>' if c in PHOTO else "") + f'<div class="tx"><h2>{e(nom(c))}</h2><p>{e(desc)}</p>' + (f'<p class="reste">{e(reste)}</p>' if reste else "") + "</div>"
                      
                       f'<div class="px"><p class="gros">{e(t["par" if x["egal"] else "moy"].format(p=euros(x["moyenne"], l)))}</p><p>{e(t["total"].format(p=euros(x["total"], l)))}</p>' + (f'<p class="reste">{e(t["promo"])}</p>' if x["promo"] else "")
                       + f'<a class="bt" href="{chemin}?{e(urllib.parse.urlencode({**ici, "ch": c}))}" aria-label="{e(t["choisir"] + " : " + nom(c))}">{e(t["choisir"])}</a></div></li>')
        if not cartes:
            connu = vente.occupees(d[0]) is not None
            if refus and connu: t["rien"] = X[refus]; alerte = "" if err == refus else alerte
            cartes = f'<li class="vide"><p>{e(t["rien"].format(n=ad + en) if connu else t["inconnu"])}</p>{tel}</li>'
        formule = (f'<fieldset class="formule"><legend>{e(X["etape_q"])}</legend>' + "".join(f'<label><input type="radio" name="formule" value="{v}"{" checked" if et == (v == "etape") else ""}><span>{e(X[k])}</span></label>' for v, k in (("", "seule"), ("etape", "etape"))) + "</fieldset>")
        note = f'<p class="note">{e(X["et1"])} {e(X["plus"])} <a href="{acc}#etape">{e(X["carte"])}</a></p>' if et else f'<p class="note">{e(X["ajout"])}</p>'
        corps = (f'{fil(1)}<h1>{e(t["h1"])}</h1>{alerte}<form class="dates" id="resa" method="get" action="{chemin}">{formule}<label for="du">{e(t["du"])}<input id="du" name="start_date" type="date" min="{auj}" value="{d[0]}" required></label><label for="au">{e(t["au"])}<input id="au" name="end_date" type="date" min="{auj + timedelta(1)}" value="{d[1]}" required></label>'
                 f'<label for="ad">{e(t["ad"])}<select id="ad" name="adults">{opt(1, 6, ad)}</select></label><label for="en">{e(t["en"])}<select id="en" name="children">{opt(0, 5, en)}</select></label><button class="bt sombre">{e(t["voir"])}</button></form><p class="quand">{e(quand)}</p>{note}<ul class="liste">{cartes}</ul>')
    langues = "".join(f'<a href="{"" if k == "fr" else "/" + k}/reserver?{e(urllib.parse.urlencode(ici))}" lang="{k}" hreflang="{k}"{" aria-current=page" if k == l else ""}>{k.upper()}</a>' for k in T)
    return S.tete(l, {**S.T[l], "essai": t["bandeau"]}, t["titre"] + " - Hôtel La Rocade") + f'<header class="haut plein"><b><a href="{"/" if l == "fr" else "/" + l}">Hôtel La Rocade</a></b><span class="l">{langues}</span></header><main class="direct">{corps}</main><script src="/site/reserver.js?v={S.VERSION}" defer></script></body></html>'

def vue():
    """Pour la page d'Ivo (/gerer)."""
    return [{**{k: x[k] for k in ("id", "n", "du", "au", "pers", "total")}, "nom": vente.NOMS[x["ch"]]} for x in reversed(essais())]
def controler():
    """Essai complet a blanc (rien n'est ecrit) : les 3 langues, et aucune chambre deja prise dans ce qui est propose."""
    j = date.today(); o = offres(j, j + timedelta(1), 2)
    for l in T:
        for q in ({}, {"formule": "etape", "adults": "1"}, {"ch": "sup", "pdj": "2", "animaux": "1"}):
            if "</html>" not in page(l, q): raise ValueError("page " + l)
    if o and any(x["n"] in (vente.occupees(j) or ()) for x in o): raise ValueError("chambre occupee proposee")
    return {"ok": True, "types_libres_ce_soir": None if o is None else len(o), "essais": len(essais())}
