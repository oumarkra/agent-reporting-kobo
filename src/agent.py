"""Agent : il choisit les analyses à lancer, observe les résultats, puis rédige un commentaire vérifié."""
import json
import re
import urllib.request

AUTORISES = {"controler_qualite", "calculer_indicateurs", "desagreger"}
MISSION = """Tu es analyste en suivi-évaluation. Utilise les outils pour analyser l'enquête.
Commence par la qualité des données, puis calcule les indicateurs, puis désagrège ceux qui n'atteignent pas leur cible.
Quand tu as assez d'éléments, rédige en français un commentaire de 120 à 200 mots : résultats, écarts entre groupes, points de vigilance.
Utilise uniquement les nombres renvoyés par les outils, sans en calculer d'autres. N'invente aucune cause."""


def ollama(modele, adresse="http://localhost:11434"):
    """Modèle local : les données de l'enquête ne quittent pas l'ordinateur."""
    def appeler(messages, outils):
        corps = {"model": modele, "stream": False, "messages": messages, "tools": outils, "options": {"temperature": 0}}
        r = urllib.request.Request(adresse + "/api/chat", json.dumps(corps).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=300) as rep:
            return json.load(rep)["message"]
    return appeler


def _nombres(texte):
    return {round(float(x.replace(",", ".")), 1) for x in re.findall(r"\d+(?:[.,]\d+)?", texte)}


def nombres_inventes(texte, journal):
    """Nombres du commentaire qui ne figurent dans aucun résultat d'outil. « 95 % » désigne l'intervalle de confiance."""
    connus = _nombres(json.dumps([e["resultat"] for e in journal], ensure_ascii=False)) | {95.0}
    return sorted(_nombres(texte) - connus)


class Agent:
    def __init__(self, outils, modele=None, etapes_max=12):
        self.outils, self.modele, self.etapes_max, self.journal = outils, modele, etapes_max, []

    def _executer(self, nom, arguments):
        cle = (nom, json.dumps(arguments, sort_keys=True))
        for e in self.journal:
            if (e["outil"], json.dumps(e["arguments"], sort_keys=True)) == cle:
                return e["resultat"]
        try:
            if nom not in AUTORISES:
                raise ValueError(f"Outil inconnu : {nom}")
            resultat = getattr(self.outils, nom)(**arguments)
        except (TypeError, ValueError) as err:
            return {"erreur": str(err)}
        self.journal.append({"outil": nom, "arguments": arguments, "resultat": resultat})
        return resultat

    def _completer(self):
        """Analyses obligatoires : elles sont lancées même si le modèle les a oubliées."""
        self._executer("controler_qualite", {})
        for i, m in self._executer("calculer_indicateurs", {}).items():
            if m.get("statut") in ("non atteinte", "non concluant"):
                for dim in ("region", "sexe"):
                    self._executer("desagreger", {"indicateur": i, "dimension": dim})

    def travailler(self):
        """Renvoie (commentaire ou None, avertissements)."""
        commentaire, avertissements = None, []
        if self.modele:
            messages = [{"role": "system", "content": MISSION}, {"role": "user", "content": "Analyse cette enquête."}]
            corrections = 0
            for _ in range(self.etapes_max):
                m = self.modele(messages, self.outils.descriptions())
                messages.append(m)
                appels = m.get("tool_calls") or []
                for a in appels:
                    f = a["function"]
                    r = self._executer(f["name"], f.get("arguments") or {})
                    messages.append({"role": "tool", "tool_name": f["name"], "content": json.dumps(r, ensure_ascii=False)})
                if appels:
                    continue
                texte = (m.get("content") or "").strip()
                faux = nombres_inventes(texte, self.journal)
                if texte and self.journal and not faux:
                    commentaire = texte
                    break
                corrections += 1
                if corrections > 2:
                    break
                messages.append({"role": "user", "content": (
                    f"Ces nombres ne viennent d'aucun outil : {faux}. Corrige le commentaire." if faux
                    else "Lance d'abord les analyses avec les outils, puis rédige le commentaire.")})
            if commentaire is None:
                avertissements.append("Le commentaire du modèle n'a pas passé le contrôle : texte standard utilisé.")
        self._completer()
        return commentaire, avertissements

    def resultat(self, nom, **arguments):
        return next((e["resultat"] for e in self.journal if e["outil"] == nom and e["arguments"] == arguments), None)
