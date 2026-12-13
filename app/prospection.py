# Prospection des entreprises pour La Rocade (regle d'Ivo 13/12/2026) :
# 1er e-mail tout de suite (jours ouvres), relance vers le 10 janvier 2027, 2e relance le 2-3 fevrier 2027.
# Une entreprise qui repond ne recoit plus de relance et Ivo est prevenu.
# Les contacts (adresses e-mail publiques trouvees par Claude) sont dans /data/prospection.json, jamais dans le depot.
import email, email.utils, imaplib, os, smtplib, ssl
from datetime import date, datetime
from email.mime.text import MIMEText

DATA = "/data"
FICH = os.path.join(DATA, "prospection.json")
RELANCE1 = date(2027, 1, 11)   # lundi apres le 10/01
RELANCE2 = date(2027, 2, 2)
SIGNATURE = ("Ivo Kucera, manager de transition – Hôtel-Restaurant La Rocade, Pamiers\n"
             "18 impasse Lavoisier, 09100 Pamiers – 06 60 89 84 17\n\n"
             "Si vous ne souhaitez plus recevoir nos messages, répondez simplement « STOP » : nous ne vous écrirons plus.")

OBJET = "Vos équipes à Pamiers en 2027 : dîner + nuit + petit déjeuner à 104,90 €"

def texte1(phrase):
    return f"""Bonjour,

À l'approche des fêtes, toute l'équipe de l'Hôtel-Restaurant La Rocade vous souhaite de très belles fêtes de fin d'année et une excellente année 2027, pleine de réussite pour vous et pour vos équipes.

{phrase}

Pour vos salariés, intérimaires et intervenants en déplacement à Pamiers, nous proposons en 2027 notre formule Soirée étape :

- 1 personne : dîner + nuit + petit déjeuner = 104,90 € TTC
- 2 personnes (chambre à 2 lits séparés) : 144,90 € TTC
- taxe de séjour en plus

La facture est établie au nom de votre société, avec le nom de chaque salarié. Une réservation se fait par simple e-mail ou par téléphone, même la veille. Pour un chantier ou une mission de plusieurs semaines, nous étudions volontiers un tarif adapté.

Au plaisir de vous accueillir en 2027,

{SIGNATURE}
"""

OBJETS = {"reception": "Un hôtel partenaire pour les invités de vos réceptions, à Pamiers",
          "formation": "Hébergement de vos stagiaires à Pamiers en 2027"}

def texte1_reception(phrase):
    return f"""Bonjour,

À l'approche des fêtes, toute l'équipe de l'Hôtel-Restaurant La Rocade vous souhaite de très belles fêtes de fin d'année et une excellente année 2027.

{phrase}

Nous vous proposons de devenir l'hôtel partenaire de vos réceptions : vos clients pourraient orienter leurs invités chez nous, avec un tarif de groupe négocié pour les mariages, anniversaires et séminaires que vous accueillez. Nous gérons aussi les arrivées tardives, très fréquentes après une soirée.

Si l'idée vous intéresse, je vous propose d'en parler simplement par téléphone ou par e-mail, et je vous envoie nos conditions.

Au plaisir d'échanger avec vous en 2027,

{SIGNATURE}
"""

def texte1_formation(phrase):
    return f"""Bonjour,

À l'approche des fêtes, toute l'équipe de l'Hôtel-Restaurant La Rocade vous souhaite de très belles fêtes de fin d'année et une excellente année 2027.

{phrase}

Pour vos stagiaires et formateurs qui viennent de loin, nous proposons en 2027 notre formule Soirée étape : dîner + nuit + petit déjeuner à 104,90 € TTC (144,90 € pour 2 personnes en chambre à 2 lits séparés), taxe de séjour en plus. Pour une formation de plusieurs semaines, nous étudions volontiers un tarif à la semaine.

La facture peut être établie au nom de votre organisme ou du stagiaire. Une réservation se fait par simple e-mail ou par téléphone.

Au plaisir de vous accueillir en 2027,

{SIGNATURE}
"""

def texte_relance1_reception():
    return f"""Bonjour,

Toute l'équipe de l'Hôtel-Restaurant La Rocade vous présente ses meilleurs vœux pour 2027.

Je me permets de revenir vers vous au sujet d'un partenariat pour l'hébergement des invités de vos réceptions : tarif de groupe négocié et accueil des arrivées tardives. Un simple retour par e-mail ou un appel suffit pour en parler.

Bien cordialement,

{SIGNATURE}
"""

def texte_relance1():
    return f"""Bonjour,

Toute l'équipe de l'Hôtel-Restaurant La Rocade vous présente ses meilleurs vœux pour cette nouvelle année 2027.

Je me permets de revenir vers vous au sujet de l'hébergement de vos équipes à Pamiers. Notre formule Soirée étape reste à votre disposition : dîner + nuit + petit déjeuner à 104,90 € TTC pour 1 personne, 144,90 € TTC pour 2 personnes, avec facture automatique au nom de votre société.

Un simple retour par e-mail ou un appel suffit pour réserver.

Bien cordialement,

{SIGNATURE}
"""

def texte_relance2():
    return f"""Bonjour,

Un dernier petit message pour vous rappeler notre formule Soirée étape à Pamiers : dîner + nuit + petit déjeuner à 104,90 € TTC (144,90 € pour 2 personnes), facture au nom de votre société.

Si vous avez des salariés ou des intérimaires en déplacement dans le secteur dans les semaines qui viennent, nous serons heureux de les accueillir.

Bien cordialement,

{SIGNATURE}
"""

def lire(f, d):
    import json
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    import json
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

def contacts(): return lire(FICH, [])

def envoyer(r, a, objet, texte, ref=None):
    m = MIMEText(texte, "plain", "utf-8")
    m["Subject"] = objet; m["From"] = email.utils.formataddr(("Hôtel-Restaurant La Rocade", r["gmail_adresse"])); m["To"] = a
    m["Date"] = email.utils.formatdate(localtime=True)
    mid = email.utils.make_msgid(domain="hotel-la-rocade.fr"); m["Message-ID"] = mid
    if ref: m["In-Reply-To"] = ref; m["References"] = ref
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)
    return mid

def reponses(r, liste):
    """Marque 'repondu' les contacts qui ont ecrit depuis le 1er envoi, et 'erreur' les adresses refusees."""
    nouveaux = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
        M.select(tous, readonly=True)
        for c in liste:
            if not c.get("envoi1") or c.get("repondu") or c.get("erreur"): continue
            depuis = datetime.fromisoformat(c["envoi1"]).strftime("%d-%b-%Y")
            typ, ids = M.search(None, f'(SINCE {depuis} FROM "{c["email"]}")')
            if ids and ids[0]:
                c["repondu"] = datetime.now().isoformat(timespec="minutes"); nouveaux.append(("repondu", c))
                continue
            typ, ids = M.search(None, f'(SINCE {depuis} FROM "mailer-daemon" TEXT "{c["email"]}")')
            if ids and ids[0]:
                c["erreur"] = "adresse refusée"; nouveaux.append(("erreur", c))
    return nouveaux

def tache(r, mode, envoyer_mail, pour_ivo):
    liste = contacts(); auj = date.today(); faits = []
    if not liste: return "Aucun contact."
    try: nv = reponses(r, liste)
    except Exception as x: nv = []; faits.append(f"lecture des réponses impossible ({x})")
    for quoi, c in nv:
        if quoi == "repondu":
            envoyer_mail(r, pour_ivo, f"📩 {c['nom']} a répondu à l'offre Soirée étape",
                         f"Bonjour Ivo,\n\n{c['nom']} ({c['email']}) a répondu à l'e-mail Soirée étape. Sa réponse est dans la boîte {r['gmail_adresse']}.\nPlus aucune relance ne lui sera envoyée.\n\nLe serveur Projet 2027")
        else:
            faits.append(f"{c['nom']} : adresse refusée")
    ouvre = auj.weekday() < 5
    nouveaux_envois = 0   # par petits groupes : 10 premiers e-mails au plus par passage (bonne reputation de la boite)
    for c in liste:
        if c.get("repondu") or c.get("erreur") or c.get("pause"): continue
        try:
            if not c.get("envoi1"):
                if not ouvre or nouveaux_envois >= 10: continue
                nouveaux_envois += 1
                mo = c.get("modele", "soiree"); ph = c.get("phrase", "").strip() or "Vous avez peut-être des équipes en déplacement dans le secteur de Pamiers."
                txt = texte1_reception(ph) if mo == "reception" else texte1_formation(ph) if mo == "formation" else texte1(ph)
                c["objet"] = OBJETS.get(mo, OBJET)
                c["mid"] = envoyer(r, c["email"], c["objet"], txt)
                c["envoi1"] = datetime.now().isoformat(timespec="minutes"); faits.append(f"1er e-mail → {c['nom']}")
            elif not c.get("relance1") and auj >= RELANCE1 and ouvre:
                envoyer(r, c["email"], "Re : " + c.get("objet", OBJET), texte_relance1_reception() if c.get("modele") == "reception" else texte_relance1(), c.get("mid"))
                c["relance1"] = datetime.now().isoformat(timespec="minutes"); faits.append(f"relance 1 → {c['nom']}")
            elif c.get("relance1") and not c.get("relance2") and auj >= RELANCE2 and ouvre:
                envoyer(r, c["email"], "Re : " + c.get("objet", OBJET), texte_relance1_reception() if c.get("modele") == "reception" else texte_relance2(), c.get("mid"))
                c["relance2"] = datetime.now().isoformat(timespec="minutes"); faits.append(f"relance 2 → {c['nom']}")
        except Exception as x:
            faits.append(f"{c['nom']} : échec d'envoi ({str(x)[:80]}), nouvel essai au prochain passage")
        ecrire(FICH, liste)
    ecrire(FICH, liste)
    rep = sum(1 for c in liste if c.get("repondu"))
    return (" ; ".join(faits) if faits else "Rien à envoyer aujourd'hui.") + f" ({len(liste)} contacts, {rep} réponse(s))"
