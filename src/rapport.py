"""Produit le rapport Word à partir des résultats de l'agent."""
import argparse
import io
import json
from pathlib import Path

import matplotlib
import pandas as pd
from docx import Document
from docx.shared import Cm

from agent import Agent, ollama
from outils import Outils

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def fr(x):
    return f"{x:.1f}".replace(".", ",").replace(",0", "")


def commentaire_standard(agent, libelles):
    ind, q = agent.resultat("calculer_indicateurs"), agent.resultat("controler_qualite")
    phrases = [f"L'analyse porte sur {q['fiches_retenues']} fiches retenues sur {q['fiches_recues']} reçues."]
    mots = {"atteinte": "la cible est atteinte", "non atteinte": "la cible n'est pas atteinte",
            "non concluant": "l'échantillon ne permet pas de trancher"}
    for i, m in ind.items():
        if not m["effectif"]:
            phrases.append(f"{libelles[i]} : aucune donnée exploitable.")
            continue
        phrases.append(f"{libelles[i]} : {fr(m['valeur'])} % pour une cible de {fr(m['cible'])} %, {mots[m['statut']]}.")
        g = (agent.resultat("desagreger", indicateur=i, dimension="region") or {}).get("groupes", {})
        g = {k: v for k, v in g.items() if v["effectif"]}
        if len(g) > 1:
            bas, haut = min(g, key=lambda k: g[k]["valeur"]), max(g, key=lambda k: g[k]["valeur"])
            if g[bas]["intervalle_haut"] < g[haut]["intervalle_bas"]:
                phrases.append(f"L'écart entre {bas} ({fr(g[bas]['valeur'])} %) et {haut} ({fr(g[haut]['valeur'])} %) est net.")
    return " ".join(phrases)


def graphique(ind, libelles):
    ind = {i: m for i, m in ind.items() if m["effectif"]}
    fig, ax = plt.subplots(figsize=(7.5, 0.75 * len(ind) + 1.2))
    for y, (i, m) in enumerate(reversed(ind.items())):
        ax.plot([m["reference"], m["valeur"]], [y, y], color="#b8c4d0", lw=5, solid_capstyle="round", zorder=1)
        ax.plot([m["intervalle_bas"], m["intervalle_haut"]], [y, y], color="#1f5fa8", lw=1.5, zorder=2)
        for x, marque, coul, nom in ((m["reference"], "o", "#8a97a5", "Référence"), (m["valeur"], "o", "#1f5fa8", "Valeur actuelle"),
                                     (m["cible"], "D", "#e08a1e", "Cible")):
            ax.scatter(x, y, marker=marque, color=coul, s=55, zorder=3, label=nom if y == 0 else None)
    ax.set_yticks(range(len(ind)), [libelles[i] for i in reversed(ind)])
    ax.set_xlim(0, 100)
    ax.set_xlabel("Pourcentage (trait fin : intervalle de confiance à 95 %)")
    ax.legend(ncol=3, frameon=False, loc="lower center", bbox_to_anchor=(0.3, 1.0))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    b = io.BytesIO()
    fig.savefig(b, dpi=170)
    plt.close(fig)
    b.seek(0)
    return b


def _tableau(doc, entetes, lignes, premiere=6.0, largeur=17.0):
    t = doc.add_table(1, len(entetes), style="Light Grid Accent 1")
    t.autofit = False
    for c, e in zip(t.rows[0].cells, entetes):
        c.text = e
    for l in lignes:
        for c, v in zip(t.add_row().cells, l):
            c.text = str(v)
    autres = (largeur - premiere) / (len(entetes) - 1)
    for i, col in enumerate(t.columns):
        col.width = Cm(premiere if i == 0 else autres)
        for c in col.cells:
            c.width = col.width
    for ligne in t.rows[:-1]:  # garde le tableau sur une seule page
        for c in ligne.cells:
            c.paragraphs[0].paragraph_format.keep_with_next = True
    doc.add_paragraph()


def ecrire(agent, commentaire, avertissements, libelles, chemin):
    q, ind = agent.resultat("controler_qualite"), agent.resultat("calculer_indicateurs")
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2)
    doc.add_heading("Rapport de suivi", 0)
    doc.add_heading("1. Synthèse", 1)
    doc.add_paragraph(commentaire or commentaire_standard(agent, libelles))
    for a in avertissements:
        doc.add_paragraph(a, style="Intense Quote")
    doc.add_heading("2. Indicateurs", 1)
    _tableau(doc, ["Indicateur", "Référence", "Valeur", "Intervalle à 95 %", "Cible", "Statut", "Effectif"],
             [[libelles[i], fr(m["reference"]), fr(m["valeur"]), f"{fr(m['intervalle_bas'])} à {fr(m['intervalle_haut'])}",
               fr(m["cible"]), m["statut"], m["effectif"]] for i, m in ind.items() if m["effectif"]], premiere=4.4)
    doc.add_picture(graphique(ind, libelles), width=Cm(17))
    doc.add_heading("3. Résultats par groupe", 1)
    for e in agent.journal:
        if e["outil"] == "desagreger":
            a = e["arguments"]
            doc.add_paragraph(f"{libelles[a['indicateur']]}, par {'région' if a['dimension'] == 'region' else 'sexe'}", style="Heading 3")
            _tableau(doc, ["Groupe", "Valeur", "Intervalle à 95 %", "Effectif"],
                     [[g, fr(m["valeur"]), f"{fr(m['intervalle_bas'])} à {fr(m['intervalle_haut'])}", m["effectif"]]
                      for g, m in e["resultat"]["groupes"].items() if m["effectif"]])
    doc.add_heading("4. Qualité des données", 1)
    noms = {"fiches_recues": "Fiches reçues", "fiches_exclues": "Fiches exclues", "fiches_retenues": "Fiches retenues",
            "doublons": "Doublons", "sans_consentement": "Sans consentement", "age_impossible": "Âge impossible",
            "entretien_trop_court": "Entretiens trop courts"}
    _tableau(doc, ["Contrôle", "Nombre"], [[n, q[k]] for k, n in noms.items()])
    doc.add_paragraph("Une même fiche peut cumuler plusieurs anomalies.")
    for e, n in q.get("entretiens_courts_par_enqueteur", {}).items():
        doc.add_paragraph(f"Enquêteur {e} : {n} entretien(s) trop court(s), à vérifier.", style="List Bullet")
    doc.save(chemin)


def produire(export, cibles, sortie, modele=None):
    lire = pd.read_excel if str(export).lower().endswith("xlsx") else pd.read_csv
    c = pd.read_csv(cibles)
    agent = Agent(Outils(lire(export), c), modele)
    commentaire, avertissements = agent.travailler()
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    ecrire(agent, commentaire, avertissements, c.set_index("indicateur").libelle.to_dict(), sortie / "rapport.docx")
    (sortie / "journal_agent.json").write_text(json.dumps(agent.journal, indent=2, ensure_ascii=False), encoding="utf-8")
    return agent, commentaire, avertissements


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("export", help="export Kobo, CSV ou Excel")
    p.add_argument("--cibles", default="donnees/cibles.csv")
    p.add_argument("--sortie", default="resultats")
    p.add_argument("--modele", help="modèle Ollama compatible avec les outils ; sans cette option, plan d'analyse fixe")
    a = p.parse_args()
    ag, c, av = produire(a.export, a.cibles, a.sortie, ollama(a.modele) if a.modele else None)
    print(f"{len(ag.journal)} analyses lancées. Rapport : {Path(a.sortie) / 'rapport.docx'}")
    for x in av:
        print("Attention :", x)
