"""Crée un export Kobo fictif, avec des erreurs volontaires, pour la démonstration."""
import numpy as np
import pandas as pd


def simuler(n=420, graine=11):
    r = np.random.default_rng(graine)
    region = r.choice(["Savane-Nord", "Plaine-Centrale", "Côte-Est"], n, p=[0.35, 0.35, 0.30])
    sexe = r.choice(["femme", "homme"], n, p=[0.58, 0.42])
    nord = region == "Savane-Nord"
    debut = pd.Timestamp("2026-03-02 08:00") + pd.to_timedelta(np.sort(r.integers(0, 14 * 24 * 60, n)), unit="min")
    oui = lambda p: np.where(r.random(n) < p, "oui", "non")  # noqa: E731
    d = pd.DataFrame({
        "_uuid": [f"demo-{i:04d}" for i in range(n)], "start": debut,
        "end": debut + pd.to_timedelta(np.clip(r.normal(34, 7, n), 16, 60).round(1), unit="min"),
        "enqueteur": r.choice(["E01", "E02", "E03", "E04", "E05", "E06"], n), "consentement": "oui",
        "region": region, "sexe": sexe, "age": r.integers(18, 76, n),
        "acces_eau": oui(np.where(nord, 0.66, 0.86)), "lavage_mains": oui(np.where(sexe == "femme", 0.68, 0.57)),
        "latrine_fonctionnelle": oui(np.where(nord, 0.48, 0.63)), "satisfaction": oui(0.83)})
    d["end"] = d["end"].astype("datetime64[ns]")
    d.loc[r.choice(n, 5, replace=False), "consentement"] = "non"
    d.loc[r.choice(n, 4, replace=False), "age"] = [7, 142, 11, 199]
    court = r.choice(np.flatnonzero(d.enqueteur == "E04"), 12, replace=False)
    d.loc[court, "end"] = d.loc[court, "start"] + pd.to_timedelta(r.uniform(3, 7, 12).round(1), unit="min")
    d.loc[r.choice(n, 9, replace=False), "latrine_fonctionnelle"] = None
    return pd.concat([d, d.sample(6, random_state=graine)], ignore_index=True)


if __name__ == "__main__":
    simuler().to_csv("donnees/export_kobo_demo.csv", index=False)
    pd.DataFrame({
        "indicateur": ["acces_eau", "lavage_mains", "latrine_fonctionnelle", "satisfaction"],
        "libelle": ["Ménages ayant accès à un point d'eau fonctionnel", "Répondants qui se lavent les mains avec du savon",
                    "Ménages disposant d'une latrine fonctionnelle", "Répondants satisfaits du projet"],
        "reference": [52, 38, 41, 60], "cible": [75, 65, 70, 80]}).to_csv("donnees/cibles.csv", index=False)
