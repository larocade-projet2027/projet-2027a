# Projet 2027 - nouveau site internet de l'Hotel La Rocade (25/12/2026, demande d'Ivo). Adresse d'essai : rocade.200-234-73-222.sslip.io
# Tant que ESSAI = True : bandeau jaune et moteurs de recherche ecartes, pour ne pas gener le site actuel (hotelrocade.com).
# Reserver ouvre le moteur actuel (Amenitiz) aux bonnes dates : prix et disponibilites reels, aucun risque de double reservation.
# Photos : ce sont celles de l'hotel ; le Coeur les recopie une fois dans /data/site/photos (jamais dans ce depot) et les repare seul.
import html, json, os, threading, time, urllib.request
ESSAI = True
ICI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
PHOTOS = "/data/site/photos"
RESERVER = "https://www.hotelrocade.com/{l}/booking/room"
TEL, TEL_LIEN = "06 60 89 84 17", "+33660898417"
CARTE = "https://www.google.com/maps/dir/?api=1&destination=H%C3%B4tel+La+Rocade+18+Impasse+Lavoisier+09100+Pamiers"
ETAT = {"photos": 0, "manque": [], "controle": None}

T = {
"fr": dict(titre="Hôtel La Rocade à Pamiers : chambres, restaurant et piscine", desc="Hôtel 2 étoiles avec restaurant et piscine extérieure à Pamiers, en Ariège. Chambres rénovées et climatisées, arrivée possible la nuit. Réservez en direct.",
 nav=["Chambres", "Restaurant", "Soirée étape", "Venir"], h1="Votre hôtel à Pamiers, au pied des Pyrénées", intro="Chambres rénovées et climatisées, restaurant le soir, piscine extérieure. Vous arrivez tard ? Un code ouvre le portail et votre chambre.",
 du="Arrivée", au="Départ", pers="Adultes", voir="Voir les chambres libres", appel="Ou appelez-nous au", reserver="Réserver", appeler="Appeler",
 av=[("Apéritif offert", "pour toute réservation en direct"), ("La 11e nuit offerte", "après 10 nuits payées dans l'année"), ("Wi-Fi gratuit", "dans toutes les chambres"), ("Arrivée de nuit", "grâce à votre code d'accès")],
 hch="Une chambre pour chaque voyage", pch="Prix de départ en 2027, par nuit et par chambre. Le prix exact de vos dates s'affiche à la réservation.", des="Dès {} €",
 ch=[("Chambre Supérieure", "superieure", 84, "2 personnes, 21 m². Lit de 180 × 200, bureau, télévision, douche à l'italienne."), ("Chambre Premium", "premium", 94, "2 personnes, 24 m². Notre chambre la plus soignée, avec lit de 180 × 200 et bureau."), ("Chambre Triple", "triple", 94, "3 personnes, 24 m². Un lit double et un lit simple."), ("Chambre Familiale", "familiale", 104, "4 personnes, 29 m². Un lit double et deux lits simples, ou deux lits doubles.")],
 plus="Pour 5 personnes : chambre familiale de 60 m², dès 114 €. Chambre Supérieure PMR au rez-de-chaussée, 2 personnes, dès 94 €.",
 hr="Dînez sur place, sans reprendre la voiture", pr="Pizzas, pâtes, salades et plats du jour, servis en salle ou sur la terrasse couverte.",
 dl=[("Le soir", "à partir de 19 h, sur réservation. Commandes jusqu'à 21 h"), ("Fermé", "le dimanche"), ("Petit-déjeuner", "buffet tous les jours de 6 h 30 à 9 h 30, 10,90 €")], tab="Réserver une table",
 he="Soirée étape pour les professionnels", pe="Dîner, nuit et petit-déjeuner compris. Tarifs à partir du 1er janvier 2027.", un="1 personne", deux="2 personnes, lits séparés", dem="Appeler pour réserver",
 hv="Facile à trouver à Pamiers", dv=[("Adresse", "18 impasse Lavoisier, 09100 Pamiers"), ("Téléphone", TEL), ("Animaux", "acceptés, 10 € par animal et par jour"), ("Taxe de séjour", "0,78 € par adulte et par nuit")], iti="Ouvrir l'itinéraire",
 alt=["Façade de l'hôtel La Rocade avec son enseigne", "Terrasse couverte devant le restaurant"], essai="Site d'essai. Les réservations se font sur le site actuel de l'hôtel.", ml="Mentions légales"),
"es": dict(titre="Hotel La Rocade en Pamiers: habitaciones, restaurante y piscina", desc="Hotel de 2 estrellas con restaurante y piscina exterior en Pamiers, Ariège. Habitaciones renovadas con aire acondicionado y llegada nocturna. Reserve directamente.",
 nav=["Habitaciones", "Restaurante", "Media pensión", "Llegar"], h1="Su hotel en Pamiers, al pie de los Pirineos", intro="Habitaciones renovadas con aire acondicionado, restaurante por la noche y piscina exterior. ¿Llega tarde? Un código abre el portal y su habitación.",
 du="Llegada", au="Salida", pers="Adultos", voir="Ver habitaciones libres", appel="O llámenos al", reserver="Reservar", appeler="Llamar",
 av=[("Aperitivo de regalo", "en cada reserva directa"), ("La 11.ª noche gratis", "tras 10 noches pagadas en el año"), ("Wifi gratis", "en todas las habitaciones"), ("Llegada nocturna", "con su código de acceso")],
 hch="Una habitación para cada viaje", pch="Precios iniciales de 2027, por noche y habitación. El precio exacto de sus fechas aparece al reservar.", des="Desde {} €",
 ch=[("Habitación Superior", "superieure", 84, "2 personas, 21 m². Cama de 180 × 200, escritorio, televisión y ducha a ras de suelo."), ("Habitación Premium", "premium", 94, "2 personas, 24 m². Nuestra habitación más cuidada, con cama de 180 × 200 y escritorio."), ("Habitación Triple", "triple", 94, "3 personas, 24 m². Una cama doble y una individual."), ("Habitación Familiar", "familiale", 104, "4 personas, 29 m². Una cama doble y dos individuales, o dos dobles.")],
 plus="Para 5 personas: habitación familiar de 60 m², desde 114 €. Habitación Superior adaptada en la planta baja, 2 personas, desde 94 €.",
 hr="Cene aquí, sin volver a coger el coche", pr="Pizzas, pasta, ensaladas y platos del día, en la sala o en la terraza cubierta.",
 dl=[("Por la noche", "desde las 19:00, con reserva. Pedidos hasta las 21:00"), ("Cerrado", "los domingos"), ("Desayuno", "bufé todos los días de 6:30 a 9:30, 10,90 €")], tab="Reservar mesa",
 he="Media pensión para profesionales", pe="Cena, noche y desayuno incluidos. Tarifas desde el 1 de enero de 2027.", un="1 persona", deux="2 personas, camas separadas", dem="Llamar para reservar",
 hv="Fácil de encontrar", dv=[("Dirección", "18 impasse Lavoisier, 09100 Pamiers, Francia"), ("Teléfono", "+33 6 60 89 84 17"), ("Mascotas", "admitidas, 10 € por animal y día"), ("Tasa turística", "0,78 € por adulto y noche")], iti="Abrir la ruta",
 alt=["Fachada del hotel La Rocade con su letrero", "Terraza cubierta delante del restaurante"], essai="Sitio de prueba. Las reservas se hacen en el sitio actual del hotel.", ml="Aviso legal"),
"en": dict(titre="Hôtel La Rocade in Pamiers: rooms, restaurant and pool", desc="Two-star hotel with restaurant and outdoor pool in Pamiers, Ariège. Renovated, air-conditioned rooms and late arrival by code. Book direct.",
 nav=["Rooms", "Restaurant", "Half board", "Getting here"], h1="Your hotel in Pamiers, at the foot of the Pyrenees", intro="Renovated, air-conditioned rooms, an evening restaurant and an outdoor pool. Arriving late? One code opens the gate and your room.",
 du="Arrival", au="Departure", pers="Adults", voir="See available rooms", appel="Or call us on", reserver="Book", appeler="Call",
 av=[("Free aperitif", "with every direct booking"), ("11th night free", "after 10 paid nights in a year"), ("Free Wi-Fi", "in every room"), ("Night arrival", "with your access code")],
 hch="A room for every trip", pch="Starting prices for 2027, per room per night. The exact price for your dates shows when you book.", des="From €{}",
 ch=[("Superior Room", "superieure", 84, "2 guests, 21 m². 180 × 200 bed, desk, TV and walk-in shower."), ("Premium Room", "premium", 94, "2 guests, 24 m². Our best-finished room, with a 180 × 200 bed and desk."), ("Triple Room", "triple", 94, "3 guests, 24 m². One double and one single bed."), ("Family Room", "familiale", 104, "4 guests, 29 m². One double and two singles, or two doubles.")],
 plus="For 5 guests: 60 m² family room, from €114. Accessible Superior Room on the ground floor, 2 guests, from €94.",
 hr="Dine here and leave the car parked", pr="Pizzas, pasta, salads and daily specials, served indoors or on the covered terrace.",
 dl=[("Evenings", "from 7 pm, booking required. Last orders 9 pm"), ("Closed", "on Sundays"), ("Breakfast", "buffet every day, 6.30 to 9.30 am, €10.90")], tab="Book a table",
 he="Half board for business travellers", pe="Dinner, night and breakfast included. Rates from 1 January 2027.", un="1 guest", deux="2 guests, separate beds", dem="Call to book",
 hv="Easy to find", dv=[("Address", "18 impasse Lavoisier, 09100 Pamiers, France"), ("Phone", "+33 6 60 89 84 17"), ("Pets", "welcome, €10 per animal per day"), ("Tourist tax", "€0.78 per adult per night")], iti="Get directions",
 alt=["Front of Hôtel La Rocade with its sign", "Covered terrace in front of the restaurant"], essai="Trial site. Bookings are made on the hotel's current website.", ml="Legal notice"),
}

def e(x): return html.escape(str(x), quote=True)

def img(nom, alt, vite=False):
    return f'<img src="/photos/{nom}.jpg" alt="{e(alt)}" ' + ('fetchpriority="high"' if vite else 'loading="lazy"') + ">"

def tete(l, t, titre=None):
    noindex = '<meta name="robots" content="noindex,nofollow">' if ESSAI else ""
    return (f'<!DOCTYPE html><html lang="{l}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            f'<title>{e(titre or t["titre"])}</title><meta name="description" content="{e(t["desc"])}">{noindex}<meta name="theme-color" content="#0f4fa8"><link rel="icon" href="/site/icone.svg"><link rel="stylesheet" href="/site/site.css"></head><body>'
            + (f'<div class="essai">{e(t["essai"])}</div>' if ESSAI else ""))

def accueil(l="fr"):
    t = T[l]; res = RESERVER.format(l=l); n = t["nav"]
    langues = "".join(f'<a href="{"/" if k == "fr" else "/" + k}" lang="{k}"{" aria-current=page" if k == l else ""}>{k.upper()}</a>' for k in T)
    ch = "".join(f'<article><div class="im">{img(p, nom)}</div><h3>{e(nom)}</h3><p>{e(d)}</p><p class="prix">{e(t["des"].format(prix))}</p></article>' for nom, p, prix, d in t["ch"])
    dl = lambda x: "<dl>" + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in x) + "</dl>"
    adultes = "".join(f'<option{" selected" if i == 2 else ""}>{i}</option>' for i in range(1, 6))
    un, deux = ("104,90 €", "144,90 €") if l != "en" else ("€104.90", "€144.90")
    return tete(l, t) + f'''<header class="haut"><b>Hôtel La Rocade</b><nav><a href="#chambres">{e(n[0])}</a><a href="#restaurant">{e(n[1])}</a><a href="#etape">{e(n[2])}</a><a href="#venir">{e(n[3])}</a></nav><span class="l">{langues}</span><a class="bt" href="#reserver">{e(t["reserver"])}</a></header>
<main><section class="une"><div class="ph">{img("facade", t["alt"][0], True)}</div><div class="c"><div><h1>{e(t["h1"])}</h1><p>{e(t["intro"])}</p></div>
<form id="reserver" action="{res}" method="get"><label for="du">{e(t["du"])}<input id="du" name="start_date" type="date" required></label><label for="au">{e(t["au"])}<input id="au" name="end_date" type="date" required></label>
<label for="ad">{e(t["pers"])}<select id="ad" name="adults">{adultes}</select></label><input type="hidden" name="children" value="0"><button class="bt">{e(t["voir"])}</button><small>{e(t["appel"])} <a href="tel:{TEL_LIEN}">{TEL}</a></small></form></div></section>
<section class="av"><div class="b"><div class="c">{"".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in t["av"])}</div></div></section>
<section class="b" id="chambres"><div class="c"><h2>{e(t["hch"])}</h2><p>{e(t["pch"])}</p><div class="ch">{ch}</div><p class="pl">{e(t["plus"])}</p></div></section>
<section class="b nuit" id="restaurant"><div class="c duo"><div class="im">{img("terrasse", t["alt"][1])}</div><div><h2>{e(t["hr"])}</h2><p>{e(t["pr"])}</p>{dl(t["dl"])}<a class="bt" href="tel:{TEL_LIEN}">{e(t["tab"])}</a></div></div></section>
<section class="b etape" id="etape"><div class="c"><div><h2>{e(t["he"])}</h2><p>{e(t["pe"])}</p><a class="bt" href="tel:{TEL_LIEN}">{e(t["dem"])}</a></div><div class="t"><div><strong>{un}</strong>{e(t["un"])}</div><div><strong>{deux}</strong>{e(t["deux"])}</div></div></div></section>
<section class="b" id="venir"><div class="c duo"><div><h2>{e(t["hv"])}</h2>{dl(t["dv"])}<a class="bt" href="{e(CARTE)}" rel="noopener" target="_blank">{e(t["iti"])}</a></div><div class="im">{img("ciel", t["alt"][0])}</div></div></section></main>
<footer><div class="b"><div class="c">Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers. <a href="/mentions-legales">{e(t["ml"])}</a></div></div></footer>
<div class="bas"><a class="bt tel" href="tel:{TEL_LIEN}">{e(t["appeler"])}</a><a class="bt" href="#reserver">{e(t["reserver"])}</a></div><script src="/site/site.js"></script></body></html>'''

def mentions():
    return tete("fr", T["fr"], "Mentions légales - Hôtel La Rocade") + '''<header class="haut"><b><a href="/">Hôtel La Rocade</a></b></header><main class="b"><div class="c"><h2>Mentions légales</h2>
<dl><dt>Éditeur</dt><dd>SASU PIC 09, 18 impasse Lavoisier, 09100 Pamiers</dd><dt>Téléphone</dt><dd>''' + TEL + '''</dd><dt>Hébergeur</dt><dd>Infomaniak Network SA, Genève, Suisse</dd></dl>
<h3>Vos données</h3><p>Ce site ne pose aucun cookie de suivi et ne garde aucune information sur vous. Quand vous choisissez vos dates, vous passez sur la page de réservation de l'hôtel, qui a ses propres conditions.</p></div></main></body></html>'''

PROTECTIONS = (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "strict-origin-when-cross-origin"), ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
               ("Strict-Transport-Security", "max-age=31536000"), ("Content-Security-Policy", "default-src 'self'; img-src 'self' https://res.cloudinary.com; frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self' https://www.hotelrocade.com"))

def adresse_photo(nom, l=1600): return f"https://res.cloudinary.com/amenitiz/image/upload/w_{l},c_limit,f_jpg,q_auto:good/{liste_photos()[nom]}"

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
    if m not in ("GET", "HEAD"): return env(405, "")
    if ch in ("/", "/fr"): return env(200, accueil())
    if ch in ("/es", "/en"): return env(200, accueil(ch[1:]))
    if ch == "/mentions-legales": return env(200, mentions())
    if ch == "/robots.txt": return env(200, "User-agent: *\n" + ("Disallow: /\n" if ESSAI else "Allow: /\n"), "text/plain; charset=utf-8")
    if ch == "/sante": return env(200, json.dumps(ETAT), "application/json", "no-store")
    fichiers = {"/site/site.css": "text/css; charset=utf-8", "/site/site.js": "text/javascript; charset=utf-8", "/site/jost.woff2": "font/woff2", "/site/icone.svg": "image/svg+xml"}
    if ch in fichiers:
        with open(os.path.join(ICI, ch[6:]), "rb") as f: return env(200, f.read(), fichiers[ch], "public, max-age=86400" if ch.endswith("woff2") else "public, max-age=300")
    if ch.startswith("/photos/") and ch.endswith(".jpg") and ch[8:-4] in liste_photos():
        nom = ch[8:-4]
        try:
            with open(os.path.join(PHOTOS, nom + ".jpg"), "rb") as f: return env(200, f.read(), "image/jpeg", "public, max-age=604800")
        except OSError: return env(302, "", cache="no-store", plus=(("Location", adresse_photo(nom)),))
    env(404, tete("fr", T["fr"], "Page introuvable") + '<main class="b"><h2>Cette page n\'existe pas</h2><p><a href="/">Retour à l\'accueil</a></p></main></body></html>')

def controler():
    """Recopie les photos qui manquent et verifie que les 3 langues s'affichent. Ne plante jamais."""
    os.makedirs(PHOTOS, exist_ok=True); manque = []
    for nom in liste_photos():
        f = os.path.join(PHOTOS, nom + ".jpg")
        if os.path.exists(f) and os.path.getsize(f) > 5000: continue
        try:
            with urllib.request.urlopen(urllib.request.Request(adresse_photo(nom), headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r: b = r.read(8_000_000)
            if b[:2] != b"\xff\xd8" or len(b) < 5000: raise ValueError("pas une photo")
            with open(f + ".tmp", "wb") as h: h.write(b)
            os.replace(f + ".tmp", f)
        except Exception as x: manque.append(f"{nom}: {type(x).__name__}")
    pages = {}
    for l in T:
        try: pages[l] = "</html>" in accueil(l)
        except Exception as x: pages[l] = f"{type(x).__name__}: {x}"[:80]
    ETAT.update(photos=len(liste_photos()) - len(manque), manque=manque, pages=pages, controle=time.strftime("%d/%m %H:%M"))

def boucle():
    while True:
        try: controler()
        except Exception as x: ETAT["erreur"] = f"{type(x).__name__}: {x}"[:120]
        time.sleep(300 if ETAT.get("manque") else 3600)
