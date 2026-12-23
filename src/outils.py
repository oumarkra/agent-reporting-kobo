"""Outils de calcul mis à la disposition de l'agent. L'agent choisit, les outils calculent."""
import math

import pandas as pd

AGE = (15, 110)
DUREE_MIN = 10
EFFECTIF_MIN = 30


def _wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    centre, marge = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * (centre - marge), 1), round(100 * (centre + marge), 1)


class Outils:
    def __init__(self, donnees: pd.DataFrame, cibles: pd.DataFrame):
        manquantes = {"_uuid", "start", "end", "consentement", "age", *cibles.indicateur} - set(donnees.columns)
        if manquantes:
            raise ValueError("Colonnes absentes de l'export : " + ", ".join(sorted(manquantes)))
        self.brut, self.cibles = donnees, cibles.set_index("indicateur")
        d = donnees.copy()
        d["duree"] = (pd.to_datetime(d.end) - pd.to_datetime(d.start)).dt.total_seconds() / 60
        self._motifs = {
            "doublons": d.duplicated("_uuid"), "sans_consentement": d.consentement != "oui",
            "age_impossible": ~d.age.between(*AGE), "entretien_trop_court": d.duree < DUREE_MIN}
        self._exclu = pd.concat(self._motifs, axis=1).any(axis=1)
        self.propre = d[~self._exclu]
        self._complet = d

    def controler_qualite(self):
        """Compte les anomalies et repère les enquêteurs concernés."""
        courts = self._complet[self._motifs["entretien_trop_court"] & ~self._motifs["doublons"]]
        res = {"fiches_recues": len(self.brut), "fiches_retenues": len(self.propre), "fiches_exclues": int(self._exclu.sum()),
               **{k: int(v.sum()) for k, v in self._motifs.items()}}
        if "enqueteur" in courts and len(courts):
            res["entretiens_courts_par_enqueteur"] = {str(k): int(v) for k, v in courts.enqueteur.value_counts().items()}
        return res

    def _mesurer(self, d, indicateur):
        s = d[indicateur].dropna()
        n, k = len(s), int((s == "oui").sum())
        if n == 0:
            return {"effectif": 0}
        bas, haut = _wilson(k, n)
        return {"valeur": round(100 * k / n, 1), "effectif": n, "intervalle_bas": bas, "intervalle_haut": haut}

    def calculer_indicateurs(self):
        """Valeur de chaque indicateur, intervalle de confiance à 95 % et comparaison à la cible."""
        res = {}
        for i, c in self.cibles.iterrows():
            m = self._mesurer(self.propre, i)
            if m["effectif"]:
                statut = ("atteinte" if m["intervalle_bas"] >= c.cible else
                          "non atteinte" if m["intervalle_haut"] < c.cible else "non concluant")
                m.update(reference=float(c.reference), cible=float(c.cible), statut=statut,
                         progres=round(m["valeur"] - float(c.reference), 1))
            res[i] = m
        return res

    def desagreger(self, indicateur: str, dimension: str):
        """Valeur d'un indicateur par groupe (région, sexe...)."""
        if indicateur not in self.cibles.index:
            raise ValueError(f"Indicateur inconnu : {indicateur}")
        if dimension not in ("region", "sexe") or dimension not in self.propre:
            raise ValueError(f"Dimension non autorisée : {dimension}")
        res = {str(g): self._mesurer(d, indicateur) for g, d in self.propre.groupby(dimension)}
        petits = [g for g, m in res.items() if m["effectif"] < EFFECTIF_MIN]
        return {"groupes": res, **({"groupes_trop_petits": petits} if petits else {})}

    def descriptions(self):
        """Description des outils au format attendu par les modèles de langage."""
        ind = {"type": "string", "enum": list(self.cibles.index)}
        dim = {"type": "string", "enum": ["region", "sexe"]}

        def f(nom, texte, champs=None):
            return {"type": "function", "function": {"name": nom, "description": texte, "parameters": {
                "type": "object", "properties": champs or {}, "required": list(champs or {})}}}
        return [f("controler_qualite", "Compte les anomalies dans les données collectées."),
                f("calculer_indicateurs", "Calcule tous les indicateurs et les compare aux cibles."),
                f("desagreger", "Calcule un indicateur par région ou par sexe.", {"indicateur": ind, "dimension": dim})]
