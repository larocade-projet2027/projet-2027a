# Envoi automatique des 2 SMS aux clients de La Rocade (24/12/2026, demande d'Ivo : « que tout fonctionne avec envoi SMS »).
# Regles d'Ivo : app/sms_clients.py (tous les clients du jour a partir de 14 h ; manuelle seulement si « payé »/« PEJE »).
# Les codes des portes sont lus tout seuls dans Lock Manager par le robot de La Rocade (24/12/2026), ou tapes par Ivo sur la page /sms du Coeur et gardes dans /data : JAMAIS dans ce depot public.
# Sans code sur : rien ne part, Ivo est prevenu par e-mail. Jamais deux fois le meme SMS.
import html, json, os, re, socket, threading, time, urllib.error
from datetime import date, datetime, timedelta
import sms_clients as S

DATA = "/data/sms"
VERROU = threading.Lock()
IVO = "+33660898417"
LIMITE_MOIS = 200  # httpSMS gratuit

def ch(n): return os.path.join(DATA, n)
def lire(n, d):
    try:
        with open(ch(n)) as h: return json.load(h)
    except Exception: return d
def ecrire(n, v):
    os.makedirs(DATA, exist_ok=True); t = ch(n) + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.chmod(t, 0o600); os.replace(t, ch(n))

def garder(resas):
    """Appele a chaque envoi de Pamiers : garde les arrivees d'hier a dans 2 jours (le SMS part meme si Pamiers s'arrete ensuite)."""
    a, b = (date.today() - timedelta(days=1)).isoformat(), (date.today() + timedelta(days=2)).isoformat()
    try:   # 01/01/2027 : reservation payee sur notre site -> le Coeur connait le numero, meme si Amenitiz ne l'a pas garde
        import vente_directe as VD
        for x in resas:
            if not telephone(x.get("tel")) and VD.tel_de(x.get("id")): x["tel"] = VD.tel_de(x.get("id"))
    except Exception as x: print("telephone du site :", type(x).__name__, flush=True)
    try: garder_sans_tel(resas)
    except Exception as x: print("sans telephone :", type(x).__name__, flush=True)
    champs = ("id", "nom", "entreprise", "ci", "co", "commentaire", "statut", "source", "tel")
    ecrire("arrivees.json", {"recu": time.time(), "resas": [{k: str(r.get(k) or "") for k in champs} for r in resas if a <= str(r.get("ci", ""))[:10] <= b]})

def telephone(t):
    """Numero international sur, ou "" si douteux (les codes ne doivent jamais partir chez un inconnu)."""
    t = str(t or "").replace("(0)", ""); plus = t.strip().startswith("+")
    n = re.sub(r"\D", "", t)
    if not plus and n.startswith("00"): n, plus = n[2:], True
    if n.startswith("330") and len(n) == 12: n = "33" + n[3:]
    if n.startswith("0") and len(n) == 10 and not plus: n = "33" + n[1:]
    if n.startswith("33"): return "+" + n if re.fullmatch(r"33[67]\d{8}", n) else ""
    return "+" + n if plus and re.fullmatch(r"[1-9]\d{8,14}", n) else ""

# ----- Reservation arrivee SANS numero de telephone : SMS a Ivo tout de suite (Ivo, 01/01/2027, client Airbnb) -----
# Pamiers n'envoie le numero que pour les arrivees proches ; pour les autres, seulement « telok » (oui / non).
def garder_sans_tel(resas):
    import chambres as C
    auj = date.today().isoformat(); out = []
    for r in resas:
        ci, co = str(r.get("ci") or "")[:10], str(r.get("co") or "")[:10]; tel = str(r.get("tel") or "")
        if not r.get("id") or ci < auj or re.search(r"cancel|annul", str(r.get("statut") or "").lower()): continue
        if telephone(tel) or (not tel and r.get("telok") is not False and abs((date.fromisoformat(ci) - date.today()).days) > 2): continue
        if not tel and r.get("telok"): continue   # le numero existe, Pamiers ne l'envoie pas encore
        com, src = str(r.get("commentaire") or ""), str(r.get("source") or ""); nums = C.numeros(com)
        if C.organisme_social(r.get("nom"), r.get("entreprise"), com) or not S.doit_envoyer(src, com) or any(n in C.BUNG for n in nums): continue
        out.append({"id": str(r["id"]), "nom": str(r.get("nom") or r.get("entreprise") or "?").strip()[:40], "ci": ci, "co": co, "source": src[:30], "ch": nums})
    ecrire("sans-tel.json", {"recu": time.time(), "resas": out})
def texte_sans_tel(l):
    j = lambda d: f"{d[8:]}/{d[5:7]}"
    lignes = [f"- {x['nom']} ({S.plateforme(x['source']) or 'réservation directe'}), du {j(x['ci'])} au {j(x['co'])}" + (f", chambre {' + '.join(map(str, x['ch']))}" if x["ch"] else "") for x in l[:5]]
    if len(l) > 5: lignes.append(f"- et {len(l) - 5} autre(s)")
    return ("Le Cœur – La Rocade\n" + ("Réservation sans bon numéro de téléphone :" if len(l) == 1 else f"{len(l)} réservations sans bon numéro de téléphone :") + "\n" + "\n".join(lignes)
            + "\nSans numéro, pas de SMS avec le code. Donnez le numéro à Claude ou mettez-le dans Amenitiz.")
def alerte_sans_tel(r, maint=None):
    """Un seul SMS par reservation. 3 min d'attente (le numero arrive parfois juste apres) ; de 23 h a 8 h, seulement les arrivees du jour et du lendemain."""
    import app as A
    maint = maint or datetime.now(); d = lire("sans-tel.json", {}); iso = maint.isoformat(timespec="seconds")
    if maint.timestamp() - d.get("recu", 0) > 1800: return 0
    etat = lire("sans-tel-dit.json", {}); l = d.get("resas", []); avant = json.dumps(etat)
    for x in l: etat.setdefault(x["id"], {"vu": iso, "ci": x["ci"]})
    age = lambda t: (maint - datetime.fromisoformat(t)).total_seconds()
    nuit = maint.hour >= 23 or maint.hour < 8; demain = (maint.date() + timedelta(days=1)).isoformat()
    a_dire = [x for x in l if not etat[x["id"]].get("dit") and age(etat[x["id"]]["vu"]) >= 180 and (not nuit or x["ci"] <= demain)
              and (not etat[x["id"]].get("rate") or age(etat[x["id"]]["rate"]) >= 1800)]
    if a_dire:
        try: A.envoyer_sms(r, IVO, texte_sans_tel(a_dire)); cle = "dit"
        except (TimeoutError, socket.timeout, ConnectionError, urllib.error.URLError) as e: cle = "rate" if isinstance(e, urllib.error.HTTPError) else "dit"   # peut-etre parti : jamais deux fois
        except Exception: cle = "rate"   # nouvel essai dans 30 min
        for x in a_dire: etat[x["id"]][cle] = iso
    limite = (maint.date() - timedelta(days=3)).isoformat(); etat = {k: v for k, v in etat.items() if v.get("ci", "") >= limite}
    if json.dumps(etat) != avant: ecrire("sans-tel-dit.json", etat)
    return len(a_dire)
def resume_sans_tel():
    """Pour /sante : des nombres seulement."""
    d = lire("sans-tel.json", {}); e = lire("sans-tel-dit.json", {}); ids = [x["id"] for x in d.get("resas", [])]
    return {"recu": datetime.fromtimestamp(d["recu"]).strftime("%d/%m %H:%M") if d.get("recu") else None, "sans_numero": len(ids), "ivo_prevenu": sum(bool(e.get(i, {}).get("dit")) for i in ids),
            "sms_rates": sum(bool(e.get(i, {}).get("rate")) and not e[i].get("dit") for i in ids), "dernier_sms": max((v.get("dit", "") for v in e.values()), default="") or None}

# ----- Codes lus tout seuls dans Lock Manager par le robot de La Rocade (Ivo, 24/12/2026), meme faits a la main -----
# Le Coeur demande la lecture (« LIRE 142 147 ») a partir de 13 h 40, seulement pour les chambres des clients du jour pas encore prevenus.
# Une lecture sert pendant FRAIS minutes (les codes peuvent etre refaits a la main dans la journee), puis le Coeur redemande.
FRAIS = 90; ESSAIS_MAX = 4
def _min(quand):
    try: return (datetime.now() - datetime.fromisoformat(quand)).total_seconds() / 60
    except Exception: return 1e9
def recevoir_lecture(f):
    with VERROU:
        l = lire("codes-robot.json", {}); mnt = datetime.now().isoformat(timespec="seconds")
        dem = [str(x) for x in f.get("demandes") or []]
        # une lecture ratee n'efface plus le code lu plus tot (voir code_robot)
        for c in (f.get("codes") or [])[:40]:
            n, code, j = str(c.get("chambre", "")), str(c.get("code", "")), str(c.get("jusqu", ""))
            if re.fullmatch(r"\d{3}", n) and re.fullmatch(r"\d{4}", code) and re.fullmatch(r"\d{4}-\d\d-\d\d", j): l[n] = {"code": code, "jusqu": j, "lu": mnt}
        ecrire("codes-robot.json", l)
        d = lire("lecture.json", {}); d.update({"recu": mnt, "lus": len(f.get("codes") or []), "erreurs": [str(x)[:120] for x in (f.get("erreurs") or [])[:20]]}); ecrire("lecture.json", d)
def code_robot(chambre, co):
    x = lire("codes-robot.json", {}).get(str(chambre)) or {}
    if not x or co > x["jusqu"]: return ""
    if _min(x["lu"]) <= FRAIS: return x["code"]
    # Lock Manager illisible (ecran verrouille, programme en panne) : on garde le code lu plus tot LE MEME JOUR (Ivo, 25/12/2026 : envoyer a tous)
    d = lire("lecture.json", {}); rate = [e for e in d.get("erreurs", []) if e.startswith(str(chambre)) or e.startswith("general")]
    return x["code"] if x["lu"][:10] == date.today().isoformat() and rate and (d.get("recu") or "") > x["lu"] else ""
# Code perdu par une lecture ratee : repris dans l'apercu envoye a Ivo le jour meme (« date-chambre », une fois ; la chambre etait « prete », donc code valable jusqu'au depart)
REPRISES = {"2026-12-25-140"}
def reprendre(r):
    import app as A
    auj = date.today().isoformat(); l = lire("codes-robot.json", {})
    for n in [x[11:] for x in REPRISES if x[:10] == auj and x[11:] not in l]:
        co = next((x["co"][:10] for x, _, _, nums in clients() if int(n) in [int(k) for k in nums]), "")
        for m in A.etat_httpsms(r, IVO, 20) if co else []:
            t = str(m.get("content") or ""); c = re.search(r"Votre code : (\d{4})(?:V| puis V)", t)
            if str(m.get("created_at"))[:10] == auj and re.search(rf"[Vv]otre chambre : {n},", t) and c:
                l[n] = {"code": c[1], "jusqu": co, "lu": datetime.now().isoformat(timespec="seconds")}; ecrire("codes-robot.json", l); break
def pourquoi(n):
    """Pourquoi le robot n'a pas donne le code de cette chambre (pour prevenir Ivo clairement)."""
    x = lire("codes-robot.json", {}).get(str(n))
    if x and _min(x["lu"]) <= FRAIS: return f"le code de la {n} s'arrête le {x['jusqu'][8:]}/{x['jusqu'][5:7]}, avant le départ du client : refaire un code plus long dans Lock Manager"
    e = [y for y in lire("lecture.json", {}).get("erreurs", []) if y.startswith(str(n)) or y.startswith("general")]
    return f"le robot n'a pas pu lire le code de la {n}" + (f" ({e[0].split(' : ', 1)[-1]})" if e else "")
def demander_lecture(chambres):
    """Donne l'ordre au robot. Renvoie True tant qu'il faut encore attendre (pas la peine de prevenir Ivo)."""
    import taches as T
    mnt = datetime.now(); d = lire("lecture.json", {}); auj = date.today().isoformat(); cle = ",".join(sorted(chambres))
    if d.get("jour") != auj or d.get("cle") != cle: d.update({"jour": auj, "cle": cle, "essais": 0, "demande": ""})
    if mnt.hour * 60 + mnt.minute < 13 * 60 + 40: return True
    if _min(d.get("demande") or "") < 18 and (d.get("recu") or "") < d["demande"]: return True   # le robot travaille
    if d["essais"] >= ESSAIS_MAX:
        if _min(d.get("demande") or "") < 60: return False
        d["essais"] = ESSAIS_MAX - 1   # ensuite un essai par heure
    if T.lire(T.CODES_ORDRE, {}).get("en_attente"): return True   # un autre ordre attend deja
    T.donner_ordre_codes("LIRE " + " ".join(sorted(chambres)))
    d["essais"] += 1; d["demande"] = mnt.isoformat(timespec="seconds"); ecrire("lecture.json", d)
    return d["essais"] <= 2

def code_de(codes, chambre, co):
    """Code valable jusqu'au depart du client, sinon "". D'abord celui lu par le robot, sinon celui tape par Ivo."""
    x = code_robot(chambre, co)
    if x: return x
    if not (codes.get("jusqu") and co <= codes["jusqu"] and codes.get("portail")): return ""
    return (codes.get("chambres") or {}).get(str(chambre)) or codes.get("toutes") or ""

def texte(nom, chambre, code, portail, wifi, source, lang="fr"):
    return S.texte_sms(nom, chambre, code, wifi, source, portail, lang)
def infos(x): return S.texte_infos(x["source"], x["nom"], S.langue(x["commentaire"], telephone(x["tel"])))

# ----- Codes ecrits a la main par Ivo dans les commentaires de la page Accueil (25/12/2026) : ils passent avant tous les autres -----
def commentaire_page(x):
    """Commentaire le plus recent des 3 ordinateurs (partage en direct), sinon celui envoye par Pamiers."""
    try:
        import partage_pages as PP
        with PP.VERROU: c = PP._charger()["hotels"]["rocade"]["com"].get(str(x["id"]))
        if c: return str(c.get("t") or "")
    except Exception: pass
    return x["commentaire"]
def codes_ecrits(t, nums):
    """{"142": "2275"} lu dans « 142 OK code 2275V ». Code = 4 chiffres avec V, ou apres le mot « code ». Le moindre doute -> {}."""
    t = re.sub(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", " ", t or ""); vus = {}
    for m in re.finditer(r"(?<![\d.,/+])(\d{4})\s?[vV](?![A-Za-zÀ-ÿ])", t): vus[m.start(1)] = m[1]
    for m in re.finditer(r"(?i)\bcodes?\b(?:\s*(?:chambre|ch\.?)?\s*\d{3}(?!\d))?[^\d\n]{0,15}?(\d{4})(?![\d.,€])", t): vus[m.start(1)] = m[1]
    ns = [str(n) for n in nums]; pos = sorted(vus); dif = {vus[p] for p in pos}
    if not ns or not pos: return {}
    if len(dif) == 1:   # 28/12/2026 : « 143 code 2275V + 148 » : ce code est celui de la 143 seulement
        avant = [n for n in ns if re.search(rf"(?<!\d){n}(?!\d)", t[:pos[0]])]
        return {n: vus[pos[0]] for n in avant or ns}
    out, avant = {}, 0
    for p in pos:   # « 101 1111V 148 2222V » : la chambre ecrite juste avant chaque code
        pres = [n for n in re.findall(r"(?<!\d)(\d{3})(?!\d)", t[avant:p]) if n in ns]; avant = p + 4
        if len(pres) == 1 and pres[0] not in out: out[pres[0]] = vus[p]
        else: out = {}; break
    if set(out) == set(ns): return out
    if len(pos) == len(ns) and all(t.find(n) < pos[0] for n in ns): return dict(zip(ns, (vus[p] for p in pos)))   # « 101 148 : 1111V 2222V »
    return {}
# Codes donnes par Ivo a Claude dans la conversation : e-mail « CODE PORTE » de sa boite Gmail (verifiee) vers celle du Coeur. Texte : « jour 2026-12-25 » puis « 153 1234V ».
def releve_codes(r):
    import email, imaplib, impressions as I
    vus = lire("codes-mail-vus.json", []); l = lire("codes-ivo.json", {}); n0 = len(vus)
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        M.select(next((q.decode().split(' "/" ')[-1] for q in M.list()[1] if b"\\All" in q), "INBOX"), readonly=True)
        ids = M.search(None, f'(SINCE {(date.today() - timedelta(days=1)).strftime("%d-%b-%Y")} SUBJECT "CODE PORTE")')[1]
        for i in (ids[0].split() if ids and ids[0] else []):
            msg = email.message_from_bytes(M.fetch(i, "(BODY.PEEK[])")[1][0][1]); mid = msg.get("Message-ID", "").strip()
            if not mid or mid in vus: continue
            vus.append(mid)
            if not I.expediteur_sur(msg): continue
            t = "\n".join(q.get_payload(decode=True).decode("utf-8", "replace") for q in msg.walk() if q.get_content_type() == "text/plain")
            lire_codes_mail(t, l)
    if len(vus) != n0: ecrire("codes-ivo.json", l); ecrire("codes-mail-vus.json", vus[-200:])
def lire_codes_mail(t, l):
    j = re.search(r"jour (\d{4}-\d\d-\d\d)", t)
    for n, c in re.findall(r"(?m)^\s*(\d{3}) (\d{4})V\s*$", t) if j else []: l[f"{j[1]}-{n}"] = c
def avec_codes_ivo(x, nums):
    l = lire("codes-ivo.json", {}); c = {str(n): l.get(f"{x['ci'][:10]}-{n}") for n in nums}
    return x["commentaire"] if not nums or codes_ecrits(x["commentaire"], nums) or not all(c.values()) else x["commentaire"] + " // " + " ".join(f"{n} {v}V" for n, v in c.items())
def code_pour(codes, x, n): return codes_ecrits(x["commentaire"], x.get("nums") or [n]).get(str(n)) or code_de(codes, n, x["co"][:10])
def forme(t):
    """Forme du commentaire sans aucune donnee : chiffres -> 9, mots inconnus -> x (pour le controle)."""
    ok = {"code", "codes", "ok", "v", "es", "esp", "espagnol", "espagnols", "espagne", "espagnole", "ch", "chambre", "portail", "paye"}
    return re.sub(r"[A-Za-zÀ-ÿ]+", lambda m: m[0].lower() if S._sans_accents(m[0]) in ok else "x", re.sub(r"\d", "9", t or ""))[:160]

def clients(auj=None):
    """[(resa, etat, detail, chambres)] ; etat : pret, attente (il manque quelque chose), non (regle d'Ivo : pas de SMS)."""
    import chambres as C
    auj = (auj or date.today()).isoformat(); d = lire("arrivees.json", {}); codes = lire("codes.json", {}); out = []
    for r in d.get("resas", []):
        r = dict(r, commentaire=commentaire_page(r))
        if r["ci"][:10] != auj or re.search(r"cancel|annul", r["statut"].lower()): continue
        if C.organisme_social(r["nom"], r["entreprise"], r["commentaire"]): out.append((r, "non", "115 / Département", [])); continue
        if not S.doit_envoyer(r["source"], r["commentaire"]): out.append((r, "non", "réservation manuelle pas payée", [])); continue
        nums = C.numeros(r["commentaire"]); r["nums"] = nums; r["commentaire"] = avec_codes_ivo(r, nums)
        if any(n in C.BUNG for n in nums): out.append((r, "non", "bungalow (clé)", nums)); continue
        manque = []
        if not nums: manque.append("pas de numéro de chambre")
        if not telephone(r["tel"]): manque.append("numéro de téléphone absent ou faux")
        sans = [str(n) for n in nums if not code_pour(codes, r, n)]
        if sans: manque.append("code de la porte pas connu (chambre " + ", ".join(sans) + ")")
        out.append((r, "attente" if manque else "pret", " ; ".join(manque), nums))
    return out

# ----- Renvoi automatique des SMS refuses (Ivo, 25/12/2026) -----
# Telephone en panne : UN seul SMS refuse sert d'essai toutes les 30 min.
# Des qu'un SMS est bien parti (essai d'Ivo ou autre), tous les SMS refuses avant repartent au passage suivant.
REFUS_MAX = 25   # par SMS : garde-fou
def dernier_bon(r, env):
    """Heure locale du dernier SMS bien parti du telephone de l'hotel, sinon datetime.min."""
    import app as A
    bons = [datetime.fromisoformat(e["quand"]) for e in env.values() if e.get("vu") and e.get("quand")]
    try:
        for m in A.etat_httpsms(r, IVO, 5):
            if str(m.get("status")) in ("sent", "delivered"):
                bons.append(datetime.fromisoformat(str(m["created_at"])[:19] + "+00:00").astimezone().replace(tzinfo=None))
    except Exception: pass
    return max(bons, default=datetime.min)
def renvoi_permis(env, cle, bon, essai):
    """essai : {"libre": bool} ; un seul SMS d'essai par passage tant que le telephone refuse."""
    x = env.get(cle) or {}
    if not x.get("refus") or x.get("ok"): return True
    if x["refus"] >= REFUS_MAX: return False
    if bon > datetime.fromisoformat(x["quand"]): return True
    if not essai["libre"]: return False
    essai["libre"] = False; return True

# SMS retenus a la demande d'Ivo (« d'abord a moi ») : partent seulement avec le bouton vert de la page /sms.
RETENUS = set()   # ex. {"2026-12-25-140"}
# Apercus demandes par Claude sans navigateur : « date-chambre-numero », SMS exacts envoyes UNE fois a Ivo seulement.
APERCUS = {"2026-12-25-140-2"}
def retenu(x, nums):
    return any(f"{x['ci'][:10]}-{n}" in RETENUS for n in nums) and x["id"] not in lire("liberes.json", [])

def messages(x, nums, r, apercu=False):
    """[(cle, texte)] : les SMS exacts. apercu : accepte un code lu il y a plus longtemps (envoye a Ivo seulement)."""
    codes = lire("codes.json", {}); out = []
    for n in nums:
        ecrit = codes_ecrits(x["commentaire"], nums).get(str(n)); cd = ecrit or code_de(codes, n, x["co"][:10]); robot = ecrit or code_robot(n, x["co"][:10])
        if not cd and apercu: cd = robot = (lire("codes-robot.json", {}).get(str(n)) or {}).get("code", "")
        if not cd: continue
        # le code d'une chambre ouvre aussi le portail et la porte du haut (code lu par le robot = un seul code)
        cle = f"{x['id']}-{n}"
        if ecrit:   # Ivo a ecrit un AUTRE code que celui deja envoye : le client recoit le nouveau
            e = lire("envoyes.json", {}).get(cle) or {}; vieux = e.get("code") or (lire("codes-robot.json", {}).get(str(n)) or {}).get("code")
            if e.get("ok") and vieux and vieux != ecrit: cle = f"{x['id']}-c{ecrit}-{n}"
        out.append((cle, texte(x["nom"], n, cd, cd if robot else codes.get("portail") or cd, r.get("wifi_code", ""), x["source"], S.langue(x["commentaire"], telephone(x["tel"])))))
    return out

def bouton(f, r):
    """Boutons de la page /sms. apercu : les SMS exacts, a Ivo SEULEMENT. client : envoi reel tout de suite."""
    import app as A
    ident = f.get("apercu") or f.get("client")
    with VERROU:
        x, etat, detail, nums = next(((x, e, d, n) for x, e, d, n in clients() if x["id"] == ident), (None, "", "", []))
        if not x or etat == "non": raise RuntimeError("réservation introuvable aujourd'hui")
        if f.get("apercu"):
            m = messages(x, nums, r, apercu=True)
            if not m: raise RuntimeError("code de la porte pas encore connu")
            for _, t in m + [("", infos(x))]: A.envoyer_sms(r, IVO, t)
            return f"{len(m) + 1} SMS envoyés à Ivo seulement (rien au client)."
        if etat != "pret": raise RuntimeError(detail)
        ecrire("liberes.json", (lire("liberes.json", []) + [x["id"]])[-200:])
        env = lire("envoyes.json", {}); num = telephone(x["tel"]); m = messages(x, nums, r)
        if len(m) == len(nums): m.append((f"{x['id']}-infos", infos(x)))
        partis = sum(_envoyer_un(env, c, num, t, r, A.envoyer_sms) for c, t in m)
        return f"{partis} SMS confiés au téléphone pour le client." if partis else "Rien à envoyer : les SMS sont déjà partis."

def _envoyer_un(env, cle, num, txt, reglages_, envoi):
    x = env.get(cle) or {}
    if x.get("ok") or x.get("incertain") or x.get("essais", 0) >= 3: return False
    # refuse par le telephone : le renvoi est decide par renvoi_permis (voir tache)
    x["quand"] = datetime.now().isoformat(timespec="minutes"); x["num"] = num
    try:
        envoi(reglages_, num, txt); x["ok"] = True
        c = re.findall(r"(?<!\d)(\d{4,8})V", txt)
        if c: x["code"] = c[0] if len(set(c)) == 1 else ""
    except (TimeoutError, socket.timeout, ConnectionError, urllib.error.URLError) as e:
        x["incertain"] = True; x["erreur"] = str(e)[:150]   # peut-etre parti : jamais renvoye tout seul
    except Exception as e:
        x["essais"] = x.get("essais", 0) + 1; x["erreur"] = str(e)[:150]
    env[cle] = x; ecrire("envoyes.json", dict(list(env.items())[-2000:])); return bool(x.get("ok"))

def tache(r, mode, envoyer_mail, pour_ivo, signaler):
    import app as A
    with VERROU:
        maint = datetime.now(); d = lire("arrivees.json", {}); pb, partis = [], []
        age = (time.time() - d.get("recu", 0)) / 3600
        try: reprendre(r)
        except Exception as x: pb.append(f"code non repris ({str(x)[:60]})")
        env = lire("envoyes.json", {}); liste = clients()
        # Codes a lire : clients du jour dont le SMS n'est pas parti et dont il ne manque QUE le code
        a_lire = sorted({str(n) for x, etat, detail, nums in liste if etat == "attente" and detail.startswith("code de la porte") for n in nums if not (env.get(f"{x['id']}-{n}") or {}).get("ok")})
        patience = demander_lecture(a_lire) if a_lire else False
        bon = dernier_bon(r, env) if any(e.get("refus") and not e.get("ok") for e in env.values()) else datetime.min
        refuses = [datetime.fromisoformat(e["quand"]) for e in env.values() if e.get("refus") and e.get("quand")]
        vus_ivo = lire("apercus.json", [])
        for a in sorted(APERCUS - set(vus_ivo)):
            for x, etat, detail, nums in liste:
                m = messages(x, nums, r, apercu=True) if etat != "non" and any(a.startswith(f"{x['ci'][:10]}-{n}-") for n in nums) else []
                if not m: continue
                vus_ivo = (vus_ivo + [a])[-50:]; ecrire("apercus.json", vus_ivo)   # note avant l'envoi : jamais en double
                try:
                    for _, t in m + [("", infos(x))]: A.envoyer_sms(r, IVO, t)
                except Exception as err: pb.append(f"aperçu pour Ivo pas envoyé ({str(err)[:80]})")
        essai = {"libre": not refuses or (maint - max(refuses)).total_seconds() >= 1740}
        for x, etat, detail, nums in liste:
            qui = (x["nom"] or x["entreprise"] or "?").strip()
            if etat == "attente":
                if not all((env.get(f"{x['id']}-{n}") or {}).get("ok") for n in nums or [0]):
                    if not detail.startswith("code de la porte"): pb.append(f"{qui} : {detail}")
                    elif not patience: pb.append(f"{qui} : " + " ; ".join(pourquoi(n) for n in nums if not code_pour(lire("codes.json", {}), x, n)))
                continue
            if etat != "pret" or maint.hour < S.HEURE_ENVOI: continue
            if age > 12: continue
            if retenu(x, nums): continue
            num = telephone(x["tel"])
            for cle, t in messages(x, nums, r):
                if renvoi_permis(env, cle, bon, essai) and _envoyer_un(env, cle, num, t, r, A.envoyer_sms): partis.append(f"{qui}, chambre {cle.rsplit('-', 1)[-1]}, {num}")
            ci = f"{x['id']}-infos"
            if all((env.get(f"{x['id']}-{n}") or {}).get("ok") for n in nums) and renvoi_permis(env, ci, bon, essai):
                _envoyer_un(env, ci, num, infos(x), r, A.envoyer_sms)
            for k in [f"{x['id']}-{n}" for n in nums] + [f"{x['id']}-infos"]:
                e = env.get(k) or {}
                if e.get("incertain") or e.get("essais", 0) >= 3: pb.append(f"{qui} : SMS peut-être pas parti ({e.get('erreur', '')})")
        # Les SMS confies au telephone sont-ils vraiment partis ? (lecture seule)
        auj = date.today().isoformat(); aver = {}
        for k, e in env.items():
            if e.get("ok") and e.get("quand", "").startswith(auj) and not e.get("vu"): aver.setdefault(e["num"], []).append(k)
        for num, cles in list(aver.items())[:10]:
            try:
                ms = A.etat_httpsms(r, num, len(cles)); etats = [str(m.get("status")) for m in ms]
                raisons = " ".join(str(m.get("failure_reason") or "") for m in ms)
            except Exception: continue
            if "failed" in etats or "expired" in etats:
                tous = len(etats) >= len(cles) and all(s == "failed" for s in etats)
                if not tous: pb.append(f"SMS PAS REÇU par le {num} : refusé par le téléphone de l'hôtel. Le Cœur le renvoie tout seul dès que le téléphone remarche ; en attendant, donnez le code au client")
                if tous:
                    for k in cles: env[k].update(ok=False, refus=env[k].get("refus", 0) + 1)
                    if not num.startswith("+33") and "SEND_SMS" not in raisons:   # le telephone marche, c'est le numero etranger qui ne passe pas : on n'insiste pas
                        for k in cles: env[k].update(essais=3, erreur="numéro étranger : le téléphone de l'hôtel ne peut pas lui écrire. Message déjà prêt (WhatsApp ou SMS de votre téléphone) : https://200-234-73-222.sslip.io/sms")
            elif len(etats) >= len(cles) and all(s in ("sent", "delivered") for s in etats):
                for k in cles: env[k]["vu"] = True
            elif all((maint - datetime.fromisoformat(env[k]["quand"])).total_seconds() > 1800 for k in cles): pb.append(f"SMS pas encore parti du téléphone de l'hôtel pour le {num}")
        # texte toujours pareil tant que le SMS n'est pas bien parti (sinon un e-mail a Ivo a chaque renvoi)
        for x, etat, detail, nums in liste:
            if any((env.get(k) or {}).get("refus") and not env[k].get("vu") and env[k].get("essais", 0) < 3 for k in [f"{x['id']}-{n}" for n in nums] + [f"{x['id']}-infos"]) and not retenu(x, nums):
                pb.append(f"{(x['nom'] or x['entreprise'] or '?').strip()} : SMS refusé par le téléphone de l'hôtel. Le Cœur le renvoie tout seul dès que le téléphone remarche ; en attendant, donnez le code au client")
        ecrire("envoyes.json", env)
        mois = sum(1 for e in env.values() if e.get("ok") and e.get("quand", "")[:7] == auj[:7])
        if mois >= LIMITE_MOIS - 20: pb.append(f"{'bientôt ' if mois < LIMITE_MOIS else ''}{LIMITE_MOIS} SMS ce mois-ci : c'est la limite gratuite de httpSMS")
        if age > 3 and 8 <= maint.hour < 22: pb.append("l'ordinateur de La Rocade n'envoie plus les réservations depuis plus de 3 heures")
        if partis:
            envoyer_mail(r, pour_ivo, f"✅ SMS envoyés à {len(partis)} client(s)", "Bonjour Ivo,\n\nLe Cœur a envoyé les SMS (chambre, code et infos) à :\n\n" + "\n".join("- " + p for p in partis) + "\n\nLe serveur Projet 2027")
        signaler("smsclients", pb, r, "SMS aux clients : quelque chose manque",
                 "Le robot de La Rocade lit les codes tout seul dans Lock Manager et réessaie. L'ordinateur de La Rocade doit être allumé, écran pas verrouillé. "
                 "Si c'est urgent, vous pouvez taper les codes vous-même ici :\nhttps://200-234-73-222.sslip.io/sms\n\nLes SMS partent tout seuls à partir de 14 h dès que tout est complet.")
        ecrire("etat.json", {"quand": maint.strftime("%d/%m/%Y %H:%M"), "arrivees": len(liste), "prets": sum(1 for x in liste if x[1] == "pret"),
                             "en_attente": sum(1 for x in liste if x[1] == "attente"), "sms_du_mois": mois, "codes_jusqu": lire("codes.json", {}).get("jusqu"), "lecture": {k: lire("lecture.json", {}).get(k) for k in ("demande", "essais", "recu", "lus", "erreurs")}, "problemes": len(pb), "apercus_ivo": lire("apercus.json", []),
                             "bien_partis": sorted(str(n) for x, _, _, nums in liste for n in nums if all((env.get(k) or {}).get("vu") for k in (f"{x['id']}-{n}", f"{x['id']}-infos")))})
        return ("⚠️ " + " ; ".join(pb) if pb else f"✅ {len(liste)} arrivée(s) aujourd'hui") + (f" — {len(partis)} SMS partis" if partis else "")

_DIAG = {"t": 0, "v": {}}
def diagnostic():
    """Etat des derniers SMS par chambre + raison du refus, sans nom, numero ni texte (pour /sante). Au plus une fois par minute."""
    if time.time() - _DIAG["t"] < 60: return _DIAG["v"]
    import app as A
    r = A.reglages(); v = {}
    def court(ms): return [{"heure": str(m.get("created_at"))[11:16] + " UTC", "etat": str(m.get("status")), "raison": re.sub(r"\d{4,}", "…", str(m.get("failure_reason") or ""))[:160]} for m in ms]
    try:
        v["ivo"] = court(A.etat_httpsms(r, IVO, 4))
        for x, etat, _, nums in clients():
            num = telephone(x["tel"])
            if etat != "non" and num: v["-".join(map(str, nums)) or "?"] = court(A.etat_httpsms(r, num, 6)) + [{"type_numero": "mobile France" if re.match(r"\+33[67]", num) else "étranger +" + num[1:3]}]
    except Exception as e: v["erreur"] = re.sub(r"\d{4,}", "…", str(e))[:120]
    _DIAG.update(t=time.time(), v=v); return v
def du_jour():
    """Clients d'AUJOURD'HUI, sans nom ni numero : date, chambre, etat et ce qui manque."""
    j = date.today().isoformat()
    # 31/12/2026 : un SMS deja parti s'affichait encore « attente / code pas connu » (lecture du code expiree apres 90 min).
    try:
        env = lire("envoyes.json", {}); out = []
        for x, etat, detail, nums in clients():
            if nums and etat != "non" and all((env.get(f"{x['id']}-{n}") or {}).get("ok") for n in nums): etat, detail = "parti", "SMS du code envoyé"
            out.append({"arrivee": j, "chambres": nums, "etat": etat, "detail": detail})
        return out
    except Exception as e: return [{"arrivee": j, "erreur": type(e).__name__}]
def resume():
    # Les anciennes demandes (ex. 25/12) ne sont plus montrees apres 2 jours : lues le 29/12, elles ont ete prises pour les arrivees du jour.
    limite = (date.today() - timedelta(days=2)).isoformat()
    return dict(lire("etat.json", {}), aujourdhui=du_jour(), anticipees=lire("anticipees.json", {}), sans_telephone=resume_sans_tel(), derniers_sms=diagnostic(), demandes={k: v for k, v in lire("demandes.json", {}).items() if k >= limite})

def enregistrer_codes(f):
    """Formulaire de la page /sms. Renvoie un message d'erreur ou ""."""
    c = {"portail": re.sub(r"\D", "", f.get("portail", "")), "toutes": re.sub(r"\D", "", f.get("toutes", "")), "jusqu": f.get("jusqu", "").strip(), "chambres": {}}
    for m in re.findall(r"(\d{3})\s*[=:]\s*(\d{4,8})", f.get("chambres", "")): c["chambres"][m[0]] = m[1]
    try: date.fromisoformat(c["jusqu"])
    except Exception: return "La date de fin manque."
    if not 4 <= len(c["portail"]) <= 8: return "Le code du portail doit avoir 4 à 8 chiffres."
    if c["toutes"] and not 4 <= len(c["toutes"]) <= 8: return "Le code des chambres doit avoir 4 à 8 chiffres."
    if not c["toutes"] and not c["chambres"]: return "Il manque le code des chambres."
    ecrire("codes.json", c); return ""

def cartes():
    """Morceau de la page /sms (protegee par le code a 6 chiffres)."""
    c = lire("codes.json", {}); env = lire("envoyes.json", {}); e = html.escape; li = ""
    for x, etat, detail, nums in clients():
        faits = [k for k in env if k.startswith(x["id"] + "-") and env[k].get("ok")]
        rates = [k for k in env if k.startswith(x["id"] + "-") and env[k].get("refus") and not env[k].get("ok")]
        vus = [k for k in faits if env[k].get("vu")]
        s = "✋ retenu : part seulement avec le bouton vert" if etat == "pret" and retenu(x, nums) else "❌ NUMÉRO ÉTRANGER : le SMS ne passe pas, donnez le code au client autrement" if any(env[k].get("essais", 0) >= 3 for k in rates) else "❌ SMS PAS REÇU : refusé par le téléphone de l'hôtel. Renvoi automatique dès qu'il remarche ; en attendant, donnez le code au client" if rates else f"✅ {len(faits)} SMS bien parti(s)" if faits and len(vus) == len(faits) else f"🕑 {len(faits)} SMS confié(s) au téléphone, départ pas encore confirmé" if faits else {"pret": "🕑 prêt, part à partir de 14 h", "attente": "⚠️ " + detail, "non": "— pas de SMS : " + detail}[etat]
        li += f"<li><b>{e(x['nom'] or x['entreprise'])}</b> {e(', '.join(map(str, nums)))}<br>{e(s)}"
        if etat != "non" and nums:
            ch_ = e(', '.join(map(str, nums)))
            li += f"<form method=post><input type=hidden name=apercu value='{e(x['id'])}'><button>👀 M'envoyer ce SMS à moi (Ivo) – chambre {ch_}</button></form>"
            if etat == "pret" and len(faits) < len(nums) + 1: li += f"<form method=post><input type=hidden name=client value='{e(x['id'])}'><button class=vert>📨 Envoyer au client – chambre {ch_}</button></form>"
        li += "</li>"
    ok = bool(c.get("portail")) and c.get("jusqu", "") >= date.today().isoformat()
    par = " ".join(f"{k}={v}" for k, v in (c.get("chambres") or {}).items())
    return (f"<div class=carte><h2>Clients d'aujourd'hui</h2><ul>{li or '<li>aucune arrivée</li>'}</ul></div>"
            f"<div class=carte><h2>🔑 Codes des portes</h2><p class={'ok' if ok else 'ko'}>{'✅ Codes enregistrés jusqu’au ' + e(c['jusqu'][8:] + '/' + c['jusqu'][5:7]) if ok else 'Codes à remplir'}</p>"
            f"<form method=post><input type=hidden name=codes value=1><label>Portail et porte du haut</label><input name=portail inputmode=numeric value=\"{e(c.get('portail', ''))}\">"
            f"<label>Toutes les chambres (même code)</label><input name=toutes inputmode=numeric value=\"{e(c.get('toutes', ''))}\">"
            f"<label>Ou un code par chambre (ex. 149=1234 155=5678)</label><input name=chambres value=\"{e(par)}\">"
            f"<label>Ces codes marchent jusqu'au</label><input name=jusqu type=date value=\"{e(c.get('jusqu', ''))}\"><button class=\"gros vert\">Enregistrer les codes</button></form></div>")

# ----- Envoi demande par Ivo (en dehors des heures normales) : une demande = une date d'arrivee, jusqu'a 3 h du matin -----
DEMANDES = {"2026-12-25"}   # Ivo, 25/12/2026 23 h 43 : SMS a tous les clients arrives aujourd'hui, codes ecrits dans la page
def _codes_client(x, nums):
    c = lire("codes.json", {}); return [(str(n), code_pour(c, x, n)) for n in nums]
def texte_court(x, nums):
    """Un seul petit SMS sans accents (160 signes) : dernier essai quand le grand SMS est refuse vers l'etranger."""
    es = S.langue(x["commentaire"], telephone(x["tel"])) == "es"; l = ", ".join(f"{n}: {c}V" for n, c in _codes_client(x, nums))
    return f"Hotel La Rocade. Habitacion {l}. El codigo abre portal, puerta y habitacion. Ayuda +33660898417" if es else f"Hotel La Rocade. Chambre {l}. Le code ouvre le portail, la porte et la chambre. Aide +33660898417"
def texte_long(x, nums, r):
    """Un seul message pour toutes les chambres du client (WhatsApp)."""
    es = S.langue(x["commentaire"], telephone(x["tel"])) == "es"; t = [m for _, m in messages(x, nums, r)]
    if len(nums) == 1: return t[0] + "\n\n" + infos(x)
    acces = {}
    for (n, c), m in zip(_codes_client(x, nums), t): acces.setdefault(next((l for l in m.split("\n") if l.startswith(("Después", "Après"))), ""), []).append((n, c))
    out = ["Hotel La Rocade – Pamiers", "Hola, bienvenidos. Sus habitaciones y sus códigos:" if es else "Bonjour, bienvenue. Vos chambres et vos codes :"] + [f"{'Habitación' if es else 'Chambre'} {n} : {c}V" for v in acces.values() for n, c in v]
    for a, v in acces.items():
        if v[0][1]: a = a.replace(v[0][1] + "V", "su código" if es else "votre code") if len(v) > 1 else a
        out += ["", ("Habitación " if es else "Chambre ") + ", ".join(n for n, _ in v) + " :", a]
    l0 = t[0].split("\n"); fin = l0[next((i for i, l in enumerate(l0) if l.startswith(("Después", "Après"))), len(l0)) + 1:]
    return "\n".join(out + [""] + fin) + "\n\n" + infos(x)
def cartes_etranger(r):
    """Clients au numero etranger : le telephone de l'hotel ne sait pas leur ecrire, Ivo envoie de son telephone en un appui."""
    from urllib.parse import quote
    e = html.escape; li = ""; m = datetime.now(); jours = [m.date()] + ([m.date() - timedelta(1)] if m.hour < 12 else [])
    for j in jours:
        for x, etat, detail, nums in clients(j):
            num = telephone(x["tel"])
            if etat == "non" or not num or num.startswith("+33"): continue
            if etat != "pret": li += f"<li><b>Chambre {e(', '.join(map(str, nums)))}</b> – {e(x['nom'])}<br>⚠️ {e(detail)}. Écrivez le code dans le commentaire (ex. 153 code 1234V), puis rouvrez cette page.</li>"; continue
            li += (f"<li><b>Chambre {e(', '.join(map(str, nums)))}</b> – {e(x['nom'])}<br><a class='gros vert' style='display:block;text-align:center;padding:18px;margin:10px 0;border-radius:10px;background:#157347;color:#fff;text-decoration:none' href='https://wa.me/{num[1:]}?text={quote(texte_long(x, nums, r))}'>Envoyer par WhatsApp</a>"
                   f"<a style='display:block;text-align:center;padding:18px;margin:10px 0;border-radius:10px;background:#1f3a5f;color:#fff;text-decoration:none' href='sms:{num}?body={quote(texte_court(x, nums))}'>Envoyer par SMS de mon téléphone</a></li>")
    return f"<div class=carte id=etranger><h2>Numéros étrangers : à envoyer de votre téléphone</h2><p>Le message est déjà écrit, dans la bonne langue. Appuyez sur un bouton, puis sur envoyer.</p><ul>{li}</ul></div>" if li else ""
def envoi_demande(jour, r):
    """Envoie ce qui n'est pas encore parti ; note l'etat par chambre, sans nom ni numero, dans demandes.json (lu par /sante)."""
    import app as A
    with VERROU:
        tout = lire("demandes.json", {}); d = tout.setdefault(jour, {"debut": datetime.now().astimezone().isoformat(timespec="seconds")}); env = lire("envoyes.json", {}); ch_ = {}
        for x, etat, detail, nums in clients(date.fromisoformat(jour)):
            num = telephone(x["tel"]); lang = S.langue(x["commentaire"], num); ecrits = codes_ecrits(x["commentaire"], nums)
            v = {"etat": etat, "detail": detail, "langue": lang, "numero": "+" + num[1:3] if num else "absent", "code_ecrit": sorted(ecrits), "forme": forme(x["commentaire"])}
            if etat == "pret":
                m = messages(x, nums, r); n = 0
                for c, t in m: n += _envoyer_un(env, c, num, t, r, A.envoyer_sms)
                if all((env.get(c) or {}).get("ok") for c, _ in m): n += _envoyer_un(env, f"{x['id']}-infos", num, infos(x), r, A.envoyer_sms)
                cles = [c for c, _ in m] + [f"{x['id']}-infos"]
                v["confies"] = sum(bool((env.get(c) or {}).get("ok")) for c in cles); v["prevus"] = len(cles); v["heures"] = sorted({(env.get(c) or {}).get("quand", "")[5:16] for c in cles})
                v["erreurs"] = sorted({re.sub(r"\d{4,}", "…", (env.get(c) or {}).get("erreur", ""))[:120] for c in cles} - {""})
                if n: d["envoyes"] = d.get("envoyes", 0) + n
                try:
                    dep = datetime.fromisoformat(d["debut"]).timestamp()
                    v["telephone"] = [str(q.get("status")) + (" " + str(q.get("failure_reason"))[:80] if q.get("failure_reason") else "") for q in A.etat_httpsms(r, num, 8) if datetime.fromisoformat(str(q["created_at"])[:19] + "+00:00").timestamp() >= dep - 60]
                    if num[:3] != "+33" and (v["erreurs"] or "failed" in " ".join(v["telephone"])) and not (env.get(f"{x['id']}-court") or {}).get("quand"):
                        _envoyer_un(env, f"{x['id']}-court", num, texte_court(x, nums), r, A.envoyer_sms)   # une seule fois
                    if env.get(f"{x['id']}-court"): v["court"] = env[f"{x['id']}-court"].get("quand", "")[5:16]
                except Exception as e: v["telephone"] = [f"illisible ({type(e).__name__})"]
            ch_["-".join(map(str, nums)) or "?" + str(len(ch_))] = v
        d.update(chambres=ch_, vu=datetime.now().strftime("%d/%m %H:%M:%S")); ecrire("demandes.json", tout)
# ----- Client qui arrive AVANT sa date, la nuit (panne sur la route ; Ivo, 02/01/2027) -----
# La chambre est a lui tout de suite et sa reservation finit a midi. SMS envoye des que le robot a lu le code. Jamais si quelqu'un dort dans la chambre.
ANTICIPEES = [{"ref": "6517576473", "chambre": 151, "fin": "2027-01-02"}]
def texte_anticipe(nom, chambre, code, fin, wifi, source, lang):
    j = date.fromisoformat(fin); es = lang == "es"
    jf = (["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"] if es else ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]); k = j.weekday()
    t = S.texte_sms("", chambre, code, wifi, source, code, lang)   # « Madame, Monsieur » : c'est une autre personne que le nom de la reservation qui appelle
    if es: return t.replace("Salida antes de las 12:00.", f"Su habitación está disponible desde ahora y su reserva termina HOY {jf[k]} {j:%d/%m} a las 12:00. Para quedarse de {jf[k]} a {jf[(k + 1) % 7]}, hay que hacer otra reserva: +33 6 60 89 84 17.")
    return t.replace("Départ avant 12 h.", f"Votre chambre est disponible dès maintenant et votre réservation se termine AUJOURD'HUI {jf[k]} {j:%d/%m} à 12 h. Pour rester de {jf[k]} à {jf[(k + 1) % 7]}, il faut faire une autre réservation : 06 60 89 84 17.")
def anticipees(r, maint=None):
    import app as A, chambres as C
    maint = maint or datetime.now(); etat = lire("anticipees.json", {})
    for a in ANTICIPEES:
        k = a["ref"]; n = a["chambre"]
        if maint.date().isoformat() != a["fin"] or maint.hour >= 11 or etat.get(k, {}).get("fini"): continue
        def note(t, **p): etat[k] = dict({"chambre": n, "etat": t, "quand": maint.strftime("%d/%m %H:%M")}, **p); ecrire("anticipees.json", etat)
        x = next((y for y in lire("arrivees.json", {}).get("resas", []) if y["id"] == k), None)
        num = telephone(x["tel"]) if x else ""
        if not num: note("réservation ou téléphone absent"); continue
        if any(m == n and i < a["fin"] <= o for m, i, o in C.lire(C.chemin("occupation.json"), [])): note("chambre déjà occupée cette nuit : rien envoyé"); continue
        c = lire("codes-robot.json", {}).get(str(n)) or {}
        if not c or _min(c["lu"]) > FRAIS or c["jusqu"] < a["fin"]: note("attend le code lu par le robot"); continue
        with VERROU:
            env = lire("envoyes.json", {}); lang = S.langue(x["commentaire"], num)
            ok = _envoyer_un(env, f"{k}-{n}", num, texte_anticipe(x["nom"], n, c["code"], a["fin"], r.get("wifi_code", ""), x["source"], lang), r, A.envoyer_sms)
            if (env.get(f"{k}-{n}") or {}).get("ok"): _envoyer_un(env, f"{k}-infos", num, infos(x), r, A.envoyer_sms)
            e = env.get(f"{k}-{n}") or {}; note("SMS confié au téléphone" if e.get("ok") else "SMS pas parti : " + re.sub(r"\d{4,}", "…", e.get("erreur", ""))[:80], fini=bool(e.get("ok") or e.get("incertain") or e.get("essais", 0) >= 3))
def boucle_demandes(reglages):
    tour = 0
    while True:
        try: anticipees(reglages())
        except Exception as e: print("arrivee anticipee :", type(e).__name__, e, flush=True)
        try: tour % 2 or releve_codes(reglages())
        except Exception as e: print("codes par e-mail :", type(e).__name__, flush=True)
        tour += 1
        try: alerte_sans_tel(reglages())
        except Exception as e: print("alerte sans telephone :", type(e).__name__, flush=True)
        try:
            m = datetime.now()
            for j in DEMANDES:
                if m.date().isoformat() == j or (m - timedelta(hours=3)).date().isoformat() == j: envoi_demande(j, reglages())
        except Exception as e: print("sms demandes :", type(e).__name__, e, flush=True)
        time.sleep(45)
