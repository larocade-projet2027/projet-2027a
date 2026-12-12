"""Lecture des cases cochees du bloc « Restauration » des fiches du 115 (regle d'Ivo 12/12/2026).

Les fiches du 115 sont des PDF ou la croix de la case est DESSINEE (traits en diagonale) ou ecrite avec
un caractere special (x, ☒, Wingdings...), pas un champ de formulaire. On repere donc :
  1. la ligne qui contient « Sans Petit dejeuner / Avec Petit dejeuner / Pension Complete » (position du texte),
  2. les traits en diagonale et les caracteres isoles dessines sur cette ligne,
  3. a quelle etiquette ils appartiennent (la plus proche a gauche).
Resultat : "sans_pdj", "avec_pdj", "pension_complete" ou "" (rien de sur) + un petit diagnostic.
"""
import io, re

ETIQUETTES = (("sans_pdj", r"sans"), ("avec_pdj", r"avec"), ("pension_complete", r"pension"))
MOTS_LABEL = re.compile(r"^(sans|avec|petit|d[ée]jeuner|pension|compl[eè]te|demi|restauration)$", re.I)


def _mul(a, b):  # matrices PDF [a b c d e f]
    return [a[0]*b[0] + a[1]*b[2], a[0]*b[1] + a[1]*b[3], a[2]*b[0] + a[3]*b[2], a[2]*b[1] + a[3]*b[3],
            a[4]*b[0] + a[5]*b[2] + b[4], a[4]*b[1] + a[5]*b[3] + b[5]]


def _pt(m, x, y): return (m[0]*x + m[2]*y + m[4], m[1]*x + m[3]*y + m[5])


def _segments(ops_source, ressources, ctm0, out, profondeur=0):
    """Traits dessines (en coordonnees de la page). Suit cm, q/Q et les Form XObjects."""
    from pypdf.generic import ContentStream
    try: cs = ContentStream(ops_source, None)
    except Exception: return
    pile, ctm, chemin, cur, depart = [], list(ctm0), [], None, None
    for operandes, op in cs.operations:
        try:
            if op == b"q": pile.append(list(ctm))
            elif op == b"Q": ctm = pile.pop() if pile else list(ctm0)
            elif op == b"cm": ctm = _mul([float(v) for v in operandes], ctm)
            elif op == b"m":
                cur = depart = _pt(ctm, float(operandes[0]), float(operandes[1]))
            elif op in (b"l", b"c", b"v", b"y"):
                fin = _pt(ctm, float(operandes[-2]), float(operandes[-1]))
                if cur: chemin.append((cur, fin))
                cur = fin
            elif op == b"h":
                if cur and depart: chemin.append((cur, depart))
                cur = depart
            elif op == b"re":
                chemin.append(("re",) + tuple(float(v) for v in operandes))
            elif op in (b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"):
                out.extend(s for s in chemin if s[0] != "re"); chemin = []; cur = None
            elif op == b"n": chemin = []; cur = None
            elif op == b"Do" and ressources is not None and profondeur < 4:
                xo = ressources.get("/XObject", {}).get_object().get(operandes[0])
                xo = xo.get_object() if xo is not None else None
                if xo is not None and xo.get("/Subtype") == "/Form":
                    mat = [float(v) for v in xo.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                    res = xo.get("/Resources"); res = res.get_object() if res is not None else ressources
                    _segments(xo, res, _mul(mat, ctm), out, profondeur + 1)
        except Exception:
            continue


def lire_cases(pdf_bytes):
    from pypdf import PdfReader
    try: rd = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as x: return {"choix": "", "diag": f"PDF illisible : {x}"}
    for page in rd.pages[:2]:
        morceaux = []
        def vis(t, cm, tm, *_):
            if t and t.strip():
                x, y = _pt(cm, tm[4], tm[5])
                morceaux.append((x, y, t))
        try: page.extract_text(visitor_text=vis)
        except Exception: continue
        # 1. la ligne des etiquettes (meme hauteur a 4 points pres)
        lignes = {}
        for x, y, t in morceaux: lignes.setdefault(round(y / 4), []).append((x, y, t))
        rang = None
        for k, l in lignes.items():
            texte = " ".join(t for _, _, t in sorted(l))
            if re.search(r"avec\s*petit", texte, re.I) and re.search(r"pension", texte, re.I): rang = sorted(l); break
        if not rang: continue
        y0 = sum(y for _, y, _ in rang) / len(rang)
        pos = []
        for cle, motif in ETIQUETTES:
            xs = [x for x, _, t in rang if re.search(motif, t, re.I)]
            if xs: pos.append((min(xs), cle))
        pos.sort()
        if len(pos) < 2: continue
        def case_de(x):
            c = ""
            for px, cle in pos:
                if x >= px - 2: c = cle
            return c
        votes, diag = {}, []
        # 2a. caracteres isoles sur la ligne (x, X, ☒, Wingdings...) qui ne sont pas des mots d'etiquette
        for x, y, t in morceaux:
            if abs(y - y0) > 6: continue
            for mot in re.split(r"\s+", t.strip()):
                if mot and not MOTS_LABEL.match(mot) and len(mot) <= 2:
                    c = case_de(x)
                    if c: votes[c] = votes.get(c, 0) + 3; diag.append(f"signe '{mot}' sur {c}")
        # 2b. traits en diagonale dessines sur la ligne
        segs = []
        try:
            res = page.get("/Resources"); res = res.get_object() if res is not None else None
            _segments(page.get_contents(), res, [1, 0, 0, 1, 0, 0], segs)
        except Exception as x: diag.append(f"traits illisibles : {x}")
        for (x1, y1), (x2, y2) in segs:
            dx, dy = abs(x2 - x1), abs(y2 - y1)
            if dx < 1.5 or dy < 1.5 or dx > 30 or dy > 30: continue
            xm, ym = (x1 + x2) / 2, (y1 + y2) / 2
            if not (y0 - 10 <= ym <= y0 + 22): continue
            c = case_de(xm)
            if c: votes[c] = votes.get(c, 0) + 1
        if votes: diag.append("traits/signes par case : " + ", ".join(f"{k}={v}" for k, v in sorted(votes.items())))
        else: diag.append("aucune croix trouvée sur la ligne Restauration")
        if not votes: return {"choix": "", "diag": " ; ".join(diag)}
        meilleur = max(votes, key=votes.get)
        autres = sorted(v for k, v in votes.items() if k != meilleur)
        sur = not autres or votes[meilleur] >= 2 * autres[-1]
        return {"choix": meilleur if sur else "", "diag": " ; ".join(diag) + ("" if sur else " ; DOUTE : plusieurs cases")}
    return {"choix": "", "diag": "ligne « Restauration » introuvable"}


NOMS = {"sans_pdj": "Sans petit déjeuner", "avec_pdj": "Avec petit déjeuner", "pension_complete": "Pension complète"}
