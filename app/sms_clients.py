# Code Wi-Fi : dans les Réglages du Cœur (case « wifi_code »), jamais dans ce dépôt public.
# SMS aux clients qui arrivent tard (textes valides par Ivo le 19/12/2026).
# Un seul code (4 chiffres puis V) ouvre le portail, la porte en haut de l'escalier « Chambres – Entrée de nuit » (étage) et la chambre.
FIN = "Départ avant 12 h. Hôtel non-fumeur.\nBon séjour ! Aide : 06 60 89 84 17"
EVITER = "ne prenez pas la rampe en face du portail, qui mène au restaurant, et ne montez pas l'escalier"

OTA = {"booking": "Booking", "expedia": "Expedia", "agoda": "Agoda", "airbnb": "Airbnb", "hotels.com": "Hotels.com", "hrs": "HRS"}

def plateforme(source):
    """Nom de la plateforme (Booking, Expedia, Agoda…) ou "" si reservation directe Amenitiz (taxe de sejour deja payee)."""
    t = (source or "").lower()
    for k, v in OTA.items():
        if k in t: return v
    return ""

def texte_sms(prenom, chambre, code, wifi="", source=""):
    ch = str(chambre).strip(); p = (prenom or "").strip()
    bonsoir = f"Bonsoir {p}," if p else "Bonsoir,"
    tete = "Hôtel La Rocade – Pamiers\n"
    if ch in ("101", "102"):
        corps = (f"{bonsoir} votre chambre : {ch}, au rez-de-chaussée.\nVotre code : {code} puis V. Il ouvre le portail et votre chambre.\n"
                 "Après le portail, allez au pied de l'escalier et tournez à droite. Ne montez pas l'escalier : votre chambre est là.")
    elif ch in ("105", "106"):
        corps = (f"{bonsoir} votre chambre : {ch}, au rez-de-chaussée (accès PMR).\nVotre code : {code} puis V. Il ouvre le portail et votre chambre.\n"
                 f"Après le portail, {EVITER}. Allez jusqu'à l'entrée de la réception et continuez : juste après la réception, prenez la rampe PMR, votre chambre est là.")
    elif ch in ("103", "104"):
        corps = (f"{bonsoir} votre chambre : {ch}, au rez-de-chaussée.\nVotre code : {code} puis V. Il ouvre le portail et votre chambre.\n"
                 f"Après le portail, {EVITER}. Allez jusqu'à l'entrée de la réception et continuez. Juste après la réception, au début de la rampe PMR, ne la montez pas : "
                 "tournez à droite et suivez le petit trottoir en béton sur environ 5 mètres. Votre chambre est là.")
    else:
        corps = (f"{bonsoir} votre chambre : {ch}, au 1er étage.\nVotre code : {code} puis V. Il ouvre le portail, la porte en haut de l'escalier et votre chambre.\n"
                 "Après le portail, dans la cour, montez l'escalier marqué « Chambres – Entrée de nuit ». En haut, tapez votre code + V pour ouvrir la porte : votre chambre est à cet étage.")
    w = f"\nCode Wi-Fi : {wifi.strip()}" if (wifi or "").strip() else ""
    taxe = "\nTaxe de séjour : 0,78 € par adulte et par nuit, gratuit pour les enfants. À régler au départ (espèces ou carte)." if plateforme(source) else ""
    return tete + corps + w + "\n" + FIN.replace("\nBon séjour", taxe + "\nBon séjour")

def texte_infos(source=""):
    """2e SMS : petit-dejeuner, restaurant, et (plateformes seulement) demande de commentaire."""
    t = ("Hôtel La Rocade – À savoir\n"
         "Petit-déjeuner buffet tous les jours de 6 h 30 à 9 h 30 : 10,90 €.\n"
         "Restaurant le soir à partir de 19 h, sur réservation (commandes jusqu'à 21 h). Fermé le dimanche.\n"
         "Fidélité : chaque 11e nuit passée chez nous dans l'année est offerte !")
    p = plateforme(source)
    if p: t += f"\nVous avez aimé votre séjour ? Un petit commentaire sur {p} nous aiderait beaucoup. Merci !"
    return t

# Regle d'Ivo (20/12/2026) : les 2 SMS partent a TOUS les clients du jour, a partir de 14 h (plus seulement le soir).
# Reservation MANUELLE : jamais de SMS (donc jamais de code) sauf si le commentaire contient « payé » (paye, PAYE,
# ou « PEJE », comme Ivo l'ecrit, ou en tcheque « zaplaceno »). Les reservations en ligne (Amenitiz, Booking, Expedia, Agoda...) sont payees.
HEURE_ENVOI = 14

def _sans_accents(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()

def doit_envoyer(source, commentaire):
    s = _sans_accents(source)
    if "manuel" in s or "manual" in s:
        c = _sans_accents(commentaire)
        return any(m in c for m in ("paye", "peje", "placeno"))
    return True
