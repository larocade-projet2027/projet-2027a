# Projet 2027 - Le Coeur envoie lui-meme un PDF a la Brother, sans ordinateur (demande d'Ivo, 26/12/2026).
# ENDORMI tant que /data/impressions/directe.json n'existe pas. Exemple (adresses PRIVEES de l'hotel, jamais dans ce depot) :
#   {"DESKTOP-K6P91AR": {"ip": "192.168.1.x", "socks": "tailscale:1055"}}      (« socks » seulement si la liaison passe par Tailscale)
# Il faut d'abord une liaison protegee Coeur <-> hotel (VPN de la Livebox Pro, ou Tailscale). JAMAIS d'imprimante ouverte sur internet :
# une adresse publique est refusee.
# Les 4 imprimantes sans ordinateur de La Rocade (impressions.DIRECTES) se declarent pareil ; celles a tickets avec "type": "ticket" (ESC/POS) :
#   {"ROCADE-TICKETS-BAR": {"ip": "192.168.1.y", "type": "ticket"}}
# Jamais deux fois : seulement si l'ordinateur est absent depuis 10 min ET si le document est arrive apres son dernier passage ;
# le document est reserve AVANT l'envoi. Une coupure pendant l'envoi = « a verifier », jamais renvoye tout seul.
import ipaddress, os, secrets, socket, threading, time
import impressions as I

CONF = os.path.join(I.DOSSIER, "directe.json")
ABSENT = 600
TOUR = threading.Lock()


def ticket(texte):
    """Texte -> ticket pour imprimante ESC/POS (80 mm), papier coupe a la fin. Une ligne qui commence par « # » sort en gros."""
    out = b"\x1b@\x1bt\x13"  # remise a zero, page de code 858 (accents et euro)
    for l in texte.splitlines():
        gros = l.startswith("#"); l = "".join(c for c in l.lstrip("# ") if c.isprintable())
        out += (b"\x1d!\x11" if gros else b"\x1d!\x00") + l.encode("cp858", "replace") + b"\n"
    return out + b"\x1d!\x00\n\n\n\x1dVB\x00"


def ajouter_ticket(poste, nom, texte):
    """Met un ticket dans la file et l'imprime tout de suite (sans attendre le passage des 2 minutes)."""
    if (I.lire(CONF, {}).get(poste) or {}).get("type") != "ticket": return None
    jid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + "-1"
    with I.VERROU:
        os.makedirs(I.DOSSIER, exist_ok=True)
        with open(os.path.join(I.DOSSIER, jid + ".pdf"), "wb") as h: h.write(ticket(texte))
        I.ecrire(os.path.join(I.DOSSIER, "travaux.json"), (I.travaux() + [{"id": jid, "lot": jid[:-2], "nom": nom[:100], "sha": "", "copies": 1, "etat": "a_imprimer",
                 "recu": time.time(), "de": "coeur", "objet": "", "poste": poste, "info": "", "annonce": True}])[-500:])
    threading.Thread(target=tour, daemon=True).start()
    return jid


def connecter(c):
    ip = ipaddress.ip_address(c["ip"])
    if not ip.is_private or ip.is_loopback and not c.get("essai"): raise ValueError("adresse privée obligatoire")
    port = int(c.get("port", 9100))
    if not c.get("socks"): return socket.create_connection((str(ip), port), 20)
    h, p = c["socks"].rsplit(":", 1); s = socket.create_connection((h, int(p)), 20)
    def lire(n):
        b = b""
        while len(b) < n:
            x = s.recv(n - len(b))
            if not x: raise OSError("liaison coupée")
            b += x
        return b
    try:
        s.sendall(b"\x05\x01\x00")
        if lire(2) != b"\x05\x00": raise OSError("liaison refusée")
        s.sendall(b"\x05\x01\x00\x01" + ip.packed + port.to_bytes(2, "big"))
        r = lire(4)
        if r[1]: raise OSError("imprimante pas joignable")
        lire({1: 4, 4: 16}.get(r[3]) or lire(1)[0]); lire(2)
        return s
    except Exception: s.close(); raise


def dernier_passage(poste):
    if poste in I.DIRECTES: return 0  # aucun ordinateur derriere
    if poste == I.PAMIERS: return __import__("facturation115").CONTACT[0]
    return (I.postes().get(poste) or {}).get("vu") or 0


def _noter(jid, etat, info):
    with I.VERROU:
        tr = I.travaux()
        for t in tr:
            if t["id"] == jid: t.update(etat=etat, info=info, maj=time.time())
        I.ecrire(os.path.join(I.DOSSIER, "travaux.json"), tr)


def tour():
    with TOUR: return _tour()


def _tour():
    conf = I.lire(CONF, {}); faits = 0
    for t in I.travaux() if conf else []:
        poste = I.poste_de(t); c = conf.get(poste); vu = dernier_passage(poste)
        if t["etat"] == "envoi_direct" and time.time() - t.get("maj", 0) > 900:
            _noter(t["id"], "erreur", "envoi direct interrompu : vérifiez si la feuille est sortie avant de renvoyer"); continue
        if not c or t["etat"] != "a_imprimer" or time.time() - vu < ABSENT or t["recu"] <= vu: continue
        b = I.pdf(t["id"], poste)
        if not b: continue
        if b.startswith(b"%PDF") == (c.get("type") == "ticket"): _noter(t["id"], "erreur", "ce document n'est pas fait pour cette imprimante"); continue
        try: s = connecter(c)
        except Exception as x: _noter(t["id"], "a_imprimer", f"imprimante pas joignable sans ordinateur ({type(x).__name__})"); continue
        with s:
            with I.VERROU:  # l'ordinateur est peut-etre revenu entre-temps
                if dernier_passage(poste) != vu: continue
                _noter(t["id"], "envoi_direct", "")
            try:
                s.settimeout(120)
                for _ in range(max(1, min(5, t["copies"]))): s.sendall(b)
                s.shutdown(socket.SHUT_WR)
            except Exception as x:
                _noter(t["id"], "erreur", f"envoi direct interrompu ({type(x).__name__}) : vérifiez si la feuille est sortie avant de renvoyer"); continue
        _noter(t["id"], "imprime", "IMPRIME : envoyé par le Cœur, sans ordinateur"); faits += 1
    return faits
