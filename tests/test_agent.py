import sys
from pathlib import Path

import pandas as pd
import pytest
from docx import Document

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from agent import Agent, nombres_inventes  # noqa: E402
from outils import Outils, _wilson  # noqa: E402
from rapport import produire  # noqa: E402
from simuler import simuler  # noqa: E402

RACINE = Path(__file__).parents[1]
CIBLES = pd.read_csv(RACINE / "donnees/cibles.csv")


@pytest.fixture
def outils():
    return Outils(simuler(), CIBLES)


def appel(nom, **arguments):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nom, "arguments": arguments}}]}


def texte(t):
    return {"role": "assistant", "content": t}


class Scenario:
    """Remplace le modèle de langage par une suite de réponses connues."""
    def __init__(self, *reponses):
        self.reponses, self.recus = list(reponses), []

    def __call__(self, messages, outils):
        self.recus.append(list(messages))
        return self.reponses.pop(0) if len(self.reponses) > 1 else self.reponses[0]


def test_erreurs_volontaires_retrouvees(outils):
    q = outils.controler_qualite()
    assert q["doublons"] == 6 and q["fiches_recues"] == 426
    assert q["entretiens_courts_par_enqueteur"] == {"E04": 12}
    assert q["fiches_retenues"] + q["fiches_exclues"] == 426


def test_calcul_a_la_main():
    d = simuler().drop_duplicates("_uuid").head(20).assign(consentement="oui", age=30)
    d["end"] = d.start + pd.Timedelta(minutes=30)
    d["acces_eau"] = ["oui"] * 15 + ["non"] * 5
    m = Outils(d, CIBLES).calculer_indicateurs()["acces_eau"]
    assert m["valeur"] == 75.0 and m["effectif"] == 20 and m["statut"] == "non concluant" and m["progres"] == 23.0


def test_intervalle_wilson():
    assert _wilson(15, 20) == (53.1, 88.8)


def test_colonne_absente():
    with pytest.raises(ValueError, match="acces_eau"):
        Outils(simuler().drop(columns="acces_eau"), CIBLES)


def test_agent_suit_le_modele(outils):
    n = outils.controler_qualite()["fiches_retenues"]
    a = Agent(outils, Scenario(appel("controler_qualite"), appel("calculer_indicateurs"),
                               appel("desagreger", indicateur="acces_eau", dimension="region"), texte(f"{n} fiches ont été retenues.")))
    c, av = a.travailler()
    assert c == f"{n} fiches ont été retenues." and not av
    assert [e["outil"] for e in a.journal[:3]] == ["controler_qualite", "calculer_indicateurs", "desagreger"]


def test_nombre_invente_corrige(outils):
    s = Scenario(appel("controler_qualite"), texte("Il y a 987 fiches."), texte("Il y a 426 fiches."))
    c, av = Agent(outils, s).travailler()
    assert c == "Il y a 426 fiches." and not av
    assert "987" in s.recus[-1][-1]["content"]


def test_nombre_invente_repete_est_rejete(outils):
    c, av = Agent(outils, Scenario(appel("controler_qualite"), texte("Il y a 987 fiches."))).travailler()
    assert c is None and av


def test_refuse_de_rediger_sans_analyse(outils):
    c, _ = Agent(outils, Scenario(texte("Tout va bien."))).travailler()
    assert c is None


def test_outil_interdit_ou_mal_appele(outils):
    s = Scenario(appel("supprimer_donnees"), appel("desagreger", indicateur="acces_eau", dimension="_uuid"),
                 appel("controler_qualite"), texte("426 fiches reçues."))
    a = Agent(outils, s)
    assert a.travailler()[0] == "426 fiches reçues."
    assert "Outil inconnu" in s.recus[1][-1]["content"] and "non autorisée" in s.recus[2][-1]["content"]


def test_boucle_infinie_arretee(outils):
    s = Scenario(appel("controler_qualite"))
    assert Agent(outils, s, etapes_max=5).travailler()[0] is None
    assert len(s.recus) == 5


def test_detection_des_nombres():
    j = [{"resultat": {"valeur": 77.5}}]
    assert nombres_inventes("77,5 % (intervalle à 95 %)", j) == [] and nombres_inventes("78 %", j) == [78.0]


def test_rapport_word(tmp_path):
    a, _, _ = produire(RACINE / "donnees/export_kobo_demo.csv", RACINE / "donnees/cibles.csv", tmp_path)
    d = Document(tmp_path / "rapport.docx")
    synthese = d.paragraphs[2].text
    assert not nombres_inventes(synthese, a.journal)
    assert len(d.tables) >= 3 and len(d.inline_shapes) == 1
