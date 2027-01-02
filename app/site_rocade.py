# Projet 2027 - nouveau site internet de l'Hotel La Rocade (25/12/2026, demande d'Ivo). Adresse d'essai : rocade.200-234-73-222.sslip.io
# Tant que ESSAI = True : bandeau jaune et moteurs de recherche ecartes, pour ne pas gener le site actuel (hotelrocade.com).
# Reserver ouvre le moteur actuel (Amenitiz) aux bonnes dates : prix et disponibilites reels, aucun risque de double reservation.
# Photos : ce sont celles de l'hotel ; le Coeur les recopie une fois dans /data/site/photos (jamais dans ce depot) et les repare seul.
import html, json, os, re, threading, time, urllib.parse, urllib.request
import carte_site, vente, vente_directe
ESSAI = True
ICI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
PHOTOS = "/data/site/photos"
RESERVER = "https://www.hotelrocade.com/{l}/booking/room"
ADRESSE = "https://rocade.200-234-73-222.sslip.io"   # adresse publique du site (liens pour Google et apercus) : a changer avec ESSAI, le jour du vrai lancement
TEL, TEL_LIEN = "06 60 89 84 17", "+33660898417"
CARTE = "https://www.google.com/maps/dir/?api=1&destination=H%C3%B4tel+La+Rocade+18+Impasse+Lavoisier+09100+Pamiers"
ETAT = {"photos": 0, "manque": [], "controle": None}

T = {
"fr": dict(titre="Hôtel La Rocade à Pamiers : chambres, restaurant et piscine", desc="Hôtel 2 étoiles avec restaurant et piscine extérieure à Pamiers, en Ariège. Chambres rénovées et climatisées, arrivée possible la nuit. Réservez en direct.",
 nav=["Chambres", "Restaurant", "Soirée étape", "Venir"], h1="Votre hôtel à Pamiers, au pied des Pyrénées", intro="Chambres rénovées et climatisées, restaurant le soir, piscine extérieure. Vous arrivez tard ? Un code ouvre le portail et votre chambre.",
 du="Arrivée", au="Départ", pers="Adultes", voir="Voir les chambres libres", appel="Ou appelez-nous au", reserver="Réserver", appeler="Appeler",
 av=[("Apéritif offert", "pour toute réservation en direct"), ("La 11e nuit offerte", "après 10 nuits payées dans l'année"), ("Wi-Fi gratuit", "dans toutes les chambres"), ("Arrivée de nuit", "grâce à votre code d'accès")],
 hch="Une chambre pour chaque voyage", pch="Prix de ce soir, par nuit et par chambre. Le prix exact de vos dates s'affiche à la réservation.", des="Ce soir : {} €", plein="Complet ce soir",
 ch=[("Chambre Supérieure", "chambre-sup", 84, "2 personnes, 21 m². Lit de 180 × 200, bureau, télévision, douche à l'italienne."), ("Chambre Premium", "chambre-premium", 94, "2 personnes, 24 m². Notre chambre la plus soignée, avec lit de 180 × 200 et bureau."), ("Chambre Triple", "chambre-triple", 94, "3 personnes, 24 m². Un lit double et un lit simple."), ("Chambre Familiale", "chambre-familiale", 104, "4 personnes, 29 m². Un lit double et deux lits simples, ou deux lits doubles.")],
 plus="Pour 5 personnes : chambre familiale de 60 m², dès 114 €. Chambre Supérieure PMR au rez-de-chaussée, 2 personnes, dès 94 €.",
 hr="Dînez sur place, sans reprendre la voiture", pr="Pizzas, pâtes, salades et plats du jour, servis en salle ou sur la terrasse couverte.",
 dl=[("Le soir", "à partir de 19 h, sur réservation. Commandes jusqu'à 21 h"), ("Fermé", "le dimanche"), ("Petit-déjeuner", "buffet tous les jours de 6 h 30 à 9 h 30, 10,90 €")], tab="Réserver une table",
 he="Soirée étape pour les professionnels", pe="Dîner, nuit et petit-déjeuner compris. Tarifs à partir du 1er janvier 2027.", un="1 personne", deux="2 personnes, lits séparés", dem="Appeler pour réserver",
 hv="Facile à trouver à Pamiers", dv=[("Adresse", "18 impasse Lavoisier, 09100 Pamiers"), ("Téléphone", TEL), ("Animaux", "acceptés, 10 € par animal et par jour"), ("Taxe de séjour", "0,78 € par adulte et par nuit")], iti="Ouvrir l'itinéraire",
 alt=["Façade de l'hôtel La Rocade avec son enseigne", "Terrasse couverte devant le restaurant"], essai="Site d'essai : rien n'est vraiment réservé ici. Pour réserver : 06 60 89 84 17.", ml="Mentions légales"),
"es": dict(titre="Hotel La Rocade en Pamiers: habitaciones, restaurante y piscina", desc="Hotel de 2 estrellas con restaurante y piscina exterior en Pamiers, Ariège. Habitaciones renovadas con aire acondicionado y llegada nocturna. Reserve directamente.",
 nav=["Habitaciones", "Restaurante", "Media pensión", "Llegar"], h1="Su hotel en Pamiers, al pie de los Pirineos", intro="Habitaciones renovadas con aire acondicionado, restaurante por la noche y piscina exterior. ¿Llega tarde? Un código abre el portal y su habitación.",
 du="Llegada", au="Salida", pers="Adultos", voir="Ver habitaciones libres", appel="O llámenos al", reserver="Reservar", appeler="Llamar",
 av=[("Aperitivo de regalo", "en cada reserva directa"), ("La 11.ª noche gratis", "tras 10 noches pagadas en el año"), ("Wifi gratis", "en todas las habitaciones"), ("Llegada nocturna", "con su código de acceso")],
 hch="Una habitación para cada viaje", pch="Precios de esta noche, por habitación. El precio exacto de sus fechas aparece al reservar.", des="Esta noche: {} €", plein="Completo esta noche",
 ch=[("Habitación Superior", "chambre-sup", 84, "2 personas, 21 m². Cama de 180 × 200, escritorio, televisión y ducha a ras de suelo."), ("Habitación Premium", "chambre-premium", 94, "2 personas, 24 m². Nuestra habitación más cuidada, con cama de 180 × 200 y escritorio."), ("Habitación Triple", "chambre-triple", 94, "3 personas, 24 m². Una cama doble y una individual."), ("Habitación Familiar", "chambre-familiale", 104, "4 personas, 29 m². Una cama doble y dos individuales, o dos dobles.")],
 plus="Para 5 personas: habitación familiar de 60 m², desde 114 €. Habitación Superior adaptada en la planta baja, 2 personas, desde 94 €.",
 hr="Cene aquí, sin volver a coger el coche", pr="Pizzas, pasta, ensaladas y platos del día, en la sala o en la terraza cubierta.",
 dl=[("Por la noche", "desde las 19:00, con reserva. Pedidos hasta las 21:00"), ("Cerrado", "los domingos"), ("Desayuno", "bufé todos los días de 6:30 a 9:30, 10,90 €")], tab="Reservar mesa",
 he="Media pensión para profesionales", pe="Cena, noche y desayuno incluidos. Tarifas desde el 1 de enero de 2027.", un="1 persona", deux="2 personas, camas separadas", dem="Llamar para reservar",
 hv="Fácil de encontrar", dv=[("Dirección", "18 impasse Lavoisier, 09100 Pamiers, Francia"), ("Teléfono", "+33 6 60 89 84 17"), ("Mascotas", "admitidas, 10 € por animal y día"), ("Tasa turística", "0,78 € por adulto y noche")], iti="Abrir la ruta",
 alt=["Fachada del hotel La Rocade con su letrero", "Terraza cubierta delante del restaurante"], essai="Sitio de prueba: aquí no se reserva nada de verdad. Para reservar: +33 6 60 89 84 17.", ml="Aviso legal"),
"en": dict(titre="Hôtel La Rocade in Pamiers: rooms, restaurant and pool", desc="Two-star hotel with restaurant and outdoor pool in Pamiers, Ariège. Renovated, air-conditioned rooms and late arrival by code. Book direct.",
 nav=["Rooms", "Restaurant", "Half board", "Getting here"], h1="Your hotel in Pamiers, at the foot of the Pyrenees", intro="Renovated, air-conditioned rooms, an evening restaurant and an outdoor pool. Arriving late? One code opens the gate and your room.",
 du="Arrival", au="Departure", pers="Adults", voir="See available rooms", appel="Or call us on", reserver="Book", appeler="Call",
 av=[("Free aperitif", "with every direct booking"), ("11th night free", "after 10 paid nights in a year"), ("Free Wi-Fi", "in every room"), ("Night arrival", "with your access code")],
 hch="A room for every trip", pch="Tonight's prices, per room. The exact price for your dates shows when you book.", des="Tonight: €{}", plein="Full tonight",
 ch=[("Superior Room", "chambre-sup", 84, "2 guests, 21 m². 180 × 200 bed, desk, TV and walk-in shower."), ("Premium Room", "chambre-premium", 94, "2 guests, 24 m². Our best-finished room, with a 180 × 200 bed and desk."), ("Triple Room", "chambre-triple", 94, "3 guests, 24 m². One double and one single bed."), ("Family Room", "chambre-familiale", 104, "4 guests, 29 m². One double and two singles, or two doubles.")],
 plus="For 5 guests: 60 m² family room, from €114. Accessible Superior Room on the ground floor, 2 guests, from €94.",
 hr="Dine here and leave the car parked", pr="Pizzas, pasta, salads and daily specials, served indoors or on the covered terrace.",
 dl=[("Evenings", "from 7 pm, booking required. Last orders 9 pm"), ("Closed", "on Sundays"), ("Breakfast", "buffet every day, 6.30 to 9.30 am, €10.90")], tab="Book a table",
 he="Half board for business travellers", pe="Dinner, night and breakfast included. Rates from 1 January 2027.", un="1 guest", deux="2 guests, separate beds", dem="Call to book",
 hv="Easy to find", dv=[("Address", "18 impasse Lavoisier, 09100 Pamiers, France"), ("Phone", "+33 6 60 89 84 17"), ("Pets", "welcome, €10 per animal per day"), ("Tourist tax", "€0.78 per adult per night")], iti="Get directions",
 alt=["Front of Hôtel La Rocade with its sign", "Covered terrace in front of the restaurant"], essai="Trial site: nothing is really booked here. To book: +33 6 60 89 84 17.", ml="Legal notice"),
}

PLUS = {
 'fr': {'h1': 'Dormez au pied des Pyrénées', 'intro': "Hôtel, restaurant et piscine à Pamiers, en Ariège. Réservez ici : l'apéritif est offert.", 'heure': 'À quelle heure arrivez-vous ?', 'vite': ['Ce soir', 'Demain', 'Ce week-end'], 'nous': 'Nous sommes', 'cinq': "Vous êtes 5 ? Demandez la chambre familiale de 60 m², dès 114 €. Le prix exact s'affiche à la réservation.", 'msg': [(6.5, 'Même en pleine nuit, votre code ouvre le portail et votre chambre.'), (9.5, "Le buffet du petit-déjeuner est servi jusqu'à 9 h 30."), (14, "La terrasse et le jardin sont juste devant l'hôtel."), (19, 'Votre chambre climatisée vous attend.'), (21, 'Le restaurant sert le dîner sur réservation, sauf le dimanche.'), (25, 'Encore sur la route ? Votre code ouvre le portail et votre chambre.')], 'choisir': 'Réserver cette chambre', 'hj': 'Une nuit ici, heure par heure', 'et': [('14:00', '14 h', 'Posez vos valises', 'Chambre rénovée et climatisée, bureau, télévision et Wi-Fi gratuit.', 'chambre-sup', 0), ('19:00', '19 h', 'Dînez sans reprendre la voiture', "Pizzas, pâtes, salades et plats du jour, en salle ou sur la terrasse couverte. Sur réservation, commandes jusqu'à 21 h, fermé le dimanche.", None, 1), ('23:00', '23 h', 'Arrivez tard, sans appeler', "Un seul code ouvre le portail, l'entrée de nuit et votre chambre.", None, 0), ('06:30', '6 h 30', 'Prenez des forces', "Petit-déjeuner buffet tous les jours jusqu'à 9 h 30, 10,90 €.", None, 0)], 'fin': 'À ce soir ?', 'navs': 'Votre soirée'},
 'es': {'h1': 'Duerma al pie de los Pirineos', 'intro': 'Hotel, restaurante y piscina en Pamiers, Ariège. Reserve aquí: el aperitivo es un regalo.', 'heure': '¿A qué hora llega?', 'vite': ['Esta noche', 'Mañana', 'Este finde'], 'nous': 'Somos', 'cinq': '¿Son 5? Pida la habitación familiar de 60 m², desde 114 €. El precio exacto aparece al reservar.', 'msg': [(6.5, 'Incluso de madrugada, su código abre el portal y su habitación.'), (9.5, 'El bufé del desayuno se sirve hasta las 9:30.'), (14, 'La terraza y el jardín están justo delante del hotel.'), (19, 'Su habitación con aire acondicionado le espera, con wifi incluido.'), (21, 'El restaurante sirve la cena con reserva, excepto los domingos.'), (25, '¿Aún en la carretera? Su código abre el portal y su habitación.')], 'choisir': 'Reservar esta habitación', 'hj': 'Una noche aquí, hora a hora', 'et': [('14:00', '14 h', 'Deje las maletas', 'Habitación renovada con aire acondicionado, escritorio, televisión y wifi gratis.', 'chambre-sup', 0), ('19:00', '19 h', 'Cene sin volver a coger el coche', 'Pizzas, pasta, ensaladas y platos del día, en la sala o en la terraza cubierta. Con reserva, pedidos hasta las 21:00, cerrado los domingos.', None, 1), ('23:00', '23 h', 'Llegue tarde, sin llamar', 'Un solo código abre el portal, la entrada nocturna y su habitación.', None, 0), ('06:30', '6:30 h', 'Coja fuerzas', 'Desayuno bufé todos los días hasta las 9:30, 10,90 €.', None, 0)], 'fin': '¿Nos vemos esta noche?', 'navs': 'Su noche'},
 'en': {'h1': 'Sleep at the foot of the Pyrenees', 'intro': 'Hotel, restaurant and pool in Pamiers, Ariège. Book here and your aperitif is on us.', 'heure': 'What time will you arrive?', 'vite': ['Tonight', 'Tomorrow', 'This weekend'], 'nous': 'Guests', 'cinq': 'Five of you? Ask for the 60 m² family room, from €114. The exact price shows when you book.', 'msg': [(6.5, 'Even in the middle of the night, your code opens the gate and your room.'), (9.5, 'The breakfast buffet is served until 9.30 am.'), (14, 'The terrace and garden are right outside the hotel.'), (19, 'Your air-conditioned room is waiting, Wi-Fi included.'), (21, 'The restaurant serves dinner by reservation, except on Sundays.'), (25, 'Still on the road? Your code opens the gate and your room.')], 'choisir': 'Book this room', 'hj': 'One night here, hour by hour', 'et': [('14:00', '2 pm', 'Drop your bags', 'Renovated, air-conditioned room with desk, TV and free Wi-Fi.', 'chambre-sup', 0), ('19:00', '7 pm', 'Have dinner without the car', 'Pizzas, pasta, salads and daily specials, indoors or on the covered terrace. Booking required, last orders 9 pm, closed on Sundays.', None, 1), ('23:00', '11 pm', 'Arrive late, no need to call', 'One code opens the gate, the night entrance and your room.', None, 0), ('06:30', '6.30 am', 'Fuel up', 'Buffet breakfast every day until 9.30 am, €10.90.', None, 0)], 'fin': 'See you tonight?', 'navs': 'Your evening'},
}
# 28/12/2026 (Ivo) : entre minuit et 7 h, le client choisit SA nuit : tout de suite (jusqu'a midi le jour meme) ou le soir qui vient (14 h -> midi).
# Amenitiz refuse la nuit deja commencee (« pas de disponibilite ») : « tout de suite » se fait donc par telephone tant que notre paiement n'existe pas.
# {h} heure, {a} aujourd'hui, {b} demain (jours de la semaine, ecrits par site.js)
NUIT_T = {
 "fr": dict(q="Il est {h}. Quand voulez-vous dormir ?", oui="Tout de suite", oui2="Chambre maintenant, jusqu'à {a} midi", soir="Ce soir", soir2="De {a} 14 h à {b} midi", autre="Choisir d'autres dates",
            tel="Chambre tout de suite, jusqu'à {a} midi. Pour cette nuit, la réservation se fait par téléphone.", retour="Changer"),
 "es": dict(q="Son las {h}. ¿Cuándo quiere dormir?", oui="Ahora mismo", oui2="Habitación ahora, hasta el {a} a las 12:00", soir="Esta noche", soir2="Del {a} a las 14:00 al {b} a las 12:00", autre="Elegir otras fechas",
            tel="Habitación ahora mismo, hasta el {a} a las 12:00. Para esta noche, la reserva se hace por teléfono.", retour="Cambiar"),
 "en": dict(q="It is {h}. When do you want to sleep?", oui="Right now", oui2="Room now, until {a} noon", soir="This evening", soir2="From {a} 2 pm to {b} noon", autre="Choose other dates",
            tel="A room right now, until {a} noon. For the current night, please book by phone.", retour="Change")}
# 29/12/2026 (Ivo) : promotions a duree limitee, reglees dans /gerer. {p} prix, {a} ancien prix, {r} temps restant, {x} {y} heures, {d} dernier jour
OFFRE_T = {
 "fr": dict(prix="{p} € au lieu de {a} € ce soir", reste="Encore {r} pour réserver", tous="Tous les jours de {x} à {y}, jusqu'au {d}", h="h", min="min", s="s", j="j", essai="Exemple, pas encore réservable"),
 "es": dict(prix="{p} € en lugar de {a} € esta noche", reste="Quedan {r} para reservar", tous="Todos los días de {x} a {y}, hasta el {d}", h="h", min="min", s="s", j="d", essai="Ejemplo, todavía no reservable"),
 "en": dict(prix="€{p} instead of €{a} tonight", reste="{r} left to book", tous="Every day from {x} to {y}, until {d}", h="h", min="min", s="s", j="d", essai="Example, not bookable yet")}
for _l, _v in PLUS.items(): T[_l].update(_v)

def e(x): return html.escape(str(x), quote=True)

def img(nom, alt, vite=False, tailles="100vw"):
    return (f'<img src="/photos/{nom}.jpg" srcset="/photos/{nom}-p.jpg 800w, /photos/{nom}.jpg 1600w" sizes="{tailles}" alt="{e(alt)}" ' + ('fetchpriority="high"' if vite else 'loading="lazy"') + ">")

VERSION = "20270102e"  # a changer avec site.css / site.js : le navigateur des clients prend alors tout de suite la nouveaute
def tete(l, t, titre=None):
    noindex = '<meta name="robots" content="noindex,nofollow">' if ESSAI else ""
    return (f'<!DOCTYPE html><html lang="{l}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            f'<title>{e(titre or t["titre"])}</title><meta name="description" content="{e(t["desc"])}">{noindex}{apercu(l, t, titre)}<meta name="theme-color" content="#1463c8"><link rel="icon" href="/site/icone.svg"><link rel="preload" href="/site/bricolage.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/site/site.css?v={VERSION}"></head><body>'
            + (f'<div class="essai">{e(t["essai"])}</div>' if ESSAI and t["essai"] and not (t is T[l] and vente_directe.ouvert()) else ""))

# Fenetres et enseigne allumees la nuit : dessin pose exactement sur la photo « ciel » (reperes 1280 x 644)
FENETRES = [(98, 309, 38, 62), (187, 303, 20, 70), (259, 294, 49, 73), (458, 276, 64, 83), (579, 272, 65, 83), (827, 275, 61, 81), (1053, 290, 51, 73), (248, 418, 76, 28), (403, 392, 144, 46)]
def _lampe(x, y, w, h, o):  # une fenetre eclairee : lumiere plus forte en haut, montants sombres
    n = max(1, round(w / 34)); g = "".join(f'<path d="M{x + w * k / n:.0f} {y}v{h}" stroke="#000" stroke-width="2.5"/>' for k in range(1, n))
    return f'<g opacity="{o}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="url(#w)"/>{g}</g>'
PORTES = [(682, 404, 110, 90, .95), (816, 388, 92, 54, .9), (922, 398, 62, 54, .8), (998, 398, 80, 54, .8)]
FEUX = ('<svg class="feux" viewBox="0 0 1280 644" aria-hidden="true"><defs><linearGradient id="w" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#f5d9a8"/><stop offset="1" stop-color="#dca765"/></linearGradient></defs>'
        + "".join(_lampe(*f, o) for f, o in zip(FENETRES, (.8, .3, .85, .75, 0, .9, .55, .5, .7))) + "".join(_lampe(*p) for p in PORTES) + "</svg>")
_ETOILE = "l4 8 9 1-7 6 2 9-8-5-8 5 2-9-7-6 9-1z"
NUIT = FEUX + ('<svg class="lueur" viewBox="0 0 1280 644" aria-hidden="true"><defs><radialGradient id="k"><stop offset="0" stop-color="#ff9d35" stop-opacity=".5"/><stop offset="1" stop-color="#ff9d35" stop-opacity="0"/></radialGradient>'
        '<radialGradient id="g"><stop offset="0" stop-color="#1c8dff" stop-opacity=".5"/><stop offset="1" stop-color="#1c8dff" stop-opacity="0"/></radialGradient></defs>'
        '<ellipse fill="url(#g)" cx="738" cy="225" rx="250" ry="170"/><ellipse fill="url(#k)" cx="870" cy="480" rx="400" ry="110"/></svg>'
        '<svg viewBox="0 0 1280 644" aria-hidden="true"><defs><clipPath id="a"><circle cx="737" cy="273" r="102"/></clipPath></defs><path class="arc fin" clip-path="url(#a)" d="M656 208L700 164M674 208L728 153M700 208L765 156M728 206L690 164M770 206L716 154M796 206L752 153M818 208L780 165M650 207H828"/>'
        '<g class="eclat"><path class="arc" d="M636 250A103 103 0 0 1 838 250"/><path class="etoile" d="M710 165' + _ETOILE + 'M762 168' + _ETOILE + '"/><text class="signe" x="648" y="250" textLength="178" lengthAdjust="spacingAndGlyphs">HOTEL</text></g></svg>')

FAQ = {
"fr": ("Vos questions", [("À quelle heure puis-je arriver ?", "À partir de 14 h, et toute la nuit si vous voulez. Votre code d'entrée arrive par SMS le jour de l'arrivée, à partir de 14 h : il ouvre le portail et votre chambre."), ("À quelle heure faut-il partir ?", "Avant 12 h."),
  ("Puis-je venir avec mon animal ?", "Oui, dans la chambre : 10 € par animal et par nuit. Les animaux ne sont pas acceptés au restaurant ni au petit-déjeuner. Les chiens guides et d'assistance sont acceptés partout, gratuitement."), ("Le petit-déjeuner est-il compris ?", "Il est compris dans la soirée étape. Avec une chambre seule, il coûte 10,90 € par personne : buffet de 6 h 30 à 9 h 30, à ajouter en réservant."),
  ("Comment dîner au restaurant ?", "Du lundi au samedi, à partir de 19 h, dernière commande à 21 h. Réservez votre table par téléphone."), ("Ma société peut-elle avoir une facture ?", "Oui. Écrivez son nom, son adresse et son SIRET en réservant : la facture arrive par e-mail."), ("Puis-je annuler ?", "Une réservation payée sur ce site n'est ni remboursable ni modifiable. C'est rappelé avant le paiement.")]),
"es": ("Sus preguntas", [("¿A qué hora puedo llegar?", "A partir de las 14:00, y durante toda la noche si lo desea. Su código de entrada llega por SMS el día de llegada, a partir de las 14:00: abre el portal y su habitación."), ("¿A qué hora hay que salir?", "Antes de las 12:00."),
  ("¿Puedo llevar a mi mascota?", "Sí, en la habitación: 10 € por animal y noche. Las mascotas no se admiten en el restaurante ni en el desayuno. Los perros guía y de asistencia se admiten gratis en todas partes."), ("¿El desayuno está incluido?", "Está incluido en la media pensión. Con solo habitación cuesta 10,90 € por persona: bufé de 6:30 a 9:30, se añade al reservar."),
  ("¿Cómo cenar en el restaurante?", "De lunes a sábado, desde las 19:00, último pedido a las 21:00. Reserve su mesa por teléfono."), ("¿Mi empresa puede tener una factura?", "Sí. Escriba su nombre, dirección y NIF al reservar: la factura llega por correo."), ("¿Puedo cancelar?", "Una reserva pagada en este sitio no se puede reembolsar ni modificar. Se lo recordamos antes de pagar.")]),
"en": ("Your questions", [("What time can I arrive?", "From 2 pm, and all night if you like. Your entry code is texted to you on your arrival day, from 2 pm: it opens the gate and your room."), ("What time is check-out?", "Before 12 noon."),
  ("Can I bring my pet?", "Yes, in the room: €10 per animal per night. Pets are not allowed in the restaurant or at breakfast. Guide and assistance dogs are welcome everywhere, free of charge."), ("Is breakfast included?", "It is included in half board. With room only it costs €10.90 per person: buffet from 6.30 to 9.30 am, added when you book."),
  ("How do I have dinner at the restaurant?", "Monday to Saturday, from 7 pm, last orders 9 pm. Book your table by phone."), ("Can my company get an invoice?", "Yes. Enter its name, address and company number when booking: the invoice arrives by email."), ("Can I cancel?", "A booking paid on this site cannot be refunded or changed. We remind you before you pay.")]),
}
def faq(l):
    h, L = FAQ[l]
    return f'<section class="b faq" id="questions"><div class="c"><h2>{e(h)}</h2><div>' + "".join(f"<details><summary>{e(q)}</summary><p>{e(r)}</p></details>" for q, r in L) + "</div></div></section>"
def apercu(l, t, titre=None):
    """Apercu du lien (SMS, WhatsApp, Facebook) et fiche de l'hotel pour Google. Seulement des faits vrais."""
    u = ADRESSE + ("" if l == "fr" else "/" + l)
    fiche = {"@context": "https://schema.org", "@type": "Hotel", "name": "Hôtel La Rocade", "url": u or ADRESSE, "image": ADRESSE + "/photos/facade.jpg", "telephone": "+33 6 60 89 84 17", "starRating": {"@type": "Rating", "ratingValue": "2"}, "petsAllowed": True, "checkinTime": "14:00", "checkoutTime": "12:00",
             "address": {"@type": "PostalAddress", "streetAddress": "18 impasse Lavoisier", "postalCode": "09100", "addressLocality": "Pamiers", "addressCountry": "FR"}, "amenityFeature": [{"@type": "LocationFeatureSpecification", "name": x, "value": True} for x in ("Restaurant", "Piscine extérieure", "Wi-Fi gratuit", "Climatisation")]}
    return (f'<meta property="og:type" content="website"><meta property="og:site_name" content="Hôtel La Rocade"><meta property="og:title" content="{e(titre or t["titre"])}"><meta property="og:description" content="{e(t["desc"])}"><meta property="og:image" content="{ADRESSE}/photos/facade.jpg"><meta name="twitter:card" content="summary_large_image">'
            + "".join(f'<link rel="alternate" hreflang="{k}" href="{ADRESSE}{"/" if k == "fr" else "/" + k}">' for k in T if not titre) + (f'<script type="application/ld+json">{json.dumps(fiche, ensure_ascii=False).replace("<", "")}</script>' if not titre else ""))

def entete(l, resto=False):
    t = T[l]; n = t["nav"]; acc = "/" if l == "fr" else "/" + l; a = acc if resto else ""; nom = f'<a href="{acc}">Hôtel La Rocade</a>' if resto else "Hôtel La Rocade"
    langues = "".join(f'<a href="{carte_site.url(k) if resto else "/" if k == "fr" else "/" + k}" lang="{k}" hreflang="{k}"{" aria-current=page" if k == l else ""}>{k.upper()}</a>' for k in T)
    return f'''<header class="haut"><b>{nom}</b><nav><a href="{a}#etape">{e(n[2])}</a><a href="{carte_site.url(l)}"{' aria-current="page"' if resto else ""}>{e(n[1])}</a><a href="{a}#chambres">{e(n[0])}</a><a href="{a}#venir">{e(n[3])}</a></nav><span class="l">{langues}</span><a class="bt clair" href="tel:{TEL_LIEN}" aria-label="{e(t["appeler"])} {TEL}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.6 10.8a15 15 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1.02z"/></svg>{TEL}</a></header>'''

def restaurant(l="fr"):
    t = carte_site.T[l]
    return carte_site.page(l, tete(l, {**T[l], "desc": t["desc"]}, t["titre"]), entete(l, True), img("terrasse", T[l]["alt"][1], True), TEL, TEL_LIEN, VERSION)

def accueil(l="fr"):
    t = T[l]; res = ("/reserver" if l == "fr" else f"/{l}/reserver") if ESSAI or vente_directe.ouvert() else RESERVER.format(l=l); pr = vente.pour_site(l)["prix"]
    dl = lambda x: "<dl>" + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in x) + "</dl>"
    adultes = "".join(f'<option{" selected" if i == 2 else ""}>{i}</option>' for i in range(1, 6))
    vite = "".join(f'<button type="button" data-v="{k}" aria-pressed="false">{e(x)}</button>' for k, x in zip(("soir", "demain", "weekend"), t["vite"]))
    nb = "".join(f'<button type="button" data-n="{i}" aria-pressed="false">{i}</button>' for i in range(1, 6))
    pans = "".join(f'<article class="pan{" ouvert" if i == 0 else ""}" data-p="{pers}">{img(p, nom, tailles="(max-width:760px) 100vw, 60vw")}<h3><button type="button" aria-expanded="{"true" if i == 0 else "false"}">{e(nom)}</button></h3><span class="mini" data-ch="{c}" aria-hidden="true">{e(carte_site.prix(pr[c], l).replace(",00", "").replace(".00", "") if pr[c] else t["plein"])}</span>'
                   f'<div class="det"><strong>{e(nom)}</strong><span class="prix" data-ch="{c}">{e(t["des"].format(pr[c]) if pr[c] else t["plein"])}</span><p>{e(d)}</p><button class="bt clair" form="resa" name="ch" value="{c}">{e(t["choisir"])}</button></div></article>'
                   for i, ((nom, p, _, d), pers, c) in enumerate(zip(t["ch"], (2, 2, 3, 4), ("sup", "premium", "triple", "fam4"))))
    z = NUIT_T[l]
    nuit = (f'<div class="nuit" id="nuit" hidden><p class="q" data-t="{e(z["q"])}"></p><div class="deux"><button type="button" data-q="oui"><b>{e(z["oui"])}</b><span data-t="{e(z["oui2"])}"></span></button>'
            f'<button type="button" data-q="soir"><b>{e(z["soir"])}</b><span data-t="{e(z["soir2"])}"></span></button></div><button type="button" class="lien" data-q="autre">{e(z["autre"])}</button>'
            f'<div class="tel" hidden><p data-t="{e(z["tel"])}" tabindex="-1"></p><a class="bt" href="tel:{TEL_LIEN}">{e(t["appeler"])} {TEL}</a><button type="button" class="lien" data-q="retour">{e(z["retour"])}</button></div></div>')
    etapes = "".join(f'<li><time datetime="{iso}">{e(h)}</time><div><h3>{e(a)}</h3><p>{e(b)}</p>' + (f'<p class="actions"><a class="bt clair" href="{carte_site.url(l)}">{e(carte_site.T[l]["voir"])}</a><a class="bt clair" href="tel:{TEL_LIEN}">{e(t["tab"])}</a></p>' if table else "") + "</div>"
                     + (f'<div class="im">{img(p, a, tailles="(max-width:760px) 100vw, 40vw")}</div>' if p else "") + "</li>" for iso, h, a, b, p, table in t["et"])
    return tete(l, t) + f'''{entete(l)}
<main><section class="scene"><canvas id="ciel" aria-hidden="true"></canvas><div class="mots"><h1>{e(t["h1"])}</h1><p>{e(t["intro"])}</p></div>
<div class="heure"><label for="h">{e(t["heure"])}</label><output id="hs" for="h">19 h</output><input id="h" type="range" min="0" max="23.5" step="0.5" value="19" data-m="{e(json.dumps(t["msg"], ensure_ascii=False))}"><p id="hm" aria-live="polite">{e(t["msg"][4][1])}</p></div>
<div class="hotel">{img("ciel", t["alt"][0], True)}{NUIT}</div>
<form class="resa" id="resa" action="{res}" method="get"><div class="offres" id="offres" data-t="{e(json.dumps(OFFRE_T[l], ensure_ascii=False))}" hidden></div>{nuit}<div class="vite">{vite}</div><label for="du">{e(t["du"])}<input id="du" name="start_date" type="date" required></label><label for="au">{e(t["au"])}<input id="au" name="end_date" type="date" required></label>
<label for="ad">{e(t["pers"])}<select id="ad" name="adults">{adultes}</select></label><input type="hidden" name="children" value="0"><button class="bt">{e(t["voir"])}</button></form></section>
<nav class="rapide"><a href="#etape">{e(carte_site.T[l]["soc"])}</a><a href="{carte_site.url(l)}">{e(carte_site.T[l]["h1"])}</a></nav>
{carte_site.etape(l, TEL, TEL_LIEN)}
<section class="av">{"".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in t["av"])}</section>
<section class="b chambres" id="chambres"><div class="c"><div class="tete"><h2>{e(t["hch"])}</h2><div class="nb" role="group" aria-label="{e(t["nous"])}"><span>{e(t["nous"])}</span>{nb}</div></div><p class="note cinq" hidden>{e(t["cinq"])}</p><div class="pans">{pans}</div><p class="note">{e(t["pch"])} {e(t["plus"])}</p></div></section>
{carte_site.publicite(l, img("terrasse", t["alt"][1], tailles="(max-width:760px) 100vw, 55vw"))}
<section class="b jour" id="soiree"><div class="c"><h2>{e(t["hj"])}</h2><ol class="etapes">{etapes}</ol></div></section>
{faq(l)}
<section class="b venir" id="venir"><div class="c"><div><h2>{e(t["hv"])}</h2><a class="bt" href="{e(CARTE)}" rel="noopener" target="_blank">{e(t["iti"])}</a></div>{dl(t["dv"])}</div></section>
<section class="fin"><div class="im">{img("facade", t["alt"][0])}</div><div class="b"><div class="c"><h2>{e(t["fin"])}</h2><a class="bt" href="#resa">{e(t["voir"])}</a></div></div></section></main>
<footer><div class="c"><span>Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers</span><a href="tel:{TEL_LIEN}">{TEL}</a><a href="/mentions-legales">{e(t["ml"])}</a></div></footer>
<div class="bas"><a class="bt tel" href="tel:{TEL_LIEN}">{e(t["appeler"])}</a><a class="bt" href="#resa">{e(t["reserver"])}</a></div><script src="/site/site.js?v={VERSION}"></script></body></html>'''

def mentions():
    return tete("fr", T["fr"], "Mentions légales - Hôtel La Rocade") + '''<header class="haut plein"><b><a href="/">Hôtel La Rocade</a></b></header><main class="simple"><div><h1>Mentions légales</h1>
<dl><dt>Éditeur</dt><dd>SASU PIC 09, 18 impasse Lavoisier, 09100 Pamiers. SIREN 918 377 763, TVA FR09918377763</dd><dt>Téléphone</dt><dd>''' + TEL + '''</dd><dt>E-mail</dt><dd>''' + carte_site.MAIL + '''</dd><dt>Hébergeur</dt><dd>Infomaniak Network SA, rue Eugène-Marziano 25, 1227 Genève, Suisse. Téléphone : +41 22 820 35 44</dd></dl>
<h3>Vos données</h3><p>Ce site ne pose aucun cookie de suivi. Si vous réservez et payez ici, votre nom, votre téléphone et votre e-mail servent seulement à la réservation, à la facture et à l'envoi du code d'entrée. Le paiement se fait chez Qonto : l'hôtel ne voit jamais votre carte. Ces informations sont effacées du site 60 jours après votre départ. Pour les voir, les corriger ou les effacer : appelez l'hôtel.</p><p>Les réservations payées sur ce site sont vendues par la SASU MASEHO, SIRET 941 974 222 00015, TVA FR47941974222, 444 route de Laborde, 81170 Cordes-sur-Ciel.</p></div></main></body></html>'''

PROTECTIONS = (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "strict-origin-when-cross-origin"), ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
               ("Strict-Transport-Security", "max-age=31536000"), ("Content-Security-Policy", "default-src 'self'; img-src 'self' https://res.cloudinary.com; frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self' https://www.hotelrocade.com"))

def adresse_photo(nom):  # « xxx-p » = petite taille pour les telephones
    base, l = (nom[:-2], 800) if nom.endswith("-p") else (nom, 2000 if nom in ("ciel", "facade") else 1600)
    return f"https://res.cloudinary.com/amenitiz/image/upload/w_{l},c_limit,f_jpg,q_auto:good/{liste_photos()[base]}"
def noms_photos(): return [n + x for n in liste_photos() for x in ("", "-p")]

def liste_photos():
    with open(os.path.join(ICI, "photos.json")) as h: return json.load(h)

def reponse(h, m, ch):
    """Toutes les pages du site public. h = la requete (App)."""
    def env(code, corps, typ="text/html; charset=utf-8", cache="public, max-age=300", plus=()):
        b = corps.encode() if isinstance(corps, str) else corps
        h.send_response(code); h.send_header("Content-Type", typ); h.send_header("Cache-Control", cache)
        for k, v in PROTECTIONS + tuple(plus) + ((("X-Robots-Tag", "noindex, nofollow"),) if ESSAI else ()): h.send_header(k, v)
        h.send_header("Content-Length", str(len(b))); h.end_headers()
        if m != "HEAD": h.wfile.write(b)
    if ch in ("/reserver", "/es/reserver", "/en/reserver"):   # 29/12/2026 : reservation directe, essai seulement (direct.py)
        import direct
        if m == "POST":
            n = h.headers.get("Content-Length") or ""
            if not n.isdigit() or int(n) > 5000 or not (h.headers.get("Content-Type") or "").startswith("application/x-www-form-urlencoded"): return env(400, "", cache="no-store")
            brut = h.rfile.read(int(n)).decode("utf-8", "replace")
        else: brut = urllib.parse.urlparse(h.path).query[:2000]
        import app as A
        try: return env(200, direct.page(ch[1:3] if ch != "/reserver" else "fr", dict(urllib.parse.parse_qsl(brut, max_num_fields=20)), m == "POST", mode=vente_directe.mode(h.headers.get("Cookie")), r=A.reglages()), cache="no-store")
        except direct.Aller as x: return env(303, "", cache="no-store", plus=(("Location", str(x)),))
    if m not in ("GET", "HEAD"): return env(405, "")
    if ch.startswith("/essai-prive/"):   # lien secret de /gerer : ce navigateur voit la vraie vente, a 1 euro
        import secrets
        if secrets.compare_digest(ch[13:].encode(), vente_directe.reglage()["cle"].encode()):
            return env(303, "", cache="no-store", plus=(("Set-Cookie", f"essai_prive={ch[13:]}; Path=/; Max-Age=604800; Secure; HttpOnly; SameSite=Lax"), ("Location", "/reserver")))
    if ch.startswith("/commande/") and re.fullmatch(r"[\w-]{20,60}", ch[10:]):
        import app as A
        b = vente_directe.page(ch[10:], A.reglages())
        if b: return env(200, b, cache="no-store")
    if ch in ("/", "/fr"): return env(200, accueil(), cache="no-cache")
    if ch in ("/es", "/en"): return env(200, accueil(ch[1:]), cache="no-cache")
    if ch in ("/restaurant", "/fr/restaurant", "/carte", "/menu"): return env(200, restaurant(), cache="no-cache")
    if ch in ("/es/restaurant", "/en/restaurant"): return env(200, restaurant(ch[1:3]), cache="no-cache")
    if ch in ("/offres/fr", "/offres/es", "/offres/en"): return env(200, json.dumps(vente.pour_site(ch[-2:]), ensure_ascii=False), "application/json; charset=utf-8", "no-store")
    if ch == "/mentions-legales": return env(200, mentions())
    if ch == "/robots.txt": return env(200, "User-agent: *\n" + ("Disallow: /\n" if ESSAI else f"Allow: /\nSitemap: {ADRESSE}/sitemap.xml\n"), "text/plain; charset=utf-8")
    if ch == "/sitemap.xml": return env(200, '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{ADRESSE}{x}</loc></url>" for x in ("/", "/es", "/en", "/restaurant", "/es/restaurant", "/en/restaurant", "/mentions-legales")) + "</urlset>", "application/xml; charset=utf-8")
    if ch == "/sante": return env(200, json.dumps(ETAT), "application/json", "no-store")
    fichiers = {"/site/site.css": "text/css; charset=utf-8", "/site/site.js": "text/javascript; charset=utf-8", "/site/reserver.js": "text/javascript; charset=utf-8", "/site/bricolage.woff2": "font/woff2", "/site/icone.svg": "image/svg+xml", "/site/toit.webp": "image/webp"}
    if ch in fichiers:
        with open(os.path.join(ICI, ch[6:]), "rb") as f: return env(200, f.read(), fichiers[ch], "public, max-age=86400" if ch.endswith("woff2") else "public, max-age=300")
    if ch.startswith("/photos/") and ch.endswith(".jpg") and ch[8:-4] in noms_photos():
        nom = ch[8:-4]
        try:
            with open(os.path.join(PHOTOS, nom + ".jpg"), "rb") as f: return env(200, f.read(), "image/jpeg", "public, max-age=604800")
        except OSError: return env(302, "", cache="no-store", plus=(("Location", adresse_photo(nom)),))
    env(404, tete("fr", T["fr"], "Page introuvable") + '<main class="simple"><h2>Cette page n\'existe pas</h2><p><a href="/">Retour à l\'accueil</a></p></main></body></html>')

def controler():
    """Recopie les photos qui manquent et verifie que les 3 langues s'affichent. Ne plante jamais."""
    os.makedirs(PHOTOS, exist_ok=True); manque = []
    for nom in noms_photos():
        f = os.path.join(PHOTOS, nom + ".jpg")
        if os.path.exists(f) and os.path.getsize(f) > 5000: continue
        try:
            with urllib.request.urlopen(urllib.request.Request(adresse_photo(nom), headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r: b = r.read(8_000_000)
            if b[:2] != b"\xff\xd8" or len(b) < 5000: raise ValueError("pas une photo")
            with open(f + ".tmp", "wb") as h: h.write(b)
            os.replace(f + ".tmp", f)
        except Exception as x: manque.append(f"{nom}: {type(x).__name__}")
    vente.controler()
    try: ETAT["direct"] = {**__import__("direct").controler(), "controle": time.strftime("%d/%m %H:%M")}
    except Exception as x: ETAT["direct"] = {"ok": False, "erreur": f"{type(x).__name__}: {x}"[:100]}
    pages = {}
    for l in T:
        try: pages[l] = "</html>" in accueil(l) and "</html>" in restaurant(l)
        except Exception as x: pages[l] = f"{type(x).__name__}: {x}"[:80]
    try: ETAT["carte"] = carte_site.controler()
    except Exception as x: ETAT["carte"] = f"{type(x).__name__}: {x}"[:80]
    ETAT.update(photos=len(noms_photos()) - len(manque), manque=manque, pages=pages, controle=time.strftime("%d/%m %H:%M"))

def boucle():
    while True:
        try: controler()
        except Exception as x: ETAT["erreur"] = f"{type(x).__name__}: {x}"[:120]
        time.sleep(300 if ETAT.get("manque") else 3600)
