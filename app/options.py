# Projet 2027 - ce que le client ajoute et paie en reservant sur notre site (Ivo, 02/01/2027) : petits-dejeuners, animaux, soiree etape.
# Petit-dejeuner buffet 10,90 EUR, au nombre voulu. Animal 10 EUR par animal et par nuit : dans la chambre, jamais au restaurant ni au petit-dejeuner.
# Soiree etape (diner + nuit + petit-dejeuner) : Superieure 104,90 ; Premium 10 EUR de plus ; 2 personnes, 2 lits separes (chambre Triple, 101-103) 144,90. Pas de promotion dessus.
# Jamais vendue pour un dimanche soir (restaurant ferme), ni un jour ou Ivo a ferme le restaurant (/gerer), ni pour ce soir apres 20 h 30 (derniere commande 21 h).
# Tout est recalcule ici : un total envoye par le navigateur n'est jamais cru.
import re
from datetime import datetime
import carte_site, vente
PDJ, ANIMAL, ANIMAUX_MAX, PREMIUM_PLUS, LIMITE = 10.90, 10.00, 3, 10.00, (20, 30)
TVA_ANIMAL = 20   # supplement animal : taux normal par prudence, a confirmer par le comptable ; chambre, petit-dejeuner et soiree etape : 10
T = {
"fr": dict(seule="Chambre seule", etape="Soirée étape", etape_q="Votre formule", et1="Dîner, nuit et petit-déjeuner compris. Le dîner est au choix dans toute la carte.", carte="Voir la carte et ce qui est compris", lits="Chambre à deux lits séparés", lits2="Un lit double et un lit simple, pour deux collègues.",
  et_dim="Le restaurant est fermé le dimanche soir : pas de soirée étape cette nuit-là. Changez les dates ou prenez la chambre seule.", et_ferme="Le restaurant est fermé un des soirs choisis : pas de soirée étape. Changez les dates ou prenez la chambre seule.", et_tard="Il est trop tard pour dîner ce soir. Prenez la chambre seule ou appelez-nous.",
  et_pers="La soirée étape se réserve ici pour 1 ou 2 adultes par chambre. Pour plus de monde, faites une réservation par chambre ou appelez-nous.", ajout="Petits-déjeuners et animaux : à ajouter à l'étape suivante.", ajoutez="Ajoutez à votre séjour", pdj="Petits-déjeuners", pdj2="Buffet de 6 h 30 à 9 h 30, {p} chacun. Choisissez le nombre pour tout le séjour.", ani="Animaux", ani2="{p} par animal et par nuit. Acceptés dans la chambre, mais pas au restaurant ni au petit-déjeuner.", guide="Chien guide ou d'assistance : gratuit et accepté partout, ne l'ajoutez pas.",
  aucun="Aucun", pdjc="Petits-déjeuners compris", soc="Société", soc1="Facture au nom d'une société", complet="Complétez votre réservation", soc2="Facultatif. Remplissez ces cases pour une facture au nom de votre société.", adr="Adresse de la société", siret="SIRET ou numéro de TVA", e_soc="Pour une facture de société, écrivez aussi son adresse.", et_mail="Dîner compris chaque soir, au choix dans la carte : entrée, plat et dessert (boisson en plus), ou deux plats et une boisson.\nLe restaurant sert à partir de 19 h, dernière commande à 21 h.\nPetit-déjeuner compris, de 6 h 30 à 9 h 30.", ani_mail="Les animaux ne sont pas acceptés au restaurant ni au petit-déjeuner.", ligne_pdj="Petit-déjeuner buffet", ligne_ani="Supplément animal", nuitee="nuit", plus="Plusieurs chambres ? Faites une réservation par chambre."),
"es": dict(seule="Solo habitación", etape="Media pensión", etape_q="Su fórmula", et1="Cena, noche y desayuno incluidos. La cena se elige en toda la carta.", carte="Ver la carta y lo que incluye", lits="Habitación con dos camas separadas", lits2="Una cama doble y una individual, para dos compañeros.",
  et_dim="El restaurante cierra los domingos por la noche: no hay media pensión esa noche. Cambie las fechas o elija solo habitación.", et_ferme="El restaurante está cerrado una de las noches elegidas: no hay media pensión. Cambie las fechas o elija solo habitación.", et_tard="Es demasiado tarde para cenar esta noche. Elija solo habitación o llámenos.",
  et_pers="La media pensión se reserva aquí para 1 o 2 adultos por habitación. Para más personas, haga una reserva por habitación o llámenos.", ajout="Desayunos y mascotas: se añaden en el paso siguiente.", ajoutez="Añada a su estancia", pdj="Desayunos", pdj2="Bufé de 6:30 a 9:30, {p} cada uno. Elija el número para toda la estancia.", ani="Mascotas", ani2="{p} por animal y noche. Admitidas en la habitación, pero no en el restaurante ni en el desayuno.", guide="Perro guía o de asistencia: gratis y admitido en todas partes, no lo añada.",
  aucun="Ninguno", pdjc="Desayunos incluidos", soc="Empresa", soc1="Factura a nombre de una empresa", complet="Complete su reserva", soc2="Opcional. Rellene estas casillas para una factura a nombre de su empresa.", adr="Dirección de la empresa", siret="NIF o número de IVA", e_soc="Para una factura de empresa, escriba también su dirección.", et_mail="Cena incluida cada noche, a elegir en la carta: entrante, plato y postre (bebida aparte), o dos platos y una bebida.\nEl restaurante abre a las 19:00, último pedido a las 21:00.\nDesayuno incluido, de 6:30 a 9:30.", ani_mail="Las mascotas no se admiten en el restaurante ni en el desayuno.", ligne_pdj="Desayuno bufé", ligne_ani="Suplemento mascota", nuitee="noche", plus="¿Varias habitaciones? Haga una reserva por habitación."),
"en": dict(seule="Room only", etape="Half board", etape_q="Your package", et1="Dinner, room and breakfast included. Dinner is your choice from the whole menu.", carte="See the menu and what's included", lits="Room with two separate beds", lits2="One double and one single bed, for two colleagues.",
  et_dim="The restaurant is closed on Sunday evenings, so half board isn't available that night. Change your dates or choose room only.", et_ferme="The restaurant is closed on one of your evenings, so half board isn't available. Change your dates or choose room only.", et_tard="It is too late for dinner tonight. Choose room only or call us.",
  et_pers="Half board can be booked here for 1 or 2 adults per room. For more people, make one booking per room or call us.", ajout="Breakfasts and pets: add them in the next step.", ajoutez="Add to your stay", pdj="Breakfasts", pdj2="Buffet from 6.30 to 9.30 am, {p} each. Choose the number for the whole stay.", ani="Pets", ani2="{p} per animal per night. Welcome in the room, but not in the restaurant or at breakfast.", guide="Guide or assistance dog: free and welcome everywhere, don't add it.",
  aucun="None", pdjc="Breakfasts included", soc="Company", soc1="Invoice in a company name", complet="Complete your booking", soc2="Optional. Fill these in for an invoice in your company's name.", adr="Company address", siret="Company or VAT number", e_soc="For a company invoice, please enter its address too.", et_mail="Dinner included every evening, chosen from the menu: starter, main and dessert (drink not included), or two courses and a drink.\nThe restaurant opens at 7 pm, last orders 9 pm.\nBreakfast included, 6.30 to 9.30 am.", ani_mail="Pets are not allowed in the restaurant or at breakfast.", ligne_pdj="Buffet breakfast", ligne_ani="Pet supplement", nuitee="night", plus="Several rooms? Make one booking per room."),
}
ETAPES = {"fr": ("Chambre", "Coordonnées", "Paiement"), "es": ("Habitación", "Datos", "Pago"), "en": ("Room", "Details", "Payment")}
def fil(l, n):
    """Ou en est le client : 1 chambre, 2 coordonnees, 3 paiement."""
    return '<ol class="fil">' + "".join(f'<li{" aria-current=step" if i == n else " class=fait" if i < n else ""}>{x}</li>' for i, x in enumerate(ETAPES[l], 1)) + "</ol>"
def est_etape(q): return q.get("formule") == "etape"
def fermetures():
    """Soirs ou Ivo ferme le restaurant (/gerer)."""
    import vente_directe
    try: return set(vente_directe.reglage().get("resto_ferme") or [])
    except Exception: return set()
def refus_etape(js, adultes, enfants, maint=None):
    """"" si la soiree etape est possible pour toutes ces nuits, sinon la cle du message."""
    m = maint or datetime.now()
    if adultes > 2 or enfants: return "et_pers"
    if any(j.weekday() == 6 for j in js): return "et_dim"
    if fermetures() & {j.isoformat() for j in js}: return "et_ferme"
    return "et_tard" if js[0] == m.date() and (m.hour, m.minute) >= LIMITE else ""
def prix_etape(t, adultes):
    """Prix par nuit, ou None si ce type de chambre ne se vend pas en soiree etape."""
    un, deux = carte_site.PRIX_ETAPE
    return {("sup", 1): un, ("premium", 1): un + PREMIUM_PLUS, ("triple", 2): deux}.get((t, adultes))
def nom(l, ch, etape): return vente.NOMS_SITE[l][ch] if not etape else T[l]["etape"] + ", " + (lambda x: x[0].lower() + x[1:])(T[l]["lits"] if ch == "triple" else vente.NOMS_SITE[l][ch])
def titre(l, ch, etape): return T[l]["lits"] if etape and ch == "triple" else vente.NOMS_SITE[l][ch]
def nombre(q, k, maxi):
    x = str(q.get(k) or ""); return min(int(x), maxi) if re.fullmatch(r"\d{1,3}", x) else 0
def pdj_max(o, pers, nb): return 0 if o.get("etape") else pers * nb
def completer(o, q, pers, nb):
    """L'offre avec les options choisies et le vrai total."""
    p, a = nombre(q, "pdj", pdj_max(o, pers, nb)), nombre(q, "animaux", ANIMAUX_MAX)
    return {**o, "pdj": p, "animaux": a, "p_pdj": round(PDJ * p, 2), "p_animaux": round(ANIMAL * a * nb, 2), "total": round(o["total"] + PDJ * p + ANIMAL * a * nb, 2)}
def societe(q):
    """(champs propres, erreur)."""
    c = lambda k, n: re.sub(r"[^\w\s'’.,&()/+-]", "", " ".join(str(q.get(k) or "").split()))[:n].strip()
    s = {"societe": c("societe", 80), "adresse": c("adresse", 150), "siret": c("siret", 30)}
    return s, "e_soc" if (s["societe"] or s["siret"]) and not (s["societe"] and len(s["adresse"]) >= 8) else ""
def pour_personnel(o):
    """Morceau du commentaire Amenitiz : ce qui est deja paye."""
    p, a = o.get("pdj", 0), o.get("animaux", 0); s = re.sub(r"\d{3,}", "", o.get("societe") or "").strip()   # jamais un numero pris pour une chambre
    return "".join([" // SOIRÉE ÉTAPE payée (dîner + petit-déjeuner compris)" if o.get("etape") else "", f" // {p} petit{'s' if p > 1 else ''}-déjeuner{'s' if p > 1 else ''} payé{'s' if p > 1 else ''}" if p else "",
                    f" // {a} {'animaux payés' if a > 1 else 'animal payé'} (pas au restaurant ni au petit-déjeuner)" if a else "", f" // Société {s}" if s else ""])
def resume(o, l, euros):
    """Lignes (texte, prix) pour les recapitulatifs ; o = commande ou offre completee."""
    t = T[l]; L = []
    if o.get("pdj"): L.append((f"{t['pdj']} x {o['pdj']}", euros(o["p_pdj"], l)))
    if o.get("animaux"): L.append((f"{t['ani']} x {o['animaux']}", euros(o["p_animaux"], l)))
    return L
def positions(o, l, nb):
    """Lignes de facture des options."""
    t = T[l]; L = []
    if o.get("pdj"): L.append({"name": t["ligne_pdj"], "quantity": o["pdj"], "total_price_gross": o["p_pdj"], "tax": 10})
    if o.get("animaux"): L.append({"name": t["ligne_ani"], "quantity": o["animaux"] * nb, "total_price_gross": o["p_animaux"], "tax": TVA_ANIMAL})
    return L
