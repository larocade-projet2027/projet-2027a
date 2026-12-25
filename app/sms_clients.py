# Code Wi-Fi : dans les Réglages du Cœur (case « wifi_code »), jamais dans ce dépôt public.
# SMS aux clients qui arrivent tard (textes valides par Ivo le 19/12/2026).
# Un seul code (ecrit « 2275V » : regle d'Ivo du 25/12/2026, jamais « 2275 puis V ») ouvre le portail, la porte en haut de l'escalier « Chambres – Entrée de nuit » (étage) et la chambre.
import re
FIN = "Départ avant 12 h. Hôtel non-fumeur.\nBon séjour ! Aide : 06 60 89 84 17"
EVITER = "merci de ne pas prendre la rampe en face du portail, qui mène au restaurant, et de ne pas monter l'escalier"

OTA = {"booking": "Booking", "expedia": "Expedia", "agoda": "Agoda", "airbnb": "Airbnb", "hotels.com": "Hotels.com", "hrs": "HRS"}

def plateforme(source):
    """Nom de la plateforme (Booking, Expedia, Agoda…) ou "" si reservation directe Amenitiz (taxe de sejour deja payee)."""
    t = (source or "").lower()
    for k, v in OTA.items():
        if k in t: return v
    return ""

# Politesse (Ivo, 25/12/2026) : « Bonjour Monsieur » ou « Bonjour Madame », d'apres le titre (M., Mme) sinon le prenom.
# Prenom inconnu, mixte ou doute : « Bonjour Madame, Monsieur ». Jamais de devinette.
_H = set("""adrien alain albert alexandre alexis andre anthony antoine antonio arnaud arthur aurelien baptiste bastien benjamin benoit bernard bertrand bruno carlos cedric
charles christian christophe clement cyril damien daniel david denis didier dimitri dominic edouard emmanuel enzo eric etienne fabien fabrice fernando florent florian francis francisco franck
francois frederic gabriel gael gaetan georges gerard gilbert gilles giovanni gregory guillaume guy henri herve hugo ibrahim jacques javier jean jerome jeremy joel johan jonathan jordan jorge jose joseph juan
julien kevin laurent leo leon lionel loic louis luc lucas ludovic manuel marc marcel marco mario martin mathieu matthieu matteo maurice maxime michael michel mickael miguel mohamed mohammed ahmed ali nathan nicolas noel
olivier oscar paco pablo pascal patrice patrick paul pedro philippe pierre quentin raphael raymond remi remy renaud rene richard robert robin roger roland romain samuel sebastien serge simon stefan stephane steve
sylvain theo thibault thierry thomas tony valentin victor vincent xavier yann yannick yves yvan""".split())
_F = set("""adele agathe agnes alexandra alice alicia aline amandine amelie anais andrea angelique anna anne annie arlette audrey aurelie aurore beatrice benedicte berengere brigitte camelia carine carla caroline catherine cecile
celine chantal charlene charline charlotte chloe christelle christiane christine claire clara claudine clemence colette coralie corinne cristina cynthia danielle delphine denise diane dorothee elena elisabeth elise elodie
emilie emma emmanuelle estelle eva evelyne fabienne fanny florence francine francoise frederique gaelle genevieve geraldine ghislaine gisele helene ines ingrid irene isabelle jacqueline jeanne jennifer jessica joelle josiane
julia julie juliette justine karine laetitia laura laure laurence lea leila liliane lisa louise lucie lydie magali manon margaux margot marguerite maria marianne marie marina marine marion marlene martine maryse mathilde
melanie melissa michele michelle mireille monique muriel myriam nadia nadine nathalie nelly nicole noemie odile oceane pascale patricia paula pauline raphaelle regine renee rose sabine sabrina sandra sandrine sara sarah severine
simone solange sonia sophie stephanie suzanne sylvie tatiana therese valerie vanessa veronique virginie viviane yvette yvonne zoe""".split())

def civilite(nom):
    """« Monsieur », « Madame » ou « Madame, Monsieur » si on n'est pas sur."""
    mots = [m for m in re.split(r"[^a-z]+", _sans_accents(nom)) if m]
    if not mots: return "Madame, Monsieur"
    h, f = mots[0] in ("m", "mr", "monsieur"), mots[0] in ("mme", "mlle", "madame", "mademoiselle")
    if (h or f) and any(m in ("mme", "madame", "monsieur", "mr") for m in mots[1:]): return "Madame, Monsieur"   # « M. et Mme »
    if not (h or f):
        if "et" in mots: return "Madame, Monsieur"
        # prenom compose : « Marie-Pierre », « Jean Marie » -> le premier decide
        m0 = re.match(r"([a-z]+)-[a-z]+", _sans_accents(nom).strip())
        if m0: mots = [m0.group(1)]
        h, f = any(m in _H for m in mots), any(m in _F for m in mots)
    return "Madame, Monsieur" if h == f else "Monsieur" if h else "Madame"

def langue(commentaire, tel=""):
    """« es » si Ivo l'a note dans le commentaire (espagnol, español, Espagne, ESP) ou numero espagnol (+34), sinon « fr » (Ivo, 25/12/2026)."""
    if re.search(r"espagn|espan|spanish|\besp\b", _sans_accents(commentaire)): return "es"
    return "es" if str(tel or "").startswith("+34") else "fr"

def _texte_es(ch, code, wifi, source, portail):
    rdc = ch in ("101", "102", "103", "104", "105", "106")
    if portail != code:
        codes = f"Código del portal{'' if rdc else ' y de la puerta de arriba de la escalera'}: {portail}V\nCódigo de su habitación: {code}V\n"
    else:
        codes = f"Su código: {code}V\nAbre el portal{' y' if rdc else ', la puerta de arriba de la escalera y'} su habitación.\n"
    no = "por favor, no tome la rampa que está frente al portal (lleva al restaurante) ni suba la escalera"
    if ch in ("101", "102"):
        lieu = "en la planta baja"
        acces = "Después del portal, vaya hasta el pie de la escalera y gire a la derecha. Por favor, no suba la escalera: su habitación está allí."
    elif ch in ("105", "106"):
        lieu = "en la planta baja (acceso adaptado)"
        acces = f"Después del portal, {no}. Vaya hasta la entrada de la recepción y continúe: justo después de la recepción, tome la rampa adaptada, su habitación está allí."
    elif ch in ("103", "104"):
        lieu = "en la planta baja"
        acces = (f"Después del portal, {no}. Vaya hasta la entrada de la recepción y continúe. Justo después de la recepción, al principio de la rampa adaptada, no la suba: "
                 "gire a la derecha y siga la acera pequeña de cemento unos 5 metros. Su habitación está allí.")
    else:
        lieu = "en el primer piso"
        acces = (f"Después del portal, en el patio, suba la escalera con el cartel « Chambres – Entrée de nuit » hasta el primer piso. Arriba, marque {portail}V para abrir la puerta: "
                 "su habitación está en esa planta.")
    w = f"\nWifi: {wifi.strip()}" if (wifi or "").strip() else ""
    taxe = "\nTasa turística: 0,78 € por adulto y noche, gratis para los niños. Se paga a la salida (efectivo o tarjeta)." if plateforme(source) else ""
    return (f"Hotel La Rocade – Pamiers\nHola, bienvenido/a.\nSu habitación: {ch}, {lieu}.\n{codes}{acces}{w}\n"
            f"Salida antes de las 12:00. Hotel para no fumadores.{taxe}\n¡Feliz estancia! Ayuda: +33 6 60 89 84 17")

def texte_sms(nom, chambre, code, wifi="", source="", portail="", lang="fr"):
    """nom : nom complet de la reservation (sert seulement a dire Monsieur ou Madame). portail : seulement si son code est different."""
    ch = str(chambre).strip(); portail = portail or code
    if lang == "es": return _texte_es(ch, code, wifi, source, portail)
    bonjour = f"Bonjour {civilite(nom)},\n"
    tete = "Hôtel La Rocade – Pamiers\n"
    rdc = ch in ("101", "102", "103", "104", "105", "106")
    if portail != code:
        codes = f"Code du portail{'' if rdc else ' et de la porte en haut de l\'escalier'} : {portail}V\nCode de votre chambre : {code}V\n"
    else:
        codes = f"Votre code : {code}V\nIl ouvre le portail{' et' if rdc else ', la porte en haut de l\'escalier et'} votre chambre.\n"
    if ch in ("101", "102"):
        lieu = "au rez-de-chaussée"
        acces = "Après le portail, veuillez aller au pied de l'escalier, puis tourner à droite. Merci de ne pas monter l'escalier : votre chambre est là."
    elif ch in ("105", "106"):
        lieu = "au rez-de-chaussée (accès PMR)"
        acces = f"Après le portail, {EVITER}. Veuillez aller jusqu'à l'entrée de la réception et continuer : juste après la réception, veuillez prendre la rampe PMR, votre chambre est là."
    elif ch in ("103", "104"):
        lieu = "au rez-de-chaussée"
        acces = (f"Après le portail, {EVITER}. Veuillez aller jusqu'à l'entrée de la réception et continuer. Juste après la réception, au début de la rampe PMR, merci de ne pas la monter : "
                 "veuillez tourner à droite et suivre le petit trottoir en béton sur environ 5 mètres. Votre chambre est là.")
    else:
        lieu = "au 1er étage"
        acces = (f"Après le portail, dans la cour, veuillez monter l'escalier marqué « Chambres – Entrée de nuit » jusqu'au 1er étage. En haut, veuillez taper {portail}V pour ouvrir la porte : "
                 "votre chambre est à cet étage.")
    corps = f"{bonjour}Votre chambre : {ch}, {lieu}.\n{codes}{acces}"
    w = f"\nCode Wi-Fi : {wifi.strip()}" if (wifi or "").strip() else ""
    taxe = "\nTaxe de séjour : 0,78 € par adulte et par nuit, gratuit pour les enfants. À régler au départ (espèces ou carte)." if plateforme(source) else ""
    return tete + corps + w + "\n" + FIN.replace("\nBon séjour", taxe + "\nBon séjour")

def texte_infos(source="", nom="", lang="fr"):
    """2e SMS : petit-dejeuner, restaurant, et (plateformes seulement) demande de commentaire."""
    if lang == "es":
        p = plateforme(source)
        return ("Hotel La Rocade – Información útil\n"
                "Desayuno bufé todos los días de 6:30 a 9:30: 10,90 €.\n"
                "Restaurante por la noche desde las 19:00, con reserva (pedidos hasta las 21:00). Cerrado los domingos.\n"
                "Fidelidad: ¡cada 11.ª noche en nuestro hotel dentro del mismo año es gratis!"
                + (f"\n¿Le ha gustado su estancia? Un breve comentario en {p} nos ayudaría mucho. ¡Gracias!" if p else ""))
    t = (f"Bonjour {civilite(nom)},\n"
         "Hôtel La Rocade – À savoir\n"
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
